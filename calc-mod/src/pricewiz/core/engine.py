from ..storage.lmdb_store import load_data
from .time_utils import time_index, day_type, season, tariff_type
from .colors import color_map
from .charts import build_chart
import datetime


def compute():
    erse, omie = load_data()
    
    omie = [p / 1000 for p in omie]
    
    idx = max(0, min(95, time_index()))

    t = tariff_type()
    s = season()
    d = day_type()

    erse_vec = erse.get(t, {}).get(s, {}).get(d, ["V"] * 96)

    current_price = omie[idx] if idx < len(omie) else 0.0
    current_color = color_map(erse_vec[idx])

    # next peak
    next_peak = None
    for i in range(idx + 1, 96):
        if erse_vec[i] == "P":
            h = i // 4
            m = (i % 4) * 15
            next_peak = f"{h:02d}:{m:02d}"
            break

    if not next_peak:
        next_peak = "None"

    now = datetime.datetime.now()

    return {
        "timestamp": now.strftime("%Y/%m/%d|%H:%M"),
        "current_omie_price": f"{current_price:.2f}",
        "current_erse_color": current_color,
        "upcoming_sub_label": f"Next peak at {next_peak}",
        "barchart24": build_chart(idx, omie, erse_vec, 24),
        "barchart18": build_chart(idx, omie, erse_vec, 18),
        "barchart12": build_chart(idx, omie, erse_vec, 12),
        "barchart6": build_chart(idx, omie, erse_vec, 6),
        "barchart3": build_chart(idx, omie, erse_vec, 3),
    }