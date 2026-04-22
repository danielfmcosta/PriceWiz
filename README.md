## PriceWiz Software Repository

### Communication Paradigm and Architectural Flow

The PriceWiz architecture relies on local filesystem persistence for static-ish datasets and a dynamic socket-based protocol for the application state.

[DATA FETCH] <-> [STORAGE (~/.pricewiz/)] <-> [CALCULATION] <-> [SOCKETS/JSON] <-> [GUI] <-> [OS BASH/SYSTEMCTL]

The `GUI`  directly executes system-level commands to manage hardware (brightness) and connectivity (Wi-Fi), while maintaining a persistent socket connection to the `Calculation` block for the primary data payload.

### Memory Mapping

The `Data Fetch` block acts as the primary ingestor, populating the `~/.pricewiz/` directory with structural and market data. The `Calculation` block maps these files into its memory space, treating the data as lookup tables.

#### Dataset: ERSE Tariff & OMIE Pricing
Both datasets are standardized into 96-column vectors representing 15-minute intervals. 

**ERSE Path:** `~/.pricewiz/erse.data` — Contains the tariff matrix (Valley, Peak, etc.).
*      [V, V, V, V....NV, NV, NV, V, V]   corresponding to each 15 minute segment of the day [0,1,2,...95,96]
**OMIE Path:** `~/.pricewiz/omie.data` — Contains the calculated spot price annotations.
*       [150.17, 144.42,.... 136.55, 132.65, 148.22]   corresponding to each 15 minute segment of the day [0,1,2,...95,96]
*       -5 represents the OMIE from 5 days ago, -4 is 4 days ago, and so on until 0 which is the current day, and +1 is the next day.
*       Once the data fetch block fetches new data it must rewrite all data.

The use of the `~/.pricewiz/` path ensures that all application-specific data remains within the user's scope while being accessible for high-frequency reads without the overhead of a database engine.

Dataset format (omie.data)
```json
{
        "-5": [150.17, 144.42,.... 136.55, 132.65, 148.22],
        "-4": [150.17, 144.42,.... 136.55, 132.65, 148.22],
        "-3": [150.17, 144.42,.... 136.55, 132.65, 148.22],
        "-2": [150.17, 144.42,.... 136.55, 132.65, 148.22],
        "-1": [150.17, 144.42,.... 136.55, 132.65, 148.22],
        "0": [150.17, 144.42,.... 136.55, 132.65, 148.22],
        "+1": [150.17, 144.42,.... 136.55, 132.65, 148.22]
}
```

Dataset format (erse.data)
```json
{
        "CICLO-SEMANAL BI": {
                "WINTER": {
                        "WEEKDAY":["V", "NV", ..., "V"]
                        "SATURDAY":["V", "NV"..., "V"]
                        "SUNDAY":["V", "NV"..., "V"]
                },
                "SUMMER": {
                        "WEEKDAY":["V", "NV"..., "V"]
                        "SATURDAY":["V", "NV"..., "V"]
                        "SUNDAY":["V", "NV"..., "V"]
                }
        }
        "CICLO-SEMANAL TRI": {
                "WINTER": {
                        "WEEKDAY":["V", "C", "P", "NV"..., "V"]
                        "SATURDAY":["V", "C", "P", "NV"..., "V"]
                        "SUNDAY":["V", "C", "P", "NV"..., "V"]
                },
                "SUMM":...
        ...
        "CICLO-DIARIO BI": {...
}    
```

Dataset format (comp.data)
```json
{
  "EDP": {
        "SIMPLE":"0.400",
        "BI-PEAK":"0.001",
        "BI-VALLEY":"0.002",
        "TRI-PEAK":"0.023",
        "TRI-SHOULDER":"0.010",
        "TRI-VALLEY":"0.020"
   },
  "GALP": {
        "SIMPLE":"0.400",
        "BI-PEAK":"0.001",
        "BI-VALLEY":"0.002",
        "TRI-PEAK":"0.023",
        "TRI-SHOULDER":"0.010",
        "TRI-VALLEY":"0.020"
   },
  ...
}
```

#### Logic Implementation (Mapping & Extraction)
The system uses temporal mapping to resolve the current state. The day, season, and tariff type variables act as keys, while the time-of-day determines the vector index.

```python
# System state acquisition from the local path
dataset_erse = read("~/.pricewiz/erse.data")
dataset_omie = read("~/.pricewiz/omie.data")

temporal_index = current_time_to_index(96) # Maps 00:00-23:59 to 0-95

# Require functions to get the season and user tariff type
tariff_type = get_tarifftype()
season = get_season()

# Logic mapping
tariff_segment = dataset_erse[tariff_type][season][day_type][temporal_index]
spot_price = dataset_omie[temporal_index]
```

### GUI & OS Integration

The `GUI` block renders application content received from the `Calculation` block and manages the host environment via direct OS calls.

Unlike the data flow, hardware and OS controls are handled via external process execution. The `GUI` triggers specific system states by invoking:
- System Services: Execution of `systemctl` commands for service management.
- Hardware Control: Shell scripts or bash wrappers to adjust screen brightness and network interfaces.
- Telemetry: Parsing bash output to retrieve Wi-Fi quality and status.

The `Calculation` block streams a comprehensive JSON object to the `GUI`. This payload contains all required chart data always condenced in **fixed 12-bars**, to allow the `GUI` to switch scales instantly without requesting new calculations.

```json
{
  "timestamp": "2026/04/20|10:20",
  "current_omie_price": "10.00",
  "current_erse_color": "green",
  "upcoming_sub_label": "Next peak at 18:45",
  "barchart24": [["10:00", "20.79", "green"], ["10:15", "21.10", "yellow"], "..."],
  "barchart18": "...",
  "barchart12": "...",
  "barchart6": "...",
  "barchart3": "..."
}
