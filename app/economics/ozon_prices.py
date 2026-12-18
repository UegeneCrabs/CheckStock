import asyncio
from collections import Counter
from datetime import UTC, datetime

from app.config import settings
from app.core.constants import OZON_PRICES, TIME, OzonPriceSource, OzonPriceState, OzonStockView
from app.core.logging_config import tagged_logger
from app.dto.ozon_commissions import FboCommissionObservation, FboCommissionValue
from app.dto.ozon_prices import (
    PriceChange,
    PriceIdentity,
    PriceObservation,
    PriceSyncResult,
    PriceValue,
    WebsiteEvidence,
)
from app.infrastructure.async_resources import AsyncResources
from app.infrastructure.ozon_economics_repository import OzonEconomicsRepository
from app.jobs import async_locks
from app.ozon import tokens
from app.ozon.async_prices import AsyncPricesClient
from app.ozon.price_normalizer import (
    fbo_commission_observation,
    seller_observation,
    website_observation,
    website_value,
)

logger = tagged_logger(__name__, "economics", "ozon", "ozon_prices")


async def website_observations(
    client: AsyncPricesClient, identities: tuple[PriceIdentity, ...]
) -> tuple[PriceObservation, ...]:
    if not identities:
        return ()
    actions = await client.action_ids()
    evidence: dict[int, list[WebsiteEvidence]] = {item.product_id: [] for item in identities}
    candidates = set(evidence)
    for source in (OzonPriceSource.PRODUCTS, OzonPriceSource.CANDIDATES):
        if not candidates:
            break
        for action_id in actions:
            async for page in client.action_pages(action_id, source):
                for product in page.products:
                    if product.id not in candidates or product.website_prices is None:
                        continue
                    for scheme in OZON_PRICES.website_schemes:
                        prices = product.website_prices.prices_by_schema.get(scheme.value.upper())
                        if prices is not None:
                            evidence[product.id].append(
                                WebsiteEvidence(
                                    product_id=product.id,
                                    action_id=action_id,
                                    source=source,
                                    received_at=page.received_at,
                                    prices=prices,
                                    scheme=scheme,
                                )
                            )
        if source == OzonPriceSource.PRODUCTS:
            checked = datetime.now(UTC)
            candidates = {
                product_id
                for product_id, items in evidence.items()
                if any(
                    website_value(
                        tuple(item for item in items if item.scheme == OZON_PRICES.website_schemes[0]),
                        field,
                        checked,
                    ).state
                    == OzonPriceState.MISSING
                    for field in OZON_PRICES.website_fields
                )
            }
    checked = datetime.now(UTC)
    return tuple(
        website_observation(identity, tuple(evidence[identity.product_id]), checked)
        for identity in identities
    )


async def sync_store(store: str, resources: AsyncResources) -> PriceSyncResult:
    async with async_locks.hold(OZON_PRICES.lock_prefix + store, resources.database):
        repository = resources.prices
        closed = await repository.close_days(store, datetime.now(UTC))
        closed_commissions = await resources.commissions.close_days(store, datetime.now(UTC))
        commission_count = 0
        catalog = await OzonEconomicsRepository(
            resources.database, article_daily_path=settings.ozon_advertising_daily_path
        ).catalog((store,), stock_view=OzonStockView.ALL, today=datetime.now(TIME.moscow_timezone).date())
        identities = {
            product.article: PriceIdentity(product_id=int(product.mp_product_id), offer_id=product.article)
            for product in catalog.products
            if product.mp_product_id and product.mp_product_id.isdecimal() and int(product.mp_product_id) > 0
        }
        if not identities:
            return PriceSyncResult(stores=1, closed_days=closed, closed_commission_days=closed_commissions)
        counts = Counter(item.product_id for item in await repository.catalog(store))
        ambiguous = frozenset(pid for pid, n in counts.items() if n > 1)
        working = frozenset(product.article for product in catalog.products if not product.stock_paused)
        site = tuple(
            item
            for offer, item in identities.items()
            if offer in working and item.product_id not in ambiguous
        )
        site_offers = frozenset(item.offer_id for item in site)
        client = AsyncPricesClient(resources.http, tokens.get_order_credentials(store))
        errors: list[str] = []
        seen: set[str] = set()
        try:
            async for page in client.seller_pages(tuple(identities)):
                observations: list[PriceObservation] = []
                for item in page.items:
                    if item.offer_id in seen:
                        raise ValueError("Ozon seller prices repeated offer_id")
                    seen.add(item.offer_id)
                    identity = identities.get(item.offer_id)
                    if identity is None or identity.product_id != item.product_id:
                        raise ValueError("Ozon returned seller prices outside the requested catalog")
                    observations.append(seller_observation(item, page.received_at))
                commissions = tuple(fbo_commission_observation(item, page.received_at) for item in page.items)
                await repository.save(
                    store, tuple(observations), site_offers=site_offers, commissions=commissions
                )
                commission_count += await resources.commissions.save(
                    store, tuple(item for item in commissions if item.offer_id in site_offers)
                )
            checked = datetime.now(UTC)
            absent = tuple(identity for identity in site if identity.offer_id not in seen)
            await repository.save(
                store,
                tuple(
                    PriceObservation(
                        **identity.model_dump(),
                        changes=tuple(
                            PriceChange(
                                field=field,
                                value=PriceValue(
                                    received_at=checked,
                                    attempted_at=checked,
                                    source=OzonPriceSource.SELLER,
                                ),
                            )
                            for field in OZON_PRICES.seller_fields
                        ),
                    )
                    for identity in absent
                ),
            )
            await resources.commissions.save(
                store,
                tuple(
                    FboCommissionObservation(
                        **identity.model_dump(),
                        value=FboCommissionValue(received_at=checked, attempted_at=checked),
                    )
                    for identity in absent
                ),
            )
        except Exception as error:
            logger.warning("ozon_prices_seller_failed store=%s error=%s", store, type(error).__name__)
            await repository.fail(store, site, OZON_PRICES.seller_fields, datetime.now(UTC))
            await resources.commissions.fail(store, site, datetime.now(UTC))
            errors.append("seller_prices_failed")
        try:
            website = await website_observations(client, tuple(identities.values()))
            await repository.save(store, website, site_offers=site_offers, ambiguous=ambiguous)
            for observation in website:
                for change in observation.changes:
                    if change.value.state == OzonPriceState.CONFLICT:
                        logger.warning(
                            "ozon_website_price_conflict store=%s product_id=%s offer_id=%s field=%s scheme=%s action_ids=%s",
                            store,
                            observation.product_id,
                            observation.offer_id,
                            change.field,
                            change.value.scheme,
                            change.value.action_ids,
                        )
            if any(
                change.value.state == OzonPriceState.CONFLICT for item in website for change in item.changes
            ):
                errors.append("website_prices_conflict")
        except Exception as error:
            logger.warning("ozon_prices_website_failed store=%s error=%s", store, type(error).__name__)
            await repository.fail(store, site, OZON_PRICES.website_fields, datetime.now(UTC))
            errors.append("website_prices_failed")
        closed += await repository.close_days(store, datetime.now(UTC))
        closed_commissions += await resources.commissions.close_days(store, datetime.now(UTC))
        logger.info(
            "ozon_prices_synced store=%s products=%s closed=%s errors=%s",
            store,
            len(identities),
            closed,
            errors,
        )
        return PriceSyncResult(
            stores=1,
            products=len(identities),
            closed_days=closed,
            fbo_commissions=commission_count,
            closed_commission_days=closed_commissions,
            error=f"{store}: {', '.join(errors)}" if errors else None,
        )


async def sync_all(stores: tuple[str, ...], *, resources: AsyncResources) -> PriceSyncResult:
    results: list[PriceSyncResult] = []

    async def run(store: str) -> None:
        try:
            results.append(await sync_store(store, resources))
        except Exception as error:
            logger.warning("ozon_prices_store_failed store=%s error=%s", store, type(error).__name__)
            results.append(PriceSyncResult(stores=1, error=f"{store}: {type(error).__name__}"))

    async with asyncio.TaskGroup() as group:
        for store in stores:
            if tokens.has_credentials(store):
                group.create_task(run(store))
    return PriceSyncResult(
        stores=sum(item.stores for item in results),
        products=sum(item.products for item in results),
        closed_days=sum(item.closed_days for item in results),
        fbo_commissions=sum(item.fbo_commissions for item in results),
        closed_commission_days=sum(item.closed_commission_days for item in results),
        error="; ".join(item.error for item in results if item.error) or None,
    )


async def close_days(resources: AsyncResources) -> PriceSyncResult:
    results: list[PriceSyncResult] = []

    async def close(store: str) -> None:
        try:
            async with async_locks.hold(OZON_PRICES.lock_prefix + store, resources.database):
                count = await resources.prices.close_days(store, datetime.now(UTC))
                commissions = await resources.commissions.close_days(store, datetime.now(UTC))
                results.append(
                    PriceSyncResult(stores=1, closed_days=count, closed_commission_days=commissions)
                )
        except Exception as error:
            results.append(PriceSyncResult(error=f"{store}: {type(error).__name__}"))

    pending = set(await resources.prices.pending_stores(datetime.now(UTC)))
    pending.update(await resources.commissions.pending_stores(datetime.now(UTC)))
    async with asyncio.TaskGroup() as group:
        for store in sorted(pending):
            group.create_task(close(store))
    return PriceSyncResult(
        stores=sum(item.stores for item in results),
        closed_days=sum(item.closed_days for item in results),
        closed_commission_days=sum(item.closed_commission_days for item in results),
        error="; ".join(item.error for item in results if item.error) or None,
    )
