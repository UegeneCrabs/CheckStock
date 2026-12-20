from app.core.feature_toggles import FEATURE_TOGGLES
from app.dto.identity import User


def can_manage_feature_toggles(user: User) -> bool:
    # TODO: проверять роль администратора после добавления ролей.
    return user.is_active and user.id == FEATURE_TOGGLES.admin_user_id
