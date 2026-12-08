import asyncio
import json
import os
import subprocess
from pathlib import Path
from statistics import median
from time import perf_counter
from unittest.mock import patch
from urllib.parse import urlsplit

from sqlalchemy import text
from sqlalchemy.exc import TimeoutError as PoolTimeout

from app.config import settings
from app.core.stores import STORES
from app.infrastructure.async_commissions_repository import AsyncCommissionsRepository
from app.infrastructure.async_database import AsyncDatabase
from app.infrastructure.async_prices_repository import AsyncPricesRepository
from app.infrastructure.ozon_cabinet_repository import OzonCabinetRepository


async def independent(dsn):
    database = AsyncDatabase(url=dsn)
    stores = tuple(STORES)
    price = AsyncPricesRepository(database)
    commission = AsyncCommissionsRepository(database)
    cabinet = OzonCabinetRepository(database)
    readers = (price.load, commission.load, cabinet.settings)
    results = {}
    try:
        expected = tuple([await reader(stores) for reader in readers])
        for width in (1, 2, 3):
            durations = []
            for _ in range(20):
                started = perf_counter()
                loaded = []
                if width == 1:
                    for reader in readers:
                        loaded.append(await reader(stores))
                else:
                    for offset in range(0, len(readers), width):
                        async with asyncio.TaskGroup() as group:
                            tasks = [
                                group.create_task(reader(stores))
                                for reader in readers[offset : offset + width]
                            ]
                        loaded.extend(task.result() for task in tasks)
                durations.append((perf_counter() - started) * 1000)
                assert tuple(loaded) == expected
            results[str(width)] = {"ms": durations, "p50": median(durations), "sql_per_run": 3}
    finally:
        await database.close()
    return results


async def saturation_and_recovery(dsn):
    config = settings.model_copy(
        update={
            "async_postgres_pool_size": 2,
            "async_postgres_max_overflow": 0,
            "async_postgres_pool_timeout": 1,
            "async_postgres_command_timeout": 1,
        }
    )
    with patch("app.infrastructure.async_database.settings", config):
        database = AsyncDatabase(url=dsn)

    async def scalar(sql):
        async with database.transaction() as connection:
            return await connection.scalar(text(sql))

    result = {}
    try:
        async with database.transaction(), database.transaction():
            started = perf_counter()
            try:
                await scalar("SELECT 1")
            except PoolTimeout:
                result["pool_timeout_ms"] = (perf_counter() - started) * 1000
            else:
                raise AssertionError("pool did not enforce capacity")
            result["active_at_limit"] = database.engine.pool.checkedout()
            pending = asyncio.create_task(scalar("SELECT 1"))
            await asyncio.sleep(0.01)
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
        assert await scalar("SELECT 1") == 1
        started = perf_counter()
        try:
            await scalar("SELECT pg_sleep(2)")
        except TimeoutError:
            result["command_timeout_ms"] = (perf_counter() - started) * 1000
        else:
            raise AssertionError("command did not time out")
        before = await scalar("SELECT pg_backend_pid()")
        async with database.lock_engine.connect() as control:
            assert await control.scalar(text("SELECT pg_terminate_backend(:pid)"), {"pid": before})
        assert await scalar("SELECT 1") == 1
        result["recovered_after_kill"] = True
        result["open_after_cancel"] = database.engine.pool.checkedout()
    finally:
        await database.close()
    return result


async def restart_isolated_server(dsn, root):
    executable = os.environ.get("OZON_STAGE17_PG_CTL")
    if not executable:
        return None
    data = root / "pg"
    database = AsyncDatabase(url=dsn)

    async def scalar(sql):
        async with database.transaction() as connection:
            return await connection.scalar(text(sql))

    try:
        actual = Path(await scalar("SELECT current_setting('data_directory')")).resolve()
        if actual != data.resolve() or data.is_symlink() or not (data / "PG_VERSION").is_file():
            raise ValueError("The benchmark DSN must point to the instance inside the run directory")
        args = [executable, "-D", str(data), "-w", "-t", "25"]
        await asyncio.to_thread(
            subprocess.run, [*args, "-m", "fast", "stop"], check=True, capture_output=True
        )
        try:
            started = perf_counter()
            try:
                await scalar("SELECT 1")
            except Exception as error:
                failure = {"error": type(error).__name__, "ms": (perf_counter() - started) * 1000}
            else:
                raise AssertionError("query unexpectedly succeeded with isolated PostgreSQL stopped")
        finally:
            await asyncio.to_thread(
                subprocess.run,
                [
                    *args,
                    "-o",
                    f"-h 127.0.0.1 -p {urlsplit(dsn).port}",
                    "-l",
                    str(root / "pg-restart.log"),
                    "start",
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=30,
            )
        assert await scalar("SELECT 1") == 1
        failure["recovered_with_same_engine"] = True
        return failure
    finally:
        await database.close()


async def main():
    dsn = os.environ["OZON_STAGE17_TEST_DSN"]
    endpoint = urlsplit(dsn)
    if endpoint.hostname != "127.0.0.1" or endpoint.port in (None, 5432):
        raise ValueError("An isolated loopback PostgreSQL instance on a dedicated port is required")
    data = {"independent_reads": await independent(dsn), "pool_recovery": await saturation_and_recovery(dsn)}
    root = Path(os.environ["OZON_STAGE17_RUN"])
    data["server_restart"] = await restart_isolated_server(dsn, root)
    (root / "runtime-probes.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    print({key: value["p50"] for key, value in data["independent_reads"].items()}, data["pool_recovery"])


if __name__ == "__main__":
    asyncio.run(main())
