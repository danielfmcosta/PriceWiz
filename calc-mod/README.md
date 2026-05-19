````markdown
Calculation Module
=============================

Developer: Luis Fundevila

OVERVIEW
-----------------------------

PriceWiz is a modular energy pricing calculation engine built around ERSE tariff structures and OMIE market pricing.

This module acts as the core computation layer responsible for:

- Processing pricing requests received from the GUI
- Applying ERSE tariff structures and tariff-state logic
- Computing dynamic and fixed energy pricing
- Building multi-day pricing vectors
- Generating visualization-ready datasets
- Providing weather and CO₂ metadata assets
- Returning fully structured JSON responses through a UNIX socket API

The module is intentionally independent from:

- GUI rendering
- External data ingestion
- Supplier management systems

It is designed for backend-first real-time operation.

CURRENT DEVELOPMENT STATE
-----------------------------

Current implementation status:

- Core calculation engine is operational
- UNIX socket communication layer is implemented
- Multi-day computation model is active
- GUI integration is external
- Data ingestion is handled separately
- Asset/icon system is integrated
- Weather and CO₂ structures are implemented
- Some placeholder/mock environmental data may still exist
- Debug logging may still be present

SYSTEM ARCHITECTURE
-----------------------------

The module operates as a stateless request/response computation service.

Architecture layers:

1. GUI Layer
   Sends pricing requests over UNIX socket

2. Calculation Engine
   Processes tariff logic and price generation

3. Data Layer
   Loads:
   - ERSE tariff structures
   - OMIE market prices
   - Forecast datasets

4. Visualization Output Layer
   Generates:
   - Chart datasets
   - Color mappings
   - Labels
   - Weather metadata
   - CO₂ metadata

DATA SOURCES
-----------------------------

The module loads local datasets from:

```text
~/.pricewiz/
````

Files:

```text
erse.data
omie.data
forecast.data
```

Data responsibilities:

ERSE

* Tariff structures
* Seasonal schedules
* Daily tariff state vectors

OMIE

* Dynamic spot pricing

Forecast

* Supplemental future pricing data
* Missing OMIE compensation values

## TARIFF SYSTEM

Tariff selection is handled through:

```python
tariff(tariff_type, tariff_period)
```

Supported tariffs:

| GUI Input                 | Internal Mapping  |
| ------------------------- | ----------------- |
| Indexed                   | DINAMICO          |
| Bi-hourly (daily cycle)   | CICLO-DIARIO BI   |
| Bi-hourly (weekly cycle)  | CICLO-SEMANAL BI  |
| Tri-hourly (daily cycle)  | CICLO-DIARIO TRI  |
| Tri-hourly (weekly cycle) | CICLO-SEMANAL TRI |
| Simple                    | SIMPLE            |

## TARIFF STATE MAPPING

BI-HOURLY:

| State | Meaning |
| ----- | ------- |
| V     | Valley  |
| NV    | Peak    |

TRI-HOURLY:

| State | Meaning  |
| ----- | -------- |
| V     | Valley   |
| C     | Shoulder |
| P     | Peak     |

SIMPLE:

| State | Meaning     |
| ----- | ----------- |
| S     | Flat tariff |

## PRICING MODEL

Pricing is fully GUI-driven.

The GUI supplies:

```text
price1
price2
price3
```

Mapping logic:

SIMPLE

* price1 → flat price

BI-HOURLY

* price1 → Valley (V)
* price2 → Peak (NV)

TRI-HOURLY

* price1 → Valley (V)
* price2 → Shoulder (C)
* price3 → Peak (P)

Dynamic tariffs:

* Use OMIE market pricing directly
* Missing future values can be compensated using forecast data

## PRICE VECTOR GENERATION

Fixed tariffs:

* ERSE structures generate tariff-state vectors
* User-provided prices are mapped onto those vectors

Dynamic tariffs:

* OMIE and forecast datasets are merged
* Pricing horizon spans multiple days

All prices are normalized to:

```text
€/kWh
```

## MULTI-DAY COMPUTATION MODEL

The engine operates on:

```text
192 slots = 48 hours
```

Resolution:

```text
15-minute intervals
```

Benefits:

* Cross-midnight continuity
* Stable chart rendering
* Future price visualization
* Multi-day forecasting support

## CHART GENERATION

The engine generates chart-ready datasets for:

```text
barchart72
barchart48
barchart24
barchart18
barchart12
barchart6
```

Each chart entry:

```json
[
  "HH:MM",
  "price",
  "color"
]
```

Charts are preformatted for direct GUI visualization.

## COLOR SYSTEM

STATIC TARIFF COLORS

| State  | Color  |
| ------ | ------ |
| V      | green  |
| NV     | red    |
| C      | yellow |
| P      | red    |
| SIMPLE | blue   |

DYNAMIC TARIFF COLORS

Dynamic prices are normalized between minimum and maximum values:

| Range | Color  |
| ----- | ------ |
| Low   | green  |
| Mid   | yellow |
| High  | red    |

## NEXT PRICE CHANGE DETECTION

The engine computes:

* Upcoming tariff transition
* Upcoming price increase
* Upcoming price decrease

Response example:

```text
Next price increase at 18:30
```

## WEATHER SYSTEM

The module includes weather icon mapping support.

Weather conditions are normalized into internal icon categories:

| Condition Group | Icon          |
| --------------- | ------------- |
| CLEAR / SUNNY   | clear         |
| PARTLY CLOUDY   | partly_cloudy |
| OVERCAST        | mostly_cloudy |
| RAIN / DRIZZLE  | showers       |
| SNOW / FROST    | snow          |
| THUNDERSTORM    | storms        |
| WINDY / HAZY    | wind          |
| FOG             | fog           |

Icons support:

* Day variants
* Night variants

Returned icon path example:

```text
PriceWiz/assets/weather/clear_day.png
```

## CO₂ SYSTEM

The module includes CO₂ classification support.

CO₂ intensity ranges:

| CO₂ Value | Classification |
| --------- | -------------- |
| <150      | clean          |
| <300      | mixed          |
| ≥300      | dirty          |

Associated assets:

```text
leaf.png
mixed.png
dirty.png
```

## SOCKET COMMUNICATION LAYER

Communication uses UNIX domain sockets.

Socket path:

```text
~/.pricewiz/socket.sock
```

Behavior:

* Stateless request/response model
* JSON payload transport
* Continuous operation loop
* Per-request error isolation

## REQUEST FORMAT

Required request fields:

```json
{
  "supplier": "...",
  "tariff_type": "...",
  "tariff_period": "...",
  "contracted_power": "...",
  "local": "...",
  "pv": "...",
  "price1": "..."
}
```

Optional fields:

```json
{
  "price2": "...",
  "price3": "..."
}
```

## OUTPUT STRUCTURE

Response structure:

```json
{
  "timestamp": "...",
  "current_omie_price": "...",
  "current_erse_color": "...",
  "upcoming_sub_label": "...",
  "barchart_ylim": [...],

  "barchart72": [...],
  "barchart48": [...],
  "barchart24": [...],
  "barchart18": [...],
  "barchart12": [...],
  "barchart6": [...],

  "weather": {
    "curr": "...",
    "H": "...",
    "L": "...",
    "icon": "..."
  },

  "co2": {
    "index": "...",
    "icon": "..."
  }
}
```

## ASSET SYSTEM

Assets are loaded relative to the module path:

```text
PriceWiz/assets/
```

Supported asset groups:

```text
weather/
leaf.png
mixed.png
dirty.png
```

## DESIGN PRINCIPLES

The module is designed around:

* Backend-first architecture
* GUI independence
* Stateless computation
* Real-time responsiveness
* Modular data ingestion
* Visualization-ready outputs
* Multi-day forecasting support

## IMPORTANT NOTES

This module does NOT handle:

* GUI rendering
* Data scraping
* OMIE ingestion
* Forecast acquisition
* Persistent user storage

Its sole responsibility is deterministic computation and structured output generation.

END OF FILE

```
```
