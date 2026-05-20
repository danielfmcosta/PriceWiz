# PriceWiz — Forecast Block (`forecast-mod/`)



## Purpose

This module produces a **72-hour OMIE price forecast** in quarter-hour
(15-minute) resolution. The Calculation block reads `forecast.data` as a
**fallback** whenever `omie.data` has zero-filled slots — for example, when
the D+1 OMIE publication has not yet happened (before ~13:00 each day), or
when an upstream network fetch fails.

This module forecasts **only the OMIE wholesale price** (used by the
"Indexed" tariff option in the device GUI). Fixed-rate tariffs (Simple,
Bi-hourly, Tri-hourly) do not need forecasting — their prices are known
in advance and are handled entirely by the Calculation block.

---

## Files in this folder

| File | Description |
|---|---|
| `pricewiz_forecast_1.py` | Main forecast module — the only code file. Reads upstream data, runs the ARX model, writes `forecast.data`. |
| `test_pricewiz_forecast.py` | Unit tests (28 tests). Run with `python -m unittest test_pricewiz_forecast.py -v`. |
| `config.json` | Configuration file — paths, horizon, filenames. Auto-discovered by the script. |
| `pricewiz-forecast.service` | systemd service unit (one-shot) — runs the forecast once per trigger. |
| `pricewiz-forecast.timer` | systemd timer unit — fires every 30 minutes, 15 min after `pricewiz-omie.timer`. |
| `README_1.md` | This file. |

---

## Architecture: where this module fits

```
                              ~/.pricewiz/
                          ┌──────────────────┐
  datafetch-mod           │  omie.data       │          calc-mod
  (António's team)  ────► │  erse.data       │ ◄────  (Luís's team)
                          │  exog.data       │
                          │  pv.data         │          gui-mod
  forecast-mod      ────► │  forecast.data   │ ◄────  (GUI team)
  (this module)           │                  │
                          └──────────────────┘
```

The forecast module **reads** from `~/.pricewiz/`:
- `omie.data` — the 7-key rolling window of official OMIE prices (mandatory)
- `exog.data` — ENTSO-E wind/solar/load forecasts + gas/CO2 (optional)

The forecast module **writes** to `~/.pricewiz/`:
- `forecast.data` — the 72h quarter-hour forecast

The forecast module **never calls any external API** — it only reads files
that the Data Fetch team places in `~/.pricewiz/`. This strict separation
means the forecast can run offline from cached data, and the Data Fetch team
can change their API implementation without touching this module.

---

## The mathematical model

### Overview

A centred ARX(1, 96) with horizon-dependent prediction band:

```
P̂(t) = μ_seasonal(t)
      + φ · [P(t-96) − μ_seasonal(t-96)]
      + Σᵢ βᵢ · [Xᵢ(t) − X̄ᵢ]
```

| Symbol | Meaning |
|---|---|
| `μ_seasonal(t)` | Hour-of-week historical mean OMIE price, built from the rolling window |
| `φ` | AR(1) persistence coefficient on the 24h-ago deviation (~0.45) |
| `P(t-96)` | Observed price 96 slots (24h) ago; for h > 96 uses own forecast recursively |
| `Xᵢ(t)` | Forecast of exogenous driver i (wind, solar, load, gas, CO2) |
| `X̄ᵢ` | Long-run reference level of driver i |
| `βᵢ` | Sensitivity: price change per unit deviation of driver i |

### Exogenous drivers and sign locks

The sign of each coefficient is fixed by **merit-order economics** — the
ranking of power plants by marginal cost that determines the OMIE clearing
price. The `validate_params()` function **rejects** any parameter file that
violates these signs.

| Driver Xᵢ | Sign of βᵢ | Why |
|---|---|---|
| Iberian wind generation (GW) | **negative** | More wind → CCGT displaced from merit order → lower price |
| Iberian solar generation (GW) | **negative** | Same mechanism; larger effect during peak sun hours |
| Iberian total load (GW) | **positive** | More demand → more expensive units dispatched → higher price |
| Gas TTF day-ahead (€/MWh_th) | **positive** | CCGT marginal cost ≈ gas_price / η_CCGT (~1.8× pass-through) |
| CO2 EU-ETS (€/t) | **positive** | Adds to CCGT marginal cost via emission factor (~0.4 t/MWh) |

The reference levels (`wind_bar`, `solar_bar`, etc.) centre the model so
that contributions are **deviations from normal** — when all drivers are at
their reference level, the forecast equals the seasonal mean plus the AR
correction.

### Prediction band (uncertainty)

Forecast uncertainty grows with the horizon, following the standard
treatment in Nowotarski & Weron (2018, *Renewable and Sustainable Energy
Reviews*):

```
σ(h) = σ_e · √(h / 96)
band_low(t)  = P̂(t) − 1.645 · σ(h)
band_high(t) = P̂(t) + 1.645 · σ(h)
```

This means the 90% prediction band roughly **triples in width** from slot 0
to slot 288. The GUI does not display the band — it is stored in
`forecast.data` for internal use and debugging.

### Seasonal mean construction

The seasonal mean `μ_seasonal(t)` is built by binning all non-zero prices
from `omie.data` by (weekday, quarter-hour-of-day). With the 7-key rolling
window (`"-5"` to `"+1"`), most of the 672 bins (7 weekdays × 96 slots)
receive at least one observation. Bins without observations receive the
**global mean** of all observed prices — no hard-coded price floor is
assumed.

### Recursive AR beyond 24h

For forecast slots beyond 96 (h > 24h), the AR lag `P(t-96)` falls inside
the forecast window itself. The model closes this loop by using its own
earlier point forecast as the lag value — this is the textbook recursive AR
approach and is how the forecast extends cleanly to 72h.

---

## Upstream data contracts

### omie.data (mandatory)

Written by `pricewiz_fetch.py` (Data Fetch team). Shape:

```json
{
  "-5": [96 floats, EUR/MWh],
  "-4": [96 floats],
  "-3": [96 floats],
  "-2": [96 floats],
  "-1": [96 floats],
  "0":  [96 floats, today],
  "+1": [96 floats, tomorrow — may be zero-filled before ~13:00]
}
```

Each vector has exactly 96 entries (one per 15-minute slot of the day).
Zero values are treated as "not yet published" and are excluded from the
seasonal mean and history.

### exog.data (optional — graceful degradation)

Written by the Data Fetch team's ENTSO-E fetcher. Shape:

```json
[
  {"wind": 6.8, "solar": 0.0, "load": 28.5, "gas": 32.1, "co2": 78.0},
  {"wind": 6.9, "solar": 0.1, "load": 28.3, "gas": 32.1, "co2": 78.0},
  ...
]
```

A JSON list of records, one per 15-minute slot, oldest first. Wind and
solar are in GW (Iberian total: ES + PT); load in GW; gas in EUR/MWh_th;
CO2 in EUR/t.

If `exog.data` is missing, the forecast degrades to a pure seasonal + AR
model. If individual keys are missing from a record, they contribute 0.
**The forecast never crashes due to missing exogenous data.**

### pv.data (NOT read by this module)

Written by the Data Fetch team's Solcast fetcher. Contains the local PV
power forecast for the user's home installation. This file is consumed by
the **Calculation block** for the self-consumption term `E_PV` in
`Cost_h = max(0, E_load − E_PV) × EC_final` — the forecast module does not
touch it.

---

## Output: forecast.data

Written atomically to `~/.pricewiz/forecast.data`. Two views of the same
data:

```json
{
  "generated_at": "2026-05-19T14:30:00",
  "origin":       "2026-05-19T14:30:00",
  "horizon_slots": 288,
  "params_used":  { "phi": 0.45, "beta_wind": -2.8, ... },

  "day_vectors": {
    "0":  [96 floats, EUR/MWh, today],
    "+1": [96 floats, tomorrow],
    "+2": [96 floats, day after tomorrow]
  },

  "forecast": [
    {
      "slot": 0,
      "timestamp": "2026-05-19T14:30:00",
      "p_hat":      85.32,
      "sigma":      1.22,
      "band_low":   83.31,
      "band_high":  87.33,
      "components": {
        "seasonal": 82.15,
        "ar":        1.18,
        "exog": {
          "wind":  -1.12,
          "solar": -0.42,
          "load":   3.45,
          "gas":    0.0,
          "co2":    0.08
        }
      }
    },
    ...288 entries...
  ]
}
```

**`day_vectors`** mirrors the shape of `omie.data` — the Calculation block's
`merge_data()` function reads these with the same slot indexing logic it
already uses for `omie.data`.

**`forecast`** is the linear per-slot detail with the prediction band and
per-driver contribution breakdown. Useful for debugging ("why is the
forecast high at 19:00?") and offline analysis.

---

## Configuration: config.json

```json
{
  "output_folder": "~/.pricewiz",
  "log_file": "fetch.log",
  "omie": {
    "output_file": "omie.data"
  },
  "forecast": {
    "output_file": "forecast.data",
    "exog_file": "exog.data",
    "params_file": "forecast_params.data",
    "horizon_slots": 288
  }
}
```

Any key omitted falls back to its built-in default. The config is
auto-discovered next to the script or in `~/.pricewiz/config.json`.

---

## Custom model parameters: forecast_params.data

To override the built-in coefficients (e.g. after an OLS re-fit on
historical data), create `~/.pricewiz/forecast_params.data`:

```json
{
  "phi": 0.42,
  "beta_wind": -3.10,
  "beta_solar": -2.90,
  "beta_load": 4.80,
  "sigma_e": 10.5
}
```

Only the keys you want to override need to be present. The module merges
them over the defaults. If any sign lock is violated, the module rejects the
file and falls back to defaults — this prevents a bad OLS re-fit from
producing economically nonsensical forecasts.

---

## How to run

```bash
# One-shot (normal operation, triggered by systemd timer)
python pricewiz_forecast_1.py

# Override config path
python pricewiz_forecast_1.py --config /path/to/config.json

# Only forecast 24h instead of 72h
python pricewiz_forecast_1.py --horizon 96

# Verbose (DEBUG-level logging)
python pricewiz_forecast_1.py -v
```

Exit code: 0 on success, 1 on failure. All errors are logged to
`~/.pricewiz/fetch.log` (shared log with the Data Fetch block).

---

## Install as a systemd user timer

```bash
mkdir -p ~/.config/systemd/user
cp pricewiz-forecast.service pricewiz-forecast.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now pricewiz-forecast.timer
```

The timer fires every 30 minutes, offset by 15 minutes from the OMIE timer,
ensuring the forecast always reads the freshest `omie.data`. No manual
intervention needed after installation.

---

## Testing

```bash
cd forecast-mod/
python -m unittest test_pricewiz_forecast.py -v
```

28 tests covering:
- Parameter validation (sign locks, range checks)
- Seasonal mean construction (empty bins, global mean fallback)
- History stitching (zero-skip, non-zero preservation)
- Exogenous contributions (None handling, missing keys, sign verification)
- Core forecast (horizon length, sigma monotonicity, band symmetry, origin snapping, recursive AR, zero-exog baseline)
- Day-vector reshaping (3-day coverage, slot alignment, gap-fill verification)
- End-to-end pipeline (file creation, shape validation, missing omie.data handling, day_vectors/forecast consistency)

---

## Limitations and future work

**Coefficient calibration.** The shipped `DEFAULT_PARAMS` are
sign-consistent literature values, not estimated on Iberian data. They give
a working forecast but should be refined via OLS on at least 12 months of
historical OMIE + ENTSO-E data. Write the result to
`~/.pricewiz/forecast_params.data` — no code change needed.

**Negative prices.** The model is linear and can produce negative forecasts
during high-renewables periods. This is correct — the OMIE has been clearing
at €0 and below since the 15-min MTU transition.

**Graceful degradation.** Each upstream source can fail independently.
Missing `exog.data` → pure seasonal+AR. Missing individual drivers → zero
contribution. The forecast pipeline never refuses to produce output.

**Not a black box.** Every hour's forecast exposes a per-driver breakdown
in `components.exog`. This is useful for debugging and for optionally
annotating the GUI: "price is high because of gas spike".

**Re-estimation cadence.** Plan to re-fit the coefficients every 6 months.
The Iberian generation mix shifts continuously (more solar capacity each
year, evolving CCGT role), and the βᵢ magnitudes will drift even if the
signs do not.
