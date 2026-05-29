#!/usr/bin/env python3
## @file pricewiz_fetch.py
#  @brief PriceWiz Data Fetch block — populates `~/.pricewiz/` with the
#         lookup tables the Calculation block memory-maps.
#  @author António Miguel Ferreira da Silva (up202204868)
#  @see CONSUMER_GUIDE.md  Quick reference for downstream block authors.
#  @see API_REFERENCE.md   Detailed function-level reference.
"""
PriceWiz - Data Fetch Block

Populates ~/.pricewiz/ with the following files:
  erse.data           ERSE tariff matrix (96 slots per leaf).
  omie.data           OMIE prices, rolling 7-day window keyed "-5".."+1".
  comp.data           Per-supplier reference tariffs by cycle.
  profile.data        E-REDES consumption profile, keyed "dd/mm/yyyy" ->
                      96-slot quarter-hour vector (dimensionless BTN
                      coefficients). Built from the bundled workbook.
  weather.data        Three-day Open-Meteo bundle at 15-min resolution
                      (96 slots per day, keyed "0"/"+1"/"+2"): `ghi`, `dni`,
                      `air_temp`, `weather_code` (untranslated WMO), plus
                      per-day `sunset`. Keyless.
  co2.data            Latest grid carbon intensity (gCO2eq/kWh) per zone from
                      Electricity Maps. Only written when
                      ELECTRICITYMAPS_API_KEY is set.
  future_eolic.data   Next-24h hourly wind generation forecast (MW).
  future_solar.data   Next-24h hourly solar generation forecast (MW).
  past_<type>.data    One year of hourly actual generation per PSR category.

CLI:
  python pricewiz_fetch.py [--erse-only|--omie-only|--company-only
                            |--weather-only|--co2-only|--profile-only
                            |--entsoe-future-only|--entsoe-past-only]
                           [--delete-profile-source] [--config PATH] [-v]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import math
import os
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Iterable, Optional

try:
        import pandas as pd
except ImportError:
        pd = None
try:
        import requests
except ImportError:
        requests = None
try:
        import openpyxl
except ImportError:
        openpyxl = None


# --- constants -----------------------------------------------------------
SLOTS_PER_DAY = 96
SLOTS_PER_HOUR = 4
OMIE_HISTORY_DAYS = 5
V, NV, C, P = "V", "NV", "C", "P"

# OMIE day-ahead marginal-price file (one .TXT per day).
OMIE_BASE_URL = "https://www.omie.es/sites/default/files/dados/"
# Row labels are Latin-1; match the accent-free prefix so decoding of
# "español"/"português" can never break the lookup.
OMIE_ES_PREFIX = "Precio marginal en el sistema espa"
OMIE_PT_PREFIX = "Precio marginal en el sistema portugu"

DEFAULT_CONFIG = {
        "output_folder": "~/.pricewiz",
        "log_file": "fetch.log",
        "erse": {"output_file": "erse.data"},
        "omie": {"output_file": "omie.data"},
        "company": {"output_file": "comp.data"},
        "weather": {
                "output_file": "weather.data",
        },
        "co2": {
                "output_file": "co2.data",
                "api_key_env": "ELECTRICITYMAPS_API_KEY",
                "zones": ["PT", "ES"],
        },
        "entsoe": {
                "api_key_env": "ENTSOE_API_KEY",
                "future_hours": 24,
                "past_days": 365,
                "future_eolic_file": "future_eolic.data",
                "future_solar_file": "future_solar.data",
                "past_prefix": "past_",
                "request_pause_seconds": 0.2,
        },
        "postalcode": {
                "input_file": "postalcode.data",
                "fallback_energy_profile": "../gui-mod/data/user_energy_profile.json",
        },
        "profile": {
                "input_file": "Perfil_Consumo_Injeção_E-REDES_2026.xlsx",
                "sheet": "2026",
                "output_file": "profile.data",
        },
}

# --- Open-Meteo / Electricity Maps / ENTSO-E -----------------------------
## @brief Postal-code -> lat/lon geocoder. We use Zippopotam first because
#  it is purpose-built for postal-code lookups and exact-matches the
#  Portuguese 4-digit prefix; Open-Meteo's geocoder is a city-name search
#  and silently returns a different country for short numeric strings.
ZIPPOPOTAM_URL_TEMPLATE = "https://api.zippopotam.us/{country}/{prefix}"
OPEN_METEO_GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ELECTRICITYMAPS_LATEST_URL = "https://api.electricitymap.org/v3/carbon-intensity/latest"

ENTSOE_BASE_URL = "https://web-api.tp.entsoe.eu/api"
## @brief Bidding-zone EIC for Portugal (REN). Portuguese postal codes are
#  all `NNNN-NNN` so a postcode that parses as Portuguese maps here. Spain
#  (10YES-REE------0) and other zones can be added when the GUI grows
#  multi-country support.
ENTSOE_EIC_PORTUGAL = "10YPT-REN------W"

## @brief ENTSO-E PSR (Production-Source-Resource) code -> output token used
#  in `past_<type>.data` filenames. Multiple PSR codes can fan into one
#  token; values are summed across all source PSRs for that token before
#  writing. Codes not in this map are written to `past_other.data`.
ENTSOE_PSR_TO_TYPE = {
        "B01": "biomass",
        "B02": "coal",            # Fossil Brown coal/Lignite
        "B03": "gas",             # Fossil Coal-derived gas
        "B04": "gas",             # Fossil Gas
        "B05": "coal",            # Fossil Hard coal
        "B06": "oil",             # Fossil Oil
        "B07": "oil",             # Fossil Oil shale
        "B08": "peat",
        "B09": "geothermal",
        "B10": "hydric",          # Hydro Pumped Storage
        "B11": "hydric",          # Hydro Run-of-river
        "B12": "hydric",          # Hydro Water Reservoir
        "B13": "marine",
        "B14": "nuclear",
        "B15": "other_renewable",
        "B16": "solar",
        "B17": "waste",
        "B18": "eolic",           # Wind Offshore
        "B19": "eolic",           # Wind Onshore
        "B20": "other",
}

## @brief Required `past_<type>.data` files (always produced when ENTSO-E
#  reports any data for the zone, even if 0 MW). Other PSR types are emitted
#  only when their bidding-zone reports them.
ENTSOE_REQUIRED_TYPES = ("eolic", "solar", "hydric", "coal")

ENTSOE_NS = {"ns": "urn:iec62325.351:tc57wg16:451-6:generationdocument:3:0"}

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
#  Plausible stand-ins (not public rate cards), kept in ascending order so
#  the generated dataset's supplier ordering stays price-monotonic.
COMPANY_BASE_RATES = {
        "Alfa Energia": 0.149, "SU Eletricidade": 0.153,
        "Coopérnico": 0.158, "Galp": 0.160, "Goldenergy": 0.162,
        "Repsol": 0.164, "Iberdrola": 0.167, "Endesa": 0.169,
        "EDP Comercial": 0.172, "MEO Energia": 0.175,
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
## @brief Map a day's raw OMIE price list onto exactly 96 quarter-hour slots.
#  OMIE moved the day-ahead market to 15-minute resolution: a normal day now
#  has 96 values that map 1:1 onto the 96 slots. Legacy hourly files (and DST
#  short/long days) arrive at ~24-value resolution and are upsampled ×4. The
#  cutover is length-driven — anything already sub-hourly is taken
#  slot-for-slot, so we never quadruplicate genuine 15-minute data.
def _hourly_to_96_slots(values: Iterable) -> Optional[list[float]]:
        clean = [float(h) for h in values
                 if h is not None and not (isinstance(h, float) and math.isnan(h))]
        if not clean:
                return None
        if len(clean) > SLOTS_PER_DAY // 2:        # already quarter-hour (≈96)
                slots = list(clean)
        else:                                      # hourly (≈24) → expand ×4
                slots = [p for h in clean for p in [h] * SLOTS_PER_HOUR]
        if len(slots) < SLOTS_PER_DAY:
                slots = slots + [slots[-1]] * (SLOTS_PER_DAY - len(slots))
        return slots[:SLOTS_PER_DAY]


## @brief Build the OMIE daily-file URL for one date.
def _omie_url(d: dt.date) -> str:
        stamp = f"{d.day:02d}_{d.month:02d}_{d.year:04d}"
        return (f"{OMIE_BASE_URL}AGNO_{d.year:04d}/MES_{d.month:02d}/TXT/"
                f"INT_PBC_EV_H_1_{stamp}_{stamp}.TXT")


## @brief Download one OMIE daily file; None on any HTTP/transport failure.
def _download_omie_txt(url: str) -> Optional[str]:
        if requests is None:
                logging.error("requests not installed; cannot fetch OMIE")
                return None
        try:
                r = requests.get(url, allow_redirects=True, timeout=30,
                                 headers={"User-Agent": "PriceWiz-fetch/2"})
        except Exception as e:
                logging.warning("OMIE download failed %s: %s", url, e)
                return None
        if r.status_code != 200 or not r.content:
                logging.warning("OMIE %s -> HTTP %s", url, r.status_code)
                return None
        r.encoding = "latin-1"          # OMIE serves ISO-8859-1
        return r.text


## @brief Parse the first price row whose label starts with *prefix*.
#  Returns the raw field list (24 legacy / 96 fifteen-minute), decimal-comma
#  aware. Empty trailing cells are dropped; never raises.
def _parse_price_row(text: str, prefix: str) -> Optional[list[float]]:
        for line in text.splitlines():
                cells = line.split(";")
                if not cells or not cells[0].strip().startswith(prefix):
                        continue
                out = []
                for c in cells[1:]:
                        c = c.strip()
                        if not c:
                                continue
                        try:
                                out.append(float(c.replace(",", ".")))
                        except ValueError:
                                continue
                return out or None
        return None


## @brief Fetch [date_ini, date_end] as a DataFrame (DATE, CONCEPT, H1…HN).
#  Replaces OMIEData, whose reader hard-truncates each row to the first 24
#  fields and so silently dropped 72 of every 96 fifteen-minute values.
def _fetch_omie_window(date_ini: dt.date, date_end: dt.date):
        if pd is None:
                logging.error("pandas not installed")
                return None
        rows = []
        d = date_ini
        while d <= date_end:
                text = _download_omie_txt(_omie_url(d))
                if text:
                        for concept, prefix in (("PRICE_SP", OMIE_ES_PREFIX),
                                                ("PRICE_PT", OMIE_PT_PREFIX)):
                                prices = _parse_price_row(text, prefix)
                                if prices:
                                        row = {"DATE": d, "CONCEPT": concept}
                                        row.update({f"H{i}": p
                                                    for i, p in enumerate(prices, 1)})
                                        rows.append(row)
                d += dt.timedelta(days=1)
        if not rows:
                logging.warning("OMIE: no data for [%s, %s]", date_ini, date_end)
                return None
        df = pd.DataFrame(rows)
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


# --- Postal code & location resolution -----------------------------------
## @brief Pull the user's postal code out of `postalcode.data`.
#  Accepts three on-disk shapes (in priority order):
#    1. A JSON object containing a "local" or "postalcode" key
#       (matches the GUI's energy-profile schema).
#    2. A JSON string, e.g. "4250-320".
#    3. Plain text whose first non-blank line is a postal code.
#  Falls back to `gui-mod/data/user_energy_profile.json` (via the
#  `fallback_energy_profile` config key) when the primary file is absent.
def _read_postal_code(config: dict) -> str:
        out_dir = resolve_output_dir(config)
        primary = out_dir / config["postalcode"]["input_file"]
        candidates: list[Path] = [primary]
        fallback = config["postalcode"].get("fallback_energy_profile")
        if fallback:
                # expanduser() first so a "~/..." fallback resolves to an
                # absolute home path; a leading "~" is not is_absolute(), so
                # without this it would be wrongly joined to the script dir.
                p = Path(fallback).expanduser()
                if not p.is_absolute():
                        p = (Path(__file__).resolve().parent / p).resolve()
                candidates.append(p)
        last_error: Optional[str] = None
        for path in candidates:
                if not path.is_file():
                        last_error = f"{path} not found"
                        continue
                try:
                        raw = path.read_text(encoding="utf-8").strip()
                except OSError as e:
                        last_error = f"{path}: cannot read ({e})"
                        continue
                if not raw:
                        last_error = f"{path}: empty"
                        continue
                value: Optional[str] = None
                try:
                        parsed = json.loads(raw)
                except ValueError:
                        value = raw.splitlines()[0].strip()
                else:
                        if isinstance(parsed, str):
                                value = parsed.strip()
                        elif isinstance(parsed, dict):
                                for k in ("postalcode", "postal_code", "local", "cep"):
                                        v = parsed.get(k)
                                        if isinstance(v, str) and v.strip():
                                                value = v.strip()
                                                break
                if not value:
                        last_error = f"{path}: no postal code field found"
                        continue
                if not _is_portuguese_postal(value):
                        last_error = (f"{path}: '{value}' does not match the "
                                      "Portuguese postal-code format NNNN-NNN")
                        continue
                logging.info("Resolved postal code %s from %s", value, path)
                return value
        raise RuntimeError(
                "Could not load a postal code. "
                f"Looked in: {', '.join(str(p) for p in candidates)}. "
                f"Last error: {last_error}. "
                "Write '0000-000' (or the user's profile JSON) to one of "
                "those paths before running weather/ENTSO-E fetchers.")


def _is_portuguese_postal(code: str) -> bool:
        if not isinstance(code, str) or len(code) != 8:
                return False
        if code[4] != "-":
                return False
        return code[:4].isdigit() and code[5:].isdigit()


## @brief Geocode a Portuguese postal code via Open-Meteo's free geocoder.
#  Returns (latitude, longitude). Open-Meteo geocoding doesn't require a key
#  and works against the postcode prefix; we issue the query with the full
#  postcode and `country=PT` so we always land in the right country even when
#  the prefix matches multiple regions worldwide.
def _geocode_via_zippopotam(prefix: str) -> Optional[tuple[float, float, str]]:
        if requests is None:
                return None
        url = ZIPPOPOTAM_URL_TEMPLATE.format(country="pt", prefix=prefix)
        try:
                r = requests.get(url, timeout=20,
                                 headers={"User-Agent": "PriceWiz-fetch/2"})
        except Exception as e:
                logging.warning("Zippopotam transport error: %s", e)
                return None
        if r.status_code == 404:
                return None
        if r.status_code != 200:
                logging.warning("Zippopotam HTTP %s for %s: %s",
                                r.status_code, prefix, r.text[:200])
                return None
        try:
                payload = r.json() or {}
        except ValueError:
                return None
        places = payload.get("places") or []
        if not places:
                return None
        place = places[0]
        try:
                lat = float(place.get("latitude"))
                lon = float(place.get("longitude"))
        except (TypeError, ValueError):
                return None
        name = place.get("place name") or prefix
        return lat, lon, name


def _geocode_via_open_meteo(name: str) -> Optional[tuple[float, float, str]]:
        if requests is None:
                return None
        params = {"name": name, "count": 10,
                  "country_code": "PT", "language": "en"}
        try:
                r = requests.get(OPEN_METEO_GEO_URL, params=params, timeout=20,
                                 headers={"User-Agent": "PriceWiz-fetch/2"})
        except Exception as e:
                logging.warning("Open-Meteo geocoder transport error: %s", e)
                return None
        if r.status_code != 200:
                return None
        payload = r.json() or {}
        pt_hits = [h for h in payload.get("results") or []
                   if (h.get("country_code") or h.get("country") or "")
                           .upper().startswith("PT")]
        if not pt_hits:
                return None
        hit = pt_hits[0]
        lat, lon = hit.get("latitude"), hit.get("longitude")
        if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
                return None
        return float(lat), float(lon), hit.get("name") or name


def _geocode_postal(code: str) -> tuple[float, float]:
        if requests is None:
                raise RuntimeError("requests not installed; cannot geocode")
        prefix = code.split("-", 1)[0]
        # Zippopotam expects the full NNNN-NNN form for Portugal; the
        # prefix-only form returns an empty object. Use the full code
        # first; if that misses (uncommon codes), fall back to Open-Meteo
        # with the prefix as a city name (it occasionally matches the
        # local concelho).
        zp = _geocode_via_zippopotam(code)
        if zp is not None:
                lat, lon, name = zp
                logging.info("Postal %s -> %s, PT (lat=%.4f lon=%.4f) via Zippopotam",
                             code, name, lat, lon)
                return lat, lon
        logging.warning("Zippopotam had no entry for %s; trying Open-Meteo "
                        "as fallback.", code)
        om = _geocode_via_open_meteo(prefix)
        if om is not None:
                lat, lon, name = om
                logging.info("Postal %s -> %s, PT (lat=%.4f lon=%.4f) via Open-Meteo",
                             code, name, lat, lon)
                return lat, lon
        raise RuntimeError(
                f"Could not geocode postal code '{code}'. "
                "Confirm the postal code is valid and that "
                "api.zippopotam.us / geocoding-api.open-meteo.com are "
                "reachable from this host.")


## @brief Resolve postal code -> lat/lon + ENTSO-E EIC bidding-zone code.
#  Currently Portugal-only (every Portuguese postcode maps to REN's zone).
def resolve_location(config: dict) -> dict:
        code = _read_postal_code(config)
        lat, lon = _geocode_postal(code)
        return {"postal_code": code, "lat": lat, "lon": lon,
                "eic": ENTSOE_EIC_PORTUGAL}


# --- Weather -------------------------------------------------------------
## @brief Extract the "HH:MM" portion of an Open-Meteo local timestamp such
#  as "2026-05-20T21:14". Returns None on unrecognised input.
def _hhmm(ts) -> Optional[str]:
        if not isinstance(ts, str):
                return None
        try:
                return dt.datetime.fromisoformat(ts).strftime("%H:%M")
        except ValueError:
                return None


## Open-Meteo `minutely_15` variable names mapped onto our schema keys.
## Single source of truth for both the request and the parser.
WEATHER_MINUTELY_FIELDS = (
        ("ghi",          "shortwave_radiation"),
        ("dni",          "direct_normal_irradiance"),
        ("air_temp",     "temperature_2m"),
        ("weather_code", "weather_code"),
)


## @brief Empty per-day weather day: four 96-slot vectors + sunset.
def _empty_weather_day() -> dict:
        out = {field: [None] * SLOTS_PER_DAY
               for field, _ in WEATHER_MINUTELY_FIELDS}
        out["sunset"] = None
        return out


## @brief Hit Open-Meteo's free forecast endpoint for 3 days of 15-min
#  irradiance, air temperature, WMO weather codes, plus per-day sunset.
#  Weather codes are emitted untranslated; the WMO-code -> enum mapping
#  lives in calc-mod's weather_icon().
def _open_meteo_forecast(lat: float, lon: float) -> dict:
        if requests is None:
                raise RuntimeError("requests not installed; cannot fetch weather")
        params = {
                "latitude": lat,
                "longitude": lon,
                "minutely_15": ",".join(om for _, om in WEATHER_MINUTELY_FIELDS),
                "daily": "sunset",
                "timezone": "auto",
                "forecast_days": 3,
        }
        r = requests.get(OPEN_METEO_FORECAST_URL, params=params, timeout=30,
                         headers={"User-Agent": "PriceWiz-fetch/2"})
        if r.status_code != 200:
                raise RuntimeError(
                        f"Open-Meteo forecast HTTP {r.status_code}: "
                        f"{r.text[:200]}")
        return r.json() or {}


## @brief Bin an Open-Meteo payload into 3 local-time days × 96 slots of
#  ghi/dni/air_temp/weather_code plus one sunset stamp per day. Entries
#  outside the three-day window are dropped; un-covered slots stay None so
#  consumers can distinguish "no data" from "zero" (e.g., night-time GHI).
def build_weather_dataset(payload: dict,
                          today: Optional[dt.date] = None) -> dict:
        if today is None:
                today = dt.date.today()
        days = {"0": _empty_weather_day(),
                "+1": _empty_weather_day(),
                "+2": _empty_weather_day()}
        # 15-min slot vectors.
        block = (payload or {}).get("minutely_15") or {}
        times = block.get("time") or []
        sources = {field: block.get(om) or []
                   for field, om in WEATHER_MINUTELY_FIELDS}
        for i, ts_str in enumerate(times):
                try:
                        ts = dt.datetime.fromisoformat(ts_str)
                except (TypeError, ValueError):
                        continue
                offset = (ts.date() - today).days
                if offset < 0 or offset > 2:
                        continue
                key = "0" if offset == 0 else f"+{offset}"
                slot = ts.hour * SLOTS_PER_HOUR + ts.minute // 15
                if not 0 <= slot < SLOTS_PER_DAY:
                        continue
                for field, vec in sources.items():
                        if i < len(vec) and isinstance(vec[i], (int, float)):
                                v = vec[i]
                                # WMO codes are integer-valued; keep numeric
                                # weather fields rounded to 2 decimals.
                                days[key][field][slot] = (
                                        int(v) if field == "weather_code"
                                        else round(float(v), 2))
        # Per-day sunset.
        daily = (payload or {}).get("daily") or {}
        daily_times = daily.get("time") or []
        sunsets = daily.get("sunset") or []
        for i, day_str in enumerate(daily_times):
                try:
                        day = dt.date.fromisoformat(day_str)
                except (TypeError, ValueError):
                        continue
                offset = (day - today).days
                if offset < 0 or offset > 2:
                        continue
                key = "0" if offset == 0 else f"+{offset}"
                if i < len(sunsets):
                        days[key]["sunset"] = _hhmm(sunsets[i])
        return {
                "issued_at": dt.datetime.now().isoformat(timespec="seconds"),
                "period_minutes": 15,
                "days": days,
        }


## @brief Shape-check a weather dataset; raises on first violation.
def validate_weather_dataset(data: dict) -> None:
        assert isinstance(data, dict), "weather dataset must be a dict"
        days = data.get("days")
        assert isinstance(days, dict), "weather.days must be a dict"
        for key in ("0", "+1", "+2"):
                assert key in days, f"weather.days missing offset {key!r}"
                for field, _ in WEATHER_MINUTELY_FIELDS:
                        vec = days[key].get(field)
                        assert isinstance(vec, list) and len(vec) == SLOTS_PER_DAY, \
                                f"weather.days[{key}].{field} must be {SLOTS_PER_DAY} entries"
                sunset = days[key].get("sunset")
                assert sunset is None or isinstance(sunset, str), \
                        f"weather.days[{key}].sunset must be string or null"


## @brief Build, validate, and atomically persist weather.data.
def write_weather(config: dict, location: Optional[dict] = None) -> bool:
        try:
                if location is None:
                        location = resolve_location(config)
                payload = _open_meteo_forecast(location["lat"], location["lon"])
                data = build_weather_dataset(payload)
                data["lat"] = location["lat"]
                data["lon"] = location["lon"]
                validate_weather_dataset(data)
                target = resolve_output_dir(config) / config["weather"]["output_file"]
                _atomic_write_json(target, data, pretty=True)
                covered = sum(1 for v in data["days"]["0"]["weather_code"]
                              if v is not None)
                logging.info("weather.data written (%d/%d slots covered "
                             "today) -> %s", covered, SLOTS_PER_DAY, target)
                return True
        except Exception:
                logging.exception("Failed to write weather data")
                return False


# --- Consumption profile (E-REDES) ---------------------------------------
## @brief Regex-free check that a cell holds an "HH:MM" interval label. The
#  optional trailing letter (e.g. "01:00a") marks the fall-back DST day's
#  repeated hour and is tolerated.
def _is_interval_label(value) -> bool:
        if not isinstance(value, str):
                return False
        parts = value.strip().rstrip("aA").split(":")
        return (len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit())


## @brief True when a label is the fall-back day's *repeated* hour ("01:00a").
def _is_repeated_interval(label: str) -> bool:
        return isinstance(label, str) and label.strip()[-1:].isalpha()


## @brief Map an E-REDES interval *end* label to its 0-based start slot.
#  The spreadsheet labels each quarter-hour by its closing edge: "00:15" is
#  the first slot, "24:00" the last. We shift back 15 min so the result lines
#  up with the pipeline-wide `slot = hour*4 + minute//15` start convention
#  (slot 0 = 00:00, slot 95 = 23:45). Returns None for an out-of-range label.
def _profile_slot(label: str) -> Optional[int]:
        h, m = (int(p) for p in label.strip().rstrip("aA").split(":"))
        end_minutes = h * 60 + m
        slot = (end_minutes - 15) // 15
        return slot if 0 <= slot < SLOTS_PER_DAY else None


## @brief Forward-then-back fill the Nones in a day vector in place. The only
#  expected gap is the spring-forward DST hour (local 01:00-01:59 does not
#  exist, so the workbook skips it); carrying the neighbouring coefficient
#  keeps every day a uniform 96-slot civil-grid vector without inventing data
#  for a time that never occurs. Returns the number of slots filled.
def _fill_profile_gaps(vec: list) -> int:
        filled = 0
        last = None
        for i, v in enumerate(vec):
                if v is None:
                        if last is not None:
                                vec[i] = last
                                filled += 1
                else:
                        last = v
        # Back-fill any leading Nones from the first known value.
        first = next((v for v in vec if v is not None), None)
        if first is not None:
                for i, v in enumerate(vec):
                        if v is None:
                                vec[i] = first
                                filled += 1
        return filled


## @brief Resolve the profile workbook path. Relative paths are taken against
#  the module directory (the workbook ships with the data-fetch block), not
#  the runtime output folder.
def _resolve_profile_input(config: dict) -> Path:
        raw = config["profile"]["input_file"]
        p = Path(raw).expanduser()
        if not p.is_absolute():
                p = (Path(__file__).resolve().parent / p).resolve()
        return p


## @brief Extract `(date, interval_label, consumption)` rows from the E-REDES
#  workbook. Per the data owner only the consumption-profile column matters,
#  so the column is located by its "Perfil Consumo" header and the injection
#  column is ignored. Date and interval columns are detected per-row so the
#  duplicate date column and any leading layout drift are tolerated.
def _read_profile_sheet(path: Path, sheet: str) -> list[tuple[dt.date, str, float]]:
        if openpyxl is None:
                raise RuntimeError(
                        "openpyxl not installed; cannot read the consumption "
                        "profile workbook (pip install openpyxl)")
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
                ws = wb[sheet] if sheet else wb.worksheets[0]
                cons_col: Optional[int] = None
                rows: list[tuple[dt.date, str, float]] = []
                for raw in ws.iter_rows(values_only=True):
                        # Locate the consumption column from the header band
                        # before any numeric data is consumed.
                        if cons_col is None:
                                for idx, cell in enumerate(raw):
                                        if (isinstance(cell, str)
                                                and "consumo" in cell.lower()):
                                                cons_col = idx
                                                break
                                continue
                        if cons_col >= len(raw):
                                continue
                        value = raw[cons_col]
                        if not isinstance(value, (int, float)):
                                continue
                        when = next((c.date() for c in raw
                                     if isinstance(c, dt.datetime)), None)
                        label = next((c for c in raw if _is_interval_label(c)),
                                     None)
                        if when is None or label is None:
                                continue
                        rows.append((when, label, float(value)))
                if cons_col is None:
                        raise RuntimeError(
                                "No 'Perfil Consumo' column found in sheet "
                                f"{sheet!r} of {path}")
                return rows
        finally:
                wb.close()


## @brief Fold extracted rows into `{"dd/mm/yyyy": [96 consumption values]}`.
#  Mirrors the day-keyed, 96-slot layout the calculation block already
#  indexes with `slot = hour*4 + minute//15`.
def build_profile_dataset(
                rows: Iterable[tuple[dt.date, str, float]]) -> dict:
        days: dict[str, list] = {}
        for when, label, value in rows:
                # The fall-back day repeats 01:00-01:59 ("01:00a"..). The civil
                # 96-slot grid has only one such hour, so the repeat is dropped.
                if _is_repeated_interval(label):
                        continue
                slot = _profile_slot(label)
                if slot is None:
                        continue
                key = when.strftime("%d/%m/%Y")
                vec = days.setdefault(key, [None] * SLOTS_PER_DAY)
                vec[slot] = round(value, 7)
        for vec in days.values():
                _fill_profile_gaps(vec)
        return days


## @brief Shape-check a profile dataset; raises AssertionError on violation.
def validate_profile_dataset(data: dict) -> None:
        assert isinstance(data, dict), "profile dataset must be a dict"
        assert data, "profile dataset is empty"
        for key, vec in data.items():
                parts = key.split("/")
                assert (len(parts) == 3 and parts[0].isdigit()
                        and parts[1].isdigit() and parts[2].isdigit()), \
                        f"key {key!r} is not dd/mm/yyyy"
                assert isinstance(vec, list) and len(vec) == SLOTS_PER_DAY, \
                        f"{key}: expected {SLOTS_PER_DAY}-slot vector"
                bad = [i for i, v in enumerate(vec)
                       if not isinstance(v, (int, float))]
                assert not bad, f"{key}: non-numeric/missing slots {bad}"


## @brief Build, validate, and atomically persist profile.data.
def write_profile(config: dict) -> bool:
        try:
                src = _resolve_profile_input(config)
                rows = _read_profile_sheet(src, config["profile"].get("sheet"))
                data = build_profile_dataset(rows)
                validate_profile_dataset(data)
                target = (resolve_output_dir(config)
                          / config["profile"]["output_file"])
                _atomic_write_json(target, data, pretty=True)
                logging.info("profile.data written (%d days) -> %s",
                             len(data), target)
                return True
        except Exception:
                logging.exception("Failed to write consumption profile data")
                return False


## @brief Delete the source profile workbook. Intended to run only after a
#  successful `write_profile` (see the `--delete-profile-source` flag), so the
#  derived `profile.data` always exists before the heavy input is dropped.
#  Returns True if a file was removed, False if absent or on error (logged).
def delete_profile_source(config: dict) -> bool:
        src = _resolve_profile_input(config)
        try:
                src.unlink()
                logging.info("Deleted profile source workbook -> %s", src)
                return True
        except FileNotFoundError:
                logging.info("Profile source workbook already absent -> %s", src)
                return False
        except OSError:
                logging.exception("Failed to delete profile source workbook")
                return False


# --- Carbon intensity (Electricity Maps) ---------------------------------
## @brief Fetch the latest carbon intensity (gCO2eq/kWh) for one zone.
#  Returns the parsed JSON payload on success, None on any failure (missing
#  key, network error, non-200 response, or `requests` not installed).
def _electricitymaps_latest(zone: str, api_key: str) -> Optional[dict]:
        if requests is None or not api_key:
                return None
        try:
                r = requests.get(
                        ELECTRICITYMAPS_LATEST_URL,
                        params={"zone": zone},
                        headers={"auth-token": api_key,
                                 "User-Agent": "PriceWiz-fetch/2"},
                        timeout=15)
                if r.status_code == 200:
                        return r.json()
                logging.warning("Electricity Maps HTTP %s for zone %s: %s",
                                r.status_code, zone, r.text[:200])
        except Exception as e:
                logging.warning("Electricity Maps fetch failed for %s: %s",
                                zone, e)
        return None


## @brief Build the co2.data payload by querying one or more bidding zones.
#  Each zone resolves to a dict (`carbon_intensity`, `data_time`,
#  `is_estimated`) or `None` if the API call failed. The full structure is
#  always written so consumers can detect missing zones uniformly.
def build_co2_dataset(zones: Iterable[str], api_key: str) -> dict:
        out: dict = {"issued_at": dt.datetime.now().isoformat(timespec="seconds"),
                     "zones": {}}
        for zone in zones:
                payload = _electricitymaps_latest(zone, api_key)
                if not isinstance(payload, dict):
                        out["zones"][zone] = None
                        continue
                ci = payload.get("carbonIntensity")
                if not isinstance(ci, (int, float)):
                        out["zones"][zone] = None
                        continue
                out["zones"][zone] = {
                        "carbon_intensity": round(float(ci), 1),
                        "data_time": payload.get("datetime"),
                        "is_estimated": bool(payload.get("isEstimated", False)),
                }
        return out


## @brief Shape-check a co2 dataset; raises on first violation.
def validate_co2_dataset(data: dict) -> None:
        assert isinstance(data, dict), "co2 dataset must be a dict"
        zones = data.get("zones")
        assert isinstance(zones, dict) and zones, \
                "co2.zones must be a non-empty dict"
        for zone, entry in zones.items():
                if entry is None:
                        continue
                assert isinstance(entry, dict), f"co2.zones[{zone}] must be a dict"
                ci = entry.get("carbon_intensity")
                assert isinstance(ci, (int, float)) and ci >= 0, \
                        f"co2.zones[{zone}].carbon_intensity invalid: {ci!r}"


## @brief Build, validate, and atomically persist co2.data.
#  Returns False (no-op) when the API key is absent so default runs without
#  Electricity Maps credentials still exit 0. Succeeds when at least one
#  configured zone resolved; logs a warning and fails when all zones miss.
def write_co2(config: dict) -> bool:
        try:
                env_name = config["co2"].get("api_key_env")
                if not env_name:
                        logging.info("co2.api_key_env not configured; "
                                     "skipping co2.data.")
                        return False
                key = os.environ.get(env_name)
                if not key:
                        logging.info("%s not set; skipping co2.data "
                                     "(Electricity Maps requires an API key).",
                                     env_name)
                        return False
                zones = config["co2"].get("zones") or []
                if not zones:
                        logging.warning("co2.zones is empty; nothing to fetch.")
                        return False
                data = build_co2_dataset(zones, key)
                validate_co2_dataset(data)
                ok_zones = [z for z, v in data["zones"].items() if v is not None]
                if not ok_zones:
                        logging.error("co2.data: all zones failed to resolve")
                        return False
                target = (resolve_output_dir(config)
                          / config["co2"]["output_file"])
                _atomic_write_json(target, data, pretty=True)
                logging.info("co2.data written (zones ok: %s) -> %s",
                             ",".join(ok_zones), target)
                return True
        except Exception:
                logging.exception("Failed to write co2 data")
                return False


# --- ENTSO-E -------------------------------------------------------------
def _entsoe_api_key(config: dict) -> str:
        env_name = config["entsoe"]["api_key_env"]
        key = os.environ.get(env_name)
        if not key:
                raise RuntimeError(
                        f"ENTSO-E API key not found. Set the {env_name} "
                        "environment variable to your ENTSO-E "
                        "Transparency-Platform security token.")
        return key


def _entsoe_stamp(when: dt.datetime) -> str:
        return when.strftime("%Y%m%d%H%M")


def _entsoe_get(params: dict, *, pause: float = 0.0) -> str:
        if requests is None:
                raise RuntimeError("requests not installed; cannot reach ENTSO-E")
        url = ENTSOE_BASE_URL
        for attempt in range(4):
                r = requests.get(url, params=params, timeout=60,
                                 headers={"User-Agent": "PriceWiz-fetch/2"})
                if r.status_code == 200:
                        if pause > 0:
                                time.sleep(pause)
                        return r.text
                if r.status_code == 429:
                        wait = 2 ** attempt
                        logging.warning(
                                "ENTSO-E 429; backing off %ss (attempt %d)",
                                wait, attempt + 1)
                        time.sleep(wait)
                        continue
                if r.status_code in (400, 404, 999):
                        # ENTSO-E uses 999 for "no matching data". 400/404 mostly
                        # mean the document type isn't published for this window.
                        logging.info("ENTSO-E %s for %s",
                                     r.status_code, params)
                        return ""
                raise RuntimeError(
                        f"ENTSO-E HTTP {r.status_code}: {r.text[:300]}")
        raise RuntimeError("ENTSO-E rate-limited after 4 retries")


def _localname(tag: str) -> str:
        return tag.rsplit("}", 1)[-1]


## @brief Walk a single TimeSeries element and yield (hour_utc, value, psr).
def _entsoe_iter_timeseries(ts: ET.Element):
        psr = None
        for n in ts.iter():
                if _localname(n.tag) == "psrType":
                        psr = (n.text or "").strip()
                        break
        for period in ts.findall(".//"):
                if _localname(period.tag) != "Period":
                        continue
                start_text = None
                resolution = None
                for child in period:
                        ln = _localname(child.tag)
                        if ln == "timeInterval":
                                for gc in child:
                                        if _localname(gc.tag) == "start":
                                                start_text = (gc.text or "").strip()
                        elif ln == "resolution":
                                resolution = (child.text or "").strip()
                if not start_text or not resolution:
                        continue
                try:
                        start_utc = dt.datetime.fromisoformat(
                                start_text.replace("Z", "+00:00"))
                except ValueError:
                        continue
                step_minutes = _resolution_minutes(resolution)
                if step_minutes is None:
                        continue
                for point in period:
                        if _localname(point.tag) != "Point":
                                continue
                        pos = None
                        qty = None
                        for child in point:
                                ln = _localname(child.tag)
                                if ln == "position":
                                        try:
                                                pos = int(child.text)
                                        except (TypeError, ValueError):
                                                pass
                                elif ln in ("quantity", "price.amount"):
                                        try:
                                                qty = float(child.text)
                                        except (TypeError, ValueError):
                                                pass
                        if pos is None or qty is None:
                                continue
                        ts_utc = start_utc + dt.timedelta(
                                minutes=step_minutes * (pos - 1))
                        yield ts_utc, qty, psr


def _resolution_minutes(text: str) -> Optional[int]:
        if not text or not text.startswith("PT"):
                return None
        unit = text[-1]
        try:
                value = int(text[2:-1])
        except ValueError:
                return None
        if unit == "M":
                return value
        if unit == "H":
                return value * 60
        return None


def _hour_bucket(ts_utc: dt.datetime) -> dt.datetime:
        return ts_utc.replace(minute=0, second=0, microsecond=0)


## @brief Aggregate ENTSO-E XML into a {hour_utc: {psr_token: MW}} table.
#  Sub-hourly Points are mean-averaged into their containing hour. Multiple
#  source PSRs collapsing to the same output token (e.g. B05 + B02 -> coal)
#  are summed.
def _entsoe_xml_to_hourly(xml_text: str) -> dict:
        if not xml_text.strip():
                return {}
        try:
                root = ET.fromstring(xml_text)
        except ET.ParseError as e:
                logging.warning("ENTSO-E XML parse error: %s", e)
                return {}
        buckets: dict = {}
        for ts in root.iter():
                if _localname(ts.tag) != "TimeSeries":
                        continue
                for ts_utc, qty, psr in _entsoe_iter_timeseries(ts):
                        token = ENTSOE_PSR_TO_TYPE.get(psr or "", "other")
                        hour = _hour_bucket(ts_utc)
                        slot = buckets.setdefault(hour, {})
                        agg = slot.setdefault(token, [0.0, 0])
                        agg[0] += qty
                        agg[1] += 1
        out: dict = {}
        for hour, by_token in buckets.items():
                out[hour] = {t: total / count
                             for t, (total, count) in by_token.items()}
        return out


## @brief Pull the day-ahead wind+solar forecast (A69, processType A01).
#  ENTSO-E recommends querying wind and solar separately by psrType; we do
#  one request per type so a single missing series does not kill the other.
def _entsoe_fetch_future(eic: str, api_key: str, *,
                         hours: int, pause: float) -> dict:
        now = dt.datetime.utcnow().replace(minute=0, second=0, microsecond=0)
        start = now
        end = now + dt.timedelta(hours=hours + 1)
        per_psr: dict = {}
        for psr in ("B16", "B18", "B19"):
                xml_text = _entsoe_get({
                        "documentType": "A69",
                        "processType": "A01",
                        "psrType": psr,
                        "in_Domain": eic,
                        "periodStart": _entsoe_stamp(start),
                        "periodEnd": _entsoe_stamp(end),
                        "securityToken": api_key,
                }, pause=pause)
                per_psr[psr] = _entsoe_xml_to_hourly(xml_text)
        # Combine into {hour_utc: {"eolic": MW, "solar": MW}} (sum sources).
        combined: dict = {}
        for psr, hours_map in per_psr.items():
                token = ENTSOE_PSR_TO_TYPE.get(psr, "other")
                for hour, by_token in hours_map.items():
                        target = combined.setdefault(hour, {})
                        for t, mw in by_token.items():
                                target[token] = target.get(token, 0.0) + mw
        return combined


def _build_future_series(combined: dict, token: str, hours: int) -> list:
        if not combined:
                return []
        start = min(combined.keys())
        out: list[float] = []
        for h in range(hours):
                hour = start + dt.timedelta(hours=h)
                slot = combined.get(hour, {})
                out.append(round(float(slot.get(token, 0.0)), 3))
        return out


def write_entsoe_future(config: dict,
                        location: Optional[dict] = None) -> bool:
        try:
                if location is None:
                        location = resolve_location(config)
                api_key = _entsoe_api_key(config)
                hours = int(config["entsoe"]["future_hours"])
                pause = float(config["entsoe"].get("request_pause_seconds", 0.0))
                combined = _entsoe_fetch_future(
                        location["eic"], api_key, hours=hours, pause=pause)
                eolic = _build_future_series(combined, "eolic", hours)
                solar = _build_future_series(combined, "solar", hours)
                if not eolic and not solar:
                        logging.error("ENTSO-E returned no future generation "
                                      "data for zone %s", location["eic"])
                        return False
                out_dir = resolve_output_dir(config)
                target_e = out_dir / config["entsoe"]["future_eolic_file"]
                target_s = out_dir / config["entsoe"]["future_solar_file"]
                _atomic_write_json(target_e, eolic or [0.0] * hours)
                _atomic_write_json(target_s, solar or [0.0] * hours)
                logging.info("future_eolic.data (%d h) -> %s", len(eolic), target_e)
                logging.info("future_solar.data (%d h) -> %s", len(solar), target_s)
                return True
        except Exception:
                logging.exception("Failed to write ENTSO-E future data")
                return False


def _month_windows(start: dt.date, end: dt.date) -> Iterable[tuple[dt.date, dt.date]]:
        cur = start.replace(day=1)
        while cur <= end:
                if cur.month == 12:
                        nxt = cur.replace(year=cur.year + 1, month=1)
                else:
                        nxt = cur.replace(month=cur.month + 1)
                yield cur, min(nxt, end + dt.timedelta(days=1))
                cur = nxt


def _entsoe_fetch_past(eic: str, api_key: str, *,
                       start: dt.date, end: dt.date,
                       pause: float) -> dict:
        """Returns {token: {hour_utc: mw}} aggregating all PSR codes ENTSO-E
        reports for the zone over [start, end]. End is exclusive (uses
        end + 1 day as the periodEnd)."""
        per_token: dict = {}
        for win_start, win_end in _month_windows(start, end):
                xml_text = _entsoe_get({
                        "documentType": "A75",
                        "processType": "A16",  # Realised
                        "in_Domain": eic,
                        "periodStart": _entsoe_stamp(
                                dt.datetime.combine(win_start, dt.time.min)),
                        "periodEnd": _entsoe_stamp(
                                dt.datetime.combine(win_end, dt.time.min)),
                        "securityToken": api_key,
                }, pause=pause)
                hours_map = _entsoe_xml_to_hourly(xml_text)
                for hour, by_token in hours_map.items():
                        for token, mw in by_token.items():
                                bucket = per_token.setdefault(token, {})
                                bucket[hour] = bucket.get(hour, 0.0) + mw
        return per_token


def _flatten_hourly(token_map: dict, start: dt.datetime,
                    total_hours: int) -> list:
        out: list[float] = []
        for h in range(total_hours):
                hour = start + dt.timedelta(hours=h)
                v = token_map.get(hour)
                out.append(round(float(v), 3) if isinstance(v, (int, float)) else 0.0)
        return out


def write_entsoe_past(config: dict,
                      location: Optional[dict] = None) -> bool:
        try:
                if location is None:
                        location = resolve_location(config)
                api_key = _entsoe_api_key(config)
                days = int(config["entsoe"]["past_days"])
                pause = float(config["entsoe"].get("request_pause_seconds", 0.0))
                end = dt.date.today()
                start = end - dt.timedelta(days=days)
                per_token = _entsoe_fetch_past(location["eic"], api_key,
                                               start=start, end=end,
                                               pause=pause)
                if not per_token:
                        logging.error("ENTSO-E returned no past data for %s "
                                      "over %s..%s", location["eic"], start, end)
                        return False
                out_dir = resolve_output_dir(config)
                prefix = config["entsoe"]["past_prefix"]
                # Anchor must be tz-aware UTC: _entsoe_xml_to_hourly keys its
                # buckets with aware datetimes (fromisoformat of the "...Z"
                # timeInterval start), and a naive anchor never hash-matches
                # those keys, so every slot would silently zero-fill.
                first_hour = dt.datetime.combine(start, dt.time.min,
                                                 dt.timezone.utc)
                total_hours = (end - start).days * 24
                written: list[tuple[str, Path, int]] = []
                tokens = set(per_token.keys()) | set(ENTSOE_REQUIRED_TYPES)
                for token in sorted(tokens):
                        series = _flatten_hourly(per_token.get(token, {}),
                                                 first_hour, total_hours)
                        if (token not in per_token
                                        and token not in ENTSOE_REQUIRED_TYPES):
                                continue
                        path = out_dir / f"{prefix}{token}.data"
                        _atomic_write_json(path, series)
                        written.append((token, path, len(series)))
                if not written:
                        logging.error("No past_*.data files produced")
                        return False
                for token, path, n in written:
                        logging.info("%spast_%s.data (%d h) -> %s",
                                     "", token, n, path)
                return True
        except Exception:
                logging.exception("Failed to write ENTSO-E past data")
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


## @brief CLI entry-point: parse args, dispatch writers, exit 0/1.
def main(argv=None) -> None:
        ap = argparse.ArgumentParser(description="PriceWiz data-fetch block (one-shot).")
        ap.add_argument("--config", type=Path, default=None)
        only = ap.add_mutually_exclusive_group()
        for flag in ("--erse-only", "--omie-only", "--company-only",
                     "--weather-only", "--co2-only", "--profile-only",
                     "--entsoe-future-only", "--entsoe-past-only"):
                only.add_argument(flag, action="store_true")
        ap.add_argument("--include-past", action="store_true",
                        help="Include the heavy ENTSO-E past-year fetch in "
                             "an otherwise-default run. (Past data is opt-in "
                             "because it issues hundreds of requests.)")
        ap.add_argument("--delete-profile-source", action="store_true",
                        help="Delete the E-REDES profile workbook after "
                             "profile.data is built successfully. No-op if the "
                             "profile writer did not run or failed.")
        ap.add_argument("-v", "--verbose", action="store_true")
        args = ap.parse_args(argv)
        config = load_config(args.config)
        _setup_logging(config, args.verbose)
        any_only = (args.erse_only or args.omie_only or args.company_only
                    or args.weather_only or args.co2_only or args.profile_only
                    or args.entsoe_future_only or args.entsoe_past_only)
        # `location` is resolved lazily by the writers that need it. If two
        # writers want it in the same run, we share one resolution result so
        # we don't geocode twice.
        location: dict = {}

        def _loc() -> Optional[dict]:
                if location:
                        return location
                try:
                        resolved = resolve_location(config)
                except Exception as e:
                        logging.error("Location resolution failed: %s", e)
                        return None
                location.update(resolved)
                return location

        def _weather() -> bool:
                loc = _loc()
                if loc is None:
                        return False
                return write_weather(config, loc)

        def _future() -> bool:
                loc = _loc()
                if loc is None:
                        return False
                return write_entsoe_future(config, loc)

        def _past() -> bool:
                loc = _loc()
                if loc is None:
                        return False
                return write_entsoe_past(config, loc)

        plan: list[tuple[str, bool, callable]] = [
                ("erse",          args.erse_only,          lambda: write_erse(config)),
                ("company",       args.company_only,       lambda: write_company(config)),
                ("profile",       args.profile_only,       lambda: write_profile(config)),
                ("omie",          args.omie_only,          lambda: write_omie(config)),
                ("weather",       args.weather_only,       _weather),
                ("co2",           args.co2_only,           lambda: write_co2(config)),
                ("future",        args.entsoe_future_only, _future),
                ("past",          args.entsoe_past_only,   _past),
        ]
        start = dt.datetime.now()
        results: list[tuple[str, bool]] = []
        for name, selected, fn in plan:
                if any_only:
                        if not selected:
                                continue
                else:
                        if name == "past" and not args.include_past:
                                continue
                        # co2 needs a third-party API key; skip silently in
                        # default runs when ELECTRICITYMAPS_API_KEY isn't set
                        # so the run can still succeed without that credential.
                        if name == "co2" and not os.environ.get(
                                config["co2"].get("api_key_env") or ""):
                                continue
                ok = bool(fn())
                results.append((name, ok))
        # Optionally drop the source workbook, but only once profile.data has
        # been built and validated this run -- never delete the input on a
        # failed or skipped profile build.
        if args.delete_profile_source:
                profile_ok = any(n == "profile" and ok for n, ok in results)
                if profile_ok:
                        delete_profile_source(config)
                else:
                        logging.warning(
                                "--delete-profile-source ignored: the profile "
                                "writer did not run or did not succeed.")
        elapsed = (dt.datetime.now() - start).total_seconds()
        # End-of-run summary -- mirrors the convention requested by the
        # data-fetch contract (files written, row counts, time taken).
        out_dir = resolve_output_dir(config)
        summary_files = sorted(
                f.name for f in out_dir.glob("*.data") if f.is_file())
        logging.info("Run summary: %.2fs elapsed; results=%s; files in %s: %s",
                     elapsed,
                     ", ".join(f"{n}={'ok' if ok else 'FAIL'}" for n, ok in results),
                     out_dir,
                     ", ".join(summary_files) or "(none)")
        sys.exit(0 if all(ok for _, ok in results) else 1)


if __name__ == "__main__":
        main()