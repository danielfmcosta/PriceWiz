### Calculation module
=============================

Developer
-------
Luis Fundevila

------------------------------------------------------------

OVERVIEW
--------
PriceWiz is a modular energy pricing calculation system based on ERSE tariff data and OMIE spot market prices.
The system uses a local filesystem-based data layer and a socket-based communication protocol between the calculation block and the GUI.

At this stage of development:
- No real data ingestion exists yet
- No graphical user interface (GUI) is implemented yet
- Fake data and CLI tools are used for testing and validation

------------------------------------------------------------

DEVELOPMENT / SIMULATION MODE
------------------------------------------------------------

FAKE DATA GENERATION
--------------------
To simulate ERSE and OMIE datasets:

    python3 scripts/fake_data.py

This generates synthetic data and stores it in:

    ~/.pricewiz/

These datasets are used by the calculation engine as input.

------------------------------------------------------------

CLI DEBUG OUTPUT (NO GUI)
-------------------------
To run the calculation block and view processed output in terminal:

    python3 scripts/test.py

This acts as a temporary visualization layer until the GUI is implemented.

------------------------------------------------------------

UPDATE INTERVAL
---------------
The system update interval is currently set to:

    60 seconds

To modify this value, edit:

    src/services/updater.py

------------------------------------------------------------

REQUIRED DEPENDENCIES
---------------------

This project requires the following external dependency:

    lmdb

Installation:

    pip install lmdb

NOTE:
On some Linux systems, a virtual environment may be required due to externally managed Python environments.

------------------------------------------------------------

SYSTEM ARCHITECTURE NOTES
-------------------------
- Calculation Block communicates with GUI via UNIX sockets
- Data is persisted locally in ~/.pricewiz/
- Fake data simulates real market input until live integration is available
- All computed results are streamed as JSON payloads

TARIFF MODEL NOTE
The function `tariff_type()` (defined in `src/pricewiz/core/time_utils.py`) currently returns a fixed value:

"Ciclo-Semanal BI"

This is a temporary placeholder because the input mechanism for selecting tariff type has not yet been implemented. As a result, the system currently operates under a single bi-weekly tariff assumption until dynamic tariff selection is introduced.

------------------------------------------------------------

IMPORTANT NOTES
---------------
- This setup is intended for development only
- Fake data does not reflect real OMIE/ERSE market conditions
- Socket communication layer is stable and production-oriented
- GUI integration is still pending implementation

------------------------------------------------------------

END OF FILE