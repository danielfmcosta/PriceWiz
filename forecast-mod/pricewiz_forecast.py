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
        # --- CO2 driver ---
        #  NOTE ON SEMANTICS.  beta_co2 historically meant "EUR/MWh per
        #  EUR/t of EU-ETS allowance price" and the driver was a plain
        #  linear deviation beta_co2 * (price - co2_bar).  There is no
        #  upstream EU-ETS price feed; what the Data Fetch team actually
        #  publishes (co2.data) is grid carbon INTENSITY in gCO2eq/kWh,
        #  a different quantity.
        #
        #  This module therefore re-purposes the SINGLE co2 driver: it is
        #  now fed carbon intensity and its contribution is a NON-LINEAR,
        #  CENTRED TILT (see _co2_tilt and _exog_contribution).  beta_co2
        #  is the amplitude of that tilt in EUR/MWh — a dirty grid mix
        #  tilts the price up by at most ~beta_co2, a clean mix down by
        #  the same bound, an average mix not at all.  The driver key
        #  stays "co2" so no other module / params file changes.
        "beta_co2":    6.0,           # EUR/MWh amplitude of the CO2 tilt
        # --- Prediction band ---
        "sigma_e":    12.0,           # residual std at h=96 slots (EUR/MWh)
        "z_90":        1.645,         # one-sided 90% normal quantile
        # --- Reference levels X_bar (deviations from these enter the ARX) ---
        "wind_bar":    7.0,           # Iberian average wind output (GW)
        "solar_bar":   4.5,           # Iberian average solar output (GW)
        "load_bar":   30.0,           # Iberian average total load (GW)
        "gas_bar":    32.0,           # TTF baseline (EUR/MWh_th)
        # --- CO2 tilt shape (carbon intensity, gCO2eq/kWh) ---
        "co2_bar":   200.0,           # carbon-intensity reference: an
                                      # intensity equal to co2_bar yields
                                      # zero tilt (Iberian grid average).
        "co2_span":  150.0,           # gCO2/kWh half-range setting how
                                      # fast the tilt saturates; an
                                      # intensity co2_span away from
                                      # co2_bar reaches ~70% of the bound.
}

## @brief Keys we use internally to assemble the exogenous record per slot.
#  "co2" carries grid carbon intensity (gCO2eq/kWh); its contribution is
#  a non-linear centred tilt rather than a linear deviation.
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
        assert p["co2_span"]   > 0,        f"co2_span must be positive: {p['co2_span']}"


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


## @brief A smooth dawn/dusk weight for the GHI->generation mapping.
#
#  The GHI->GW relationship is not a single straight line through the
#  origin.  At very low irradiance (sun near the horizon) a PV fleet
#  produces disproportionately little: the panels see a grazing
#  incidence angle, inverters sit below their start-up threshold, and
#  low-light conversion losses dominate.  Treating dawn GHI with the
#  same ratio as midday GHI therefore OVER-estimates early-morning and
#  late-evening generation.
#
#  We capture this with a soft ramp: irradiance below GHI_DARK counts as
#  zero generation, irradiance above GHI_BRIGHT is "full-efficiency"
#  linear, and in between the weight rises smoothly (smoothstep).  The
#  weight multiplies the linear ratio, so the effective generation is
#  ``weight(G) * k * G`` — concave at low light, linear at high light.
GHI_DARK = 20.0       # W/m^2 below which PV output is treated as ~0
GHI_BRIGHT = 200.0    # W/m^2 above which the GHI->GW map is fully linear


def _daylight_weight(ghi: float) -> float:
        """Smoothstep ramp in [0, 1] over [GHI_DARK, GHI_BRIGHT]."""
        if ghi <= GHI_DARK:
                return 0.0
        if ghi >= GHI_BRIGHT:
                return 1.0
        x = (ghi - GHI_DARK) / (GHI_BRIGHT - GHI_DARK)
        # smoothstep: 3x^2 - 2x^3 — zero slope at both ends.
        return x * x * (3.0 - 2.0 * x)


## @brief Fill short interior gaps in a numeric track by linear
#  interpolation.  Leading/trailing None runs are left untouched (we
#  cannot interpolate without a bracketing value on both sides); only
#  gaps strictly between two known samples and no longer than
#  @p max_gap slots are filled.  This rescues the common case where
#  Open-Meteo drops one or two isolated minutely_15 samples mid-day —
#  without it, those slots would wrongly read "no sun at noon".
def _interpolate_interior_gaps(track: list[Optional[float]],
                               max_gap: int = 8) -> list[Optional[float]]:
        out = list(track)
        n = len(out)
        i = 0
        while i < n:
                if out[i] is not None:
                        i += 1
                        continue
                # Found the start of a None run; find its end.
                j = i
                while j < n and out[j] is None:
                        j += 1
                left = out[i - 1] if i > 0 else None
                right = out[j] if j < n else None
                gap = j - i
                if left is not None and right is not None and gap <= max_gap:
                        step = (right - left) / (gap + 1)
                        for k in range(gap):
                                out[i + k] = left + step * (k + 1)
                i = j
        return out


## @brief Pull a 15-min GHI track (W/m^2) starting at the forecast
#  origin, with short interior gaps interpolated.
#
#  irradiance.data has the shape ``{days: {"0": {"ghi": [96], ...},
#  "+1": ..., "+2": ...}, ...}``.  Day offsets are relative to today
#  (LOCAL date), not to the origin — when the origin is "tomorrow at
#  00:00" we read day "+1" first, etc.  Slots Open-Meteo did not cover
#  arrive as null in the file; isolated nulls between two real readings
#  are repaired here so a single dropped sample does not punch a hole in
#  the solar driver.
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
                if isinstance(v, (int, float)) and v >= 0.0:
                        out[i] = float(v)
        # Repair isolated dropped samples (a couple of slots at most).
        return _interpolate_interior_gaps(out, max_gap=8)


## @brief Build a per-quarter-hour climatological solar profile (GW)
#  from whatever ENTSO-E future_solar.data we have.
#
#  This is the last-resort fallback: when irradiance.data is missing we
#  cannot project the post-24h tail with weather data, but solar is
#  strongly periodic, so the *shape* of the first 24h is itself a decent
#  predictor of the following days.  We collapse the ENTSO-E track onto
#  a single 96-slot day by averaging same-slot values, then repeat that
#  day across the horizon.  Returns None everywhere if there is no
#  ENTSO-E data at all.
def _solar_climatology(entsoe_track: list[Optional[float]],
                       origin: dt.datetime,
                       horizon: int) -> list[Optional[float]]:
        by_slot: list[list[float]] = [[] for _ in range(SLOTS_PER_DAY)]
        for i, v in enumerate(entsoe_track):
                if v is None:
                        continue
                ts = origin + dt.timedelta(minutes=15 * i)
                slot = ts.hour * SLOTS_PER_HOUR + ts.minute // 15
                by_slot[slot].append(v)
        if not any(by_slot):
                return [None] * horizon
        # Empty slots (rare) inherit the daily mean of populated slots.
        populated = [v for b in by_slot for v in b]
        day_mean = sum(populated) / len(populated)
        profile = [sum(b) / len(b) if b else day_mean for b in by_slot]
        out: list[Optional[float]] = []
        for i in range(horizon):
                ts = origin + dt.timedelta(minutes=15 * i)
                slot = ts.hour * SLOTS_PER_HOUR + ts.minute // 15
                out.append(profile[slot])
        return out


## @brief Build the solar driver track (GW) for the entire horizon.
#
#  Inputs and the role each one plays:
#    * future_solar.data — ENTSO-E next-~24h hourly forecast (MW).  This
#      is the LEVEL ANCHOR: it is the only source carrying installed-
#      capacity context, so wherever it exists we use it verbatim.
#    * irradiance.data   — Open-Meteo per-day 15-min GHI (W/m^2).  Used
#      to PROJECT generation into the post-24h tail that ENTSO-E does
#      not cover.
#
#  Robustness improvements over a naive (G2/G1)*S1 ratio:
#    1. Dawn/dusk are non-linear.  Instead of one ratio applied to raw
#       GHI, the projected generation is ``weight(G) * k * G`` where
#       ``weight`` is the smoothstep daylight ramp (_daylight_weight).
#       This stops the model from inventing generation at first light.
#    2. The ratio ``k`` is fitted only on BRIGHT, daylight-weighted
#       slots where BOTH sources agree there is real sun, so a noisy
#       dawn slot cannot skew it.  ``k`` is the median => one cloudy or
#       one outlier slot does not move it.
#    3. Isolated GHI dropouts (clouds make Open-Meteo skip a sample, or
#       a minutely_15 slot is simply missing) are linearly interpolated
#       by _build_ghi_track before they ever reach this function — a
#       one-slot hole no longer reads as "no sun".
#    4. Layered fallback for every slot, in priority order:
#         a) ENTSO-E forecast verbatim (the level anchor);
#         b) GHI-scaled projection for slots irradiance.data covers;
#         c) ENTSO-E daily-shape CLIMATOLOGY for whatever is still
#            uncovered — typically D+3, which Open-Meteo's 3-day
#            forecast does not reach.
#       Only slots that NONE of (a)(b)(c) can fill stay None, and the
#       ARX then treats them as "driver at reference" (zero
#       contribution) — never a crash, never a fabricated number.
def _build_solar_track(config: dict,
                       origin: dt.datetime,
                       horizon: int) -> list[Optional[float]]:
        out_dir = resolve_output_dir(config)
        entsoe = _read_json(out_dir / config["forecast"]["solar_file"])
        # The pure ENTSO-E expansion — kept separate so the climatology
        # is built ONLY from genuine forecast data, never from values we
        # ourselves projected from GHI.
        entsoe_track = _expand_hourly_mw_to_slots(
                entsoe if isinstance(entsoe, list) else [], origin, horizon)
        track = list(entsoe_track)

        irr = _read_json(out_dir / config["forecast"]["irradiance_file"])
        ghi_track = _build_ghi_track(irr, origin, horizon)
        have_ghi = any(g is not None for g in ghi_track)

        # (b) GHI-scaled projection for the slots irradiance.data covers.
        if have_ghi:
                # Fit k on BRIGHT overlap slots only.  At a bright slot
                # weight ~ 1, so k ~ generation / GHI is the true
                # high-light conversion ratio, uncontaminated by the
                # non-linear dawn regime.
                ratios = []
                for i in range(horizon):
                        g = ghi_track[i]
                        s = track[i]
                        if (s is not None and g is not None
                                        and g >= GHI_BRIGHT and s > 0.0):
                                ratios.append(s / g)
                if ratios:
                        ratios.sort()
                        k = ratios[len(ratios) // 2]    # median
                        for i in range(horizon):
                                if (track[i] is None
                                                and ghi_track[i] is not None):
                                        g = ghi_track[i]
                                        gen = _daylight_weight(g) * k * g
                                        track[i] = max(0.0, gen)
                # If there was no bright overlap to fit k, GHI cannot be
                # used for projection — climatology below still applies.

        # (c) ENTSO-E daily-shape climatology for whatever is STILL
        # uncovered (typically D+3, beyond Open-Meteo's 3-day reach, or
        # the whole tail when irradiance.data is missing entirely).
        if any(v is None for v in track):
                clim = _solar_climatology(entsoe_track, origin, horizon)
                for i in range(horizon):
                        if track[i] is None and clim[i] is not None:
                                track[i] = max(0.0, clim[i])
        return track


## @brief Map a carbon-intensity reading (gCO2eq/kWh) to a bounded,
#  centred price tilt in (-1, +1).
#
#  Why a tilt and not a linear deviation?  carbon_intensity is a proxy
#  for "is a gas plant setting the marginal price right now?".  The link
#  to price is monotone but SATURATING:
#    * CI well above co2_bar -> CCGT almost certainly on the margin ->
#      strong positive tilt, but it cannot grow without bound (once gas
#      is marginal, a dirtier mix barely moves the clearing price).
#    * CI near co2_bar       -> ambiguous merit order -> tilt ~ 0.
#    * CI well below co2_bar -> renewables/hydro on the margin -> mild
#      negative tilt.
#  A plain linear beta*(CI - co2_bar) would have none of this shape: it
#  would keep rising for ever and treat a clean grid as symmetrically as
#  a dirty one.  We instead pass the centred, scaled deviation through a
#  rational sigmoid x / sqrt(1 + x^2) — bounded in (-1, 1), zero at the
#  reference, and pure-stdlib.  co2_span sets how fast it saturates.
def _co2_tilt(ci: float, co2_bar: float, co2_span: float) -> float:
        x = (ci - co2_bar) / max(1e-6, co2_span)
        return x / math.sqrt(1.0 + x * x)


## @brief Build the CO2 driver track for the horizon.
#
#  The driver is fed grid carbon intensity (gCO2eq/kWh) from co2.data
#  and emits, per slot, the centred non-linear tilt produced by
#  _co2_tilt.  The ARX multiplies that tilt by beta_co2, so a dirty grid
#  raises the forecast by up to ~beta_co2 EUR/MWh and a clean grid lowers
#  it by the same bound.
#
#  co2.data (Electricity Maps) is a SNAPSHOT — one latest reading, no
#  forward trajectory — so the tilt is held constant over the whole
#  horizon (persistence).  This is the honest thing to do: we have no
#  basis for a CI trajectory, and a constant CCGT-on-margin tilt is a
#  reasonable 72h prior.
#
#  Returns all None when co2.data is missing/malformed (zero
#  contribution, graceful degradation — the forecast never crashes on a
#  missing optional driver).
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
        if not isinstance(ci, (int, float)) or ci < 0:
                return [None] * horizon
        co2_bar = float(DEFAULT_PARAMS["co2_bar"])
        co2_span = float(DEFAULT_PARAMS["co2_span"])
        tilt = _co2_tilt(float(ci), co2_bar, co2_span)
        # Persistence: the same snapshot tilt for every slot.
        return [tilt] * horizon


## @brief Assemble per-slot exog dicts from the per-driver tracks.
#
#  load / gas are always None today:
#    * load — no Iberian demand-forecast file is published yet.
#    * gas  — no TTF day-ahead price file is published yet.
#  The model is wired to consume them the moment a feed appears.
#
#  co2 IS populated — from co2.data — but note its value is the
#  carbon-intensity TILT in (-1, 1), not a physical level: see
#  _co2_tilt and the centred-driver branch of _exog_contribution.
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
#
#  Two kinds of driver:
#    * deviation drivers (wind/solar/load/gas): the track carries a
#      physical level and the contribution is beta * (X - X_bar).
#    * centred driver (co2): the track ALREADY carries a centred,
#      bounded signal — the carbon-intensity tilt from _co2_tilt, in
#      (-1, +1) — so the contribution is simply beta * tilt, with no
#      reference subtracted (the centring lives inside _co2_tilt).
def _exog_contribution(exog_row: dict, p: dict) -> tuple[float, dict]:
        breakdown: dict = {}
        total = 0.0
        # (driver_key, beta_key, bar_key_or_None)
        # bar_key None  -> centred driver: contribution = beta * value.
        spec = (
                ("wind",  "beta_wind",  "wind_bar"),
                ("solar", "beta_solar", "solar_bar"),
                ("load",  "beta_load",  "load_bar"),
                ("gas",   "beta_gas",   "gas_bar"),
                ("co2",   "beta_co2",   None),
        )
        for key, beta_key, bar_key in spec:
                x = exog_row.get(key) if exog_row else None
                if not isinstance(x, (int, float)):
                        breakdown[key] = 0.0
                        continue
                if bar_key is None:
                        contrib = p[beta_key] * float(x)
                else:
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
