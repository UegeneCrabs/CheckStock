import asyncio
import hashlib
from datetime import date, datetime, timedelta
from functools import partial
from pathlib import Path
from time import monotonic
from typing import Literal, overload
from uuid import UUID

import anyio

from app.application.json_representation import joined_thread
from app.config import settings
from app.core.constants import OZON_ADVERTISING, SCHEDULER, TIME, Marketplace
from app.core.export_journal import diagnostic
from app.core.logging_config import tagged_logger
from app.core.stores import STORES
from app.dto.ozon_economics import OzonProduct, OzonProducts, OzonProductsQuery, OzonReportRequest
from app.dto.ozon_product_list import OzonProductList, OzonProductListItem
from app.infrastructure.async_resources import AsyncResources
from app.infrastructure.ozon_economics_repository import OzonEconomicsRepository

logger = tagged_logger(__name__, "ozon", "products_cache")


def journal_product_issues(products: tuple[OzonProduct | OzonProductListItem, ...]) -> None:
    for product in products:
        if product.data_issues:
            diagnostic(
                "product_data_incomplete",
                marketplace=Marketplace.OZON,
                store=product.store_slug,
                article=product.article,
                detail=[issue.model_dump(exclude_none=True) for issue in product.data_issues],
            )


@overload
async def load_products(
    resources: AsyncResources,
    selection: OzonProductsQuery,
    *,
    custom: bool = False,
    list_only: Literal[False] = False,
    today: date | None = None,
) -> OzonProducts: ...


@overload
async def load_products(
    resources: AsyncResources,
    selection: OzonProductsQuery,
    *,
    custom: bool = False,
    list_only: Literal[True],
    today: date | None = None,
) -> OzonProductList: ...


async def load_products(
    resources: AsyncResources,
    selection: OzonProductsQuery,
    *,
    custom: bool = False,
    list_only: bool = False,
    today: date | None = None,
) -> OzonProducts | OzonProductList:
    today = today or (
        datetime.now(TIME.moscow_timezone).date() if custom else selection.period_to + timedelta(days=1)
    )
    last_complete_day = today - timedelta(days=1) if custom else selection.period_to
    repository = OzonEconomicsRepository(
        resources.database,
        article_daily_path=settings.ozon_advertising_daily_path,
        inbound=getattr(resources, "inbound", None),
    )
    report = (
        await repository.product_list(selection, last_complete_day, custom, today)
        if list_only
        else await repository.products(selection, last_complete_day, custom, today=today)
    )
    await joined_thread(partial(journal_product_issues, report.products))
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
