import sys
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from importlib import import_module
from inspect import unwrap
from threading import RLock
from time import perf_counter
from types import CodeType

from sqlalchemy import Engine, event
from sqlalchemy.engine import Connection, ExceptionContext, ExecutionContext
from sqlalchemy.engine.interfaces import DBAPICursor

from app.core.constants import PROFILING
from app.core.logging_config import tagged_logger
from app.core.request_profile import current_profile

_STAGES = {
    "app.application.ozon_reports": ("OzonReportsService.targets", "OzonReportsService.target_report"),
    "app.infrastructure.ozon_reports_repository": (
        "OzonReportsRepository.evidence",
        "OzonReportsRepository.target_evidence",
    ),
    "app.economics.ozon_target_prices": ("target_row", "solve"),
    "app.infrastructure.ozon_report_export": ("build_workbook",),
    "app.infrastructure.ozon_products_report": ("load_products", "journal_product_issues"),
    "app.infrastructure.ozon_economics_repository": ("OzonEconomicsRepository.products", "base_products"),
    "app.economics.ozon": ("load_products",),
    "app.infrastructure.async_turnover_repository": (
        "AsyncTurnoverRepository.load",
        "AsyncTurnoverRepository.read",
        "OzonTurnoverSource.view",
    ),
    "app.infrastructure.async_orders_repository": (
        "AsyncOrdersRepository.days",
        "AsyncOrdersRepository.state_evidence",
        "AsyncOrdersRepository.fbo_locality",
        "AsyncOrdersRepository.fbo_localities",
    ),
    "app.infrastructure.async_read_models": ("AsyncReadModels.read",),
    "app.infrastructure.ozon_article_reports": ("article_advertising_history", "read_article_reports"),
    "app.infrastructure.async_advertising_repository": ("AsyncAdvertisingRepository.overlapping",),
    "app.infrastructure.inbound_read_repository": ("InboundReadRepository.snapshots",),
    "app.infrastructure.async_prices_repository": ("AsyncPricesRepository.load",),
    "app.infrastructure.async_commissions_repository": ("AsyncCommissionsRepository.load",),
    "app.infrastructure.async_logistics_repository": ("AsyncLogisticsRepository.latest",),
    "app.infrastructure.async_storage_repository": ("AsyncStorageRepository.latest",),
    "app.infrastructure.ozon_cabinet_repository": (
        "OzonCabinetRepository.settings",
        "OzonCabinetRepository.buyouts",
        "OzonCabinetRepository.product_goals",
    ),
    "app.infrastructure.ozon_margin_repository": ("OzonMarginRepository.history",),
    "app.infrastructure.ozon_calendar_repository": ("OzonCalendarRepository.apply",),
    "app.application.ozon_products_cache": ("OzonProductsCache.get", "OzonProductsCache._build"),
    "app.infrastructure.ozon_warehouse_repository": ("OzonWarehouseRepository.load", "index_inbound"),
    "app.application.ozon_warehouses": ("OzonWarehouseService.read", "warehouse_result"),
    "app.infrastructure.ozon_warehouse_cache": ("OzonWarehouseCache.revision",),
    "app.infrastructure.database": ("DatabaseResult.fetchall",),
    "sqlalchemy.ext.asyncio.engine": ("AsyncConnection.start", "AsyncConnection.execute"),
    "fastapi._compat.v2": ("ModelField.serialize_json",),
    "starlette.responses": ("JSONResponse.render",),
    "pydantic.type_adapter": ("TypeAdapter.dump_json",),
    "httpx": ("AsyncClient.send",),
    "pathlib": ("Path.read_text", "Path.read_bytes"),
    "gzip": ("compress",),
}


def _before(
    conn: Connection,
    cursor: DBAPICursor,
    statement: str,
    parameters: object,
    context: ExecutionContext,
    many: bool,
) -> None:
    if current_profile.get() is not None:
        vars(context)["_checkstock_start"] = perf_counter()


def _finish(
    context: ExecutionContext | None, statement: str | None, parameters: object, failed: bool
) -> None:
    started = getattr(context, "_checkstock_start", None)
    if started is not None and statement is not None and (profile := current_profile.get()) is not None:
        profile.record_sql(statement, parameters, perf_counter() - started, failed=failed)
        delattr(context, "_checkstock_start")


def _after(
    conn: Connection,
    cursor: DBAPICursor,
    statement: str,
    parameters: object,
    context: ExecutionContext,
    many: bool,
) -> None:
    _finish(context, statement, parameters, False)


def _error(context: ExceptionContext) -> None:
    _finish(context.execution_context, context.statement, context.parameters, True)


_lock = RLock()
_lifespans = 0
_hooks = ExitStack()
logger = tagged_logger(__name__, "web", "performance")


@contextmanager
def observe_calls() -> Iterator[None]:
    global _lifespans
    with _lock:
        if not _lifespans:
            with ExitStack() as pending:
                for name, listener in (
                    ("before_cursor_execute", _before),
                    ("after_cursor_execute", _after),
                    ("handle_error", _error),
                ):
                    event.listen(Engine, name, listener)
                    pending.callback(event.remove, Engine, name, listener)
                pending.enter_context(_observe_stages())
                _hooks.enter_context(pending.pop_all())
        _lifespans += 1
    try:
        yield
    finally:
        with _lock:
            _lifespans -= 1
            if not _lifespans:
                _hooks.close()


@contextmanager
def _observe_stages() -> Iterator[None]:
    tools = sys.monitoring
    tool_id = next((i for i in PROFILING.monitor_slots if tools.get_tool(i) is None), None)
    if tool_id is None:
        logger.warning("http_profile_stage_monitor_unavailable")
        yield
        return
    tools.use_tool_id(tool_id, "checkstock-http")
    names: dict[CodeType, str] = {}

    def enter(code: CodeType, offset: int) -> None:
        if (profile := current_profile.get()) is not None and not profile.closed:
            profile.frames[id(sys._getframe(1))] = perf_counter()
            profile.calls[names[code]] += 1

    def leave(code: CodeType, offset: int, value: object) -> None:
        if (profile := current_profile.get()) is not None and not profile.closed:
            started = profile.frames.pop(id(sys._getframe(1)), None)
            if started is not None:
                name = names[code]
                profile.stages[name] += perf_counter() - started
                profile.completed[name] += 1

    def unwind(code: CodeType, offset: int, exc: BaseException) -> None:
        if code in names and (profile := current_profile.get()) is not None and not profile.closed:
            started = profile.frames.pop(id(sys._getframe(1)), None)
            if started is not None:
                name = names[code]
                profile.stages[name] += perf_counter() - started
                profile.completed[name] += 1
                profile.interrupted[name] += 1

    try:
        for module, methods in _STAGES.items():
            for method in methods:
                try:
                    obj = import_module(module)
                    for component in method.split("."):
                        obj = getattr(obj, component)
                    code = getattr(unwrap(obj), "__code__", None) if callable(obj) else None
                except (ImportError, AttributeError):
                    code = None
                if isinstance(code, CodeType):
                    names[code] = module.rsplit(".", 1)[-1] + "." + method
                else:
                    logger.warning("http_profile_stage_unavailable stage=%s.%s", module, method)
        tools.register_callback(tool_id, tools.events.PY_START, enter)
        tools.register_callback(tool_id, tools.events.PY_RETURN, leave)
        tools.register_callback(tool_id, tools.events.PY_UNWIND, unwind)
        tools.set_events(tool_id, tools.events.PY_UNWIND)
        for code in names:
            tools.set_local_events(tool_id, code, tools.events.PY_START | tools.events.PY_RETURN)
        yield
    finally:
        for code in names:
            tools.set_local_events(tool_id, code, 0)
        tools.register_callback(tool_id, tools.events.PY_START, None)
        tools.register_callback(tool_id, tools.events.PY_RETURN, None)
        tools.set_events(tool_id, 0)
        tools.register_callback(tool_id, tools.events.PY_UNWIND, None)
        tools.free_tool_id(tool_id)
