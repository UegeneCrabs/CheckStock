import zlib
from collections.abc import AsyncGenerator, Awaitable, Callable
from datetime import date
from functools import partial

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import TypeAdapter
from sqlalchemy.exc import TimeoutError as PoolTimeout
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.application.json_representation import JsonBytes, joined_thread, json_bytes
from app.application.loading_cache import BuildCapacity, CacheBusy, CacheInvalidated, Lookup
from app.core.constants import OZON_REPORTS
from app.core.request_profile import current_profile, response_sizes, stage
from app.dto.ozon_economics import OzonProductListRequest, OzonProductsQuery
from app.infrastructure.ozon_list_cache import OzonListCache
from app.infrastructure.ozon_list_revision import RevisionUnavailable
from app.infrastructure.ozon_table_publications import TableSnapshot
from app.web.json_gzip import EncodingPreferences


async def inflate_identity(encoded: JsonBytes) -> AsyncGenerator[bytes]:
    inflater = zlib.decompressobj(zlib.MAX_WBITS + 16)
    width = OZON_REPORTS.identity_stream_chunk
    produced = 0

    def decode(payload: bytes) -> bytes:
        with stage("representation.inflate"):
            return inflater.decompress(payload, width)

    for offset in range(0, len(encoded.gzip_body), width):
        pending = encoded.gzip_body[offset : offset + width]
        while True:
            chunk = await joined_thread(partial(decode, pending))
            if chunk:
                produced += len(chunk)
                yield chunk
            pending = inflater.unconsumed_tail
            if not pending and len(chunk) < width:
                break
    if not inflater.eof or produced != encoded.raw_size:
        raise ValueError("Invalid cached gzip representation")


class IdentityResponse(StreamingResponse):
    def __init__(self, encoded: JsonBytes, capacity: BuildCapacity, headers: dict[str, str]) -> None:
        self.inflater = inflate_identity(encoded)
        super().__init__(
            self.inflater,
            media_type=JSONResponse.media_type,
            headers={**headers, "Content-Length": str(encoded.raw_size)},
        )
        self.capacity = capacity

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await serve_bounded_identity(self.capacity, self._deliver, scope, receive, send)

    async def _deliver(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            await self.inflater.aclose()


class UncompressedReportResponse(Response):
    def __init__(self, capacity: BuildCapacity, prepare: Callable[[], Awaitable[Response]]) -> None:
        super().__init__()
        self.capacity = capacity
        self.prepare = prepare

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await serve_bounded_identity(self.capacity, self._deliver, scope, receive, send)

    async def _deliver(self, scope: Scope, receive: Receive, send: Send) -> None:
        response = await self.prepare()
        await response(scope, receive, send)


async def serve_bounded_identity(
    capacity: BuildCapacity, application: ASGIApp, scope: Scope, receive: Receive, send: Send
) -> None:
    started = False

    async def counted(message: Message) -> None:
        nonlocal started
        if message["type"] == "http.response.start":
            started = True
        await send(message)

    try:
        async with capacity.slot():
            if (profile := current_profile.get()) is not None:
                profile.cache_metrics["identity_active"] = capacity.active
                profile.cache_metrics["identity_peak"] = capacity.peak
                profile.cache_metrics["identity_rejected"] = capacity.rejected
            await application(scope, receive, counted)
    except (CacheBusy, TimeoutError):
        if started:
            raise
        if (profile := current_profile.get()) is not None:
            profile.cache_metrics["identity_rejected"] = capacity.rejected
        failure = JSONResponse(
            {"detail": "report_temporarily_unavailable"},
            status_code=503,
            headers={"Retry-After": "1", "Vary": "Accept-Encoding"},
        )
        await failure(scope, receive, send)


def prepared_response(
    request: Request,
    encoded: JsonBytes,
    *,
    compressed: bool,
    vary: bool,
    identity_streams: BuildCapacity | None = None,
) -> Response:
    request.state.ozon_products_representation = True
    response_sizes(encoded.raw_size, len(encoded.gzip_body) if encoded.gzip_body else None)
    headers = {"Vary": "Accept-Encoding"} if vary else {}
    if isinstance(encoded, TableSnapshot):
        publication = encoded.publication
        headers["X-Ozon-Report-Version"] = str(publication.version)
        headers["X-Ozon-Report-Published-At"] = publication.published_at.isoformat()
    if compressed:
        headers["Content-Encoding"] = "gzip"
        return Response(encoded.gzip_body, media_type=JSONResponse.media_type, headers=headers)
    if encoded.identity_size:
        assert identity_streams is not None
        return IdentityResponse(encoded, identity_streams, headers)
    return Response(encoded.body, media_type=JSONResponse.media_type, headers=headers)


async def build_report[T](
    service: OzonListCache,
    load: Callable[[], Awaitable[T]],
    *,
    selection: OzonProductsQuery | None = None,
    day: date | None = None,
    scope: tuple[str, ...] = (),
) -> T:
    try:
        return await service.compute(load, selection=selection, day=day, scope=scope)
    except CacheInvalidated:
        raise HTTPException(503, "report_revision_changed", headers={"Retry-After": "1"}) from None
    except (CacheBusy, TimeoutError, PoolTimeout):
        raise HTTPException(503, "report_temporarily_unavailable", headers={"Retry-After": "1"}) from None


async def build_report_json[T](
    service: OzonListCache,
    adapter: TypeAdapter[T],
    load: Callable[[], Awaitable[T]],
    *,
    selection: OzonProductsQuery | None = None,
    day: date | None = None,
    scope: tuple[str, ...] = (),
) -> Response:
    async def encode() -> JsonBytes:
        return await json_bytes(adapter, await load(), None, threaded_json=service.threaded_json)

    encoded = await build_report(service, encode, selection=selection, day=day, scope=scope)
    return Response(encoded.body, media_type=JSONResponse.media_type)


async def cached_response(
    request: Request,
    query: OzonProductListRequest,
    stores: tuple[str, ...],
    service: OzonListCache,
    lookup: Callable[[OzonProductsQuery, date, int | None], Awaitable[Lookup[JsonBytes]]],
) -> Response:
    if getattr(request.state, "json_gzip_policy", None) is None and not EncodingPreferences.read(
        request.headers
    ).permits("identity"):
        raise HTTPException(406, headers={"Vary": "Accept-Encoding"})

    async def by_day(day: date, level: int | None) -> Lookup[JsonBytes]:
        return await lookup(query.query_on(stores, day), day, level)

    return await cached_json_response(
        request, service.today, by_day, identity_streams=service.identity_streams
    )


async def cached_json_response(
    request: Request,
    today: Callable[[], date],
    lookup: Callable[[date, int | None], Awaitable[Lookup[JsonBytes]]],
    *,
    identity_streams: BuildCapacity | None = None,
) -> Response:
    policy = getattr(request.state, "json_gzip_policy", None)
    prefs = EncodingPreferences.read(request.headers)
    allow_gzip = policy is not None and "range" not in request.headers and prefs.prefers_gzip
    if not allow_gzip and not prefs.permits("identity"):
        raise HTTPException(406, headers={"Vary": "Accept-Encoding"})
    for _ in range(2):
        day = today()
        try:
            hit = await lookup(day, policy[1] if policy else None)
        except CacheInvalidated:
            continue
        except (CacheBusy, TimeoutError, PoolTimeout, RevisionUnavailable):
            raise HTTPException(503, "report_temporarily_unavailable", headers={"Retry-After": "1"}) from None
        encoded = hit.value
        if (profile := current_profile.get()) is not None:
            profile.cache_metrics.update(
                wait_ms=round(hit.wait_ms, 3), slot_ms=round(hit.slot_ms, 3), entry_bytes=encoded.size
            )
        compressed = (
            policy is not None
            and allow_gzip
            and (encoded.raw_size >= policy[0] or not prefs.permits("identity"))
        )
        return prepared_response(
            request,
            encoded,
            compressed=compressed,
            vary=policy is not None,
            identity_streams=identity_streams,
        )
    raise HTTPException(503, "report_revision_changed", headers={"Retry-After": "1"})
