def build_chart(idx, omie, hours,color_vec,sz):
    step = max(1, (hours * 4) // sz)
    bars = []

    n = len(omie)

    for i in range(sz):
        j = min(n - 1, idx + i * step)

        h = (j // 4) % 24
        m = (j % 4) * 15

        price = omie[j]
        color = color_vec[j]
        bars.append([
            f"{h:02d}:{m:02d}",
            f"{price:.3f}",
            color
        ])

    return bars