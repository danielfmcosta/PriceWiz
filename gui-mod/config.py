from pathlib import Path

APP_NAME = "PriceWiz"

WINDOW_WIDTH = 800
WINDOW_HEIGHT = 480
FULLSCREEN = False

SOCKET_PATH = str(Path("~/.pricewiz/socket.sock").expanduser())
SOCKET_TIMEOUT_SECONDS = 2.0
PRICE_POLL_INTERVAL_MS = 60_000

USE_MOCK_DATA_IF_SOCKET_FAILS = True