from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Literal

UNIT_ECONOMICS_PERIOD_DAYS = (7, 14, 30)
UNIT_ECONOMICS_MAX_PERIOD_DAYS = 366


@dataclass(frozen=True, slots=True)
class EconomicsPeriod:
    days: int
    start: date
    end: date
    mode: Literal["preset", "custom"]
    error: str | None = None


def parse_economics_period(
    last_complete_day: date,
    period_days: str | None,
    date_from: str | None,
    date_to: str | None,
    *,
    strict_dates: bool = False,
) -> EconomicsPeriod:
    try:
        requested_days = int(period_days or 7)
    except ValueError:
        requested_days = 7
    days = requested_days if requested_days in UNIT_ECONOMICS_PERIOD_DAYS else 7
    default = EconomicsPeriod(days, last_complete_day - timedelta(days=days - 1), last_complete_day, "preset")
    start_text, end_text = (date_from or "").strip(), (date_to or "").strip()
    custom = (date_from is not None or date_to is not None) if strict_dates else bool(start_text or end_text)
    if not custom:
        return default
    custom_fallback = replace(default, mode="custom")
    if not start_text or not end_text:
        return replace(custom_fallback, error="Укажите обе даты периода")
    try:
        start, end = date.fromisoformat(start_text), date.fromisoformat(end_text)
        if strict_dates and (start.isoformat(), end.isoformat()) != (start_text, end_text):
            raise ValueError
    except ValueError:
        return replace(custom_fallback, error="Некорректный формат дат периода")
    days = (end - start).days + 1
    if days < 1:
        return replace(custom_fallback, error="Дата начала периода не может быть позже даты окончания")
    if end > last_complete_day:
        return replace(custom_fallback, error="Период может заканчиваться не позднее вчерашнего дня")
    if days > UNIT_ECONOMICS_MAX_PERIOD_DAYS:
        return replace(
            custom_fallback, error=f"Период не может превышать {UNIT_ECONOMICS_MAX_PERIOD_DAYS} дней"
        )
    return EconomicsPeriod(days, start, end, "custom")
