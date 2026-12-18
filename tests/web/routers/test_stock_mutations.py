import csv
import json
import unittest
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from uuid import uuid4

import openpyxl
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import ReadError

from app import db
from app.access.auth import SESSION_COOKIE
from app.container import ApplicationContainer
from app.dto.identity import UserId
from app.infrastructure.database import database_for_path
from app.infrastructure.orm import OrmBase
from app.stock.catalog_identity import CatalogIndex
from app.web.middleware import AuthenticationMiddleware, request_logging_middleware
from app.web.routers.stock_mutations import router

HEADER = ["ARTICLE", "BARCODE", "QTY"]
CONTROL = [
    ["Поставка"],
    [],
    ["ARTICLE", "BARCODE", "КОЛИЧЕСТВО"],
    ["A", "1001", 200],
    [" U-1 ", " 00051 ", 2],
    [],
    ["", "00071", 3],
    ["", "", 99],
    ["B", "1002", 123],
    ["U-1", "00051", 4],
    ["U-2", "", 5],
    ["U-3", "00121", 1],
    ["U-4", "00131", 5],
]
ARCHIVE = [CONTROL[2], ["OTHER", "", 777]]
SHEET = "https://docs.google.com/spreadsheets/d/test-ff/edit#gid=42"
UNMATCHED = [
    (5, "U-1", "00051", 2),
    (7, "", "00071", 3),
    (10, "U-1", "00051", 4),
    (11, "U-2", "", 5),
    (12, "U-3", "00121", 1),
    (13, "U-4", "00131", 5),
]
PRODUCT_A = {"article": "A", "barcode": "1001", "name": "Товар A", "quantity": 200}
PRODUCT_B = {"article": "B", "barcode": "1002", "name": "Товар B", "quantity": 123}
REPORT = {
    "total_rows": 8,
    "source_quantity": 343,
    "matched_source_quantity": 323,
    "added_quantity": 323,
    "matched": 2,
    "applied": 2,
    "unmatched": 6,
    "unmatched_quantity": 20,
    "negative_skipped": [],
    "items": [PRODUCT_A, PRODUCT_B],
}
STATE = (
    "ff_stock",
    "ff_stock_deliveries",
    "stock_operations",
    "stock_operation_items",
    "activity_log",
    "stock_mutation_requests",
)
SKIPPED_CODES = r"\b(?:unmatched_items|U-[1234]|U-99|00051|00071|00121|00131)\b"


def workbook(rows=CONTROL, name="stock.xlsx"):
    book = openpyxl.Workbook()
    for row in rows:
        book.active.append(row)
    other = book.create_sheet()
    for row in ARCHIVE:
        other.append(row)
    book.active = other
    data = BytesIO()
    book.save(data)
    book.close()
    return name, data.getvalue()


class UploadStockTests(unittest.TestCase):
    def setUp(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "upload.sqlite"
        self.enterContext(patch("app.repositories.core.DB_PATH", path))
        self.database = database_for_path(path)
        self.addCleanup(self.database.dispose)
        names = (
            *STATE,
            "users",
            "sessions",
            "stock_items",
            "catalog_barcodes",
            "catalog_article_aliases",
            "unit_economics_1c_source_values",
        )
        OrmBase.metadata.create_all(self.database.engine, tables=[OrmBase.metadata.tables[n] for n in names])
        self.seed("""
            INSERT INTO users (full_name, google_email, login, password_hash, created_at)
            VALUES ('Тест', '', 'test', 'unused', '2026-01-01T00:00:00Z');
            INSERT INTO stock_items (id,store_slug,marketplace,article,barcode,name)
            VALUES (1,'rimili','WB','A','1001','Товар A'),(2,'rimili','WB','B','1002','Товар B');
            INSERT INTO ff_stock (store_slug,article,fulfillment,marketplace,quantity)
            VALUES ('rimili','A','Тест','WB',10),('rimili','B','Тест','WB',5);
        """)
        app = FastAPI()
        app.state.container = ApplicationContainer(lambda: path)
        app.add_middleware(AuthenticationMiddleware)
        app.middleware("http")(request_logging_middleware)
        app.include_router(router)
        self.client = self.enterContext(TestClient(app))
        self.client.cookies.set(SESSION_COOKIE, app.state.container.identity.start_session(UserId(1)).value)
        self.key = str(uuid4())
        self.rows = [row.copy() for row in CONTROL]
        self.google = self.enterContext(patch("urllib.request.urlopen", side_effect=self.google_response))
        self.enterContext(patch("app.ff_import.google_service_account.has_credentials", return_value=False))
        self.form = {"fulfillment": "Тест", "marketplace": "WB", "note": "Поставка 17"}
        self.slug = "rimili"

    def seed(self, sql):
        with self.database.connect() as conn:
            conn.executescript(sql)
            conn.commit()

    def snapshot(self):
        with self.database.connect() as conn:
            return {name: [dict(row) for row in conn.execute(f"SELECT * FROM {name}")] for name in STATE}

    def google_response(self, request, **kwargs):
        url = request.full_url
        if url == SHEET.split("#")[0]:
            return BytesIO("<title>Тест 17 - Google Таблицы</title>".encode())
        self.assertIn("/d/test-ff/export?format=csv", url)
        data = StringIO()
        csv.writer(data).writerows(self.rows if url.endswith("&gid=42") else ARCHIVE)
        response = BytesIO(data.getvalue().encode())
        response.headers = {"Content-Type": "text/csv"}
        return response

    def post(self, file=None, *, preview=True, key=None, **fields):
        before = self.snapshot()
        form = self.form | fields
        if preview:
            form["preview"] = "1"
        with self.assertLogs("app", level="DEBUG") as logs:
            response = self.client.post(
                f"/stock/{self.slug}/upload-ff-stock",
                data=form,
                files={"file": file} if file else None,
                headers={"Idempotency-Key": key} if key else {},
            )
        self.assertNotRegex("\n".join(logs.output), SKIPPED_CODES)
        if preview or response.status_code >= 400:
            self.assertEqual(self.snapshot(), before)
        return response

    def assert_preview(
        self,
        response,
        missing,
        *,
        rows=8,
        total=343,
        items=(PRODUCT_A, PRODUCT_B),
        negative=(),
        title="stock.xlsx",
    ):
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(set(body), {"ok", "preview"})
        self.assertIs(body["ok"], True)
        preview = body["preview"]
        self.assertIs(preview["preview"], True)
        self.assertTrue(preview["confirmation_token"])
        self.assertEqual(preview["table_title"], title)
        self.assertEqual(preview["total_rows"], rows)
        self.assertEqual(preview["source_quantity"], total)
        self.assertEqual(preview["items"], list(items))
        self.assertEqual(preview["negative_skipped"], list(negative))
        for field in ("matched", "applied"):
            self.assertEqual(preview[field], len(items))
        for field in ("matched_source_quantity", "added_quantity"):
            self.assertEqual(preview[field], sum(item["quantity"] for item in items))
        self.assertEqual(preview["unmatched"], len(missing))
        self.assertEqual(preview["unmatched_quantity"], sum(row[3] for row in missing))
        self.assertIn("unmatched_items", preview)
        self.assertEqual(
            preview["unmatched_items"],
            [
                {"source_row": n, "article": article, "barcode": barcode, "quantity": quantity}
                for n, article, barcode, quantity in missing
            ],
        )
        for row in preview["unmatched_items"]:
            self.assertIs(type(row["source_row"]), int)
            self.assertIs(type(row["quantity"]), int)

    def assert_error(self, response, message, *, status=400, code=None):
        self.assertEqual(response.status_code, status, response.text)
        body = response.json()
        self.assertIs(body["ok"], False)
        self.assertIn(message, body["error"])
        self.assertEqual(body.get("code"), code)
        self.assertFalse({"preview", "report", "confirmation_token", "unmatched_items"} & body.keys())
        self.assertNotRegex(response.text, SKIPPED_CODES)

    def prepare(self, file=None):
        if not file:
            self.form["sheet_url"] = SHEET
        response = self.post(file)
        with self.subTest(stage="preview"):
            self.assert_preview(response, UNMATCHED, title=file[0] if file else "Тест 17")
        preview = response.json()["preview"]
        self.form["confirmation_token"] = preview["confirmation_token"]
        return preview

    def confirm(self, file=None, **fields):
        return self.post(file, preview=False, key=self.key, **fields)

    def assert_delivery(self, response):
        self.assertEqual(response.status_code, 200, response.text)
        title = "Тест 17" if "sheet_url" in self.form else "stock.xlsx"
        self.assertEqual(response.json(), {"ok": True, "report": REPORT | {"table_title": title}})
        state = self.snapshot()
        self.assertNotRegex(str(state), SKIPPED_CODES)
        self.assertCountEqual(
            [(r["article"], r["quantity"]) for r in state["ff_stock"]], [("A", 210), ("B", 128)]
        )
        (delivery,) = state["ff_stock_deliveries"]
        self.assertEqual((delivery["table_title"], delivery["matched"], delivery["unmatched"]), (title, 2, 6))
        (operation,) = state["stock_operations"]
        self.assertEqual((operation["kind"], operation["note"]), ("delivery", "Поставка 17"))
        self.assertCountEqual(
            [(r["operation_id"], r["article"], r["quantity"]) for r in state["stock_operation_items"]],
            [(operation["id"], "A", 200), (operation["id"], "B", 123)],
        )
        (activity,) = state["activity_log"]
        self.assertEqual(activity["operation_id"], operation["id"])
        (saved,) = state["stock_mutation_requests"]
        self.assertEqual((saved["request_key"], saved["status_code"]), (self.key, 200))
        self.assertEqual(json.loads(saved["response_json"]), response.json())

    def preview_once(self, file=None):
        with (
            patch.object(db, "get_catalog_items", wraps=db.get_catalog_items) as catalog,
            patch.object(CatalogIndex, "resolve", autospec=True, side_effect=CatalogIndex.resolve) as resolve,
        ):
            response = self.post(file, **({} if file else {"sheet_url": SHEET}))
        catalog.assert_called_once()
        self.assertEqual(resolve.call_count, 8)
        return response

    # Тест-кейс: Предпросмотр Google Таблицы.
    # allureid: 67d98086-b95d-461a-b63f-008fc7da404a
    def test_public_sheet(self):
        """Тест-кейс: Предпросмотр Google Таблицы.
        Ожидается шесть пропусков в порядке строк листа 42 без повторного чтения.
        """
        # Given
        self.rows = CONTROL
        # When
        response = self.preview_once()
        # Then
        self.assertEqual(self.google.call_count, 2)
        self.assert_preview(response, UNMATCHED, title="Тест 17")

    # Тест-кейс: Предпросмотр XLSX.
    # allureid: d8cdee77-e2db-4748-9554-2f06dce0f39c
    def test_first_worksheet(self):
        """Тест-кейс: Предпросмотр XLSX.
        Ожидается тот же список 343/323 с первого листа независимо от активного.
        """
        # Given
        file = workbook()
        # When
        with patch.object(openpyxl, "load_workbook", wraps=openpyxl.load_workbook) as load:
            response = self.preview_once(file)
        # Then
        load.assert_called_once()
        self.google.assert_not_called()
        self.assert_preview(response, UNMATCHED)

    # Тест-кейс: Нумерация и колонка количества.
    # allureid: dda94e92-68a5-45cb-8368-c15ee137c126
    def test_source_row_and_column_priority(self):
        """Тест-кейс: Нумерация и колонка количества.
        Ожидается пропуск в строке 14 с количеством WB, отрицательная строка отдельно.
        """
        # Given
        self.seed("UPDATE stock_items SET marketplace='OZON'; UPDATE ff_stock SET marketplace='OZON'")
        file = workbook(
            [["Справка"]] * 9
            + [
                ["ARTICLE", "BARCODE", "OZON", "WB"],
                [],
                ["", "", 90, 99],
                ["NEG", "", 80, -2],
                ["U", "0014", 70, "3,9"],
            ],
            "rows.xlsx",
        )
        # When
        response = self.post(file, marketplace="OZON")
        # Then
        self.assert_preview(
            response,
            [(14, "U", "0014", 3)],
            rows=1,
            total=3,
            items=[],
            negative=[{"article": "NEG", "quantity": -2}],
            title="rows.xlsx",
        )

    # Тест-кейс: Все строки распознаны.
    # allureid: abad623e-5b36-485f-bfd5-faecc4499a1b
    def test_catalog_aliases(self):
        """Тест-кейс: Все строки распознаны.
        Ожидается агрегация трёх строк в 9 шт. по A и пустой список пропусков.
        """
        # Given
        self.seed("""
            INSERT INTO catalog_barcodes VALUES (1,'9000'),(2,'9000'),(1,'1007');
            INSERT INTO catalog_article_aliases VALUES ('rimili','WB','A-OLD','A','a','2026-01-01');
        """)
        file = workbook([HEADER, ["A", "9000", 2], ["A-OLD", "", 3], ["", "1007", 4]])
        # When
        response = self.post(file)
        # Then
        self.assert_preview(response, [], rows=3, total=9, items=[PRODUCT_A | {"quantity": 9}])

    # Тест-кейс: Границы каталога.
    # allureid: d4b167a2-80e4-4dde-8a93-98800a1985db
    def test_selected_catalog_only(self):
        """Тест-кейс: Границы каталога.
        Ожидается исключение из поиска чужого магазина и другой площадки.
        """
        # Given
        self.slug = "tris"
        self.seed("""
            INSERT INTO stock_items (store_slug,marketplace,article,barcode,name)
            VALUES ('tris','OZON','A','1001','Товар A'), ('tris','WB','X','9001','X'), ('rimili','OZON','Y','9002','Y');
        """)
        file = workbook([HEADER, ["A", "", 2], ["X", "", 3], ["Y", "", 4]])
        # When
        response = self.post(file, marketplace="OZON")
        # Then
        self.assert_preview(
            response, [(3, "X", "", 3), (4, "Y", "", 4)], rows=3, total=9, items=[PRODUCT_A | {"quantity": 2}]
        )

    # Тест-кейс: Ни одного совпадения.
    # allureid: 141bd3c5-272e-4ddf-87ce-2fb730f785ef
    def test_all_unmatched(self):
        """Тест-кейс: Ни одного совпадения.
        Ожидается выдача всех 13 строк, включая длинные текстовые коды.
        """
        # Given
        rows = [[f"U-{n}", f"000{n}", 1] for n in range(2, 14)]
        rows.append(['<код>&"А"' + "Z" * 120, "0" * 40 + "14", 1])
        # When
        response = self.post(workbook([HEADER, *rows]))
        # Then
        self.assert_preview(
            response, [(n, *row) for n, row in enumerate(rows, 2)], rows=13, total=13, items=[]
        )

    # Тест-кейс: Только нулевые пропуски.
    # allureid: 1b845faa-e9bb-4e0b-b187-cb82d583004a
    def test_zero_unmatched(self):
        """Тест-кейс: Только нулевые пропуски.
        Ожидается три отдельных пропуска с нулевым количеством.
        """
        # Given
        file = workbook([HEADER, ["A", "", 8], ["N0", "", 0], ["N1", "", None], ["N2", "", "нет"]])
        # When
        response = self.post(file)
        # Then
        self.assert_preview(
            response,
            [(3, "N0", "", 0), (4, "N1", "", 0), (5, "N2", "", 0)],
            rows=4,
            total=8,
            items=[PRODUCT_A | {"quantity": 8}],
        )

    # Тест-кейс: Неоднозначный штрихкод.
    # allureid: 6a69b881-ea79-4d90-8ef3-bcde69932e81
    def test_ambiguous_barcode(self):
        """Тест-кейс: Неоднозначный штрихкод.
        Ожидается ошибка 400 с обоими кандидатами без частичного результата.
        """
        # Given
        self.seed("INSERT INTO catalog_barcodes VALUES (1,'9000'),(2,'9000')")
        file = workbook([HEADER, ["MISS", "", 3], ["", "9000", 4]])
        # When
        response = self.post(file)
        # Then
        self.assert_error(
            response, "Штрихкод 9000 соответствует нескольким артикулам: A, B. Укажите точный артикул"
        )
        self.assertNotIn("MISS", response.text)

    # Тест-кейс: Конфликт кодов.
    # allureid: 543666a3-7835-4519-8f38-600a40d80f94
    def test_conflicting_codes(self):
        """Тест-кейс: Конфликт кодов.
        Ожидается ошибка 400 с обоими несовместимыми кодами.
        """
        # Given
        file = workbook([HEADER, ["A", "1002", 4]])
        # When
        response = self.post(file)
        # Then
        self.assert_error(response, "Артикул A и штрихкод 1002 относятся к разным товарам")

    # Тест-кейс: Заголовок вне области поиска.
    # allureid: 43106661-5689-449a-9516-024d4ba7ab65
    def test_header_on_eleventh_row(self):
        """Тест-кейс: Заголовок вне области поиска.
        Ожидается ошибка 400 о требуемых заголовках.
        """
        # Given
        file = workbook([["Справка"]] * 10 + [["ARTICLE", "BARCODE", "WB"], ["MISS", "", 5]], "header.xlsx")
        # When
        response = self.post(file)
        # Then
        self.assert_error(response, "Нужны BARCODE и ARTICLE, а также колонка с количеством")
        self.assertNotIn("MISS", response.text)

    # Тест-кейс: Сессия отсутствует.
    # allureid: f3937129-10f5-44b9-b2ad-a63334457c37
    def test_no_session(self):
        """Тест-кейс: Сессия отсутствует.
        Ожидается отказ 401 без раскрытия содержимого файла.
        """
        # Given
        self.client.cookies.clear()
        # When
        response = self.post(workbook())
        # Then
        self.assert_error(response, "Требуется вход в систему", status=401)
        self.assertEqual(response.json(), {"ok": False, "error": "Требуется вход в систему"})

    # Тест-кейс: Обязательное примечание.
    # allureid: 40f9ad21-ebc1-4000-b517-d7045a3bf20b
    def test_blank_note(self):
        """Тест-кейс: Обязательное примечание.
        Ожидается отказ 400 с требованием указать примечание.
        """
        # Given
        self.form["note"] = "   "
        # When
        response = self.post(workbook())
        # Then
        self.assert_error(response, "Укажите примечание")

    # Тест-кейс: Пустое назначение.
    # allureid: e4caacb4-6871-44cd-a855-a801b97e40bb
    def test_blank_fulfillment(self):
        """Тест-кейс: Пустое назначение.
        Ожидается отказ 400 с требованием выбрать ФФ.
        """
        # Given
        self.form["fulfillment"] = "   "
        # When
        response = self.post(workbook())
        # Then
        self.assert_error(response, "Выберите фулфилмент назначения")

    # Тест-кейс: Нет источника.
    # allureid: ba467d18-a09d-476b-9bdd-bcf480fc5f1c
    def test_no_source(self):
        """Тест-кейс: Нет источника.
        Ожидается отказ 400 без чтения Google Таблицы.
        """
        # Given
        file = None
        # When
        response = self.post(file)
        # Then
        self.assert_error(response, "Прикрепите файл .xlsx или вставьте ссылку на Google Таблицу")
        self.google.assert_not_called()

    # Тест-кейс: Нет токена.
    # allureid: 33073c2b-eaaa-49ce-b18c-de5849ab8ac9
    def test_no_token(self):
        """Тест-кейс: Нет токена.
        Ожидается отказ 400 без резервирования ключа.
        """
        # Given
        file = workbook()
        # When
        response = self.confirm(file)
        # Then
        self.assert_error(response, "Сначала проверьте количество и подтвердите внесение")

    # Тест-кейс: Нет ключа операции.
    # allureid: 77d15332-98ec-4181-bd49-9cf8d7af8e4a
    def test_no_request_key(self):
        """Тест-кейс: Нет ключа операции.
        Ожидается отказ 400 без начисления.
        """
        # Given
        file = workbook()
        self.prepare(file)
        # When
        response = self.post(file, preview=False)
        # Then
        self.assert_error(response, "Idempotency-Key: идентификатор операции длиной 16–128 символов")

    # Тест-кейс: Принять XLSX.
    # allureid: 50328d6f-f1bd-4d7d-8ee2-7ee80bb37a42
    def test_confirm_workbook(self):
        """Тест-кейс: Принять XLSX.
        Ожидается одна поставка на 323 шт. без детализации пропусков в отчёте и истории.
        """
        # Given
        file = workbook()
        preview = self.prepare(file)
        # When
        response = self.confirm(file)
        # Then
        self.assert_delivery(response)
        self.assertEqual(
            preview.keys() - response.json()["report"].keys(),
            {"confirmation_token", "preview", "unmatched_items"},
        )

    # Тест-кейс: Повтор после потери ответа.
    # allureid: cda8d31b-7e5a-48a3-9d6a-e96591b62d5b
    def test_replay_after_lost_response(self):
        """Тест-кейс: Повтор после потери ответа.
        Ожидается возврат сохранённого ответа без скачивания таблицы и повторной поставки.
        """
        # Given
        self.prepare()

        def disconnect(response):
            raise ReadError("Ответ потерян")

        with patch.dict(self.client.event_hooks, response=[disconnect]), self.assertRaises(ReadError):
            self.confirm()
        before = self.snapshot()
        self.google.reset_mock()
        self.google.side_effect = URLError("Лист недоступен")
        # When
        response = self.confirm()
        # Then
        self.google.assert_not_called()
        self.assertEqual(self.snapshot(), before)
        self.assert_delivery(response)

    # Тест-кейс: Расчёт изменился.
    # allureid: b3977ada-26ca-4fe1-a950-c8f7e10c9746
    def test_changed_distribution(self):
        """Тест-кейс: Расчёт изменился.
        Ожидается конфликт подтверждения 409 при той же общей сумме.
        """
        # Given
        self.prepare()
        self.rows[3][2], self.rows[8][2] = 199, 124
        # When
        response = self.confirm()
        # Then
        self.assert_error(
            response, "Расчёт изменился после проверки", status=409, code="confirmation_changed"
        )
        self.assertIn("проверьте", response.json()["error"])

    # Тест-кейс: Заменён только неизвестный код.
    # allureid: 99ee84ee-3d95-450e-8202-d1d856bfe5aa
    def test_changed_unknown_code(self):
        """Тест-кейс: Заменён только неизвестный код.
        Ожидается успех по исходному токену при замене U-2 на U-99.
        """
        # Given
        self.prepare()
        self.rows[10][0] = "U-99"
        self.google.reset_mock()
        # When
        response = self.confirm()
        # Then
        self.assertEqual(self.google.call_count, 2)
        self.assert_delivery(response)

    # Тест-кейс: Ключ занят другим запросом.
    # allureid: 34b48b4b-62b4-4064-8746-7f8d3bdee8d7
    def test_request_key_conflict(self):
        """Тест-кейс: Ключ занят другим запросом.
        Ожидается конфликт 409 без перезаписи первого результата.
        """
        # Given
        file = workbook()
        self.prepare(file)
        first = self.confirm(file)
        self.assert_delivery(first)
        # When
        response = self.confirm(file, note="Поставка 18")
        # Then
        self.assert_error(response, "идентификатор операции уже использован с другими данными", status=409)
        self.assert_delivery(first)

    # Тест-кейс: Атомарность поставки.
    # allureid: 8b8546ee-3f63-42ad-a8ff-c106cec1d199
    def test_rollback_and_retry(self):
        """Тест-кейс: Атомарность поставки.
        Ожидается полный откат при сбое истории и успех с тем же ключом.
        """
        # Given
        file = workbook()
        self.prepare(file)
        with self.database.connect() as conn:
            conn.execute("""
                CREATE TRIGGER fail_history BEFORE INSERT ON stock_operations
                WHEN NEW.kind = 'delivery' AND (SELECT SUM(quantity) FROM ff_stock) = 338
                    AND (SELECT COUNT(*) FROM ff_stock_deliveries) = 1
                BEGIN SELECT RAISE(ABORT, 'history unavailable'); END
            """)
            conn.commit()
        # When
        failure = self.confirm(file)
        self.seed("DROP TRIGGER fail_history")
        retry = self.confirm(file)
        # Then
        self.assert_error(failure, "Повторите запрос с тем же идентификатором", status=500)
        self.assert_delivery(retry)

    # Тест-кейс: Закрытая Google Таблица.
    # allureid: 011f3401-2370-42ec-92d1-587acbf13f4e
    def test_private_sheet(self):
        """Тест-кейс: Закрытая Google Таблица.
        Ожидается выбор листа 42 через Sheets API после 403 без потери пустых строк.
        """
        # Given
        self.google.side_effect = HTTPError(SHEET, 403, "Denied", {}, None)
        self.enterContext(patch("app.ff_import.google_service_account.has_credentials", return_value=True))
        self.enterContext(patch("app.ff_import.google_service_account.get_credentials"))
        build = self.enterContext(patch("googleapiclient.discovery.build"))
        sheets = build.return_value.spreadsheets.return_value
        sheets.get.return_value.execute.return_value = {
            "properties": {"title": "Тест 17"},
            "sheets": [
                {"properties": {"sheetId": 0, "title": "Архив"}},
                {"properties": {"sheetId": 42, "title": "Поставка"}},
            ],
        }
        values = sheets.values.return_value.get
        values.return_value.execute.return_value = {"values": self.rows}
        # When
        response = self.preview_once()
        # Then
        self.google.assert_called_once()
        sheets.get.assert_called_once()
        values.assert_called_once_with(spreadsheetId="test-ff", range="'Поставка'!A1:ZZ20000")
        self.assert_preview(response, UNMATCHED, title="Тест 17")

    # Тест-кейс: Нет обязательного поля.
    # allureid: 4c1eec66-9669-4798-a956-cfbf87f1a164
    def test_missing_fulfillment(self):
        """Тест-кейс: Нет обязательного поля.
        Ожидается ошибка 422 с указанием отсутствующего поля fulfillment.
        """
        # Given
        del self.form["fulfillment"]
        # When
        response = self.post(workbook())
        # Then
        self.assertEqual(response.status_code, 422)
        body = response.json()
        self.assertEqual(set(body), {"detail"})
        self.assertIn((["body", "fulfillment"], "missing"), [(e["loc"], e["type"]) for e in body["detail"]])
        self.assertNotRegex(response.text, SKIPPED_CODES)
