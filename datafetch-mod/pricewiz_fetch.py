#!/usr/bin/env python3
## @file pricewiz_fetch.py
#  @brief PriceWiz Data Fetch block — populates `~/.pricewiz/` with the
#         lookup tables the Calculation block memory-maps.
#  @author António Miguel Ferreira da Silva (up202204868)
#  @see CONSUMER_GUIDE.md  Quick reference for downstream block authors.
#  @see API_REFERENCE.md   Detailed function-level reference.
"""
PriceWiz - Data Fetch Block

Populates ~/.pricewiz/ with three files:
  erse.data     ERSE tariff matrix (96 slots per leaf).
  omie.data     OMIE prices, rolling 7-day window keyed "-5".."+1".
  comp.data     Per-supplier reference tariffs by cycle.

CLI:
  python pricewiz_fetch.py [--erse-only|--omie-only|--company-only]
                           [--config PATH] [-v]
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
                OMIEMarginalPriceFileImporter)
except ImportError:
        OMIEMarginalPriceFileImporter = None


# --- constants -----------------------------------------------------------
SLOTS_PER_DAY = 96
SLOTS_PER_HOUR = 4
OMIE_HISTORY_DAYS = 5
V, NV, C, P = "V", "NV", "C", "P"

DEFAULT_CONFIG = {
        "output_folder": "~/.pricewiz",
        "log_file": "fetch.log",
        "erse": {"output_file": "erse.data"},
        "omie": {"output_file": "omie.data"},
        "company": {"output_file": "comp.data"},
}

## @brief ERSE schedule table.
#  Each leaf maps to a list of (start_h, start_m, end_h, end_m, label) tuples
#  that override a default base label. Half-open intervals; later entries win.
ERSE_SCHEDULES = {
        ("CICLO-DIARIO BI", "WINTER", "WEEKDAY"): (V, [(8, 0, 22, 0, NV)]),
        ("CICLO-DIARIO TRI", "WINTER", "WEEKDAY"): (V, [
                (8, 0, 22, 0, C), (9, 0, 10, 30, P), (18, 0, 20, 30, P)]),
        ("CICLO-DIARIO TRI", "SUMMER", "WEEKDAY"): (V, [
                (8, 0, 22, 0, C), (10, 30, 13, 0, P), (19, 30, 21, 0, P)]),
        ("CICLO-SEMANAL BI", "WINTER", "WEEKDAY"): (V, [(7, 0, 24, 0, NV)]),
        ("CICLO-SEMANAL BI", "WINTER", "SATURDAY"): (V, [
                (9, 30, 13, 0, NV), (18, 30, 22, 0, NV)]),
        ("CICLO-SEMANAL BI", "SUMMER", "SATURDAY"): (V, [
                (9, 0, 14, 0, NV), (20, 0, 22, 0, NV)]),
        ("CICLO-SEMANAL TRI", "WINTER", "WEEKDAY"): (V, [
                (7, 0, 24, 0, C), (9, 30, 12, 0, P), (18, 30, 21, 0, P)]),
        ("CICLO-SEMANAL TRI", "SUMMER", "WEEKDAY"): (V, [
                (7, 0, 24, 0, C), (9, 15, 12, 15, P)]),
        ("CICLO-SEMANAL TRI", "WINTER", "SATURDAY"): (V, [
                (9, 30, 13, 0, C), (18, 30, 22, 0, C)]),
        ("CICLO-SEMANAL TRI", "SUMMER", "SATURDAY"): (V, [
                (9, 0, 14, 0, C), (20, 0, 22, 0, C)]),
}

## @brief Per-supplier base SIMPLE-rate seeds (EUR/kWh).
COMPANY_BASE_RATES = {
        "Luzboa": 0.155, "Coopérnico": 0.158, "Goldenergy": 0.162,
        "Iberdrola": 0.167, "EDP Comercial": 0.172,
}
## @brief Multipliers from SIMPLE to each cycle-specific rate.
CYCLE_RATIOS = {
        "BI-VALLEY": 0.55, "BI-PEAK": 1.15,
        "TRI-VALLEY": 0.50, "TRI-SHOULDER": 1.05, "TRI-PEAK": 1.30,
}
CYCLE_KEYS = ["SIMPLE", "BI-PEAK", "BI-VALLEY",
              "TRI-PEAK", "TRI-SHOULDER", "TRI-VALLEY"]


# --- helpers -------------------------------------------------------------
def _slot(h: int, m: int = 0) -> int:
        return h * SLOTS_PER_HOUR + m // 15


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


# --- ERSE ----------------------------------------------------------------
def _paint(default: str, intervals) -> list[str]:
        vec = [default] * SLOTS_PER_DAY
        for sh, sm, eh, em, lbl in intervals:
                for i in range(_slot(sh, sm), _slot(eh, em)):
                        vec[i] = lbl
        return vec


## @brief Build the full ERSE matrix from the ERSE_SCHEDULES table.
def build_erse_dataset() -> dict:
        # Aliasing: omitted leaves inherit per ERSE BTN regulations.
        sun_v = [V] * SLOTS_PER_DAY
        diario_bi_vec = _paint(*ERSE_SCHEDULES[("CICLO-DIARIO BI", "WINTER", "WEEKDAY")])

        def _resolve(cycle, season, day):
                if cycle == "CICLO-DIARIO BI":
                        return diario_bi_vec
                if cycle == "CICLO-DIARIO TRI":
                        return _paint(*ERSE_SCHEDULES[(cycle, season, "WEEKDAY")])
                if day == "SUNDAY":
                        return sun_v
                if cycle == "CICLO-SEMANAL BI" and day == "WEEKDAY":
                        return _paint(*ERSE_SCHEDULES[(cycle, "WINTER", "WEEKDAY")])
                return _paint(*ERSE_SCHEDULES[(cycle, season, day)])

        cycles = ("CICLO-DIARIO BI", "CICLO-DIARIO TRI",
                  "CICLO-SEMANAL BI", "CICLO-SEMANAL TRI")
        return {c: {s: {d: _resolve(c, s, d)
                        for d in ("WEEKDAY", "SATURDAY", "SUNDAY")}
                    for s in ("WINTER", "SUMMER")} for c in cycles}


## @brief Shape-check an ERSE matrix; raises AssertionError on violation.
def validate_erse_dataset(data: dict) -> None:
        for cycle, seasons in data.items():
                allowed = {V, NV} if "BI" in cycle else {V, C, P}
                for season, days in seasons.items():
                        for day, vec in days.items():
                                tag = f"{cycle}/{season}/{day}"
                                assert len(vec) == SLOTS_PER_DAY, tag
                                bad = set(vec) - allowed
                                assert not bad, f"{tag}: {bad}"


## @brief Build, validate, and atomically persist erse.data.
def write_erse(config: dict) -> bool:
        try:
                data = build_erse_dataset()
                validate_erse_dataset(data)
                target = resolve_output_dir(config) / config["erse"]["output_file"]
                _atomic_write_json(target, data, pretty=True)
                logging.info("erse.data written -> %s", target)
                return True
        except Exception:
                logging.exception("Failed to write ERSE data")
                return False


# --- Company tariffs -----------------------------------------------------
## @brief Build the per-supplier × per-cycle tariff table (4-decimal strings).
def build_company_dataset() -> dict:
        out = {}
        for name, base in COMPANY_BASE_RATES.items():
                row = {"SIMPLE": f"{base:.4f}"}
                for cycle, ratio in CYCLE_RATIOS.items():
                        row[cycle] = f"{base * ratio:.4f}"
                out[name] = {k: row[k] for k in CYCLE_KEYS}
        return out


## @brief Shape-check a company tariff table; raises on the first violation.
def validate_company_dataset(data: dict) -> None:
        assert data, "company dataset is empty"
        for name, row in data.items():
                assert set(row.keys()) == set(CYCLE_KEYS), f"{name}: cycles mismatch"
                for cycle, val in row.items():
                        assert isinstance(val, str), f"{name}/{cycle}: not a string"
                        try:
                                num = float(val)
                        except ValueError:
                                raise AssertionError(f"{name}/{cycle}: '{val}' not numeric")
                        assert 0 < num < 1, f"{name}/{cycle}: {num} out of range"


## @brief Build, validate, and atomically persist comp.data.
def write_company(config: dict) -> bool:
        try:
                data = build_company_dataset()
                validate_company_dataset(data)
                target = resolve_output_dir(config) / config["company"]["output_file"]
                _atomic_write_json(target, data, pretty=True)
                logging.info("comp.data written (%d suppliers) -> %s", len(data), target)
                return True
        except Exception:
                logging.exception("Failed to write company data")
                return False


# --- OMIE ----------------------------------------------------------------
def _hourly_to_96_slots(hourly: Iterable) -> Optional[list[float]]:
        clean = [float(h) for h in hourly
                 if h is not None and not (isinstance(h, float) and math.isnan(h))]
        if not clean:
                return None
        slots = [p for h in clean for p in [h] * SLOTS_PER_HOUR]
        if len(slots) < SLOTS_PER_DAY:
                slots.extend([slots[-1]] * (SLOTS_PER_DAY - len(slots)))
        return slots[:SLOTS_PER_DAY]


def _fetch_omie_window(date_ini: dt.date, date_end: dt.date):
        if OMIEMarginalPriceFileImporter is None or pd is None:
                logging.error("OMIEData/pandas not installed")
                return None
        ini = dt.datetime.combine(date_ini, dt.time.min)
        end = dt.datetime.combine(date_end, dt.time.min)
        try:
                df = OMIEMarginalPriceFileImporter(
                        date_ini=ini, date_end=end).read_to_dataframe(verbose=False)
        except Exception as e:
                logging.warning("OMIE fetch failed [%s, %s]: %s", date_ini, date_end, e)
                return None
        if df is None or df.empty:
                return None
        df["DATE"] = pd.to_datetime(df["DATE"])
        return df.sort_values(by="DATE")


def _extract_day(df_pt, target_date: dt.date) -> Optional[list[float]]:
        df_day = df_pt[df_pt["DATE"].dt.date == target_date]
        if df_day.empty:
                return None
        row = df_day.iloc[0]
        cols = sorted((c for c in df_pt.columns if c.startswith("H") and c[1:].isdigit()),
                      key=lambda c: int(c[1:]))
        return _hourly_to_96_slots([row[c] for c in cols])


## @brief Fetch OMIE prices and write the 7-day rolling window omie.data.
def write_omie(config: dict) -> bool:
        today = dt.date.today()
        tomorrow = today + dt.timedelta(days=1)
        df = _fetch_omie_window(today - dt.timedelta(days=OMIE_HISTORY_DAYS), tomorrow)
        if df is None:
                logging.error("No OMIE data returned")
                return False
        df_pt = df[df["CONCEPT"] == "PRICE_PT"]
        today_vec = _extract_day(df_pt, today) if not df_pt.empty else None
        if today_vec is None:
                logging.error("Today's (%s) OMIE prices are not in the response", today)
                return False
        zeros = [0.0] * SLOTS_PER_DAY
        history = [(o, _extract_day(df_pt, today - dt.timedelta(days=o)))
                   for o in range(OMIE_HISTORY_DAYS, 0, -1)]
        window = {f"-{o}": (v if v is not None else zeros) for o, v in history}
        missing = [(today - dt.timedelta(days=o)).isoformat() for o, v in history if v is None]
        tomorrow_vec = _extract_day(df_pt, tomorrow)
        window["0"] = today_vec
        window["+1"] = tomorrow_vec if tomorrow_vec is not None else zeros
        if missing:
                logging.warning("omie.data: zero-filled history days: %s", ", ".join(missing))
        target = resolve_output_dir(config) / config["omie"]["output_file"]
        _atomic_write_json(target, window)
        logging.info("omie.data written (D+1 %s) -> %s",
                     "available" if tomorrow_vec is not None else "zero-filled", target)
        return True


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


## @brief CLI entry-point: parse args, dispatch writers, exit 0/1.
def main(argv=None) -> None:
        ap = argparse.ArgumentParser(description="PriceWiz data-fetch block (one-shot).")
        ap.add_argument("--config", type=Path, default=None)
        only = ap.add_mutually_exclusive_group()
        for flag in ("--erse-only", "--omie-only", "--company-only"):
                only.add_argument(flag, action="store_true")
        ap.add_argument("-v", "--verbose", action="store_true")
        args = ap.parse_args(argv)
        config = load_config(args.config)
        _setup_logging(config, args.verbose)
        any_only = args.erse_only or args.omie_only or args.company_only
        writers = [(args.erse_only, write_erse), (args.company_only, write_company),
                   (args.omie_only, write_omie)]
        results = [w(config) for selected, w in writers if selected or not any_only]
        sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
        main()