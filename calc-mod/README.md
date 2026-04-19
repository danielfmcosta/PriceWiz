Calculation module
=============================

Developer
Luis Fundevila

OVERVIEW
PriceWiz is a modular energy pricing calculation system based on ERSE tariff data and OMIE spot market prices.

The system uses a filesystem-based data layer (~/.pricewiz/) as the single source of truth and a socket-based communication protocol between the calculation block and the GUI.

At this stage of development:
- A file-based data pipeline is active (ERSE, OMIE, OMIE multi-day)
- No graphical user interface (GUI) is implemented yet
- Data ingestion is handled externally and stored in ~/.pricewiz/
- CLI tools are used for testing and validation

---

DEVELOPMENT / DEBUG MODE

CLI DEBUG OUTPUT (NO GUI)
To run the calculation block and view processed output in terminal:

python3 scripts/test.py

This acts as a temporary visualization layer until the GUI is implemented.

---

UPDATE INTERVAL
The system update interval is currently set to:

60 seconds

To modify this value, edit:

src/services/updater.py

---

SYSTEM ARCHITECTURE NOTES

DATA LAYER (SOURCE OF TRUTH)
All pricing data is stored in filesystem-based files:

~/.pricewiz/
- erse.data
- omie.data
- omie_multi.data

These files are the **single source of truth** for the system.

Calculation Block:
- Reads directly from filesystem
- Fully independent of external databases or caching layers

---

COMMUNICATION LAYER
Calculation Block communicates with the GUI via UNIX sockets.

All computed results are streamed as JSON payloads.

Socket server supports:
- continuous updates
- interrupt-safe shutdown (KeyboardInterrupt handled gracefully)

---

MULTI-DAY OMIE SUPPORT
OMIE data is structured as a list of daily entries:

[
  {
    "date": "YYYY-MM-DD",
    "values": [96 price points],
    "data": "available"
  }
]

This enables multi-day analysis and comparison across different price curves.

---

TARIFF MODEL NOTE
The function tariff_type() (defined in src/pricewiz/core/time_utils.py) currently returns a fixed value:

"Ciclo-Semanal BI"

This is a temporary placeholder because dynamic tariff selection has not yet been implemented.

As a result, the system currently operates under a single tariff assumption.

---

IMPORTANT NOTES
- This setup is intended for development only
- Filesystem-based data layer is now authoritative
- Socket communication layer is stable and production-oriented
- GUI integration is still pending implementation

END OF FILE