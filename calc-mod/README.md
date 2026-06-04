````markdown
# PriceWiz Calculation Module

**Developer:** Luis Fundevila

---

# OVERVIEW

PriceWiz is a real-time backend energy pricing calculation engine designed around Portuguese ERSE tariff structures and OMIE market pricing.

This module is the final computation layer of the PriceWiz ecosystem and acts as the communication and processing bridge between:

* DataFetch module
* Forecast module
* GUI module

The engine receives processed datasets from external modules, applies tariff and pricing logic, computes energy costs and projections, and returns structured visualization-ready JSON responses to the GUI through a UNIX socket interface.

The module is intentionally:

* Stateless
* Backend-first
* GUI-independent
* Modular
* Real-time oriented

---

# SYSTEM ROLE

The calculation module is responsible for:

* Receiving pricing requests from the GUI
* Loading cached local datasets
* Applying ERSE tariff scheduling logic
* Computing indexed OMIE pricing
* Computing fixed tariff pricing
* Building multi-day pricing vectors
* Estimating household consumption
* Simulating photovoltaic production
* Computing end-of-day energy costs
* Generating chart-ready datasets
* Providing environmental metadata
* Returning structured JSON responses

This module does **not**:

* Fetch external APIs directly
* Render GUI components
* Manage supplier systems
* Handle remote data ingestion

Those responsibilities belong to external modules.

---

# ARCHITECTURE

The engine operates as a stateless request/response UNIX socket service.

## High-Level Architecture

```text
+-------------------+
|   GUI Module      |
+-------------------+
          |
          | UNIX Socket Request
          v
+-------------------+
| Calculation Layer |
+-------------------+
          |
          | Local Cached Data
          v
+-------------------+
| Data Sources      |
+-------------------+
```

---

# MODULE INTERCONNECTIONS

## DataFetch Module

Responsible for:

* Downloading OMIE datasets
* Downloading ERSE structures
* Downloading CO₂ datasets
* Downloading weather datasets
* Managing local cache updates

The calculation module consumes these locally stored datasets.

---

## Forecast Module

Responsible for:

* Generating forward market estimations
* Producing forecast pricing vectors
* Extending future pricing continuity

The calculation module merges forecast vectors into pricing computations.

---

## GUI Module

Responsible for:

* User interaction
* Visualization rendering
* Request generation
* Displaying chart datasets
* Rendering environmental assets

The calculation module acts exclusively as the computation backend for the GUI.

---

# DATA STORAGE

The module loads local cached datasets from:

```text
~/.pricewiz/
```

Typical datasets:

```text
erse.data
omie.data
forecast.data
weather.data
profile.data
co2.data
```

All datasets are loaded locally at runtime.

---

# PRICING ENGINE

## Supported Tariff Modes

### Fixed Tariffs

* Simple
* Bi-hourly (daily cycle)
* Bi-hourly (weekly cycle)
* Tri-hourly (daily cycle)
* Tri-hourly (weekly cycle)

Fixed tariffs use ERSE scheduling structures combined with GUI-provided prices.

---

### Dynamic Tariffs

Indexed mode dynamically computes prices using:

* OMIE market prices
* Forecast vectors
* Grid loss factors
* Adequacy factors
* Commercialization tariffs
* Network access tariffs
* VAT estimation

Dynamic pricing is computed in real time across multiple future days.

---

# COMPUTATION FEATURES

## Multi-Day Price Vectors

The engine computes pricing vectors using:

* 15-minute intervals
* Up to 5 days of projection
* Dynamic and static tariff support

---

## Consumption Modeling

Consumption estimation is based on:

* Contracted power
* Household occupancy cycles
* Profile scaling logic
* Daily load distribution models

---

## PV Production Simulation

Photovoltaic production is estimated using:

* Solar irradiance forecasts
* Ambient temperature forecasts
* Temperature derating
* Installed PV capacity

---

## End-of-Day Cost Estimation

The engine estimates daily cost using:

* Consumption profile
* PV self-consumption
* Grid injection compensation
* Dynamic energy pricing

---

# ENVIRONMENTAL INTEGRATION

## Weather Metadata

Integrated weather outputs include:

* Temperature
* Weather conditions
* Sunset-aware icons
* Day/night icon switching

---

## CO₂ Metadata

Environmental outputs include:

* Carbon intensity indicators
* CO₂ classification icons

---

# VISUALIZATION OUTPUTS

The engine generates GUI-ready visualization structures including:

* 6h pricing datasets
* 12h pricing datasets
* 18h pricing datasets
* 24h pricing datasets
* 48h pricing datasets
* 72h pricing datasets

Additional outputs include:

* Dynamic color mappings
* Tariff transition indicators
* Consumption vectors
* PV generation vectors
* Environmental metadata

---

# SOCKET API

The module exposes a UNIX domain socket API.

Default socket path:

```text
~/.pricewiz/socket.sock
```

Communication model:

```text
GUI -> JSON Request -> Calculation Engine -> JSON Response
```

---

# REQUEST MODEL

Typical request parameters include:

* Supplier
* Tariff type
* Tariff period
* Contracted power
* Energy pricing
* PV capacity
* Injection pricing
* Household occupancy configuration

---

# RESPONSE MODEL

Typical JSON responses include:

* Current electricity price
* Current tariff color
* Upcoming tariff transitions
* Chart datasets
* Weather metadata
* CO₂ metadata
* PV production vectors
* Consumption vectors
* End-of-day cost estimation

---

# DESIGN PRINCIPLES

The engine was designed around:

* Stateless execution
* Modular interoperability
* Real-time responsiveness
* Backend isolation
* Lightweight IPC communication
* Extensible tariff structures
* Forecast decoupling
* GUI independence

---

# CURRENT STATUS

Current implementation state:

* Fully operational calculation engine
* UNIX socket API implemented
* Multi-day projections operational
* Dynamic OMIE pricing operational
* ERSE tariff engine operational
* Consumption estimation operational
* PV production simulation operational
* Environmental metadata operational
* Visualization dataset generation operational

---

