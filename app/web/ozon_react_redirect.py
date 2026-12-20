from fastapi import Request
from fastapi.responses import RedirectResponse

from app.core.feature_toggles import OZON_ECONOMICS_REACT_TOGGLE
from app.infrastructure.async_database import AsyncDatabase
from app.web.react_redirect import redirect_to_react


async def redirect_ozon_to_react(
    request: Request,
    database: AsyncDatabase,
    user_id: int,
    origin: str | None,
) -> RedirectResponse | None:
    return await redirect_to_react(request, database, user_id, origin, toggle=OZON_ECONOMICS_REACT_TOGGLE)
