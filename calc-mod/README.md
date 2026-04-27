Calculation Module
=============================

Developer: Luis Fundevila

OVERVIEW

PriceWiz is a modular energy pricing calculation engine based on ERSE tariff structures and OMIE spot market prices.

This module is responsible for:

Processing pricing inputs
Applying tariff logic and mapping rules
Computing real-time and historical price contexts
Generating visualization-ready outputs (charts, colors, labels)

It is designed as a pure computation layer, independent of GUI and data ingestion systems.

CURRENT DEVELOPMENT STATE

At this stage:

The calculation engine is fully functional
No graphical user interface (GUI) is implemented yet
Data ingestion is handled externally (data-fetch module)
A UNIX socket interface is used for communication
Multi-day computation is supported (192 time slots = 2 days)
CLI tools are used for debugging and validation
DEBUG / CLI MODE

To run the calculation engine manually and inspect output:

python3 scripts/test.py

This provides a temporary visualization/debug layer until GUI integration is completed.

SYSTEM ARCHITECTURE
CALCULATION ENGINE

The core module:

Loads pre-processed datasets:
ERSE tariff data (erse.data)
OMIE price data (omie.data)
Company pricing overrides (comp.data)
Computes price vectors based on tariff rules
Supports:
Fixed tariffs (ERSE-based)
Dynamic tariffs (OMIE-based)
Generates structured output for visualization
TARIFF LOGIC

Tariff selection is handled by:

tariff(tariff_type, tariff_period)

Supported mappings:

Bi-hourly (daily / weekly) → BI cycles
Tri-hourly (daily / weekly) → TRI cycles
Simple tariff → flat pricing
Indexed → dynamic OMIE pricing

Internal rule mapping:

BI: Valley / Peak
TRI: Valley / Shoulder / Peak
SIMPLE: flat state
COMMUNICATION LAYER (SOCKET API)

The engine communicates via UNIX domain socket:

~/.pricewiz/socket.sock

Behavior:

Stateless request/response model
Receives JSON payload
Returns computed JSON response
Handles errors safely per request
Supports continuous runtime operation

Required request fields:

company
tariff_type
tariff_period
contracted_power
local
pv_capacity
pv_efficiency
OUTPUT STRUCTURE

Each response contains:

CORE STATE
timestamp → current system time
current_omie_price → price at current slot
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
color → visualization state (green/yellow/red/gray)
COLOR SYSTEM
Static tariffs (ERSE-based)
V (Valley) → green
NV (Non-Valley / Peak equivalent) → red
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
INTERNAL NOTES
tariff_type() is now fully integrated via compute() logic (no longer a fixed placeholder)
OMIE pricing supports two-day concatenation (0 and +1)
System is designed to remain stable under continuous socket operation
Error handling is per-request to prevent service interruption
IMPORTANT NOTES
This module is purely computational
It does not handle data ingestion (handled externally)
It does not include GUI components
Socket interface is the primary integration point
Designed for backend-first architecture and real-time updates
END OF FILE
