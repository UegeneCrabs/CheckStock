import json
from time import perf_counter

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging_config import new_request_id, request_id_context, tagged_logger
from app.core.request_profile import RequestProfile, current_profile
from app.infrastructure.profiling import observe_calls

logger = tagged_logger(__name__, "web", "performance")


def ms(seconds: float) -> float:
    return round(seconds * 1000, 3)


class RequestProfileMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            with observe_calls():
                await self.app(scope, receive, send)
            return
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        profile = RequestProfile()
        token = current_profile.set(profile)
        request_id = new_request_id(Headers(scope=scope).get("x-request-id"))
        scope.setdefault("state", {})["profile_request_id"] = request_id
        log_token = request_id_context.set(request_id)
        status = 500
        sent = 0
        encoding = "identity"
        finished = None
        headers_at = None

        async def counted(message: Message) -> None:
            nonlocal status, encoding, sent, finished, headers_at
            if message["type"] == "http.response.start":
                status = message["status"]
                encoding = Headers(raw=message.get("headers", [])).get("content-encoding", "identity")
                headers_at = perf_counter()
            await send(message)
            if message["type"] == "http.response.body":
                sent += len(message.get("body", b""))
                if not message.get("more_body", False):
                    finished = perf_counter()
                    profile.closed = True

        try:
            await self.app(scope, receive, counted)
        finally:
            profile.closed = True
            try:
                stages = profile.stages
                groups = profile.sql
                route = getattr(scope.get("route"), "path", None)
                record = {
                    "method": scope["method"],
                    "route": route or "<unmatched>",
                    "status": status,
                    "complete": finished is not None,
                    "server_ms": ms((finished or perf_counter()) - profile.started),
                    "headers_ms": ms(headers_at - profile.started) if headers_at else None,
                    "body_bytes": sent,
                    "raw_bytes": sent if encoding == "identity" and finished else profile.raw_bytes,
                    "gzip_bytes": sent if encoding == "gzip" and finished else profile.gzip_bytes,
                    "encoding": encoding,
                    "cache": profile.cache,
                    "cache_metrics": profile.cache_metrics,
                    "sql_count": sum(g.count for g in groups.values()),
                    "sql_ms": ms(sum(g.elapsed for g in groups.values())),
                    "driver_ms": ms(sum(g.elapsed for k, g in groups.items() if k.startswith("driver."))),
                    "sidecar_fetch_ms": ms(
                        sum(g.elapsed for k, g in groups.items() if k.startswith("sidecar."))
                    ),
                    "sql_repeats": sum(g.repeats for g in groups.values()),
                    "truncated": profile.sql_truncated,
                    "connect_ms": ms(stages["engine.AsyncConnection.start"]),
                    "pool_queue_ms": None,
                    "external_http_ms": ms(stages["external.http"]),
                    "file_read_ms": ms(
                        stages["pathlib.Path.read_text"]
                        + stages["pathlib.Path.read_bytes"]
                        + stages["file.tokens"]
                    ),
                    "json_ms": ms(
                        stages["type_adapter.TypeAdapter.dump_json"] + stages["responses.JSONResponse.render"]
                    ),
                    "gzip_ms": ms(stages.get("gzip.compress") or stages.get("http.gzip", 0.0)),
                    "http_gzip_ms": ms(stages.get("http.gzip", 0.0)),
                    "stages_ms": {name: ms(value) for name, value in stages.items()},
                    "compression": profile.compression,
                    "interrupted_spans": dict(profile.interrupted),
                    "incomplete_spans": dict(profile.calls - profile.completed),
                    "sql": {
                        key: {
                            "n": g.count,
                            "ms": ms(g.elapsed),
                            "max_ms": ms(g.maximum),
                            "repeat": g.repeats,
                            "slow": g.slow,
                            "error": g.failed,
                        }
                        for key, g in groups.items()
                    },
                }
                logger.info("http_profile %s", json.dumps(record, separators=(",", ":")))
            finally:
                current_profile.reset(token)
                request_id_context.reset(log_token)
