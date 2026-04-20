import os
import socket
import json

from pricewiz.services.updater import should_update, update, get

BASE_PATH = os.path.expanduser("~/.pricewiz/")
SOCKET_PATH = os.path.join(BASE_PATH, "socket.sock")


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
            conn.recv(1024)

            # 👇 updater integration
            if should_update():
                update()

            payload = get()

            
            conn.sendall((json.dumps(payload) + "\n").encode())

        except Exception as e:
            conn.sendall((json.dumps({"error": str(e)}) + "\n").encode())

        finally:
            conn.close()