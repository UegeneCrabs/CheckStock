from fastapi import Request
from fastapi.responses import RedirectResponse
from sqlalchemy.exc import SQLAlchemyError

from app.container import feature_toggle_service
from app.core.constants import UI_ECONOMICS, HTTPStatus
from app.core.feature_toggles import FeatureToggleDefinition
from app.infrastructure.async_database import AsyncDatabase


async def redirect_to_react(
    request: Request,
    database: AsyncDatabase,
    user_id: int,
    origin: str | None,
    *,
    toggle: FeatureToggleDefinition,
) -> RedirectResponse | None:
    if (
        not origin
        or request.query_params.get(UI_ECONOMICS.legacy_view_param) == UI_ECONOMICS.legacy_view_value
    ):
        return None

    try:
        flags = await feature_toggle_service(database).personal(user_id)
    except (SQLAlchemyError, OSError):
        return None

    if not any(flag.key == toggle.key and flag.enabled for flag in flags.toggles):
        return None

    query = request.url.query
    target = origin + request.url.path + (f"?{query}" if query else "")
    return RedirectResponse(
        target, status_code=HTTPStatus.FOUND, headers={"Cache-Control": "private, no-store"}
    )
