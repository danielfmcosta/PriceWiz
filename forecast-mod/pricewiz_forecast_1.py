#!/usr/bin/env python3
## @file pricewiz_forecast.py
#  @brief PriceWiz Forecast block — produces a 72h OMIE point forecast that
#         the Calculation block uses as fallback when omie.data has gaps.
#  @see CONSUMER_GUIDE.md  Quick reference for downstream block authors.
#  @see API_REFERENCE.md   Detailed function-level reference.
"""
PriceWiz - Forecast Block

Populates ~/.pricewiz/ with one additional file:
  forecast.data     Quarter-hour OMIE price forecast covering today + the
                    next two days (288 slots = 72h) plus a 90% prediction
                    band.

The Calculation block reads this file ONLY for the slots where omie.data is
not yet published (zero-filled) — the device shows the official OMIE clearing
price whenever it is available and gracefully falls back to the forecast
otherwise.

The model is a centred ARX(1, 96) with horizon-dependent prediction band:

    P_hat(t) = mu_seasonal(t)
             + phi * [P(t-96) - mu_seasonal(t-96)]
             + sum_i beta_i * [X_i(t) - X_i_bar]
    sigma(h) = sigma_e * sqrt(h / 96)         (h in 15-min slots)

mu_seasonal is built from the rolling OMIE window already populated by
pricewiz_fetch (keys "-5".."0"). The AR lag is 96 slots (24h). Exogenous
drivers come from a separate exog.data file written by an upstream fetcher
(ENTSO-E for wind/solar/load forecasts; Open-Meteo for local weather);
missing inputs degrade gracefully to a pure AR + seasonal forecast.

CLI:
  python pricewiz_forecast.py [--config PATH] [-v]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import math
import sys
from pathlib import Path
from typing import Optional


# --- constants -----------------------------------------------------------
SLOTS_PER_DAY = 96
SLOTS_PER_HOUR = 4
HORIZON_SLOTS = 288               # 72h at 15-min resolution
AR_LAG_SLOTS = SLOTS_PER_DAY      # AR(96) i.e. yesterday-same-time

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

## @brief Default model parameters.
#  These are sign-consistent literature starting values for the Iberian
#  market. After the team has at least 12 months of OMIE + ENTSO-E data,
#  re-fit by OLS and persist the refined coefficients to
#  ~/.pricewiz/forecast_params.data so this module picks them up at runtime
#  with no code change.
DEFAULT_PARAMS = {
        "phi":        0.45,
        "beta_wind": -2.80,    # EUR/MWh per GW deviation
        "beta_solar":-3.20,
        "beta_load":  4.50,
        "beta_gas":   1.80,    # dimensionless pass-through (~ 1 / eta_CCGT)
        "beta_co2":   0.40,    # EUR/MWh per EUR/t (emission factor x pass-through)
        "beta_res":  -0.30,    # EUR/MWh per percentage point of reservoir fill
        "sigma_e":   12.0,     # residual std at h=96 slots (EUR/MWh)
        "z_90":       1.645,   # one-sided 90% normal quantile
        # Reference levels X_bar — contributions are *deviations* from these
        "wind_bar":   7.0,
        "solar_bar":  4.5,
        "load_bar":  30.0,
        "gas_bar":   32.0,
        "co2_bar":   78.0,
        "res_bar":   65.0,
}

## @brief Schema for one exog record: one per quarter-hour, oldest first.
EXOG_KEYS = ("wind", "solar", "load", "gas", "co2", "reservoir")


# --- helpers (shared style with pricewiz_fetch) --------------------------
def _merged(base: dict, override: dict) -> dict:
        out = {k: (v.copy() if isinstance(v, dict) else v) for k, v in base.items()}
        for k, v in override.items():
                if isinstance(v, dict) and isinstance(out.get(k), dict):
                        out[k].update(v)
                else:
                        out[k] = v
        return out


## @brief Load JSON config; auto-discover near script or in `~/.pricewiz/`.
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
        tmp = path.with_suffix(path.suffix + ".tmp")
        kw = {"indent": 2, "ensure_ascii": False} if pretty else {}
        tmp.write_text(json.dumps(payload, **kw), encoding="utf-8")
        tmp.replace(path)


# --- model parameters ----------------------------------------------------
## @brief Load model parameters with fallback to DEFAULT_PARAMS.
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


## @brief Validate model parameters; raises on first violation.
#  Signs are fixed by merit-order economics — a coefficient with the wrong
#  sign means the upstream re-fit overfit. Reject and use defaults.
def validate_params(p: dict) -> None:
        assert 0.0 <= p["phi"] <= 1.0, f"phi out of range: {p['phi']}"
        assert p["sigma_e"] > 0,       f"sigma_e must be positive: {p['sigma_e']}"
        assert p["z_90"] > 0,          f"z_90 must be positive: {p['z_90']}"
        assert p["beta_wind"]  <= 0,   f"beta_wind must be <= 0:  {p['beta_wind']}"
        assert p["beta_solar"] <= 0,   f"beta_solar must be <= 0: {p['beta_solar']}"
        assert p["beta_load"]  >= 0,   f"beta_load must be >= 0:  {p['beta_load']}"
        assert p["beta_gas"]   >= 0,   f"beta_gas must be >= 0:   {p['beta_gas']}"
        assert p["beta_co2"]   >= 0,   f"beta_co2 must be >= 0:   {p['beta_co2']}"
        assert p["beta_res"]   <= 0,   f"beta_res must be <= 0:   {p['beta_res']}"


# --- seasonal mean (15-min granularity) ----------------------------------
## @brief Build hour-of-week-and-quarter seasonal mean from omie.data.
#  Returns a 672-entry list keyed by (weekday * SLOTS_PER_DAY + slot). Falls
#  back to a flat 60 EUR/MWh prior for empty bins (e.g. first run).
def build_seasonal_mean(omie: dict, default: float = 60.0) -> list[float]:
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
        return [sum(b) / len(b) if b else default for b in bins]


def _seasonal_at(seasonal: list[float], when: dt.datetime) -> float:
        slot = when.hour * SLOTS_PER_HOUR + when.minute // 15
        return seasonal[when.weekday() * SLOTS_PER_DAY + slot]


# --- AR(96) lag ----------------------------------------------------------
## @brief Stitch the OMIE rolling window into a flat per-quarter-hour series
#  indexed by absolute timestamp, for fast P(t-96) lookups.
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
## @brief Load exogenous-driver forecasts. Each record describes one future
#         quarter-hour (oldest first). Missing or short → zero deviations.
def load_exog(config: dict, horizon: int) -> list[dict]:
        path = resolve_output_dir(config) / config["forecast"]["exog_file"]
        empty = lambda: [{k: None for k in EXOG_KEYS} for _ in range(horizon)]
        if not path.is_file():
                logging.info("exog.data not present; using zero deviations")
                return empty()
        try:
                data = json.loads(path.read_text(encoding="utf-8"))
                assert isinstance(data, list), "exog.data must be a list"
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


def _exog_contribution(exog_row: dict, p: dict) -> tuple[float, dict]:
        breakdown = {}
        total = 0.0
        spec = (
                ("wind",      "beta_wind",  "wind_bar"),
                ("solar",     "beta_solar", "solar_bar"),
                ("load",      "beta_load",  "load_bar"),
                ("gas",       "beta_gas",   "gas_bar"),
                ("co2",       "beta_co2",   "co2_bar"),
                ("reservoir", "beta_res",   "res_bar"),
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
#  Returns a list of horizon dicts (one per 15-min slot) and the origin
#  timestamp. The recursion uses the model's own prior predictions whenever
#  the lag falls inside the forecast window itself.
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
                t_lag = t - dt.timedelta(minutes=15 * AR_LAG_SLOTS)
                if t_lag in history:
                        p_lag = history[t_lag]
                elif t_lag in forecast_so_far:
                        p_lag = forecast_so_far[t_lag]
                else:
                        p_lag = _seasonal_at(seasonal, t_lag)
                mu_lag = _seasonal_at(seasonal, t_lag)
                ar_term = params["phi"] * (p_lag - mu_lag)

                exog_total, exog_breakdown = _exog_contribution(exog[h], params)
                p_hat = mu_t + ar_term + exog_total

                sigma_h = params["sigma_e"] * math.sqrt(
                        max(1, h + 1) / float(SLOTS_PER_DAY))
                z = params["z_90"]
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


# --- canonical layout: today + D+1 + D+2 as 96-slot vectors --------------
## @brief Re-shape the linear horizon into the same per-day vectors the rest
#  of the project uses (omie.data style). Returns a dict keyed by day offset
#  relative to today ("0", "+1", "+2"). Each value is a 96-float vector of
#  p_hat values aligned to that day's 15-min grid. This is the shape the
#  Calculation block will use for slot-level fallback.
def reshape_to_day_vectors(
        forecast: list[dict],
        origin: dt.datetime,
) -> dict[str, list[float]]:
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


## @brief End-to-end forecast pipeline: load inputs, run model, persist file.
def write_forecast(config: dict) -> bool:
        try:
                out_dir = resolve_output_dir(config)
                horizon = int(config["forecast"].get(
                        "horizon_slots", HORIZON_SLOTS))
                omie_path = out_dir / config["omie"]["output_file"]
                if not omie_path.is_file():
                        logging.error("omie.data missing; run pricewiz_fetch first")
                        return False
                omie = json.loads(omie_path.read_text(encoding="utf-8"))
                params = load_params(config)
                validate_params(params)
                exog = load_exog(config, horizon)

                forecast, origin = compute_forecast(omie, params, exog, horizon)
                day_vectors = reshape_to_day_vectors(forecast, origin)

                target = out_dir / config["forecast"]["output_file"]
                payload = {
                        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
                        "origin":      origin.isoformat(timespec="seconds"),
                        "horizon_slots": horizon,
                        "params_used": params,
                        # Day-vector view: same shape as omie.data so calc-mod
                        # can do slot-level fallback with the same index logic.
                        "day_vectors": day_vectors,
                        # Linear view: per-slot detail including band & components.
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
