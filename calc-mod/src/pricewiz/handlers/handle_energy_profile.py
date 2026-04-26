from pricewiz.core.engine import compute 

def handle_energy_profile(data: dict):
    pv_capacity = float(data.get("pv_capacity", 0))
    pv_efficiency = float(data.get("pv_efficiency", 0))
    tariff_type = data.get("tariff_type",{})
    tariff_period = data.get("tariff_period",{})
    company = data.get("company")

    result = compute(pv_capacity, pv_efficiency,tariff_type, tariff_period, company)
    return result