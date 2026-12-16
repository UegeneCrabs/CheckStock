from datetime import UTC, datetime
from unittest import TestCase

from app.access.feature_toggles import can_manage_feature_toggles
from app.dto.identity import User


def user(user_id: int, *, active: bool = True) -> User:
    return User(
        id=user_id,
        is_active=active,
        full_name="Пользователь",
        login="user",
        created_at=datetime(2026, 12, 11, tzinfo=UTC),
    )


class FeatureToggleAccessTests(TestCase):
    # Тест-кейс: активный пользователь с ID 1.
    # allureid: 9f3a3c44-eed8-4bb4-9b7d-0b9203f154cf
    def test_active_admin_can_manage_toggles(self):
        """Тест-кейс: активный ID 1. Ожидается доступ к управлению."""
        # Given
        admin = user(1)

        # When
        allowed = can_manage_feature_toggles(admin)

        # Then
        self.assertTrue(allowed)

    # Тест-кейс: активный пользователь с ID 2.
    # allureid: 844cfe85-accd-4858-a914-f57830c32db9
    def test_ordinary_user_cannot_manage_toggles(self):
        """Тест-кейс: активный ID 2. Ожидается отказ в доступе."""
        # Given
        ordinary_user = user(2)

        # When
        allowed = can_manage_feature_toggles(ordinary_user)

        # Then
        self.assertFalse(allowed)

    # Тест-кейс: неактивный пользователь с ID 1.
    # allureid: 8e38574e-4f19-4be4-ac92-ad308910c441
    def test_inactive_admin_cannot_manage_toggles(self):
        """Тест-кейс: неактивный ID 1. Ожидается отказ в доступе."""
        # Given
        admin = user(1, active=False)

        # When
        allowed = can_manage_feature_toggles(admin)

        # Then
        self.assertFalse(allowed)
