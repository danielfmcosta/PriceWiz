# PriceWiz data-fetch — consumer guide

You're writing the calculation block, the GUI, or anything else that needs
OMIE spot prices or ERSE tariff labels. This is the short version.

## Where the data lives

```
~/.pricewiz/erse.data         ERSE tariff matrix
~/.pricewiz/omie.data         OMIE spot prices for today (flat)
~/.pricewiz/omie_multi.data   OMIE for today + next N days (with availability)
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
# list[float] of length 96 — EUR/MWh, one per 15-min slot, current day
omie[38]    # 132.65  (price for the 09:30-09:45 slot today)
```

The hourly OMIE data is expanded ×4 into quarter-hour slots — four
consecutive slots in this array always share the same value.

## omie_multi.data

Use this if you need tomorrow's prices (for a "next peak at HH:MM" label,
forward bar-chart, etc.):

```python
multi = json.load(open("/home/you/.pricewiz/omie_multi.data"))
# [
#   {"date": "2026-04-19", "data": "available",     "values": [...96 floats...]},
#   {"date": "2026-04-20", "data": "available",     "values": [...96 floats...]},
#   {"date": "2026-04-21", "data": "not_available", "values": []}
# ]

for day in multi:
    if day["data"] == "available":
        use(day["date"], day["values"])
```

Always check `data == "available"` before using `values`. OMIE publishes
D+1 prices around 13:00 Lisbon time; before that, tomorrow will be
`not_available`.

## Slot index from a datetime

```python
def slot_of(t):  # t: datetime.time or datetime.datetime
    return t.hour * 4 + t.minute // 15

slot_of(datetime.now().time())   # use this to index into any of the vectors
```

## Refresh cadence

| File | How often it's rewritten |
|---|---|
| `erse.data` | Weekly (regulatory, almost static) |
| `omie.data`, `omie_multi.data` | Every 30 minutes |

If you're polling, once per minute is plenty — the file won't change more
often than that. The writer doesn't signal anything; `stat()` on the file
if you need to detect updates.

## Building the 24h forecast window (task W6-1H)

The 24h forecast bar-chart is built on the calculation-block side from the
files above — no new fetch output is needed. Recipe:

```python
import json, datetime as dt

multi = json.load(open("/home/you/.pricewiz/omie_multi.data"))
erse  = json.load(open("/home/you/.pricewiz/erse.data"))

# 1. Concatenate consecutive available days into one quarter-hour stream.
stream = []
dates  = []
for day in multi:
    if day["data"] != "available":
        break                              # stop at first gap
    stream.extend(day["values"])
    dates.append(day["date"])

# 2. Slice 96 slots (24h) starting at "now".
now = dt.datetime.now()
now_slot = now.hour * 4 + now.minute // 15
window = stream[now_slot : now_slot + 96]

if len(window) < 96:
    # Tomorrow's prices aren't published yet — the window would cross into
    # unknown territory. Fall back to a shorter window, or show a placeholder.
    ...

# 3. Aggregate 96 quarter-hour slots into 12 bars (8 slots = 2h each).
bars = [sum(window[i*8:(i+1)*8]) / 8 for i in range(12)]   # mean price per 2h

# 4. Color each bar from the ERSE tariff at its midpoint slot.
cycle, season, day_type = "CICLO-SEMANAL TRI", "WINTER", "WEEKDAY"   # user's config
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

- **Publication gap.** On Sunday morning before ~13:00 Lisbon time, only
  today is available — `stream` will have 96 slots, and the window will
  truncate. Decide how the GUI handles this (shorter chart, placeholder
  bars, skeleton state) rather than letting it crash.
- **Day-type rollover at midnight.** If the window crosses midnight into
  tomorrow, tomorrow may be a different day_type (Friday → Saturday,
  Saturday → Sunday). Resolve `day_type` per date before indexing `erse`.

If the team decides the fetch block should pre-compute and emit the 12
bars directly (as a `forecast24.data` sidecar), that's a one-function
addition here — but by default the calculation block owns this so that
presentation choices (12 vs 24 bars, mean vs max aggregation, color
mapping) don't leak into the storage contract.