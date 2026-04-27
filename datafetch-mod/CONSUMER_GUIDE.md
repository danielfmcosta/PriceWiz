# PriceWiz data-fetch — consumer guide

You're writing the calculation block, the GUI, or anything else that needs
OMIE spot prices or ERSE tariff labels. This is the short version.

## Where the data lives

```
~/.pricewiz/erse.data         ERSE tariff matrix
~/.pricewiz/omie.data         OMIE rolling 7-day window keyed by day offset
~/.pricewiz/minmax_omie.data  {"min": float, "max": float} over the past week
~/.pricewiz/comp.data         Per-supplier reference tariffs by cycle (EUR/kWh)
```

Files are written atomically. If the file exists, it's complete — never
partial. You can read at any time without coordination.

## erse.data

```python
import json
erse = json.load(open("/home/you/.pricewiz/erse.data"))

# Schema: erse[cycle][season][day_type] -> list of 96 strings
vec = erse["CICLO-SEMANAL TRI"]["WINTER"]["WEEKDAY"]
#       tariff cycle               season    day type

len(vec)    # 96 — one label per 15-minute slot (slot 0 = 00:00, slot 95 = 23:45)
vec[38]     # "P"  (the slot covering 09:30-09:45 on a winter weekday)
```

Keys:

| Level | Values |
|---|---|
| cycle | `"CICLO-DIARIO BI"`, `"CICLO-DIARIO TRI"`, `"CICLO-SEMANAL BI"`, `"CICLO-SEMANAL TRI"` |
| season | `"WINTER"`, `"SUMMER"` |
| day_type | `"WEEKDAY"`, `"SATURDAY"`, `"SUNDAY"` |
| label | `"V"` (Vazio) or `"NV"` (Fora de Vazio) for BI cycles; `"V"`, `"C"` (Cheias), `"P"` (Ponta) for TRI cycles |

## omie.data

```python
omie = json.load(open("/home/you/.pricewiz/omie.data"))
# Dict keyed by relative day offset; each value is 96 floats (EUR/MWh)
# {
#   "-5": [...96 floats...],   # 5 days ago
#   "-4": [...96 floats...],
#   "-3": [...96 floats...],
#   "-2": [...96 floats...],
#   "-1": [...96 floats...],   # yesterday
#   "0":  [...96 floats...],   # today
#   "+1": [...96 floats...]    # tomorrow (zeros if unpublished)
# }

omie["0"][38]    # today's price at 09:30-09:45
omie["-1"][38]   # yesterday's price at the same quarter-hour
omie["+1"][38]   # tomorrow's price at the same quarter-hour
```

The hourly OMIE data is expanded ×4 into quarter-hour slots — four
consecutive slots within a day always share the same value.

### Checking if tomorrow is published

OMIE publishes D+1 prices around 13:00 Lisbon time. Before that, `omie["+1"]`
is all zeros:

```python
if any(v != 0.0 for v in omie["+1"]):
    use_tomorrow(omie["+1"])
else:
    # D+1 not yet published; fall back
    ...
```

The same check works for any historical day — a missing day comes back
as 96 zeros and is logged as a warning at fetch time. You can also check
whether the file has all expected keys:

```python
expected = {"-5", "-4", "-3", "-2", "-1", "0", "+1"}
assert set(omie.keys()) == expected
```

## minmax_omie.data

For chart axis scaling, threshold colours, "the highest price this week
was..." labels, etc.:

```python
mm = json.load(open("/home/you/.pricewiz/minmax_omie.data"))
y_min = mm["min"]    # float, EUR/MWh
y_max = mm["max"]    # float, EUR/MWh
```

Computed over the past 7 days (configurable via `minmax_window_days`),
*excluding* today and tomorrow — so the range stays stable as today's
prices move. If the past week's data wasn't available in the OMIE
response (very rare), both values are `0.0`; guard against that if you
divide by `(max - min)`.

## comp.data

Per-supplier reference tariffs (EUR/kWh) across the cycle types. Five
suppliers, each with six cycle entries. Values are JSON strings — convert
with `float()` on read.

```python
comp = json.load(open("/home/you/.pricewiz/comp.data"))
# {
#   "Luzboa":        {"SIMPLE": "0.1550", "BI-PEAK": "0.1782", "BI-VALLEY": "0.0853",
#                     "TRI-PEAK": "0.2015", "TRI-SHOULDER": "0.1628", "TRI-VALLEY": "0.0775"},
#   "Coopérnico":    {…},
#   "Goldenergy":    {…},
#   "Iberdrola":     {…},
#   "EDP Comercial": {…}
# }

# Single rate
edp_simple = float(comp["EDP Comercial"]["SIMPLE"])     # 0.172

# Cycle rate — pick the right key from the user's contract type
def rate_for(supplier, cycle, period):
    """cycle ∈ {'SIMPLE', 'BI', 'TRI'}; period ∈ ERSE label."""
    if cycle == "SIMPLE":
        return float(comp[supplier]["SIMPLE"])
    if cycle == "BI":
        return float(comp[supplier][f"BI-{'PEAK' if period == 'NV' else 'VALLEY'}"])
    if cycle == "TRI":
        # ERSE labels P/C/V → comp keys TRI-PEAK / TRI-SHOULDER / TRI-VALLEY
        mapping = {"P": "TRI-PEAK", "C": "TRI-SHOULDER", "V": "TRI-VALLEY"}
        return float(comp[supplier][mapping[period]])
```

Cycle key map:

| `comp.data` key | ERSE label | Meaning |
|---|---|---|
| `SIMPLE` | (none) | Flat single-rate tariff |
| `BI-PEAK` | `NV` | Bi-hourly, fora-de-vazio |
| `BI-VALLEY` | `V` | Bi-hourly, vazio |
| `TRI-PEAK` | `P` | Tri-hourly, ponta |
| `TRI-SHOULDER` | `C` | Tri-hourly, cheias |
| `TRI-VALLEY` | `V` | Tri-hourly, vazio |

The reference values aren't taken from public rate cards (Portuguese retail
tariffs aren't published in machine-readable form) — they're plausible
stand-ins. To update them, edit `COMPANY_BASE_RATES` and `CYCLE_RATIOS` in
`pricewiz_fetch.py` and let the next run regenerate the file.

## Slot index from a datetime

```python
def slot_of(t):  # t: datetime.time or datetime.datetime
    return t.hour * 4 + t.minute // 15

slot_of(datetime.now().time())   # -> index into omie[0:96] or any erse vector
```

To get "now + k quarter-hours" in `omie.data`:

```python
future_slot = slot_of(datetime.now()) + k
# future_slot may exceed 95 — it just keeps indexing into tomorrow's half.
# If future_slot >= 192, you've gone past what this file covers.
price_later = omie[future_slot]
```

## Refresh cadence

| File | How often it's rewritten |
|---|---|
| `erse.data`, `comp.data` | Weekly (static-ish, regenerated cheaply) |
| `omie.data`, `minmax_omie.data` | Every 30 minutes |

If you're polling, once per minute is plenty — the file won't change more
often than that. The writer doesn't signal anything; `stat()` on the file
if you need to detect updates.

## Building the 24h forecast window (task W6-1H)

The 24h forecast bar-chart is built on the calculation-block side from
the files above — no new fetch output is needed. `omie.data` already
contains today and tomorrow side by side, which is enough for any 24h
window regardless of what time of day you start looking.

```python
import json, datetime as dt

omie = json.load(open("/home/you/.pricewiz/omie.data"))
erse = json.load(open("/home/you/.pricewiz/erse.data"))

# 1. Concatenate today + tomorrow into a single 192-slot stream.
stream = omie["0"] + omie["+1"]    # 96 + 96 floats; "+1" may be all zeros

# 2. Slice 96 slots (24h) starting at "now".
now = dt.datetime.now()
now_slot = now.hour * 4 + now.minute // 15
window = stream[now_slot : now_slot + 96]
# len(window) == 96 always — stream has 192 slots so the slice never overruns.
# If tomorrow isn't published yet, trailing slots will be 0.0.

if window[-1] == 0.0 and window[-4:] == [0.0] * 4:
    # Window crosses into unpublished territory. Decide what to do —
    # render a partial chart, a skeleton, a "D+1 not available" banner, etc.
    ...

# 3. Aggregate 96 quarter-hour slots into 12 bars (8 slots = 2h each).
bars = [sum(window[i*8:(i+1)*8]) / 8 for i in range(12)]   # mean per 2h

# 4. Color each bar from the ERSE tariff at its midpoint slot.
cycle, season, day_type = "CICLO-SEMANAL TRI", "WINTER", "WEEKDAY"  # user's config
erse_today    = erse[cycle][season][day_type]
erse_tomorrow = erse[cycle][season][day_type]   # resolve day_type for tomorrow too

COLOR = {"V": "green", "C": "yellow", "P": "red", "NV": "red"}
colors = []
for i in range(12):
    midpoint = now_slot + i*8 + 4
    if midpoint < 96:
        label = erse_today[midpoint]
    else:
        label = erse_tomorrow[midpoint - 96]
    colors.append(COLOR[label])
```

Two edge cases worth handling explicitly:

- **Tomorrow not yet published.** Before ~13:00 Lisbon time, `omie["+1"]`
  is zero-filled. Any 24h window starting after ~00:00 today will
  include some of those zeros at the right edge. The GUI needs to decide
  whether to render them as zero bars, skip them, or display a skeleton
  / "data pending" state.
- **Day-type rollover at midnight.** If the window crosses midnight into
  tomorrow, tomorrow may be a different day_type (Friday → Saturday,
  Saturday → Sunday). Resolve `day_type` per date before indexing `erse`.

For longer-range trend charts, you also have history available:
`omie["-1"]`, `omie["-2"]`, …, `omie["-5"]`. Concatenate as needed.