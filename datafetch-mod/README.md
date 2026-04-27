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
| `~/.pricewiz/minmax_omie.data` | Min/max OMIE price over the past week | `{"min": float, "max": float}` |
| `~/.pricewiz/comp.data` | Per-supplier reference tariffs by cycle (EUR/kWh) | `{name: {SIMPLE, BI-PEAK, BI-VALLEY, TRI-PEAK, TRI-SHOULDER, TRI-VALLEY}}` (string values) |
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
pip install OMIEData "pandas<=1.5.3"
```

**WSL / fresh Ubuntu gotchas** — if you hit errors on the first run:

- **`'DataFrame' object has no attribute 'append'`** — you have pandas ≥ 2.0.
  OMIEData needs ≤ 1.5.3. Use the pinned version above.
- **`unsupported locale setting`** — OMIEData calls `setlocale(LC_NUMERIC, "en_DK.UTF-8")`.
  Generate it once:
  ```bash
  sudo locale-gen en_DK.UTF-8 && sudo update-locale
  ```
- **Silent `fetch.log` (0 bytes)** — only happens if an imported library
  pre-configures the root logger; the script clears existing handlers on
  startup, so on any recent version this is fixed.

## Run manually

```bash
python pricewiz_fetch.py                       # all files, exit 0/1
python pricewiz_fetch.py --erse-only           # regenerate tariff matrix only
python pricewiz_fetch.py --omie-only           # refresh OMIE only
python pricewiz_fetch.py --company-only        # regenerate company tariff table only
python pricewiz_fetch.py --config other.json   # override config path
python pricewiz_fetch.py -v                    # DEBUG logging
```

## Configuration (`config.json`)

```json
{
  "output_folder": "~/.pricewiz",
  "log_file": "fetch.log",
  "erse": { "output_file": "erse.data" },
  "omie": {
    "output_file":         "omie.data",
    "minmax_file":         "minmax_omie.data",
    "minmax_window_days":  7
  },
  "company": {
    "output_file": "comp.data"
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

44 test cases covering: every ERSE (cycle, season, day-type) permutation,
validation rejection of malformed matrices, OMIE DST expansion
(23 / 24 / 25 hour days), config precedence and merge semantics, atomic
file-write lifecycle, the `write_omie` behaviour (7-key window shape,
correct offset → date mapping, zero-fill of missing history days,
tomorrow zero-fill, today-missing fatal, minmax-excludes-today,
empty-history fallback), and the company tariff dataset (shape, string
values, supplier price ordering, intra-supplier cycle relationships,
4-decimal format, validation rejection of empty/missing/non-string/
unparseable/implausible values).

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

# Weekly min/max for chart axis scaling
mm = json.loads((pathlib.Path.home() / ".pricewiz/minmax_omie.data").read_text())
y_min, y_max = mm["min"], mm["max"]

# Company tariff lookup (string values — convert to float on read)
comp = json.loads((pathlib.Path.home() / ".pricewiz/comp.data").read_text())
edp_simple = float(comp["EDP Comercial"]["SIMPLE"])     # → 0.172
edp_peak   = float(comp["EDP Comercial"]["TRI-PEAK"])   # → 0.2236
```