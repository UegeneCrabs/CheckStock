from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True, slots=True, kw_only=True)
class FeatureToggleDefinition:
    key: str
    name: str
    description: str
    page: str


OZON_ECONOMICS_REACT_TOGGLE: Final = FeatureToggleDefinition(
    key="redirect_ozon_economics_to_react",
    name="Переключение юнит-экономики Ozon на React",
    description="Открывает анализатор Ozon и прямые ссылки на юнит-экономику Ozon в React для выбранных пользователей.",
    page="Юнит-экономика Ozon",
)


YANDEX_ECONOMICS_REACT_TOGGLE: Final = FeatureToggleDefinition(
    key="redirect_yandex_economics_to_react",
    name="Юнит-экономика Яндекс Маркета в React",
    description="Открывает страницу юнит-экономики Яндекс Маркета в React для выбранных пользователей.",
    page="Юнит-экономика Яндекс Маркета",
)


@dataclass(frozen=True, slots=True, kw_only=True)
class FeatureToggleConstants:
    key_pattern: str = r"^[a-z][a-z0-9_]{0,63}$"
    personal_path: str = "/api/ui/feature-toggles"
    admin_path: str = "/api/admin/feature-toggles"
    admin_user_id: int = 1
    definitions: tuple[FeatureToggleDefinition, ...] = (
        OZON_ECONOMICS_REACT_TOGGLE,
        YANDEX_ECONOMICS_REACT_TOGGLE,
    )


FEATURE_TOGGLES: Final = FeatureToggleConstants()
