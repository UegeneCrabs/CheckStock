import asyncio
import hashlib
from datetime import datetime, timedelta
from functools import partial
from pathlib import Path
from time import monotonic
from uuid import UUID

import anyio
from fastapi.concurrency import run_in_threadpool

from app.config import settings
from app.core.constants import OZON_ADVERTISING, SCHEDULER, TIME, Marketplace
from app.core.export_journal import diagnostic
from app.core.logging_config import tagged_logger
from app.core.stores import STORES
from app.dto.ozon_economics import OzonProduct, OzonProducts, OzonProductsQuery, OzonReportRequest
from app.infrastructure.async_resources import AsyncResources
from app.infrastructure.ozon_economics_repository import OzonEconomicsRepository

logger = tagged_logger(__name__, "ozon", "products_cache")


def journal_product_issues(products: tuple[OzonProduct, ...]) -> None:
    for product in products:
        if product.data_issues:
            diagnostic(
                "product_data_incomplete",
                marketplace=Marketplace.OZON,
                store=product.store_slug,
                article=product.article,
                detail=[issue.model_dump(exclude_none=True) for issue in product.data_issues],
            )


async def load_products(
    resources: AsyncResources, selection: OzonProductsQuery, *, custom: bool = False
) -> OzonProducts:
    last_complete_day = (
        datetime.now(TIME.moscow_timezone).date() - timedelta(days=1) if custom else selection.period_to
    )
    repository = OzonEconomicsRepository(
        resources.database, article_daily_path=settings.ozon_advertising_daily_path
    )
    report = await repository.products(selection, last_complete_day, custom)
    await run_in_threadpool(journal_product_issues, report.products)
    return report


async def watch_advertising_imports(resources: AsyncResources, marker: Path) -> None:
    applied: UUID | None = None
    initialized = False
    path = anyio.Path(marker)
    load = partial(load_products, resources)
    while True:
        try:
            try:
                generation = UUID((await path.read_text()).strip())
            except FileNotFoundError:
                generation = None
            if not initialized or (generation is not None and generation != applied):
                started = monotonic()
                entry = await resources.ozon_products_cache.refresh(
                    OzonReportRequest().query(tuple(STORES)), load
                )
                applied = generation
                initialized = True
                logger.info(
                    "ozon_products_cache_published import_id=%s duration_ms=%d gzip_sha256=%s",
                    generation,
                    round((monotonic() - started) * TIME.milliseconds_per_second),
                    hashlib.sha256(entry.gzip_body).hexdigest(),
                )
            await asyncio.sleep(OZON_ADVERTISING.cache_signal_poll_seconds)
        except Exception:
            logger.exception("ozon_products_cache_publish_failed")
            await asyncio.sleep(SCHEDULER.error_retry_seconds)
