import lmdb
import json
import os
import math
import random

BASE_PATH = os.path.expanduser("~/.pricewiz/")
LMDB_PATH = os.path.join(BASE_PATH, "lmdb")

env = lmdb.open(LMDB_PATH, map_size=10 * 1024 * 1024)


def generate_omie():
    data = []
    for i in range(96):
        hour = i / 4
        price = 50 + 20 * math.sin((hour - 6) * math.pi / 12)
        if 18 <= hour <= 21:
            price += 30
        price += random.uniform(-5, 5)
        data.append(round(price, 2))
    return data


def generate_erse():
    vec = []
    for i in range(96):
        h = i / 4
        if 0 <= h < 8 or 22 <= h < 24:
            vec.append("V")
        elif 18 <= h < 21:
            vec.append("P")
        else:
            vec.append("NV")
    return vec


def seed():
    erse = {
        "CICLO-SEMANAL BI": {
            "WINTER": {
                "WEEKDAY": generate_erse(),
                "SATURDAY": generate_erse(),
                "SUNDAY": generate_erse(),
            },
            "SUMMER": {
                "WEEKDAY": generate_erse(),
                "SATURDAY": generate_erse(),
                "SUNDAY": generate_erse(),
            }
        }
    }

    omie = generate_omie()

    with env.begin(write=True) as txn:
        txn.put(b"erse", json.dumps(erse).encode())
        txn.put(b"omie", json.dumps(omie).encode())

    print("Fake data seeded")


if __name__ == "__main__":
    seed()