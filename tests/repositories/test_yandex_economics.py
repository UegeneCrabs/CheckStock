import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sqlalchemy import event, select

from app.infrastructure.async_read_models import AsyncReadConnection
from app.infrastructure.database import Database
from app.infrastructure.read_context import repository_read_scope
from app.infrastructure.yandex_economics_orm import yandex_economics_settings as settings_table
from app.repositories import yandex_economics
from tests.web.api import test_yandex_unit_economics_v2 as v2


class CalculationSettingsTests(unittest.IsolatedAsyncioTestCase):
    # Тест-кейс: Настройки расчёта изолированы по кабинету и артикулу.
    # allureid: 2ed05c72-d45a-45fd-b818-7293dc5c8e54
    async def test_calculation_settings(self) -> None:
        """Тест-кейс: Чтение настроек товара до и после добавления COMMON.
        Ожидается приоритет поздней записи, затем COMMON, с сохранением нуля и null.
        """
        # Given
        fixture = v2.YandexUnitEconomicsV2Tests()
        fixture.addCleanup = self.addCleanup
        await fixture.asyncSetUp()
        self.enterContext(patch("app.web.routers.yandex_economics.has_store_marketplace", return_value=True))
        url = os.environ.get("CHECKSTOCK_TEST_YANDEX_POSTGRES_URL")
        path = Path(self.enterContext(TemporaryDirectory())) / "settings.sqlite3"
        database = Database(url=url) if url else Database(path)
        self.addCleanup(database.dispose)
        settings_table.create(database.engine, checkfirst=True)
        connection = self.enterContext(database.engine.connect())
        self.addCleanup(connection.begin().rollback)

        def save(store, article, scheme, day, **values):
            connection.execute(
                settings_table.insert().values(
                    store_slug=store,
                    article=article,
                    scheme=scheme,
                    updated_at=f"2026-10-0{day}T12:00:00+03:00",
                    payload_json=json.dumps(values),
                    revision=1,
                    updated_by="fixture",
                )
            )

        save("alpha", "", "COMMON", 1, vat_percent=10)
        save("alpha", "SKU", "FBY", 1, commission_percent=5)
        save("alpha", "SKU", "FBS", 2, commission_percent=7, loss_percent=0, purchase_price=None)
        save("alpha", "OTHER", "COMMON", 1, commission_percent=30)
        save("beta", "SKU", "COMMON", 1, commission_percent=20)
        statements = []
        event.listen(connection, "before_cursor_execute", lambda *args: statements.append(args[2:4]))
        snapshot = select(settings_table).order_by(
            settings_table.c.store_slug, settings_table.c.article, settings_table.c.scheme
        )

        for common, expected in ((False, 7), (True, 8)):
            if common:
                save("alpha", "SKU", "COMMON", 1, commission_percent=8)
            before = connection.execute(snapshot).all()

            with fixture.database.engine.begin() as target:
                for record in before:
                    if common and (record.article, record.scheme, record.store_slug) != (
                        "SKU",
                        "COMMON",
                        "alpha",
                    ):
                        continue
                    data = dict(record._mapping)
                    data["store_slug"] = v2.STORE if record.store_slug == "alpha" else v2.SECOND_STORE
                    target.execute(settings_table.insert().values(**data))

            # When
            response = await fixture.client.get(
                f"{v2.MAIN_ORIGIN}/api/unit-economics-1c/yandex-market/settings/{v2.STORE}?article=SKU",
                headers={"Cookie": fixture.main_cookie},
            )
            with repository_read_scope(lambda: AsyncReadConnection(connection, connection.dialect.name)):
                statements.clear()
                alpha = yandex_economics.get_calculation_settings("alpha", "SKU")
                beta = yandex_economics.get_calculation_settings("beta", "SKU")
                queries = statements.copy()
                saved = yandex_economics.settings("alpha", "SKU", "COMMON")

            # Then
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["values"]["commission_percent"], expected)
            self.assertEqual(response.json()["overrides"]["commission_percent"], expected)
            self.assertEqual(len(queries), 2)
            self.assertEqual(queries[0][0], queries[1][0])
            self.assertNotEqual(queries[0][1], queries[1][1])
            self.assertEqual(saved["values"]["commission_percent"], expected)
            self.assertEqual(connection.execute(snapshot).all(), before)
            rows = {(row.article, row.scheme): row.values for row in alpha}
            self.assertEqual(len(alpha), 4 if common else 3)
            self.assertEqual(rows["", "COMMON"].vat_percent, 10)
            self.assertEqual(rows["SKU", "FBY"].commission_percent, 5)
            self.assertNotIn("purchase_price", rows["SKU", "FBY"].model_fields_set)
            fbs = rows["SKU", "FBS"]
            self.assertEqual(fbs.commission_percent, 7)
            self.assertEqual(fbs.loss_percent, 0)
            self.assertIn("purchase_price", fbs.model_fields_set)
            self.assertIsNone(fbs.purchase_price)
            if common:
                self.assertEqual(rows["SKU", "COMMON"].commission_percent, 8)
            self.assertEqual(
                [(r.article, r.scheme, r.values.commission_percent) for r in beta], [("SKU", "COMMON", 20)]
            )
