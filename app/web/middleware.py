import time
from urllib.parse import urlsplit

from fastapi import Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import ValidationError
from starlette.datastructures import MutableHeaders
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.access import auth
from app.config import settings
from app.core.constants import UI_AUTH, HTTPMethod, HTTPStatus, UiAuthError
from app.core.logging_config import new_request_id, request_id_context, tagged_logger
from app.dto.identity import SessionToken
from app.dto.ui import UiSessionError

PUBLIC_PATHS = {"/healthz", "/readyz", "/login", "/logout"}
QUIET_PATH_PREFIXES = ("/static/",)
logger = tagged_logger(__name__, "web", "middleware")


class AuthenticationMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope, receive)
        path = request.url.path

        async def forward(control: str | None = None) -> None:
            async def send_with_policy(message: Message) -> None:
                if message["type"] == "http.response.start" and control is not None:
                    MutableHeaders(scope=message)["Cache-Control"] = control
                await send(message)

            await self.app(scope, receive, send_with_policy if control else send)

        if path == UI_AUTH.prefix or path.startswith(f"{UI_AUTH.prefix}/"):
            origin = settings.ui_origin
            if (
                path not in UI_AUTH.paths
                or origin is None
                or request.headers.getlist("host") != [urlsplit(origin).netloc]
            ):
                error = UiSessionError(detail=UiAuthError.NOT_FOUND)
                response = JSONResponse(error.model_dump(mode="json"), status_code=HTTPStatus.NOT_FOUND)
            elif request.method == HTTPMethod.POST and request.headers.getlist("origin") != [origin]:
                error = UiSessionError(detail=UiAuthError.INVALID_ORIGIN)
                response = JSONResponse(error.model_dump(mode="json"), status_code=HTTPStatus.FORBIDDEN)
            else:
                request.state.user = None
                await forward("no-store")
                return
            response.headers["Cache-Control"] = "no-store"
            await response(scope, receive, send)
            return

        from app.web.routers.agent_mcp import PUBLIC_PATHS as MCP_PUBLIC_PATHS

        if path in MCP_PUBLIC_PATHS:
            request.state.user = None
            await forward("no-store")
            return
        if path.startswith("/api/agent/v1/"):
            request.state.user = None
            if request.method != "GET":
                await JSONResponse({"detail": "Read-only API"}, status_code=405, headers={"Allow": "GET"})(
                    scope, receive, send
                )
                return
            await forward("no-store")
            return
        if path in PUBLIC_PATHS or path.startswith("/static/"):
            await forward()
            return
        try:
            token = SessionToken(value=request.cookies.get(auth.SESSION_COOKIE, ""))
        except ValidationError:
            user = None
        else:
            user = await run_in_threadpool(request.app.state.container.identity.user_for_token, token)
        request.state.user = user
        if user is None or not user.is_active:
            wants_json = (
                "application/json" in request.headers.get("accept", "")
                or request.headers.get("x-requested-with") == "fetch"
            )
            denied: Response
            if wants_json or request.method != "GET":
                denied = JSONResponse({"ok": False, "error": "Требуется вход в систему"}, status_code=401)
            else:
                denied = RedirectResponse("/login", status_code=303)
            await denied(scope, receive, send)
            return
        private = path.startswith(
            (
                "/analytics/",
                "/api/analytics/",
                "/sales/unit-economics-1c",
                "/api/unit-economics-1c",
                "/admin/integrations",
                "/api/admin/integrations",
            )
        )
        await forward("private, no-store" if private else None)


async def request_logging_middleware(request: Request, call_next: RequestResponseEndpoint) -> Response:
    request_id = getattr(request.state, "profile_request_id", None) or new_request_id(
        request.headers.get("x-request-id")
    )
    token = request_id_context.set(request_id)
    started_at = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        elapsed_ms = round((time.perf_counter() - started_at) * 1000, 2)
        route = request.scope.get("route")
        route_path = route.path if route is not None else request.url.path
        logger.exception(
            "request_failed method=%s path=%s route=%s duration_ms=%s client=%s",
            request.method,
            request.url.path,
            route_path,
            elapsed_ms,
            request.client.host if request.client else "-",
        )
        raise
    else:
        elapsed_ms = round((time.perf_counter() - started_at) * 1000, 2)
        route = request.scope.get("route")
        route_path = route.path if route is not None else request.url.path
        quiet_path = request.url.path in {"/healthz", "/readyz"} or request.url.path.startswith(
            QUIET_PATH_PREFIXES
        )
        if not quiet_path:
            if response.status_code >= 500:
                log = logger.error
            elif response.status_code >= 400:
                log = logger.warning
            else:
                log = logger.info
            log(
                "request_completed method=%s path=%s route=%s status=%s duration_ms=%s slow=%s client=%s",
                request.method,
                request.url.path,
                route_path,
                response.status_code,
                elapsed_ms,
                str(elapsed_ms >= settings.slow_request_threshold_ms).lower(),
                request.client.host if request.client else "-",
            )
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        request_id_context.reset(token)
