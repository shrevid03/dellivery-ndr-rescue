"""One source of time, in IST, so tests can freeze it."""
import time as _time
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
_frozen: datetime | None = None


def now() -> datetime:
    return _frozen or datetime.now(IST)


def ts() -> float:
    return _frozen.timestamp() if _frozen else _time.time()


def freeze(value: datetime | None) -> None:
    global _frozen
    _frozen = value
