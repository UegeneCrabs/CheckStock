import asyncio
from collections.abc import Callable, Iterable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from time import sleep

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool

from app import db
from app.access import auth
from app.config import settings
from app.container import ApplicationContainer
from app.core.constants import EPHEMERIDES_STOCK_SCHEDULE, JOBS, SCHEDULER
from app.core.domain import MOSCOW_TIMEZONE
from app.core.logging_config import tagged_logger
from app.dto.identity import ExpiredSessionsCommand
from app.dto.system import SyncFailure, SyncGroupReport, TokenRefreshResult
from app.dto.wb_hourly_prices import WbHourlyCollection
from app.economics.sources import ozon as ozon_source_sync
from app.economics.sources import purchase_prices as unit_source_sync
from app.economics.wb import advertising as advertising_sync
from app.economics.wb import calculations as unit_economics_1c
from app.economics.wb import history as unit_margin_history
from app.economics.wb import reference_data as unit_reference_sync
from app.economics.wb import standard_sync
from app.exports import ftp as ftp_export
from app.exports import ftp_schedule as ftp_export_schedule
from app.exports import project_sheet as stock_sheet_export
from app.infrastructure.async_resources import AsyncResources
from app.jobs import (
    database_backup,
    google_stock_test,
    google_weeks,
    inbound_schedule,
    ozon,
    ozon_price_recovery,
    wb_ephemerides,
    wb_transit,
    yandex_analytics,
)
from app.jobs import locks as sync_locks
from app.jobs import settings as sync_settings
from app.jobs.scheduling import BackgroundJob, ScheduledJob
from app.ozon import catalog as ozon_catalog
from app.ozon import sync as ozon_sync
from app.stock import history as stock_history
from app.stock import inbound_supplies, supply_arrivals
from app.wb import catalog as wb_catalog
from app.wb import funnel_orders as wb_funnel_orders
from app.wb import sync as wb_sync
from app.wb import token_watch
from app.wb.hourly_prices import WbHourlyPriceService
from app.yandex import catalog as ya_catalog
from app.yandex import categories as ya_categories
from app.yandex import category_commissions as ya_category_commissions
from app.yandex import economics_sync as ya_economics_sync
from app.yandex import product_novelty as ya_product_novelty
from app.yandex import sync as ya_sync
from app.yandex import unit_economics_sync as ya_unit_sync

logger = tagged_logger(__name__, "jobs", "background")

SyncTarget = tuple[str, Callable[[], object]]


def _seconds_until_next_run(hour: int) -> float:
    now = datetime.now()
    target = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


def _seconds_until_next_moscow_run(hour: int, minute: int = 0) -> float:
    now = datetime.now(MOSCOW_TIMEZONE)
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


def _run_sync_group(group: str, targets: Iterable[SyncTarget]) -> SyncGroupReport:
    succeeded: list[str] = []
    failed: list[SyncFailure] = []
    for target, sync in targets:
        try:
            sync()
        except Exception as error:
            logger.exception(
                "sync_target_failed group=%s target=%s error_type=%s",
                group,
                target,
                type(error).__name__,
            )
            failed.append(
                SyncFailure(
                    target=target,
                    error_type=type(error).__name__,
                    message=str(error).strip(),
                )
            )
        else:
            succeeded.append(target)
    return SyncGroupReport(group=group, succeeded=tuple(succeeded), failed=tuple(failed))


def _sync_catalogs() -> SyncGroupReport:
    return _run_sync_group(
        "catalogs",
        (
            ("WB", wb_catalog.sync_all),
            ("OZON", ozon_catalog.sync_all),
            ("YANDEX MARKET", ya_catalog.sync_all),
        ),
    )


def _sync_stocks() -> SyncGroupReport:
    return _run_sync_group(
        "stocks",
        (
            ("WB", wb_sync.sync_all),
            ("OZON", ozon_sync.sync_all),
            ("YANDEX MARKET", ya_sync.sync_all),
        ),
    )


def _sync_catalogs_configured() -> SyncGroupReport:
    return _run_sync_group(
        "catalogs",
        (
            (
                "WB",
                lambda: wb_catalog.sync_all(sync_settings.enabled_stores("catalog_sync", "WB")),
            ),
            (
                "OZON",
                lambda: ozon_catalog.sync_all(sync_settings.enabled_stores("catalog_sync", "OZON")),
            ),
            (
                "YANDEX MARKET",
                lambda: ya_catalog.sync_all(sync_settings.enabled_stores("catalog_sync", "YANDEX MARKET")),
            ),
        ),
    )


def _sync_stocks_configured() -> SyncGroupReport:
    return _run_sync_group(
        "stocks",
        (
            ("WB", lambda: wb_sync.sync_all(sync_settings.enabled_stores("stock_sync", "WB"))),
            (
                "OZON",
                lambda: ozon_sync.sync_all(sync_settings.enabled_stores("stock_sync", "OZON")),
            ),
            (
                "YANDEX MARKET",
                lambda: ya_sync.sync_all(sync_settings.enabled_stores("stock_sync", "YANDEX MARKET")),
            ),
        ),
    )


def _sync_wb_advertising() -> SyncGroupReport:
    return _run_sync_group(
        "wb_advertising",
        (("WB advertising", advertising_sync.sync_all),),
    )


def _sync_wb_advertising_configured() -> SyncGroupReport:
    stores = sync_settings.enabled_stores("wb_advertising_sync")
    return _run_sync_group(
        "wb_advertising",
        (("WB advertising", lambda: advertising_sync.sync_stores(stores)),),
    )


def _refresh_token_info(store_slugs: tuple[str, ...] | None = None) -> TokenRefreshResult:
    last_check = db.get_last_token_check()
    if not token_watch.should_refresh(last_check):
        return TokenRefreshResult(refreshed=False)
    if store_slugs is None:
        token_watch.refresh_token_info()
    else:
        token_watch.refresh_token_info(store_slugs)
    return TokenRefreshResult(refreshed=True)


def _refresh_token_info_configured() -> TokenRefreshResult:
    return _refresh_token_info(sync_settings.enabled_stores("wb_token_check"))


def _sync_funnel_configured(name: str, callback: Callable) -> object:
    return callback(sync_settings.enabled_stores(name))


def _sync_prices_due_configured() -> dict[str, dict]:
    return unit_economics_1c.sync_prices_due(sync_settings.enabled_stores("unit_economics_1c_sync"))


def _sync_wallet_prices_configured() -> dict[str, dict]:
    return unit_economics_1c.sync_wallet_prices(sync_settings.enabled_stores("unit_economics_1c_wallet_sync"))


def _save_daily_margin_configured() -> dict:
    return unit_margin_history.save_daily_margin_snapshots(
        store_slugs=sync_settings.enabled_stores("unit_economics_1c_daily_margin_snapshot_00_msk")
    )


def _sync_stock_history_configured() -> dict:
    name = "marketplace_stock_sync_and_history_23_msk"
    return stock_history.sync_marketplaces_and_save_daily_history(
        target_stores={
            marketplace: sync_settings.enabled_stores(name, marketplace)
            for marketplace in ("WB", "OZON", "YANDEX MARKET")
        }
    )


def _run_stock_sheet_export_configured() -> dict:
    return stock_sheet_export.run_due()


def _job_enabled(name: str) -> bool:
    return sync_settings.has_enabled_targets(name)


def _daily_delay(hour: int) -> Callable[[], float]:
    return lambda: _seconds_until_next_run(hour)


def _moscow_daily_delay(hour: int, minute: int = 0) -> Callable[[], float]:
    return lambda: _seconds_until_next_moscow_run(hour, minute)


def _fixed_delay(seconds: int) -> Callable[[], float]:
    return lambda: seconds


def _funnel_jobs() -> tuple[BackgroundJob, ...]:
    return (
        BackgroundJob(
            "wb_funnel_previous_day_close_00_msk",
            wb_funnel_orders.sync_previous_day_all,
            _moscow_daily_delay(0),
            startup_delay_seconds=_seconds_until_next_moscow_run(0),
            is_enabled=lambda: _job_enabled("wb_funnel_previous_day_close_00_msk"),
            run_callback=lambda: _sync_funnel_configured(
                "wb_funnel_previous_day_close_00_msk",
                wb_funnel_orders.sync_previous_day_all,
            ),
        ),
        BackgroundJob(
            "wb_funnel_weekly_metrics_sync",
            wb_funnel_orders.sync_weekly_metrics_all,
            _fixed_delay(wb_funnel_orders.BUYOUT_SYNC_INTERVAL_SECONDS),
            interval_from_start=True,
            is_enabled=lambda: _job_enabled("wb_funnel_weekly_metrics_sync"),
            run_callback=lambda: _sync_funnel_configured(
                "wb_funnel_weekly_metrics_sync",
                wb_funnel_orders.sync_weekly_metrics_all,
            ),
        ),
        BackgroundJob(
            "wb_funnel_orders_sync",
            wb_funnel_orders.sync_all,
            _fixed_delay(settings.wb_funnel_orders_sync_interval_seconds),
            startup_delay_seconds=5,
            interval_from_start=True,
            is_enabled=lambda: _job_enabled("wb_funnel_orders_sync"),
            run_callback=lambda: _sync_funnel_configured(
                "wb_funnel_orders_sync",
                wb_funnel_orders.sync_all,
            ),
        ),
    )


def _unit_economics_1c_price_jobs() -> tuple[BackgroundJob, ...]:
    return (
        BackgroundJob(
            "unit_economics_1c_sync",
            unit_economics_1c.sync_prices_due,
            _fixed_delay(settings.unit_economics_1c_price_sync_interval_seconds),
            startup_delay_seconds=settings.unit_economics_1c_price_sync_startup_delay_seconds,
            is_enabled=lambda: _job_enabled("unit_economics_1c_sync"),
            run_callback=_sync_prices_due_configured,
        ),
        BackgroundJob(
            "unit_economics_1c_wallet_sync",
            unit_economics_1c.sync_wallet_prices,
            _fixed_delay(settings.unit_economics_1c_wallet_sync_interval_seconds),
            startup_delay_seconds=(settings.unit_economics_1c_price_sync_startup_delay_seconds + 30),
            is_enabled=lambda: _job_enabled("unit_economics_1c_wallet_sync"),
            run_callback=_sync_wallet_prices_configured,
        ),
    )


def _wb_hourly_job_report(result: WbHourlyCollection) -> dict[str, dict]:
    """The existing job tracker reads nested dictionaries to identify failures."""
    reports: dict[str, dict] = {}
    for report in result.reports:
        value: dict = {"ok": report.ok, "rows": report.rows}
        if report.catalog_products is not None:
            value["catalog_products"] = report.catalog_products
        if report.missing_prices is not None:
            value["missing_prices"] = report.missing_prices
            value["failed_nm_ids"] = list(report.failed_nm_ids)
            value["errors"] = list(report.errors)
        if report.error is not None:
            value["error"] = report.error
        reports[report.store_slug] = value
    return reports


def _wb_hourly_price_job(service: WbHourlyPriceService) -> BackgroundJob:
    return BackgroundJob(
        "wb_hourly_prices_sync",
        lambda: _wb_hourly_job_report(service.collect(sync_settings.enabled_stores("wb_hourly_prices_sync"))),
        _fixed_delay(settings.wb_hourly_prices_interval_seconds),
        startup_delay_seconds=60,
        is_enabled=lambda: _job_enabled("wb_hourly_prices_sync"),
    )


def _wb_daily_price_close_job() -> BackgroundJob:
    name = "wb_daily_prices_close_00_msk"
    return BackgroundJob(
        name,
        ApplicationContainer().wb_daily_price_closer.close,
        _moscow_daily_delay(0, 5),
        startup_delay_seconds=_seconds_until_next_moscow_run(0, 5),
        is_enabled=lambda: _job_enabled(name),
    )


def _delete_expired_sessions() -> None:
    ApplicationContainer().identity.delete_expired_sessions(ExpiredSessionsCommand(now=datetime.now(UTC)))


def _session_cleanup_job() -> BackgroundJob:
    name = JOBS.session_cleanup.name
    hour = SCHEDULER.session_cleanup_hour_msk
    return BackgroundJob(
        name,
        _delete_expired_sessions,
        _moscow_daily_delay(hour),
        startup_delay_seconds=_seconds_until_next_moscow_run(hour),
        is_enabled=lambda: _job_enabled(name),
    )


def _wb_stock_history_jobs(catalog_ready: asyncio.Event) -> tuple[BackgroundJob, ...]:
    return (
        BackgroundJob(
            # Preserve the stored job ID and enabled targets when changing its schedule.
            "marketplace_stock_sync_and_history_23_msk",
            stock_history.sync_marketplaces_and_save_daily_history,
            _moscow_daily_delay(23, 59),
            startup_delay_seconds=_seconds_until_next_moscow_run(23, 59),
            ready_event=catalog_ready,
            is_enabled=lambda: _job_enabled("marketplace_stock_sync_and_history_23_msk"),
            run_callback=_sync_stock_history_configured,
        ),
        BackgroundJob(
            "fulfillment_stock_history_00_msk",
            stock_history.save_previous_day_fulfillment_history,
            _moscow_daily_delay(0),
            startup_delay_seconds=_seconds_until_next_moscow_run(0),
            ready_event=catalog_ready,
            is_enabled=lambda: _job_enabled("fulfillment_stock_history_00_msk"),
        ),
    )


def _ftp_export_jobs() -> tuple[BackgroundJob, ...]:
    jobs = []
    for job_name, platform in ftp_export.JOB_PLATFORMS.items():
        jobs.append(
            BackgroundJob(
                job_name,
                lambda current_platform=platform: ftp_export.run_platform(current_platform),
                lambda current_job=job_name: ftp_export_schedule.next_delay_seconds(current_job),
                startup_delay_seconds=ftp_export_schedule.startup_delay_seconds(),
                is_enabled=lambda current_job=job_name: (
                    _job_enabled(current_job) and ftp_export_schedule.should_attempt(current_job)
                ),
                next_delay_after_success=lambda current_job=job_name: ftp_export_schedule.next_delay_seconds(
                    current_job, succeeded=True
                ),
            )
        )
    return tuple(jobs)


def _yandex_unit_economics_jobs() -> tuple[BackgroundJob, ...]:
    return tuple(
        BackgroundJob(
            name,
            lambda current_source=source: ya_unit_sync.sync_all(current_source),
            _fixed_delay(ya_unit_sync.SYNC_INTERVAL_SECONDS[source]),
            startup_delay_seconds=startup_delay,
            interval_from_start=source != "advertising",
            is_enabled=lambda current_name=name: _job_enabled(current_name),
            run_callback=lambda current_name=name, current_source=source: ya_unit_sync.sync_all(
                current_source, sync_settings.enabled_stores(current_name, "YANDEX MARKET")
            ),
        )
        for name, source, startup_delay in (
            ("yandex_orders_sync", "orders", 5),
            ("yandex_reputation_sync", "reputation", 120),
            ("yandex_advertising_sync", "advertising", settings.wb_advertising_sync_startup_delay_seconds),
            ("yandex_buyout_sync", "buyout", 0),
        )
    )


def _jobs(catalog_ready: asyncio.Event) -> tuple[ScheduledJob, ...]:
    return (
        BackgroundJob(
            standard_sync.JOB,
            standard_sync.sync_job_payload,
            _fixed_delay(settings.wb_standard_costs.interval_seconds),
            startup_delay_seconds=settings.wb_standard_costs.startup_delay_seconds,
            is_enabled=lambda: _job_enabled(standard_sync.JOB),
            retry_delays=(
                settings.wb_standard_costs.retry_first_seconds,
                settings.wb_standard_costs.retry_second_seconds,
            ),
        ),
        BackgroundJob(
            wb_transit.JOB,
            wb_transit.sync_all,
            _fixed_delay(4 * 60 * 60),
            startup_delay_seconds=180,
            ready_event=catalog_ready,
            is_enabled=lambda: settings.background_sync_enabled and _job_enabled(wb_transit.JOB),
        ),
        BackgroundJob(
            wb_ephemerides.JOB,
            wb_ephemerides.snapshot,
            wb_ephemerides.delay,
            startup_delay_seconds=wb_ephemerides.delay(startup=True),
            ready_event=catalog_ready,
            retry_delays=EPHEMERIDES_STOCK_SCHEDULE.retry_delays,
            is_enabled=lambda: settings.background_sync_enabled and _job_enabled(wb_ephemerides.JOB),
        ),
        *google_weeks.jobs(),
        BackgroundJob(
            JOBS.yandex_analytics_funnel.name,
            lambda: yandex_analytics.sync("funnel"),
            _fixed_delay(settings.yandex_analytics_funnel_interval_seconds),
            startup_delay_seconds=settings.yandex_analytics_startup_delay_seconds,
            ready_event=catalog_ready,
            is_enabled=lambda: (
                settings.background_sync_enabled and _job_enabled(JOBS.yandex_analytics_funnel.name)
            ),
        ),
        BackgroundJob(
            JOBS.yandex_customer_transit.name,
            lambda: yandex_analytics.sync("transit"),
            _fixed_delay(settings.yandex_analytics_transit_interval_seconds),
            startup_delay_seconds=settings.yandex_analytics_startup_delay_seconds,
            ready_event=catalog_ready,
            is_enabled=lambda: (
                settings.background_sync_enabled and _job_enabled(JOBS.yandex_customer_transit.name)
            ),
        ),
        BackgroundJob(
            JOBS.yandex_ephemerides_stock.name,
            yandex_analytics.snapshot,
            yandex_analytics.delay,
            startup_delay_seconds=yandex_analytics.delay(startup=True),
            ready_event=catalog_ready,
            retry_delays=EPHEMERIDES_STOCK_SCHEDULE.retry_delays,
            is_enabled=lambda: (
                settings.background_sync_enabled and _job_enabled(JOBS.yandex_ephemerides_stock.name)
            ),
        ),
        BackgroundJob(
            "catalog_sync",
            _sync_catalogs,
            _daily_delay(settings.catalog_sync_hour),
            on_attempt=catalog_ready.set,
            is_enabled=lambda: _job_enabled("catalog_sync"),
            run_callback=_sync_catalogs_configured,
        ),
        BackgroundJob(
            "stock_sync",
            _sync_stocks,
            _fixed_delay(settings.auto_sync_interval_seconds),
            ready_event=catalog_ready,
            is_enabled=lambda: _job_enabled("stock_sync"),
            run_callback=_sync_stocks_configured,
        ),
        *_wb_stock_history_jobs(catalog_ready),
        BackgroundJob(
            supply_arrivals.JOB_NAME,
            supply_arrivals.sync,
            _fixed_delay(settings.supply_arrivals_sync_interval_seconds),
            startup_delay_seconds=20,
            is_enabled=lambda: _job_enabled(supply_arrivals.JOB_NAME),
        ),
        BackgroundJob(
            inbound_supplies.JOB_NAME,
            inbound_supplies.sync_all,
            inbound_schedule.delay,
            align_scheduled_run=inbound_schedule.align,
            is_enabled=lambda: _job_enabled(inbound_supplies.JOB_NAME),
        ),
        BackgroundJob(
            "wb_token_check",
            _refresh_token_info,
            _fixed_delay(settings.token_check_interval_seconds),
            is_enabled=lambda: _job_enabled("wb_token_check"),
            run_callback=_refresh_token_info_configured,
        ),
        BackgroundJob(
            "wb_advertising_sync",
            _sync_wb_advertising,
            _fixed_delay(settings.wb_advertising_sync_interval_seconds),
            startup_delay_seconds=settings.wb_advertising_sync_startup_delay_seconds,
            is_enabled=lambda: _job_enabled("wb_advertising_sync"),
            run_callback=_sync_wb_advertising_configured,
        ),
        *_funnel_jobs(),
        *_yandex_unit_economics_jobs(),
        *ozon.jobs(catalog_ready),
        BackgroundJob(
            ya_category_commissions.JOB,
            ya_category_commissions.sync_all,
            ya_categories.next_delay,
            startup_delay_seconds=60,
            is_enabled=lambda: _job_enabled(ya_category_commissions.JOB),
            run_callback=lambda: ya_category_commissions.sync_all(
                sync_settings.enabled_stores(ya_category_commissions.JOB, "YANDEX MARKET")
            ),
        ),
        BackgroundJob(
            ya_economics_sync.JOB,
            lambda: ya_economics_sync.sync_all().model_dump(exclude_unset=True),
            _fixed_delay(60 * 60),
            startup_delay_seconds=240,
            is_enabled=lambda: _job_enabled(ya_economics_sync.JOB),
            run_callback=lambda: ya_economics_sync.sync_all(
                sync_settings.enabled_stores(ya_economics_sync.JOB, "YANDEX MARKET")
            ).model_dump(exclude_unset=True),
        ),
        BackgroundJob(
            "yandex_orders_previous_day_close_00_msk",
            ya_unit_sync.sync_previous_day_all,
            _moscow_daily_delay(0),
            startup_delay_seconds=_seconds_until_next_moscow_run(0),
            is_enabled=lambda: _job_enabled("yandex_orders_previous_day_close_00_msk"),
            run_callback=lambda: ya_unit_sync.sync_previous_day_all(
                sync_settings.enabled_stores("yandex_orders_previous_day_close_00_msk", "YANDEX MARKET")
            ),
        ),
        BackgroundJob(
            "yandex_product_novelty_sync",
            ya_product_novelty.sync_all,
            _fixed_delay(ya_product_novelty.SYNC_INTERVAL_SECONDS),
            startup_delay_seconds=180,
            interval_from_start=True,
            is_enabled=lambda: _job_enabled("yandex_product_novelty_sync"),
            run_callback=lambda: ya_product_novelty.sync_all(
                sync_settings.enabled_stores("yandex_product_novelty_sync", "YANDEX MARKET")
            ),
        ),
        BackgroundJob(
            "unit_economics_1c_daily_margin_snapshot_00_msk",
            unit_margin_history.save_daily_margin_snapshots,
            _fixed_delay(30 * 60),
            startup_delay_seconds=180,
            ready_event=catalog_ready,
            is_enabled=lambda: _job_enabled("unit_economics_1c_daily_margin_snapshot_00_msk"),
            run_callback=_save_daily_margin_configured,
        ),
        BackgroundJob(
            "stock_sheet_export",
            stock_sheet_export.run_due,
            _fixed_delay(60),
            ready_event=catalog_ready,
            is_enabled=lambda: _job_enabled("stock_sheet_export"),
            run_callback=_run_stock_sheet_export_configured,
        ),
        BackgroundJob(
            "unit_economics_1c_source_sync",
            lambda: unit_source_sync.sync_all_marketplaces(include_ozon=False),
            _moscow_daily_delay(settings.unit_economics_1c_source_sync_hour),
            ready_event=catalog_ready,
            is_enabled=lambda: _job_enabled("unit_economics_1c_source_sync"),
        ),
        BackgroundJob(
            "ozon_unit_economics_1c_source_sync",
            ozon_source_sync.sync_all,
            _moscow_daily_delay(settings.unit_economics_1c_source_sync_hour),
            ready_event=catalog_ready,
            is_enabled=lambda: _job_enabled("ozon_unit_economics_1c_source_sync"),
        ),
        BackgroundJob(
            "unit_economics_1c_reference_sync",
            unit_reference_sync.sync_due,
            _fixed_delay(24 * 60 * 60),
            startup_delay_seconds=30,
            ready_event=catalog_ready,
            is_enabled=lambda: _job_enabled("unit_economics_1c_reference_sync"),
        ),
        *_ftp_export_jobs(),
    )


def _initialize_application() -> None:
    while True:
        try:
            handle = sync_locks.acquire("application_initialization")
            break
        except sync_locks.SyncJobBusyError:
            sleep(1)
    try:
        db.init_db()
        db.seed_defaults()
        stock_sheet_export.ensure_defaults()
        auth.seed_initial_user()
    finally:
        handle.close()


def _yandex_price_jobs() -> tuple[BackgroundJob, ...]:
    from app.jobs.manual import _storefront_now
    from app.yandex.storefront_schedule import next_run_at

    def next_hour_delay() -> float:
        now = datetime.now(MOSCOW_TIMEZONE)
        return (next_run_at(now) - now).total_seconds()

    def align_hourly_run(planned: datetime, now: datetime) -> datetime:
        nearest = next_run_at(now)
        if planned <= now:
            return planned
        from app.repositories import yandex_storefront

        if pause := yandex_storefront.cooldown(now):
            deadline = datetime.fromisoformat(pause["retry_after"])
            return next_run_at(deadline - timedelta(microseconds=1))
        return nearest

    return (
        BackgroundJob(
            JOBS.yandex_storefront_prices.name,
            _storefront_now,
            next_hour_delay,
            startup_delay_seconds=next_hour_delay(),
            align_scheduled_run=align_hourly_run,
            is_enabled=lambda: _job_enabled(JOBS.yandex_storefront_prices.name),
        ),
        BackgroundJob(
            JOBS.yandex_daily_prices.name,
            ApplicationContainer().yandex_daily_price_closer.close,
            _moscow_daily_delay(0, 5),
            is_enabled=lambda: _job_enabled(JOBS.yandex_daily_prices.name),
        ),
    )


def scheduled_jobs(catalog_ready: asyncio.Event) -> tuple[ScheduledJob, ...]:
    jobs = _jobs(catalog_ready) if settings.background_sync_enabled else ()
    jobs += _yandex_price_jobs()
    jobs += (database_backup.job(), _session_cleanup_job(), ozon_price_recovery.job())
    if settings.google_stock_test_enabled:
        jobs += (google_stock_test.job(),)
    if not settings.background_sync_enabled and settings.funnel_orders_sync_enabled:
        jobs += _funnel_jobs()
    if settings.unit_economics_1c_price_sync_enabled:
        jobs += _unit_economics_1c_price_jobs()
    if settings.wb_hourly_prices_enabled:
        jobs += (_wb_hourly_price_job(ApplicationContainer().wb_hourly_prices),)
        jobs += (_wb_daily_price_close_job(),)
    return jobs


@asynccontextmanager
async def lifespan(application: FastAPI):
    await run_in_threadpool(_initialize_application)
    application.state.background_jobs = ()
    application.state.background_tasks = ()
    logger.info(
        "application_started scheduler=external database=%s",
        "postgresql" if settings.database_url else settings.database_path,
    )
    try:
        async with AsyncResources() as resources:
            application.state.async_resources = resources
            from app.stock.fbo_sync import reconcile_saved

            await reconcile_saved(resources.database)
            watcher = None
            if (
                not resources.ozon_list_cache.full_enabled
                and settings.ozon_products_cache_seconds
                and settings.ozon_products_cache_import_marker is not None
            ):
                from app.infrastructure.ozon_products_report import watch_advertising_imports

                watcher = asyncio.create_task(
                    watch_advertising_imports(resources, settings.ozon_products_cache_import_marker)
                )
            try:
                yield
            finally:
                if watcher is not None:
                    watcher.cancel()
                    await asyncio.gather(watcher, return_exceptions=True)
    finally:
        logger.info("application_stopped")
