import asyncio
import os
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryFile
from time import monotonic
from typing import BinaryIO

from app.config import settings
from app.core.constants import JOBS, OZON_ADVERTISING, TIME
from app.core.logging_config import configure_logging, tagged_logger
from app.economics import ozon_advertising_breakdown
from app.infrastructure.async_resources import AsyncResources
from app.jobs import async_locks
from app.jobs.settings import configuration_from_rows
from app.ozon import tokens

logger = tagged_logger(__name__, "ozon", "advertising")


async def sync(resources: AsyncResources, marker: Path) -> bool:
    name = JOBS.ozon_advertising_breakdown.name
    async with async_locks.hold(name, resources.database):
        now = datetime.now(UTC)
        interval = OZON_ADVERTISING.interval_seconds
        next_run = datetime.fromtimestamp((int(now.timestamp()) // interval + 1) * interval, UTC)
        jobs = resources.jobs
        schedule = await jobs.ensure(name, now, now)
        if schedule.active_run_id:
            await jobs.finish(
                name,
                schedule.active_run_id,
                finished_at=now,
                duration_ms=0,
                error="Previous advertising import interrupted",
                next_run_at=now,
            )
            schedule = await jobs.ensure(name, now, now)
        config = configuration_from_rows(name, await jobs.settings(name))
        stores = tuple(target.store_slug for target in config.targets if target.enabled)
        if not config.effective_enabled or not stores:
            await jobs.defer(name, next_run, now)
            return True
        run_id = await jobs.begin(schedule, now)
        if not run_id:
            return False
        started = monotonic()
        error = None
        try:
            if not all(tokens.has_performance_credentials(store) for store in stores):
                raise ValueError("Missing Ozon Performance credentials for an enabled store")
            result = await ozon_advertising_breakdown.sync_all(stores, resources=resources)
            error = result.error
            if len(result.failed_stores) < len(stores):
                temp = marker.with_suffix(".tmp")
                temp.write_text(run_id, encoding="ascii")
                os.replace(temp, marker)
                logger.info(
                    "ozon_advertising_import_published import_id=%s stores=%d failed_stores=%s",
                    run_id,
                    len(stores),
                    result.failed_stores,
                )
        except Exception as exc:
            error = type(exc).__name__
            logger.exception("ozon_advertising_import_failed import_id=%s", run_id)
        finally:
            await jobs.finish(
                name,
                run_id,
                finished_at=datetime.now(UTC),
                duration_ms=round((monotonic() - started) * TIME.milliseconds_per_second),
                error=error,
                next_run_at=next_run,
            )
        return error is None


async def run(credentials: BinaryIO) -> bool:
    marker = settings.ozon_products_cache_import_marker
    if (
        marker is None
        or not settings.ozon_advertising_articles_today_only
        or settings.ozon_advertising_tokens_path
    ):
        raise ValueError("Expected a cache marker and today's advertising mode with credentials from stdin")
    with tokens.read_tokens_from(Path(f"/proc/self/fd/{credentials.fileno()}")):
        async with AsyncResources() as resources:
            return await sync(resources, marker)


if __name__ == "__main__":
    configure_logging()
    with TemporaryFile(dir="/dev/shm") as credentials:
        shutil.copyfileobj(sys.stdin.buffer, credentials)
        credentials.seek(0)
        raise SystemExit(0 if asyncio.run(run(credentials)) else 1)
