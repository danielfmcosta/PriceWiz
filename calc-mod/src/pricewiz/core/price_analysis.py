def find_next_price_move(idx, t, erse_vec, omie):
    next_price_move = None
    next_price_type = None

    if t != "DINAMICO":
        order = {"V":1, "NV":2, "C":3, "P":4}
        current = erse_vec[idx]

        for i in range(idx+1, 192):
            if erse_vec[i] != current:
                if order[erse_vec[i]] > order[current]:
                    next_price_type = "increase"
                else:
                    next_price_type = "decrease"
                break
    else:
        current = omie[idx]

        for i in range(idx+1, 192):
            if omie[i] != current:
                if omie[i] > current:
                    next_price_type = "increase"
                else:
                    next_price_type = "decrease"
                break

    h = (i // 4) % 24
    m = (i % 4) * 15
    next_price_move = f"{h:02d}:{m:02d}"

    return next_price_move, next_price_type