#!/usr/bin/env python3
## @file pricewiz_forecast_1.py
#  @brief PriceWiz Forecast block — 72h OMIE price forecast that the
#         Calculation block consumes via forecast["+1"], forecast["+2"],
#         forecast["+3"].

"""
PriceWiz - Forecast Block
=========================

Writes ONE file under ``~/.pricewiz/``:

    forecast.data
        Quarter-hour OMIE-price forecast covering D+1, D+2, D+3
        (i.e. the next 72 hours starting at the next local midnight).
        Plus a 90 % prediction band whose width grows with horizon, and
        a per-slot breakdown of the AR / exogenous contributions for
        debugging.

The Calculation block (calc-mod/pricewiz_calc.py :: merge_data) consumes
this file as follows::

    inc          = omie["+1"]                # 96 floats, may contain zeros
    fc           = forecast["+1"]            # always 96 floats
    for i: inc[i] = fc[i] if inc[i] == 0     # gap-fill omie["+1"]
    full_vector  = omie["0"] + inc + forecast["+2"] + forecast["+3"]

So the forecast module's contract toward the rest of the system is::

    forecast.data["day_vectors"] = { "+1": [96 floats],
                                     "+2": [96 floats],
                                     "+3": [96 floats] }

We never write a ``"0"`` key: the Calculation block uses omie["0"] for today.

Read-only inputs (every one of them under ``~/.pricewiz/``)
----------------------------------------------------------
This module never calls an external API.  It only reads files written by
the Data Fetch module.  The exact filenames are the ones documented in
``datafetch-mod/OUTPUT_FILES.md`` and configured in
``datafetch-mod/config.json``.

    omie.data            (mandatory) rolling 7-day OMIE window,
                         keys "-5".."+1", each a 96-slot list (EUR/MWh).
    future_eolic.data    (optional) ENTSO-E wind forecast — flat list,
                         one MW value per hour, typically 24 entries.
    future_solar.data    (optional) ENTSO-E solar forecast — same shape.
    irradiance.data      (optional) Open-Meteo minutely_15 GHI/DNI per
                         day; used to enrich the solar driver beyond the
                         24h ENTSO-E window.
    co2.data             (optional) Electricity Maps latest snapshot
                         (gCO2eq/kWh).  Held constant over the horizon.

Drivers we currently DO NOT consume (graceful zero contribution):
    * load (Iberian total electricity demand) — no upstream file yet
    * gas  (TTF day-ahead)                    — no upstream file yet

When their fetchers come online the model already has the slots for
``beta_load`` and ``beta_gas``; they are simply multiplied by zero today.

Model
-----
Centred ARX(1, 96) with horizon-dependent prediction band::

    P_hat(t) = mu_seasonal(t)
             + phi * [P(t-96) - mu_seasonal(t-96)]
             + sum_i beta_i * [X_i(t) - X_i_bar]
    sigma(h) = sigma_e * sqrt(h / 96)        (h in 15-min slots)

mu_seasonal is built from the rolling OMIE window already populated by
pricewiz_fetch (keys "-5".."0","+1").  The AR lag is 96 slots (24h);
beyond 24h the recursion closes by using the model's own earlier
forecast as the lag value.  Sign of each exogenous beta is fixed by
merit-order economics — ``validate_params`` rejects any params file that
violates these signs.

CLI
---
::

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
                "params_file": "forecast_params.data",
                "horizon_slots": HORIZON_SLOTS,
                # Per-driver input filenames — must match what the
                # Data Fetch team writes (see datafetch-mod/config.json).
                "eolic_file":      "future_eolic.data",
                "solar_file":      "future_solar.data",
                "irradiance_file": "irradiance.data",
                "co2_file":        "co2.data",
                # Zone used to derive a single CO2 value from co2.data
                # (which is a per-zone dict). "PT" is the device's home
                # market; the system silently falls back to any available
                # zone if PT is missing.
                "co2_zone":        "PT",
        },
}

## @brief Default ARX parameters.
#  Sign-consistent literature starting values for the Iberian market
#  (MIBEL).  Reference: Nowotarski & Weron (2018), Renewable & Sustainable
#  Energy Reviews — EPF review with ARX benchmarks on European day-ahead
#  markets.
#
#  After 12+ months of OMIE + ENTSO-E history are available, re-fit by
#  OLS and persist the refined coefficients to
#  ``~/.pricewiz/forecast_params.data`` so this module picks them up at
#  runtime with no code change.
DEFAULT_PARAMS = {
        # --- AR component ---
        "phi":        0.45,           # persistence on lag-24h deviation [0..1]
        # --- Exogenous coefficients (sign-locked by merit order) ---
        "beta_wind":  -2.80,          # EUR/MWh per GW above wind_bar
        "beta_solar": -3.20,          # EUR/MWh per GW above solar_bar
        "beta_load":   4.50,          # EUR/MWh per GW above load_bar
        "beta_gas":    1.80,          # ~1/eta_CCGT; pass-through to price
        "beta_co2":    0.40,          # emission_factor * pass-through
        # --- Prediction band ---
        "sigma_e":    12.0,           # residual std at h=96 slots (EUR/MWh)
        "z_90":        1.645,         # one-sided 90% normal quantile
        # --- Reference levels X_bar (deviations from these enter the ARX) ---
        "wind_bar":    7.0,           # Iberian average wind output (GW)
        "solar_bar":   4.5,           # Iberian average solar output (GW)
        "load_bar":   30.0,           # Iberian average total load (GW)
        "gas_bar":    32.0,           # TTF baseline (EUR/MWh_th)
        "co2_bar":    78.0,           # EU-ETS baseline (EUR/t) — NOT same
                                      # as gCO2/kWh; see _build_co2_track().
}

## @brief Keys we use internally to assemble the exogenous record per slot.
EXOG_KEYS = ("wind", "solar", "load", "gas", "co2")


# --- generic JSON helper (project-wide pattern) --------------------------
## @brief Read a JSON file from ~/.pricewiz/<name>.data.
#  Returns @p default on any failure (missing file, malformed JSON, IO
#  error).  This is the same pattern used by the Calculation block
#  (calc-mod/pricewiz_calc.py::load_file).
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
        out = {k: (v.copy() if isinstance(v, dict) else v)
               for k, v in base.items()}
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
                logging.warning("Could not read %s (%s); using defaults.",
                                path, e)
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
#  Falls back to DEFAULT_PARAMS if file is absent or malformed.  A bad
#  OLS re-fit that violates the sign locks is rejected by
#  validate_params() upstream of write_forecast().
def load_params(config: dict) -> dict:
        path = resolve_output_dir(config) / config["forecast"]["params_file"]
        if not path.is_file():
                logging.info("forecast_params.data not found; "
                             "using built-in defaults")
                return dict(DEFAULT_PARAMS)
        try:
                user = json.loads(path.read_text(encoding="utf-8"))
                merged = _merged(DEFAULT_PARAMS, user)
                logging.info("Loaded model parameters from %s", path)
                return merged
        except Exception as e:
                logging.warning("Bad %s (%s); using built-in defaults",
                                path, e)
                return dict(DEFAULT_PARAMS)


## @brief Validate model parameters; raises AssertionError on first
#  violation.  Signs are fixed by merit-order economics — a coefficient
#  with the wrong sign means the upstream OLS re-fit overfit.  Reject,
#  don't accept.
def validate_params(p: dict) -> None:
        assert 0.0 <= p["phi"] <= 1.0,    f"phi out of range: {p['phi']}"
        assert p["sigma_e"] > 0,           f"sigma_e must be positive: {p['sigma_e']}"
        assert p["z_90"] > 0,              f"z_90 must be positive: {p['z_90']}"
        # Sign locks — these are not free parameters.
        assert p["beta_wind"]  <= 0,       f"beta_wind must be <= 0:  {p['beta_wind']}"
        assert p["beta_solar"] <= 0,       f"beta_solar must be <= 0: {p['beta_solar']}"
        assert p["beta_load"]  >= 0,       f"beta_load must be >= 0:  {p['beta_load']}"
        assert p["beta_gas"]   >= 0,       f"beta_gas must be >= 0:   {p['beta_gas']}"
        assert p["beta_co2"]   >= 0,       f"beta_co2 must be >= 0:   {p['beta_co2']}"


# --- seasonal mean (15-min granularity) ----------------------------------
## @brief Build the hour-of-week-and-quarter seasonal mean from omie.data.
#  Returns a 672-entry list keyed by (weekday * SLOTS_PER_DAY + slot).
#  Empty bins return the mean of ALL observed prices across the rolling
#  window — no hard-coded price floor is assumed.  The result is always
#  derived from real market data.
def build_seasonal_mean(omie: dict) -> list[float]:
        bins: list[list[float]] = [[] for _ in range(7 * SLOTS_PER_DAY)]
        today = dt.date.today()
        for key, vec in (omie or {}).items():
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
        for key, vec in (omie or {}).items():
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
# All readers below follow the same contract:
#   * Never raise.  Return a "neutral" track on any failure (file
#     missing, JSON malformed, types wrong, length wrong).
#   * A "neutral" track is a list of length @p horizon whose entries are
#     either None (meaning "no data, use X_bar so contribution = 0") or a
#     concrete numeric reading.
#
# The per-slot exog record fed to compute_forecast() is assembled by
# build_exog_records() from these per-driver tracks.

def _read_json(path: Path):
        """Load JSON; return None on any failure. Used by per-driver readers."""
        if not path.is_file():
                return None
        try:
                return json.loads(path.read_text(encoding="utf-8"))
        except Exception as e:
                logging.warning("Bad %s (%s); skipping driver", path, e)
                return None


## @brief Project an hourly MW series into a 15-min slot track aligned to
#  the forecast origin.
#
#  The ENTSO-E future_eolic.data / future_solar.data files contain ONE MW
#  value per hour, typically 24 entries, starting at the top of the
#  current UTC hour.  We map them onto our local-time 15-min grid by:
#    1. Treating the first entry as covering [origin_hour, origin_hour+1)
#       in local time — for a 72h ahead horizon a few minutes of UTC vs
#       local skew is below the model's noise floor.
#    2. Expanding each hourly value into four identical 15-min slots
#       (step-wise interpolation; energy markets clear on the hour).
#    3. Converting MW → GW so units match X_bar (which is in GW).
#  Slots beyond what the upstream file covers come back as None — the
#  forecast then uses X_bar for those slots (zero contribution).
def _expand_hourly_mw_to_slots(values: list,
                               origin: dt.datetime,
                               horizon: int) -> list[Optional[float]]:
        if not isinstance(values, list) or not values:
                return [None] * horizon
        # Build a flat per-15min track of length 4 * len(values).
        track: list[Optional[float]] = []
        for v in values:
                gw = float(v) / 1000.0 if isinstance(v, (int, float)) else None
                track.extend([gw] * SLOTS_PER_HOUR)
        # Align: origin minute is already 0/15/30/45 (snapped upstream).
        # We assume the first entry of @p values covers @p origin (next
        # midnight); the snap is the responsibility of write_forecast().
        if len(track) >= horizon:
                return track[:horizon]
        return track + [None] * (horizon - len(track))


## @brief Build the wind driver track (GW) for the entire horizon.
def _build_wind_track(config: dict,
                      origin: dt.datetime,
                      horizon: int) -> list[Optional[float]]:
        path = (resolve_output_dir(config)
                / config["forecast"]["eolic_file"])
        data = _read_json(path)
        if data is None:
                logging.info("future_eolic.data missing; "
                             "wind contribution falls back to X_bar")
                return [None] * horizon
        return _expand_hourly_mw_to_slots(data, origin, horizon)


## @brief Build the solar driver track (GW) for the entire horizon.
#
#  Two sources of information are available:
#    * future_solar.data — ENTSO-E next-24h hourly forecast (MW).
#    * irradiance.data   — Open-Meteo per-day 15-min GHI for days
#                          "0", "+1", "+2" (W/m^2).
#
#  We use future_solar.data as the level anchor (it is the only one with
#  installed-capacity context) and project beyond its end using
#  irradiance.data with a simple constant-of-proportionality estimate:
#  if we know that at slot s1 we have G1 W/m^2 and the ENTSO-E forecast
#  is S1 GW, then at slot s2 with G2 W/m^2 the projected solar generation
#  is roughly  (G2 / G1) * S1.  This sidesteps the need for a capacity
#  number we do not have.
def _build_solar_track(config: dict,
                       origin: dt.datetime,
                       horizon: int) -> list[Optional[float]]:
        out_dir = resolve_output_dir(config)
        entsoe = _read_json(out_dir / config["forecast"]["solar_file"])
        track = _expand_hourly_mw_to_slots(entsoe if isinstance(entsoe, list)
                                            else [], origin, horizon)
        # Enrich the tail of the horizon (slots where ENTSO-E has nothing
        # to say) with the irradiance-scaled projection.
        irr = _read_json(out_dir / config["forecast"]["irradiance_file"])
        ghi_track = _build_ghi_track(irr, origin, horizon)
        # Compute the GW-per-(W/m^2) ratio from slots where BOTH sources
        # have data and irradiance is meaningful (>50 W/m^2 — avoids
        # division by tiny dawn values).
        ratios = [track[i] / ghi_track[i]
                  for i in range(horizon)
                  if (track[i] is not None
                      and ghi_track[i] is not None
                      and ghi_track[i] > 50.0)]
        if not ratios:
                return track  # No way to project; keep tail as None
        # Median is more robust than the mean to a single outlier slot.
        ratios.sort()
        k = ratios[len(ratios) // 2]
        for i in range(horizon):
                if track[i] is None and ghi_track[i] is not None:
                        track[i] = max(0.0, k * ghi_track[i])
        return track


## @brief Pull a 15-min GHI track (W/m^2) starting at the forecast origin.
#  irradiance.data has the shape ``{days: {"0": {"ghi": [96], ...},
#  "+1": ..., "+2": ...}, ...}``.  Day offsets are relative to today
#  (LOCAL date), not to the origin — when the origin is "tomorrow at
#  00:00" we read day "+1" first, etc.
def _build_ghi_track(irr,
                     origin: dt.datetime,
                     horizon: int) -> list[Optional[float]]:
        out: list[Optional[float]] = [None] * horizon
        if not isinstance(irr, dict):
                return out
        days = irr.get("days")
        if not isinstance(days, dict):
                return out
        today = dt.date.today()
        for i in range(horizon):
                ts = origin + dt.timedelta(minutes=15 * i)
                offset = (ts.date() - today).days
                key = "0" if offset == 0 else f"+{offset}" if offset > 0 \
                        else f"{offset}"
                day = days.get(key)
                if not isinstance(day, dict):
                        continue
                vec = day.get("ghi")
                if not isinstance(vec, list) or len(vec) != SLOTS_PER_DAY:
                        continue
                slot = ts.hour * SLOTS_PER_HOUR + ts.minute // 15
                v = vec[slot]
                if isinstance(v, (int, float)):
                        out[i] = float(v)
        return out


## @brief Build the CO2 driver track (EUR/t equivalent).
#
#  IMPORTANT — units.  beta_co2 (in DEFAULT_PARAMS) is in EUR/MWh per
#  EUR/t of EU-ETS price, while co2.data publishes carbon INTENSITY in
#  gCO2eq/kWh (instantaneous grid-mix), not an emissions price.  The
#  two are not interchangeable.  We therefore translate the latest grid
#  intensity into a "deviation-equivalent" signal: when the grid mix is
#  dirtier than its baseline, gas-fired generation is dispatched more
#  aggressively, which pushes price up.  Concretely we propagate the
#  fractional deviation of carbon_intensity from a reference 200
#  gCO2/kWh, mapped onto the X_bar / EUR-t scale via co2_bar.  The map
#  is deliberately simple and additive — it is just enough to give the
#  forecast a tiny CO2-aware tilt without claiming spurious accuracy.
#
#  Electricity Maps only provides the latest reading, so we hold it
#  constant over the full horizon (persistence).  When co2.data is
#  missing we return all None (zero contribution).
def _build_co2_track(config: dict, horizon: int) -> list[Optional[float]]:
        path = (resolve_output_dir(config)
                / config["forecast"]["co2_file"])
        data = _read_json(path)
        if not isinstance(data, dict):
                return [None] * horizon
        zones = data.get("zones") or {}
        if not isinstance(zones, dict):
                return [None] * horizon
        zone_key = config["forecast"].get("co2_zone", "PT")
        entry = zones.get(zone_key)
        # Fallback: pick any zone that resolved.
        if not isinstance(entry, dict):
                entry = next((v for v in zones.values()
                              if isinstance(v, dict)), None)
        if not isinstance(entry, dict):
                return [None] * horizon
        ci = entry.get("carbon_intensity")
        if not isinstance(ci, (int, float)):
                return [None] * horizon
        # Translate to EUR/t-equivalent on the X_bar scale.  Reference
        # intensity 200 gCO2/kWh ~ Iberian grid annual average.
        baseline_ci = 200.0
        co2_bar = float(DEFAULT_PARAMS["co2_bar"])
        signal = co2_bar * (float(ci) / baseline_ci)
        return [signal] * horizon


## @brief Assemble per-slot exog dicts from the per-driver tracks.
#  load / gas always None today: we have no upstream source yet, but
#  the model is wired to consume them as soon as one appears.
def build_exog_records(config: dict,
                       origin: dt.datetime,
                       horizon: int) -> list[dict]:
        wind  = _build_wind_track(config, origin, horizon)
        solar = _build_solar_track(config, origin, horizon)
        co2   = _build_co2_track(config, horizon)
        records: list[dict] = []
        for i in range(horizon):
                records.append({
                        "wind":  wind[i],
                        "solar": solar[i],
                        "load":  None,
                        "gas":   None,
                        "co2":   co2[i],
                })
        return records


## @brief Compute the exogenous contribution for one 15-min slot.
#  Returns (total_contribution, per_driver_breakdown).
#  A None or non-numeric input contributes 0 — this is what makes the
#  forecast run end-to-end even when upstream sources are partially
#  missing.
def _exog_contribution(exog_row: dict, p: dict) -> tuple[float, dict]:
        breakdown: dict = {}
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
## @brief Forecast origin: the START of the next local day (D+1 at 00:00).
#
#  Why next midnight rather than "now"?  The Calculation block consumes
#  this file as ``forecast["+1"]``, ``forecast["+2"]``, ``forecast["+3"]``
#  — three full days starting tomorrow.  Generating the model on a
#  midnight-aligned origin keeps the day_vectors trivially aligned to
#  calendar days (no per-slot date arithmetic in reshape_to_day_vectors)
#  and gives the Calculation block exactly 72h of forward data.
def _forecast_origin(now: Optional[dt.datetime] = None) -> dt.datetime:
        if now is None:
                now = dt.datetime.now()
        next_midnight = dt.datetime.combine(
                now.date() + dt.timedelta(days=1), dt.time(0, 0))
        return next_midnight


# --- core compute --------------------------------------------------------
## @brief Run the ARX equation over the full forecast horizon.
#  Returns a list of per-slot dicts and the origin timestamp.
#
#  For hours beyond the first 24, the AR(96) lag P(t-96) falls inside
#  the forecast window itself.  The recursion uses the model's own
#  earlier predictions — this is the textbook recursive-AR approach.
def compute_forecast(omie: dict,
                     params: dict,
                     exog: list[dict],
                     horizon: int,
                     now: Optional[dt.datetime] = None,
                     ) -> tuple[list[dict], dt.datetime]:
        origin = _forecast_origin(now)
        seasonal = build_seasonal_mean(omie)
        history = build_history(omie)
        forecast_so_far: dict[dt.datetime, float] = {}

        out: list[dict] = []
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
                exog_row = exog[h] if h < len(exog) else {}
                exog_total, exog_breakdown = _exog_contribution(exog_row,
                                                                 params)

                # --- Point forecast ---
                p_hat = mu_t + ar_term + exog_total

                # --- Prediction band: sigma grows with sqrt(horizon) ---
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
                                             for k, v in
                                             exog_breakdown.items()},
                        },
                })
        return out, origin


# --- reshape to day_vectors (calc-mod compatible layout) -----------------
## @brief Re-shape the linear horizon into per-day vectors keyed
#  ``"+1"``, ``"+2"``, ``"+3"`` relative to TODAY's local date.
#
#  Since the forecast origin is the next local midnight and the horizon
#  is exactly 288 = 3 * 96 slots, the mapping is a simple chunk split:
#  slots [0..96)   -> "+1", slots [96..192) -> "+2",
#  slots [192..288) -> "+3".  We tolerate non-multiple-of-96 horizons
#  (e.g. ``--horizon 96``) by truncating the dict to the days actually
#  covered, with the remaining slots of any partially-covered day kept
#  as zeros so the calc-mod consumer never sees a None.
def reshape_to_day_vectors(forecast: list[dict],
                           origin: dt.datetime,
                           ) -> dict[str, list[float]]:
        # The forecast origin is the start of D+1; the reference "today"
        # is therefore origin.date() - 1.  Computing the offset relative
        # to that virtual today (rather than dt.date.today()) makes the
        # function deterministic in tests, where @p origin can be set
        # to any past or future date.
        ref_today = origin.date() - dt.timedelta(days=1)
        days: dict[int, list[float]] = {}
        for row in forecast:
                ts = dt.datetime.fromisoformat(row["timestamp"])
                offset = (ts.date() - ref_today).days
                if offset <= 0:
                        # We never emit "0" or "<0" — see write_forecast.
                        continue
                days.setdefault(offset, [0.0] * SLOTS_PER_DAY)
                slot = ts.hour * SLOTS_PER_HOUR + ts.minute // 15
                days[offset][slot] = row["p_hat"]
        return {f"+{k}": v for k, v in sorted(days.items())}


# --- end-to-end pipeline ------------------------------------------------
## @brief Load inputs, run the model, write forecast.data.
#  Returns True on success, False on any error (logged, never raised).
def write_forecast(config: dict) -> bool:
        try:
                out_dir = resolve_output_dir(config)
                horizon = int(config["forecast"].get(
                        "horizon_slots", HORIZON_SLOTS))

                # --- Load mandatory upstream data ---
                omie_path = out_dir / config["omie"]["output_file"]
                if not omie_path.is_file():
                        logging.error("omie.data missing; "
                                      "run pricewiz_fetch first")
                        return False
                omie = json.loads(omie_path.read_text(encoding="utf-8"))

                params = load_params(config)
                validate_params(params)

                # --- Build exog from the real Data Fetch outputs ---
                origin = _forecast_origin()
                exog = build_exog_records(config, origin, horizon)

                # --- Run model ---
                forecast, origin = compute_forecast(
                        omie, params, exog, horizon)
                day_vectors = reshape_to_day_vectors(forecast, origin)

                # --- Write output ---
                target = out_dir / config["forecast"]["output_file"]
                payload = {
                        "generated_at": dt.datetime.now().isoformat(
                                timespec="seconds"),
                        "origin":       origin.isoformat(timespec="seconds"),
                        "horizon_slots": horizon,
                        "params_used":  params,
                        "day_vectors":  day_vectors,
                        "forecast":     forecast,
                }
                _atomic_write_json(target, payload, pretty=True)
                logging.info("forecast.data written (%d slots, "
                             "origin %s, days=%s) -> %s",
                             horizon,
                             origin.isoformat(timespec="minutes"),
                             list(day_vectors.keys()),
                             target)
                return True
        except Exception:
                logging.exception("Failed to write forecast")
                return False


# --- CLI -----------------------------------------------------------------
def _setup_logging(config: dict, verbose: bool) -> None:
        log_path = resolve_output_dir(config) / config.get(
                "log_file", "fetch.log")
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
