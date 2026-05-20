# Output files of `pricewiz_fetch.py`

All files are written atomically to `~/.pricewiz/` (configurable via
`output_folder` in `config.json`). Filenames below are the defaults; each
can be overridden through the matching `<section>.output_file` key.

| File | Source | Cadence | Format | Notes |
|------|--------|---------|--------|-------|
| `erse.data` | Built-in `ERSE_SCHEDULES` table | Static (rebuilt each run) | `dict` keyed by cycle / season / day → 96-slot `V/NV/C/P` vector | Quarter-hour ERSE tariff matrix. |
| `comp.data` | Built-in `COMPANY_BASE_RATES` | Static (rebuilt each run) | `dict` keyed by supplier → `dict` of 6 cycle rates (4-decimal strings, EUR/kWh) | Per-supplier reference tariffs. |
| `omie.data` | OMIE day-ahead market files | Daily | `dict` keyed `"-5"`..`"+1"` → 96-slot price vector (EUR/MWh) | Rolling 7-day window; D+1 zero-filled before OMIE publishes. |
| `weather.data` | Open-Meteo forecast | Daily | Flat object: `{current_temp, high, low, weather_type, sunset}` | Today's snapshot only. `current_temp`/`high`/`low` in °C; `weather_type` is a WMO-code enum (`clear`, `partly_cloudy`, `rain`, ...); `sunset` is `"HH:MM"` local time (or `null` if unavailable). |
| `irradiance.data` | Open-Meteo `minutely_15` (shortwave + DNI + temperature_2m) | Daily | `dict` with `days["0"|"+1"|"+2"]` → `{ghi, dni, air_temp}` (each 96-slot, 15-min) | Keyless. `ghi`/`dni` in W/m², `air_temp` in °C, `null` for uncovered slots. |
| `co2.data` | Electricity Maps `carbon-intensity/latest` | Per run (5-min cadence in production) | `dict` with `zones[<code>]` → `{carbon_intensity, data_time, is_estimated}` or `null` if that zone's fetch failed | **Only written when `ELECTRICITYMAPS_API_KEY` is set.** `carbon_intensity` in gCO₂eq/kWh (lifecycle). Default zones: `PT`, `ES`. |
| `future_eolic.data` | ENTSO-E A71/B18+B19 | Daily | Flat array, one MW value per hour | Length = `entsoe.future_hours` (default 24). |
| `future_solar.data` | ENTSO-E A71/B16 | Daily | Flat array, one MW value per hour | Length = `entsoe.future_hours` (default 24). |
| `past_<type>.data` | ENTSO-E A75 actual generation | Opt-in (`--include-past`) | Flat array, one MW value per hour over `past_days` (default 365) | Always emits `past_eolic.data`, `past_solar.data`, `past_hydric.data`, `past_coal.data`; other PSR categories (`gas`, `nuclear`, `biomass`, ...) only when reported. |

## Day-offset keys

`omie.data` and `irradiance.data` share the same offset convention so
downstream code can stitch a 72-hour series with the same idiom:

- `"-5"`..`"-1"` — past days (`omie.data` only)
- `"0"`   — today (local time)
- `"+1"`  — tomorrow
- `"+2"`  — day after tomorrow (`irradiance.data` only)

## Slot indexing

96-slot vectors are indexed by local time: `slot = hour * 4 + minute // 15`.
Slot 0 = 00:00, slot 48 = 12:00, slot 95 = 23:45.

## Credentials

| File | Required env var | Behaviour if missing |
|------|------------------|----------------------|
| `co2.data` | `ELECTRICITYMAPS_API_KEY` | Skipped silently in default runs; logged warning. |
| `future_*.data`, `past_*.data` | `ENTSOE_API_KEY` | Writer fails; run exits non-zero. |

`weather.data` and `irradiance.data` both come from Open-Meteo's free
forecast endpoint and require no credentials.

## CLI selectors

Run all writers (default): `python pricewiz_fetch.py`

Single writer:
`--erse-only`, `--omie-only`, `--company-only`, `--weather-only`,
`--irradiance-only`, `--co2-only`, `--entsoe-future-only`, `--entsoe-past-only`.

Opt-in to the heavy past-year ENTSO-E fetch:
`python pricewiz_fetch.py --include-past`.
