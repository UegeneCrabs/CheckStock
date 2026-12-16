from collections.abc import Mapping
from dataclasses import dataclass
from typing import Annotated

from pydantic import Field, field_validator

from app.dto.common import DtoModel

PositiveUserId = Annotated[int, Field(strict=True, gt=0)]


class ReplaceFeatureToggleUsers(DtoModel):
    enabled_user_ids: tuple[PositiveUserId, ...]

    @field_validator("enabled_user_ids")
    @classmethod
    def unique_users(cls, user_ids: tuple[int, ...]) -> tuple[int, ...]:
        if len(set(user_ids)) != len(user_ids):
            raise ValueError("IDs must be unique")
        return user_ids


class FeatureToggleValue(DtoModel):
    key: str
    enabled: bool


class PersonalFeatureToggles(DtoModel):
    toggles: tuple[FeatureToggleValue, ...]


class FeatureToggleUser(DtoModel):
    id: int
    full_name: str
    login: str
    is_active: bool


class AdminFeatureToggle(DtoModel):
    key: str
    name: str
    description: str
    page: str
    enabled_user_ids: tuple[int, ...]


class AdminFeatureToggles(DtoModel):
    users: tuple[FeatureToggleUser, ...]
    toggles: tuple[AdminFeatureToggle, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class FeatureToggleAdminSnapshot:
    users: tuple[FeatureToggleUser, ...]
    assignments: Mapping[str, tuple[int, ...]]
