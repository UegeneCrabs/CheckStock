import unittest
from dataclasses import replace
from datetime import UTC, datetime
from unittest.mock import Mock

from app.dto.google_week import GoogleSheet, SheetProperties
from app.exports import project_sheet
from app.exports.project_sheet import MarketplaceExportTarget, ProjectStockSnapshot
from app.integrations.google_stock_report import stock_report_requests


class ProjectStockKeyTests(unittest.TestCase):
    # Тест-кейс: ключ по артикулу в обычной выгрузке остатков.
    # allureid: dfeff5b1-020a-4343-8f63-191c08ada1f7
    def test_stock_export_uses_article_and_preserves_other_columns(self) -> None:
        """Тест-кейс: запись остатков WB при разных артикуле и штрихкоде.

        Ожидается текстовый ключ по артикулу и прежние значения остальных колонок.
        """
        # Given
        title = "Товары на ФФ + FBS"
        service = Mock()
        sheets = service.spreadsheets.return_value
        sheets.get.return_value.execute.return_value = {
            "sheets": [{"properties": {"sheetId": 1, "title": title}}]
        }
        settings = replace(
            project_sheet.default_settings(), targets=(MarketplaceExportTarget("WB", title, ""),)
        )
        snapshot = ProjectStockSnapshot(
            store_slug="rimili",
            catalog=[{"article": "AA-007", "barcode": "4600000000001", "name": "Кружка"}],
            values_by_metric={
                "ff_stock": {"AA-007": 2},
                "fbs_stock": {"AA-007": 3},
                "mp_inbound": {"AA-007": 0},
            },
            warnings=[],
        )

        # When
        project_sheet._write_marketplace(service, "sheet-id", settings, "WB", [snapshot])

        # Then
        body = sheets.values.return_value.batchUpdate.call_args.kwargs["body"]
        self.assertEqual(body["valueInputOption"], "RAW")
        (update,) = body["data"]
        self.assertEqual(update["range"], "'Товары на ФФ + FBS'!A2:K3")
        headers, product = update["values"]
        self.assertEqual(headers[0], "КЛЮЧ")
        self.assertEqual(
            product, ["RIMILI AA-007", "RIMILI", "AA-007", 4600000000001, "Кружка", 5, 2, 3, 0, 0, 0]
        )

    # Тест-кейс: ведущие нули артикула без штрихкода.
    # allureid: 55d98750-965b-4119-b5f0-bad802ba609c
    def test_ozon_stock_key_preserves_leading_zeroes_without_barcode(self) -> None:
        """Тест-кейс: запись артикула с ведущими нулями и служебным апострофом в отчёт Ozon.

        Ожидается ключ «TRIS 00123», даже когда в C записано число 123, а D пустая.
        """
        # Given
        snapshot = ProjectStockSnapshot("tris", [{"article": "  '00123  "}], {}, [])
        sheet = GoogleSheet(properties=SheetProperties(sheetId=1, title="OZON сток"))
        now = datetime(2026, 12, 14, tzinfo=UTC)

        # When
        table = project_sheet._stock_table([snapshot])
        requests = stock_report_requests(sheet, table, now)

        # Then
        batch = next(
            request["updateCells"]
            for request in requests
            if request.get("updateCells", {}).get("start") == {"sheetId": 1, "rowIndex": 1, "columnIndex": 0}
        )
        product = batch["rows"][1]["values"]
        self.assertEqual(
            [cell["userEnteredValue"] for cell in product[:4]],
            [
                {"stringValue": "TRIS 00123"},
                {"stringValue": "TRIS"},
                {"numberValue": 123},
                {"stringValue": ""},
            ],
        )

    # Тест-кейс: одинаковый артикул в разных проектах.
    # allureid: a6f1fc45-56a5-4784-9526-82dc306c127d
    def test_identical_articles_in_different_projects_keep_distinct_keys(self) -> None:
        """Тест-кейс: оба проекта используют один артикул и штрихкод.

        Ожидаются два разных ключа с исходным регистром, пробелом и дефисом артикула.
        """
        # Given
        catalog = [{"article": "Ab 7-X", "barcode": "4600000000001"}]
        snapshots = [ProjectStockSnapshot(store, catalog, {}, []) for store in ("rimili", "tris")]

        # When
        table = project_sheet._stock_table(snapshots)

        # Then
        self.assertEqual([row[0] for row in table.rows], ["RIMILI Ab 7-X", "TRIS Ab 7-X"])

    # Тест-кейс: пропуск пустого артикула перед заполненным.
    # allureid: cc6c6212-68c6-4f61-be91-e58ea594d82d
    def test_blank_article_does_not_shift_the_next_product(self) -> None:
        """Тест-кейс: перед товаром есть запись только со штрихкодом.

        Ожидается одна строка с ключом, штрихкодом и названием второго товара.
        """
        # Given
        catalog = [
            {"article": "   ", "barcode": "111"},
            {"article": "Z-9", "barcode": "222", "name": "Чехол"},
        ]

        # When
        table = project_sheet._stock_table([ProjectStockSnapshot("rimili", catalog, {}, [])])

        # Then
        self.assertEqual(len(table.rows), 1)
        self.assertEqual(table.rows[0][:5], ("RIMILI Z-9", "RIMILI", "Z-9", 222, "Чехол"))
