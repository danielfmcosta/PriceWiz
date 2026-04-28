#!/usr/bin/env python3
## @file pricewiz_fetch.py
#  @brief PriceWiz Data Fetch block — populates `~/.pricewiz/` with the lookup
#         tables the Calculation block memory-maps.
#  @author António Miguel Ferreira da Silva (up202204868)
#  @see CONSUMER_GUIDE.md  Quick reference for downstream block authors
#  @see API_REFERENCE.md   Detailed function-level reference
"""
PriceWiz - Data Fetch Block
===========================

Populates ~/.pricewiz/ with the lookup tables the Calculation block
memory-maps:

  ~/.pricewiz/erse.data         ERSE tariff matrix  (96 slots per leaf)
  ~/.pricewiz/omie.data         OMIE prices, rolling 7-day window keyed by
                                relative day offset ("-5".."+1")
  ~/.pricewiz/minmax_omie.data  {"min": float, "max": float} over the
                                past week
  ~/.pricewiz/comp.data         Per-supplier reference tariffs (EUR/kWh)
                                across cycle types

Design
------
* **Config-driven.** Paths and fetch window come from a JSON config file.
* **One-shot by default.** The script populates the files once and exits;
  recurring execution is delegated to systemd timers.
* **Per-day arrays.** `omie.data` is a dict keyed by relative day offset
  (`"-5".."+1"`); each value is a 96-float quarter-hour vector. History
  days that didn't come back from OMIE are zero-filled and a warning is
  logged; tomorrow is zero-filled before OMIE's ~13:00 CET D+1 publication.

CLI
---
    python pricewiz_fetch.py              # populate all files, exit 0/1
    python pricewiz_fetch.py --erse-only
    python pricewiz_fetch.py --omie-only
    python pricewiz_fetch.py --company-only
    python pricewiz_fetch.py --config /path/to/other.json
    python pricewiz_fetch.py -v           # DEBUG logging
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import math
import sys
from pathlib import Path
from typing import Iterable, Optional

try:
    import pandas as pd
except ImportError:
    pd = None

try:
    from OMIEData.DataImport.omie_marginalprice_importer import (
        OMIEMarginalPriceFileImporter,
    )
except ImportError:
    OMIEMarginalPriceFileImporter = None


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SLOTS_PER_DAY  = 96      # 24h * 4 quarter-hours
SLOTS_PER_HOUR = 4

# Tariff labels
V  = "V"    # Vazio
NV = "NV"   # Fora de Vazio                — bi-hourly
C  = "C"    # Cheias                        — tri-hourly
P  = "P"    # Ponta                         — tri-hourly

DEFAULT_CONFIG = {
    "output_folder": "~/.pricewiz",
    "log_file": "fetch.log",
    "erse": {
        "output_file": "erse.data",
    },
    "omie": {
        "output_file":    "omie.data",          # rolling 7-day window keyed by offset
        "minmax_file":    "minmax_omie.data",   # {"min": float, "max": float} over last 7 days
        "minmax_window_days": 7,
    },
    "company": {
        "output_file": "comp.data",
    },
}


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

## @brief Load the runtime configuration, falling back to DEFAULT_CONFIG.
#  @param path Optional explicit path; otherwise auto-discovered from
#              `./config.json` then `~/.pricewiz/config.json`.
#  @return Fully-populated config dict — callers never need to guard against KeyError.
def load_config(path: Optional[Path] = None) -> dict:
    """Load JSON config, falling back to DEFAULT_CONFIG for missing keys.

    Search order when `path` is None:
      1. ./config.json next to this script
      2. ~/.pricewiz/config.json
      3. built-in DEFAULT_CONFIG
    """
    if path is None:
        script_cfg = Path(__file__).resolve().parent / "config.json"
        home_cfg   = Path.home() / ".pricewiz" / "config.json"
        if script_cfg.is_file():
            path = script_cfg
        elif home_cfg.is_file():
            path = home_cfg

    if path is None:
        logging.debug("No config file found, using built-in defaults.")
        return _merged(DEFAULT_CONFIG, {})

    try:
        with Path(path).open("r", encoding="utf-8") as f:
            user = json.load(f)
        logging.debug("Loaded config from %s", path)
        return _merged(DEFAULT_CONFIG, user)
    except Exception as e:
        logging.warning("Could not read %s (%s). Using defaults.", path, e)
        return _merged(DEFAULT_CONFIG, {})


def _merged(base: dict, override: dict) -> dict:
    """Shallow-deep merge: top-level + one level of nested dicts."""
    result = {k: (v.copy() if isinstance(v, dict) else v) for k, v in base.items()}
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(result.get(k), dict):
            result[k].update(v)
        else:
            result[k] = v
    return result


## @brief Expand `~` in `config["output_folder"]` and create the directory if needed.
#  @param config Config dict from load_config().
#  @return Absolute Path to the output directory.
def resolve_output_dir(config: dict) -> Path:
    """Expand `~` and return the output directory, creating it if needed."""
    out = Path(config["output_folder"]).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    return out


# ---------------------------------------------------------------------------
# Slot arithmetic helpers
# ---------------------------------------------------------------------------

def _slot(hour: int, minute: int = 0) -> int:
    """Convert hh:mm into a 15-minute slot index (0..96).

    `_slot(24, 0)` returns 96, valid as an *exclusive* upper bound for range().
    """
    return hour * SLOTS_PER_HOUR + minute // 15


def _paint(intervals: Iterable, default: str) -> list[str]:
    """Create a 96-element vector, default-filled, with half-open intervals
    painted on top.  Later intervals override earlier ones, so put broad
    rules first and narrow overrides after."""
    vec = [default] * SLOTS_PER_DAY
    for start, end, label in intervals:
        for i in range(start, end):
            vec[i] = label
    return vec


# ---------------------------------------------------------------------------
# ERSE schedule builders
# ---------------------------------------------------------------------------

# --- Ciclo Diário ---------------------------------------------------------

def diario_bi() -> list[str]:
    """V 00-08, NV 08-22, V 22-24 (season-independent)."""
    return _paint([(_slot(8), _slot(22), NV)], default=V)

def diario_tri_winter() -> list[str]:
    """V 00-08, 22-24; P 09-10:30 and 18-20:30; C elsewhere in 08-22."""
    return _paint(
        [
            (_slot(8, 0),  _slot(22, 0),  C),
            (_slot(9, 0),  _slot(10, 30), P),
            (_slot(18, 0), _slot(20, 30), P),
        ],
        default=V,
    )

def diario_tri_summer() -> list[str]:
    """V 00-08, 22-24; P 10:30-13 and 19:30-21; C elsewhere in 08-22."""
    return _paint(
        [
            (_slot(8, 0),   _slot(22, 0), C),
            (_slot(10, 30), _slot(13, 0), P),
            (_slot(19, 30), _slot(21, 0), P),
        ],
        default=V,
    )

# --- Ciclo Semanal Bi-horário --------------------------------------------

def semanal_bi_weekday() -> list[str]:
    """Mon-Fri, both seasons: V 00-07, NV 07-24."""
    return _paint([(_slot(7), _slot(24), NV)], default=V)

def semanal_bi_saturday_winter() -> list[str]:
    return _paint(
        [
            (_slot(9, 30),  _slot(13, 0), NV),
            (_slot(18, 30), _slot(22, 0), NV),
        ],
        default=V,
    )

def semanal_bi_saturday_summer() -> list[str]:
    return _paint(
        [
            (_slot(9, 0),  _slot(14, 0), NV),
            (_slot(20, 0), _slot(22, 0), NV),
        ],
        default=V,
    )

def semanal_bi_sunday() -> list[str]:
    """Sunday is 24h Vazio, both seasons."""
    return [V] * SLOTS_PER_DAY

# --- Ciclo Semanal Tri-horário -------------------------------------------

def semanal_tri_weekday_winter() -> list[str]:
    """V 00-07; P 09:30-12 and 18:30-21; C fills the rest 07-24."""
    return _paint(
        [
            (_slot(7, 0),   _slot(24, 0), C),
            (_slot(9, 30),  _slot(12, 0), P),
            (_slot(18, 30), _slot(21, 0), P),
        ],
        default=V,
    )

def semanal_tri_weekday_summer() -> list[str]:
    """V 00-07; P 09:15-12:15 (single block); C fills the rest 07-24."""
    return _paint(
        [
            (_slot(7, 0),  _slot(24, 0),  C),
            (_slot(9, 15), _slot(12, 15), P),
        ],
        default=V,
    )

def semanal_tri_saturday_winter() -> list[str]:
    """Saturday has no Ponta. C 09:30-13 and 18:30-22; V elsewhere."""
    return _paint(
        [
            (_slot(9, 30),  _slot(13, 0), C),
            (_slot(18, 30), _slot(22, 0), C),
        ],
        default=V,
    )

def semanal_tri_saturday_summer() -> list[str]:
    return _paint(
        [
            (_slot(9, 0),  _slot(14, 0), C),
            (_slot(20, 0), _slot(22, 0), C),
        ],
        default=V,
    )

def semanal_tri_sunday() -> list[str]:
    return [V] * SLOTS_PER_DAY


# ---------------------------------------------------------------------------
# ERSE top-level
# ---------------------------------------------------------------------------

## @brief Assemble the complete ERSE tariff matrix.
#  @return Nested dict: `{cycle: {season: {day_type: [96 labels]}}}`.
#          Bi-hourly cycles use `{V, NV}`; tri-hourly use `{V, C, P}`.
def build_erse_dataset() -> dict:
    """Return the full ERSE tariff matrix (pure, no I/O)."""
    bi_d    = diario_bi()
    tri_d_w = diario_tri_winter()
    tri_d_s = diario_tri_summer()
    bi_semwd = semanal_bi_weekday()

    return {
        "CICLO-DIARIO BI": {
            "WINTER": {"WEEKDAY": bi_d, "SATURDAY": bi_d, "SUNDAY": bi_d},
            "SUMMER": {"WEEKDAY": bi_d, "SATURDAY": bi_d, "SUNDAY": bi_d},
        },
        "CICLO-DIARIO TRI": {
            "WINTER": {"WEEKDAY": tri_d_w, "SATURDAY": tri_d_w, "SUNDAY": tri_d_w},
            "SUMMER": {"WEEKDAY": tri_d_s, "SATURDAY": tri_d_s, "SUNDAY": tri_d_s},
        },
        "CICLO-SEMANAL BI": {
            "WINTER": {
                "WEEKDAY":  bi_semwd,
                "SATURDAY": semanal_bi_saturday_winter(),
                "SUNDAY":   semanal_bi_sunday(),
            },
            "SUMMER": {
                "WEEKDAY":  bi_semwd,
                "SATURDAY": semanal_bi_saturday_summer(),
                "SUNDAY":   semanal_bi_sunday(),
            },
        },
        "CICLO-SEMANAL TRI": {
            "WINTER": {
                "WEEKDAY":  semanal_tri_weekday_winter(),
                "SATURDAY": semanal_tri_saturday_winter(),
                "SUNDAY":   semanal_tri_sunday(),
            },
            "SUMMER": {
                "WEEKDAY":  semanal_tri_weekday_summer(),
                "SATURDAY": semanal_tri_saturday_summer(),
                "SUNDAY":   semanal_tri_sunday(),
            },
        },
    }


## @brief Shape-check an ERSE matrix; raises AssertionError on the first violation.
#  @param data Output of build_erse_dataset() (or a file just read from disk).
#  @throws AssertionError When a leaf is the wrong length or contains
#                         labels outside the cycle's allowed vocabulary.
def validate_erse_dataset(data: dict) -> None:
    """Assert shape invariants; raise AssertionError on violation."""
    for cycle, seasons in data.items():
        allowed = {V, NV} if "BI" in cycle else {V, C, P}
        for season, days in seasons.items():
            for day, vec in days.items():
                assert len(vec) == SLOTS_PER_DAY, (
                    f"{cycle}/{season}/{day} length={len(vec)} (want 96)"
                )
                bad = set(vec) - allowed
                assert not bad, f"{cycle}/{season}/{day} has bad labels {bad}"


## @brief Build, validate, and atomically persist erse.data.
#  @param config Config dict from load_config().
#  @return True on success, False on any exception (logged, never re-raised).
def write_erse(config: dict) -> bool:
    """Build, validate, and atomically persist erse.data. Returns success."""
    try:
        out_dir = resolve_output_dir(config)
        target  = out_dir / config["erse"]["output_file"]

        data = build_erse_dataset()
        validate_erse_dataset(data)
        _atomic_write_json(target, data, pretty=True)

        logging.info("ERSE tariff matrix written -> %s", target)
        return True
    except Exception:
        logging.exception("Failed to write ERSE data")
        return False


# ---------------------------------------------------------------------------
# Company tariffs
# ---------------------------------------------------------------------------

# Per-supplier reference tariffs in EUR/kWh, by tariff cycle. The base SIMPLE
# rate per supplier reflects their relative position in the market (Luzboa
# cheapest, EDP most expensive). Cycle variants are derived from the SIMPLE
# rate using fixed multipliers that approximate the typical Portuguese retail
# spread. Values are stored as strings so trailing-zero precision survives
# JSON round-trips.
#
# These numbers are NOT taken from public rate cards — retail tariffs in
# Portugal aren't published in machine-readable form. They are plausible
# stand-ins. Update them manually when better data becomes available.

COMPANY_BASE_RATES = {
    # supplier:        SIMPLE rate (EUR/kWh)
    "Luzboa":          0.155,
    "Coopérnico":      0.158,
    "Goldenergy":      0.162,
    "Iberdrola":       0.167,
    "EDP Comercial":   0.172,
}

# Multipliers applied to each supplier's SIMPLE rate to produce the cycle-
# specific rates. VALLEY is cheaper, PEAK more expensive.
CYCLE_RATIOS = {
    "BI-VALLEY":    0.55,
    "BI-PEAK":      1.15,
    "TRI-VALLEY":   0.50,
    "TRI-SHOULDER": 1.05,
    "TRI-PEAK":     1.30,
}

CYCLE_KEYS = ["SIMPLE", "BI-PEAK", "BI-VALLEY",
              "TRI-PEAK", "TRI-SHOULDER", "TRI-VALLEY"]


## @brief Compute the per-supplier × per-cycle tariff table.
#  @return `{supplier: {cycle: "0.NNNN"}}` — values are 4-decimal-place strings,
#          one per cycle in CYCLE_KEYS order.
def build_company_dataset() -> dict:
    """Return the supplier → cycle → tariff string table. Pure, no I/O."""
    out = {}
    for name, base in COMPANY_BASE_RATES.items():
        row = {"SIMPLE": f"{base:.4f}"}
        for cycle, ratio in CYCLE_RATIOS.items():
            row[cycle] = f"{base * ratio:.4f}"
        # Reorder keys to match CYCLE_KEYS for stable file output
        out[name] = {k: row[k] for k in CYCLE_KEYS}
    return out


## @brief Shape-check a company tariff table; raises on the first violation.
#  @param data Output of build_company_dataset() (or a file read from disk).
#  @throws AssertionError On empty tables, missing/extra cycles,
#                         non-string values, or implausible numeric ranges.
def validate_company_dataset(data: dict) -> None:
    """Assert shape invariants; raise AssertionError on violation."""
    assert data, "company dataset is empty"
    expected_keys = set(CYCLE_KEYS)
    for name, row in data.items():
        assert isinstance(name, str) and name, f"bad supplier name {name!r}"
        got = set(row.keys())
        assert got == expected_keys, \
            f"{name}: cycles {got - expected_keys or expected_keys - got} mismatch"
        for cycle, val in row.items():
            assert isinstance(val, str), \
                f"{name}/{cycle}: value must be a string (got {type(val).__name__})"
            try:
                num = float(val)
            except ValueError:
                raise AssertionError(f"{name}/{cycle}: '{val}' is not numeric")
            assert 0 < num < 1, \
                f"{name}/{cycle}: {num} EUR/kWh outside sane range (0, 1)"


## @brief Build, validate, and atomically persist comp.data.
#  @param config Config dict from load_config().
#  @return True on success, False on any exception (logged, never re-raised).
def write_company(config: dict) -> bool:
    """Build, validate, and atomically persist comp.data. Returns success."""
    try:
        out_dir = resolve_output_dir(config)
        target  = out_dir / config["company"]["output_file"]
        data = build_company_dataset()
        validate_company_dataset(data)
        _atomic_write_json(target, data, pretty=True)
        logging.info("Company tariffs written (%d suppliers) -> %s",
                     len(data), target)
        return True
    except Exception:
        logging.exception("Failed to write company data")
        return False


# ---------------------------------------------------------------------------
# OMIE
# ---------------------------------------------------------------------------

def _hourly_to_96_slots(hourly_prices: Iterable) -> Optional[list[float]]:
    """Expand a list of hourly prices into exactly 96 quarter-hour slots.

    DST handling is driven by input length:
      * 24 valid entries  -> expand 1:4 directly
      * 23 valid entries  -> expand 1:4 (92 slots) then pad tail to 96
      * 25 valid entries  -> expand 1:4 (100 slots) then truncate tail to 96
      * other lengths     -> best-effort pad/truncate + WARNING

    `None` and NaN entries are skipped before counting — they represent
    "hour doesn't exist this day" (e.g. 03:00 on spring-forward day).

    Returns `None` only when zero valid entries remain.
    """
    clean = []
    for h in hourly_prices:
        if h is None:
            continue
        if isinstance(h, float) and math.isnan(h):
            continue
        clean.append(float(h))

    if not clean:
        return None

    if len(clean) not in (23, 24, 25):
        logging.warning(
            "Unexpected hour count %d (want 23/24/25). Best-effort expansion.",
            len(clean),
        )

    slots = []
    for p in clean:
        slots.extend([p] * SLOTS_PER_HOUR)

    if len(slots) < SLOTS_PER_DAY:
        slots.extend([slots[-1]] * (SLOTS_PER_DAY - len(slots)))
    elif len(slots) > SLOTS_PER_DAY:
        slots = slots[:SLOTS_PER_DAY]
    return slots


def _fetch_omie_window(date_ini: dt.date, date_end: dt.date):
    """Single request for a date window. Returns a DataFrame or None."""
    if OMIEMarginalPriceFileImporter is None:
        logging.error("OMIEData library not installed. `pip install OMIEData`")
        return None
    if pd is None:
        logging.error("pandas not installed. `pip install pandas`")
        return None

    ini = dt.datetime.combine(date_ini, dt.time.min)
    end = dt.datetime.combine(date_end, dt.time.min)
    try:
        df = OMIEMarginalPriceFileImporter(
            date_ini=ini, date_end=end,
        ).read_to_dataframe(verbose=False)
    except Exception as e:
        logging.warning("OMIE fetch failed for [%s, %s]: %s", date_ini, date_end, e)
        return None

    if df is None or df.empty:
        return None

    # Normalise DATE column for downstream day extraction
    df["DATE"] = pd.to_datetime(df["DATE"])
    df.sort_values(by="DATE", inplace=True)
    return df


def _extract_day(df_pt, target_date: dt.date) -> Optional[list[float]]:
    """Pull one day's 96-slot vector out of an already-filtered Portugal DF.

    Returns None when the target date is not present (typical for D+1 before
    OMIE's ~13:00 CET publication) or when the row has no valid hourly data.
    """
    df_day = df_pt[df_pt["DATE"].dt.date == target_date]
    if df_day.empty:
        return None

    row = df_day.iloc[0]
    hour_cols = sorted(
        (c for c in df_pt.columns if c.startswith("H") and c[1:].isdigit()),
        key=lambda c: int(c[1:]),
    )
    hourly = [row[c] for c in hour_cols]
    return _hourly_to_96_slots(hourly)


OMIE_HISTORY_DAYS = 5     # -5..-1 in omie.data (per spec)


## @brief Fetch OMIE prices for a 7-day window and write `omie.data` + `minmax_omie.data`.
#  @param config Config dict from load_config().
#  @return True on success, False if the window fetch failed or today's row
#          was missing from the OMIE response. History days missing from
#          the response are zero-filled (warning logged) but do not fail.
def write_omie(config: dict) -> bool:
    """Fetch OMIE prices and write two files atomically.

    Writes:
      * ``omie.data`` — rolling 7-day window keyed by relative day offset:

            {
              "-5": [...96 floats...],   # 5 days ago
              ...
              "-1": [...96 floats...],   # yesterday
              "0":  [...96 floats...],   # today
              "+1": [...96 floats...]    # tomorrow (zeros if unpublished)
            }

        Today's data is mandatory; absence aborts the run with no files
        touched. History days that didn't come back in the OMIE response
        are zero-filled and a warning is logged. "+1" is always written;
        zero-filled before OMIE's ~13:00 CET D+1 publication.

      * ``minmax_omie.data`` — ``{"min": float, "max": float}`` over the
        past ``minmax_window_days`` (default 7, excluding today and
        tomorrow).

    One HTTP request covers the whole window (T-N .. T+1).
    """
    out_dir      = resolve_output_dir(config)
    omie_cfg     = config["omie"]
    omie_path    = out_dir / omie_cfg["output_file"]
    minmax_path  = out_dir / omie_cfg["minmax_file"]
    minmax_days  = int(omie_cfg.get("minmax_window_days", 7))

    today    = dt.date.today()
    tomorrow = today + dt.timedelta(days=1)
    # Fetch wide enough to cover both omie.data history and the minmax window
    fetch_start = today - dt.timedelta(days=max(OMIE_HISTORY_DAYS, minmax_days))

    df = _fetch_omie_window(fetch_start, tomorrow)
    if df is None:
        logging.error("No OMIE data returned for [%s, %s].", fetch_start, tomorrow)
        return False

    df_pt = df[df["CONCEPT"] == "PRICE_PT"]
    if df_pt.empty:
        logging.error("OMIE response contained no PRICE_PT rows.")
        return False

    # Today — mandatory.
    today_vec = _extract_day(df_pt, today)
    if today_vec is None:
        logging.error("Today's (%s) OMIE prices are not in the response.", today)
        return False

    window: dict[str, list[float]] = {}
    missing_history = []

    # History: -5..-1
    for offset in range(OMIE_HISTORY_DAYS, 0, -1):
        d = today - dt.timedelta(days=offset)
        vec = _extract_day(df_pt, d)
        if vec is None:
            window[f"-{offset}"] = [0.0] * SLOTS_PER_DAY
            missing_history.append(d.isoformat())
        else:
            window[f"-{offset}"] = vec

    # Today
    window["0"] = today_vec

    # Tomorrow
    tomorrow_vec = _extract_day(df_pt, tomorrow)
    if tomorrow_vec is None:
        window["+1"] = [0.0] * SLOTS_PER_DAY
        tomorrow_status = "zero-filled (D+1 not yet published)"
    else:
        window["+1"] = tomorrow_vec
        tomorrow_status = "D+1 available"

    if missing_history:
        logging.warning(
            "omie.data: %d historical day(s) zero-filled (missing from response): %s",
            len(missing_history), ", ".join(missing_history),
        )

    _atomic_write_json(omie_path, window)
    logging.info(
        "omie.data written (%d days: %s; %s) -> %s",
        len(window), ", ".join(sorted(window.keys(), key=lambda k: int(k))),
        tomorrow_status, omie_path,
    )

    # Minmax over the past minmax_days (excluding today and tomorrow).
    past_prices = []
    for offset in range(1, minmax_days + 1):
        d = today - dt.timedelta(days=offset)
        vec = _extract_day(df_pt, d)
        if vec is not None:
            past_prices.extend(vec)

    if past_prices:
        minmax = {"min": min(past_prices), "max": max(past_prices)}
        _atomic_write_json(minmax_path, minmax)
        logging.info(
            "minmax_omie.data: min=%.2f max=%.2f over %d days -> %s",
            minmax["min"], minmax["max"],
            len(past_prices) // SLOTS_PER_DAY, minmax_path,
        )
    else:
        logging.warning(
            "minmax_omie.data: no past-week data available; writing zeros.")
        _atomic_write_json(minmax_path, {"min": 0.0, "max": 0.0})

    return True


# ---------------------------------------------------------------------------
# Atomic JSON I/O
# ---------------------------------------------------------------------------

def _atomic_write_json(path: Path, payload, *, pretty: bool = False) -> None:
    """Write JSON to `path.tmp` then rename into place.

    The rename is POSIX-atomic, so readers of `path` never see a partial
    file — they either see the previous version or the new one.
    """
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        if pretty:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        else:
            json.dump(payload, f)
    tmp.replace(path)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _setup_logging(config: dict, verbose: bool) -> None:
    out_dir = resolve_output_dir(config)
    log_path = out_dir / config.get("log_file", "fetch.log")
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_path, encoding="utf-8"),
        ],
    )


## @brief CLI entry-point. Parses args, loads config, dispatches the
#         requested writers, exits 0 on success or 1 on any failure.
#  @param argv Optional argv list (test seam); defaults to sys.argv.
def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="PriceWiz data-fetch block (one-shot).")
    parser.add_argument("--config", type=Path, default=None,
                        help="Path to config.json (default: auto-discover).")
    only = parser.add_mutually_exclusive_group()
    only.add_argument("--erse-only", action="store_true",
                      help="Only regenerate the ERSE tariff matrix.")
    only.add_argument("--omie-only", action="store_true",
                      help="Only refresh OMIE data.")
    only.add_argument("--company-only", action="store_true",
                      help="Only regenerate the company tariff table.")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    config = load_config(args.config)
    _setup_logging(config, args.verbose)

    any_only = args.erse_only or args.omie_only or args.company_only
    results = []
    if args.erse_only or not any_only:
        results.append(write_erse(config))
    if args.company_only or not any_only:
        results.append(write_company(config))
    if args.omie_only or not any_only:
        results.append(write_omie(config))

    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()