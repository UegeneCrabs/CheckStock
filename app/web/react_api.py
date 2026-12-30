from starlette.datastructures import MutableHeaders
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import Message, Send

from app.core.constants import (
    MARKETPLACE_READ_API,
    OZON_ANALYTICS,
    UI_AUTH,
    UI_CORS,
    UI_ECONOMICS,
    YANDEX_ECONOMICS_API,
    HTTPMethod,
    HTTPStatus,
)
from app.core.feature_toggles import FEATURE_TOGGLES


def _under(path: str, root: str) -> bool:
    return path == root or path.startswith(f"{root}/")


def auth_path(path: str) -> bool:
    return _under(path, UI_AUTH.prefix)


def toggle_path(path: str) -> bool:
    return _under(path, FEATURE_TOGGLES.personal_path) or _under(path, FEATURE_TOGGLES.admin_path)


def _ozon_report(path: str, method: str) -> bool:
    suffix = path.removeprefix(UI_ECONOMICS.ozon_path)
    if method == HTTPMethod.GET:
        return suffix in UI_ECONOMICS.ozon_read_suffixes
    if method != HTTPMethod.POST:
        return False
    if suffix in UI_ECONOMICS.ozon_post_suffixes:
        return True
    operation, _, action = suffix.rpartition("/")
    root, _, operation_id = operation.rpartition("/")
    return (
        action in UI_ECONOMICS.ozon_operation_actions
        and root in UI_ECONOMICS.ozon_operation_roots
        and bool(operation_id)
    )


def _ozon_analyzer(path: str, method: str) -> bool:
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


def account_method(path: str, *, proxied: bool) -> HTTPMethod | None:
    if not proxied:
        if path == UI_AUTH.session_path:
            return HTTPMethod.GET
        if path in (UI_AUTH.login_path, UI_AUTH.logout_path):
            return HTTPMethod.POST
    if path in (FEATURE_TOGGLES.personal_path, FEATURE_TOGGLES.admin_path):
        return HTTPMethod.GET
    parent, _, key = path.rpartition("/")
    if parent == FEATURE_TOGGLES.admin_path and key:
        return HTTPMethod.PUT
    return None


def allows_data_route(path: str, method: str) -> bool:
    if path in (UI_ECONOMICS.comments_path, UI_ECONOMICS.yandex_comments_path):
        return method in (HTTPMethod.GET, HTTPMethod.PUT)
    if _under(path, UI_ECONOMICS.ozon_path):
        return _ozon_report(path, method)
    return _ozon_analyzer(path, method) or (
        method == HTTPMethod.GET
        and (
            path == UI_ECONOMICS.context_path
            or YANDEX_ECONOMICS_API.contains(path)
            or MARKETPLACE_READ_API.contains(path)
        )
    )


def requested_method(request: Request) -> str:
    if request.method != HTTPMethod.OPTIONS:
        return request.method
    methods = request.headers.getlist("access-control-request-method")
    return methods[0] if len(methods) == 1 else ""


def preflight(request: Request, method: str, origin: str | None) -> Response:
    headers = {
        part.strip().lower()
        for value in request.headers.getlist("access-control-request-headers")
        for part in value.split(",")
    }
    response_headers = {"Cache-Control": "no-store"}
    if origin is None or headers - UI_CORS.request_headers:
        return Response(status_code=HTTPStatus.FORBIDDEN, headers=response_headers)
    response_headers["Access-Control-Allow-Methods"] = method
    if headers:
        response_headers["Access-Control-Allow-Headers"] = ", ".join(sorted(headers))
    return Response(status_code=HTTPStatus.NO_CONTENT, headers=response_headers)


def cors_sender(send: Send, origin: str | None, *, is_preflight: bool) -> Send:
    async def send_with_cors(message: Message) -> None:
        if message["type"] == "http.response.start":
            headers = MutableHeaders(scope=message)
            vary = [part.strip() for value in headers.getlist("vary") for part in value.split(",")]
            names = ("Origin", "Access-Control-Request-Method", "Access-Control-Request-Headers")
            for name in names if is_preflight else names[:1]:
                if not any(part.lower() in ("*", name.lower()) for part in vary):
                    vary.append(name)
            headers["Vary"] = ", ".join(filter(None, vary))
            if origin is not None:
                headers["Access-Control-Allow-Origin"] = origin
                headers["Access-Control-Allow-Credentials"] = "true"
                if not is_preflight:
                    headers["Access-Control-Expose-Headers"] = UI_CORS.report_headers
        await send(message)

    return send_with_cors
