# PriceWiz — Forecast Block (`forecast-mod/`)

## Purpose

This module produces a **72-hour OMIE price forecast** in quarter-hour
(15-minute) resolution, covering the next three local days
(**D+1, D+2, D+3** starting at the next local midnight).

The forecast file is consumed by the Calculation block, which composes
the device-facing price vector as:

```python
# calc-mod/pricewiz_calc.py::merge_data
inc          = omie["+1"]              # 96 floats, may contain zeros
comp         = forecast["+1"]          # 96 floats from this module
for i in range(1, 96):
    if inc[i] == 0:                    # gap-fill the unpublished slots
        inc[i] = comp[i]
full_vector  = omie["0"] + inc + forecast["+2"] + forecast["+3"]
return [p / 1000 for p in full_vector]   # EUR/MWh -> EUR/kWh
```

So the contract this module honours is:

> `forecast.data["day_vectors"]` always contains the three keys
> `"+1"`, `"+2"`, `"+3"`, and each is a 96-float list (EUR/MWh)
> aligned to the local-time 15-min grid for that calendar day.

This module forecasts **only the OMIE wholesale price** (used by the
Indexed tariff option in the device GUI). Fixed-rate tariffs are not
forecast — their per-cycle rates are deterministic and handled directly
by the Calculation block.

---

## Files in this folder

| File | Description |
|------|-------------|
| `pricewiz_forecast_1.py` | Main forecast module — the only code file. Reads upstream data, runs the ARX model, writes `forecast.data`. |
| `test_pricewiz_forecast.py` | Unit + integration tests. Run with `python -m unittest test_pricewiz_forecast.py -v`. |
| `config.json` | Configuration — paths, horizon, filenames. Auto-discovered by the script. |
| `pricewiz-forecast.service` | systemd one-shot service unit. |
| `pricewiz-forecast.timer` | systemd timer — fires every 30 minutes, offset 15 min after `pricewiz-omie.timer`. |
| `README_1.md` | This file. |

---

## Architecture

```
                              ~/.pricewiz/
                          ┌──────────────────┐
  datafetch-mod           │  omie.data       │          calc-mod
  (Data Fetch team) ────► │  future_eolic    │ ◄────  (Calculation team)
                          │  future_solar    │
                          │  irradiance.data │
                          │  co2.data        │          gui-mod
  forecast-mod      ────► │  forecast.data   │ ◄────  (GUI team)
  (this module)           │                  │
                          └──────────────────┘
```

This module **never calls any external API** — it only reads files that
the Data Fetch team places in `~/.pricewiz/`. The strict separation
means the forecast can run offline from cached data, and the Data Fetch
team can change their fetcher implementation without touching this
module.

---

## Upstream data contracts

Every filename and shape below is exactly what `pricewiz_fetch.py`
writes (see `datafetch-mod/OUTPUT_FILES.md` and
`datafetch-mod/config.json`).

### `omie.data` (mandatory)

```json
{
  "-5": [96 floats EUR/MWh], ..., "-1": [96],
  "0":  [96 floats today],
  "+1": [96 floats tomorrow — may be all zeros before ~13:00]
}
```

Each vector has exactly 96 entries (one per 15-min slot of the day).
Zero values are treated as "not yet published" and excluded from the
seasonal mean and history.

### `future_eolic.data` (optional)

Flat JSON list of MW values, one per hour, typically 24 entries (the
ENTSO-E next-24h wind generation forecast). The module expands each
hourly value into four 15-min slots (step interpolation), converts MW
→ GW, and aligns slot 0 to the forecast origin. Slots beyond the file's
coverage receive `None` (zero contribution).

### `future_solar.data` (optional)

Same shape as `future_eolic.data`, for solar.

### `irradiance.data` (optional)

```json
{
  "days": {
    "0":  {"ghi": [96], "dni": [96], "air_temp": [96]},
    "+1": {"ghi": [96], "dni": [96], "air_temp": [96]},
    "+2": {"ghi": [96], "dni": [96], "air_temp": [96]}
  },
  ...
}
```

The module uses `ghi` to extrapolate the solar driver beyond the 24h
ENTSO-E window. A median GW-per-(W/m²) ratio is computed from the slots
where **both** sources are present, then applied to the remaining slots
where only irradiance is available.

### `co2.data` (optional)

```json
{
  "zones": {
    "PT": {"carbon_intensity": 180.0, ...},
    "ES": {"carbon_intensity": 220.0, ...}
  },
  ...
}
```

The Electricity Maps payload is a **single snapshot**, not a forward
trajectory. The module reads `carbon_intensity` (gCO₂eq/kWh) for the
configured zone (`PT` by default; falls back to any available zone),
maps it onto the `co2_bar` scale and holds the value constant over the
72h horizon (persistence forecast).

### Drivers NOT consumed today (graceful zero contribution)

* `load` (Iberian total demand) — no upstream file exists yet.
* `gas`  (TTF day-ahead)        — no upstream file exists yet.

The model has the `beta_load` and `beta_gas` parameters wired up; they
are simply multiplied by zero until those fetchers come online. **No
code change** will be needed when they do — the readers will plug in via
`build_exog_records`.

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
|--------|---------|
| `μ_seasonal(t)` | Hour-of-week historical mean OMIE price, built from the rolling window |
| `φ` | AR(1) persistence on the 24h-ago deviation (~0.45) |
| `P(t-96)` | Observed price 96 slots (24h) ago; for h > 96 uses own forecast recursively |
| `Xᵢ(t)` | Per-slot value of driver i (wind/solar/co2 today; load/gas pending) |
| `X̄ᵢ` | Long-run reference level of driver i (zero deviation = zero contribution) |
| `βᵢ` | Sensitivity: price change per unit deviation of driver i |

### Exogenous drivers and sign locks

Signs are fixed by **merit-order economics** — `validate_params()`
rejects any parameter file that violates these signs.

| Driver Xᵢ | Sign of βᵢ | Why |
|-----------|------------|-----|
| Iberian wind generation (GW)    | **negative** | More wind → CCGT displaced → lower price |
| Iberian solar generation (GW)   | **negative** | Same mechanism; larger effect at midday |
| Iberian total load (GW)         | **positive** | More demand → more expensive units dispatched |
| Gas TTF day-ahead (EUR/MWh_th)  | **positive** | CCGT marginal cost ≈ gas/η_CCGT (~1.8× pass-through) |
| CO2 EU-ETS (EUR/t)              | **positive** | Adds to CCGT marginal cost via emission factor |

### Prediction band (uncertainty)

Forecast uncertainty grows with the horizon, following Nowotarski &
Weron (2018):

```
σ(h) = σ_e · √(h / 96)
band_low(t)  = P̂(t) − 1.645 · σ(h)
band_high(t) = P̂(t) + 1.645 · σ(h)
```

The 90% prediction band roughly **triples in width** from slot 0 to slot
288. The GUI does not display the band — it is stored in `forecast.data`
for internal use and debugging.

### Seasonal mean construction

`μ_seasonal(t)` is built by binning all non-zero prices from `omie.data`
by (weekday, quarter-hour-of-day). With the 7-key rolling window
(`"-5"` to `"+1"`), most of the 672 bins (7 weekdays × 96 slots) receive
at least one observation. Bins without observations get the **global
mean** of all observed prices — no hard-coded price floor.

### Recursive AR beyond 24h

For forecast slots beyond 96, the AR lag `P(t-96)` falls inside the
forecast window itself. The model closes the loop by using its own
earlier point forecast as the lag value — textbook recursive AR,
extending cleanly to 72h.

---

## Output: `forecast.data`

Written atomically. Two views of the same data:

```json
{
  "generated_at": "2026-05-20T14:30:00",
  "origin":       "2026-05-21T00:00:00",
  "horizon_slots": 288,
  "params_used":  { "phi": 0.45, "beta_wind": -2.8, ... },

  "day_vectors": {
    "+1": [96 floats EUR/MWh, tomorrow],
    "+2": [96 floats, day after tomorrow],
    "+3": [96 floats, three days from now]
  },

  "forecast": [
    {
      "slot": 0,
      "timestamp": "2026-05-21T00:00:00",
      "p_hat":     54.27,
      "sigma":      1.22,
      "band_low":  52.26,
      "band_high": 56.28,
      "components": {
        "seasonal": 50.0,
        "ar":        1.85,
        "exog": {
          "wind":  -4.20,
          "solar": -0.00,
          "load":   0.0,
          "gas":    0.0,
          "co2":    0.32
        }
      }
    },
    ...288 entries...
  ]
}
```

* **`day_vectors`** is the shape `calc-mod/pricewiz_calc.py::merge_data`
  consumes directly: `forecast.get("+1")`, `forecast.get("+2")`,
  `forecast.get("+3")`. The `"0"` key is **never** emitted — calc-mod
  uses `omie["0"]` for today.
* **`forecast`** is the linear per-slot detail with the prediction band
  and per-driver contribution breakdown. Useful for debugging ("why is
  the forecast high at 19:00?") and offline analysis.

---

## Configuration: `config.json`

```json
{
  "output_folder": "~/.pricewiz",
  "log_file": "fetch.log",
  "omie": {
    "output_file": "omie.data"
  },
  "forecast": {
    "output_file":     "forecast.data",
    "params_file":     "forecast_params.data",
    "horizon_slots":   288,
    "eolic_file":      "future_eolic.data",
    "solar_file":      "future_solar.data",
    "irradiance_file": "irradiance.data",
    "co2_file":        "co2.data",
    "co2_zone":        "PT"
  }
}
```

Any omitted key falls back to its built-in default. The config is
auto-discovered next to the script or in `~/.pricewiz/config.json`. The
filenames default to the exact names produced by the Data Fetch module
— if the Data Fetch team renames an output, just update this config
file.

---

## Custom model parameters: `forecast_params.data`

To override the built-in coefficients (e.g. after OLS re-fit on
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

Only the keys you want to override need to be present; the module merges
them over the defaults. **If any sign lock is violated, the module
rejects the file and falls back to defaults** — this prevents a bad OLS
re-fit from producing economically nonsensical forecasts.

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

The timer fires every 30 minutes, offset by 15 minutes from the OMIE
timer, so the forecast always reads the freshest `omie.data`. No manual
intervention needed after installation.

---

## Testing

```bash
cd forecast-mod/
python -m unittest test_pricewiz_forecast.py -v
```

47 tests covering:

* Parameter validation (sign locks, range checks)
* Seasonal-mean construction (empty bins, global-mean fallback)
* History stitching (zero-skip, non-zero preservation)
* Exog contribution (None handling, missing keys, sign verification)
* Per-driver readers — `future_eolic.data`, `future_solar.data` (with
  irradiance tail extrapolation), `co2.data` (zone fallback, persistence)
* Forecast origin (always next local midnight, deterministic)
* Core forecast (horizon length, σ monotonicity, band symmetry,
  recursive AR, zero-exog baseline, constant-input fidelity)
* Day-vector reshaping (keys exactly `+1, +2, +3`, no `"0"`,
  slot alignment, full 72h coverage)
* End-to-end pipeline (file shape, missing omie.data handling,
  optional-driver graceful degradation, linear/day-vector consistency)
* **Calc-mod integration contract** — reproduces the exact
  `merge_data()` flow to prove the forecast output is consumable
  unchanged by the rest of the system

---

## Limitations and future work

**Coefficient calibration.** The shipped `DEFAULT_PARAMS` are
sign-consistent literature values, not estimated on Iberian data. They
give a working forecast but should be refined via OLS on at least
12 months of historical OMIE + ENTSO-E data. Write the result to
`~/.pricewiz/forecast_params.data` — no code change needed.

**Missing drivers — load and gas.** The Data Fetch team currently does
not publish a load forecast or gas TTF prices. Their `beta` parameters
and `X_bar` references are wired up, so plugging in a `load.data` /
`gas.data` reader inside `build_exog_records` is a few lines of code
when those files arrive.

**CO2 is a snapshot, not a trajectory.** Electricity Maps' free tier
only exposes the latest value, so the forecast holds it constant. When
a CO2 forward curve becomes available, replace the persistence in
`_build_co2_track` with a proper per-slot read.

**Solar tail extrapolation is approximate.** Beyond the 24h ENTSO-E
window, we project solar generation by GHI ratio. The ratio is derived
from the slots where both ENTSO-E and irradiance overlap. If
`irradiance.data` is missing the tail simply degrades to `X̄_solar`
(zero contribution).

**Negative prices.** The model is linear and can produce negative
forecasts during high-renewables periods. This is correct — OMIE has
been clearing at €0 and below since the 15-min MTU transition.

**Graceful degradation.** Each upstream source can fail independently.
Missing `future_eolic.data` → wind contribution falls back to X_bar.
Missing `irradiance.data` → no solar tail extrapolation. Missing
`co2.data` → no CO2 tilt. The forecast pipeline never refuses to
produce output as long as `omie.data` is present.

**Not a black box.** Every slot exposes a per-driver breakdown in
`components.exog`, useful for debugging and for optionally annotating
the GUI ("price is high because of CCGT-heavy mix").
