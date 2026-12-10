from datetime import datetime, timedelta

from app.core.constants import OZON_STORAGE, TIME


def next_run(now: datetime) -> datetime:
    local = now.astimezone(TIME.moscow_timezone)
    target = local.replace(hour=OZON_STORAGE.run_hour_msk, minute=0, second=0, microsecond=0)
    if target <= local:
        target += timedelta(days=1)
    return target


def delay(*, startup: bool = False) -> float:
    now = datetime.now(TIME.moscow_timezone)
    if startup and now.hour >= OZON_STORAGE.run_hour_msk:
        return 0
    return (next_run(now) - now).total_seconds()


def align(planned: datetime, now: datetime) -> datetime:
    local = planned.astimezone(TIME.moscow_timezone)
    if local <= now:
        return planned
    next_daily = next_run(now)
    if local > next_daily + timedelta(seconds=OZON_STORAGE.alignment_tolerance_seconds):
        local_now = now.astimezone(TIME.moscow_timezone)
        return local_now.replace(hour=OZON_STORAGE.run_hour_msk, minute=0, second=0, microsecond=0)
    return next_daily
