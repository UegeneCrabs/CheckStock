from collections.abc import Callable, Coroutine
from typing import Annotated

from fastapi import APIRouter, Path, Request, Response
from fastapi.routing import APIRoute
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from app.access.feature_toggles import can_manage_feature_toggles
from app.application.feature_toggles import UnknownFeatureToggle, UnknownFeatureToggleUsers
from app.core.constants import HTTPStatus, WebErrorCode
from app.core.feature_toggles import FEATURE_TOGGLES
from app.dto.feature_toggles import (
    AdminFeatureToggle,
    AdminFeatureToggles,
    PersonalFeatureToggles,
    ReplaceFeatureToggleUsers,
)
from app.web.dependencies import CurrentUserDependency, FeatureToggleServiceDependency


class FeatureToggleRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[object, object, Response]]:
        handler = super().get_route_handler()

        async def route(request: Request) -> Response:
            try:
                return await handler(request)
            except (SQLAlchemyError, OSError):
                raise HTTPException(
                    HTTPStatus.INTERNAL_SERVER_ERROR, WebErrorCode.FEATURE_TOGGLE_STORAGE_ERROR
                ) from None

        return route


class AdminFeatureToggleRoute(FeatureToggleRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[object, object, Response]]:
        handler = super().get_route_handler()

        async def route(request: Request) -> Response:
            if not can_manage_feature_toggles(request.state.user):
                raise HTTPException(HTTPStatus.FORBIDDEN, WebErrorCode.FORBIDDEN)
            try:
                return await handler(request)
            except HTTPException as error:
                if error.status_code != HTTPStatus.BAD_REQUEST or not isinstance(
                    error.__cause__, UnicodeDecodeError
                ):
                    raise
                raise HTTPException(HTTPStatus.UNPROCESSABLE_ENTITY, error.detail) from None

        return route


router = APIRouter(route_class=FeatureToggleRoute)
admin_router = APIRouter(prefix=FEATURE_TOGGLES.admin_path, route_class=AdminFeatureToggleRoute)


@router.get(FEATURE_TOGGLES.personal_path)
async def personal_feature_toggles(
    current_user: CurrentUserDependency, service: FeatureToggleServiceDependency
) -> PersonalFeatureToggles:
    return await service.personal(current_user.id)


@admin_router.get("")
async def list_feature_toggles(service: FeatureToggleServiceDependency) -> AdminFeatureToggles:
    return await service.admin()


@admin_router.put("/{key}")
async def replace_feature_toggle_users(
    key: Annotated[str, Path(pattern=FEATURE_TOGGLES.key_pattern)],
    command: ReplaceFeatureToggleUsers,
    service: FeatureToggleServiceDependency,
) -> AdminFeatureToggle:
    try:
        return await service.replace(key, command)
    except UnknownFeatureToggle:
        raise HTTPException(HTTPStatus.NOT_FOUND, WebErrorCode.NOT_FOUND) from None
    except UnknownFeatureToggleUsers:
        raise HTTPException(HTTPStatus.UNPROCESSABLE_ENTITY, "unknown_feature_toggle_users") from None


router.include_router(admin_router)
