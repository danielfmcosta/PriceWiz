import datetime

def time_index():
    now = datetime.datetime.now()
    return now.hour * 4 + now.minute // 15


def day_type(date):
    wd = date.weekday()
    return "WEEKDAY" if wd < 5 else "SATURDAY" if wd == 5 else "SUNDAY"


def season(date):
    m = date.month
    return "SUMMER" if 4 <= m <= 9 else "WINTER"


def tariff_type():
    # Example logic (replace with real user config later)
    # Could come from config file, LMDB, or GUI input

    #return "SIMPLE"
    #return "CICLO-SEMANAL BI"
    return "CICLO-SEMANAL TRI"
    #return "DINAMICO"