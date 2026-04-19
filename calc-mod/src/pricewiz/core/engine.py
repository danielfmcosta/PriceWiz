from ..storage.file_store import load_data
from .time_utils import time_index, day_type, season, tariff_type
from .colors import color_map
from .charts import build_chart
import datetime


def compute():
    erse, omie, multi_omie = load_data()

    # ---------------------------
    # NORMALIZATION
    # ---------------------------
    omie = [p / 1000 for p in omie]

    multi_omie = [
        {
            "date": day["date"],
            "data": day["data"],
            "values": [v / 1000 for v in day["values"]]
        }
        for day in multi_omie
    ]

    # ---------------------------
    # SINGLE DAY CONTEXT
    # ---------------------------
    idx = max(0, min(95, time_index()))

    t = tariff_type()
    s = season()
    d = day_type()

    erse_vec = erse.get(t, {}).get(s, {}).get(d, ["V"] * 96)

    current_price = omie[idx] if idx < len(omie) else 0.0
    current_color = color_map(erse_vec[idx])

    # ---------------------------
    # MULTI-DAY CONTEXT
    # ---------------------------
    current_date = datetime.datetime.now().strftime("%Y-%m-%d")

    multi_barcharts = []

    for day in multi_omie:
        date = day["date"]
        values = day["values"]

        # IMPORTANT:
        # multi-day view must not depend on current idx or ERSE alignment
        safe_erse = ["V"] * len(values)

        chart = build_chart(
            0,
            values,
            safe_erse,
            24
        )

        if chart:
            multi_barcharts.append({
                "date": date,
                "chart": chart
            })

    # ---------------------------
    # NEXT PRICE MOVE
    # ---------------------------
    next_price_move = None
    next_price_type = None  # "increase" or "decrease"

    for i in range(idx + 1, 96):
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

    now = datetime.datetime.now()

    # ---------------------------
    # OUTPUT
    # ---------------------------
    return {
        "timestamp": now.strftime("%Y/%m/%d|%H:%M"),

        "current_omie_price": f"{current_price:.3f}",
        "current_erse_color": current_color,
        "upcoming_sub_label": (
            "Next price increase at " + next_price_move
            if next_price_type == "increase"
            else "Next price drop at " + next_price_move
            if next_price_type == "decrease"
            else "No price move"
        ),

        # SINGLE DAY CHARTS
        "barchart24": build_chart(idx, omie, erse_vec, 24),
        "barchart18": build_chart(idx, omie, erse_vec, 18),
        "barchart12": build_chart(idx, omie, erse_vec, 12),
        "barchart6": build_chart(idx, omie, erse_vec, 6),
        "barchart3": build_chart(idx, omie, erse_vec, 3),

        # MULTI DAY CHARTS
        "multi_barcharts": multi_barcharts
    }