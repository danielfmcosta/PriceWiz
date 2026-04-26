from ..storage.file_store import load_data
from .time_utils import time_index, day_type, season
from .colors import color_map_static, color_map_dinamic
from .charts import build_chart
from .tariff_calc import tariff_calc
from .price_analysis import find_next_price_move
import datetime


def compute(pv_capacity=None, pv_efficiency=None,tariff_type=None, tariff_period=None, company=None):
    erse, omie, price_min, price_max = load_data()
    
    price_min /= 1000
    price_max /= 1000

    # ---------------------------
    # DOUBLE DAY CONTEXT
    # ---------------------------
    idx = max(0, min(191, time_index()))
    today = datetime.datetime.now()
    tomorrow = today + datetime.timedelta(days=1)
    
    t = tariff_calc(tariff_type,tariff_period)
    
    s_today = season(today)
    s_tomorrow = season(today)
    d_today = day_type(tomorrow)
    d_tomorrow = day_type(tomorrow)
    
    if t != "DINAMICO":
        erse_vec_1 = erse.get(t, {}).get(s_today, {}).get(d_today, ["V"] * 96)
        erse_vec_2 = erse.get(t, {}).get(s_tomorrow, {}).get(d_tomorrow, ["V"] * 96)
        erse_vec = erse_vec_1 + erse_vec_2
    else:
        erse_vec = {}
    # ----------------------------
    # PRICE DEFINITION
    # ----------------------------
    if t != "DINAMICO":
        price_values = {
        "V":0,
        "NV":0,
        "C":0,
        "P":0,
        "S":0,
        }
        #... Do something like price_values["V"],price_values["NV"] = comp_prices("BI") if t.endswith("BI") and price_values["V"],price_values["C"],price_values[P] = comp_price("TRI") if t.endswith("TRI")
        #... Also do something like for i in range(192), price[i]=price_values[erse_vec[i]
        if t == "SIMPLE": 
            price_values["S"] = 70 # replace with a function comp_prices
            erse_vec = ["S"] * 192
        if t.endswith("BI"):  price_values["V"],price_values["NV"] = {50,85} # replace with a function comp_prices("BI")
        if t.endswith("TRI"):  price_values["V"],price_values["C"],price_values["P"] = {50,75,110} # replace with a function comp_prices("TRI")
        price = [price_values[erse_vec[i]] / 1000 for i in range(192)]
        print("ACTUAL NON DINAMIC PRICE DLC SOON")
    else:
        price = [p / 1000 for p in omie]
    print("Teste 3")
    # ----------------------------
    # COLOR DEFINITION
    # ----------------------------
    if t != "DINAMICO":
        color_vec = [color_map_static(erse_vec[i], t) for i in range(192)]
    else:
        color_vec = [color_map_dinamic(price[i],price_min,price_max) for i in range(192)]
    current_price = price[idx] if idx < len(price) else 0.0
    
    # NEXT PRICE MOVE
    
    next_price_move,next_price_type = find_next_price_move(idx, t, erse_vec, price)
    
    # ---------------------------
    # OUTPUT
    # ---------------------------
    print("Price type is ",t)
    print("Current_price is",price[idx])
    return {
        "timestamp": today.strftime("%Y/%m/%d|%H:%M"),

        "current_omie_price": f"{current_price:.3f}",
        "current_erse_color": color_vec[idx],
        "upcoming_sub_label": (
            "Next price increase at " + next_price_move if next_price_type == "increase"
            else "Next price drop at " + next_price_move if next_price_type == "decrease"
            else "No price move"
        ),

        # DOUBLE DAY CHARTS
        "barchart24": build_chart(idx, price, 24, color_vec,24),
        "barchart18": build_chart(idx, price, 18, color_vec,24),
        "barchart12": build_chart(idx, price, 12, color_vec,24),
        "barchart6": build_chart(idx, price, 6, color_vec,24),
        "full_barchart": build_chart(0, price, 48, color_vec,192)
    }