from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from sqlalchemy import inspect, select

from app.infrastructure.async_database import AsyncDatabase
from app.infrastructure.database import Database
from app.infrastructure.orm import OrmBase
from app.infrastructure.ozon_list_revision import OzonListRevisionReader, RevisionUnavailable
from app.infrastructure.ozon_source_revisions import RevisionReport, source_revisions_ready
from app.repositories import schema

TABLES = {
    "ozon_procurement_prices",
    "ozon_procurement_daily",
    "ozon_procurement_recovery",
    "ozon_procurement_publications",
}
PRICE = dict(
    store_slug="tris",
    day="2026-12-17",
    product_id="2233",
    offer_id="0005",
    field="black_price",
    payload='{"amount":400}',
)
DAILY = dict(store_slug="tris", article="0005", day="2026-12-17", product_id="2233")
MAP = dict(
    token="one", day="2026-12-17", document_id="doc", sheet_id=2, checksum="sum", payload="[]", confirmed=0
)
OP = dict(operation="save", day="2026-12-17", payload="[]", created_at="2026-12-18", cancelled=0)


class SchemaTests(IsolatedAsyncioTestCase):
    database_url = ""

    def setUp(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "schema.sqlite"
        self.sync = Database(url=self.database_url) if self.database_url else Database(path)
        self.addCleanup(self.sync.engine.dispose)
        self.db = AsyncDatabase(url=self.database_url, path=path)
        self.addAsyncCleanup(self.db.close)
        self.reader = OzonListRevisionReader(self.db, None)
        self.tables = OrmBase.metadata.tables

    def initialize(self):
        with (
            patch.object(schema, "database_for_path", return_value=self.sync),
            patch.object(schema.core, "database_for_path", return_value=self.sync),
        ):
            schema.init_db()

    async def revision(self):
        return await self.reader.report_revision(RevisionReport.PROCUREMENT, ("tris",))

    def insert(self, name, **values):
        with self.sync.engine.begin() as conn:
            conn.execute(self.tables[name].insert(), values)

    def contents(self):
        with self.sync.engine.connect() as conn:
            return {name: conn.execute(select(self.tables[name])).all() for name in TABLES}

    def old_price(self):
        self.insert(
            "ozon_prices_daily",
            store_slug="tris",
            day=PRICE["day"],
            product_id="2233",
            offer_id="0005",
            first_payload="{}",
            last_payload="{}",
            complete=0,
            closed_at="closed",
        )

    def check_old(self):
        with self.sync.engine.connect() as conn:
            row = conn.execute(select(self.tables["ozon_prices_daily"])).one()
            self.assertEqual((row.first_payload, row.last_payload, row.closed_at), ("{}", "{}", "closed"))

    # Тест-кейс: Чистая установка
    # allureid: bd642cf8-e947-4805-ae19-13df2b38eba3
    async def test_install(self):
        """Тест-кейс: Чистая установка.
        Ожидается следующий результат. Хранилища и индексы созданы, изменение каждого вида входа наблюдаемо
        """
        # Given
        engine = self.sync.engine
        # When
        self.initialize()
        # Then
        self.assertTrue(TABLES.issubset(inspect(engine).get_table_names()))
        self.assertTrue(await source_revisions_ready(self.db))
        for table in TABLES:
            self.assertTrue(inspect(engine).get_indexes(table))

    # Тест-кейс: Обновление с v0.1.62
    # allureid: 21e150ed-b361-47d8-a59e-3ec38e0ecf0f
    async def test_upgrade(self):
        """Тест-кейс: Обновление с v0.1.62.
        Ожидается следующий результат. Добавлены отсутствующие структуры и отслеживание новых источников без массового обновления истории
        """
        # Given
        self.initialize()
        self.old_price()
        with self.sync.engine.begin() as conn:
            for name in TABLES:
                self.tables[name].drop(conn)
            conn.exec_driver_sql("UPDATE ozon_cache_source_revisions SET version=2 WHERE source='__policy__'")
        # When
        self.initialize()
        # Then
        self.check_old()
        self.assertTrue(await source_revisions_ready(self.db))
        before = await self.revision()
        self.insert("ozon_procurement_prices", **PRICE)
        self.assertNotEqual(before, await self.revision())

    # Тест-кейс: Повторная инициализация
    # allureid: 6121d80a-68ad-449e-9fba-981a67011ec6
    async def test_repeat(self):
        """Тест-кейс: Повторная инициализация.
        Ожидается следующий результат. Повтор безопасен для данных, индексов и триггеров
        """
        # Given
        self.initialize()
        self.insert("ozon_procurement_prices", **PRICE, conflict_at="2026-12-17T19:00:00+03:00")
        self.insert("ozon_procurement_recovery", **OP)
        self.insert("ozon_procurement_publications", **MAP)
        self.insert("ozon_procurement_publications", **(MAP | dict(token="two")))
        before = self.contents()
        rev = await self.revision()
        # When
        self.initialize()
        # Then
        self.assertEqual(self.contents(), before)
        self.assertEqual(rev, await self.revision())
        self.assertTrue(await source_revisions_ready(self.db))

    # Тест-кейс: Совместимость при отключении
    # allureid: bea51606-7e4d-4810-b28c-28c3be44a266
    async def test_legacy(self):
        """Тест-кейс: Совместимость при отключении.
        Ожидается следующий результат. Обе версии читают штатные данные, отдельные подтверждения не исчезают
        """
        # Given
        self.initialize()
        self.old_price()
        self.insert("ozon_procurement_prices", **PRICE)
        self.insert("ozon_procurement_publications", **MAP)
        before = self.contents()
        # When
        self.check_old()
        await self.reader.report_revision(RevisionReport.HISTORY, ("tris",))
        # Then
        self.assertEqual(self.contents(), before)

    # Тест-кейс: Откат порции
    # allureid: 3c6df3ce-0ed8-443d-b6ee-fbeab1518cef
    async def test_rollback(self):
        """Тест-кейс: Откат порции.
        Ожидается следующий результат. Ни одного частично видимого изменения
        """
        # Given
        self.initialize()
        before = await self.revision()
        # When
        with self.assertRaises(RuntimeError):
            async with self.db.transaction(write=True) as conn:
                await conn.execute(self.tables["ozon_procurement_prices"].insert(), PRICE)
                raise RuntimeError
        # Then
        self.assertEqual(await self.revision(), before)
        self.assertFalse(any(self.contents().values()))

    # Тест-кейс: Ревизия цены
    # allureid: 9f127065-23eb-4ee1-8123-0a87f933b438
    async def test_price(self):
        """Тест-кейс: Ревизия цены.
        Ожидается следующий результат. Первое чтение нестабильно, второе даёт 400
        """
        # Given
        self.initialize()
        before = await self.revision()
        # When
        self.insert("ozon_procurement_prices", **PRICE)
        # Then
        after = await self.revision()
        self.assertNotEqual(before, after)
        self.assertEqual(after, await self.revision())

    # Тест-кейс: Ревизия конфликта
    # allureid: debf54a9-9676-416f-9744-a2da1c6fdd9f
    async def test_conflict(self):
        """Тест-кейс: Ревизия конфликта.
        Ожидается следующий результат. Перечитывание исключает F и L из первой публикации
        """
        # Given
        self.initialize()
        self.insert("ozon_procurement_prices", **PRICE)
        before = await self.revision()
        # When
        with self.sync.engine.begin() as conn:
            conn.execute(
                self.tables["ozon_procurement_prices"]
                .update()
                .values(conflict_at="2026-12-17T19:00:00+03:00")
            )
        # Then
        after = await self.revision()
        self.assertNotEqual(before, after)
        self.assertEqual(after, await self.revision())

    # Тест-кейс: Ревизия основания H
    # allureid: b0466c62-aa9b-443f-b1ac-234163c513bf
    async def test_buyout(self):
        """Тест-кейс: Ревизия основания H.
        Ожидается следующий результат. При стабильном чтении H = 80, устаревший пропуск не публикуется
        """
        # Given
        self.initialize()
        before = await self.revision()
        # When
        self.insert("ozon_procurement_daily", **DAILY, buyout_payload='{"buyout":80}')
        # Then
        after = await self.revision()
        self.assertNotEqual(before, after)
        self.assertEqual(after, await self.revision())

    # Тест-кейс: Ревизия восстановления
    # allureid: 0ff2eed2-9555-4735-b41d-5267ab167499
    async def test_recovery(self):
        """Тест-кейс: Ревизия восстановления.
        Ожидается следующий результат. Применение и допустимая отмена по отдельности меняют ревизию
        """
        # Given
        self.initialize()
        before = await self.revision()
        # When
        self.insert("ozon_procurement_recovery", **OP)
        # Then
        after = await self.revision()
        self.assertNotEqual(before, after)
        self.assertEqual(after, await self.revision())
        with self.sync.engine.begin() as conn:
            conn.execute(self.tables["ozon_procurement_recovery"].update().values(cancelled=1))
        self.assertNotEqual(after, await self.revision())

    # Тест-кейс: Изменение настройки
    # allureid: 5594af5f-5300-47a0-a128-f8741935cf7a
    async def test_setting(self):
        """Тест-кейс: Изменение настройки.
        Ожидается следующий результат. Перечитывание учитывает смену ревизии и сохраняет исторические 73%
        """
        # Given
        self.initialize()
        before = await self.revision()
        # When
        self.insert(
            "ozon_cabinet_settings",
            store_slug="tris",
            revision=1,
            payload='{"default":90}',
            updated_at="2026-12-18",
            updated_by="ops",
        )
        # Then
        after = await self.revision()
        self.assertNotEqual(before, after)
        self.assertEqual(after, await self.revision())

    # Тест-кейс: Независимость отчётных ревизий
    # allureid: 55caaced-181d-41f8-9a4a-34029a4d6a21
    async def test_independence(self):
        """Тест-кейс: Независимость отчётных ревизий.
        Ожидается следующий результат. Только входы меняют ревизию снабжения. Журнал публикации не запускает перечитывание
        """
        # Given
        self.initialize()
        reports = (RevisionReport.PROFIT, RevisionReport.HISTORY)
        before = [await self.reader.report_revision(r, ("tris",)) for r in reports]
        # When
        self.insert("ozon_procurement_prices", **PRICE)
        rev = await self.revision()
        self.insert("ozon_procurement_publications", **MAP)
        with self.sync.engine.begin() as conn:
            conn.execute(self.tables["ozon_procurement_publications"].update().values(confirmed=1))
        # Then
        self.assertEqual(await self.revision(), rev)
        self.assertEqual(before, [await self.reader.report_revision(r, ("tris",)) for r in reports])

    # Тест-кейс: Недоступны счётчики
    # allureid: 7ba60732-fbf1-48d7-a07a-461f20a48107
    async def test_unavailable(self):
        """Тест-кейс: Недоступны счётчики.
        Ожидается следующий результат. Ошибка без небезопасной публикации
        """
        # Given
        self.initialize()
        with self.sync.engine.begin() as conn:
            conn.exec_driver_sql("DELETE FROM ozon_cache_source_revisions WHERE source='__policy__'")
        # When
        with self.assertRaises(RevisionUnavailable):
            await self.revision()
        # Then
        self.assertFalse(await source_revisions_ready(self.db))
