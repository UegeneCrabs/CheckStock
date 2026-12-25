from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, RedirectResponse

from app.access.sections import landing_path
from app.dto.identity import Credentials, UserId
from app.web.dependencies import IdentityServiceDependency
from app.web.session_cookie import delete_session_cookie, session_token, set_session_cookie
from app.web.templating import fill_template

router = APIRouter()

type LoginResponse = HTMLResponse | RedirectResponse


@router.get("/login", response_class=HTMLResponse, response_model=None)
async def login_form(request: Request, identities: IdentityServiceDependency) -> LoginResponse:
    token = session_token(request)
    user = await run_in_threadpool(identities.user_for_token, token) if token is not None else None
    if user is not None:
        return RedirectResponse(landing_path(user), status_code=303)
    return HTMLResponse(fill_template("auth/login.html", error=""))


@router.post("/login", response_class=HTMLResponse, response_model=None)
async def login_submit(
    request: Request,
    credentials: Annotated[Credentials, Form()],
    identities: IdentityServiceDependency,
) -> LoginResponse:
    user = await run_in_threadpool(identities.authenticate, credentials)
    if user is None:
        page = fill_template(
            "auth/login.html",
            error='<p class="login-error">Неверный логин или пароль</p>',
        )
        return HTMLResponse(page, status_code=401)

    token = await run_in_threadpool(identities.start_session, UserId(user.id))
    response = RedirectResponse(landing_path(user), status_code=303)
    set_session_cookie(request, response, token)
    return response


@router.get("/logout")
async def logout(
    request: Request,
    identities: IdentityServiceDependency,
) -> RedirectResponse:
    token = session_token(request)
    if token is not None:
        await run_in_threadpool(identities.end_session, token)
    response = RedirectResponse("/login", status_code=303)
    delete_session_cookie(request, response)
    return response
