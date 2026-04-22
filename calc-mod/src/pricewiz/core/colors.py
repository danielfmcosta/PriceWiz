def color_map_static(state, t):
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
    # SIMPLE
    # -------------------------

    if t == "SIMPLE":
        return "blue" #Maybe change latter
    
    # -------------------------
    # Default fallback
    # -------------------------
    return "gray"

def color_map_dinamic(omie,min,max):
    gap=max-min
    if omie <= (min + gap / 3):
        return "green"
    if omie <= (min + gap * 2 / 3):
        return "yellow"
    return "red"


    
