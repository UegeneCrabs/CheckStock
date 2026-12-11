import argparse
import asyncio
from datetime import date, datetime, timedelta
from functools import partial

from app.application.ozon_analytics import OzonAnalyticsAccountStore, OzonAnalyticsService
from app.application.ozon_limits import account_digest
from app.core.constants import TIME, OzonAnalyticsReason
from app.dto.orders import OzonCredentials
from app.dto.ozon_analytics import OzonAnalyticsApiResponse
from app.infrastructure.async_resources import AsyncResources
from app.infrastructure.ozon_analytics_repository import OzonAnalyticsRepository
from app.ozon import tokens
from app.ozon.async_analytics import AsyncOzonAnalyticsClient


async def backfill(store: str, days: tuple[date, ...], resources: AsyncResources) -> bool:
    client_id, key = tokens.get_credentials(store)
    client = AsyncOzonAnalyticsClient(
        resources.http,
        OzonCredentials(client_id=client_id, api_key=key),
        posting_articles=partial(resources.catalog.ozon_posting_articles, store),
    )
    repository = OzonAnalyticsRepository(resources.database)
    catalog = await resources.catalog.get_ozon_articles(store)
    restored = 0
    for run in await repository.runs(store):
        if (
            run.source_day in days
            and run.raw_payload
            and not run.offset
            and run.reason == OzonAnalyticsReason.MAPPING_CONFLICT
        ):
            response = OzonAnalyticsApiResponse.model_validate_json(run.raw_payload)
            page = await client.map_funnel(response, catalog)
            restored += int(await repository.restore_funnel_page(run, page))
    remapped = await repository.remap_posting_skus(store, days[-1], days[0])
    covered = await repository.extended_funnel_days(store, days[-1], days[0])
    missing = tuple(day for day in days if day not in covered)
    attempts = 0
    if missing:
        if not await client.has_extended_analytics():
            print(
                f"{store}: subscription_required; restored={restored} days={len(covered)}/{len(days)}",
                flush=True,
            )
            return False
        result = await OzonAnalyticsService(repository).sync_funnel_account(
            account_digest(client_id),
            (OzonAnalyticsAccountStore(store=store, client=client, catalog=catalog),),
            requested_days=missing,
            extended_backfill=True,
        )
        attempts = result.attempts
        covered = await repository.extended_funnel_days(store, days[-1], days[0])
    print(
        f"{store}: restored={restored} remapped_rows={remapped} requests={attempts} days={len(covered)}/{len(days)}",
        flush=True,
    )
    return len(covered) == len(days)


async def main() -> int:
    parser = argparse.ArgumentParser(description="Дозагрузить дневную воронку по исходным отчётам Ozon")
    parser.add_argument("--store", required=True, action="append")
    parser.add_argument("--date-from", required=True, type=date.fromisoformat)
    parser.add_argument("--date-to", required=True, type=date.fromisoformat)
    args = parser.parse_args()
    if not args.date_from <= args.date_to < datetime.now(TIME.moscow_timezone).date():
        parser.error("Нужен период завершённых дней")
    days = tuple(args.date_to - timedelta(days=i) for i in range((args.date_to - args.date_from).days + 1))
    async with AsyncResources() as resources:
        results = await asyncio.gather(
            *(backfill(store, days, resources) for store in dict.fromkeys(args.store)), return_exceptions=True
        )
    for store, result in zip(dict.fromkeys(args.store), results, strict=True):
        if isinstance(result, BaseException):
            print(f"{store}: {type(result).__name__}", flush=True)
    return 0 if all(value is True for value in results) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
