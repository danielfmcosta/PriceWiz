# `pricewiz_fetch` — API Reference (v2)

Reference for every public and private symbol in `pricewiz_fetch.py` (merged
version). Leading underscore = private helper; everything else is part of
the module's public surface.

**What changed from v1** (summary):

- Added: `load_config`, `_merged`, `resolve_output_dir`, `validate_erse_dataset`, `_fetch_omie_window`, `_extract_day`, `DEFAULT_CONFIG`.
- Removed: in-process scheduler (`run_scheduler`, `_install_signal_handlers`) and `_fetch_omie_day`. Recurring execution is now owned by systemd timers.
- Changed: `write_erse` and `write_omie` now take a `config` dict instead of reading module constants. `write_omie` now does one ranged fetch (not two single-day fetches) and emits both the flat and multi-day formats.

---

## Module constants

| Name | Type | Value | Purpose |
|---|---|---|---|
| `SLOTS_PER_DAY` | `int` | `96` | 24 h × 4 quarter-hours. |
| `SLOTS_PER_HOUR` | `int` | `4` | Number of 15-min slots per hour. |
| `V`, `NV`, `C`, `P` | `str` | `"V"`, `"NV"`, `"C"`, `"P"` | Tariff labels (Vazio, Fora-de-Vazio, Cheias, Ponta). |
| `DEFAULT_CONFIG` | `dict` | *(see below)* | Built-in fallback; every key a user config can override. |

`DEFAULT_CONFIG` shape:

```python
{
  "output_folder": "~/.pricewiz",
  "log_file": "fetch.log",
  "erse": { "output_file": "erse.data" },
  "omie": {
    "output_file":    "omie.data",
    "multi_day_file": "omie_multi.data",
    "days_ahead":     2
  }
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

## OMIE

### `_hourly_to_96_slots(hourly_prices) -> list[float] | None`

Expand hourly OMIE prices into exactly 96 quarter-hour slots.

| Param | Type | Meaning |
|---|---|---|
| `hourly_prices` | `Iterable[float \| None]` | Raw hourly values. `None` and `NaN` entries are filtered before counting. |

**DST handling** is length-driven, decided after filtering invalid entries:

| Valid entries | Behaviour |
|---|---|
| `24` | Expand 1:4 directly → 96 slots. |
| `23` | Expand (92 slots) then right-pad with the last value. Typical spring-forward day. |
| `25` | Expand (100 slots) then truncate the tail. Typical fall-back day. |
| other | Best-effort expansion + `WARNING` log message. |

Returns `None` **only** when zero valid entries remain (library error,
empty response).

### `_fetch_omie_window(date_ini, date_end) -> pandas.DataFrame | None`

One ranged request for `[date_ini, date_end]` via
`OMIEMarginalPriceFileImporter`. Normalises the `DATE` column to `datetime64`
and sorts by date.

| Param | Type |
|---|---|
| `date_ini`, `date_end` | `datetime.date` |

**Returns:**
- `pandas.DataFrame` on success (both Iberian zones still present).
- `None` when the library is missing, the request fails, or the response
  is empty. All failure paths log at `WARNING`/`ERROR` — nothing raises.

### `_extract_day(df_pt, target_date) -> list[float] | None`

Pull one day's 96-slot vector out of an already-filtered (`PRICE_PT`)
DataFrame. Sorts hour columns `H1…H25` numerically (so `H10` doesn't come
before `H2`) and delegates to `_hourly_to_96_slots`.

**Returns `None` when:**
- `target_date` has no row in the DataFrame (D+1 before publication), or
- `_hourly_to_96_slots` returned `None` (all-invalid row).

### `write_omie(config: dict) -> bool`

Fetch today..today+days_ahead in a single request, filter Portugal with the
positive predicate `CONCEPT == 'PRICE_PT'`, and write **both** output files
atomically.

**Files written:**

| File | Format | When |
|---|---|---|
| `omie.data` | Flat `[float, × 96]` — today only | Always on success. Preserves the README contract. |
| `omie_multi.data` | `[{date, data, values}, …]` — today + `days_ahead` days | Always on success. Each record is independently flagged `"available"` or `"not_available"`. |

**Returns `False` if:**
- The window fetch returned no data, or
- `CONCEPT == 'PRICE_PT'` filtered everything out, or
- Today's row isn't in the response.

In any of those cases no file is overwritten; the previous snapshot stays
in place. Lookahead days that aren't yet published never cause failure —
they just appear as `"not_available"` in the multi-day file.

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
`output_folder/log_file`. `verbose=True` → `DEBUG`, else `INFO`.

### `main(argv=None) -> None`

CLI entry-point. Parses arguments, loads config, configures logging, runs
the requested operations, and exits with `0` (success) or `1` (failure).

| Flag | Behaviour |
|---|---|
| *(no flag)* | Run both `write_erse` and `write_omie`, then exit. |
| `--erse-only` | Run only `write_erse`. |
| `--omie-only` | Run only `write_omie`. |
| `--config PATH` | Load from `PATH` instead of auto-discovering. |
| `-v`, `--verbose` | Set log level to `DEBUG`. |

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
                       → _fetch_omie_window(today, today + days_ahead)
                       → filter  CONCEPT == 'PRICE_PT'
                       → _extract_day(today) → _hourly_to_96_slots()
                       → _atomic_write_json(omie.data)
                       → for each day in window:
                             _extract_day() → (list[float] | None)
                         assemble [{date, data, values}, …]
                       → _atomic_write_json(omie_multi.data)
```

**Full run** (no flags): both branches in sequence; exit code is the AND
of the two success flags.

---

## Contract summary for downstream blocks

After a successful run, the Calculation block reads:

```python
import json, pathlib
erse = json.loads((pathlib.Path.home() / ".pricewiz/erse.data").read_text())
omie = json.loads((pathlib.Path.home() / ".pricewiz/omie.data").read_text())

tariff_segment = erse[tariff_type][season][day_type][temporal_index]  # "V" | "NV" | "C" | "P"
spot_price     = omie[temporal_index]                                  # float, EUR/MWh
```

— exactly the pattern the project README prescribes.

For lookahead (`upcoming_sub_label`, multi-day bar charts) read the richer
sidecar:

```python
multi = json.loads((pathlib.Path.home() / ".pricewiz/omie_multi.data").read_text())
# [{ "date": "2026-04-20", "data": "available",     "values": [...96...] },
#  { "date": "2026-04-21", "data": "not_available", "values": []        }]
for record in multi:
    if record["data"] == "available":
        ...
```
