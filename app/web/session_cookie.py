from datetime import timedelta
from urllib.parse import urlsplit

from pydantic import ValidationError
from starlette.requests import Request
from starlette.responses import Response

from app.access.auth import SESSION_COOKIE, SESSION_TTL_DAYS
from app.config import settings
from app.dto.identity import SessionToken

SESSION_MAX_AGE = timedelta(days=SESSION_TTL_DAYS) // timedelta(seconds=1)


def matches_origin_host(request: Request, origin: str) -> bool:
    return request.headers.getlist("host") == [urlsplit(origin).netloc]


def session_token(request: Request) -> SessionToken | None:
    try:
        return SessionToken(value=request.cookies.get(SESSION_COOKIE, ""))
    except ValidationError:
        return None


def _secure(request: Request) -> bool:
    origin = settings.browser_api_origin
    return (
        settings.session_cookie_secure
        or request.url.scheme == "https"
        or bool(settings.ui_origin and origin.startswith("https://") and matches_origin_host(request, origin))
    )


def set_session_cookie(request: Request, response: Response, token: SessionToken) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token.value,
        httponly=True,
        secure=_secure(request),
        samesite="lax",
        max_age=SESSION_MAX_AGE,
        path="/",
    )


def delete_session_cookie(request: Request, response: Response) -> None:
    response.delete_cookie(
        SESSION_COOKIE,
        httponly=True,
        secure=_secure(request),
        samesite="lax",
        path="/",
    )
