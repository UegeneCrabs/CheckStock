from dataclasses import replace
from unittest import IsolatedAsyncioTestCase

from app.application.feature_toggles import FeatureToggleService, UnknownFeatureToggle
from app.core.feature_toggles import FeatureToggleDefinition
from app.dto.feature_toggles import FeatureToggleAdminSnapshot, ReplaceFeatureToggleUsers


def definition(key):
    return FeatureToggleDefinition(key=key, name="Фича", description="Описание фичи", page="Раздел")


class AssignmentMemory:
    def __init__(self, assignments=None):
        self.assignments = assignments or {}
        self.fail_writes = False

    async def enabled_keys(self, user_id):
        return frozenset(key for key, user_ids in self.assignments.items() if user_id in user_ids)

    async def admin_snapshot(self):
        return FeatureToggleAdminSnapshot(users=(), assignments=self.assignments.copy())

    async def replace_enabled_users(self, key, user_ids):
        if self.fail_writes:
            raise RuntimeError("write failed")
        self.assignments[key] = user_ids
        return self.assignments[key]


class FeatureToggleServiceTests(IsolatedAsyncioTestCase):
    # Тест-кейс: пустой реестр.
    # allureid: 8dc2ea16-c237-4738-825b-4fbce7520868
    async def test_empty_registry(self):
        """Тест-кейс: определения отсутствуют. Ожидается пустой каталог."""
        # Given
        flags = ()

        # When
        result = await FeatureToggleService(AssignmentMemory(), flags).admin()

        # Then
        self.assertEqual(result.toggles, ())

    # Тест-кейс: два определения с одинаковым ключом.
    # allureid: c2b52d7b-ab0f-4fbc-a719-1a4cb589812d
    async def test_duplicate_keys(self):
        """Тест-кейс: дубли ключа alpha. Ожидается отказ регистрации."""
        # Given
        flags = (definition("alpha"), definition("alpha"))

        # When / Then
        with self.assertRaises(ValueError):
            FeatureToggleService(AssignmentMemory(), flags)

    # Тест-кейс: переименование флага с сохранением ключа.
    # allureid: 77364a52-bd22-416b-a76c-c2175064c343
    async def test_editing_metadata_preserves_existing_assignment(self):
        """Тест-кейс: изменены название и описание. Ожидается ключ alpha_2 и включение флага."""
        # Given
        original = definition("alpha_2")
        port = AssignmentMemory({"alpha_2": (2,)})

        # When
        edited = replace(original, name="Новое название", description="Новое описание")
        service = FeatureToggleService(port, (edited,))
        catalog = await service.admin()
        values = await service.personal(2)

        # Then
        self.assertEqual([flag.key for flag in catalog.toggles], ["alpha_2"])
        self.assertEqual([(flag.key, flag.enabled) for flag in values.toggles], [("alpha_2", True)])

    # Тест-кейс: флаг назначен одному пользователю.
    # allureid: c974e0f3-43e6-4ebd-a746-3f2e64bfc0d6
    async def test_personal_values(self):
        """Тест-кейс: alpha назначен A. Ожидается true для A и false для B."""
        # Given
        service = FeatureToggleService(AssignmentMemory({"alpha": (2,)}), (definition("alpha"),))

        # When
        assigned = await service.personal(2)
        unassigned = await service.personal(3)

        # Then
        self.assertEqual([(flag.key, flag.enabled) for flag in assigned.toggles], [("alpha", True)])
        self.assertEqual([(flag.key, flag.enabled) for flag in unassigned.toggles], [("alpha", False)])

    # Тест-кейс: по удалённому определению осталось назначение.
    # allureid: 6e2567aa-23b4-47a6-9005-370bb116bf6a
    async def test_ignores_assignments_to_old_keys(self):
        """Тест-кейс: в БД остался удалённый флаг. Ожидаются только зарегистрированные ключи."""
        # Given
        service = FeatureToggleService(AssignmentMemory({"removed": (2,)}), (definition("alpha"),))

        # When
        result = await service.personal(2)

        # Then
        self.assertEqual([(flag.key, flag.enabled) for flag in result.toggles], [("alpha", False)])

    # Тест-кейс: ID 1 не получает флаги автоматически.
    # allureid: 018d6cd4-f727-4393-8f72-9b397b0cf9aa
    async def test_admin_requires_assignment(self):
        """Тест-кейс: ID 1 отсутствует в назначениях. Ожидается alpha:false."""
        # Given
        service = FeatureToggleService(AssignmentMemory(), (definition("alpha"),))

        # When
        result = await service.personal(1)

        # Then
        self.assertEqual([(flag.key, flag.enabled) for flag in result.toggles], [("alpha", False)])

    # Тест-кейс: замена назначений неизвестного флага.
    # allureid: cfca178e-2dbb-4ab3-9d66-341082b55de2
    async def test_unknown_flag_leaves_previous_assignments(self):
        """Тест-кейс: сохранить missing. Ожидается предметная ошибка и исходный alpha."""
        # Given
        service = FeatureToggleService(AssignmentMemory({"alpha": (2,)}), (definition("alpha"),))

        # When
        with self.assertRaises(UnknownFeatureToggle):
            await service.replace("missing", ReplaceFeatureToggleUsers(enabled_user_ids=(3,)))

        # Then
        result = await service.admin()
        self.assertEqual([(flag.key, flag.enabled_user_ids) for flag in result.toggles], [("alpha", (2,))])

    # Тест-кейс: замена назначений затрагивает один флаг.
    # allureid: e6b0c6c3-87b5-4c9f-b93d-ad0352350fc9
    async def test_updates_only_one_flag(self):
        """Тест-кейс: заменить alpha с A на B. Ожидаются alpha=[3] и исходный beta=[2]."""
        # Given
        port = AssignmentMemory({"alpha": (2,), "beta": (2,)})
        service = FeatureToggleService(port, (definition("alpha"), definition("beta")))

        # When
        saved = await service.replace("alpha", ReplaceFeatureToggleUsers(enabled_user_ids=(3,)))
        result = await service.admin()

        # Then
        self.assertEqual((saved.key, saved.enabled_user_ids), ("alpha", (3,)))
        self.assertEqual(
            [(flag.key, flag.enabled_user_ids) for flag in result.toggles], [("alpha", (3,)), ("beta", (2,))]
        )

    # Тест-кейс: хранилище не завершило запись.
    # allureid: 3456ef53-d80e-41e7-a67b-1a54c721feae
    async def test_write_failure_is_not_confirmed(self):
        """Тест-кейс: порт отклоняет запись. Ожидается ошибка и исходные назначения."""
        # Given
        port = AssignmentMemory({"alpha": (2,)})
        port.fail_writes = True
        service = FeatureToggleService(port, (definition("alpha"),))

        # When
        with self.assertRaisesRegex(RuntimeError, "write failed"):
            await service.replace("alpha", ReplaceFeatureToggleUsers(enabled_user_ids=(3,)))

        # Then
        result = await service.admin()
        self.assertEqual(result.toggles[0].enabled_user_ids, (2,))


def registry_key_test(scenario, key, accepted):
    async def test(self):
        # Given
        flags = (definition(key),)

        # When / Then
        if accepted:
            service = FeatureToggleService(AssignmentMemory(), flags)
            result = await service.admin()
            self.assertEqual([flag.key for flag in result.toggles], [key])
        else:
            with self.assertRaises(ValueError):
                FeatureToggleService(AssignmentMemory(), flags)

    expected = "ключ принимается без изменений" if accepted else "ключ отклоняется"
    test.__doc__ = f"Тест-кейс: {scenario}. Ожидается, что {expected}."
    return test


REGISTRY_KEYS = (
    # Тест-кейс: минимальная длина ключа.
    # allureid: cdef1bf0-4eda-4cfd-b8b1-e3f9b65c4c9b
    ("minimal_length", "минимальная длина ключа", "a", True),
    # Тест-кейс: максимальная длина ключа.
    # allureid: fb59d785-d32e-4dfe-9d33-364bcdf807c8
    ("maximal_length", "максимальная длина ключа", "a" * 64, True),
    # Тест-кейс: длина ключа выше предела.
    # allureid: 4df69041-1bf5-4a2a-adc4-f59c7e580d0c
    ("exceeds_length", "длина ключа выше предела", "a" * 65, False),
    # Тест-кейс: пустой ключ.
    # allureid: c402ac54-e2d5-4053-a1a6-7bea8805c334
    ("empty", "пустой ключ", "", False),
    # Тест-кейс: первый символ ключа не буква.
    # allureid: d7fddf5c-f1b9-48b9-bdc9-54b7f4123452
    ("first_character", "первый символ ключа не буква", "1alpha", False),
    # Тест-кейс: недопустимый символ внутри ключа.
    # allureid: e439ba79-dec9-4bfb-a125-6fc48cf0f7de
    ("inner_character", "недопустимый символ внутри ключа", "al-pha", False),
)

for name, scenario, key, accepted in REGISTRY_KEYS:
    setattr(
        FeatureToggleServiceTests, f"test_registry_key_{name}", registry_key_test(scenario, key, accepted)
    )
