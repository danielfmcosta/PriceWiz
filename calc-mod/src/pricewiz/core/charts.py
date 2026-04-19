from .colors import color_map

def build_chart(idx, omie, erse_vec, hours):
    step = max(1, (hours * 4) // 12)
    bars = []

    for i in range(12):
        j = min(95, idx + i * step)

        h = j // 4
        m = (j % 4) * 15

        price = omie[j] if j < len(omie) else 0.0
        color = color_map(erse_vec[j] if j < len(erse_vec) else "V")

        bars.append([f"{h:02d}:{m:02d}", f"{price:.3f}", color])

    return bars