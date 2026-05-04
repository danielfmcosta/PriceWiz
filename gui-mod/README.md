# PriceWiz — GUI Module (`gui-mod`)

Implements the graphical interface of the PriceWiz system.
Displays current energy prices, forecasts, and user configuration while
communicating with the Calculation block via a UNIX socket.

```
[GUI] <-> [UNIX SOCKET] <-> [CALCULATION] <-> [DATA FETCH]
   ↑
   └── this module
```

---

## Screens

| Screen              | Purpose                                      |
| ------------------- | -------------------------------------------- |
| PriceWindow         | Main dashboard with current price and status |
| TimeSeriesWindow    | Forecast charts (6h / 12h / 18h / 24h)       |
| SettingsWindow      | Navigation to system and user settings       |
| WifiWindow          | Wi-Fi status and control                     |
| BrightnessWindow    | Screen brightness control                    |
| EnergyProfileWindow | User tariff and energy configuration         |

All screens are managed via a QStackedWidget.

---

## Data Flow

```
Backend (calc-mod)
        ↓
UNIX Socket
        ↓
SocketClient
        ↓
GUIController
        ↓
PriceWindowPayload
        ↓
UI (Views)
```

- Communication is request-response
- JSON messages are newline-delimited
- One request = one response

---

## Design

- Modular architecture
  - Models → data
  - Services → logic
  - Views → UI
- Controller-driven UI
- Stateless backend communication
- Mock fallback support
- Touch-friendly UI

---

## Models

| File         | Purpose                             |
| ------------ | ----------------------------------- |
| app_state.py | Stores UI state (audio, brightness) |
| payload.py   | Defines backend → GUI data contract |

### Payload Format

```json
{
  "timestamp": "...",
  "current_omie_price": "...",
  "current_erse_color": "...",
  "upcoming_sub_label": "...",
  "barchart24": [...],
  "barchart18": [...],
  "barchart12": [...],
  "barchart6": [...]
}
```

Chart entry format:

```json
["10:00", "0.30", "green"]
```

- Strict validation on load
- Parsed into structured objects before reaching UI

---

## Services

| File              | Purpose                            |
| ----------------- | ---------------------------------- |
| socket_client.py  | UNIX socket communication          |
| system_actions.py | OS interaction (Wi-Fi, brightness) |
| gui_controller.py | UI orchestration + data handling   |

### System Integration

- Wi-Fi → via `nmcli`
- Brightness → `/sys/class/backlight`
- Audio state → internal toggle

---

## UI Components

| Component   | Description                  |
| ----------- | ---------------------------- |
| WifiIcon    | Custom-drawn Wi-Fi indicator |
| BatteryIcon | Custom battery indicator     |

- Implemented using `QPainter`
- No external assets required

---

## Charts

- Custom-rendered using `QPainter`
- Fixed slot count: 24 bars
- Values normalized dynamically
- Color-coded: green / yellow / red / blue

Time axis adapts to selected range:

- 6h → full resolution
- 12h+ → reduced label density

---

## Installation

```bash
python -m venv venv
source venv/bin/activate        # Linux/macOS
venv\Scripts\activate           # Windows

pip install -r requirements.txt
```

---

## Run

```bash
python main.py
```

---

## Configuration

Defined in `config.py`:

```python
FULLSCREEN = False
SOCKET_PATH = "~/.pricewiz/socket.sock"
SOCKET_TIMEOUT_SECONDS = 2.0
USE_MOCK_DATA_IF_SOCKET_FAILS = True
```

---

## Offline Mode

If the backend is unavailable:

- Falls back to mock data
- UI remains fully functional

---

## Persistence

User configuration data is stored locally:

```
gui-mod/data/user_energy_profile.json
```

- Stored as JSON
- Automatically created if missing
- Managed by `GUIController`

### Usage

- Loaded on application startup
- Updated when the user submits the Energy Profile form
- Persisted between sessions

### Notes

- No external database required
- Invalid or missing files are safely ignored

---

## Display Modes

| Mode       | Description           |
| ---------- | --------------------- |
| Windowed   | Centered on screen    |
| Fullscreen | Borderless kiosk mode |

```python
FULLSCREEN = True
```

---

## Notes

- Requires Linux for full functionality (Wi-Fi, brightness)
- `nmcli` must be installed for Wi-Fi control
- Brightness may require elevated permissions
- Backend must return valid JSON payloads

---

## Summary

The GUI module:

- Provides a modular Qt-based interface
- Communicates via UNIX sockets
- Supports offline/mock operation
- Integrates system-level controls
- Is optimized for embedded/touch environments

---

## Author

Hugo Silva