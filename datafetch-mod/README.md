# PriceWiz — Data Fetch Block

Implements the contract from the project README: populates `~/.pricewiz/`
with the lookup tables the Calculation block memory-maps.

```
[DATA FETCH] <-> [STORAGE (~/.pricewiz/)] <-> [CALCULATION] <-> …
     ^
     └── this module
```

## Files produced

| Path | Content | Format |
|---|---|---|
| `~/.pricewiz/erse.data` | ERSE tariff matrix (4 cycles × 2 seasons × 3 day-types × 96 slots) | Nested JSON per project README |
| `~/.pricewiz/omie.data` | OMIE prices, rolling 7-day window keyed by relative day offset | `{"-5":[…96…], …, "0":[…], "+1":[…]}`; missing days zero-filled |
| `~/.pricewiz/comp.data` | Per-supplier reference tariffs by cycle (EUR/kWh) | `{name: {SIMPLE, BI-PEAK, BI-VALLEY, TRI-PEAK, TRI-SHOULDER, TRI-VALLEY}}` (string values) |
| `~/.pricewiz/weather.data` | Three-day weather forecast | `[[curr,max,min,type], …×3]`; `type` from `clear / partly_cloudy / cloudy / rain / snow / storm / fog` |
| `~/.pricewiz/future_eolic.data` | Next-24h wind generation forecast (ENTSO-E A69) | List of 24 floats (MW), hour 0 = current UTC hour |
| `~/.pricewiz/future_solar.data` | Next-24h solar generation forecast (ENTSO-E A69) | List of 24 floats (MW) |
| `~/.pricewiz/past_<type>.data` | One year of hourly actual generation (ENTSO-E A75 / A16) per category | List of 8760 floats (MW); `<type>` is one of `eolic / solar / hydric / coal / gas / nuclear / biomass / oil / geothermal / waste / other_renewable / other` (whatever the zone reports) |
| `~/.pricewiz/postalcode.data` | **Input** — single Portuguese postal code (`0000-000`) read by weather/ENTSO-E fetchers | Plain text or JSON (`"4250-320"`, `{"local":"4250-320"}`) |
| `~/.pricewiz/fetch.log` | Log output | Plain text |

Slot convention: in each day's vector, index `i ∈ [0, 96)` covers
`[i·15min, (i+1)·15min)`. In `omie.data`, the day key (`"-5".."+1"`)
selects which calendar day the vector represents, relative to today.

## Design

- **Config-driven.** Paths and the OMIE lookback window come from
  `config.json`; no source edits to retarget.
- **One-shot execution.** The script populates the files once and exits.
  Recurring execution is delegated to systemd timers — more resilient than
  an in-process scheduler, no dependency on the `schedule` library, and
  automatic catch-up via `Persistent=true`.
- **Per-day arrays.** `omie.data` is a dict keyed by relative day offset
  (`"-5".."+1"`); each value is a 96-float quarter-hour vector. The
  Calculation block reads the offset it needs without computing date
  arithmetic. History days that didn't come back from OMIE are zero-filled
  and a warning is logged; tomorrow is zero-filled before OMIE's ~13:00
  CET D+1 publication.

## Install

```bash
pip install requests pandas
```

OMIE prices are fetched and parsed in-house (`_fetch_omie_window`) directly
from the daily `.TXT` files. The old `OMIEData` dependency was dropped in
May 2026: its file reader hard-truncated every row to the first 24 fields,
which silently corrupted output once OMIE moved to a 15-minute market
(96 values/day). No pinned pandas or `en_DK.UTF-8` locale is needed anymore.

**WSL / fresh Ubuntu gotchas** — if you hit errors on the first run:

- **`requests not installed; cannot fetch OMIE`** — `pip install requests`.
- **OMIE day missing / `HTTP 404`** — that day isn't published yet; history
  days are zero-filled (logged as a warning), a missing D+1 is zero-filled,
  and a missing *today* is fatal (exit 1) — unchanged behaviour.
- **Silent `fetch.log` (0 bytes)** — only happens if an imported library
  pre-configures the root logger; the script clears existing handlers on
  startup, so on any recent version this is fixed.

## Run manually

```bash
python pricewiz_fetch.py                       # erse + company + omie + weather + future-gen
python pricewiz_fetch.py --include-past        # …plus the heavy past-year ENTSO-E pull
python pricewiz_fetch.py --erse-only           # regenerate tariff matrix only
python pricewiz_fetch.py --omie-only           # refresh OMIE only
python pricewiz_fetch.py --company-only        # regenerate company tariff table only
python pricewiz_fetch.py --weather-only        # refresh weather.data only
python pricewiz_fetch.py --entsoe-future-only  # refresh future_eolic/future_solar only
python pricewiz_fetch.py --entsoe-past-only    # 1-year past_<type>.data refresh (slow)
python pricewiz_fetch.py --config other.json   # override config path
python pricewiz_fetch.py -v                    # DEBUG logging
```

The default run skips `--entsoe-past-only` because a full year × ~12 PSR
categories is hundreds of HTTP requests; pass `--include-past` (or
`--entsoe-past-only`) when you want it.

## API keys

| Variable | Required for | Where to get it |
|---|---|---|
| `ENTSOE_API_KEY` | `future_*.data`, `past_*.data` | https://transparency.entsoe.eu/ → My Account → Web API Security Token |
| `SOLCAST_API_KEY` | *(optional)* probe of Solcast's solar-irradiance endpoint | https://toolkit.solcast.com.au/ |

`weather.data` always uses Open-Meteo (free, no key) for the temperature
and weather-code fields because Solcast is solar-irradiance-only and does
not expose WMO weather codes. When `SOLCAST_API_KEY` is set, the fetcher
also probes Solcast for visibility/logging — failures there are
non-fatal.

## Location input

The weather and ENTSO-E fetchers need a postal code. They look for it in
this order:

1. `~/.pricewiz/postalcode.data` — plain text (`4250-320`) or JSON
   (`"4250-320"` or `{"local":"4250-320"}`).
2. `../gui-mod/data/user_energy_profile.json` — the file the GUI writes
   when the user submits their energy profile (`{"local":"4250-320", …}`).

A missing or malformed postal code aborts the weather and ENTSO-E
fetchers (loud error in the log + non-zero exit); the OMIE / ERSE /
company writers are unaffected.

## Configuration (`config.json`)

```json
{
  "output_folder": "~/.pricewiz",
  "log_file": "fetch.log",
  "erse":    { "output_file": "erse.data" },
  "omie":    { "output_file": "omie.data" },
  "company": { "output_file": "comp.data" },
  "weather": {
    "output_file": "weather.data",
    "solcast_api_key_env": "SOLCAST_API_KEY",
    "fallback_provider": "open-meteo"
  },
  "entsoe": {
    "api_key_env": "ENTSOE_API_KEY",
    "future_hours": 24,
    "past_days": 365,
    "future_eolic_file": "future_eolic.data",
    "future_solar_file": "future_solar.data",
    "past_prefix": "past_",
    "request_pause_seconds": 0.2
  },
  "postalcode": {
    "input_file": "postalcode.data",
    "fallback_energy_profile": "../gui-mod/data/user_energy_profile.json"
  }
}
```

Any key omitted from the user file falls back to its built-in default.

## Install as a systemd user service

```bash
# Deploy the script and config
mkdir -p ~/pricewiz
cp pricewiz_fetch.py config.json ~/pricewiz/

# Install the units
mkdir -p ~/.config/systemd/user
cp pricewiz-omie.service pricewiz-omie.timer \
   pricewiz-erse.service pricewiz-erse.timer \
   ~/.config/systemd/user/

systemctl --user daemon-reload
systemctl --user enable --now pricewiz-omie.timer pricewiz-erse.timer

# Keep user services alive after logout (required for the timers to fire)
sudo loginctl enable-linger $USER
```

Cadence:

| Timer | Schedule |
|---|---|
| `pricewiz-omie.timer` | every 30 min + catch-up after missed activations |
| `pricewiz-erse.timer` | Mondays 03:00 + once at boot |

Inspection:

```bash
systemctl --user list-timers pricewiz-*
journalctl --user -u pricewiz-omie.service -f
```

## Tests

```bash
python -m unittest test_pricewiz_fetch.py -v
```

42 test cases covering: every ERSE (cycle, season, day-type) permutation,
validation rejection of malformed matrices, OMIE DST expansion
(23 / 24 / 25 hour days), config precedence and merge semantics, atomic
file-write lifecycle, the `write_omie` behaviour (7-key window shape,
correct offset → date mapping, zero-fill of missing history days,
tomorrow zero-fill, today-missing fatal), and the company tariff dataset
(shape, string values, supplier price ordering, intra-supplier cycle
relationships, 4-decimal format, validation rejection of empty/missing/
non-string/unparseable/implausible values).

## Documentation

The project's HTML documentation is generated by [Doxygen](https://www.doxygen.nl/)
from the source code annotations and the three markdown narrative pages
(`README.md`, `CONSUMER_GUIDE.md`, `API_REFERENCE.md`).

```bash
sudo apt install doxygen          # one-time
doxygen Doxyfile                  # build into docs/html/
xdg-open docs/html/index.html     # view
```

The pre-built `docs/html/` directory may be committed to the repo so
team members and graders can browse without installing Doxygen
themselves. If the source changes, re-run `doxygen Doxyfile` and commit
the regenerated HTML.

## Reading from the Calculation block

```python
import json, pathlib
erse = json.loads((pathlib.Path.home() / ".pricewiz/erse.data").read_text())
omie = json.loads((pathlib.Path.home() / ".pricewiz/omie.data").read_text())

# Today's price at temporal_index (0..95)
spot_price_today = omie["0"][temporal_index]

# Tomorrow's price at the same quarter-hour offset
spot_price_tomorrow = omie["+1"][temporal_index]
# If "+1" is all zeros, D+1 isn't published yet.

# Yesterday's price for comparison
spot_price_yesterday = omie["-1"][temporal_index]

# Tariff segment
tariff_segment = erse[tariff_type][season][day_type][temporal_index]  # V / NV / C / P

# Company tariff lookup (string values — convert to float on read)
comp = json.loads((pathlib.Path.home() / ".pricewiz/comp.data").read_text())
edp_simple = float(comp["EDP Comercial"]["SIMPLE"])     # → 0.172
edp_peak   = float(comp["EDP Comercial"]["TRI-PEAK"])   # → 0.2236
```