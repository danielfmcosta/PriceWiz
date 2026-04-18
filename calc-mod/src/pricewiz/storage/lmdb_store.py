import lmdb
import os
import json

BASE_PATH = os.path.expanduser("~/.pricewiz/")
LMDB_PATH = os.path.join(BASE_PATH, "lmdb")

os.makedirs(LMDB_PATH, exist_ok=True)

env = lmdb.open(LMDB_PATH, map_size=10 * 1024 * 1024)


def safe_load(txn, key, default):
    data = txn.get(key)
    if data is None:
        return default
    return json.loads(data.decode())


def load_data():
    with env.begin() as txn:
        erse = safe_load(txn, b"erse", {})
        omie = safe_load(txn, b"omie", [0.0] * 96)
    return erse, omie