import asyncio
import gzip
from collections.abc import Callable
from dataclasses import dataclass
from time import perf_counter

import anyio
from pydantic import TypeAdapter

from app.core.request_profile import current_profile, stage


@dataclass(frozen=True, slots=True)
class JsonBytes:
    body: bytes
    gzip_body: bytes
    identity_size: int = 0

    @property
    def raw_size(self) -> int:
        return self.identity_size or len(self.body)

    def for_cache(self, identity_limit: int | None) -> "JsonBytes":
        if identity_limit is not None and self.gzip_body and len(self.body) > identity_limit:
            return JsonBytes(b"", self.gzip_body, len(self.body))
        return self

    @property
    def size(self) -> int:
        return len(self.body) + len(self.gzip_body)


async def joined_thread[T](work: Callable[[], T]) -> T:
    submitted = perf_counter()

    def run() -> T:
        if (profile := current_profile.get()) is not None and not profile.closed:
            profile.stages["executor.wait"] += perf_counter() - submitted
        with stage("executor.work"):
            return work()

    task = asyncio.create_task(asyncio.to_thread(run))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        with anyio.CancelScope(shield=True):
            finished = asyncio.gather(task, return_exceptions=True)
            while not finished.done():
                try:
                    await asyncio.shield(finished)
                except asyncio.CancelledError:
                    continue
        raise


async def json_bytes[T](
    adapter: TypeAdapter[T], value: T, gzip_level: int | None, *, threaded_json: bool = False
) -> JsonBytes:
    def dump() -> bytes:
        with stage("representation.json"):
            return adapter.dump_json(value, by_alias=True)

    body = await joined_thread(dump) if threaded_json else dump()
    compressed = (
        await joined_thread(lambda: gzip.compress(body, compresslevel=gzip_level, mtime=0))
        if gzip_level is not None
        else b""
    )
    return JsonBytes(body, compressed)
