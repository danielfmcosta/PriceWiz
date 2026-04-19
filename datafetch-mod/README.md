# PriceWiz — Data Fetch Block (v2)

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
| `~/.pricewiz/omie.data` | OMIE day-ahead prices, **today only** | Flat `[float, × 96]` — matches README |
| `~/.pricewiz/omie_multi.data` | OMIE prices for today + N days ahead, with availability flags | `[{date, data, values}, …]` |
| `~/.pricewiz/fetch.log` | Log output | Plain text |

Slot convention: index `i ∈ [0, 96)` covers `[i·15min, (i+1)·15min)` of the
local day.

## Design

- **Config-driven.** Paths and the OMIE fetch window come from
  `config.json`; no source edits to retarget.
- **One-shot execution.** The script populates the files once and exits.
  Recurring execution is delegated to systemd timers — more resilient than
  an in-process scheduler, no dependency on the `schedule` library, and
  automatic catch-up via `Persistent=true`.
- **Two OMIE formats in parallel.** `omie.data` stays a flat 96-float array
  so the existing Calculation-block contract doesn't break. `omie_multi.data`
  is a richer sidecar carrying future days with explicit availability flags;
  consumers can migrate to it at their own pace.

## Install

```bash
pip install OMIEData pandas
```

## Run manually

```bash
python pricewiz_fetch.py                       # both files, exit 0/1
python pricewiz_fetch.py --erse-only           # regenerate tariff matrix only
python pricewiz_fetch.py --omie-only           # refresh OMIE only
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
    "output_file":    "omie.data",
    "multi_day_file": "omie_multi.data",
    "days_ahead":     2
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

Covers every ERSE (cycle, season, day-type) permutation, validation
rejection of malformed matrices, OMIE DST expansion (23 / 24 / 25 hour
days), config precedence and merge semantics, and atomic file-write
lifecycle.

## Reading from the Calculation block

```python
import json, pathlib
erse = json.loads((pathlib.Path.home() / ".pricewiz/erse.data").read_text())
omie = json.loads((pathlib.Path.home() / ".pricewiz/omie.data").read_text())

tariff_segment = erse[tariff_type][season][day_type][temporal_index]  # V / NV / C / P
spot_price     = omie[temporal_index]                                  # EUR/MWh
```

For lookahead (e.g. the "Next peak at 18:45" label), read `omie_multi.data`
and pick the first record whose `data == "available"` and whose `date`
covers the target time.
