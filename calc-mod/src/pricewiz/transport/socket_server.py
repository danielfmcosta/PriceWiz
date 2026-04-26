import os
import socket
import json

from pricewiz.services.updater import should_update, update, get
from pricewiz.handlers.handle_energy_profile import handle_energy_profile

BASE_PATH = os.path.expanduser("~/.pricewiz/")
SOCKET_PATH = os.path.join(BASE_PATH, "socket.sock")

def is_energy_profile(request: dict) -> bool:
    return "pv_capacity" in request and "tariff_type" in request


def start_socket():
    os.makedirs(BASE_PATH, exist_ok=True)

    if os.path.exists(SOCKET_PATH):
        os.remove(SOCKET_PATH)

    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(SOCKET_PATH)
    server.listen(5)

    print("Socket server running...")

    while True:
        conn, _ = server.accept()

        try:
            raw = conn.recv(4096).decode()
            request = json.loads(raw)


            if "window" in request and request.get("window") == "price_window":
                if should_update():
                    update()
                payload = get()

            # energy profile (NEW auto-detection)
            elif is_energy_profile(request):
                payload = handle_energy_profile(request)

            else:
                payload = {"error": "Unknown request format"}

            conn.sendall((json.dumps(payload) + "\n").encode())

        except Exception as e:
            conn.sendall((json.dumps({"error": str(e)}) + "\n").encode())

        finally:
            conn.close()