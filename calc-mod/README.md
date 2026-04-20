Calculation Module

=============================

Developer
Luis Fundevila

OVERVIEW

PriceWiz is a modular energy pricing calculation engine based on ERSE tariff structures and OMIE spot market prices.

This module is responsible for:

Processing pricing inputs
Applying tariff logic
Generating visualization-ready outputs (charts, colors, labels)

It operates independently from data ingestion and storage systems.

CURRENT DEVELOPMENT STATE

At this stage of development:

The calculation engine is fully functional
No graphical user interface (GUI) is implemented yet
Data ingestion is handled externally (data-fetch module)
CLI tools are used for testing and validation
Multi-day computation (192 slots) is supported
DEVELOPMENT / DEBUG MODE
CLI DEBUG OUTPUT (NO GUI)

To run the calculation block and view processed output in terminal:

python3 scripts/test.py

This acts as a temporary visualization layer until the GUI is implemented.

UPDATE INTERVAL

The system update interval is currently set to:

60 seconds

To modify this value, edit:

src/services/updater.py
SYSTEM ARCHITECTURE NOTES
CALCULATION ENGINE

The calculation module:

Consumes pre-processed pricing data (ERSE + OMIE)
Computes real-time pricing context
Generates multi-day outputs (192 time slots)
Produces structured JSON payloads for downstream systems
COMMUNICATION LAYER

The calculation engine communicates with external modules (e.g. GUI) via UNIX sockets.

Data is served on request (GET)
Output is formatted as JSON
Designed for continuous updates
Supports interrupt-safe shutdown (KeyboardInterrupt handling)
OUTPUT STRUCTURE

The system generates:

Current State
Current OMIE price
Current tariff color
Next price movement (increase / decrease)
Charts

Charts are generated as forward-looking time windows and include:

[time, price, color, erse_state]

Where:

time → HH:MM (15-minute resolution)
price → OMIE price (€/kWh)
color → tariff-based visualization (green / yellow / red)
erse_state → raw ERSE classification (V, NV, C, P)
COLOR MAPPING

Color output is dynamically derived from tariff type:

BI tariffs
V → green
NV → red
TRI tariffs
V → green
C → yellow
P → red

This ensures consistent visualization across tariff models.

MULTI-DAY SUPPORT

The engine operates on a 192-slot timeline (2 days):

Enables seamless transition across midnight
Supports forward-looking analysis
Ensures continuous chart rendering beyond a single day
TARIFF MODEL NOTE

The function tariff_type() (defined in src/pricewiz/core/time_utils.py) currently returns:

"Ciclo-Semanal BI"

This is a temporary placeholder until dynamic tariff selection is implemented.

IMPORTANT NOTES
This module is calculation-only and does not manage data ingestion
Designed to integrate with external data-fetch and GUI modules
Socket communication layer is stable and production-oriented
GUI integration is still pending implementation
END OF FILE