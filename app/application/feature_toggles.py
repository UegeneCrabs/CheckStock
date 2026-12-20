from __future__ import annotations

import re
from typing import TYPE_CHECKING

from app.core.feature_toggles import FEATURE_TOGGLES, FeatureToggleDefinition
from app.dto.feature_toggles import (
    AdminFeatureToggle,
    AdminFeatureToggles,
    FeatureToggleValue,
    PersonalFeatureToggles,
    ReplaceFeatureToggleUsers,
)

if TYPE_CHECKING:
    from app.application.ports import FeatureToggleRepository


class UnknownFeatureToggle(LookupError):
    pass


class UnknownFeatureToggleUsers(LookupError):
    pass


class FeatureToggleService:
    def __init__(
        self, repository: FeatureToggleRepository, definitions: tuple[FeatureToggleDefinition, ...]
    ) -> None:
        self._repository = repository
        self._definitions: dict[str, FeatureToggleDefinition] = {}
        for definition in definitions:
            key = definition.key
            if re.fullmatch(FEATURE_TOGGLES.key_pattern, key) is None:
                raise ValueError(f"Invalid feature toggle key: {key!r}")
            if key in self._definitions:
                raise ValueError(f"Duplicate feature toggle key: {key!r}")
            self._definitions[key] = definition

    async def personal(self, user_id: int) -> PersonalFeatureToggles:
        if not self._definitions:
            return PersonalFeatureToggles(toggles=())
        enabled = await self._repository.enabled_keys(user_id)
        return PersonalFeatureToggles(
            toggles=tuple(FeatureToggleValue(key=key, enabled=key in enabled) for key in self._definitions)
        )

    async def admin(self) -> AdminFeatureToggles:
        snapshot = await self._repository.admin_snapshot()
        return AdminFeatureToggles(
            users=snapshot.users,
            toggles=tuple(
                _admin_view(definition, snapshot.assignments.get(key, ()))
                for key, definition in self._definitions.items()
            ),
        )

    async def replace(self, key: str, command: ReplaceFeatureToggleUsers) -> AdminFeatureToggle:
        definition = self._definitions.get(key)
        if definition is None:
            raise UnknownFeatureToggle(key)
        user_ids = await self._repository.replace_enabled_users(key, command.enabled_user_ids)
        return _admin_view(definition, user_ids)


def _admin_view(definition: FeatureToggleDefinition, user_ids: tuple[int, ...]) -> AdminFeatureToggle:
    return AdminFeatureToggle(
        key=definition.key,
        name=definition.name,
        description=definition.description,
        page=definition.page,
        enabled_user_ids=user_ids,
    )
