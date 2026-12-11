from calendar import MONDAY
from datetime import datetime, timedelta

from app.core.constants import OZON_STORAGE, TIME


def _monday(now: datetime) -> datetime:
    local = now.astimezone(TIME.moscow_timezone)
    monday = local - timedelta(days=local.weekday() - MONDAY)
    return monday.replace(hour=OZON_STORAGE.run_hour_msk, minute=0, second=0, microsecond=0)


def next_run(now: datetime) -> datetime:
    target = _monday(now)
    return target if target > now else target + timedelta(weeks=1)


def delay(*, startup: bool = False) -> float:
    now = datetime.now(TIME.moscow_timezone)
    if startup and now.weekday() == MONDAY and now >= _monday(now):
        return 0
    return (next_run(now) - now).total_seconds()


def align(planned: datetime, now: datetime) -> datetime:
    tolerance = timedelta(seconds=OZON_STORAGE.alignment_tolerance_seconds)
    slot = _monday(planned + tolerance)
    if abs(planned - slot) <= tolerance:
        return slot
    local = now.astimezone(TIME.moscow_timezone)
    if planned <= now and local.weekday() == MONDAY and now >= _monday(now):
        return _monday(now)
    return next_run(now)
