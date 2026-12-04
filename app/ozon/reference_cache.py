from hashlib import sha256
from sys import getsizeof

from pydantic import BaseModel

from app.application.loading_cache import BuildCapacity, CacheLimits
from app.config import settings
from app.core.constants import OZON_REFERENCE_CACHE
from app.dto.orders import OzonCredentials


def reference_capacity() -> BuildCapacity:
    return BuildCapacity(
        OZON_REFERENCE_CACHE.slots,
        OZON_REFERENCE_CACHE.queue,
        queue_seconds=settings.ozon_request_timeout_seconds,
        build_seconds=settings.ozon_request_timeout_seconds,
        scope_limit=OZON_REFERENCE_CACHE.scope_limit,
    )


def reference_limits(ttl: int, entries: int, size: int, entry_size: int) -> CacheLimits:
    return CacheLimits(
        ttl=ttl,
        entries=entries,
        bytes=size,
        entry_bytes=entry_size,
        slots=OZON_REFERENCE_CACHE.slots,
        queue=OZON_REFERENCE_CACHE.queue,
        waiters=OZON_REFERENCE_CACHE.waiters,
    )


def credential_scope(store: str, credentials: OzonCredentials) -> bytes:
    return sha256(repr((store, credentials.client_id, credentials.api_key)).encode()).digest()


def reference_weight(value: object) -> int:
    pending = [value]
    seen: set[int] = set()
    size = OZON_REFERENCE_CACHE.entry_overhead_bytes
    while pending:
        item = pending.pop()
        identity = id(item)
        if identity in seen:
            continue
        seen.add(identity)
        size += getsizeof(item)
        if isinstance(item, (tuple, set)):
            pending.extend(item)
        elif isinstance(item, dict):
            pending.extend(item.keys())
            pending.extend(item.values())
        elif isinstance(item, BaseModel):
            pending.extend((vars(item), item.model_fields_set))
    return size
