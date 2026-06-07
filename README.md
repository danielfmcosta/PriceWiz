## PriceWiz Software Repository


### Communication Paradigm and Architectural Flow

The PriceWiz architecture relies on local filesystem persistence for static-ish datasets and a dynamic socket-based protocol for the application state.

[DATA FETCH] <-> [STORAGE (~/.pricewiz/)] <-> [CALCULATION] <-> [SOCKETS/JSON] <-> [GUI] <-> [OS BASH/SYSTEMCTL]

The `GUI`  directly executes system-level commands to manage hardware (brightness) and connectivity (Wi-Fi), while maintaining a persistent socket connection to the `Calculation` block for the primary data payload.

### Memory Mapping

The `Data Fetch` block acts as the primary ingestor, populating the `~/.pricewiz/` directory with structural and market data. The `Calculation` block maps these files into its memory space, treating the data as lookup tables.

#### Dataset: ERSE Tariff & OMIE Pricing
The `Data Fetch` block serves as the system's primary ingestor, synchronizing remote market data into the `~/.pricewiz/` directory. The `Calculation` block treats these local files as memory-mapped lookup tables, ensuring deterministic access times.

All temporal datasets are normalized into 96-column vectors, representing 15-minute segments across a 24-hour cycle [0, 1, 2, ..., 95].

**ERSE Dataset:** `~/.pricewiz/erse.data` 
- Contains the structural tariff matrices. Segments are labeled by state: V (Valley), NV (Non-Valley), C (Medium/Cheias), and P (Peak).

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
                        "WEEKDAY":["V", "C", "P", ..., "V"]
                        "SATURDAY":["V", "C", "P", ..., "V"]
                        "SUNDAY":["V", "C", "P", ..., "V"]
                },
                "SUMMER":...
        ...
        "CICLO-DIARIO BI": {...
}    
```
  
**OMIE Dataset:** `~/.pricewiz/omie.data` 
- Provides a rolling 7-day window of spot prices. Keys represent relative day offsets:
- -5 to -1: Historical data (5 days ago through yesterday).
- 0: Current day.
- +1: Forecasted data for the following day.
- Note: The Data Fetch block performs an atomic overwrite of the entire JSON structure upon each update to ensure data integrity across the temporal window.

Dataset format (omie.data)
```json
{
        "-5": [150.17, 144.42,..., 136.55, 132.65, 148.22],
        "-4": [150.17, 144.42,..., 136.55, 132.65, 148.22],
        "-3": [150.17, 144.42,..., 136.55, 132.65, 148.22],
        "-2": [150.17, 144.42,..., 136.55, 132.65, 148.22],
        "-1": [150.17, 144.42,..., 136.55, 132.65, 148.22],
        "0": [150.17, 144.42,..., 136.55, 132.65, 148.22],
        "+1": [150.17, 144.42,..., 136.55, 132.65, 148.22]
}
```

**Forecast Dataset:** `~/.pricewiz/forecast.data` 
- Provides a rolling 3-day window of spot prices. Keys represent relative day offsets:
- +2 to +4: Future forecast data.
- Note: The Forecast block performs an atomic overwrite of the entire JSON structure upon each update to ensure data integrity across the temporal window.

Dataset format (omie.data)
```json
{
        "+2": [150.17, 144.42,..., 136.55, 132.65, 148.22],
        "+3": [150.17, 144.42,..., 136.55, 132.65, 148.22],
        "+4": [150.17, 144.42,..., 136.55, 132.65, 148.22],
}
```

**Company Dataset:** `~/.pricewiz/comp.data` 
Stores commercial reference values for various energy providers (EDP, GALP, etc.) across different cycle types (Simple, Bi-Horário, Tri-Horário). 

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
# Initialization of memory-mapped datasets
dataset_erse = read("~/.pricewiz/erse.data")
dataset_omie = read("~/.pricewiz/omie.data")

# Resolution of temporal index (15-min granularity)
# Example: 10:20 AM maps to index 41
temporal_index = current_time_to_index(96) 

# State Extraction
# omie_price refers to Day 0 (Current)
omie_price = dataset_omie["0"][temporal_index]
tariff_state = dataset_erse[tariff_type][season][day_type][temporal_index]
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
  "time": "10:20",
  "date": "20 May 2026",
  "current_omie_price": "10.00",
  "current_erse_color": "green",
  "upcoming_sub_label": "Next peak at 18:45",
  "barchart_ylim": ["10.0", "50.2"],
  "barchart72": [["10:00", "20.79", "green"], ["10:15", "21.10", "yellow"], "..."],
  "barchart48": ...,
  "barchart24": ...,
  "barchart18": ...,
  "barchart12": ...,
  "barchart6": ...,
  "weather":{"curr":"10.0", "H":"12.0", "L":"9.0", "icon":"./pricewiz/icons/sunny.jpg"},
  "co2":{"index":"0.92", "icon":"./pricewiz/icons/leaf.jpg"},
  "pv_prod_72": ...,
  "pv_prod_48": ...,
  "pv_prod_24": ...,
  "pv_prod_18": ...,
  "pv_prod_12": ...,
  "pv_prod_6": ...,
  "consumption_72": ...,
  "consumption_48": ...,
  "consumption_24": ...,
  "consumption_18": ...,
  "consumption_12": ...,
  "consumption_6": ...,
  "eod_cost": 0.315,
}
```

All requests sent from the GUI to the `Calculation` block must include a JSON payload containing the user's energy profile. This ensures calculations are tailored to the specific provider, tariff structure, and geographical location.

Each request must include the following fields:
* `price1`: If user tariff type is simples, this is rate user is charged by their power company. If user tariff type is bi-hourly or tri-hourly, this is the VALLEY rate charged. (Fixed fees, taxes, discounts are not considered).
* `price2`: If user tariff type is bi-hourly, this is the NON-VALLEY rate user is charged by their power company. If user tariff type is tri-hourly, this is the SHOULDER rate charged.
* `price3`: If user tariff type is tri-hourly, this is the PEAK rate user is charged by their power company.
* `sellPVrate`: This is the rate power company pays to the user per kwh fed back to the grid. (only for PV users)
* `tariff_type`: The type of billing structure (e.g., "dynamic" or "fixed").
* `tariff_period`: The billing structure time period splits (e.g., "simples", "bi-hourly", "tri-hourly").
* `local`: The postal code for location-based data (format: `0000-000`). (only for PV users)
* `pv`: The photovoltaic peak power capacity in Watts (numerical string). (only for PV users)

```json
{
  "price1": "0.1561",
  "price2": "0.1561",
  "price3": "0.1561",
  "sellPVrate": "0.1561",
  "tariff_type": "dynamic",
  "tariff_period": "tri-hourly",
  "contracted_power": "6.9 kVA",
  "local": "4250-320",
  "pv": "400"m,
  "injection_cost": 0.165,
}
```
