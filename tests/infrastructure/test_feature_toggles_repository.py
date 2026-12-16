import asyncio
import os
import tempfile
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event
from unittest import IsolatedAsyncioTestCase, skipUnless
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import Delete, Insert, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection
from sqlalchemy.schema import CreateSchema

from app.access.security import Pbkdf2PasswordService
from app.application.feature_toggles import UnknownFeatureToggleUsers
from app.application.identity import IdentityService
from app.dto.identity import CreateUserCommand, UserActiveChange, UserId
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.database import Database
from app.infrastructure.feature_toggles_orm import FeatureToggleAssignmentRecord
from app.infrastructure.feature_toggles_repository import SqlAlchemyFeatureToggleRepository
from app.infrastructure.identity_repository import SqlAlchemyIdentityRepository, SqlAlchemyIdentityUnitOfWork
from app.infrastructure.orm import SessionRecord, UserRecord
from app.repositories import schema

POSTGRES_URL = os.environ.get("CHECKSTOCK_TEST_FEATURE_TOGGLES_POSTGRES_URL", "")
ASSIGNMENTS = table_for(FeatureToggleAssignmentRecord)
USERS = table_for(UserRecord)
SESSIONS = table_for(SessionRecord)


class ControlledWriteFailure(RuntimeError):
    pass


class FeatureToggleRepositoryTests(IsolatedAsyncioTestCase):
    database_url = ""

    async def asyncSetUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "feature-toggles.db"
        self.async_url = ""
        if self.database_url:
            await self.configure_postgres()
        else:
            self.sync_db = Database(self.path)
        self.addCleanup(self.sync_db.dispose)
        self.db = self.open_async_database()
        self.repo = SqlAlchemyFeatureToggleRepository(self.db)
        self.identity = IdentityService(
            unit_of_work_factory=lambda: SqlAlchemyIdentityUnitOfWork(self.sync_db.session_factory),
            password_service=Pbkdf2PasswordService(),
            session_ttl=timedelta(days=1),
        )

    async def configure_postgres(self):
        namespace = f"feature_toggles_test_{uuid4().hex}"
        migration_db = AsyncDatabase(url=self.database_url)
        try:
            async with migration_db.transaction(write=True) as connection:
                await connection.execute(CreateSchema(namespace))
        finally:
            await migration_db.close()
        target = make_url(self.database_url)
        self.async_url = target.update_query_dict({"search_path": namespace}).render_as_string(
            hide_password=False
        )
        options = target.query.get("options", "")
        sync_url = target.set(drivername="postgresql+psycopg").update_query_dict(
            {"options": f"{options} -c search_path={namespace}".strip()}
        )
        self.sync_db = Database(url=sync_url.render_as_string(hide_password=False))

    def open_async_database(self):
        database = AsyncDatabase(url=self.async_url, path=self.path)
        self.addAsyncCleanup(database.close)
        return database

    def initialize_schema(self, *, legacy=False):
        tables = (USERS, SESSIONS) if legacy else (USERS, SESSIONS, ASSIGNMENTS)
        schema.OrmBase.metadata.create_all(self.sync_db.engine, tables=tables)

    def create_user(self, number):
        return self.identity.create_user(
            CreateUserCommand(
                full_name=f"Пользователь {number}",
                login=f"user{number}",
                password_hash="fixture-hash",
                created_at=datetime(2026, 12, 11, tzinfo=UTC),
            )
        )

    def seed_users(self, *, legacy=False):
        self.initialize_schema(legacy=legacy)
        for number in range(1, 5):
            self.assertEqual(self.create_user(number), UserId(number))
        self.identity.set_active(UserActiveChange(user_id=4, is_active=False))

    async def assignments(self, key, *, repo=None):
        snapshot = await (repo or self.repo).admin_snapshot()
        return snapshot.assignments.get(key, ())

    async def count_assignments(self, key):
        async with self.db.transaction() as connection:
            return await connection.scalar(
                select(func.count()).select_from(ASSIGNMENTS).where(ASSIGNMENTS.c.feature_key == key)
            )

    @contextmanager
    def hold_after_delete(self):
        deleted = asyncio.Event()
        release = asyncio.Event()
        execute = AsyncConnection.execute

        async def hold(connection, statement, *args, **kwargs):
            result = await execute(connection, statement, *args, **kwargs)
            if connection.engine is self.db.engine and isinstance(statement, Delete):
                if statement.table.name == ASSIGNMENTS.name:
                    deleted.set()
                    await release.wait()
            return result

        with patch.object(AsyncConnection, "execute", hold):
            try:
                yield deleted, release
            finally:
                release.set()

    async def check_overlapping_replacements(self, initial):
        self.seed_users()
        writer = SqlAlchemyFeatureToggleRepository(self.open_async_database())
        if initial:
            await self.repo.replace_enabled_users("alpha", initial)

        with self.hold_after_delete() as (deleted, release):
            async with asyncio.timeout(10), asyncio.TaskGroup() as pending:
                first = pending.create_task(self.repo.replace_enabled_users("alpha", (2, 3)))
                await deleted.wait()
                second = pending.create_task(writer.replace_enabled_users("alpha", (3, 4)))
                done, _ = await asyncio.wait((second,), timeout=0.1)
                self.assertFalse(done, "Вторая замена завершилась до фиксации первой")
                release.set()

        self.assertEqual(first.result(), (2, 3))
        self.assertEqual(second.result(), (3, 4))
        self.assertEqual(await self.assignments("alpha"), (3, 4))

    # Тест-кейс: назначения читаются с нового подключения.
    # allureid: 946707d1-e2d3-4a16-9026-f49c54bc74a4
    async def test_persistence_with_new_connection(self):
        """Тест-кейс: новое подключение к той же БД. Ожидаются исходные назначения alpha и beta."""
        # Given
        self.seed_users()
        first_database = self.open_async_database()
        first_repo = SqlAlchemyFeatureToggleRepository(first_database)
        await first_repo.replace_enabled_users("alpha", (2,))
        await first_repo.replace_enabled_users("beta", (3,))
        await first_database.close()

        # When
        second_repo = SqlAlchemyFeatureToggleRepository(self.open_async_database())
        user_a = await second_repo.enabled_keys(2)
        user_b = await second_repo.enabled_keys(3)

        # Then
        self.assertEqual(user_a, frozenset({"alpha"}))
        self.assertEqual(user_b, frozenset({"beta"}))

    # Тест-кейс: снять одно из двух назначений.
    # allureid: a89d1c00-b2bb-41da-938c-fce09320f836
    async def test_remove_one_assignment(self):
        """Тест-кейс: снять флаг у A. Ожидается список [3] и выключенный флаг у A."""
        # Given
        self.seed_users()
        await self.repo.replace_enabled_users("alpha", (2, 3))

        # When
        await self.repo.replace_enabled_users("alpha", (3,))

        # Then
        self.assertEqual(await self.assignments("alpha"), (3,))
        self.assertNotIn("alpha", await self.repo.enabled_keys(2))

    # Тест-кейс: полностью заменить назначения одного флага.
    # allureid: 4bc86995-fa7c-4750-8847-1c059c666219
    async def test_replace_entire_list(self):
        """Тест-кейс: заменить alpha=[2] на [3]. Ожидается сохранённый список [3]."""
        # Given
        self.seed_users()
        await self.repo.replace_enabled_users("alpha", (2,))

        # When
        saved = await self.repo.replace_enabled_users("alpha", (3,))

        # Then
        self.assertEqual(saved, (3,))
        self.assertEqual(await self.assignments("alpha"), (3,))

    # Тест-кейс: очистить список назначений.
    # allureid: d93f5e68-c7fe-440d-9b03-bc728e5e8e55
    async def test_clear_all_assignments(self):
        """Тест-кейс: сохранить пустой список. Ожидается выключенная фича у A и B."""
        # Given
        self.seed_users()
        await self.repo.replace_enabled_users("alpha", (2, 3))

        # When
        saved = await self.repo.replace_enabled_users("alpha", ())

        # Then
        self.assertEqual(saved, ())
        self.assertEqual(await self.assignments("alpha"), ())
        self.assertNotIn("alpha", await self.repo.enabled_keys(2))
        self.assertNotIn("alpha", await self.repo.enabled_keys(3))

    # Тест-кейс: повторить тот же запрос на замену.
    # allureid: 461986de-547c-4970-a271-23aaa447d23c
    async def test_repeat_is_idempotent(self):
        """Тест-кейс: дважды сохранить [2,3]. Ожидаются оба успешных ответа и две строки."""
        # Given
        self.seed_users()

        # When
        first = await self.repo.replace_enabled_users("alpha", (2, 3))
        repeat = await self.repo.replace_enabled_users("alpha", (2, 3))

        # Then
        self.assertEqual(first, (2, 3))
        self.assertEqual(repeat, first)
        self.assertEqual(await self.count_assignments("alpha"), 2)

    # Тест-кейс: среди новых назначений есть неизвестный ID.
    # allureid: edc019be-82fe-4d04-9ff9-0238a5761a4b
    async def test_missing_user_preserves_existing_assignments(self):
        """Тест-кейс: заменить [2] на [3,9999]. Ожидаются предметная ошибка и исходный список [2]."""
        # Given
        self.seed_users()
        await self.repo.replace_enabled_users("alpha", (2,))

        # When
        with self.assertRaises(UnknownFeatureToggleUsers):
            await self.repo.replace_enabled_users("alpha", (3, 9999))

        # Then
        self.assertEqual(await self.assignments("alpha"), (2,))

    # Тест-кейс: повтор записи после отката частичного изменения.
    # allureid: da41d237-529d-498e-a0c2-b02a6e83198c
    async def test_failed_insert_rolls_back_delete_and_can_retry(self):
        """Тест-кейс: сбой после удаления. Ожидаются прежний список и успешный повтор."""
        # Given
        self.seed_users()
        await self.repo.replace_enabled_users("alpha", (2,))
        execute = AsyncConnection.execute
        deleted = False

        async def fail_after_delete(connection, statement, *args, **kwargs):
            nonlocal deleted
            if isinstance(statement, Insert) and statement.table.name == ASSIGNMENTS.name and deleted:
                raise ControlledWriteFailure("fixture insert failure")
            result = await execute(connection, statement, *args, **kwargs)
            if isinstance(statement, Delete) and statement.table.name == ASSIGNMENTS.name:
                deleted = True
            return result

        # When
        with patch.object(AsyncConnection, "execute", fail_after_delete):
            with self.assertRaises(ControlledWriteFailure):
                await self.repo.replace_enabled_users("alpha", (3,))
        after_failure = await self.assignments("alpha")
        await self.repo.replace_enabled_users("alpha", (3,))

        # Then
        self.assertEqual(after_failure, (2,))
        self.assertEqual(await self.assignments("alpha"), (3,))

    # Тест-кейс: новый пользователь появился после назначения флага другому.
    # allureid: 59b59701-84f0-4877-bb7e-eaa33c1228f4
    async def test_new_user_has_no_assignment(self):
        """Тест-кейс: создать пользователя после назначения флага A. Ожидается пустой список для новичка."""
        # Given
        self.seed_users()
        await self.repo.replace_enabled_users("alpha", (2,))

        # When
        new_user = self.create_user(5)

        # Then
        self.assertNotIn("alpha", await self.repo.enabled_keys(new_user.root))

    # Тест-кейс: identity удаляет пользователя с назначениями.
    # allureid: cc758c0e-f91e-45f7-afe7-b2a9d5998321
    async def test_identity_delete_cascades_to_assignments(self):
        """Тест-кейс: удалить A. Ожидаются отсутствие назначений A и сохранение назначения B."""
        # Given
        self.seed_users()
        await self.repo.replace_enabled_users("alpha", (2, 3))
        await self.repo.replace_enabled_users("beta", (2,))

        # When
        self.identity.delete_user(UserId(2))

        # Then
        self.assertEqual(await self.count_assignments("alpha"), 1)
        self.assertEqual(await self.count_assignments("beta"), 0)
        self.assertEqual(await self.assignments("alpha"), (3,))

    # Тест-кейс: деактивировать и повторно активировать пользователя с назначением.
    # allureid: c43895c0-7c80-4cf0-bec5-22a10673cb6d
    async def test_activation_changes_do_not_remove_assignments(self):
        """Тест-кейс: выключение и реактивация A. Ожидается сохранённое назначение на обеих стадиях."""
        # Given
        self.seed_users()
        await self.repo.replace_enabled_users("alpha", (2,))

        # When
        self.identity.set_active(UserActiveChange(user_id=2, is_active=False))
        after_deactivation = await self.assignments("alpha")
        self.identity.set_active(UserActiveChange(user_id=2, is_active=True))

        # Then
        self.assertEqual(after_deactivation, (2,))
        self.assertEqual(await self.assignments("alpha"), (2,))

    # Тест-кейс: назначить флаг неактивному пользователю.
    # allureid: 2f03234e-e303-4605-909d-3cf26c0f57f5
    async def test_inactive_user_can_have_an_assignment(self):
        """Тест-кейс: назначить флаг ID 4. Ожидаются строка назначения и прежняя неактивность."""
        # Given
        self.seed_users()

        # When
        await self.repo.replace_enabled_users("alpha", (4,))
        snapshot = await self.repo.admin_snapshot()

        # Then
        self.assertEqual(snapshot.assignments["alpha"], (4,))
        self.assertFalse(next(user.is_active for user in snapshot.users if user.id == 4))

    # Тест-кейс: создать схему с нуля.
    # allureid: 05931043-55b5-4bea-ba4b-b8f78c4a4b50
    async def test_create_schema_from_empty_database(self):
        """Тест-кейс: инициализация пустой БД. Ожидается рабочая таблица для назначений."""
        # Given
        self.assertFalse(self.path.exists())

        # When
        self.seed_users()
        await self.repo.replace_enabled_users("alpha", (2,))

        # Then
        self.assertEqual(await self.assignments("alpha"), (2,))

    # Тест-кейс: добавить таблицу к существующим пользователям и сессиям.
    # allureid: 39829c06-2edf-4bd0-a917-5b6ccd02bdd5
    async def test_add_assignment_table_to_existing_database(self):
        """Тест-кейс: прежние пользователи и сессия. Ожидается сохранение записей и доступность назначений."""
        # Given
        self.seed_users(legacy=True)
        user_before = self.identity.get_user(UserId(2))
        session = self.identity.start_session(UserId(2))

        # When
        self.initialize_schema()
        await self.repo.replace_enabled_users("alpha", (2,))

        # Then
        self.assertEqual(await self.assignments("alpha"), (2,))
        self.assertEqual(self.identity.get_user(UserId(2)), user_before)
        self.assertEqual(self.identity.user_for_token(session), user_before)

    # Тест-кейс: повторная инициализация с ранее сохранённым назначением.
    # allureid: 79bf6381-d595-414c-8641-812f30b73029
    async def test_reinitialize_keeps_assignments(self):
        """Тест-кейс: повторить инициализацию при alpha=[2]. Ожидается тот же список."""
        # Given
        self.seed_users()
        await self.repo.replace_enabled_users("alpha", (2,))

        # When
        self.initialize_schema()

        # Then
        self.assertEqual(await self.assignments("alpha"), (2,))

    # Тест-кейс: составной первичный ключ отклоняет повтор пары.
    # allureid: aae569ed-158f-4382-a903-c7b18d8a40b5
    async def test_database_rejects_duplicate_pair(self):
        """Тест-кейс: напрямую повторить alpha,2. Ожидается отказ и одна сохранённая строка."""
        # Given
        self.seed_users()
        await self.repo.replace_enabled_users("alpha", (2,))

        # When
        with self.assertRaises(IntegrityError):
            async with self.db.transaction(write=True) as connection:
                await connection.execute(ASSIGNMENTS.insert().values(feature_key="alpha", user_id=2))

        # Then
        self.assertEqual(await self.count_assignments("alpha"), 1)

    # Тест-кейс: внешний ключ не позволяет записать отсутствующего пользователя.
    # allureid: 5fa87bcc-0fbe-4e3d-b006-df5941cf19da
    async def test_database_rejects_orphan_assignment(self):
        """Тест-кейс: напрямую сохранить alpha,9999. Ожидается отказ и отсутствие строки."""
        # Given
        self.seed_users()

        # When
        with self.assertRaises(IntegrityError):
            async with self.db.transaction(write=True) as connection:
                await connection.execute(ASSIGNMENTS.insert().values(feature_key="alpha", user_id=9999))

        # Then
        self.assertEqual(await self.count_assignments("alpha"), 0)

    # Тест-кейс: две конкурентные записи для ранее пустого флага.
    # allureid: e3ae599f-a877-45e1-b17f-865972b3ceab
    async def test_same_flag_concurrency_without_existing_assignments(self):
        """Тест-кейс: пустой флаг и две записи. Ожидается последний целиком зафиксированный список."""
        # Given / When / Then
        await self.check_overlapping_replacements(())

    # Тест-кейс: две конкурентные записи для ранее назначенного флага.
    # allureid: 178c0970-08dc-47e7-a837-4b92b7935de9
    async def test_same_flag_concurrency_with_existing_assignments(self):
        """Тест-кейс: флаг с назначением и две записи. Ожидается последний целиком зафиксированный список."""
        # Given / When / Then
        await self.check_overlapping_replacements((4,))

    # Тест-кейс: два подключения записывают разные флаги.
    # allureid: 676ab20f-4742-4b84-8688-c75de12b2cb1
    async def test_concurrent_replacements_on_different_flags(self):
        """Тест-кейс: конкурентная запись alpha и beta. Ожидается сохранение обоих списков."""
        # Given
        self.seed_users()
        other = SqlAlchemyFeatureToggleRepository(self.open_async_database())

        # When
        await asyncio.gather(
            self.repo.replace_enabled_users("alpha", (2,)), other.replace_enabled_users("beta", (3,))
        )

        # Then
        self.assertEqual(await self.assignments("alpha"), (2,))
        self.assertEqual(await self.assignments("beta"), (3,))

    # Тест-кейс: независимое чтение во время неполной замены.
    # allureid: 808b6f9a-0069-40d3-ad1f-c9fddc7ab726
    async def test_read_concurrent_with_uncommitted_replacement(self):
        """Тест-кейс: чтение после удаления до commit. Ожидаются старое значение до commit и новое после."""
        # Given
        self.seed_users()
        await self.repo.replace_enabled_users("alpha", (2,))
        reader = SqlAlchemyFeatureToggleRepository(self.open_async_database())

        # When
        with self.hold_after_delete() as (deleted, release):
            async with asyncio.timeout(10), asyncio.TaskGroup() as pending:
                pending.create_task(self.repo.replace_enabled_users("alpha", (3,)))
                await deleted.wait()
                during_write = await self.assignments("alpha", repo=reader)
                release.set()

        # Then
        self.assertEqual(during_write, (2,))
        self.assertEqual(await self.assignments("alpha", repo=reader), (3,))

    # Тест-кейс: identity конкурирует с начавшимся назначением.
    # allureid: 5d0f370c-28a4-4349-a59e-5987dbefab66
    async def test_delete_waits_for_assignment_and_cascades(self):
        """Тест-кейс: запись началась первой. Ожидаются штатное удаление и каскадная очистка."""
        # Given
        self.seed_users()

        # When
        with self.hold_after_delete() as (deleted, release):
            async with asyncio.timeout(10), asyncio.TaskGroup() as pending:
                assigned = pending.create_task(self.repo.replace_enabled_users("alpha", (2,)))
                await deleted.wait()
                removed = pending.create_task(asyncio.to_thread(self.identity.delete_user, UserId(2)))
                done, _ = await asyncio.wait((removed,), timeout=0.1)
                self.assertFalse(done, "Удаление завершилось до фиксации назначения")
                release.set()

        # Then
        self.assertEqual(assigned.result(), (2,))
        self.assertIsNone(self.identity.get_user(UserId(2)))
        self.assertEqual(await self.count_assignments("alpha"), 0)

    # Тест-кейс: назначение конкурирует с начавшимся удалением пользователя.
    # allureid: d077452c-f89c-4b8d-8bfe-5b56efad2acc
    async def test_assignment_after_delete_preserves_previous_list(self):
        """Тест-кейс: удаление началось первым. Ожидается предметная ошибка и исходный alpha=[3]."""
        # Given
        self.seed_users()
        await self.repo.replace_enabled_users("alpha", (3,))
        removed = Event()
        release = Event()

        def delete_user():
            with self.sync_db.session_factory.begin() as session:
                SqlAlchemyIdentityRepository(session).delete_user(UserId(2))
                session.flush()
                removed.set()
                if not release.wait(5):
                    raise TimeoutError("Не получили разрешение зафиксировать удаление")

        async def assign_user():
            with self.assertRaises(UnknownFeatureToggleUsers):
                await self.repo.replace_enabled_users("alpha", (2,))

        # When
        async with asyncio.timeout(10), asyncio.TaskGroup() as pending:
            pending.create_task(asyncio.to_thread(delete_user))
            try:
                self.assertTrue(await asyncio.to_thread(removed.wait, 5))
                assigned = pending.create_task(assign_user())
                done, _ = await asyncio.wait((assigned,), timeout=0.1)
                self.assertFalse(done, "Назначение завершилось до фиксации удаления")
            finally:
                release.set()

        # Then
        self.assertIsNone(self.identity.get_user(UserId(2)))
        self.assertEqual(await self.assignments("alpha"), (3,))


@skipUnless(POSTGRES_URL, "CHECKSTOCK_TEST_FEATURE_TOGGLES_POSTGRES_URL is not configured")
class PostgresFeatureToggleRepositoryTests(FeatureToggleRepositoryTests):
    database_url = POSTGRES_URL
