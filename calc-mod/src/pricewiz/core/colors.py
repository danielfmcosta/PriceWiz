def color_map(v):
    return {
        "V": "green",
        "NV": "green",
        "C": "yellow",
        "P": "red"
    }.get(v, "gray")