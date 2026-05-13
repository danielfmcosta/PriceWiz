# PriceWiz — Forecast Block

Implements the contract from the project README: produces a 72h OMIE price
forecast in `~/.pricewiz/forecast.data` that the Calculation block uses as
fallback whenever `omie.data` has zero-filled slots (D+1 not yet published,
network downtime, etc.).

```
[DATA FETCH] ──> [STORAGE (~/.pricewiz/)] <──> [CALCULATION] <──> ...
                       ^
[FORECAST] ─────┘
   ^
   └── this module
```

## Why this module exists

OMIE publishes D+1 prices around 13:00 Lisbon time. Until then, the
Calculation block has only today's official prices — the 24h forecast window
it shows the user runs off the end of the published data and gets filled
with zeros. The same happens whenever an upstream fetch fails. This module
fills those gaps with a model-based prediction so the device always has 24h
of price data to show, regardless of what time of day it is.

## Files produced

| Path | Content | Format |
|---|---|---|
| `~/.pricewiz/forecast.data` | 72h quarter-hour OMIE point forecast plus 90% band | See below |
| `~/.pricewiz/fetch.log` | Log output (shared with `pricewiz_fetch`) | Plain text |

`forecast.data` has two views of the same data:

```json
{
  "generated_at": "2026-05-12T17:00:00",
  "origin": "2026-05-12T17:00:00",
  "horizon_slots": 288,
  "params_used": { ... },
  "day_vectors": {
    "0":  [...96 floats...],
    "+1": [...96 floats...],
    "+2": [...96 floats...]
  },
  "forecast": [
    {
      "slot": 0,
      "timestamp": "2026-05-12T17:00:00",
      "p_hat": 70.38,
      "sigma": 1.22,
      "band_low": 68.37,
      "band_high": 72.39,
      "components": {
        "seasonal": 70.18, "ar": 0.20,
        "exog": {"wind": 0.0, "solar": 0.0, ...}
      }
    },
    ...
  ]
}
```

- `day_vectors` mirrors the shape of `omie.data` (per-day 96-slot vectors
  keyed by relative date offset). The Calculation block reads these.
- `forecast` is the linear per-slot detail with prediction band and per-driver
  breakdown of each hour's price. Useful for debugging and offline analysis.

## Design

- **Config-driven.** Paths and the horizon come from `config.json`; no source
  edits to retarget.
- **One-shot execution.** The script runs once and exits. Recurring execution
  is delegated to systemd timers, same as `pricewiz_fetch`.
- **Graceful degradation.** Missing `exog.data` → pure seasonal+AR forecast.
  Missing `forecast_params.data` → ship sane built-in defaults. Missing
  `omie.data` → fatal (you need history to build the seasonal mean).
- **Sign-locked coefficients.** Merit-order economics fix the sign of every
  exogenous coefficient. The module rejects a parameter file that violates
  any of those signs.

## The mathematical model

A centred ARX(1, 96) with horizon-dependent prediction band:

```
P_hat(t) = mu_seasonal(t) + phi · [P(t-96) - mu_seasonal(t-96)]
                          + Σᵢ βᵢ · [Xᵢ(t) - X̄ᵢ]
sigma(h) = sigma_e · √(h / 96)
band_low(t)  = P_hat(t) - 1.645 · sigma(h)
band_high(t) = P_hat(t) + 1.645 · sigma(h)
```

`mu_seasonal(t)` is the per-hour-of-week historical mean over the OMIE rolling
window. The AR lag is 96 slots (24h); for slots beyond the first day, the
recursion uses the model's own earlier predictions. The 90% band widens with
the square root of the horizon, following Nowotarski & Weron (2018,
*Renewable and Sustainable Energy Reviews*).

Exogenous drivers Xᵢ and their sign-locked coefficients:

| Driver Xᵢ                 | Sign of βᵢ | Source                                |
|---------------------------|-----------|---------------------------------------|
| Wind generation (GW)      | **−**     | ENTSO-E day-ahead wind forecast       |
| Solar generation (GW)     | **−**     | ENTSO-E day-ahead solar forecast      |
| Load / demand (GW)        | **+**     | ENTSO-E day-ahead total load forecast |
| Gas TTF (€/MWh_th)        | **+**     | EEX day-ahead settlement              |
| CO₂ EU-ETS (€/t)          | **+**     | EEX EUA front-month                   |
| Reservoir level (%)       | **−**     | REE ESIOS / SNIRH (optional)          |

If any input is missing for a given slot, that driver contributes 0 to the
forecast — the model degrades gracefully rather than refusing to run.

## Required upstream additions

The model needs an `exog.data` file written by a sibling fetcher (proposed
extension to `pricewiz_fetch`). The contract is a JSON list of objects, one
per 15-minute slot, oldest first:

```json
[
  {"wind": 6.8, "solar": 0.0, "load": 28.5, "gas": 32.1, "co2": 78.0, "reservoir": 64.0},
  ...
]
```

Concretely, the team needs to add two upstream sources to `pricewiz_fetch.py`:

1. **ENTSO-E Transparency Platform** (`entsoe-py` Python client). Free token
   by emailing `transparency@entsoe.eu`. Query `wind_and_solar_forecast` and
   `load_forecast` for both `ES` and `PT`, summed to give the Iberian total.
2. **Open-Meteo** (`https://api.open-meteo.com/v1/forecast`). No key, no
   registration. Already in scope for the project's local PV term — reuse
   for cross-checking the ENTSO-E renewables forecast.

Gas TTF and CO₂ EUA can be daily-scraped from EEX or, for the prototype,
treated as user-editable constants. Both move slowly on a 72h horizon.

## Install

```bash
# Only the standard library is needed — no external deps for the model itself.
# (The upstream ENTSO-E fetcher will need: pip install entsoe-py)
```

## Run manually

```bash
python pricewiz_forecast.py                       # run once, exit 0/1
python pricewiz_forecast.py --config other.json   # override config path
python pricewiz_forecast.py --horizon 192         # only forecast 48h
python pricewiz_forecast.py -v                    # DEBUG logging
```

## Configuration (`config.json`)

```json
{
  "output_folder": "~/.pricewiz",
  "log_file": "fetch.log",
  "omie": { "output_file": "omie.data" },
  "forecast": {
    "output_file": "forecast.data",
    "exog_file": "exog.data",
    "params_file": "forecast_params.data",
    "horizon_slots": 288
  }
}
```

Any key omitted from the user file falls back to its built-in default.

## Install as a systemd user service

```bash
# Deploy the script and config
mkdir -p ~/pricewiz
cp pricewiz_forecast.py config.json ~/pricewiz/

# Install the units
mkdir -p ~/.config/systemd/user
cp systemd/pricewiz-forecast.service systemd/pricewiz-forecast.timer \
   ~/.config/systemd/user/

systemctl --user daemon-reload
systemctl --user enable --now pricewiz-forecast.timer
```

Cadence:

| Timer | Schedule |
|---|---|
| `pricewiz-forecast.timer` | every 30 min, offset by 15 min from `pricewiz-omie.timer` |

The 15-minute offset ensures the forecast is regenerated *after* a fresh
`omie.data` is in place, so the seasonal-mean recomputation always uses the
latest history.

## Reading from the Calculation block

The Calculation block reads `forecast.data` the same way it reads
`omie.data`, then merges them slot-by-slot, preferring the official value
whenever it is non-zero. See `calc-mod/pricewiz_calc.py` —
`omie_stream_with_fallback()`.

```python
import json, pathlib
omie     = json.loads((pathlib.Path.home() / ".pricewiz/omie.data").read_text())
forecast = json.loads((pathlib.Path.home() / ".pricewiz/forecast.data").read_text())

# Today's price at slot s, with forecast fallback if omie["0"][s] is 0.0
def price_at(day_offset_key, slot):
    v = omie.get(day_offset_key, [])[slot] if slot < len(omie.get(day_offset_key, [])) else 0.0
    if v != 0.0:
        return v
    return forecast["day_vectors"].get(day_offset_key, [])[slot]
```
