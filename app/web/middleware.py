import time
from urllib.parse import urlsplit

from fastapi import Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.datastructures import MutableHeaders
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.access import auth
from app.config import settings
from app.core.constants import (
    MARKETPLACE_READ_API,
    OZON_ANALYTICS,
    UI_AUTH,
    UI_ECONOMICS,
    YANDEX_ECONOMICS_API,
    HTTPMethod,
    HTTPStatus,
    UiAuthError,
    WebErrorCode,
)
from app.core.feature_toggles import FEATURE_TOGGLES
from app.core.logging_config import new_request_id, request_id_context, tagged_logger
from app.dto.identity import SessionToken
from app.dto.ui import UiSessionError
from app.web.routers.ui_auth import session_token as ui_session_token

PUBLIC_PATHS = {"/healthz", "/readyz", "/login", "/logout"}
QUIET_PATH_PREFIXES = ("/static/",)
logger = tagged_logger(__name__, "web", "middleware")


def _is_ui_ozon_analyzer(path: str, method: str) -> bool:
    if (path, method) in (
        (OZON_ANALYTICS.analyzer_api, HTTPMethod.GET),
        (OZON_ANALYTICS.analyzer_notes_api, HTTPMethod.POST),
    ):
        return True

    parent, _, resource = path.rpartition("/")
    return bool(resource) and (
        (parent == OZON_ANALYTICS.forecast_settings_api and method in (HTTPMethod.GET, HTTPMethod.PUT))
        or (parent == OZON_ANALYTICS.analyzer_notes_api and method == HTTPMethod.PUT)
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
        origin = settings.ui_origin
        ui_host = origin is not None and request.headers.getlist("host") == [urlsplit(origin).netloc]
        via_ui_proxy = path.startswith(f"{UI_ECONOMICS.proxy_prefix}/api/")
        if via_ui_proxy:
            path = path.removeprefix(UI_ECONOMICS.proxy_prefix)
        is_read_api_v2 = YANDEX_ECONOMICS_API.contains(path) or MARKETPLACE_READ_API.contains(path)
        is_ui_economics = path in (
            UI_ECONOMICS.context_path,
            UI_ECONOMICS.comments_path,
            UI_ECONOMICS.ozon_path,
        ) or path.startswith(f"{UI_ECONOMICS.ozon_path}/")
        toggle_roots = (FEATURE_TOGGLES.personal_path, FEATURE_TOGGLES.admin_path)
        toggle_path = path in toggle_roots or path.startswith(
            (f"{FEATURE_TOGGLES.personal_path}/", f"{FEATURE_TOGGLES.admin_path}/")
        )
        admin_prefix = f"{FEATURE_TOGGLES.admin_path}/"
        assignment_key = path.removeprefix(admin_prefix)
        is_ui_toggle = path in toggle_roots or (
            path.startswith(admin_prefix) and bool(assignment_key) and "/" not in assignment_key
        )
        allowed_ui_path = ui_host and (
            is_ui_economics
            or is_ui_toggle
            or (
                via_ui_proxy
                and (
                    _is_ui_ozon_analyzer(path, request.method)
                    or (is_read_api_v2 and request.method == HTTPMethod.GET)
                )
            )
        )
        if (via_ui_proxy and not allowed_ui_path) or (toggle_path and not (ui_host and is_ui_toggle)):
            await JSONResponse(
                {"detail": UiAuthError.NOT_FOUND},
                status_code=HTTPStatus.NOT_FOUND,
                headers={"Cache-Control": "no-store"},
            )(scope, receive, send)
            return

        async def forward(control: str | None = None) -> None:
            async def send_with_policy(message: Message) -> None:
                if message["type"] == "http.response.start" and control is not None:
                    MutableHeaders(scope=message)["Cache-Control"] = control
                await send(message)

            await self.app(scope, receive, send_with_policy if control else send)

        if path == UI_AUTH.prefix or path.startswith(f"{UI_AUTH.prefix}/"):
            if path not in UI_AUTH.paths or not ui_host:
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
            request.state.user = None
            await forward()
            return
        use_ui_session = allowed_ui_path
        if use_ui_session:
            if request.method not in (HTTPMethod.GET, HTTPMethod.HEAD, HTTPMethod.OPTIONS) and (
                request.headers.getlist("origin") != [origin]
            ):
                await JSONResponse(
                    {"detail": UiAuthError.INVALID_ORIGIN},
                    status_code=HTTPStatus.FORBIDDEN,
                    headers={"Cache-Control": "no-store"},
                )(scope, receive, send)
                return
            token = ui_session_token(request)
        else:
            try:
                token = SessionToken(value=request.cookies.get(auth.SESSION_COOKIE, ""))
            except ValidationError:
                token = None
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
        if user is None or not user.is_active:
            wants_json = (
                "application/json" in request.headers.get("accept", "")
                or request.headers.get("x-requested-with") == "fetch"
            )
            denied: Response
            if use_ui_session or is_read_api_v2 or wants_json or request.method != "GET":
                denied = JSONResponse(
                    {"ok": False, "error": "Требуется вход в систему"},
                    status_code=401,
                    headers={"Cache-Control": "private, no-store"}
                    if is_read_api_v2
                    else {"Cache-Control": "no-store"}
                    if use_ui_session
                    else None,
                )
            else:
                denied = RedirectResponse("/login", status_code=303)
            await denied(scope, receive, send)
            return
        if via_ui_proxy:
            scope = {**scope, "path": path}
        private = (
            use_ui_session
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
