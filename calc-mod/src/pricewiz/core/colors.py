def color_map(state, t):
    t = t.upper()

    # -------------------------
    # BI- cycles
    # -------------------------
    if t.endswith("BI"):
        if state == "V":
            return "green"
        if state == "NV":
            return "red"
        if state == "C":
            return "yellow"
        if state == "P":
            return "red"  # fallback (not really used in BI, but safe)

    # -------------------------
    # TRI- cycles
    # -------------------------
    if t.endswith("TRI"):
        if state == "V":
            return "green"
        if state == "C":
            return "yellow"
        if state == "P":
            return "red"
        if state == "NV":
            return "yellow"  # fallback if NV appears unexpectedly

    # -------------------------
    # Default fallback
    # -------------------------
    return "gray"