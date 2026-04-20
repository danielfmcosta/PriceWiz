from ..storage.file_store import load_data
from .time_utils import time_index, day_type, season, tariff_type
from .colors import color_map
from .charts import build_chart
import datetime


def compute():
    erse, omie = load_data()

    # ---------------------------
    # NORMALIZATION
    # ---------------------------
    omie = [p / 1000 for p in omie]
    
    if len(omie) == 96:
        omie = omie + omie
    # ---------------------------
    # DOUBLE DAY CONTEXT
    # ---------------------------
    idx = max(0, min(191, time_index()))

    today = datetime.datetime.now()
    tomorrow = today + datetime.timedelta(days=1)
    
    t = tariff_type()
    s_today = season(today)
    s_tomorrow = season(today)
    d_today = day_type(tomorrow)
    d_tomorrow = day_type(tomorrow)

    erse_vec_1 = erse.get(t, {}).get(s_today, {}).get(d_today, ["V"] * 96)
    erse_vec_2 = erse.get(t, {}).get(s_tomorrow, {}).get(d_tomorrow, ["V"] * 96)
    erse_vec = erse_vec_1 + erse_vec_2

    current_price = omie[idx] if idx < len(omie) else 0.0
    current_color = color_map(erse_vec[idx],t)
    # ---------------------------
    # MULTI-DAY CONTEXT
    # ---------------------------
    current_date = datetime.datetime.now().strftime("%Y-%m-%d")

    # ---------------------------
    # NEXT PRICE MOVE
    # ---------------------------
    next_price_move = None
    next_price_type = None  # "increase" or "decrease"

    for i in range(idx + 1, 192):
        if erse_vec[i] != "V":  # any non-normal state = signal
            h = i // 4
            m = (i % 4) * 15

            time_str = f"{h:02d}:{m:02d}"

            # interpret signal
            if erse_vec[i] == "P":
                next_price_type = "increase"
            else:
                next_price_type = "decrease"

            next_price_move = f"{time_str}"
            break

    if not next_price_move:
        next_price_move = "None"
        next_price_type = "none"
    # ---------------------------
    # COLOR DEFINITION
    # ---------------------------
    color_vec = [color_map(erse_vec[i], t) for i in range(192)]
    # ---------------------------
    # OUTPUT
    # ---------------------------
    return {
        "timestamp": today.strftime("%Y/%m/%d|%H:%M"),

        "current_omie_price": f"{current_price:.3f}",
        "current_erse_color": current_color,
        "upcoming_sub_label": (
            "Next price increase at " + next_price_move
            if next_price_type == "increase"
            else "Next price drop at " + next_price_move
            if next_price_type == "decrease"
            else "No price move"
        ),

        # DOUBLE DAY CHARTS
        "barchart24": build_chart(idx, omie, 24, color_vec,24),
        "barchart18": build_chart(idx, omie, 18, color_vec,24),
        "barchart12": build_chart(idx, omie, 12, color_vec,24),
        "barchart6": build_chart(idx, omie, 6, color_vec,24),
        "full_barchart": build_chart(0, omie, 48, color_vec,192)
    }