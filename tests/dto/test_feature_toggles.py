from unittest import TestCase

from pydantic import ValidationError

from app.dto.feature_toggles import ReplaceFeatureToggleUsers


class ReplaceFeatureToggleUsersTests(TestCase):
    # Тест-кейс: корректный список целых ID.
    # allureid: 28157445-f9f8-48bc-80d8-d26bb57715bc
    def test_valid_list(self):
        """Тест-кейс: два целых ID. Ожидается принятие обоих ID."""
        # Given
        payload = {"enabled_user_ids": [2, 3]}

        # When
        command = ReplaceFeatureToggleUsers.model_validate(payload)

        # Then
        self.assertEqual(command.enabled_user_ids, (2, 3))

    # Тест-кейс: пустой список ID.
    # allureid: 2efba57c-7a7f-467a-a169-2019f18eca4a
    def test_empty_list(self):
        """Тест-кейс: пустой список. Ожидается принятие пустого списка."""
        # Given
        payload = {"enabled_user_ids": []}

        # When
        command = ReplaceFeatureToggleUsers.model_validate(payload)

        # Then
        self.assertEqual(command.enabled_user_ids, ())


def invalid_payload_test(scenario, payload):
    def test(self):
        # Given
        data = payload

        # When / Then
        with self.assertRaises(ValidationError):
            ReplaceFeatureToggleUsers.model_validate(data)

    test.__doc__ = f"Тест-кейс: {scenario}. Ожидается ошибка валидации."
    return test


INVALID_PAYLOADS = (
    # Тест-кейс: строковый ID.
    # allureid: 228c3571-7c5e-4672-8640-2984ba8747f8
    ("string_id", "строковый ID", {"enabled_user_ids": ["2"]}),
    # Тест-кейс: логический ID.
    # allureid: 04f69aae-d58d-4696-82e2-b65e6ac14508
    ("boolean_id", "логический ID", {"enabled_user_ids": [True]}),
    # Тест-кейс: дробный ID.
    # allureid: 237e1fbe-0e0c-4253-bb5f-eb821607b922
    ("fractional_id", "дробный ID", {"enabled_user_ids": [2.5]}),
    # Тест-кейс: нулевой ID.
    # allureid: e13a83fb-01b0-4701-a825-b7c8e64ed8b5
    ("zero_id", "нулевой ID", {"enabled_user_ids": [0]}),
    # Тест-кейс: отрицательный ID.
    # allureid: cb53123e-7f26-420d-81ec-aa60135394bc
    ("negative_id", "отрицательный ID", {"enabled_user_ids": [-2]}),
    # Тест-кейс: повтор ID.
    # allureid: 094a55ac-e667-4220-8d27-b1969d8af446
    ("duplicate_id", "повтор ID", {"enabled_user_ids": [2, 2]}),
    # Тест-кейс: null внутри списка ID.
    # allureid: bec34a14-3c9e-45d5-97dc-da1230d198d7
    ("null_id", "null внутри списка", {"enabled_user_ids": [None]}),
    # Тест-кейс: null вместо списка ID.
    # allureid: 9edc450e-8442-47f9-81cd-2764848d7481
    ("null_list", "null вместо списка", {"enabled_user_ids": None}),
    # Тест-кейс: поле отсутствует.
    # allureid: c654b9b7-3a95-4efc-83fd-8d488ea4dda8
    ("missing_field", "поле отсутствует", {}),
    # Тест-кейс: лишнее поле рядом со списком ID.
    # allureid: dbaecb3d-127b-49b8-a72a-cebf1fbebf36
    ("extra_field", "лишнее поле", {"enabled_user_ids": [2], "user_id": 3}),
    # Тест-кейс: скаляр вместо списка ID.
    # allureid: 2132a5c1-a792-4d02-9c4c-be103928ab44
    ("scalar", "скаляр вместо списка", {"enabled_user_ids": 2}),
)

for name, scenario, payload in INVALID_PAYLOADS:
    setattr(ReplaceFeatureToggleUsersTests, f"test_invalid_{name}", invalid_payload_test(scenario, payload))
