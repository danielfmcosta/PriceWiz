def tariff_calc(tariff_type,tariff_period):
    if tariff_type == "Indexed":
        return "DINAMICO"
    if tariff_period == "Bi-hourly (daily cycle)":
        return "CICLO-DIARIO BI"
    if tariff_period == "Bi-hourly (weekly cycle)":
        return "CICLO-SEMANAL BI"
    if tariff_period == "Tri-hourly (daily cycle)":
        return "CICLO-DIARIO TRI"
    if tariff_period == "Tri-hourly (weekly cycle)":
        return "CICLO-SEMANAL TRI"
    if tariff_period == "Simple":
        return "SIMPLE"