import asyncio
import io
import json
from contextlib import redirect_stdout
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy import event
from sqlalchemy.engine import make_url

from app.application.ozon_procurement import ProcurementService
from app.core.constants import OZON_PROCUREMENT
from app.dto.ozon_margin import OzonMarginSource
from app.dto.ozon_prices import PriceValue, PriceValues
from app.dto.ozon_procurement import ProcurementItem
from app.economics import ozon_margin
from app.economics.sources import ozon, purchase_prices
from app.infrastructure.database import Database
from app.infrastructure.orm import OrmBase
from app.infrastructure.ozon_calendar_repository import records_table
from app.infrastructure.ozon_margin_orm import OzonMarginDailyRecord
from app.infrastructure.ozon_procurement_orm import ProcurementDailyRecord
from app.ozon.margin_normalizer import day_margin
from app.repositories import unit_economics_1c as repository
from tests.application.test_ozon_procurement import product
from tests.integrations import test_ozon_procurement_sheet as sheets

DAY = date(2026, 12, 17)
STAMP = "2026-12-17T17:00:00+03:00"
HEAD = ["Артикул ОЗОН", "Тег", "Себес, руб", "Проч.затр, руб", "ДРР %", "Название"]
TRIS = "TRIS OZON"
GOGOL = "GOGOL ozon"
OTHER = "Свод OZON"
FIELDS = ("purchase_price", "fulfillment_cost", "team_commission_percent")


def row(identifier, cost=400, ff=20, rate=5, tag=""):
    return [identifier, tag, cost, ff, rate]


class SourceTests(TestCase):
    database_url = ""

    def setUp(self):
        if self.database_url:
            url = make_url(self.database_url).set(drivername="postgresql+psycopg")
            self.db = Database(url=url.render_as_string(hide_password=False))
        else:
            directory = self.enterContext(TemporaryDirectory())
            self.db = Database(Path(directory) / "source.sqlite")
        self.addCleanup(self.db.dispose)
        names = (
            "stock_items",
            "unit_economics_1c_source_values",
            "unit_economics_1c_cabinet_settings",
            OzonMarginDailyRecord.__tablename__,
            ProcurementDailyRecord.__tablename__,
            records_table().name,
        )
        OrmBase.metadata.create_all(self.db.engine, tables=[OrmBase.metadata.tables[n] for n in names])
        self.enterContext(patch.object(repository, "get_connection", self.db.connect))
        self.health = self.enterContext(patch("app.db.record_sync_health"))
        self.clock = self.enterContext(patch.object(purchase_prices, "_now", return_value=STAMP))
        self.enterContext(
            patch.object(purchase_prices.google_service_account, "has_credentials", return_value=True)
        )
        self.enterContext(
            patch.object(purchase_prices.google_service_account, "get_credentials", return_value=MagicMock())
        )
        self.api = MagicMock()
        self.enterContext(patch("googleapiclient.discovery.build", return_value=self.api))
        self.sheets = {}
        self.partial = False
        self.duplicate_range = False
        self.api.spreadsheets().get.return_value.execute.side_effect = self.metadata
        self.api.spreadsheets().values().batchGet.side_effect = self.batch

    def metadata(self):
        return {
            "sheets": [
                {"properties": {"title": t, "sheetId": n, "gridProperties": {"rowCount": len(rows)}}}
                for n, (t, rows) in enumerate(self.sheets.items(), 1)
            ]
        }

    def batch(self, *, ranges, **kwargs):
        sheets = (
            self.sheets
            if kwargs.get("valueRenderOption") == "UNFORMATTED_VALUE"
            else getattr(self, "formatted", self.sheets)
        )
        result = MagicMock()
        result.execute.return_value = {
            "valueRanges": [
                {
                    "range": address,
                    "values": [
                        values[:24] if "!A1:X" in address else values
                        for values in sheets[address.split("'")[1]]
                    ],
                }
                for address in (ranges[:1] if self.partial else ranges)
            ]
        }
        if self.duplicate_range:
            reply = result.execute.return_value["valueRanges"]
            reply[1] = reply[0]
        return result

    def card(self, product_id, article="A", store="tris", sku=None, marketplace="OZON"):
        with self.db.connect() as conn:
            conn.execute(
                "INSERT INTO stock_items(store_slug,marketplace,article,barcode,name,mp_product_id,mp_sku) VALUES (?,?,?,'','Товар',?,?)",
                (store, marketplace, article, str(product_id), str(sku) if sku else None),
            )
            conn.commit()

    def snapshot(self):
        with self.db.connect() as conn:
            return tuple(
                tuple(dict(r) for r in conn.execute(sql))
                for sql in (
                    "SELECT * FROM unit_economics_1c_source_values ORDER BY stock_item_id",
                    "SELECT * FROM unit_economics_1c_cabinet_settings ORDER BY marketplace,store_slug",
                    "SELECT * FROM ozon_margin_daily ORDER BY store_slug,article,day",
                )
            )

    def costs(self):
        values = repository.get_ozon_source_values(("tris", "gogol", "rimili"))
        return {key: tuple(v[k] for k in FIELDS) for key, v in values.items() if v["synced_at"]}

    def audit(self, day=None):
        before = self.snapshot()
        health = self.health.call_count
        from app.economics.sources.ozon_1c_audit import audit_all

        result = audit_all(day=day)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.health.call_count, health)
        self.api.spreadsheets().values().update.assert_not_called()
        return result

    def findings(self, reason, day=None):
        result = [f for f in self.audit(day).findings if f.reason == reason]
        self.assertTrue(result)
        from scripts.ops.ozon_1c_audit import describe

        self.assertTrue(all(describe(f, day).action for f in result))
        return result

    def seed(self, identifier):
        self.card(identifier)
        self.card(2002, "B")
        self.sheets = {TRIS: [HEAD, row(identifier, 410, 12, 3), row(2002, 420, 12, 3)]}
        ozon.sync_all()
        self.clock.return_value = "2026-12-17T18:00:00+03:00"
        return self.snapshot()

    def collect(self, other=230):
        listing = repository.get_ozon_source_values(("tris",))[("tris", "001-A")]
        source = OzonMarginSource(
            store_slug="tris", article="001-A", mp_product_id="1501", **{k: listing[k] for k in FIELDS}
        )

        observed = datetime.fromisoformat(self.clock.return_value)

        def price(amount):
            return PriceValue(amount=amount, state="available", received_at=observed)

        return ozon_margin.snapshot(
            source,
            PriceValues(seller_price=price(1000), black_price=price(800), green_price=price(750)),
            SimpleNamespace(amount=Decimal(other), stale=False),
            SimpleNamespace(snapshot=SimpleNamespace(actual_per_unit=Decimal(0), issues=())),
            SimpleNamespace(snapshot=SimpleNamespace(per_unit=Decimal(0), issues=())),
            SimpleNamespace(
                expenses=SimpleNamespace(
                    vat_percent=0, usn_percent=0, acquiring_percent=0, unallocated_percent=0
                ),
                buyout=SimpleNamespace(percent=80, stale=False, default_applied=False, unknown_cancelled=0),
            ),
            observed,
        )

    def export(self, snapshot, status):
        daily = day_margin(DAY, snapshot, 5, Decimal(0))
        item = ProcurementItem(
            product=product("tris", "001-A", "6501", "1501"),
            has_margin_snapshot=True,
            seller=Decimal(1000),
            storefront=Decimal(800),
            card=Decimal(750),
            economics=daily,
        )
        source = AsyncMock()
        source.load.return_value = (item,)
        google = sheets.SheetsEmulator()
        google.cells[sheets.TARGET][0] = list(OZON_PROCUREMENT.header)
        destination = sheets.ProcurementDestination(document_id=sheets.DOC, sheet_id=sheets.TARGET)
        publisher = sheets.OzonProcurementSheet(google, destination, google.publications)
        result = asyncio.run(ProcurementService(source, publisher).run(DAY))
        self.assertEqual(result.status, status, result.error)
        cells = google.read_rows("'ОзонRBM'")[1]
        self.assertEqual(cells[4:8], [1000, 800, 750, 80])
        return cells[8:11]

    # Тест-кейс: Полный набор листов
    # allureid: 94a7b200-dd7a-47c6-b3e3-d57c9e3e5ffc
    def test_sheets(self):
        """Тест-кейс: Полный набор листов.
        Ожидается чтение двух листов OZON и исходных координат.
        """
        # Given
        self.card(101)
        self.card(102, "B", "gogol")
        self.sheets = {
            TRIS: [HEAD, row(101), row("Нет на ОЗОН")],
            GOGOL: [[], [""] * 24 + HEAD, [""] * 24 + row(102)],
        }
        for title in ("OZON архив", "TRIS WB", "TRIS ЯМ"):
            self.sheets[title] = [HEAD, row(101, 50)]
        # When
        report = ozon.sync_all()
        saved = self.snapshot()[0]
        # Then
        self.assertEqual((report["sheet_count"], report["saved"], report["skipped_not_ozon"]), (2, 2, 1))
        self.assertEqual(
            [(r["source_sheet_id"], r["source_sheet_title"], r["source_row"]) for r in saved],
            [(1, TRIS, 2), (2, GOGOL, 3)],
        )

    # Тест-кейс: Точный числовой идентификатор
    # allureid: 60b63256-4a6e-4ad9-8168-249b18a9b7cb
    def test_precise(self):
        """Тест-кейс: Точный числовой идентификатор.
        Ожидается три разных товара без округления и корректная обработка нулевой дробной части.
        """
        # Given
        self.card("9007199254740993")
        self.card("9007199254740992", "B")
        self.card(7412, "C")
        self.sheets = {
            TRIS: [HEAD, row("9007199254740993", 401), row("9007199254740992", 402), row("'7 412.0", 403)]
        }
        # When
        ozon.sync_all()
        # Then
        self.assertEqual([self.costs()["tris", a][0] for a in "ABC"], [401, 402, 403])
        for value in ("7412,00", "7\u202f412.000", 7412.0):
            with self.subTest(value=value):
                self.sheets = {TRIS: [HEAD, row(value, 404)]}
                ozon.sync_all()
                self.assertEqual(self.costs(), {("tris", "C"): (404, 20, 5)})

    # Тест-кейс: Неверный формат
    # allureid: 6da33020-ff62-4dc3-89c7-1972b58051c1
    def test_fraction(self):
        """Тест-кейс: Неверный формат.
        Ожидается диагностика дробного идентификатора с номером строки.
        """
        # Given
        self.card(7412)
        self.card(7413, "B")
        self.sheets = {TRIS: [HEAD, [], [], [], row("7412,7")]}
        # When
        (finding,) = self.findings("invalid_id")
        # Then
        self.assertEqual((finding.sheet, finding.row), (TRIS, 5))
        self.assertFalse(self.audit().report.rows)
        for invalid in (float(2**53), True, 0, "1e3", "1-2", "7412.7", "74 12"):
            with self.subTest(invalid=invalid):
                self.sheets = {TRIS: [HEAD, row(invalid)]}
                self.assertTrue(self.findings("invalid_id"))

        self.sheets = {TRIS: [HEAD, row(7412.4)]}
        self.formatted = {TRIS: [HEAD, row("7412")]}
        self.assertTrue(self.findings("invalid_id"))

    # Тест-кейс: Приоритет product_id
    # allureid: da09c5b9-fbb1-4f77-8b29-f638810930fe
    def test_priority(self):
        """Тест-кейс: Приоритет product_id.
        Ожидается связь только с product_id другого кабинета.
        """
        # Given
        self.card(9001, sku=7101)
        self.card(7101, "B", "gogol", 9002)
        self.sheets = {TRIS: [HEAD, row(7101)]}
        # When
        report = ozon.sync_all()
        # Then
        self.assertEqual((report["outside_sheet_store_matched"], report["sku_matched"]), (1, 0))
        self.assertEqual(self.costs(), {("gogol", "B"): (400, 20, 5)})

    # Тест-кейс: Запасной SKU
    # allureid: 820102ee-2fe8-4492-ac91-b7f73679e5ec
    def test_fallback(self):
        """Тест-кейс: Запасной SKU.
        Ожидается однозначная связь по SKU с точным артикулом.
        """
        # Given
        self.card(4200, "001-A", sku=7200)
        self.sheets = {TRIS: [HEAD, row(7200)]}
        # When
        report = ozon.sync_all()
        # Then
        self.assertEqual((report["sku_matched"], report["matched"]), (1, 1))
        self.assertEqual(self.costs(), {("tris", "001-A"): (400, 20, 5)})

    # Тест-кейс: Уточнение по листу
    # allureid: 04c8a37b-b37e-468b-8b8a-eb1d51ace26f
    def test_scope(self):
        """Тест-кейс: Уточнение по листу.
        Ожидается выбор по кабинету только среди совпадений product_id.
        """
        # Given
        self.card(8010)
        self.card(8010, "B", "gogol")
        self.card(8012, "C", sku=8010)
        self.sheets = {TRIS: [HEAD, row(8010)]}
        # When
        preview = self.audit()
        report = ozon.sync_all()
        # Then
        self.assertEqual((preview.report.ambiguous, report["ambiguous"]), (0, 0))
        self.assertEqual(self.costs(), {("tris", "A"): (400, 20, 5)})

    # Тест-кейс: Неоднозначный product_id
    # allureid: 79a2d6fd-3eed-4fe8-a175-ea052abb1ff9
    def test_ambiguous_product(self):
        """Тест-кейс: Неоднозначный product_id.
        Ожидается сохранение неоднозначности без поиска по SKU.
        """
        # Given
        self.card(8011, store="gogol")
        self.card(8011, "B", "rimili")
        self.card(8013, "C", sku=8011)
        self.sheets = {TRIS: [HEAD, row(8011)]}
        # When
        unresolved = self.findings("ambiguous_product")
        # Then
        self.assertEqual({f.item.store_slug for f in unresolved}, {"gogol", "rimili"})
        self.assertFalse(self.audit().report.rows)

    # Тест-кейс: Неоднозначный SKU
    # allureid: f85f10e7-c722-4ab2-ae35-655b9f85afd6
    def test_ambiguous_sku(self):
        """Тест-кейс: Неоднозначный SKU.
        Ожидается обе карточки в диагностике.
        """
        # Given
        self.card(501, sku=8801)
        self.card(502, "B", sku=8801)
        self.sheets = {TRIS: [HEAD, [], [], [], [], [], row(8801)]}
        # When
        unresolved = self.findings("ambiguous_sku")
        # Then
        self.assertEqual({(f.item.article, f.row) for f in unresolved}, {("A", 7), ("B", 7)})
        self.assertFalse(self.audit().report.rows)

    # Тест-кейс: Пустой идентификатор
    # allureid: 70a056af-46e2-44da-a322-1c0168953d52
    def test_empty_id(self):
        """Тест-кейс: Пустой идентификатор.
        Ожидается пропуск ID без сопоставления по прежней позиции.
        """
        # Given
        self.seed(501)
        self.sheets = {TRIS: [HEAD, [], row("") + ["Товар"]]}
        # When
        (finding,) = self.findings("missing_id")
        # Then
        self.assertEqual((finding.sheet, finding.row), (TRIS, 3))
        self.assertFalse(self.audit().report.rows)

    # Тест-кейс: Нет карточки
    # allureid: f5250b20-6936-4f90-a367-6944f8d5d8d1
    def test_no_card(self):
        """Тест-кейс: Нет карточки.
        Ожидается отказ от подбора по части артикула.
        """
        # Given
        self.card(501, "Комплект-7123")
        self.sheets = {TRIS: [HEAD, [], [], [], [], [], [], row(7123)]}
        # When
        (finding,) = self.findings("no_card")
        # Then
        self.assertEqual((finding.sheet, finding.row, finding.identifier), (TRIS, 8, "7123"))
        self.assertFalse(self.audit().report.rows)

    # Тест-кейс: Предварительная сверка
    # allureid: 4a02b1a1-15d4-4569-b03b-59f1da12ce19
    def test_audit(self):
        """Тест-кейс: Предварительная сверка.
        Ожидается различение разрыва связи и отсутствия строки на листах без записи.
        """
        # Given
        self.card(9101, "001-A", sku=9201)
        self.card(9102, "002-B", sku=9202)
        self.sheets = {TRIS: [HEAD, [], [], row(9101)]}
        # When
        (linked,) = self.findings("missing_link")
        (absent,) = self.findings("missing_on_sheets")
        # Then
        self.assertEqual((linked.sheet, linked.row, linked.fields), (TRIS, 4, FIELDS))
        self.assertEqual(absent.fields, FIELDS)
        from scripts.ops.ozon_1c_audit import main

        out = io.StringIO()
        with redirect_stdout(out):
            main([])
        issues = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual({i["reason"] for i in issues}, {"missing_link", "missing_on_sheets"})
        self.assertTrue(all(i["action"] for i in issues))
        self.assertFalse(self.snapshot()[0])
        self.assertEqual(
            [
                (f.item.store_slug, f.item.article, f.item.mp_product_id, f.item.mp_sku)
                for f in (linked, absent)
            ],
            [("tris", "001-A", "9101", "9201"), ("tris", "002-B", "9102", "9202")],
        )

    # Тест-кейс: Равные дубли
    # allureid: fbbaa0c3-b78d-44a9-b735-eab429df87b4
    def test_equal(self):
        """Тест-кейс: Равные дубли.
        Ожидается одна ставка на товар.
        """
        # Given
        for i, name in enumerate("ABC", 1201):
            self.card(i, name)
        self.sheets = {
            TRIS: [HEAD, row(1201, rate=3), row(1202), row(1203)],
            OTHER: [HEAD, row(1201, rate=3)],
        }
        # When
        report = ozon.sync_all()
        # Then
        self.assertEqual((report["saved"], report["duplicates"]), (3, 1))
        self.assertEqual(sorted(report["commission_conflicts"]["tris"].values()), [1, 2])
        self.assertEqual(self.snapshot()[1][0]["team_commission_percent"], 5)
        self.assertEqual(self.costs()["tris", "A"][2], 3)

    # Тест-кейс: Приоритет ФФ
    # allureid: e95698c7-756b-455a-a77d-2eb1ee2a47c7
    def test_ff(self):
        """Тест-кейс: Приоритет ФФ.
        Ожидается выбор целой строки с положительным ФФ независимо от порядка.
        """
        # Given
        self.card(1202, sku=6202)
        tabs = {
            TRIS: [HEAD, row(1202, 111, None, 1)],
            "Общий OZON": [HEAD, row(6202, 222, 0, 2)],
            OTHER: [HEAD, row(6202, 333, 17, 3, "А")],
        }
        # When
        for self.sheets in (tabs, dict(reversed(tabs.items()))):
            report = ozon.sync_all()
            saved, settings, _ = self.snapshot()
            # Then
            self.assertEqual((report["duplicates"], report["sku_matched"]), (2, 1))
            self.assertEqual(self.costs()["tris", "A"], (333, 17, 3))
            self.assertEqual((saved[0]["tag_raw"], settings[0]["team_commission_percent"]), ("А", 3))

    # Тест-кейс: Конфликт положительных ФФ
    # allureid: f15aaacf-bd94-4fcf-acf7-11177ddfbcac
    def test_conflict(self):
        """Тест-кейс: Конфликт положительных ФФ.
        Ожидается откат всего импорта при расхождении закупок.
        """
        # Given
        before = self.seed(1203)
        self.sheets = {
            TRIS: [HEAD, [], row(2002, 666), row(1203)],
            OTHER: [HEAD, [], [], [], [], [], row(1203, 401)],
        }
        # When
        with self.assertRaisesRegex(purchase_prices.SourceDataError, "TRIS OZON:4.*Свод OZON:7"):
            ozon.sync_all()
        # Then
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(
            {(f.sheet, f.row) for f in self.findings("duplicate_conflict")}, {(TRIS, 4), (OTHER, 7)}
        )

    # Тест-кейс: Конфликт без положительного ФФ
    # allureid: b012ec83-4b7b-499f-ba45-c3dfde314f15
    def test_conflict_zero(self):
        """Тест-кейс: Конфликт без положительного ФФ.
        Ожидается откат при конфликте пустого и нулевого ФФ.
        """
        # Given
        before = self.seed(1204)
        self.sheets = {TRIS: [HEAD, row(1204, ff=None), row(1204, ff=0)]}
        # When
        with self.assertRaisesRegex(purchase_prices.SourceDataError, "TRIS OZON:2.*TRIS OZON:3"):
            ozon.sync_all()
        # Then
        self.assertEqual(self.snapshot(), before)
        self.assertEqual({f.row for f in self.findings("duplicate_conflict")}, {2, 3})

    # Тест-кейс: Нулевые затраты
    # allureid: 0dd09d2d-0049-4900-9cc5-d9eae1b9b335
    def test_zero(self):
        """Тест-кейс: Нулевые затраты.
        Ожидается маржа и маржинальность без ROI.
        """
        # Given
        self.card(1501, "001-A")
        self.sheets = {TRIS: [HEAD, row(1501, 0, 0, 0)]}
        # When
        ozon.sync_all()
        output = self.export(self.collect(200), "success")
        # Then
        self.assertEqual(self.costs()["tris", "001-A"], (0, 0, 0))
        self.assertEqual(self.snapshot()[1][0]["team_commission_percent"], 0)
        self.assertEqual(output, [800, "—", 80])

    # Тест-кейс: Пустая ячейка
    # allureid: d8116ee8-724e-492d-9da7-fd03e6421742
    def test_missing(self):
        """Тест-кейс: Пустая ячейка.
        Ожидается ожидание ФФ при известных остальных данных.
        """
        # Given
        self.card(1501, "001-A")
        self.sheets = {TRIS: [HEAD, [], [], [], [], row(1501, ff=None)]}
        # When
        (finding,) = self.findings("empty_cell")
        ozon.sync_all()
        # Then
        self.assertEqual((finding.sheet, finding.row, finding.fields), (TRIS, 6, ("fulfillment_cost",)))
        self.assertEqual(self.costs()["tris", "001-A"], (400, None, 5))
        self.assertEqual(self.export(self.collect(), "partial"), ["—"] * 3)

    # Тест-кейс: Ошибка формулы
    # allureid: 7ffffe92-93eb-49c2-81e5-d2f72931e01c
    def test_formula(self):
        """Тест-кейс: Ошибка формулы.
        Ожидается диагностика ошибки ДРР без заимствования чужой ставки.
        """
        # Given
        self.card(1501, "001-A")
        self.card(1502, "001-A", "gogol")
        self.sheets = {OTHER: [HEAD, [], [], [], [], [], [], row(1501, rate="#DIV/0!"), row(1502, rate=6)]}
        # When
        (finding,) = self.findings("formula_error")
        ozon.sync_all()
        # Then
        self.assertEqual(
            (finding.sheet, finding.row, finding.fields), (OTHER, 8, ("team_commission_percent",))
        )
        self.assertEqual(self.costs(), {("tris", "001-A"): (400, 20, None), ("gogol", "001-A"): (400, 20, 6)})
        self.assertEqual(self.export(self.collect(), "partial"), ["—"] * 3)

    # Тест-кейс: Исправление источника
    # allureid: 785cfe28-d3de-4cb0-8c24-afd207bb586a
    def test_repair(self):
        """Тест-кейс: Исправление источника.
        Ожидается 300 рублей маржи после полного импорта исправления.
        """
        # Given
        self.card(1501, "001-A")
        self.card(1502, "B", "gogol")
        self.sheets = {TRIS: [HEAD, row(1599, ff=None)], GOGOL: [HEAD, row(1502, 440)]}
        ozon.sync_all()
        self.assertNotIn(("tris", "001-A"), self.costs())
        # When
        self.sheets[TRIS] = [HEAD, row(1501)]
        ozon.sync_all()
        snapshot = self.collect()
        # Then
        self.assertEqual(snapshot.inputs.team_amount, 50)
        self.assertEqual(self.costs()["gogol", "B"], (440, 20, 5))
        self.assertEqual(self.export(snapshot, "success"), [300, 75, 30])

    # Тест-кейс: Нет снимка за Y
    # allureid: 16c31074-5f62-4d55-be32-514a2956f459
    def test_day(self):
        """Тест-кейс: Нет снимка за Y.
        Ожидается отсутствие подтверждения за Y при импорте в D.
        """
        # Given
        self.card(1501, "001-A")
        self.sheets = {TRIS: [HEAD, row(1501)]}
        before = self.collect()
        with self.db.connect() as conn:
            conn.execute(
                "INSERT INTO ozon_margin_daily(store_slug,article,day,observed_at,payload) VALUES ('tris','001-A',?,?,?)",
                (DAY.isoformat(), STAMP, before.model_dump_json()),
            )
            conn.commit()
        self.clock.return_value = "2026-12-18T03:00:00+03:00"
        # When
        ozon.sync_all()
        (finding,) = self.findings("no_snapshot", DAY)
        # Then
        self.assertEqual(self.costs()["tris", "001-A"], (400, 20, 5))
        self.assertEqual((finding.item.article, finding.fields), ("001-A", FIELDS))
        self.assertEqual(self.snapshot()[2][0]["payload"], before.model_dump_json())
        self.assertEqual(self.export(before, "partial"), ["—"] * 3)
        self.clock.return_value = STAMP
        from app.dto.ozon_cabinet import OzonCabinetExpenses
        from app.infrastructure.ozon_procurement_daily import MarginObservation

        observed = MarginObservation(
            observed_at=datetime.fromisoformat(STAMP),
            synced_at=datetime.fromisoformat(STAMP),
            source=OzonMarginSource(
                store_slug="tris",
                article="001-A",
                mp_product_id="1501",
                purchase_price=400,
                fulfillment_cost=20,
                team_commission_percent=5,
            ),
            expenses=OzonCabinetExpenses(),
            default_percent=None,
        )
        with self.db.connect() as conn:
            conn.execute(
                "INSERT INTO ozon_procurement_daily(store_slug,article,product_id,day,margin_payload) VALUES ('tris','001-A','1501',?,?)",
                (DAY.isoformat(), observed.model_dump_json()),
            )
            conn.commit()
        self.assertNotIn("no_snapshot", {f.reason for f in self.audit(DAY).findings})

    # Тест-кейс: Неполное чтение
    # allureid: c65aed18-de73-4ec3-ae93-5b41e9df7823
    def test_incomplete(self):
        """Тест-кейс: Неполное чтение.
        Ожидается сохранение прежнего снимка при потере листа.
        """
        # Given
        self.card(101)
        self.card(102, "B", "gogol")
        self.sheets = {TRIS: [HEAD, row(101)], GOGOL: [HEAD, row(102)]}
        ozon.sync_all()
        before = self.snapshot()
        self.sheets[TRIS] = [HEAD, row(101, 666)]
        self.partial = True
        # When
        with self.assertRaisesRegex(purchase_prices.SourceDataError, "не все"):
            ozon.sync_all()
        # Then
        self.assertEqual(self.snapshot(), before)
        self.partial = False
        self.duplicate_range = True
        with self.assertRaises(purchase_prices.SourceDataError):
            ozon.sync_all()
        self.assertEqual(self.snapshot(), before)

    # Тест-кейс: Откат записи
    # allureid: 2257757b-d595-4266-b7ad-1c841a86abb1
    def test_rollback(self):
        """Тест-кейс: Откат записи.
        Ожидается атомарный откат при отказе сохранения ставки.
        """
        # Given
        before = self.seed(101)
        self.sheets = {TRIS: [HEAD, row(101, 510), row(2002, 520)]}

        def fail(conn, cursor, sql, parameters, context, many):
            if "INSERT INTO unit_economics_1c_cabinet_settings" in sql:
                raise RuntimeError("отказ БД")

        event.listen(self.db.engine, "before_cursor_execute", fail)
        # When
        with self.assertRaisesRegex(RuntimeError, "отказ БД"):
            ozon.sync_all()
        event.remove(self.db.engine, "before_cursor_execute", fail)
        # Then
        self.assertEqual(self.snapshot(), before)

    # Тест-кейс: Изоляция площадок
    # allureid: dbfc9b88-a809-46a2-bc01-ffc3ae428972
    def test_isolation(self):
        """Тест-кейс: Изоляция площадок.
        Ожидается сохранение независимых закупок Ozon и WB с ЯМ.
        """
        # Given
        self.card(1801, "1801 / A")
        for platform in ("WB", "YANDEX MARKET"):
            self.card(1801, "1801 / B", marketplace=platform)
        self.sheets = {
            "TRIS WB": [
                [
                    "Артикул ВБ",
                    "Тег",
                    "Артикул поставщика внешний",
                    "Себес, руб",
                    "Проч.затр, руб",
                    "Процент для учета маркетинговых затрат",
                ],
                [1801, "", "", 250, 15, 4],
            ],
            TRIS: [HEAD, row(1801)],
        }
        purchase_prices.sync_all()
        # When
        ozon.sync_all()
        initial = self.snapshot()[0]
        self.sheets["TRIS WB"][1][3] = 300
        purchase_prices.sync_all()
        current = self.snapshot()[0]
        # Then
        self.assertEqual([r["purchase_price"] for r in initial], [400, 250, 250])
        self.assertEqual(
            [tuple(r[k] for k in FIELDS) for r in current], [(400, 20, 5), (300, 15, 4), (300, None, None)]
        )
        self.assertEqual(initial[0], current[0])
