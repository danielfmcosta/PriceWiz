import time
from pricewiz.core.engine import compute

UPDATE_INTERVAL = 60

_latest = None
_last_update = 0


def update():
    global _latest, _last_update
    _latest = compute()
    _last_update = time.time()


def should_update():
    return time.time() - _last_update > UPDATE_INTERVAL


def get():
    global _latest

    if _latest is None:
        update()

    return _latest