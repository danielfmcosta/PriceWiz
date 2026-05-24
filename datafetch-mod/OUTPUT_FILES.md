# Output files of `pricewiz_fetch.py`

All files are written atomically to `~/.pricewiz/` (configurable via
`output_folder` in `config.json`). Filenames below are the defaults; each
can be overridden through the matching `<section>.output_file` key.

| File | Source | Cadence | Format | Notes |
|------|--------|---------|--------|-------|
| `erse.data` | Built-in `ERSE_SCHEDULES` table | Static (rebuilt each run) | `dict` keyed by cycle / season / day → 96-slot `V/NV/C/P` vector | Quarter-hour ERSE tariff matrix. |
| `comp.data` | Built-in `COMPANY_BASE_RATES` | Static (rebuilt each run) | `dict` keyed by supplier → `dict` of 6 cycle rates (4-decimal strings, EUR/kWh) | Per-supplier reference tariffs. |
| `profile.data` | Bundled E-REDES workbook (`profile.input_file`) | Static (rebuilt each run) | `dict` keyed `"dd/mm/yyyy"` → 96-slot consumption-profile vector | Only the *Perfil Consumo* column is used (injection ignored). Dimensionless BTN profile coefficients. DST days are normalised to 96 slots (see below). Requires `openpyxl`. |
| `omie.data` | OMIE day-ahead market files | Daily | `dict` keyed `"-5"`..`"+1"` → 96-slot price vector (EUR/MWh) | Rolling 7-day window; D+1 zero-filled before OMIE publishes. |
| `weather.data` | Open-Meteo `minutely_15` (shortwave + DNI + temperature_2m + weather_code) + `daily.sunset` | Daily | `dict` with `days["0"|"+1"|"+2"]` → `{ghi, dni, air_temp, weather_code, sunset}` (slot vectors are 96-entry, 15-min; `sunset` is `"HH:MM"`) | Keyless. `ghi`/`dni` in W/m², `air_temp` in °C, `weather_code` is the raw WMO integer (calc-mod's `weather_icon()` owns the enum translation), `null` for uncovered slots. |
| `co2.data` | Electricity Maps `carbon-intensity/latest` | Per run (5-min cadence in production) | `dict` with `zones[<code>]` → `{carbon_intensity, data_time, is_estimated}` or `null` if that zone's fetch failed | **Only written when `ELECTRICITYMAPS_API_KEY` is set.** `carbon_intensity` in gCO₂eq/kWh (lifecycle). Default zones: `PT`, `ES`. |
| `future_eolic.data` | ENTSO-E A71/B18+B19 | Daily | Flat array, one MW value per hour | Length = `entsoe.future_hours` (default 24). |
| `future_solar.data` | ENTSO-E A71/B16 | Daily | Flat array, one MW value per hour | Length = `entsoe.future_hours` (default 24). |
| `past_<type>.data` | ENTSO-E A75 actual generation | Opt-in (`--include-past`) | Flat array, one MW value per hour over `past_days` (default 365) | Always emits `past_eolic.data`, `past_solar.data`, `past_hydric.data`, `past_coal.data`; other PSR categories (`gas`, `nuclear`, `biomass`, ...) only when reported. |

## Day-offset keys

`omie.data` and `weather.data` share the same offset convention so
downstream code can stitch a 72-hour series with the same idiom:

- `"-5"`..`"-1"` — past days (`omie.data` only)
- `"0"`   — today (local time)
- `"+1"`  — tomorrow
- `"+2"`  — day after tomorrow (`weather.data` only)

## Slot indexing

96-slot vectors are indexed by local time: `slot = hour * 4 + minute // 15`.
Slot 0 = 00:00, slot 48 = 12:00, slot 95 = 23:45.

`profile.data` uses the same 96-slot grid but keys whole days by calendar
date (`"dd/mm/yyyy"`) rather than by rolling offset — it is a static
full-year reference table, like `erse.data`. A consumer reads it as
`profile["24/05/2026"][slot]`. The workbook labels each quarter-hour by its
*closing* edge (`"00:15"`..`"24:00"`); the writer shifts that back 15 min so
the value lands on its start slot.

### DST normalisation

Both clock-change days are forced onto the fixed 96-slot civil grid so
downstream indexing never special-cases them (the same approach `omie.data`
takes):

- **Spring forward** (local 01:00–01:59 does not exist): the workbook skips
  that hour, so the four empty slots are forward-filled from the preceding
  value. Those civil times never occur, so the fill is never actually read.
- **Fall back** (01:00–01:59 occurs twice): the workbook tags the repeat with
  an `a` suffix (`"01:00a"`). The civil grid has one such hour, so the repeat
  is dropped and the first occurrence kept.

## Credentials

| File | Required env var | Behaviour if missing |
|------|------------------|----------------------|
| `co2.data` | `ELECTRICITYMAPS_API_KEY` | Skipped silently in default runs; logged warning. |
| `future_*.data`, `past_*.data` | `ENTSOE_API_KEY` | Writer fails; run exits non-zero. |

`weather.data` comes from Open-Meteo's free forecast endpoint and
requires no credentials.

## CLI selectors

Run all writers (default): `python pricewiz_fetch.py`

Single writer:
`--erse-only`, `--omie-only`, `--company-only`, `--profile-only`,
`--weather-only`, `--co2-only`, `--entsoe-future-only`, `--entsoe-past-only`.

Opt-in to the heavy past-year ENTSO-E fetch:
`python pricewiz_fetch.py --include-past`.

Delete the source workbook once `profile.data` is built:
`python pricewiz_fetch.py --profile-only --delete-profile-source`. The
workbook is only removed when the profile build succeeds this run; a skipped
or failed build leaves it in place.
