from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from itertools import batched

from app.application.ports import OzonMarginStore
from app.core.constants import OZON_LOGISTICS, TIME
from app.dto.ozon_logistics import LogisticsDimensions
from app.dto.ozon_margin import OzonMarginSyncResult


class OzonMarginService:
    def __init__(
        self,
        repository: OzonMarginStore,
        *,
        dimensions: Callable[[str, tuple[str, ...]], Awaitable[tuple[LogisticsDimensions, ...]]]
        | None = None,
    ):
        self.dimensions = dimensions
        self.repository = repository

    async def capture(self, store: str) -> OzonMarginSyncResult:
        now = datetime.now(UTC)
        dimensions: list[LogisticsDimensions] = []
        failure = None
        if self.dimensions:
            articles = await self.repository.missing_dimensions(store, now)
            for group in batched(articles, OZON_LOGISTICS.attributes_batch_size, strict=False):
                try:
                    dimensions.extend(await self.dimensions(store, group))
                except Exception as exc:
                    failure = exc
                    break
        observed = datetime.now(UTC)
        if observed.astimezone(TIME.moscow_timezone).date() != now.astimezone(TIME.moscow_timezone).date():
            raise ValueError("Margin acquisition crossed Moscow midnight")
        values = await self.repository.capture((store,), observed, dimensions=tuple(dimensions))
        await self.repository.save(values, datetime.now(UTC))
        if failure is not None:
            raise failure
        return OzonMarginSyncResult(products=len(values))
