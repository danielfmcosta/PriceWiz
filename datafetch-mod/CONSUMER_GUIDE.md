# PriceWiz data-fetch — consumer guide

You're writing the calculation block, the GUI, or anything else that needs
OMIE spot prices or ERSE tariff labels. This is the short version.

## Where the data lives

```
~/.pricewiz/erse.data         ERSE tariff matrix
~/.pricewiz/omie.data         OMIE prices for today + tomorrow (192 floats)
~/.pricewiz/minmax_omie.data  {"min": float, "max": float} over the past week
~/.pricewiz/suppliers.data    Energy suppliers and their average margins (EUR/kWh)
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
# list[float] of length 192 — EUR/MWh
# Slots 0..95   -> today,    00:00 -> 23:45 in 15-minute steps
# Slots 96..191 -> tomorrow, 00:00 -> 23:45 in 15-minute steps

omie[38]        # today's price at 09:30-09:45
omie[96 + 38]   # tomorrow's price at 09:30-09:45
```

The hourly OMIE data is expanded ×4 into quarter-hour slots — four
consecutive slots always share the same value.

### Checking if tomorrow is published

OMIE publishes D+1 prices around 13:00 Lisbon time. Before that, the
tomorrow half of `omie.data` is zero-filled. You can detect this by
checking whether the second half is non-zero:

```python
tomorrow_slice = omie[96:]
if any(v != 0.0 for v in tomorrow_slice):
    # D+1 is real data
    use_tomorrow(tomorrow_slice)
else:
    # D+1 not yet published; fall back
    ...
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

## suppliers.data

Lookup table for the energy retailers offered in the PriceWiz UI. Each
entry carries a numeric `id` (the 1–5 selection key the UI uses) and a
`margin` in EUR/kWh (the midpoint of that supplier's published margin
range, to be added on top of the ERSE-regulated base tariff).

```python
suppliers = json.load(open("/home/you/.pricewiz/suppliers.data"))
# {
#   "Luzboa":        {"id": 1, "margin": 0.0065},
#   "Coopérnico":    {"id": 2, "margin": 0.008},
#   "Goldenergy":    {"id": 3, "margin": 0.01},
#   "EDP Comercial": {"id": 4, "margin": 0.015},
#   "Iberdrola":     {"id": 5, "margin": 0.0125}
# }

margin = suppliers["EDP Comercial"]["margin"]    # by name
# or
by_id = {s["id"]: (name, s["margin"]) for name, s in suppliers.items()}
name, margin = by_id[4]                           # by numeric id
```

If the margin values need updating when a supplier changes its rate card,
edit the `SUPPLIERS` constant in `pricewiz_fetch.py` and let the next
run (or `--suppliers-only`) regenerate the file.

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
| `erse.data`, `suppliers.data` | Weekly (static-ish, regenerated cheaply) |
| `omie.data`, `minmax_omie.data` | Every 30 minutes |

If you're polling, once per minute is plenty — the file won't change more
often than that. The writer doesn't signal anything; `stat()` on the file
if you need to detect updates.

## Building the 24h forecast window (task W6-1H)

The 24h forecast bar-chart is built on the calculation-block side from
the files above — no new fetch output is needed. `omie.data` already
contains 48 hours' worth of data, which is enough for any 24h window
regardless of what time of day you start looking.

```python
import json, datetime as dt

omie = json.load(open("/home/you/.pricewiz/omie.data"))   # 192 floats
erse = json.load(open("/home/you/.pricewiz/erse.data"))

# 1. Slice 96 slots (24h) starting at "now".
now = dt.datetime.now()
now_slot = now.hour * 4 + now.minute // 15
window = omie[now_slot : now_slot + 96]
# len(window) == 96, always — omie.data has 192 slots so the slice never
# overruns. If tomorrow isn't published yet, trailing slots will be 0.0.

# Check for the zero-fill case before rendering:
if window[-1] == 0.0 and window[-4:] == [0.0] * 4:
    # Window crosses into unpublished territory. Decide what to do —
    # render a partial chart, a skeleton, a "D+1 not available" banner, etc.
    ...

# 2. Aggregate 96 quarter-hour slots into 12 bars (8 slots = 2h each).
bars = [sum(window[i*8:(i+1)*8]) / 8 for i in range(12)]   # mean per 2h

# 3. Color each bar from the ERSE tariff at its midpoint slot.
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

- **Tomorrow not yet published.** Before ~13:00 Lisbon time, the tomorrow
  half of `omie.data` is zero-filled. Any 24h window starting after
  ~00:00 today will include some of those zeros at the right edge. The
  GUI needs to decide whether to render them as zero bars, skip them,
  or display a skeleton / "data pending" state.
- **Day-type rollover at midnight.** If the window crosses midnight into
  tomorrow, tomorrow may be a different day_type (Friday → Saturday,
  Saturday → Sunday). Resolve `day_type` per date before indexing `erse`.