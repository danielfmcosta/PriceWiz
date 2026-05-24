# `pricewiz_fetch` — API Reference

Reference for every public and private symbol in `pricewiz_fetch.py`.
Leading underscore = private helper; everything else is part of the
module's public surface.

---

## Module constants

| Name | Type | Value | Purpose |
|---|---|---|---|
| `SLOTS_PER_DAY` | `int` | `96` | 24 h × 4 quarter-hours. |
| `SLOTS_PER_HOUR` | `int` | `4` | Number of 15-min slots per hour. |
| `V`, `NV`, `C`, `P` | `str` | `"V"`, `"NV"`, `"C"`, `"P"` | Tariff labels (Vazio, Fora-de-Vazio, Cheias, Ponta). |
| `OMIE_HISTORY_DAYS` | `int` | `5` | Number of past days included in `omie.data` (yields keys `"-5".."-1"`). |
| `COMPANY_BASE_RATES` | `dict[str, float]` | *(see Company tariffs section)* | Per-supplier SIMPLE-rate seed values. Update here when better retail data is available. |
| `CYCLE_RATIOS` | `dict[str, float]` | *(see Company tariffs section)* | Multipliers applied to each supplier's SIMPLE rate to derive the BI/TRI cycle rates. |
| `CYCLE_KEYS` | `list[str]` | `["SIMPLE", "BI-PEAK", "BI-VALLEY", "TRI-PEAK", "TRI-SHOULDER", "TRI-VALLEY"]` | Canonical key order for `comp.data` rows. |
| `DEFAULT_CONFIG` | `dict` | *(see below)* | Built-in fallback; every key a user config can override. |

`DEFAULT_CONFIG` shape:

```python
{
  "output_folder": "~/.pricewiz",
  "log_file": "fetch.log",
  "erse": { "output_file": "erse.data" },
  "omie": { "output_file": "omie.data" },
  "company": { "output_file": "comp.data" }
}
```

---

## Configuration

### `load_config(path: Path | None = None) -> dict`

Load the runtime configuration.

**Search order** when `path` is `None`:
1. `./config.json` next to the script.
2. `~/.pricewiz/config.json`.
3. `DEFAULT_CONFIG`.

User files are shallow-deep merged with `DEFAULT_CONFIG`, so any key a user
omits falls back to the default. A malformed file is logged as a warning and
treated as missing.

**Returns:** `dict` — always fully populated; callers never need to guard
against `KeyError`.

### `_merged(base: dict, override: dict) -> dict`

Two-level merge used by `load_config`. Top level replaces, nested dicts are
updated in place. Does not mutate `base` — the returned dict is fresh.

### `resolve_output_dir(config: dict) -> Path`

Expand `~` in `config["output_folder"]` and create the directory if it
doesn't exist. Returns the absolute `Path`. Side-effect: directory creation.

---

## Slot arithmetic helpers

### `_slot(hour: int, minute: int = 0) -> int`

Convert a wall-clock `hh:mm` into a 15-minute slot index.

- Slot `0` covers `00:00–00:15`; slot `95` covers `23:45–24:00`.
- `_slot(24, 0)` returns `96` — valid as an **exclusive** upper bound for `range()`.
- Minute resolution is truncated to 15 min (`_slot(9, 37)` → slot for 09:30).

```python
_slot(7)       # 28
_slot(9, 30)   # 38
_slot(24)      # 96    (exclusive end-of-day)
```

### `_paint(intervals, default) -> list[str]`

Build a 96-element label vector with `default` as the base, then paint
half-open `[start, end)` intervals on top. **Later intervals win**, so put
broad rules first and narrow overrides after.

| Param | Type | Meaning |
|---|---|---|
| `intervals` | `Iterable[tuple[int, int, str]]` | `(start_slot, end_slot, label)`. |
| `default` | `str` | Label for slots not covered by any interval. |

Returns a fresh `list[str]` of length 96.

---

## ERSE schedule builders

Each returns a 96-element label vector for one (cycle, season, day-type)
leaf. No parameters; no side effects.

| Function | Cycle | Season | Day-type |
|---|---|---|---|
| `diario_bi()` | Diário BI | both (identical) | all (identical) |
| `diario_tri_winter()` | Diário TRI | Winter | all |
| `diario_tri_summer()` | Diário TRI | Summer | all |
| `semanal_bi_weekday()` | Semanal BI | both (identical) | Mon–Fri |
| `semanal_bi_saturday_winter()` | Semanal BI | Winter | Saturday |
| `semanal_bi_saturday_summer()` | Semanal BI | Summer | Saturday |
| `semanal_bi_sunday()` | Semanal BI | both | Sunday *(24h V)* |
| `semanal_tri_weekday_winter()` | Semanal TRI | Winter | Mon–Fri |
| `semanal_tri_weekday_summer()` | Semanal TRI | Summer | Mon–Fri |
| `semanal_tri_saturday_winter()` | Semanal TRI | Winter | Saturday *(no P)* |
| `semanal_tri_saturday_summer()` | Semanal TRI | Summer | Saturday *(no P)* |
| `semanal_tri_sunday()` | Semanal TRI | both | Sunday *(24h V)* |

Labels come from `{V, NV}` for BI cycles, `{V, C, P}` for TRI cycles.

---

## ERSE top level

### `build_erse_dataset() -> dict`

Assemble the complete tariff matrix. Pure function, no I/O. Shape:

```
{
  "CICLO-DIARIO BI":   { "WINTER": {"WEEKDAY":[...], "SATURDAY":[...], "SUNDAY":[...]},
                         "SUMMER": { ... } },
  "CICLO-DIARIO TRI":  { ... },
  "CICLO-SEMANAL BI":  { ... },
  "CICLO-SEMANAL TRI": { ... }
}
```

### `validate_erse_dataset(data: dict) -> None`

Shape-check a matrix. For every leaf asserts:
- Length is exactly `SLOTS_PER_DAY` (96).
- Labels are drawn from the cycle's allowed set (`{V, NV}` for BI, `{V, C, P}` for TRI).

**Raises:** `AssertionError` on the first violation, with a message that
identifies the offending cycle/season/day. Intended as a pre-write guard.

### `write_erse(config: dict) -> bool`

End-to-end ERSE pipeline: resolve paths, build, validate, atomically write.

| Param | Meaning |
|---|---|
| `config` | Fully-populated config dict (use `load_config()`). |

**Side effects:** creates `output_folder`, writes
`output_folder/erse.output_file`, logs to the configured log file.

**Returns:** `True` on success, `False` on any exception (logged via
`logging.exception`, never raised to the caller).

---

## Company tariffs

### `COMPANY_BASE_RATES` *(module-level constant)*

Mapping of supplier name → SIMPLE rate (EUR/kWh, float). Used as the seed
value from which all cycle-specific rates are derived. Ten suppliers,
ordered cheapest first: Alfa Energia, SU Eletricidade, Coopérnico, Galp,
Goldenergy, Repsol, Iberdrola, Endesa, EDP Comercial, MEO Energia.

These values are stand-ins, not scraped from rate cards (Portuguese retail
electricity tariffs aren't published in machine-readable form). Update
here when better data becomes available.

### `CYCLE_RATIOS` *(module-level constant)*

Mapping of cycle key → multiplier applied to a supplier's SIMPLE rate.
Default values approximate the typical Portuguese retail spread:

| Key | Ratio |
|---|---|
| `BI-VALLEY` | 0.55 |
| `BI-PEAK` | 1.15 |
| `TRI-VALLEY` | 0.50 |
| `TRI-SHOULDER` | 1.05 |
| `TRI-PEAK` | 1.30 |

### `CYCLE_KEYS` *(module-level constant)*

Canonical key order for `comp.data` rows: `SIMPLE`, `BI-PEAK`, `BI-VALLEY`,
`TRI-PEAK`, `TRI-SHOULDER`, `TRI-VALLEY`. The `build_company_dataset()`
output respects this order.

### `build_company_dataset() -> dict`

Compute the full per-supplier × per-cycle tariff table from the two
constants. Returns a dict of dicts; values are 4-decimal-place strings
(`"0.1550"`, not floats — preserves trailing-zero precision through JSON
round-trips). Pure, no I/O.

### `validate_company_dataset(data: dict) -> None`

Shape-check a company tariff table. Asserts:
- Non-empty.
- Every row has exactly the keys in `CYCLE_KEYS`.
- Every value is a string that parses as a positive float in the open
  interval `(0, 1)` EUR/kWh.

**Raises:** `AssertionError` on the first violation, with a message
identifying the offending supplier/cycle.

### `write_company(config: dict) -> bool`

End-to-end company pipeline: build, validate, atomically write to
`output_folder/company.output_file`.

| Param | Meaning |
|---|---|
| `config` | Fully-populated config dict (use `load_config()`). |

**Returns:** `True` on success, `False` on any exception (logged via
`logging.exception`, never raised to the caller).

---

## Consumption profile (E-REDES)

Reads the bundled E-REDES workbook and emits `profile.data`, a static
full-year table keyed by calendar date. Only the *Perfil Consumo* column is
used; the injection column is ignored. Requires `openpyxl` (guarded import —
`write_profile` fails gracefully if it is missing).

### `_is_interval_label(value) -> bool`

`True` when `value` is an `"HH:MM"` interval label. A single trailing letter
(`"01:00a"`, the fall-back DST day's repeated hour) is tolerated. Non-strings
return `False`.

### `_is_repeated_interval(label: str) -> bool`

`True` when `label` carries the fall-back repeated-hour suffix (`"01:00a"`).

### `_profile_slot(label: str) -> int | None`

Map an interval *end* label to its 0-based start slot. The workbook labels
each quarter-hour by its closing edge, so the result is shifted back 15 min
to match the pipeline `slot = hour*4 + minute//15` start convention:
`"00:15"`→`0`, `"24:00"`→`95`. Out-of-range labels return `None`.

### `_resolve_profile_input(config: dict) -> Path`

Resolve `profile.input_file`. Relative paths are taken against the **module
directory** (the workbook ships with the block), not `output_folder`;
absolute paths are used as-is.

### `_read_profile_sheet(path: Path, sheet: str) -> list[tuple[date, str, float]]`

Open the workbook (read-only) and extract `(date, interval-label,
consumption)` rows. The consumption column is located by its `"Perfil
Consumo"` header; the date and interval columns are detected per-row so the
duplicate date column and header band are tolerated.

**Raises:** `RuntimeError` if `openpyxl` is unavailable or no consumption
column is found.

### `build_profile_dataset(rows) -> dict`

Fold extracted rows into `{"dd/mm/yyyy": [96 values]}`. Repeated fall-back
rows are dropped; remaining gaps (the spring-forward hour) are forward/back
filled so every day is a uniform 96-slot civil-grid vector. Values are
rounded to 7 decimals. Pure, no I/O.

### `validate_profile_dataset(data: dict) -> None`

Shape-check a profile table. Asserts:
- Non-empty.
- Every key is `dd/mm/yyyy`.
- Every value is a `SLOTS_PER_DAY`-length list of numbers (no `None`).

**Raises:** `AssertionError` on the first violation.

### `write_profile(config: dict) -> bool`

End-to-end profile pipeline: resolve input → read → build → validate →
atomically write to `output_folder/profile.output_file`.

**Returns:** `True` on success, `False` on any exception (logged via
`logging.exception`, never raised to the caller).

### `delete_profile_source(config: dict) -> bool`

Delete the source workbook resolved from `profile.input_file`. Backs the
`--delete-profile-source` flag, which `main()` only invokes after a
successful `write_profile`, so `profile.data` always exists before the input
is removed.

**Returns:** `True` if a file was removed, `False` if it was already absent
or removal failed (`OSError` logged, never raised).

---

## OMIE

### `_hourly_to_96_slots(values) -> list[float] | None`

Map one day's raw OMIE price list onto exactly 96 quarter-hour slots.

| Param | Type | Meaning |
|---|---|---|
| `values` | `Iterable[float \| None]` | Raw price fields. `None` and `NaN` entries are filtered before counting. |

**Resolution / DST handling** is length-driven, decided after filtering
invalid entries (cutover at `SLOTS_PER_DAY // 2 = 48`):

| Valid entries | Behaviour |
|---|---|
| `> 48` (≈96) | Already 15-minute — taken slot-for-slot, **no ×4**. `<96` right-padded, `>96` tail-truncated (15-min DST days). |
| `≤ 48` (≈24) | Legacy hourly — expand 1:4. `23`→pad (spring-forward), `25`→truncate (fall-back). |

Since OMIE's May-2026 switch to a 15-minute market a normal day arrives as
96 values and is passed through unchanged; the old code quadruplicated the
first 24 fields, which silently corrupted every day. Returns `None` **only**
when zero valid entries remain.

### `_omie_url(d) -> str`

Build the OMIE daily-file URL for `datetime.date d`:
`…/AGNO_YYYY/MES_MM/TXT/INT_PBC_EV_H_1_DD_MM_YYYY_DD_MM_YYYY.TXT`
(`DD`/`MM` zero-padded). Matches the path layout the OMIEData downloader used.

### `_download_omie_txt(url) -> str | None`

`requests.get` with `timeout=30` and an explicit User-Agent. Forces
`latin-1` decoding (OMIE serves ISO-8859-1). Returns `None` — never raises —
on transport error, non-200, or empty body, logging at `WARNING`/`ERROR`.

### `_parse_price_row(text, prefix) -> list[float] | None`

Scan the file for the first `;`-delimited row whose first cell starts with
`prefix` (`OMIE_PT_PREFIX` / `OMIE_ES_PREFIX` — accent-free so Latin-1
decoding can't break the match). Decimal-comma aware; empty trailing cells
dropped. Returns the raw field list (24 legacy or 96 fifteen-minute) or
`None` if the row is absent.

### `_fetch_omie_window(date_ini, date_end) -> pandas.DataFrame | None`

Downloads one OMIE `.TXT` per day in `[date_ini, date_end]` (via
`_download_omie_txt`/`_parse_price_row`) and assembles a DataFrame with
columns `DATE`, `CONCEPT` (`PRICE_PT`/`PRICE_SP`) and `H1…HN`
(`N` = 24 or 96). `DATE` normalised to `datetime64`, sorted by date. This
replaces `OMIEMarginalPriceFileImporter`, whose reader hard-truncated each
row to the first 24 fields.

| Param | Type |
|---|---|
| `date_ini`, `date_end` | `datetime.date` |

**Returns:**
- `pandas.DataFrame` on success (both Iberian zones present).
- `None` when pandas is missing or no day in the range parsed. All failure
  paths log at `WARNING`/`ERROR` — nothing raises.

### `_extract_day(df_pt, target_date) -> list[float] | None`

Pull one day's 96-slot vector out of an already-filtered (`PRICE_PT`)
DataFrame. Sorts hour columns `H1…H96` numerically (so `H10` doesn't come
before `H2`) and delegates to `_hourly_to_96_slots`.

**Returns `None` when:**
- `target_date` has no row in the DataFrame (D+1 before publication), or
- `_hourly_to_96_slots` returned `None` (all-invalid row).

### `write_omie(config: dict) -> bool`

Fetch `[today − OMIE_HISTORY_DAYS, tomorrow]` in a single request, filter
Portugal with `CONCEPT == 'PRICE_PT'`, and atomically write `omie.data`.

**File written:**

| File | Format | Notes |
|---|---|---|
| `omie.data` | `{"-5":[…], "-4":[…], …, "-1":[…], "0":[…], "+1":[…]}` | 7 keys total: `OMIE_HISTORY_DAYS` history days + today + tomorrow. Each value is a 96-float quarter-hour vector. |

**Zero-fill semantics:**

- A history day missing from the OMIE response is written as 96 zeros and
  a warning is logged (lists the missing dates).
- Tomorrow ("+1") is written as 96 zeros if not yet published; logged at
  INFO level rather than warning since this is normal before ~13:00 CET.
- "0" (today) is mandatory — its absence aborts the run with no file
  touched.

**Returns `False` if:**
- The window fetch returned no data, or
- `CONCEPT == 'PRICE_PT'` filtered everything out, or
- Today's row isn't in the response.

In those cases no file is overwritten; the previous snapshot stays in place.

---

## Atomic I/O

### `_atomic_write_json(path: Path, payload, *, pretty: bool = False) -> None`

Serialise `payload` as JSON to `path.tmp`, then `Path.replace()` into place.
The rename is POSIX-atomic, so readers never observe a partial file.

| Param | Meaning |
|---|---|
| `path` | Destination path. |
| `payload` | Anything `json.dump` can serialise. |
| `pretty` | `True` → indent=2 + ensure_ascii=False (used for `erse.data`). `False` → compact (used for OMIE files). |

---

## Runtime & CLI

### `_setup_logging(config: dict, verbose: bool) -> None`

Configure the root logger to write to both `stdout` and
`output_folder/log_file`. Clears any pre-existing handlers installed by
imported libraries so the file handler actually attaches. `verbose=True` →
`DEBUG`, else `INFO`.

### `main(argv=None) -> None`

CLI entry-point. Parses arguments, loads config, configures logging, runs
the requested operations, and exits with `0` (success) or `1` (failure).

| Flag | Behaviour |
|---|---|
| *(no flag)* | Run `write_erse`, `write_company`, and `write_omie`, then exit. |
| `--erse-only` | Run only `write_erse`. |
| `--omie-only` | Run only `write_omie`. |
| `--company-only` | Run only `write_company`. |
| `--profile-only` | Run only `write_profile`. |
| `--delete-profile-source` | After a successful profile build, delete the source workbook (`delete_profile_source`). No-op if the profile writer didn't run or failed. Combinable with any run. |
| `--config PATH` | Load from `PATH` instead of auto-discovering. |
| `-v`, `--verbose` | Set log level to `DEBUG`. |

The `--*-only` flags are mutually exclusive — pick one, or omit
them all to run everything.

There is no daemon mode. Recurring execution is the job of the systemd
timers (`pricewiz-omie.timer`, `pricewiz-erse.timer`) shipped alongside the
script.

---

## Typical call graphs

**ERSE-only run** (`--erse-only`):

```
main() → load_config() → _setup_logging()
      → write_erse(cfg) → resolve_output_dir()
                       → build_erse_dataset()
                       → validate_erse_dataset()
                       → _atomic_write_json(pretty=True)
```

**OMIE-only run** (`--omie-only`):

```
main() → load_config() → _setup_logging()
      → write_omie(cfg) → resolve_output_dir()
                       → _fetch_omie_window(today - OMIE_HISTORY_DAYS, tomorrow)
                       → filter  CONCEPT == 'PRICE_PT'
                       → for offset in -5..-1: _extract_day() → vec or zero-fill
                       → _extract_day(today)    → today_vec  (mandatory)
                       → _extract_day(tomorrow) → tomorrow_vec or zero-fill
                       → _atomic_write_json(omie.data)             # 7-key dict
```

**Company-only run** (`--company-only`):

```
main() → load_config() → _setup_logging()
      → write_company(cfg) → resolve_output_dir()
                          → build_company_dataset()
                          → validate_company_dataset()
                          → _atomic_write_json(pretty=True)
```

**Full run** (no flags): all three writers in sequence (ERSE, company,
OMIE); exit code is the AND of the three success flags.

---

## Contract summary for downstream blocks

After a successful run, the Calculation block reads:

```python
import json, pathlib
erse = json.loads((pathlib.Path.home() / ".pricewiz/erse.data").read_text())
omie = json.loads((pathlib.Path.home() / ".pricewiz/omie.data").read_text())
#                  dict with keys "-5".."+1"; each value is 96 floats

# Today
tariff_segment = erse[tariff_type][season][day_type][temporal_index]  # V / NV / C / P
spot_price     = omie["0"][temporal_index]                             # EUR/MWh

# Tomorrow at the same quarter-hour
spot_price_tomorrow = omie["+1"][temporal_index]
# omie["+1"] all zeros means D+1 isn't published yet.

# Yesterday's price for comparison / charts
spot_price_yesterday = omie["-1"][temporal_index]
```

For per-supplier reference tariffs (UI selection, price computation):

```python
comp = json.loads((pathlib.Path.home() / ".pricewiz/comp.data").read_text())
# {"Alfa Energia": {"SIMPLE": "0.1490", "BI-PEAK": "0.1713", ...}, ...}
edp_simple = float(comp["EDP Comercial"]["SIMPLE"])         # 0.172
edp_peak   = float(comp["EDP Comercial"]["TRI-PEAK"])       # 0.2236
```

Note that `comp.data` values are **strings** for trailing-zero precision —
convert with `float()` on read.