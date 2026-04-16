from pathlib import Path

# Base application info
APP_NAME = "PriceWiz"

# GUI
WINDOW_WIDTH = 320
WINDOW_HEIGHT = 240
FULLSCREEN = False  

# UNIX socket
SOCKET_PATH = str(Path("~/.pricewiz/pricewiz.sock").expanduser())
SOCKET_TIMEOUT_SECONDS = 2.0

# Development / fallback
USE_MOCK_DATA_IF_SOCKET_FAILS = True
AUTO_REQUEST_ON_CONNECT = True