import os
import json

BASE_PATH = os.path.expanduser("~/.pricewiz/")


def load_file(name, default):
    path = os.path.join(BASE_PATH, f"{name}.data")

    if not os.path.exists(path):
        return default

    try:
        with open(path, "r") as f:
            return json.load(f)
    except Exception:
        return default


def load_data():
    erse = load_file("erse", {})
    omie = load_file("omie", [])
    limits = load_file("minmax_omie", {})
    min = limits.get("min")
    max = limits.get("max")
    return erse, omie, min, max