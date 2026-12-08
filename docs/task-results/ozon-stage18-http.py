import argparse
import asyncio
import hashlib
import json
import logging
import os
import platform
import signal
import socket
import subprocess
import sys
import time
import zlib
from collections import Counter
from contextlib import ExitStack, asynccontextmanager, contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from secrets import token_urlsafe
from statistics import median
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

DAY = date(2026, 11, 27)
INSTANT = datetime(2026, 11, 26, 23, tzinfo=UTC)
API = "/api/unit-economics-1c/ozon"
ANALYTICS = "/api/analytics/ozon"
ARTICLE = "5502433309"
STORE = "trusthome"
DATES = "date_from=2026-10-18&date_to=2026-10-24"
SCOPE = f"store={STORE}&article={ARTICLE}"
FIXTURE_DSN = "OZON_STAGE17_TEST_DSN"
PASSWORD = "OZON_STAGE17_TEST_LOGIN"
ROOT = "OZON_STAGE17_RUN"


class FixtureClock(datetime):
    @classmethod
    def now(cls, tz=None):
        return INSTANT.astimezone(tz) if tz else INSTANT.replace(tzinfo=None)


def local_dsn():
    dsn = os.environ.get(FIXTURE_DSN, "")
    location = urlsplit(dsn)
    if location.scheme != "postgresql" or location.hostname != "127.0.0.1" or location.port in (None, 5432):
        raise ValueError("A separate PostgreSQL test DSN on the loopback interface is required")
    return dsn


def rss_bytes(pid):
    if os.name == "nt":
        import ctypes

        kernel = ctypes.windll.kernel32
        kernel.OpenProcess.argtypes = (ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong)
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
        handle = kernel.OpenProcess(0x410, False, pid)
        if not handle:
            return 0
        try:
            counters = (ctypes.c_size_t * 10)()
            counters[0] = ctypes.sizeof(counters)
            ok = ctypes.windll.psapi.GetProcessMemoryInfo(
                ctypes.c_void_p(handle), ctypes.byref(counters), ctypes.sizeof(counters)
            )
            return counters[2] if ok else 0
        finally:
            kernel.CloseHandle(handle)
    try:
        with Path(f"/proc/{pid}/statm").open(encoding="ascii") as stat:
            resident = int(stat.read().split()[1])
        return resident * os.sysconf("SC_PAGE_SIZE")
    except (OSError, ValueError, IndexError):
        return 0


def stage_app():
    import gc
    from unittest.mock import patch

    from sqlalchemy import event

    from app.application.ozon_report_profile import report_build
    from app.core.logging_config import request_id_context
    from app.core.request_profile import current_profile, stage
    from app.dto.orders import OzonCredentials
    from app.infrastructure.async_database import AsyncDatabase
    from app.infrastructure.async_resources import AsyncResources
    from app.main import create_app
    from app.ozon import async_categories
    from app.web import middleware
    from app.web.routers import ozon_economics

    directory = Path(os.environ[ROOT])
    log_path = directory / f"worker-{os.getpid()}.jsonl"
    captured_loop = []
    counts = Counter()
    pool_counts = Counter()
    active = set()
    peak_active = 0
    garbage_pauses = []
    gc_active = {}
    app = create_app()
    server = None

    def log(kind, data, request_id=None):
        with log_path.open("a", encoding="utf-8") as stream:
            stream.write(
                json.dumps(
                    {"kind": kind, "pid": os.getpid(), "id": request_id, "data": data},
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                + "\n"
            )

    def observe_gc(phase, detail):
        generation = detail["generation"]
        if phase == "start":
            gc_active[generation] = time.perf_counter()
        elif generation in gc_active:
            at = gc_active.pop(generation)
            garbage_pauses.append([at, generation, (time.perf_counter() - at) * 1000])

    @contextmanager
    def observe_build(namespace):
        if current_profile.get() is None:
            started = time.perf_counter()
            outcome = "ok"
            try:
                with report_build(namespace):
                    yield
            except BaseException as error:
                outcome = type(error).__name__
                raise
            finally:
                log(
                    "background_build",
                    {
                        "namespace": namespace,
                        "outcome": outcome,
                        "build_ms": round((time.perf_counter() - started) * 1000, 3),
                    },
                )
            return
        with report_build(namespace):
            try:
                yield
            finally:
                if (profile := current_profile.get()) is not None:
                    log(
                        "build_stages",
                        {
                            "namespace": namespace,
                            "stages_ms": {key: seconds * 1000 for key, seconds in profile.stages.items()},
                            "sql": sum(v.count for v in profile.sql.values()),
                        },
                        request_id_context.get(),
                    )

    class Capture(logging.Handler):
        def emit(self, record):
            message = record.getMessage()
            name, _, data = message.partition(" ")
            if name in ("ozon_list_build", "http_profile"):
                try:
                    value = json.loads(data)
                except ValueError:
                    return
                log(name, value, request_id_context.get())

    category_body = httpx.Response(
        200,
        json={
            "result": [
                {
                    "description_category_id": 1,
                    "category_name": "catalog",
                    "children": [{"type_id": i, "type_name": f"type {i}"} for i in range(1, 9309)],
                }
            ]
        },
    ).content

    async def seller(request):
        counts["seller_calls"] += 1
        if (profile := current_profile.get()) is not None and not profile.closed:
            profile.cache_metrics["seller_calls"] = profile.cache_metrics.get("seller_calls", 0) + 1
        await asyncio.sleep(0.002)
        if request.url.path.endswith("/description-category/tree"):
            return httpx.Response(200, content=category_body)
        if request.url.path.endswith("/product/info/list"):
            offers = json.loads(request.content)["offer_id"]
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "offer_id": article,
                            "description_category_id": 1,
                            "type_id": 1 + sum(map(ord, article)) % 100,
                            "model_info": {"model_id": 1 + sum(map(ord, article)) % 25},
                        }
                        for article in offers
                    ]
                },
            )
        if request.url.path.endswith("/actions"):
            return httpx.Response(200, json={"result": []})
        counts["unexpected_seller_routes"] += 1
        return httpx.Response(404, json={"message": "fixture"})

    async def without_dimensions(*args, **kwargs):
        raise ValueError("dimensions fixture")

    original_auth = middleware.run_in_threadpool

    async def measure_auth(*args, **kwargs):
        with stage("auth.session"):
            return await original_auth(*args, **kwargs)

    @asynccontextmanager
    async def lifespan(_):
        nonlocal peak_active
        database = AsyncDatabase()
        pool = database.engine.pool
        if hasattr(pool, "_pool"):
            queue = pool._pool
            original_get = queue.get

            def measure_queue(block=True, timeout=None):
                if not block:
                    return original_get(block, timeout)
                pool_counts["blocking_get"] += 1
                with stage("benchmark.pool.queue"):
                    return original_get(block, timeout)

            queue.get = measure_queue

        @event.listens_for(pool, "checkout")
        def checkout(_dbapi, record, proxy):
            nonlocal peak_active
            pool_counts["checkouts"] += 1
            active.add(id(record))
            peak_active = max(peak_active, len(active))
            record.info["bench_checkout"] = time.perf_counter(), current_profile.get()

        @event.listens_for(pool, "checkin")
        def checkin(_dbapi, record):
            active.discard(id(record))
            pool_counts["checkins"] += 1
            if (started := record.info.pop("bench_checkout", None)) is not None:
                at, profile = started
                held = time.perf_counter() - at
                if profile is not None and not profile.closed:
                    profile.stages["benchmark.pool.hold"] += held
                pool_counts["hold_us"] += int(held * 1e6)

        @event.listens_for(pool, "connect")
        def connect(_dbapi, _record):
            pool_counts["connects"] += 1

        async def heartbeat(resources):
            loop = asyncio.get_running_loop()
            ack_path = directory / f"reset-{os.getpid()}"
            seen = ""
            while True:
                at = loop.time()
                await asyncio.sleep(0.01)
                captured_loop.append(
                    (round(time.perf_counter(), 6), round((loop.time() - at - 0.01) * 1000, 3))
                )
                if (reset_path := max(directory.glob("reset-*.request"), default=None)) is not None:
                    version = reset_path.stem
                    if version != seen:
                        seen = version
                        for cache in resources.ozon_list_cache.caches:
                            cache.invalidate_group("ozon.products.list.v1")
                        if hasattr(resources.ozon_list_cache, "history_cache"):
                            resources.ozon_list_cache.history_cache.invalidate_group("ozon.history.v1")
                            resources.ozon_list_cache.profit_cache.invalidate_group(
                                "ozon.reports.unit_profit.v1"
                            )
                        resources.ozon_warehouse_cache.cache.invalidate_group("ozon.warehouses.v1")
                        if version.endswith("inbound"):
                            resources.inbound.cache.invalidate_group("ozon.inbound.payload.v1")
                            resources.ozon_warehouses.index_cache.invalidate_group(
                                "ozon.inbound.warehouse_index.v1"
                            )
                        ack_path.write_text(version, encoding="ascii")
                if (directory / "stop").exists():
                    if server is not None:
                        server.should_exit = True
                    elif os.name == "nt":
                        signal.raise_signal(signal.SIGTERM)
                        return

        with ExitStack() as stack:
            gc.callbacks.append(observe_gc)
            stack.callback(gc.callbacks.remove, observe_gc)
            for binding in (
                patch(
                    "app.container.get_order_credentials",
                    side_effect=lambda store: OzonCredentials(store, "fixture"),
                ),
                patch("app.ozon.tokens.has_performance_credentials", return_value=True),
                patch("app.container.datetime", FixtureClock),
                patch("app.application.ozon_analytics.datetime", FixtureClock),
                patch("app.dto.ozon_economics.datetime", FixtureClock),
                patch("app.infrastructure.ozon_list_revision.datetime", FixtureClock),
                patch("app.infrastructure.ozon_warehouse_repository.datetime", FixtureClock),
                patch.object(ozon_economics, "datetime", FixtureClock),
                patch.object(async_categories, "datetime", FixtureClock),
                patch.object(ozon_economics, "with_new_product_volume", without_dimensions),
                patch.object(middleware, "run_in_threadpool", measure_auth),
                patch("app.application.ozon_products_cache.report_build", observe_build),
                patch("app.infrastructure.ozon_list_cache.report_build", observe_build),
                patch("app.infrastructure.ozon_warehouse_cache.report_build", observe_build),
            ):
                stack.enter_context(binding)
            for name in ("app.web.request_profile", "app.application.ozon_report_profile"):
                logger = logging.getLogger(name)
                capture = Capture()
                logger.addHandler(capture)
                logger.propagate = False
                logger.setLevel(logging.INFO)
            async with AsyncResources(database=database, transport=httpx.MockTransport(seller)) as resources:
                resources.http.limits = None
                resources.ozon_list_cache.today = lambda: DAY
                resources.ozon_warehouse_cache.today = lambda: DAY
                app.state.async_resources = resources
                p = database.engine.pool
                log(
                    "metadata",
                    {
                        "python": platform.python_version(),
                        "host": platform.platform(),
                        "logical_cpu": os.cpu_count(),
                        "event_loop": type(asyncio.get_running_loop()).__name__,
                        "business_date": str(DAY),
                        "pool_size": p.size() if hasattr(p, "size") else None,
                        "pool_timeout": p.timeout() if hasattr(p, "timeout") else None,
                        "max_overflow": getattr(p, "_max_overflow", None),
                        "gzip": os.environ.get("CHECKSTOCK_OZON_JSON_GZIP"),
                        "openapi": hashlib.sha256(
                            json.dumps(app.openapi(), sort_keys=True).encode()
                        ).hexdigest(),
                        "addressed_slots": getattr(
                            getattr(resources.ozon_list_cache, "addressed", None), "semaphore", None
                        )._value
                        if hasattr(resources.ozon_list_cache, "addressed")
                        else 0,
                    },
                )
                task = asyncio.create_task(heartbeat(resources))
                try:
                    yield
                finally:
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                    log(
                        "runtime",
                        {
                            "heartbeat": captured_loop,
                            "pool": pool_counts,
                            "pool_peak": peak_active,
                            "seller": counts,
                            "cpu_s": time.process_time(),
                            "gc": garbage_pauses,
                            "heavy_peak": resources.ozon_list_cache.capacity.peak,
                            "heavy_reject": resources.ozon_list_cache.capacity.rejected,
                        },
                    )

    app.router.lifespan_context = lifespan

    def setter(value):
        nonlocal server
        server = value

    return app, setter


def create_benchmark_app():
    return stage_app()[0]


def serve(port, workers):
    import uvicorn

    if workers > 1:
        import inspect
        import threading

        from uvicorn.supervisors import Multiprocess

        config = uvicorn.Config(
            f"{Path(__file__).stem}:create_benchmark_app",
            host="127.0.0.1",
            port=port,
            workers=workers,
            log_level="warning",
            access_log=False,
            factory=True,
        )
        server = uvicorn.Server(config)
        sock = config.bind_socket()
        if "target" in inspect.signature(Multiprocess).parameters:
            supervisor = Multiprocess(config, target=server.run, sockets=[sock])
        else:
            supervisor = Multiprocess(config, sockets=[sock])
        stop = Path(os.environ[ROOT]) / "stop"
        if os.name == "nt":

            def stop_workers():
                deadline = time.monotonic() + 8
                for process in supervisor.processes:
                    process.process.join(timeout=max(0, deadline - time.monotonic()))
                for process in supervisor.processes:
                    if process.process.is_alive():
                        process.kill()

            supervisor.terminate_all = stop_workers

        def watch():
            while not supervisor.should_exit.wait(0.1):
                if stop.exists():
                    supervisor.should_exit.set()
                    break

        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        try:
            supervisor.run()
        finally:
            sock.close()
        return
    app, set_server = stage_app()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", access_log=False)
    )
    set_server(server)
    server.run()


def seed():
    from sqlalchemy import create_engine

    from app.access.auth import hash_password
    from app.container import ApplicationContainer
    from app.dto.identity import CreateUserCommand
    from app.infrastructure.orm import OrmBase

    login, password = os.environ[PASSWORD].split(":", 1)
    engine = create_engine(local_dsn().replace("postgresql://", "postgresql+psycopg://", 1))
    try:
        OrmBase.metadata.create_all(engine)
    finally:
        engine.dispose()
    identity = ApplicationContainer().identity
    for index in range(3):
        name = f"{login}-{index}"
        identity.create_user(
            CreateUserCommand(
                login=name,
                full_name=name,
                password_hash=hash_password(password),
                created_at=datetime.now(UTC),
            )
        )


def quantile(values, q):
    from math import ceil

    return sorted(values)[ceil(len(values) * q) - 1] if values else None


def plan(case, ordinal, known_articles):
    full = API + "?" + DATES
    card = API + "?" + SCOPE + "&" + DATES
    history = API + "/history?" + SCOPE
    warehouse = API + "/warehouses?" + SCOPE
    target = API + "/reports/target-price?" + SCOPE
    cab = API + f"/cabinets/{STORE}"
    profit = API + "/reports/unit-profit?store=" + STORE + "&" + DATES
    tariff = API + "/tariffs"
    unique_full = [API + f"?date_from=2026-10-{day:02}&date_to=2026-10-24" for day in range(10, 20)]
    full35 = API + "?date_from=2026-09-20&date_to=2026-10-24"
    full90 = API + "?date_from=2026-07-27&date_to=2026-10-24"
    basic = {
        "full90": [full90],
        "warm_full35": [full35],
        "warm_full90": [full90],
        "warm_history": [history],
        "warm_profit": [profit],
        "warm_identity": [full90],
        "warm_concurrent_identity": [full90] * 3,
        "warm_slow_identity": [full90] * 3,
        "warm_abort_identity": [full90] * 3,
        "same_history": [history] * 10,
        "overlapping": unique_full[5:8],
        "full": [full],
        "full35": [API + "?date_from=2026-09-20&date_to=2026-10-24"],
        "list": [API + "/products?" + DATES],
        "card": [card],
        "target": [target],
        "profit": [profit],
        "profit_filters": [API + "/reports/unit-profit/filters?store=" + STORE],
        "warm_standard": [API],
        "warm_standard_refresh": [API],
        "history": [history],
        "warehouses": [warehouse],
        "settings": [cab],
        "tariffs": [tariff],
        "same_full": [full] * 10,
        "different_full": unique_full,
        "same_card": [card] * 10,
        "different_cards": [API + "?store=" + STORE + "&article=" + a + "&" + DATES for a in known_articles],
        "different_targets": [
            API + "/reports/target-price?store=" + STORE + "&article=" + a for a in known_articles
        ],
        "same_profit": [profit] * 10,
        "mixed_profit": [*unique_full[:3], profit, profit],
        "mixed_analytics": [full, ANALYTICS + "/analyzer?week=2026-10-24"],
        "mixed_xlsx": [
            full,
            "/sales/unit-economics-1c/ozon/reports/unit-profit.xlsx?store=" + STORE + "&" + DATES,
        ],
        "mixed_warehouses": [full, warehouse, card, cab, tariff],
        "six": [card, target, history, warehouse, cab, API + "/history/settings"],
        "warm_card": [card],
        "warm_full": [full],
        "categories": [API + "/category?store=" + STORE + "&article=" + a for a in known_articles],
        "categories_mixed": [
            *[API + "/category?store=" + STORE + "&article=" + a for a in known_articles],
            API + "/category?store=tris&article=" + known_articles[0],
            API + "/related?" + SCOPE,
        ],
        "address_under_load": [*unique_full, card, target],
        "slots": [
            *unique_full[4:7],
            *[API + "?store=" + STORE + "&article=" + a + "&" + DATES for a in known_articles],
        ],
        "sustained": [full, *unique_full[:3], card, warehouse],
        "warm_mixed": [full, full35, profit, history, card, warehouse],
        "warm_mutating": [full, full35, profit, history, card, warehouse],
    }
    return basic[case]


async def publish_fixture_source(kind, store, after):
    import asyncpg

    await asyncio.sleep(max(0, after - time.perf_counter()))
    started = time.perf_counter()
    connection = await asyncpg.connect(local_dsn())
    try:
        async with connection.transaction():
            if kind == "orders":
                row = await connection.fetchrow(
                    "SELECT ok FROM sales_sync_state WHERE store_slug=$1 AND marketplace='OZON'", store
                )
                if row is None:
                    return {"source": kind, "changed": False}, None
                original = row["ok"]
                statement = "UPDATE sales_sync_state SET ok=$1 WHERE store_slug=$2 AND marketplace='OZON'"
                value, keys = 1 - original, (store,)
            elif kind == "stock":
                row = await connection.fetchrow(
                    "SELECT quantity, article, scheme, day FROM marketplace_stock_daily_history "
                    "WHERE store_slug=$1 AND marketplace='OZON' ORDER BY day DESC, article, scheme LIMIT 1",
                    store,
                )
                if row is None:
                    return {"source": kind, "changed": False}, None
                original = row["quantity"]
                statement = (
                    "UPDATE marketplace_stock_daily_history SET quantity=$1 "
                    "WHERE store_slug=$2 AND marketplace='OZON' AND article=$3 AND scheme=$4 AND day=$5"
                )
                value, keys = original + 1, (store, row["article"], row["scheme"], row["day"])
            elif kind == "advertising":
                row = await connection.fetchrow(
                    "SELECT source, period_from, period_to, payload FROM ozon_advertising_source_windows "
                    "WHERE store_slug=$1 ORDER BY period_to DESC, source LIMIT 1",
                    store,
                )
                if row is None:
                    return {"source": kind, "changed": False}, None
                original = row["payload"]
                source = json.loads(original)
                source["attempted_at"] = datetime.now(UTC).isoformat()
                statement = (
                    "UPDATE ozon_advertising_source_windows SET payload=$1 "
                    "WHERE store_slug=$2 AND source=$3 AND period_from=$4 AND period_to=$5"
                )
                value, keys = (
                    json.dumps(source, ensure_ascii=False),
                    (store, row["source"], row["period_from"], row["period_to"]),
                )
            elif kind == "funnel":
                day = str(DAY)
                row = await connection.fetchrow(
                    "SELECT payload FROM ozon_analytics_funnel_daily WHERE store_slug=$1 AND source_day=$2",
                    store,
                    day,
                )
                original = row["payload"] if row is not None else None
                value = json.dumps(
                    {
                        "mapping_complete": True,
                        "products": [{"sku": "9018", "article": ARTICLE, "card_views": 180, "carts": 18}],
                    }
                )
                statement = (
                    "INSERT INTO ozon_analytics_funnel_daily (payload,store_slug,source_day) VALUES ($1,$2,$3) "
                    "ON CONFLICT (store_slug,source_day) DO UPDATE SET payload=EXCLUDED.payload"
                )
                keys = (store, day)
            else:
                row = await connection.fetchrow(
                    "SELECT error FROM inbound_supply_snapshots WHERE store_slug=$1 AND marketplace='OZON'",
                    store,
                )
                if row is None:
                    return {"source": kind, "changed": False}, None
                original = row["error"]
                statement = (
                    "UPDATE inbound_supply_snapshots SET error=$1 WHERE store_slug=$2 AND marketplace='OZON'"
                )
                value, keys = ("stage18 publication" if not original else ""), (store,)
            await connection.execute(statement, value, *keys)
            if kind in {"stock", "orders", "advertising"}:
                await connection.execute(
                    "INSERT INTO ozon_economics_store_revisions (store_slug,version) VALUES ($1,$2) "
                    "ON CONFLICT (store_slug) DO UPDATE SET version=EXCLUDED.version",
                    store,
                    uuid4().hex,
                )
    finally:
        await connection.close()

    async def restore():
        connection = await asyncpg.connect(local_dsn())
        try:
            async with connection.transaction():
                if kind == "funnel" and original is None:
                    await connection.execute(
                        "DELETE FROM ozon_analytics_funnel_daily WHERE store_slug=$1 AND source_day=$2", *keys
                    )
                else:
                    await connection.execute(statement, original, *keys)
                if kind in {"stock", "orders", "advertising"}:
                    await connection.execute(
                        "UPDATE ozon_economics_store_revisions SET version=$1 WHERE store_slug=$2",
                        uuid4().hex,
                        store,
                    )
        finally:
            await connection.close()

    return {
        "source": kind,
        "store": store,
        "changed": True,
        "ms": (time.perf_counter() - started) * 1000,
    }, restore


async def drive(args, port, directory, workload, worker):
    login, password = os.environ[PASSWORD].split(":", 1)
    origin = f"http://127.0.0.1:{port}"
    via = [
        httpx.AsyncClient(
            base_url=origin,
            headers={"Accept": "application/json", "Accept-Encoding": "gzip"},
            timeout=httpx.Timeout(150),
        )
        for _ in range(3)
    ]
    results = {}
    first = time.perf_counter()
    memory = []
    exceeded = False

    async def monitor():
        nonlocal exceeded
        while worker.poll() is None:
            pids = {worker.pid, *(int(path.stem.split("-")[-1]) for path in directory.glob("worker-*.jsonl"))}
            total = sum(rss_bytes(pid) for pid in pids)
            memory.append([time.perf_counter(), total])
            if total > args.memory_limit_mib * 2**20:
                exceeded = True
                (directory / "stop").touch()
                return
            await asyncio.sleep(0.1)

    watching = asyncio.create_task(monitor())
    try:
        for _ in range(300):
            if (exit_code := worker.poll()) is not None:
                raise RuntimeError(f"Uvicorn exited with status {exit_code}; see server.log")
            try:
                ready = await via[0].get("/healthz", timeout=0.4)
                if ready.status_code < 500:
                    break
            except httpx.TransportError:
                pass
            await asyncio.sleep(0.1)
        else:
            raise RuntimeError("Uvicorn never became ready")
        for index, client in enumerate(via):
            response = await client.post("/login", data={"login": f"{login}-{index}", "password": password})
            if response.status_code != 303:
                raise RuntimeError(f"Fixture login failed: {response.status_code}")

        async def hit(url, case, index, *, planned=None, payload=None):
            identity = "identity" in case
            slow = case == "warm_slow_identity"
            abort = case == "warm_abort_identity" and index == 0
            request_id = "oz18" + uuid4().hex[:22]
            started = time.perf_counter()
            try:
                async with via[index % len(via)].stream(
                    "PUT" if payload is not None else "GET",
                    url,
                    json=payload,
                    headers={
                        "X-Request-ID": request_id,
                        "Accept-Encoding": "identity" if identity else "gzip",
                    },
                ) as response:
                    opened = time.perf_counter()
                    digest = hashlib.sha256()
                    category = bytearray() if "/category?" in url and response.status_code == 200 else None
                    coding = response.headers.get("content-encoding", "identity")
                    decompressor = zlib.decompressobj(zlib.MAX_WBITS + 16) if coding == "gzip" else None
                    first_chunk = None
                    raw_bytes = chunks = 0
                    async for chunk in response.aiter_raw():
                        if first_chunk is None:
                            first_chunk = time.perf_counter()
                        raw_bytes += len(chunk)
                        data = decompressor.decompress(chunk) if decompressor is not None else chunk
                        if category is not None:
                            category.extend(data)
                        else:
                            digest.update(data)
                        chunks += 1
                        if abort and response.status_code == 200:
                            break
                        if slow and chunks < 95 and response.status_code == 200:
                            await asyncio.sleep(0.035)
                    last_chunk = time.perf_counter()
                    if category is not None:
                        canonical = json.loads(category)
                        canonical.pop("received_at", None)
                        digest.update(json.dumps(canonical, sort_keys=True).encode())
                    encoded = (
                        digest.hexdigest()
                        if response.status_code == 200 and ".xlsx" not in url and not abort
                        else None
                    )
                    return {
                        "id": request_id,
                        "url": url,
                        "status": response.status_code,
                        "sha256": encoded,
                        "method": "PUT" if payload is not None else "GET",
                        "retry_after": response.headers.get("retry-after"),
                        "raw_bytes": raw_bytes,
                        "encoding": coding,
                        "content_length": response.headers.get("content-length"),
                        "client_aborted": abort and response.status_code == 200,
                        "started": started,
                        "headers_ms": (opened - started) * 1000,
                        "first_body_ms": (first_chunk - started) * 1000 if first_chunk is not None else None,
                        "body_last_ms": (last_chunk - started) * 1000,
                        "ms": (time.perf_counter() - started) * 1000,
                        "schedule_ms": (started - planned) * 1000 if planned is not None else None,
                    }
            except httpx.TransportError as error:
                return {
                    "id": request_id,
                    "url": url,
                    "status": 0,
                    "error": type(error).__name__,
                    "started": started,
                    "ms": (time.perf_counter() - started) * 1000,
                }

        reset_number = 0
        for case in workload:
            groups = results[case] = []
            count = (
                args.repeats
                if case
                in {
                    "full",
                    "full35",
                    "list",
                    "card",
                    "target",
                    "profit",
                    "profit_filters",
                    "history",
                    "warehouses",
                    "settings",
                    "tariffs",
                    "warm_card",
                    "warm_full",
                    "warm_history",
                    "warm_profit",
                    "warm_full35",
                }
                else args.groups
            )
            if case == "full90":
                count = args.large_repeats
            if case.startswith("warm"):
                priming = plan(case, 0, args.articles)
                for url in dict.fromkeys(priming):
                    await hit(url, "prime", 0)
                if case == "warm_standard_refresh":
                    await asyncio.sleep(4)
            for ordinal in range(count):
                if exceeded:
                    break
                urls = plan(case, ordinal, args.articles)
                if not case.startswith("warm"):
                    reset_number += 1
                    stamp = f"reset-{reset_number:05d}" + ("inbound" if case == "mixed_warehouses" else "")
                    (directory / (stamp + ".request")).touch()
                    async with asyncio.timeout(3):
                        while (
                            sum(
                                p.read_text(encoding="ascii") == stamp
                                for p in directory.glob("reset-[0-9]*")
                                if not p.suffix
                            )
                            < args.workers
                        ):
                            await asyncio.sleep(0.01)
                if case in {"sustained", "warm_mixed", "warm_mutating"}:
                    source_url = API + f"/cabinets/{STORE}"
                    source = (await via[2].get(source_url)).raise_for_status().json()
                    source_update = {"revision": source["revision"], "expenses": source["values"]["expenses"]}
                at = time.perf_counter()
                previous = time.perf_counter()
                clients = []
                publications = []
                if case in {"sustained", "warm_mixed", "warm_mutating"}:

                    async def scheduled(
                        url, index, delay, payload=None, *, started_at=at, workload_case=case
                    ):
                        planned = started_at + delay
                        await asyncio.sleep(max(0, planned - time.perf_counter()))
                        return await hit(url, workload_case, index, planned=planned, payload=payload)

                    jobs = [scheduled(url, index, index * 0.45) for index, url in enumerate(urls)]
                    jobs.extend(
                        scheduled(API + f"/cabinets/{[STORE, 'tris'][i % 2]}", i, i * args.fast_interval)
                        for i in range(args.fast)
                    )
                    jobs.append(scheduled(source_url, 2, 2.75, source_update))
                    if case in {"warm_mixed", "warm_mutating"}:
                        for j in range(5):
                            for index, url in enumerate(urls):
                                jobs.append(scheduled(url, index + j, 4 + j * 2.8 + index * 0.29))
                    jobs.append(scheduled(API + "?" + SCOPE + "&" + DATES, 2, 9.0))
                    jobs.extend(
                        scheduled(API + "/history?" + SCOPE, i, i * args.fast_interval * 4)
                        for i in range(args.fast // 4)
                    )
                    jobs.extend(
                        scheduled(API + "/history/settings", i, (i + 1) * 1.25, {"enabled": bool(i)})
                        for i in range(2)
                    )
                    restorations = []

                    async def publish(
                        name, store, when, *, at=at, events=publications, rollback=restorations
                    ):
                        event, restore = await publish_fixture_source(name, store, when)
                        events.append({**event, "at_ms": round((time.perf_counter() - at) * 1000, 3)})
                        if restore is not None:
                            rollback.append(restore)

                    tasks = []
                    try:
                        if case == "warm_mutating":
                            tasks = [
                                asyncio.create_task(publish(name, store, at + wait))
                                for name, store, wait in (
                                    ("orders", STORE, 4),
                                    ("stock", STORE, 7),
                                    ("advertising", "tris", 10),
                                    ("inbound", STORE, 13),
                                    ("funnel", STORE, 16),
                                )
                            ]
                        clients = await asyncio.gather(*jobs)
                        await asyncio.gather(*tasks)
                    finally:
                        await asyncio.gather(*tasks, return_exceptions=True)
                        for restore in reversed(restorations):
                            await restore()
                    source_writes = [
                        row for row in clients if row.get("method") == "PUT" and row["url"] == source_url
                    ]
                    assert len(source_writes) == 1 and source_writes[0]["status"] == 200
                else:
                    clients = await asyncio.gather(*(hit(url, case, i) for i, url in enumerate(urls)))
                groups.append(
                    {
                        "start": previous,
                        "end": time.perf_counter(),
                        "ms": (time.perf_counter() - at) * 1000,
                        "clients": clients,
                        "publications": publications,
                    }
                )
                (directory / "client-checkpoint.json").write_text(json.dumps(results), encoding="utf-8")
            if groups:
                print(
                    case,
                    round(median(g["ms"] for g in groups), 1),
                    Counter(row["status"] for group in groups for row in group["clients"]),
                    flush=True,
                )
        signed_out = None
        if not exceeded:
            assert (await via[0].get("/logout")).status_code == 303
            signed_out = (await via[0].get(API + "/history/settings")).status_code
            assert signed_out == 401
        return {
            "cases": results,
            "auth": {"logins": 3, "signed_out": signed_out},
            "memory_samples": memory,
            "memory_limit_hit": exceeded,
            "driver_wall_ms": (time.perf_counter() - first) * 1000,
        }
    finally:
        watching.cancel()
        await asyncio.gather(watching, return_exceptions=True)
        await asyncio.gather(*(client.aclose() for client in via))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--serve", type=int)
    parser.add_argument("--label")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--sample", type=Path)
    parser.add_argument(
        "--cases",
        default="full,full35,list,card,target,profit,history,warehouses,settings,tariffs,same_full,different_full,different_cards,same_card,different_targets,same_profit,mixed_profit,mixed_analytics,mixed_xlsx,mixed_warehouses,categories,categories_mixed,six,address_under_load,sustained",
    )
    parser.add_argument("--repeats", type=int, default=10)
    parser.add_argument("--large-repeats", type=int, default=2)
    parser.add_argument("--no-gzip", action="store_true")
    parser.add_argument("--groups", type=int, default=2)
    parser.add_argument("--fast", type=int, default=100)
    parser.add_argument("--fast-interval", type=float, default=0.2)
    parser.add_argument("--workers", type=int, choices=(1, 2, 4), default=1)
    parser.add_argument("--memory-limit-mib", type=int, default=1850)
    args = parser.parse_args()
    if args.serve:
        return serve(args.serve, args.workers)
    if args.label is None or args.output is None or args.sample is None:
        parser.error("--label, --output and --sample are required")
    local_dsn()
    import sqlite3
    from contextlib import closing

    with closing(sqlite3.connect(args.sample.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        args.articles = tuple(
            row[0]
            for row in db.execute(
                "select article from stock_items where marketplace='OZON' and is_service=0 and store_slug=? order by id limit 10",
                (STORE,),
            )
        )
    directory = (args.output / args.label).resolve()
    directory.mkdir(parents=True, exist_ok=False)
    os.environ[ROOT] = str(directory)
    os.environ[PASSWORD] = "stage17-" + uuid4().hex[:12] + ":" + token_urlsafe(24)
    os.environ["CHECKSTOCK_DB_PATH"] = str(args.sample.resolve())
    os.environ["CHECKSTOCK_DATABASE_URL"] = local_dsn().replace("postgresql://", "postgresql+psycopg://", 1)
    os.environ["CHECKSTOCK_ECONOMICS_PREVIEW_ENABLED"] = "1"
    os.environ["CHECKSTOCK_SESSION_COOKIE_SECURE"] = "0"
    os.environ["CHECKSTOCK_PROFILE_HTTP"] = "1"
    os.environ["CHECKSTOCK_OZON_JSON_GZIP"] = "0" if args.no_gzip else "1"
    os.environ["CHECKSTOCK_OZON_PRODUCTS_CACHE_IMPORT_MARKER"] = ""
    seed()
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    with (directory / "server.log").open("w", encoding="utf-8") as log:
        worker = subprocess.Popen(
            [sys.executable, "-B", __file__, "--serve", str(port), "--workers", str(args.workers)],
            stdout=log,
            stderr=log,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
        )
        try:
            data = asyncio.run(drive(args, port, directory, args.cases.split(","), worker))
        finally:
            (directory / "stop").touch()
            try:
                worker.wait(timeout=15)
            except subprocess.TimeoutExpired:
                worker.terminate()
                worker.wait(timeout=5)
        logs = []
        for path in directory.glob("worker-*.jsonl"):
            logs.extend(json.loads(line) for line in path.read_text(encoding="utf-8").splitlines())
        data["workers"] = logs
        (directory / "run.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
