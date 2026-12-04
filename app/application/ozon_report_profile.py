import asyncio
import json
from collections.abc import Iterator
from contextlib import contextmanager
from time import monotonic

from app.application.loading_cache import CacheInvalidated
from app.core.logging_config import tagged_logger
from app.core.request_profile import RequestProfile, current_profile

logger = tagged_logger(__name__, "ozon", "performance")


@contextmanager
def report_build(namespace: str) -> Iterator[None]:
    parent = current_profile.get()
    profile = RequestProfile() if parent is not None else None
    token = current_profile.set(profile)
    started = monotonic()
    outcome = "error"
    try:
        yield
        outcome = "ok"
    except CacheInvalidated:
        outcome = "invalidated"
        raise
    except asyncio.CancelledError:
        outcome = "cancelled"
        raise
    finally:
        current_profile.reset(token)
        if profile is not None:
            profile.closed = True
            load_seconds = profile.stages.get(
                "ozon_reports.OzonReportsService.target_report",
                profile.stages.get(
                    "ozon_products_report.load_products",
                    profile.stages.get("ozon_warehouses.OzonWarehouseService.read", 0),
                ),
            )
            logger.info(
                "ozon_list_build %s",
                json.dumps(
                    {
                        "outcome": outcome,
                        "namespace": namespace,
                        "build_ms": round((monotonic() - started) * 1000, 3),
                        "sql": sum(g.count for g in profile.sql.values()),
                        "repeats": sum(g.repeats for g in profile.sql.values()),
                        "json_ms": round(profile.stages["type_adapter.TypeAdapter.dump_json"] * 1000, 3),
                        "gzip_ms": round(profile.stages["gzip.compress"] * 1000, 3),
                        "load_ms": round(load_seconds * 1000, 3),
                        "inbound_ms": {
                            stage: round(seconds * 1000, 3)
                            for stage, seconds in profile.stages.items()
                            if stage.startswith("inbound.")
                        },
                        "advertising_ms": {
                            stage: round(seconds * 1000, 3)
                            for stage, seconds in profile.stages.items()
                            if stage.startswith("advertising.")
                        },
                        "advertising_reads": {
                            name: value
                            for name, value in profile.cache_metrics.items()
                            if name.startswith("advertising_")
                        },
                        "inbound_cache": {
                            name: value
                            for name, value in profile.cache_metrics.items()
                            if name.startswith("inbound_")
                        },
                    },
                    separators=(",", ":"),
                ),
            )
