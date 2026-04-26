import socket
import json
import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from config import get_socket_path

SOCKET_PATH = get_socket_path()


def pretty_print(data):
    print("\n================ PRICEWIZ SNAPSHOT ================\n")

    print(f" Timestamp: {data.get('timestamp')}")
    print(f" OMIE Price: {data.get('current_omie_price')} €")
    print(f" ERSE Color: {data.get('current_erse_color')}")
    print(f" Status: {data.get('upcoming_sub_label')}")

    print("\n---------------- SINGLE DAY CHARTS ----------------\n")

    for key in ["barchart24", "barchart18", "barchart12", "barchart6", "full_barchart"]:
        chart = data.get(key, [])

        print(f"{key.upper()} ({len(chart)} points):")

        for entry in chart:
            time, price, color = entry
            print(f"  {time:>5} | {price:>6} € | {color}")

        print("")

    print("===================================================\n")


def main():
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.connect(SOCKET_PATH)

    # TEST REQUEST (you can switch this easily)
    #request = {
    #    "window": "price_window",
    #    "action": "get_state"
    #}

    # OR test energy profile like this:
    request = {
         "window": "energy_profile",
         "data": {
             "company": "EDP Comercial",
             "tariff_type": "Fixed",
             "tariff_period": "Bi-hourly",
             "pv_capacity": "500",
             "pv_efficiency": "70"
         }
     }

    sock.sendall(json.dumps(request).encode())

    raw = sock.recv(65536).decode(errors="replace")
    sock.close()

    data = json.loads(raw.split("\n")[0])

    pretty_print(data)