import os, sys, socket, json, datetime

BASE_PATH = os.path.expanduser("~/.pricewiz/")
SOCKET_PATH = os.path.join(BASE_PATH, "socket.sock")
SLOTS = 192
RULES = {
        "CICLO-DIARIO BI": {"V": "BI-VALLEY", "NV": "BI-PEAK"},
        "CICLO-SEMANAL BI": {"V": "BI-VALLEY", "NV": "BI-PEAK"},
        "CICLO-DIARIO TRI": {"V": "TRI-VALLEY", "C": "TRI-SHOULDER", "P": "TRI-PEAK"},
        "CICLO-SEMANAL TRI": {"V": "TRI-VALLEY", "C": "TRI-SHOULDER", "P": "TRI-PEAK"},
        "SIMPLE": {"S": "SIMPLE"}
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
        return load_file("erse", {}), load_file("omie", []), load_file("forecast", {})

# =====================================================
# CORE UTILS
# =====================================================
def season(date):
        return "SUMMER" if 4 <= date.month <= 9 else "WINTER"

def day_type(date):
        return "WEEKDAY" if date.weekday() < 5 else "SATURDAY" if date.weekday == 5 else "SUNDAY"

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

def minmax(o):
        mn, mx = 1e9, -1e9
        for v in o.values():
                for p in v:
                        mn = min(mn, p)
                        mx = max(mx, p)
        return mn/1000, mx/1000
def chart(i, arr, c, h):
        n = h * 4
        s = max(1, n // 24)
        return [[f"{(j:=min(len(arr)-1, i+k*s))//4%24:02d}:{(j%4)*15:02d}", f"{arr[j]:.3f}", c[j]] for k in range(24)]

# =====================================================
# OMIE + FORECAST FALLBACK
# =====================================================
# OMIE publishes D+1 around 13:00 Lisbon time. Until then, omie["+1"] is
# zero-filled by pricewiz_fetch. The forecast block writes day_vectors keyed
# the same way ("0", "+1", "+2") into forecast.data, so for any zero slot we
# substitute the forecast — the GUI never has to know which is which.
def omie_stream_with_fallback(omie, forecast):
        raw_today = omie.get("0", [])
        raw_tomorrow = omie.get("+1", [])

        fc_vectors = forecast.get("day_vectors", {})
        fc_today = fc_vectors.get("0", [])
        fc_tomorrow = fc_vectors.get("+1", [])

        def merge(official, fallback):
                out = []
                for idx in range(96):
                        v = official[idx] if idx < len(official) else 0.0
                        if isinstance(v, (int, float)) and v != 0.0:
                                out.append(v)
                        elif idx < len(fallback):
                                out.append(fallback[idx])
                        else:
                                out.append(0.0)
                return out

        return merge(raw_today, fc_today) + merge(raw_tomorrow, fc_tomorrow)

# =====================================================
# COMPUTE
# =====================================================

def compute(request):
        erse, omie, forecast = load_data()
        print(omie.get("0"))
        idx = min(191, max(0, time_index()))
        now = datetime.datetime.now()

        tariff_type = request.get("tariff_type")
        tariff_period = request.get("tariff_period")
        supplier = request.get("supplier")

        # prices from GUI
        price1 = float(request.get("price1") or 0)
        price2 = float(request.get("price2") or 0)
        price3 = float(request.get("price3") or 0)

        pv_capacity = request.get("pv")

        t = tariff(tariff_type, tariff_period)
        # ==========================================
        # PRICE VECTOR
        # ==========================================
        if t != "DINAMICO":
                base = erse.get(t, {})

                nxt = now + datetime.timedelta(days=1)

                vec = (
                        base.get(season(now), {}).get(day_type(now), ["V"] * 96) +
                        base.get(season(nxt), {}).get(day_type(nxt), ["V"] * 96)
                )

                if t == "SIMPLE":
                        vec = ["S"] * SLOTS

                # 🔥 map GUI prices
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
                # Use forecast as fallback where omie is zero-filled (e.g. D+1
                # before ~13:00 publication, or any other gap).
                raw = omie_stream_with_fallback(omie, forecast)
                price = [p/1000 for p in raw if isinstance(p, (int, float))]

        # ==========================================
        # COLORS
        # ==========================================
        if t != "DINAMICO":
                colors = [color_static(v, t) for v in vec]
        else:
                mn, mx = minmax(omie)
                colors = [color_dynamic(price[i], mn, mx) for i in range(len(price))]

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
        # OUTPUT
        # ==========================================
        return {
                "timestamp": now.strftime("%Y/%m/%d|%H:%M"),
                "current_omie_price": f"{price[idx]:.3f}",
                "current_erse_color": colors[idx],
                "upcoming_sub_label": (
                        "Next price increase at " + nxt_time if nxt_type == "increase"
                        else "Next price drop at " + nxt_time if nxt_type == "decrease"
                        else "No price move"
                ),
                "barchart24": chart(idx, price, colors, 24),
                "barchart18": chart(idx, price, colors, 18),
                "barchart12": chart(idx, price, colors, 12),
                "barchart6": chart(idx, price, colors, 6),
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
