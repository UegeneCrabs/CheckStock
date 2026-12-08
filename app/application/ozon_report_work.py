import asyncio
from collections.abc import AsyncIterator, Iterable
from time import monotonic

from app.config import settings
from app.core.constants import TIME
from app.core.request_profile import stage


async def report_items[T](items: Iterable[T]) -> AsyncIterator[T]:
    budget = settings.ozon_report_yield_ms / TIME.milliseconds_per_second
    if not budget:
        for item in items:
            yield item
        return
    deadline = monotonic() + budget
    for item in items:
        if monotonic() >= deadline:
            with stage("report.yield"):
                await asyncio.sleep(0)
            deadline = monotonic() + budget
        yield item
