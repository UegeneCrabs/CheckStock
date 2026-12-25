import asyncio
import gzip
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from dataclasses import dataclass

from starlette.datastructures import Headers, MutableHeaders, QueryParams
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.constants import UI_ECONOMICS, WEB
from app.core.request_profile import current_profile, response_sizes, stage

OZON_API = "/api/unit-economics-1c/ozon"
OZON_PAGE = "/sales/unit-economics-1c/ozon"


def ozon_json_scope(scope: Scope) -> bool:
    path = scope["path"].removeprefix(UI_ECONOMICS.proxy_prefix)
    return (
        path == "/api/ui/context"
        or path == OZON_API
        or path.startswith(OZON_API + "/")
        or path == OZON_PAGE
        and QueryParams(scope.get("query_string", b"")).get("data") == "1"
        or path == "/api/unit-economics-1c/product-comments/OZON"
        or path == "/api/ui/templates"
        and any(
            module.startswith("economics/ozon/")
            for module in QueryParams(scope.get("query_string", b"")).getlist("modules")
        )
    )


@dataclass(frozen=True, slots=True)
class EncodingPreferences:
    qualities: dict[str, float]
    supplied: bool

    @classmethod
    def read(cls, headers: Headers) -> "EncodingPreferences":
        values = headers.getlist("accept-encoding")
        qualities: dict[str, float] = {}
        for value in values:
            for part in value.lower().split(","):
                coding, sep, weight = part.strip().partition(";")
                coding = coding.strip()
                if not coding:
                    continue
                q = 1.0
                if sep:
                    match = re.fullmatch(r"q\s*=\s*(0(?:\.\d{0,3})?|1(?:\.0{0,3})?)", weight.strip())
                    q = float(match[1]) if match else 0.0
                qualities[coding] = min(qualities.get(coding, q), q)
        return cls(qualities, bool(values))

    def permits(self, coding: str) -> bool:
        if not self.supplied:
            return True
        default = 1.0 if coding == "identity" else 0.0
        return self.qualities.get(coding, self.qualities.get("*", default)) > 0

    @property
    def prefers_gzip(self) -> bool:
        q = self.qualities.get("gzip", self.qualities.get("*", 0.0))
        return q > 0 and q >= self.qualities.get("identity", 0.0)


def require_json_write_response(request: Request) -> None:
    if getattr(request.state, "reject_json_write", False):
        raise HTTPException(406, headers={"Vary": "Accept-Encoding"})


def vary_encoding(headers: MutableHeaders) -> None:
    tokens = [s.strip() for line in headers.getlist("vary") for s in line.split(",") if s.strip()]
    if not any(t.lower() in {"*", "accept-encoding"} for t in tokens):
        headers["vary"] = ", ".join([*tokens, "Accept-Encoding"])


class JsonGzipMiddleware:
    def __init__(
        self, app: ASGIApp, *, matches: Callable[[Scope], bool], minimum_size: int, level: int
    ) -> None:
        self.app = app
        self.matches = matches
        self.minimum_size = minimum_size
        self.level = level
        self.pool: ThreadPoolExecutor | None = None
        self.slots = asyncio.Semaphore(WEB.json_gzip_workers)

    def encode(self, body: bytes) -> bytes:
        with stage("http.gzip"):
            return gzip.compress(body, compresslevel=self.level, mtime=0)

    def close(self) -> None:
        if self.pool is not None:
            self.pool.shutdown(wait=True, cancel_futures=True)
            self.pool = None
        self.slots = asyncio.Semaphore(WEB.json_gzip_workers)

    async def compress(self, body: bytes) -> bytes:
        await self.slots.acquire()
        try:
            if self.pool is None:
                self.pool = ThreadPoolExecutor(
                    max_workers=WEB.json_gzip_workers, thread_name_prefix="json-gzip"
                )
            job = asyncio.get_running_loop().run_in_executor(self.pool, copy_context().run, self.encode, body)
        except BaseException:
            self.slots.release()
            raise
        slots = self.slots
        job.add_done_callback(lambda future: slots.release())
        return await asyncio.shield(job)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            try:
                await self.app(scope, receive, send)
            finally:
                self.close()
            return
        if scope["type"] != "http" or not self.matches(scope) or scope["method"] == "HEAD":
            await self.app(scope, receive, send)
            return
        scope.setdefault("state", {})["json_gzip_policy"] = (self.minimum_size, self.level)
        request_headers = Headers(scope=scope)
        prefs = EncodingPreferences.read(request_headers)
        writing = scope["method"] in {"POST", "PUT", "PATCH", "DELETE"}
        if (
            writing
            and not prefs.permits("identity")
            and (not prefs.prefers_gzip or "range" in request_headers)
        ):
            scope.setdefault("state", {})["reject_json_write"] = True
        start: Message | None = None

        def note(reason: str) -> None:
            if (profile := current_profile.get()) is not None:
                profile.compression = reason

        async def reject(message: Message) -> None:
            headers = MutableHeaders(raw=list(message["headers"]))
            for name in ("content-encoding", "content-type", "content-range", "content-disposition", "etag"):
                if name in headers:
                    del headers[name]
            vary_encoding(headers)
            headers["content-length"] = "0"
            status = message["status"] if writing and message["status"] >= 400 else 406
            await send({"type": "http.response.start", "status": status, "headers": headers.raw})
            await send({"type": "http.response.body", "body": b""})
            note("not_acceptable")
            raise _NegotiationFinished

        async def outgoing(message: Message) -> None:
            nonlocal start
            if message["type"] == "http.response.start":
                status = message["status"]
                if status < 200 or status in (204, 205, 304):
                    await send(message)
                    return
                headers = MutableHeaders(scope=message)
                encodings = headers.getlist("content-encoding")
                media = headers.get("content-type", "").partition(";")[0].strip().lower()
                is_json = (
                    media == "application/json"
                    or media.startswith("application/")
                    and media.endswith("+json")
                )
                if encodings:
                    if any(
                        not prefs.permits(coding.strip().lower())
                        for value in encodings
                        for coding in value.split(",")
                    ):
                        await reject(message)
                    vary_encoding(headers)
                    note("already_encoded")
                elif (
                    not is_json
                    or "content-disposition" in headers
                    or status == 206
                    or "range" in request_headers
                    or "content-range" in headers
                    or "accept-ranges" in headers
                    or "set-cookie" in headers
                    or any(
                        token.strip().lower() == "no-transform"
                        for value in headers.getlist("cache-control")
                        for token in value.split(",")
                    )
                ):
                    if not prefs.permits("identity"):
                        await reject(message)
                elif scope.get("state", {}).get("ozon_products_representation"):
                    note("cache_identity")
                else:
                    vary_encoding(headers)
                    start = message
                    return
                await send(message)
                return
            if start is None or message["type"] not in ("http.response.body", "http.response.pathsend"):
                await send(message)
                return
            initial, start = start, None
            if message["type"] == "http.response.pathsend" or message.get("more_body", False):
                if not prefs.permits("identity"):
                    await reject(initial)
                note("stream")
            else:
                body = message.get("body", b"")
                if not prefs.permits("identity") and not prefs.prefers_gzip:
                    await reject(initial)
                if prefs.prefers_gzip and (len(body) >= self.minimum_size or not prefs.permits("identity")):
                    compressed = await self.compress(body)
                    headers = MutableHeaders(scope=initial)
                    headers["content-encoding"] = "gzip"
                    headers["content-length"] = str(len(compressed))
                    response_sizes(len(body), len(compressed))
                    note("compressed")
                    message = {**message, "body": compressed}
                else:
                    note("below_threshold" if prefs.prefers_gzip else "identity")
            await send(initial)
            await send(message)

        try:
            await self.app(scope, receive, outgoing)
        except _NegotiationFinished:
            pass


class _NegotiationFinished(Exception):
    pass
