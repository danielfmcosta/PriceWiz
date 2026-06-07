import os, sys, socket, json, datetime

BASE_PATH = os.path.expanduser("~/.pricewiz/")
SOCKET_PATH = os.path.join(BASE_PATH, "socket.sock")

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_PATH = os.path.join(SCRIPT_DIR, "..", "assets")

SLOTS = 192
RULES = {
        "CICLO-DIARIO BI": {"V": "BI-VALLEY", "NV": "BI-PEAK"},
        "CICLO-SEMANAL BI": {"V": "BI-VALLEY", "NV": "BI-PEAK"},
        "CICLO-DIARIO TRI": {"V": "TRI-VALLEY", "C": "TRI-SHOULDER", "P": "TRI-PEAK"},
        "CICLO-SEMANAL TRI": {"V": "TRI-VALLEY", "C": "TRI-SHOULDER", "P": "TRI-PEAK"},
        "SIMPLE": {"S": "SIMPLE"}
}
DPD = { # Dinamic Price Deviation
        "GL": 1.10, #Grid Losses
        "AF": 1.03, #Adequacy Factor
        "CM": 0.005, #Comercializing tariff
        "TAR": 0.06, #Tarifa de Acesso à Rede
}
# =====================================================
# LOAD
# =====================================================

def load_file(name, default):
        p = os.path.join(BASE_PATH, f"{name}.data")
        if not os.path.exists(p): return default
        try:
                return json.load(open(p))
        except:
                return default

def load_data():
        return load_file("erse", {}), load_file("omie", []), load_file("forecast",[]), load_file("weather",{}), load_file("profile",{}), load_file("co2",{})

# =====================================================
# CORE UTILS
# =====================================================
def season(date):
        return "SUMMER" if 4 <= date.month <= 9 else "WINTER"

def day_type(date):
    wd = date.weekday()
    if wd < 5:
        return "WEEKDAY"
    elif wd == 5:
        return "SATURDAY"
    else:
        return "SUNDAY"

def time_index():
        n = datetime.datetime.now()
        return n.hour * 4 + n.minute // 15

def tariff(t, p):
        return "DINAMICO" if t == "Indexed" else {
                "Bi-hourly (daily cycle)": "CICLO-DIARIO BI",
                "Bi-hourly (weekly cycle)": "CICLO-SEMANAL BI",
                "Tri-hourly (daily cycle)": "CICLO-DIARIO TRI",
                "Tri-hourly (weekly cycle)": "CICLO-SEMANAL TRI",
                "Simple": "SIMPLE"
        }.get(p or t)

def color_static(s, t):
        return {
                "SIMPLE": "blue"
        }.get(t, {
                "V": "green",
                "NV": "red",
                "C": "yellow",
                "P": "red"
        }.get(s, "gray"))

def color_dynamic(x, mn, mx):
        g = mx - mn
        return "green" if x <= mn + g/3 else "yellow" if x <= mn + 2*g/3 else "red"

def minmax(price):
        mn, mx = 1e9, -1e9
        for i in range(len(price)):
                mn = min(mn, price[i])
                mx = max(mx, price[i])
        return mn, mx

def chart(i, arr, c, h):
        n = h * 4
        s = max(1, n // 24)

        out = []

        for k in range(24):
                j = i + k * s

                if j >= len(arr):
                        break

                out.append([
                        f"{(j // 4) % 24:02d}:{(j % 4) * 15:02d}",
                        f"{arr[j]:.3f}",
                        c[j],
                ])

        return out
def compress(values):
    """
    Compress any vector into 24 averaged values.
    """

    step = max(1, len(values) // 24)

    return [
        sum(values[i:i + step]) / len(values[i:i + step])
        for i in range(0, len(values), step)
    ][:24]

def merge_data(omie,forecast):
        inc=omie.get("+1") or [0] * 96
        comp = forecast.get("+1") or [0] * 96
        for i in range(1,96):
                if inc[i] == 0:
                        inc[i] = comp[i]
        raw = omie.get("0",[0]*96) + inc + forecast.get("+2",[0]*96) + forecast.get("+3",[0]*96)
        return [p/1000 for p in raw if isinstance(p, (int, float))]

# =====================================================
# WEATHER AND OTHERS
# =====================================================
def weather_icon(condition, day, now):

        ICONS = {
        "clear": {0},

        "partly_cloudy": {1, 2, 3},

        "fog": {45, 48},

        "showers": {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82},

        "snow": {71, 73, 75, 77, 85, 86},

        "storms": {95, 96, 99},

        #"wind": {}}
        }

        icon = "clear"

        for name, values in ICONS.items():
                if condition in values:
                        icon = name
                        break
        sunset = datetime.datetime.strptime(day,"%H:%M").time()
        suffix = "day" if sunset > now.time()  else "night"

        return os.path.join(
                ASSETS_PATH,
                f"{icon}_{suffix}.png"
        )   

def CO2_icon(CO2):
        intensity = CO2.get("zones",{}).get("PT",{}).get("carbon_intensity",{})
        if intensity < 150:
                return os.path.join(
                        ASSETS_PATH,
                        "leaf.png")
        if intensity < 300:
                return os.path.join(
                        ASSETS_PATH,
                        "mixed.png")
        return os.path.join(
                ASSETS_PATH,
                "dirty.png")

def weather_get(weather,now):

        weather_data = {
                "fetch_date": None,
                "air_temperature": [None] * 96,
                "weather_code": [None] * 96,
                "sunset": None
                }

        # Fetch date
        weather_data["fetch_date"] = datetime.datetime.strptime(
                weather.get("issued_at"),
                "%Y-%m-%dT%H:%M:%S"
        )

        offset = (now.date() - weather_data["fetch_date"].date()).days
        day = {0: "0", 1: "+1", 2: "+2"}.get(offset)
        
        weather_data["air_temperature"] = [
        round(x) for x in weather.get("days", {}).get(day, {}).get("air_temp", [0] * 96)
        ]
        weather_data["weather_code"] = weather.get("days",{}).get(day,{}).get("weather_code",[0] * 96)
        weather_data["sunset"] = weather.get("days",{}).get(day,{}).get("sunset","19:00")
                
        return weather_data
    
def compute_pv_series(weather_data, pv_power_w):

        pv_output = []
        for day in ["0", "+1", "+2"]:
                ghi = weather_data["days"][day]["ghi"]
                temp = weather_data["days"][day]["air_temp"]

                pv_series = []
                for g, t in zip(ghi, temp):
                        # Irradiance contribution (0–1 scale)
                        irradiance_factor = g / 1000.0
                        # Base PV power
                        pv_power = pv_power_w * irradiance_factor


                        # Temperature derating
                        temp_factor = 1 - 0.004 * (t - 25)
                        pv_power *= temp_factor

                        # Clamp to physical limits
                        if pv_power < 0:
                                pv_power = 0
                        elif pv_power > pv_power_w:
                                pv_power = pv_power_w

                        pv_series.append(pv_power/4000)

                pv_output = pv_output + pv_series
        return pv_output
                        
def eod_cost(profile, pv, price, sell):
        eod = 0
        for i in range(96):
                Con = max(0, profile[i]-pv[i])
                Inj = max(0, pv[i]-profile[i])
                eod = eod + Con * price[i] - Inj * sell
        return eod / 3
                

def profile_get(profile, contracted, people_cycle):

        import datetime

        now = datetime.datetime.now()

        baseload = 0.10 # Standby Fraction
        active_fraction = 1 - baseload 
        n_typical = 1.0 # Baseline Household Size

        factor = 0.85 * contracted 

        slices = [
                (1, 0, 20),
                (2, 20, 36),
                (3, 36, 52),
                (4, 52, 72),
                (5, 72, 88),
                (6, 88, 96)
        ]

        # completely flat array
        prof = []

        total_energy = 0

        for off in range(5):

                prof_day = profile.get(
                (now + datetime.timedelta(days=off)).strftime("%d/%m/%Y"),
                [0] * 96
                )

                for idx, start, end in slices:

                        # cycle 6 repeats cycle 1
                        cycle_key = 1 if idx == 6 else idx

                        n_people = people_cycle.get(cycle_key, 0)

                        scale = baseload + (active_fraction * (n_people / n_typical))

                        cycle_values = [
                                v * factor * scale
                                for v in prof_day[start:end]
                        ]
                
                        prof.extend(cycle_values)

                        total_energy += sum(cycle_values)


        iva = 0.06 if total_energy < 200000 else 0.23

        return prof, iva
# =====================================================
# COMPUTE
# =====================================================
def compute(request):
        erse, omie, forecast, weather, profile, co2 = load_data()
        idx = min(191, max(0, time_index()))
        
        now = datetime.datetime.now()


        weather_data = weather_get(weather,now)
        
        people_cycle = {
        i: int(request.get(f'people_cycle_{i}', 1))
        for i in range(1, 6)
        }
        
        contracted = request.get("contracted_power")
        contracted = float(contracted.strip().split(" ")[0])
        
        profile_data, iva = profile_get(profile, contracted, people_cycle)
        
        
        intensity = co2.get("zones",{}).get("PT",{}).get("carbon_intensity",100)

        tariff_type = request.get("tariff_type")
        tariff_period = request.get("tariff_period")
        #supplier = request.get("supplier")

        # prices from GUI
        price1 = float(request.get("price1") or 0)
        price2 = float(request.get("price2") or 0)
        price3 = float(request.get("price3") or 0)

        pv_power = float(request.get("pv"))
        pv_output = compute_pv_series(weather,pv_power)

        t = tariff(tariff_type, tariff_period)
        # ==========================================
        # PRICE VECTOR
        # ==========================================
        if t != "DINAMICO":
                base = erse.get(t, {})
                vec = []
                for offset in range(0,5):
                        nxt = now + datetime.timedelta(days=offset)
                        vec = vec +  base.get(season(nxt), {}).get(day_type(nxt), ["V"] * 96)   

                if t == "SIMPLE":
                        vec = ["S"] * SLOTS

                # map GUI prices
                def map_price(v):
                        if t == "SIMPLE":
                                return price1
                        elif "BI" in t:
                                return price1 if v == "V" else price2
                        elif "TRI" in t:
                                if v == "V": return price1
                                elif v == "C": return price2
                                elif v == "P": return price3
                        return price1

                price = [map_price(v) for v in vec]

        else:
                price = merge_data(omie,forecast.get("day_vectors",{}))
                for i,p in enumerate(price):
                        price[i] = (p*DPD["GL"]*DPD["AF"] + DPD["CM"] + DPD["TAR"]) * (1+ iva)
        # ==========================================
        # COLORS
        # ==========================================
        mn, mx = minmax(price)
        if t != "DINAMICO":
                colors = [color_static(v, t) for v in vec]
        else:
                colors = [
                        color_dynamic(price[i], mn, mx)
                        for i in range(len(price))
                ]
        # ==========================================
        # NEXT PRICE CHANGE
        # ==========================================
        nxt_type, nxt_time = None, None
        cur = vec[idx] if t != "DINAMICO" else price[idx]

        for i in range(idx+1, min(SLOTS, len(price))):
                if (vec[i] if t != "DINAMICO" else price[i]) != cur:
                        nxt_type = "increase" if (
                                (vec[i] > cur) if t != "DINAMICO" else (price[i] > cur)
                        ) else "decrease"

                        nxt_time = f"{(i//4)%24:02d}:{(i%4)*15:02d}"
                        break

        # ==========================================
        # EOD PRICE
        # ==========================================
        sell = float(request.get("injection_cost",0))
        eod = round(eod_cost(profile_data[0:96],pv_output[0:96],price[0:96],sell),3)
        # ==========================================
        # OUTPUT
        # ==========================================
        return {
                "timestamp": now.strftime("%Y/%m/%d|%H:%M"),
                "current_omie_price": f"{price[idx]:.3f}",
                "current_erse_color": colors[idx],
                "upcoming_sub_label": (
                        "" if t == "DINAMICO"
                        else "Next price increase at " + nxt_time if nxt_type == "increase"
                        else "Next price drop at " + nxt_time if nxt_type == "decrease"
                        else "No price move"
                ),
                "barchart_ylim": [mn*0.6,mx],
                "barchart72": chart(idx, price, colors, 72),
                "barchart48": chart(idx, price, colors, 48),
                "barchart24": chart(idx, price, colors, 24),
                "barchart18": chart(idx, price, colors, 18),
                "barchart12": chart(idx, price, colors, 12),
                "barchart6": chart(idx, price, colors, 6),
                "weather":{"curr":weather_data["air_temperature"][idx], "H":max(weather_data["air_temperature"]), "L":min(weather_data["air_temperature"]), "icon":weather_icon(weather_data["weather_code"][idx],weather_data["sunset"],now)},
                "co2":{"index":intensity,"icon":CO2_icon(co2)},
                
                "pv_prod_72": compress(pv_output[idx:idx + 3*96]),
                "pv_prod_48": compress(pv_output[idx:idx + 2*96]),
                "pv_prod_24": compress(pv_output[idx:idx + 96]),
                "pv_prod_18": compress(pv_output[idx:idx + 72]),
                "pv_prod_12": compress(pv_output[idx:idx + 48]),
                "pv_prod_6":  compress(pv_output[idx:idx + 24]),

                "consumption_72": compress(profile_data[idx:idx + 3*96]),
                "consumption_48": compress(profile_data[idx:idx + 2*96]),
                "consumption_24": compress(profile_data[idx:idx + 96]),
                "consumption_18": compress(profile_data[idx:idx + 72]),
                "consumption_12": compress(profile_data[idx:idx + 48]),
                "consumption_6":  compress(profile_data[idx:idx + 24]),
                "eod_cost": eod,
        }
# =====================================================
# SOCKET
# =====================================================
def is_full_request(r):
        required = {
                "supplier",
                "tariff_type",
                "tariff_period",
                "contracted_power",
                "local",
                "pv",
                "price1"
        }
        return isinstance(r, dict) and required.issubset(r.keys())

def start():
        os.makedirs(BASE_PATH, exist_ok=True)
        if os.path.exists(SOCKET_PATH):
                os.remove(SOCKET_PATH)

        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.bind(SOCKET_PATH)
        s.listen(5)

        while True:
                c, _ = s.accept()
                try:
                        data = c.recv(4096).decode().strip()
                        request = json.loads(data)

                        if is_full_request(request):
                                out = compute(request)
                        else:
                                out = {"error": "Incomplete request payload"}

                        c.sendall((json.dumps(out) + "\n").encode())

                except Exception as e:
                        c.sendall((json.dumps({"error": str(e)}) + "\n").encode())

                finally:
                        c.close()

if __name__ == "__main__":
        start()