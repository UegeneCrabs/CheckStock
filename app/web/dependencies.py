from typing import Annotated

from fastapi import Depends, Request

from app.application.feature_toggles import FeatureToggleService
from app.application.identity import IdentityService
from app.application.stock import StockMovementService
from app.container import ApplicationContainer, feature_toggle_service
from app.dto.identity import User
from app.infrastructure.async_resources import AsyncResources


def get_container(request: Request) -> ApplicationContainer:
    return request.app.state.container


def get_identity_service(
    container: Annotated[ApplicationContainer, Depends(get_container)],
) -> IdentityService:
    return container.identity


def get_current_user(request: Request) -> User:
    return request.state.user


def get_async_resources(request: Request) -> AsyncResources:
    return request.app.state.async_resources


def get_feature_toggle_service(
    resources: Annotated[AsyncResources, Depends(get_async_resources)],
) -> FeatureToggleService:
    return feature_toggle_service(resources.database)


def get_stock_movement_service(
    container: Annotated[ApplicationContainer, Depends(get_container)],
) -> StockMovementService:
    return container.stock


ContainerDependency = Annotated[ApplicationContainer, Depends(get_container)]
IdentityServiceDependency = Annotated[IdentityService, Depends(get_identity_service)]
CurrentUserDependency = Annotated[User, Depends(get_current_user)]
AsyncResourcesDependency = Annotated[AsyncResources, Depends(get_async_resources)]
FeatureToggleServiceDependency = Annotated[FeatureToggleService, Depends(get_feature_toggle_service)]
StockMovementServiceDependency = Annotated[
    StockMovementService,
    Depends(get_stock_movement_service),
]
