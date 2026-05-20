#!/usr/bin/env python3
## @file pricewiz_forecast_1.py
#  @brief PriceWiz Forecast block — 72h OMIE price forecast that the
#         Calculation block reads as fallback when omie.data has gaps.

"""
PriceWiz - Forecast Block

Populates ~/.pricewiz/ with one file:
  forecast.data     Quarter-hour OMIE price forecast covering today + the
                    next two days (288 slots = 72h) plus a 90% prediction
                    band whose width grows with the forecast horizon.

The Calculation block reads forecast.data ONLY for the slots where omie.data
is not yet published (zero-filled) — the device shows the official OMIE
clearing price whenever available and falls back to this forecast otherwise.

This module forecasts ONLY the OMIE wholesale price (used by the "Indexed"
tariff option). Fixed-rate tariffs (Simple, Bi-hourly, Tri-hourly) do not
need forecasting — their prices are known in advance and are handled
entirely by the Calculation block.

Model: centred ARX(1, 96) with horizon-dependent prediction band:

    P_hat(t) = mu_seasonal(t)
             + phi * [P(t-96) - mu_seasonal(t-96)]
             + sum_i beta_i * [X_i(t) - X_i_bar]
    sigma(h) = sigma_e * sqrt(h / 96)         (h in 15-min slots)

mu_seasonal is built from the rolling OMIE window already populated by
pricewiz_fetch (keys "-5".."0","+1"). The AR lag is 96 slots (24h).
Exogenous drivers are read from exog.data (written by the Data Fetch team's
ENTSO-E fetcher). Missing inputs degrade gracefully to a pure seasonal + AR
forecast — no crash, just lower accuracy.

Upstream data dependencies (all read from ~/.pricewiz/, all written by the
Data Fetch team):
  omie.data     7-key rolling window of official OMIE prices (mandatory).
  exog.data     ENTSO-E wind/solar/load forecasts + gas/CO2 (optional).
  pv.data       Solcast local PV power forecast (NOT used here — consumed
                by the Calculation block for the self-consumption term).

CLI:
  python pricewiz_forecast_1.py [--config PATH] [-v] [--horizon SLOTS]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import math
import os
import sys
from pathlib import Path
from typing import Optional


# --- constants -----------------------------------------------------------
SLOTS_PER_DAY = 96
SLOTS_PER_HOUR = 4
HORIZON_SLOTS = 288               # 72h at 15-min resolution
AR_LAG_SLOTS = SLOTS_PER_DAY      # AR(96) = yesterday-same-time

BASE_PATH = os.path.expanduser("~/.pricewiz/")

DEFAULT_CONFIG = {
        "output_folder": "~/.pricewiz",
        "log_file": "fetch.log",
        "omie": {"output_file": "omie.data"},
        "forecast": {
                "output_file": "forecast.data",
                "exog_file": "exog.data",
                "params_file": "forecast_params.data",
                "horizon_slots": HORIZON_SLOTS,
        },
}

## @brief Default ARX parameters.
#  Sign-consistent literature starting values for the Iberian market (MIBEL).
#  Reference: Nowotarski & Weron (2018), Renewable and Sustainable Energy
#  Reviews — EPF review with ARX benchmarks on European day-ahead markets.
#
#  After the team has at least 12 months of OMIE + ENTSO-E history, re-fit
#  by OLS and persist the refined coefficients to
#  ~/.pricewiz/forecast_params.data so this module picks them up at runtime
#  with no code change.
DEFAULT_PARAMS = {
        # --- AR component ---
        "phi":        0.45,           # persistence on lag-24h deviation [0..1]
        # --- Exogenous coefficients (sign-locked by merit order) ---
        "beta_wind": -2.80,           # EUR/MWh per GW above wind_bar
        "beta_solar":-3.20,           # EUR/MWh per GW above solar_bar
        "beta_load":  4.50,           # EUR/MWh per GW above load_bar
        "beta_gas":   1.80,           # ~1/eta_CCGT; pass-through to price
        "beta_co2":   0.40,           # emission_factor × pass-through
        # --- Prediction band ---
        "sigma_e":   12.0,            # residual std at h=96 slots (EUR/MWh)
        "z_90":       1.645,          # one-sided 90% normal quantile
        # --- Reference levels X_bar (deviations from these enter the ARX) ---
        "wind_bar":   7.0,            # Iberian average wind output (GW)
        "solar_bar":  4.5,            # Iberian average solar output (GW)
        "load_bar":  30.0,            # Iberian average total load (GW)
        "gas_bar":   32.0,            # TTF baseline (EUR/MWh_th)
        "co2_bar":   78.0,            # EU-ETS baseline (EUR/t)
}

## @brief Keys expected in each exog.data record.
EXOG_KEYS = ("wind", "solar", "load", "gas", "co2")


# --- helpers (load_file follows the project-wide pattern) ----------------
## @brief Read a JSON file from ~/.pricewiz/<name>.data.
#  Returns `default` on any failure (missing file, malformed JSON, IO error).
#  This is the same pattern used by the Calculation block.
def load_file(name: str, default=None):
        p = os.path.join(BASE_PATH, f"{name}.data")
        if not os.path.exists(p):
                return default
        try:
                with open(p, encoding="utf-8") as f:
                        return json.load(f)
        except Exception:
                return default


def _merged(base: dict, override: dict) -> dict:
        out = {k: (v.copy() if isinstance(v, dict) else v) for k, v in base.items()}
        for k, v in override.items():
                if isinstance(v, dict) and isinstance(out.get(k), dict):
                        out[k].update(v)
                else:
                        out[k] = v
        return out


## @brief Load JSON config; auto-discover near script or in ~/.pricewiz/.
def load_config(path: Optional[Path] = None) -> dict:
        if path is None:
                for p in (Path(__file__).resolve().parent / "config.json",
                          Path.home() / ".pricewiz" / "config.json"):
                        if p.is_file():
                                path = p
                                break
        if path is None:
                return _merged(DEFAULT_CONFIG, {})
        try:
                user = json.loads(Path(path).read_text(encoding="utf-8"))
                return _merged(DEFAULT_CONFIG, user)
        except Exception as e:
                logging.warning("Could not read %s (%s); using defaults.", path, e)
                return _merged(DEFAULT_CONFIG, {})


def resolve_output_dir(config: dict) -> Path:
        out = Path(config["output_folder"]).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        return out


def _atomic_write_json(path: Path, payload, *, pretty: bool = False) -> None:
        """Write JSON atomically: write to .tmp then rename. Readers never
        see a partially-written file."""
        tmp = path.with_suffix(path.suffix + ".tmp")
        kw = {"indent": 2, "ensure_ascii": False} if pretty else {}
        tmp.write_text(json.dumps(payload, **kw), encoding="utf-8")
        tmp.replace(path)


# --- model parameters ----------------------------------------------------
## @brief Load model parameters from forecast_params.data.
#  Falls back to DEFAULT_PARAMS if file is absent or malformed.
def load_params(config: dict) -> dict:
        path = resolve_output_dir(config) / config["forecast"]["params_file"]
        if not path.is_file():
                logging.info("forecast_params.data not found; using built-in defaults")
                return dict(DEFAULT_PARAMS)
        try:
                user = json.loads(path.read_text(encoding="utf-8"))
                merged = _merged(DEFAULT_PARAMS, user)
                logging.info("Loaded model parameters from %s", path)
                return merged
        except Exception as e:
                logging.warning("Bad %s (%s); using built-in defaults", path, e)
                return dict(DEFAULT_PARAMS)


## @brief Validate model parameters; raises AssertionError on first violation.
#  Signs are fixed by merit-order economics — a coefficient with the wrong
#  sign means the upstream OLS re-fit overfit. Reject, don't accept.
def validate_params(p: dict) -> None:
        assert 0.0 <= p["phi"] <= 1.0, f"phi out of range: {p['phi']}"
        assert p["sigma_e"] > 0,       f"sigma_e must be positive: {p['sigma_e']}"
        assert p["z_90"] > 0,          f"z_90 must be positive: {p['z_90']}"
        # Sign locks — these are not free parameters.
        assert p["beta_wind"]  <= 0,   f"beta_wind must be <= 0:  {p['beta_wind']}"
        assert p["beta_solar"] <= 0,   f"beta_solar must be <= 0: {p['beta_solar']}"
        assert p["beta_load"]  >= 0,   f"beta_load must be >= 0:  {p['beta_load']}"
        assert p["beta_gas"]   >= 0,   f"beta_gas must be >= 0:   {p['beta_gas']}"
        assert p["beta_co2"]   >= 0,   f"beta_co2 must be >= 0:   {p['beta_co2']}"


# --- seasonal mean (15-min granularity) ----------------------------------
## @brief Build the hour-of-week-and-quarter seasonal mean from omie.data.
#  Returns a 672-entry list keyed by (weekday * SLOTS_PER_DAY + slot).
#  Empty bins return the mean of ALL observed prices across the rolling
#  window — no hard-coded price floor is assumed. The result is always
#  derived from real market data.
def build_seasonal_mean(omie: dict) -> list[float]:
        bins: list[list[float]] = [[] for _ in range(7 * SLOTS_PER_DAY)]
        today = dt.date.today()
        for key, vec in omie.items():
                try:
                        offset = int(key)
                except (TypeError, ValueError):
                        continue
                if not isinstance(vec, list) or len(vec) != SLOTS_PER_DAY:
                        continue
                day = today + dt.timedelta(days=offset)
                wd = day.weekday()
                for s in range(SLOTS_PER_DAY):
                        v = vec[s]
                        if isinstance(v, (int, float)) and v != 0.0:
                                bins[wd * SLOTS_PER_DAY + s].append(float(v))
        # Fallback for empty bins: use the global mean of all observed prices.
        all_vals = [v for b in bins for v in b]
        global_mean = sum(all_vals) / len(all_vals) if all_vals else 0.0
        return [sum(b) / len(b) if b else global_mean for b in bins]


def _seasonal_at(seasonal: list[float], when: dt.datetime) -> float:
        slot = when.hour * SLOTS_PER_HOUR + when.minute // 15
        return seasonal[when.weekday() * SLOTS_PER_DAY + slot]


# --- AR(96) lag ----------------------------------------------------------
## @brief Stitch the OMIE rolling window into a flat per-quarter-hour
#  history dict indexed by absolute timestamp, for fast P(t-96) lookups.
def build_history(omie: dict) -> dict[dt.datetime, float]:
        out: dict[dt.datetime, float] = {}
        today = dt.date.today()
        for key, vec in omie.items():
                try:
                        offset = int(key)
                except (TypeError, ValueError):
                        continue
                if not isinstance(vec, list) or len(vec) != SLOTS_PER_DAY:
                        continue
                day = today + dt.timedelta(days=offset)
                for s in range(SLOTS_PER_DAY):
                        v = vec[s]
                        if not isinstance(v, (int, float)) or v == 0.0:
                                continue
                        ts = dt.datetime.combine(day, dt.time(
                                hour=s // SLOTS_PER_HOUR,
                                minute=(s % SLOTS_PER_HOUR) * 15))
                        out[ts] = float(v)
        return out


# --- exog vector ---------------------------------------------------------
## @brief Load ENTSO-E exogenous-driver forecasts from exog.data.
#  Each record describes one future 15-min slot (oldest first). Missing
#  file or missing keys → zero-deviation rows, which means the forecast
#  degrades to seasonal+AR without crashing.
def load_exog(config: dict, horizon: int) -> list[dict]:
        path = resolve_output_dir(config) / config["forecast"]["exog_file"]
        empty = lambda: [{k: None for k in EXOG_KEYS} for _ in range(horizon)]
        if not path.is_file():
                logging.info("exog.data not present; using zero deviations "
                             "(forecast degrades to seasonal+AR)")
                return empty()
        try:
                data = json.loads(path.read_text(encoding="utf-8"))
                assert isinstance(data, list), "exog.data must be a JSON list"
                if len(data) < horizon:
                        logging.warning("exog.data shorter than horizon "
                                        "(%d < %d); padding tail with None",
                                        len(data), horizon)
                        data = data + [{k: None for k in EXOG_KEYS}
                                       for _ in range(horizon - len(data))]
                return data[:horizon]
        except Exception as e:
                logging.warning("Bad %s (%s); using zero deviations", path, e)
                return empty()


## @brief Compute the exogenous contribution for one 15-min slot.
#  Returns (total_contribution, per_driver_breakdown).
#  A None or non-numeric input contributes 0 — this is what makes the
#  forecast run end-to-end even when upstream APIs are partially missing.
def _exog_contribution(exog_row: dict, p: dict) -> tuple[float, dict]:
        breakdown = {}
        total = 0.0
        spec = (
                ("wind",  "beta_wind",  "wind_bar"),
                ("solar", "beta_solar", "solar_bar"),
                ("load",  "beta_load",  "load_bar"),
                ("gas",   "beta_gas",   "gas_bar"),
                ("co2",   "beta_co2",   "co2_bar"),
        )
        for key, beta_key, bar_key in spec:
                x = exog_row.get(key) if exog_row else None
                if not isinstance(x, (int, float)):
                        breakdown[key] = 0.0
                        continue
                contrib = p[beta_key] * (float(x) - p[bar_key])
                breakdown[key] = contrib
                total += contrib
        return total, breakdown


# --- forecast origin -----------------------------------------------------
## @brief Snap "now" to the start of its 15-minute slot.
def _slot_origin(now: Optional[dt.datetime] = None) -> dt.datetime:
        if now is None:
                now = dt.datetime.now()
        minute = (now.minute // 15) * 15
        return now.replace(minute=minute, second=0, microsecond=0)


# --- core compute --------------------------------------------------------
## @brief Run the ARX equation over the full forecast horizon.
#  Returns a list of per-slot dicts and the origin timestamp.
#
#  For hours beyond the first 24, the AR(96) lag P(t-96) falls inside
#  the forecast window itself. The recursion uses the model's own earlier
#  predictions — this is the textbook recursive AR approach.
def compute_forecast(
        omie: dict,
        params: dict,
        exog: list[dict],
        horizon: int,
        now: Optional[dt.datetime] = None,
) -> tuple[list[dict], dt.datetime]:
        origin = _slot_origin(now)
        seasonal = build_seasonal_mean(omie)
        history = build_history(omie)
        forecast_so_far: dict[dt.datetime, float] = {}

        out = []
        for h in range(horizon):
                t = origin + dt.timedelta(minutes=15 * h)
                mu_t = _seasonal_at(seasonal, t)

                # --- AR term: phi * (P(t-96) - mu(t-96)) ---
                t_lag = t - dt.timedelta(minutes=15 * AR_LAG_SLOTS)
                if t_lag in history:
                        p_lag = history[t_lag]
                elif t_lag in forecast_so_far:
                        p_lag = forecast_so_far[t_lag]
                else:
                        p_lag = _seasonal_at(seasonal, t_lag)
                mu_lag = _seasonal_at(seasonal, t_lag)
                ar_term = params["phi"] * (p_lag - mu_lag)

                # --- Exogenous term: sum_i beta_i * (X_i - X_i_bar) ---
                exog_total, exog_breakdown = _exog_contribution(exog[h], params)

                # --- Point forecast ---
                p_hat = mu_t + ar_term + exog_total

                # --- Prediction band: sigma grows with sqrt of horizon ---
                sigma_h = params["sigma_e"] * math.sqrt(
                        max(1, h + 1) / float(SLOTS_PER_DAY))
                z = params["z_90"]

                # Store for recursive AR
                forecast_so_far[t] = p_hat

                out.append({
                        "slot": h,
                        "timestamp": t.isoformat(timespec="seconds"),
                        "p_hat":     round(p_hat,             4),
                        "sigma":     round(sigma_h,           4),
                        "band_low":  round(p_hat - z * sigma_h, 4),
                        "band_high": round(p_hat + z * sigma_h, 4),
                        "components": {
                                "seasonal": round(mu_t,    4),
                                "ar":       round(ar_term, 4),
                                "exog":     {k: round(v, 4)
                                             for k, v in exog_breakdown.items()},
                        },
                })
        return out, origin


# --- reshape to day_vectors (omie.data-compatible layout) ----------------
## @brief Re-shape the linear horizon into per-day vectors keyed "0","+1","+2".
#  Each vector has 96 floats of p_hat aligned to that day's 15-min grid.
#  This is the shape the Calculation block's merge_data() function expects.
def reshape_to_day_vectors(forecast: list[dict],
                            origin: dt.datetime) -> dict[str, list[float]]:
        today = origin.date()
        days = {0: [0.0] * SLOTS_PER_DAY,
                1: [0.0] * SLOTS_PER_DAY,
                2: [0.0] * SLOTS_PER_DAY}
        for row in forecast:
                ts = dt.datetime.fromisoformat(row["timestamp"])
                offset = (ts.date() - today).days
                if offset not in days:
                        continue
                slot = ts.hour * SLOTS_PER_HOUR + ts.minute // 15
                days[offset][slot] = row["p_hat"]
        return {f"+{k}" if k > 0 else f"{k}": v for k, v in days.items()}


# --- end-to-end pipeline ------------------------------------------------
## @brief Load inputs, run the model, write forecast.data.
#  Returns True on success, False on any error (logged, never raised).
def write_forecast(config: dict) -> bool:
        try:
                out_dir = resolve_output_dir(config)
                horizon = int(config["forecast"].get(
                        "horizon_slots", HORIZON_SLOTS))

                # --- Load upstream data ---
                omie_path = out_dir / config["omie"]["output_file"]
                if not omie_path.is_file():
                        logging.error("omie.data missing; run pricewiz_fetch first")
                        return False
                omie = json.loads(omie_path.read_text(encoding="utf-8"))
                params = load_params(config)
                validate_params(params)
                exog = load_exog(config, horizon)

                # --- Run model ---
                forecast, origin = compute_forecast(omie, params, exog, horizon)
                day_vectors = reshape_to_day_vectors(forecast, origin)

                # --- Write output ---
                target = out_dir / config["forecast"]["output_file"]
                payload = {
                        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
                        "origin":      origin.isoformat(timespec="seconds"),
                        "horizon_slots": horizon,
                        "params_used": params,
                        "day_vectors": day_vectors,
                        "forecast":    forecast,
                }
                _atomic_write_json(target, payload, pretty=True)
                logging.info("forecast.data written (%d slots, origin %s) -> %s",
                             horizon, origin.isoformat(timespec="minutes"), target)
                return True
        except Exception:
                logging.exception("Failed to write forecast")
                return False


# --- CLI -----------------------------------------------------------------
def _setup_logging(config: dict, verbose: bool) -> None:
        log_path = resolve_output_dir(config) / config.get("log_file", "fetch.log")
        root = logging.getLogger()
        root.setLevel(logging.DEBUG if verbose else logging.INFO)
        for h in list(root.handlers):
                root.removeHandler(h)
        fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
        for h in (logging.StreamHandler(sys.stdout),
                  logging.FileHandler(log_path, encoding="utf-8")):
                h.setFormatter(fmt)
                root.addHandler(h)


## @brief CLI entry-point: parse args, dispatch writer, exit 0/1.
def main(argv=None) -> None:
        ap = argparse.ArgumentParser(
                description="PriceWiz forecast block (one-shot).")
        ap.add_argument("--config", type=Path, default=None)
        ap.add_argument("--horizon", type=int, default=None,
                        help="Override horizon_slots (max 288).")
        ap.add_argument("-v", "--verbose", action="store_true")
        args = ap.parse_args(argv)
        config = load_config(args.config)
        if args.horizon is not None:
                config["forecast"]["horizon_slots"] = min(args.horizon,
                                                         HORIZON_SLOTS)
        _setup_logging(config, args.verbose)
        sys.exit(0 if write_forecast(config) else 1)


if __name__ == "__main__":
        main()
