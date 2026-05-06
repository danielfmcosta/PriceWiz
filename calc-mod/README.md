Calculation Module

=============================

Developer: Luis Fundevila

OVERVIEW

PriceWiz is a modular energy pricing calculation engine based on ERSE tariff structures and OMIE spot market prices.

This module is responsible for:

Processing pricing inputs received from the GUI
Applying tariff logic and mapping rules
Computing real-time and short-term (2-day) price contexts
Generating visualization-ready outputs (charts, colors, labels)

It is designed as a pure computation layer, independent of GUI and data ingestion systems.

CURRENT DEVELOPMENT STATE

At this stage:

The calculation engine is fully functional
GUI is implemented externally and sends requests directly
Data ingestion is handled by a separate module
A UNIX socket interface is used for communication
Multi-day computation is supported (192 time slots = 2 days)
CLI/debug prints may still exist for validation
SYSTEM ARCHITECTURE
CALCULATION ENGINE

The core module:

Loads pre-processed datasets:
ERSE tariff data (erse.data)
OMIE price data (omie.data)
Computes price vectors based on:
Tariff structure (ERSE)
OR dynamic market prices (OMIE)
Uses user-provided pricing from GUI instead of stored supplier pricing

Supports:

Fixed tariffs (user-defined prices mapped to ERSE structure)
Dynamic tariffs (OMIE-based)

Generates structured output for visualization.

TARIFF LOGIC

Tariff selection is handled by:

tariff(tariff_type, tariff_period)

Supported mappings:

Bi-hourly (daily / weekly) → BI cycles
Tri-hourly (daily / weekly) → TRI cycles
Simple tariff → flat pricing
Indexed → dynamic OMIE pricing

Internal state mapping:

BI tariffs:
V → Valley
NV → Peak
TRI tariffs:
V → Valley
C → Shoulder
P → Peak
SIMPLE:
Flat state
PRICING MODEL (UPDATED)

Pricing is now fully GUI-driven.

The GUI sends:

price1, price2, price3

Mapping depends on tariff type:

Simple:
price1 → flat price
Bi-hourly:
price1 → Valley (V)
price2 → Peak (NV)
Tri-hourly:
price1 → Valley (V)
price2 → Shoulder (C)
price3 → Peak (P)

This replaces the previous supplier-based pricing system.

COMMUNICATION LAYER (SOCKET API)

The engine communicates via UNIX domain socket:

~/.pricewiz/socket.sock
Behavior:
Stateless request/response model
Receives JSON payload from GUI
Returns computed JSON response
Handles errors per request
Runs continuously
REQUEST FORMAT (UPDATED)

Required fields:

supplier
tariff_type
tariff_period
contracted_power
local
pv
price1

Optional (depending on tariff):

price2 (required for BI)
price3 (required for TRI)
OUTPUT STRUCTURE

Each response contains:

CORE STATE
timestamp → current system time
current_omie_price → price at current time slot
current_erse_color → tariff classification color
upcoming_sub_label → next price change event
CHART DATA

Four chart resolutions:

barchart24
barchart18
barchart12
barchart6

Each entry:

[time, price, color]

Where:

time → HH:MM (15-minute resolution)
price → €/kWh value
color → visualization state
COLOR SYSTEM
Static tariffs (ERSE-based)
V (Valley) → green
NV (Peak) → red
C (Shoulder) → yellow
P (Peak) → red
SIMPLE → blue
Dynamic tariffs (OMIE-based)

Prices are normalized across range:

Low → green
Mid → yellow
High → red
MULTI-DAY MODEL

The system operates on:

192 time slots = 48 hours (2 days)

This enables:

Cross-midnight continuity
Forward-looking price visualization
Stable chart generation across day boundaries
OMIE INTEGRATION

Dynamic pricing uses OMIE datasets:

Day 0 ("0")
Day +1 ("+1")

These are concatenated to produce a 48-hour price horizon.

INTERNAL NOTES
Pricing is no longer dependent on supplier datasets
GUI fully controls price inputs
ERSE is used only for tariff structure (not price values)
System is designed for continuous socket operation
Error handling is isolated per request
Some debug prints (e.g. OMIE logs) may still be present
IMPORTANT NOTES
This module is purely computational
It does not handle:
Data ingestion
GUI rendering
Socket interface is the primary integration point
Designed for backend-first architecture and real-time updates
END OF FILE