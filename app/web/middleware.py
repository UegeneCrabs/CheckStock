import time

from fastapi import Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.datastructures import MutableHeaders
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import settings
from app.core.constants import (
    MARKETPLACE_READ_API,
    UI_ECONOMICS,
    YANDEX_ECONOMICS_API,
    HTTPMethod,
    HTTPStatus,
    UiAuthError,
    WebErrorCode,
)
from app.core.logging_config import new_request_id, request_id_context, tagged_logger
from app.dto.ui import UiSessionError
from app.web import react_api
from app.web.session_cookie import matches_origin_host, session_token

PUBLIC_PATHS = {"/healthz", "/readyz", "/login", "/logout"}
QUIET_PATH_PREFIXES = ("/static/",)
logger = tagged_logger(__name__, "web", "middleware")


def _react_rejection(detail: UiAuthError, status: HTTPStatus) -> JSONResponse:
    return JSONResponse(
        UiSessionError(detail=detail).model_dump(mode="json"),
        status_code=status,
        headers={"Cache-Control": "no-store"},
    )


class AuthenticationMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope, receive)
        path = request.url.path
        via_ui_proxy = path.startswith(f"{UI_ECONOMICS.proxy_prefix}/api/")
        if via_ui_proxy:
            path = path.removeprefix(UI_ECONOMICS.proxy_prefix)
        is_ui_auth = react_api.auth_path(path)
        is_ui_toggle = react_api.toggle_path(path)
        is_react_api = via_ui_proxy or is_ui_auth or is_ui_toggle
        if is_react_api:
            method = react_api.requested_method(request)
            origin = settings.ui_origin
            if origin is None or not matches_origin_host(request, settings.browser_api_origin):
                rejection = _react_rejection(UiAuthError.NOT_FOUND, HTTPStatus.NOT_FOUND)
                await rejection(scope, receive, send)
                return
            account_method = react_api.account_method(path, proxied=via_ui_proxy)
            allowed = (
                method == account_method
                if account_method is not None
                else (via_ui_proxy and react_api.allows_data_route(path, method))
            )
            if not allowed:
                if account_method is not None and request.method != HTTPMethod.OPTIONS:
                    response = JSONResponse(
                        {"detail": HTTPStatus.METHOD_NOT_ALLOWED.phrase},
                        status_code=HTTPStatus.METHOD_NOT_ALLOWED,
                        headers={
                            "Allow": account_method,
                            "Cache-Control": "no-store" if is_ui_auth else "private, no-store",
                        },
                    )
                else:
                    response = _react_rejection(UiAuthError.NOT_FOUND, HTTPStatus.NOT_FOUND)
                await response(scope, receive, send)
                return
            allowed_origin = origin if request.headers.getlist("origin") == [origin] else None
            if request.method == HTTPMethod.OPTIONS:
                preflight = react_api.preflight(request, method, allowed_origin)
                preflight_origin = allowed_origin if preflight.status_code == HTTPStatus.NO_CONTENT else None
                await preflight(
                    scope, receive, react_api.cors_sender(send, preflight_origin, is_preflight=True)
                )
                return
            send = react_api.cors_sender(send, allowed_origin, is_preflight=False)
            if request.method != HTTPMethod.GET and allowed_origin is None:
                rejection = _react_rejection(UiAuthError.INVALID_ORIGIN, HTTPStatus.FORBIDDEN)
                await rejection(scope, receive, send)
                return

        async def forward(control: str | None = None) -> None:
            async def send_with_policy(message: Message) -> None:
                if message["type"] == "http.response.start" and control is not None:
                    MutableHeaders(scope=message)["Cache-Control"] = control
                await send(message)

            await self.app(scope, receive, send_with_policy if control else send)

        if is_ui_auth:
            request.state.user = None
            await forward("no-store")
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
            request.state.user = None
            await forward()
            return
        token = session_token(request)
        try:
            user = (
                await run_in_threadpool(request.app.state.container.identity.user_for_token, token)
                if token
                else None
            )
        except (SQLAlchemyError, OSError):
            if not is_ui_toggle:
                raise
            await JSONResponse(
                {"detail": WebErrorCode.FEATURE_TOGGLE_STORAGE_ERROR},
                status_code=HTTPStatus.INTERNAL_SERVER_ERROR,
                headers={"Cache-Control": "no-store"},
            )(scope, receive, send)
            return
        request.state.user = user
        is_read_api_v2 = YANDEX_ECONOMICS_API.contains(path) or MARKETPLACE_READ_API.contains(path)
        if user is None or not user.is_active:
            wants_json = (
                "application/json" in request.headers.get("accept", "")
                or request.headers.get("x-requested-with") == "fetch"
            )
            denied: Response
            if is_react_api or is_read_api_v2 or wants_json or request.method != "GET":
                denied = JSONResponse(
                    {"ok": False, "error": "Требуется вход в систему"},
                    status_code=401,
                    headers={"Cache-Control": "private, no-store"}
                    if is_read_api_v2
                    else {"Cache-Control": "no-store"}
                    if is_react_api
                    else None,
                )
            else:
                denied = RedirectResponse("/login", status_code=303)
            await denied(scope, receive, send)
            return
        if via_ui_proxy:
            scope = {**scope, "path": path}
        private = (
            is_react_api
            or is_read_api_v2
            or path.startswith(
                (
                    "/analytics/",
                    "/api/analytics/",
                    "/sales/unit-economics-1c",
                    "/api/unit-economics-1c",
                    "/admin/integrations",
                    "/api/admin/integrations",
                )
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
