import json
import re
import unittest
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, NamedTuple
from unittest.mock import patch
from urllib.parse import unquote
from uuid import UUID, uuid4

import httpx
from sqlalchemy import select

from app.application.ozon_cache_revision import ReportRevision
from app.application.ozon_procurement import ProcurementService
from app.config import settings
from app.core.constants import GOOGLE_WEEK, TIME, JobStatus, WeekIssue
from app.dto.google_week import WeekError
from app.dto.ozon_procurement import ProcurementDestination
from app.infrastructure.async_database import table_for
from app.infrastructure.async_job_repository import RUNS, SCHEDULES, SETTINGS, STATES, AsyncJobRepository
from app.infrastructure.orm import OrmBase
from app.infrastructure.ozon_margin_orm import OzonMarginDailyRecord
from app.infrastructure.ozon_prices_orm import OzonPriceDailyRecord
from app.integrations.google_week_client import GoogleWeekClient
from app.integrations.ozon_procurement_sheet import OzonProcurementSheet
from app.jobs import ozon_procurement
from app.jobs.async_scheduling import run_scheduled_step
from tests.infrastructure import test_ozon_procurement_repository as repository_tests

if TYPE_CHECKING:
    from app.dto.ozon_procurement import ProcurementTable

DOC = "1bbYq1_LywTzXUdkNefInpzWGoBLNMh38M6qf3o0Zz3s"
TARGET = 456853784
YESTERDAY = date(2026, 12, 15)
PREVIOUS = date(2026, 12, 14)

type GoogleObject = dict[str, Any]
type Cell = str | int | float | None


class Snapshot(NamedTuple):
    properties: GoogleObject
    rows: list[list[Cell]]
    markers: list[GoogleObject]


class MapEmulator:
    def __init__(self):
        self.versions = {}

    async def reserve(self, token, table):
        assert self.versions[token][2] == table

    async def discard(self, token):
        self.versions.pop(token, None)

    async def prepare(self, destination, token, checksum, table):
        self.versions[token] = (destination, checksum, table)

    async def confirm(self, destination, token, checksum, day, rows, status):
        expected, signature, table = self.versions[token]
        assert (expected, signature, table.day, table.rows, table.status) == (
            destination,
            checksum,
            day,
            rows,
            status,
        )
        return table.dates


class SheetsEmulator(GoogleWeekClient):
    """Минимальная модель таблицы с применением каждого HTTP-пакета как единого изменения."""

    def __init__(self) -> None:
        self.publications = MapEmulator()
        self.tabs: dict[int, GoogleObject] = {
            0: {"sheetId": 0, "title": "Ракета"},
            982581636: {"sheetId": 982581636, "title": "Озон"},
            TARGET: {
                "sheetId": TARGET,
                "title": "ОзонRBM",
                "sheetType": "GRID",
                "gridProperties": {"rowCount": 2, "columnCount": 12},
            },
        }
        self.cells: dict[int, list[list[Cell]]] = {TARGET: [[None] * 12 for _ in range(2)]}
        self.cells[0] = [["Ракета"]]
        self.cells[982581636] = [["Озон"]]
        self.markers: list[GoogleObject] = []
        self.fault = ""
        self.delayed: list[GoogleObject] = []
        self.writes = 0
        self.swaps = 0
        self.chunks: list[int] = []
        self.after_check = None
        self.alternate: Cell = None
        self.before_commit: Snapshot | None = None
        self.marker_updates = 0

    @property
    def marker(self):
        return json.loads(self.markers[0]["metadataValue"])

    def set_marker(self, **fields):
        self.markers[0]["metadataValue"] = json.dumps(fields)

    def install(self, snapshot):
        self.tabs[TARGET], self.cells[TARGET], self.markers = deepcopy(snapshot)

    def snapshot(self) -> Snapshot:
        return deepcopy(Snapshot(self.tabs[TARGET], self.cells[TARGET], self.markers))

    def region(self, address: str) -> tuple[int, int, int | None]:
        title, a1 = unquote(address).split("!")
        tab = next(t for t in self.tabs.values() if t["title"] == title.strip("'"))
        match = re.fullmatch(r"A(\d+):L(\d*)", a1)
        assert match
        start, end = match.groups()
        return tab["sheetId"], int(start) - 1, int(end) if end else None

    def read_rows(self, address: str) -> list[list[Cell]]:
        if unquote(address) == "'ОзонRBM'":
            key, start, end = TARGET, 0, None
        elif unquote(address) == "'ОзонRBM'!1:1":
            key, start, end = TARGET, 0, 1
        else:
            key, start, end = self.region(address)
        rows = deepcopy(self.cells[key][start:end])
        if key != TARGET:
            if self.fault == "missing":
                rows.pop()
            if self.fault == "sku":
                sku = rows[1][1]
                assert isinstance(sku, int)
                rows[1][1] = sku + 1
        while rows and all(value is None for value in rows[-1]):
            rows.pop()
        for row in rows:
            while row and row[-1] is None:
                row.pop()
        return [["" if value is None else value for value in row] for row in rows]

    def apply(self, requests: list[GoogleObject]) -> httpx.Response:
        tabs, cells, metadata = deepcopy((self.tabs, self.cells, self.markers))
        replies = []
        for item in requests:
            ((action, value),) = item.items()
            reply: GoogleObject = {}
            if action == "addSheet":
                props = value["properties"].copy()
                key = props.setdefault("sheetId", max(tabs) + 1)
                assert key not in tabs and props["hidden"]
                props.setdefault("sheetType", "GRID")
                tabs[key] = props
                grid = props["gridProperties"]
                cells[key] = [[None] * grid["columnCount"] for _ in range(grid["rowCount"])]
                reply = {"addSheet": {"properties": props}}
            elif action == "deleteSheet":
                key = value["sheetId"]
                assert key != TARGET and tabs[key]["hidden"]
                del tabs[key], cells[key]
            elif action == "updateSheetProperties":
                props = value["properties"]
                key = props["sheetId"]
                grid = tabs[key]["gridProperties"]
                grid.update(props["gridProperties"])
                cells[key].extend(
                    [None] * grid["columnCount"] for _ in range(grid["rowCount"] - len(cells[key]))
                )
            elif action == "updateCells":
                area = value["range"]
                assert value["fields"] == "userEnteredValue" and not value.get("rows")
                rows = cells[area["sheetId"]]
                for row in rows[area.get("startRowIndex", 0) : area.get("endRowIndex")]:
                    for column in range(
                        area.get("startColumnIndex", 0), area.get("endColumnIndex", len(row))
                    ):
                        row[column] = None
            elif action == "copyPaste":
                source, dest = value["source"], value["destination"]
                if source["sheetId"] not in cells:
                    raise WeekError(WeekIssue.GOOGLE, status=400)
                assert value["pasteType"] == "PASTE_VALUES" and dest["sheetId"] == TARGET
                assert source["endColumnIndex"] == dest["endColumnIndex"] == 12
                assert source["endRowIndex"] == dest["endRowIndex"] <= len(cells[TARGET])
                for index in range(source["endRowIndex"]):
                    cells[TARGET][index][:12] = cells[source["sheetId"]][index][:12]
            elif action == "createDeveloperMetadata":
                marker = value["developerMetadata"]
                assert marker["location"] == {"sheetId": TARGET}
                metadata.append({"metadataId": 81, **marker})
            elif action == "updateDeveloperMetadata":
                lookup = value["dataFilters"][0]["developerMetadataLookup"]
                for marker in metadata:
                    if marker["metadataId"] == lookup["metadataId"] and marker["metadataValue"] == lookup.get(
                        "metadataValue", marker["metadataValue"]
                    ):
                        marker.update(value["developerMetadata"])
            else:
                raise AssertionError(action)
            replies.append(reply)
        self.tabs, self.cells, self.markers = tabs, cells, metadata
        return httpx.Response(200, json={"spreadsheetId": DOC, "replies": replies})

    async def request(
        self, method: str, path: str, *, body: object = None, params: list[tuple[str, str]] | None = None
    ) -> httpx.Response:
        if method == "GET":
            if self.fault == "offline":
                raise WeekError(WeekIssue.GOOGLE, status=503)
            if path == DOC:
                return httpx.Response(
                    200,
                    json={
                        "spreadsheetId": DOC,
                        "properties": {"locale": "ru_RU"},
                        "sheets": [
                            {"properties": tab, "developerMetadata": self.markers if key == TARGET else []}
                            for key, tab in self.tabs.items()
                        ],
                    },
                )
            assert path.startswith(f"{DOC}/values/")
            address = path.split("/", 2)[2]
            assert params
            mode = dict(params)["valueRenderOption"]
            assert mode in ("FORMULA", "UNFORMATTED_VALUE")
            rows = self.read_rows(address)
            if not unquote(address).startswith("'ОзонRBM'"):
                if self.fault == "incorrect_dash":
                    rows[1][6] = (
                        "—" if mode == "UNFORMATTED_VALUE" and self.alternate == '="—"' else self.alternate
                    )
                if self.after_check and mode == "FORMULA":
                    action, self.after_check = self.after_check, None
                    action()
            return httpx.Response(200, json={"values": rows})
        self.writes += 1
        assert method == "POST" and isinstance(body, dict)
        if path == f"{DOC}/values:batchUpdate":
            self.chunks.append(len(httpx.Request("POST", "https://example.test", json=body).content))
            if self.fault == "third" and len(self.chunks) == 3:
                raise WeekError(WeekIssue.GOOGLE, status=429)
            assert body["valueInputOption"] == "RAW"
            for block in body["data"]:
                key, start, end = self.region(block["range"])
                assert self.tabs[key]["hidden"] and start + len(block["values"]) == end
                for index, row in enumerate(block["values"], start):
                    self.cells[key][index] = [None if value == "" else value for value in row]
            return httpx.Response(200, json={"spreadsheetId": DOC})
        assert path == f"{DOC}:batchUpdate"
        requests = body["requests"]
        if any("copyPaste" in request for request in requests):
            self.swaps += 1
        elif any("updateDeveloperMetadata" in request for request in requests):
            self.marker_updates += 1
        else:
            return self.apply(requests)
        self.before_commit = self.snapshot()
        if self.fault == "reject":
            raise WeekError(WeekIssue.GOOGLE, status=403)
        if self.fault == "timeout":
            self.delayed = requests
            raise WeekError(WeekIssue.GOOGLE, detail="ReadTimeout")
        result = self.apply(requests)
        if self.fault == "lost_corrupt":
            self.cells[TARGET][1][11] = "0"
        if self.fault == "lost_offline":
            self.fault = "offline"
            raise WeekError(WeekIssue.GOOGLE, detail="ReadTimeout")
        if self.fault in ("lost", "lost_corrupt"):
            raise WeekError(WeekIssue.GOOGLE, detail="ReadTimeout")
        return result


class ProcurementSheetTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        from app.core.constants import ProcurementIssue
        from app.dto.ozon_procurement import ProcurementError

        self.sheet_type = OzonProcurementSheet
        self.destination = ProcurementDestination(document_id=DOC, sheet_id=TARGET)
        self.issue = ProcurementIssue
        self.error = ProcurementError
        self.google = SheetsEmulator()
        self.sheet = self.sheet_type(self.google, self.destination, self.google.publications)

    @staticmethod
    def table(size: int = 6, *, day: date = YESTERDAY, padding: int = 0) -> "ProcurementTable":
        from app.dto.ozon_procurement import ProcurementRow, ProcurementTable

        rows = tuple(
            ProcurementRow(
                "ТРИС",
                4000123456 + i,
                2000123456 + i,
                f"{i:04d}" + "X" * padding,
                60,
                40,
                380 if day == PREVIOUS else 36,
                87.5,
                -12,
                0,
                -20,
                33.3333,
            )
            for i in range(size)
        )
        return ProcurementTable(day=day, rows=rows)

    async def asyncSetUp(self) -> None:
        self.google.cells[TARGET][0] = list(self.table().header)
        self.previous = await self.sheet.publish(self.table(10, day=PREVIOUS))
        self.saved = self.google.snapshot()
        self.google.swaps = self.google.writes = 0
        self.google.chunks.clear()

    def next_table(self, *args, **kwargs):
        table = self.table(*args, **kwargs)
        return replace(table, expected=self.previous)

    def incomplete(self, **overrides):
        table = self.next_table(2)
        first, second = table.rows
        first = first._replace(offer_id="0005", seller=500, storefront=500, card=None, coinvest=0)._replace(
            **overrides
        )
        return replace(table, status=JobStatus.PARTIAL, rows=(first, second._replace(offer_id="0006")))

    async def supplement(self, table, *, status=JobStatus.SUCCESS, **changes):
        previous = await self.sheet.publish(table)
        first, second = table.rows
        self.google.swaps = self.google.writes = self.google.marker_updates = 0
        self.google.chunks.clear()
        return replace(table, rows=(first._replace(**changes), second), expected=previous, status=status)

    # Тест-кейс: отказ последнего из трёх пакетов не меняет опубликованные строки.
    # allureid: 1ed3dd11-5954-4128-9639-96790c527b72
    async def test_third_chunk_failure(self) -> None:
        """Тест-кейс: Google отклоняет третью порцию.

        Ожидается ошибка подготовки с сохранением предыдущих данных и маркера.
        """
        # Given
        limit = replace(GOOGLE_WEEK, max_payload_bytes=4096)
        self.google.fault = "third"
        table = self.next_table(3, padding=2300)
        # When
        with (
            patch("app.integrations.ozon_procurement_sheet.GOOGLE_WEEK", limit),
            self.assertRaises(self.error) as error,
        ):
            await self.sheet.publish(table)
        # Then
        self.assertEqual(error.exception.code, self.issue.STAGING)
        self.assertEqual(len(self.google.chunks), 3)
        self.assertLessEqual(max(self.google.chunks), limit.max_payload_bytes)
        self.assertEqual(self.google.snapshot(), self.saved)

    # Тест-кейс: Google отклоняет атомарную замену.
    # allureid: 81ba0563-2fbe-46e1-8918-811a9fd5ded1
    async def test_rejected_publication(self) -> None:
        """Тест-кейс: проверенные строки не удалось перенести на рабочий лист.

        Ожидается ошибка публикации, прежние значения, дата и время успеха сохранены.
        """
        # Given
        self.google.fault = "reject"
        # When
        with self.assertRaises(self.error) as error:
            await self.sheet.publish(self.next_table())
        # Then
        self.assertEqual(error.exception.code, self.issue.PUBLISH)
        self.assertEqual(self.google.swaps, 1)
        self.assertEqual(self.google.snapshot(), self.saved)
        self.assertTrue(await self.sheet.published(PREVIOUS))

    # Тест-кейс: подтверждение применённой версии после потери ответа.
    # allureid: cd908980-87ab-43b1-a759-1ff6f92bc5e1
    async def test_lost_response(self) -> None:
        """Тест-кейс: ответ на успешно применённую замену потерян.

        Ожидается одна подтверждённая версия без повторной или устаревшей замены.
        """
        # Given
        self.google.fault = "lost"
        table = self.next_table()
        # When
        version = await self.sheet.publish(table)
        # Then
        self.assertTrue(await self.sheet.published(YESTERDAY))
        self.assertEqual(self.google.marker["status"], "success")
        self.assertEqual(version.published_at, datetime.fromisoformat(self.google.marker["published_at"]))
        self.assertEqual(version.token, self.google.marker["version"])
        self.assertEqual(await self.sheet.read(YESTERDAY), version)
        self.assertEqual(self.google.cells[TARGET][1], list(table.rows[0]))
        self.assertNotEqual(self.google.markers, self.saved.markers)
        await self.sheet.publish(replace(table, expected=version))
        with self.assertRaises(self.error) as error:
            await self.sheet.published(PREVIOUS)
        self.assertEqual(error.exception.code, self.issue.NEWER)
        with self.assertRaises(self.error) as error:
            await self.sheet.publish(self.next_table(day=PREVIOUS))
        self.assertEqual(error.exception.code, self.issue.NEWER)
        self.assertEqual(self.google.swaps, 1)

    # Тест-кейс: уменьшение отчёта и очистка пропущенной цены.
    # allureid: 2e6bf53a-692e-4106-a473-fb02968b579c
    async def test_shorter_table(self) -> None:
        """Тест-кейс: за 14 декабря десять строк с ценой, за 15 декабря шесть без цены.

        Ожидается прежний адрес, чистый хвост A8:L11 и текстовый прочерк в G2.
        """
        # Given
        table = self.next_table()
        table = replace(
            table, status=JobStatus.PARTIAL, rows=(table.rows[0]._replace(card=None), *table.rows[1:])
        )
        self.assertEqual(self.saved.rows[1][6], 380)
        # When
        await self.sheet.publish(table)
        # Then
        props, rows, markers = self.google.snapshot()
        self.assertEqual((props["sheetId"], props["title"]), (TARGET, "ОзонRBM"))
        self.assertEqual(rows[1][6], "—")
        self.assertEqual(
            rows[:7],
            [list(table.header), *[["—" if cell is None else cell for cell in row] for row in table.rows]],
        )
        self.assertEqual(rows[7:11], [[None] * 12 for _ in range(4)])
        self.assertEqual(self.google.cells[0], [["Ракета"]])
        self.assertEqual(self.google.cells[982581636], [["Озон"]])
        self.assertEqual(len(markers), 1)
        self.assertIn(YESTERDAY.isoformat(), markers[0]["metadataValue"])

    # Тест-кейс: защита исходных вкладок и проверка получателя.
    # allureid: 7fa6bc14-8a4b-4f34-a283-c1f37b6b10e5
    async def test_sample_is_read_only(self) -> None:
        """Тест-кейс: в настройке указана другая вкладка или другая таблица.

        Ожидается ошибка назначения до первой записи.
        """
        # Given
        blocked = (
            replace(self.destination, sheet_id=0),
            replace(self.destination, sheet_id=982581636),
            replace(self.destination, document_id="other-document"),
        )
        # When
        for destination in blocked:
            with self.assertRaises(self.error) as error:
                await self.sheet_type(self.google, destination, self.google.publications).publish(
                    self.next_table()
                )
            self.assertEqual(error.exception.code, self.issue.DESTINATION)
        # Then
        self.assertEqual(self.google.writes, 0)
        self.assertEqual(self.google.snapshot(), self.saved)
        self.google.markers.clear()
        self.google.cells[TARGET][0][0] = "Чужой отчёт"
        with self.assertRaises(self.error) as error:
            await self.sheet.publish(self.next_table())
        self.assertEqual(error.exception.code, self.issue.DESTINATION)
        self.assertEqual(self.google.writes, 0)

    # Тест-кейс: при сверке не хватает строки.
    # allureid: 4138e35d-53eb-4255-8481-06e2bf585a80
    async def test_missing_row(self) -> None:
        """Тест-кейс: из двадцати загруженных строк вернулось девятнадцать.

        Ожидается ошибка количества строк без изменения опубликованных значений.
        """
        # Given
        self.google.fault = "missing"
        # When
        with self.assertRaises(self.error) as error:
            await self.sheet.publish(self.next_table(20))
        # Then
        self.assertEqual(error.exception.code, self.issue.ROW_COUNT)
        self.assertEqual(self.google.snapshot(), self.saved)

    # Тест-кейс: на скрытом листе изменился числовой SKU.
    # allureid: 271b2a9e-b486-4705-8007-05c8c40fc37c
    async def test_changed_sku(self) -> None:
        """Тест-кейс: после записи одного из идентификаторов его значение искажено.

        Ожидается отказ при сверке содержимого, все прежние SKU сохранены.
        """
        # Given
        self.google.fault = "sku"
        # When
        with self.assertRaises(self.error) as error:
            await self.sheet.publish(self.next_table())
        # Then
        self.assertEqual(error.exception.code, self.issue.CONTENT)
        self.assertEqual(self.google.snapshot(), self.saved)

    # Тест-кейс: размер пакетов RAW с текстовыми прочерками.
    # allureid: ee1ef9f8-1791-4b36-b7d9-f5a13d23ed24
    async def test_raw_chunks(self):
        """Тест-кейс: строки с десятью пропусками превышают лимит одного пакета.
        Ожидается расширение рабочего диапазона после проверки нескольких пакетов RAW.
        """
        # Given
        limit = replace(GOOGLE_WEEK, max_payload_bytes=1024)
        base = self.next_table(41)
        rows = tuple(type(row)(row.account, None, None, row.offer_id, *([None] * 8)) for row in base.rows)
        table = replace(base, status=JobStatus.PARTIAL, rows=rows)
        # When
        with patch("app.integrations.ozon_procurement_sheet.GOOGLE_WEEK", limit):
            await self.sheet.publish(table)
        # Then
        self.assertGreater(len(self.google.chunks), 1)
        self.assertLessEqual(max(self.google.chunks), limit.max_payload_bytes)
        self.assertEqual(self.google.before_commit, self.saved)
        self.assertEqual(self.google.swaps, 1)
        self.assertEqual(self.google.marker["status"], "partial")
        self.assertEqual(
            self.google.cells[TARGET][1:], [["ТРИС", "—", "—", r.offer_id, *(["—"] * 8)] for r in rows]
        )
        self.assertEqual((await self.sheet.read(YESTERDAY)).rows, rows)

    # Тест-кейс: контрольная сумма значений и метка вне выгрузки.
    # allureid: 621d9f5c-2933-4867-a907-8c98c06c22e4
    async def test_marker(self):
        """Тест-кейс: у двух товаров изменяется только G первого товара.
        Ожидаются разные UUID и суммы, защита порядка и различение типов.
        """
        # Given
        table = await self.supplement(self.incomplete(), card=36)
        before = self.google.marker
        rows = self.google.cells[TARGET]
        # When
        self.assertEqual(await self.sheet.read(YESTERDAY), table.expected)
        for column, value in ((11, "0"), (6, "-")):
            saved = rows[1][column]
            rows[1][column] = value
            with self.assertRaises(self.error):
                await self.sheet.read(YESTERDAY)
            rows[1][column] = saved
        rows[1], rows[2] = rows[2], rows[1]
        with self.assertRaises(self.error):
            await self.sheet.read(YESTERDAY)
        rows[1], rows[2] = rows[2], rows[1]
        await self.sheet.publish(table)
        after = self.google.marker
        # Then
        for marker, expected in ((before, "partial"), (after, "success")):
            self.assertEqual(
                set(marker),
                {
                    "day",
                    "version",
                    "published_at",
                    "stage_id",
                    "status",
                    "row_count",
                    "checksum",
                    "provenance",
                },
            )
            self.assertIs(marker["provenance"], True)
            self.assertEqual(marker["day"], YESTERDAY.isoformat())
            self.assertEqual((marker["row_count"], marker["status"]), (2, expected))
            self.assertEqual(UUID(marker["version"]).version, 4)
            self.assertIsNotNone(datetime.fromisoformat(marker["published_at"]).tzinfo)
            self.assertRegex(marker["checksum"], "^[0-9a-f]{64}$")
        self.assertNotEqual(before["checksum"], after["checksum"])
        self.assertNotEqual(before["version"], after["version"])
        self.assertEqual(self.google.cells[TARGET][1][6], 36)
        self.assertEqual(self.google.cells[TARGET][1][11], 0)

    # Тест-кейс: прежний формат метки закрывает дату.
    # allureid: 2c3cad0d-5b15-4224-8306-a8a9e3da9a13
    async def test_legacy_marker(self):
        """Тест-кейс: за Y остались старая метка и пустые клетки.
        Ожидается полная версия с прежним временем, без повторного выпуска.
        """
        # Given
        published = "2026-12-16T05:01:00+03:00"
        self.google.set_marker(day=str(YESTERDAY), version=str(uuid4()), stage_id=1, published_at=published)
        self.google.cells[TARGET][1][6] = None
        before = self.google.snapshot()
        # When
        version = await self.sheet.read(YESTERDAY)
        result = await self.sheet.publish(replace(self.next_table(), expected=version))
        # Then
        self.assertEqual((result.status, result.published_at), ("success", datetime.fromisoformat(published)))
        self.assertEqual(self.google.writes, 0)
        self.assertEqual(self.google.snapshot(), before)

    async def reject_marker(self, marker):
        self.google.set_marker(**marker)
        saved = self.google.snapshot()
        with self.assertRaises(self.error):
            await self.sheet.read(YESTERDAY)
        self.assertEqual(self.google.writes, 0)
        self.assertEqual(self.google.snapshot(), saved)

    # Тест-кейс: неизвестный статус выпуска.
    # allureid: 0adf8ed7-2659-421c-a74a-38f5c51b21c1
    async def test_unknown_status(self):
        """Тест-кейс: метка содержит неизвестную полноту.
        Ожидается отказ от замены и сохранение действующего листа.
        """
        # Given
        marker = self.google.marker
        # When
        marker.update(day=str(YESTERDAY), status="unknown")
        # Then
        await self.reject_marker(marker)

    # Тест-кейс: повреждённая метка частичной версии.
    # allureid: 274c0e65-71a0-4203-9b93-e96c8972823f
    async def test_truncated_marker(self):
        """Тест-кейс: частичная версия лишена контрольной суммы.
        Ожидается отказ без принятия метки за прежний формат.
        """
        # Given
        marker = self.google.marker
        marker.update(day=str(YESTERDAY), status="partial")
        # When
        del marker["checksum"]
        # Then
        await self.reject_marker(marker)

    # Тест-кейс: ручная правка числа между запусками.
    # allureid: f994be20-1110-4f60-9aa3-f59b6daf7649
    async def test_manual_edit(self):
        """Тест-кейс: опубликованная E изменилась с 500 на 501.
        Ожидается ошибка целостности, 501 и незаполненная G остаются на листе.
        """
        # Given
        table = await self.supplement(self.incomplete(), card=380)
        self.google.cells[TARGET][1][4] = 501
        saved = self.google.snapshot()
        # When
        with self.assertRaises(self.error) as error:
            await self.sheet.publish(table)
        # Then
        self.assertEqual(error.exception.code, self.issue.CONTENT)
        self.assertEqual(self.google.writes, 0)
        self.assertEqual(self.google.snapshot(), saved)

    # Тест-кейс: ручная правка D перед атомарной заменой.
    # allureid: 7b3acec4-e74c-41c9-8e48-52c2dd6e97b6
    async def test_edit_before_commit(self):
        """Тест-кейс: изменён ключ на рабочем листе во время проверки скрытого.
        Ожидается отказ без затирания ручной правки.
        """
        # Given
        table = await self.supplement(self.incomplete(), card=380)
        saved = self.google.snapshot()
        saved.rows[1][3] = "manual"
        self.google.after_check = lambda: self.google.install(saved)
        # When
        with self.assertRaises(self.error):
            await self.sheet.publish(table)
        # Then
        self.assertEqual(self.google.snapshot(), saved)
        self.assertEqual(self.google.swaps, 0)

    async def competing(self, day):
        table = await self.supplement(
            self.incomplete(storefront=None, coinvest=None),
            storefront=500,
            coinvest=0,
            status=JobStatus.PARTIAL,
        )
        p1 = self.google.snapshot()
        first, second = table.expected.rows
        p2 = replace(
            table, day=day, expected=await self.sheet.read(day), rows=(first._replace(card=380), second)
        )
        await self.sheet.publish(p2)
        competing = self.google.snapshot()
        self.google.install(p1)
        self.google.swaps = 0
        self.google.after_check = lambda: self.google.install(competing)
        return table, competing

    # Тест-кейс: другая частичная версия того же дня.
    # allureid: 58385ad8-4708-467f-8227-c4b852269feb
    async def test_same_day_changed_version(self):
        """Тест-кейс: пока готовится F, другой процесс уже добавил G.
        Ожидается отклонение устаревшей версии и возможность продолжить с новой.
        """
        # Given
        table, competing = await self.competing(YESTERDAY)
        # When
        with self.assertRaises(self.error):
            await self.sheet.publish(table)
        # Then
        self.assertEqual(self.google.swaps, 0)
        self.assertEqual(self.google.snapshot(), competing)
        latest = await self.sheet.read(YESTERDAY)
        first, second = latest.rows
        await self.sheet.publish(
            replace(
                table,
                expected=latest,
                status=JobStatus.SUCCESS,
                rows=(first._replace(storefront=500, coinvest=0), second),
            )
        )
        self.assertEqual(self.google.cells[TARGET][1][5:7], [500, 380])

    # Тест-кейс: перед заменой сменилась дата.
    # allureid: 57735b07-896f-4984-b8e6-93a1ba020868
    async def test_next_day_wins(self):
        """Тест-кейс: до замены уже вышел отчёт следующего дня.
        Ожидается сохранение всех значений и метки новой даты.
        """
        # Given
        table, competing = await self.competing(YESTERDAY + timedelta(days=1))
        # When
        with self.assertRaises(self.error) as error:
            await self.sheet.publish(table)
        # Then
        self.assertEqual(error.exception.code, self.issue.NEWER)
        self.assertEqual(self.google.swaps, 0)
        self.assertEqual(self.google.snapshot(), competing)

    # Тест-кейс: закрытие без новых чисел.
    # allureid: 76a984a0-8e66-4e1a-9f44-215149f02be9
    async def test_marker_only(self):
        """Тест-кейс: закрытие источников подтвердило неприменимость I–K.
        Ожидается замена только метки, контрольная сумма прежняя.
        """
        # Given
        table = await self.supplement(self.incomplete(card=380, margin=None, roi=None, margin_percent=None))
        before = self.google.snapshot()
        checksum = self.google.marker["checksum"]
        # When
        version = await self.sheet.publish(table)
        await self.sheet.publish(replace(table, expected=version))
        # Then
        self.assertEqual(version.status, "success")
        self.assertEqual(self.google.marker["checksum"], checksum)
        self.assertEqual(self.google.cells[TARGET], before.rows)
        self.assertEqual((self.google.swaps, self.google.marker_updates, self.google.writes), (0, 1, 1))
        self.google.install(before)
        self.google.fault = "timeout"
        with self.assertRaises(self.error):
            await self.sheet.publish(table)
        self.google.fault = ""
        tomorrow = YESTERDAY + timedelta(days=1)
        await self.sheet.publish(
            replace(self.next_table(day=tomorrow), expected=await self.sheet.read(tomorrow))
        )
        newer = self.google.snapshot()
        self.google.apply(self.google.delayed)
        self.assertEqual(self.google.snapshot(), newer)

    # Тест-кейс: потеря ответа после частичного дополнения.
    # allureid: fcdac562-81a5-49e3-a9b3-8f93a79bd9ba
    async def test_lost_partial(self):
        """Тест-кейс: добавлена только G, подтверждение потеряно.
        Ожидается подтверждение по версии и данным без повторной замены.
        """
        # Given
        table = await self.supplement(
            self.incomplete(storefront=None, coinvest=None), card=380, status=JobStatus.PARTIAL
        )
        self.google.fault = "lost"
        # When
        version = await self.sheet.publish(table)
        writes = self.google.writes
        await self.sheet.publish(replace(table, expected=version))
        # Then
        self.assertNotEqual(version.token, table.expected.token)
        self.assertEqual(version.status, "partial")
        self.assertEqual(self.google.cells[TARGET][1][5:7], ["—", 380])
        self.assertEqual((self.google.swaps, self.google.writes), (1, writes))

    # Тест-кейс: устаревшая метка после тайм-аута.
    # allureid: 24db1b9f-9dda-4e62-bf03-9619f608e517
    async def test_timeout_keeps_old_marker(self):
        """Тест-кейс: после тайм-аута видна только предыдущая частичная версия.
        Ожидается неопределённый исход, успешный повтор и защита от запоздавшего пакета.
        """
        # Given
        table = await self.supplement(self.incomplete(), card=380)
        before = self.google.snapshot()
        self.google.fault = "timeout"
        # When
        with self.assertRaises(self.error) as error:
            await self.sheet.publish(table)
        # Then
        self.assertEqual(error.exception.code, self.issue.UNKNOWN)
        self.assertEqual(self.google.snapshot(), before)
        self.google.fault = ""
        await self.sheet.publish(replace(table, expected=await self.sheet.read(YESTERDAY)))
        newer = self.google.snapshot()
        self.assertEqual(newer.rows[1][6], 380)
        with self.assertRaises(WeekError):
            self.google.apply(self.google.delayed)
        self.assertEqual(self.google.snapshot(), newer)

    # Тест-кейс: UUID совпал, но данные после обрыва ответа искажены.
    # allureid: daa46059-b543-48df-a46f-cbf1a0025c9e
    async def test_lost_with_corruption(self):
        """Тест-кейс: после обрыва ответа L содержит строку вместо числового нуля.
        Ожидается ошибка, повторная сверка не подтверждает испорченную публикацию.
        """
        # Given
        table = await self.supplement(self.incomplete(), card=380)
        self.google.fault = "lost_corrupt"
        # When
        with self.assertRaises(self.error):
            await self.sheet.publish(table)
        # Then
        with self.assertRaises(self.error):
            await self.sheet.read(YESTERDAY)
        self.assertEqual(self.google.swaps, 1)
        self.assertEqual(self.google.cells[TARGET][1][11], "0")


def incorrect_dash(value):
    # Тест-кейс: подмена одиночного прочерка в G на скрытом листе.
    async def test(self):
        """Тест-кейс: вместо одного текстового прочерка получено другое значение.
        Ожидается отказ до замены без изменения заголовка, строк и метки.
        """
        # Given
        table = self.incomplete()
        self.google.alternate = value
        self.google.fault = "incorrect_dash"
        # When
        with self.assertRaises(self.error) as error:
            await self.sheet.publish(table)
        # Then
        self.assertEqual(error.exception.code, self.issue.CONTENT)
        self.assertEqual(self.google.swaps, 0)
        self.assertEqual(self.google.snapshot(), self.saved)

    return test


for name, value in (
    # allureid: 3cc8226a-a494-466e-92c4-b59ababf20d2
    ("empty", ""),
    # allureid: fdc7a789-5188-4da3-ab56-def8c9e4e423
    ("hyphen", "-"),
    # allureid: 16dc99ac-8067-4d65-bc2a-e6755ac0a51c
    ("text_zero", "0"),
    # allureid: 10dca0f7-9eac-4fdf-a241-1e61f2b3413d
    ("number_zero", 0),
    # allureid: cd90f5fa-4450-493a-8bb3-905de1458098
    ("formula", '="—"'),
    # allureid: 4678d188-9647-45d4-84a1-7f0df4582aa5
    ("spaces", " — "),
    # allureid: c0998b20-59f5-4394-828b-70ba8b0c7cb7
    ("double", "——"),
):
    setattr(ProcurementSheetTests, f"test_incorrect_dash_{name}", incorrect_dash(value))


class ScheduledSheet:
    def __init__(self, case, db, source):
        self.case = case
        self.resources = SimpleNamespace(database=db, jobs=AsyncJobRepository(db))
        self.now = datetime(2026, 12, 15, 5, tzinfo=TIME.moscow_timezone)
        self.google = SheetsEmulator()
        self.sheet = OzonProcurementSheet(
            self.google, ProcurementDestination(document_id=DOC, sheet_id=TARGET), self.google.publications
        )
        self.service = ProcurementService(source, self.sheet)
        self.job = ozon_procurement.job()
        self.previous_success = self.now.astimezone(UTC).isoformat()

    async def setup(self):
        async with self.resources.database.transaction(write=True) as db:
            await db.run_sync(OrmBase.metadata.create_all, tables=[STATES, SETTINGS, RUNS, SCHEDULES])
        self.case.enterContext(
            patch("app.jobs.scheduling._now", side_effect=lambda: self.now.astimezone(UTC))
        )
        self.case.enterContext(patch("app.jobs.ozon_procurement.local_now", side_effect=lambda: self.now))
        clock = self.case.enterContext(patch("app.integrations.ozon_procurement_sheet.datetime"))
        clock.now.side_effect = lambda zone: self.now.astimezone(zone)
        configured = settings.model_copy(
            update={
                "background_sync_enabled": True,
                "ozon_procurement_enabled": True,
                "ozon_procurement_document_id": DOC,
                "ozon_procurement_sheet_id": TARGET,
            }
        )
        self.case.enterContext(patch("app.jobs.catalog.settings", configured))
        self.case.enterContext(
            patch("app.jobs.ozon_procurement.ozon_procurement_service", return_value=self.service)
        )
        self.case.enterContext(patch("app.infrastructure.async_job_repository.diagnostic"))
        previous = ProcurementSheetTests.table(10, day=PREVIOUS)
        self.google.cells[TARGET][0] = list(previous.header)
        await self.sheet.publish(previous)
        await self.step()
        self.saved = self.google.snapshot()
        self.google.swaps = self.google.writes = 0
        self.google.chunks.clear()
        self.publish = self.case.enterContext(patch.object(self.sheet, "publish", wraps=self.sheet.publish))
        self.now += timedelta(days=1)

    async def step(self):
        return await run_scheduled_step(self.job, self.resources)

    async def history(self):
        async with self.resources.database.transaction() as db:
            return (
                await db.execute(select(RUNS).where(RUNS.c.name == self.job.name).order_by(RUNS.c.started_at))
            ).all()

    async def state(self):
        async with self.resources.database.transaction() as db:
            return (await db.execute(select(STATES).where(STATES.c.name == self.job.name))).one()

    async def assert_blocked(self, reason):
        self.publish.assert_not_awaited()
        self.case.assertEqual(self.google.writes, 0)
        self.case.assertEqual(self.google.snapshot(), self.saved)
        state = await self.state()
        self.case.assertEqual(
            (state.status, state.error, state.last_success_at), ("error", reason, self.previous_success)
        )
        last = (await self.history())[-1]
        self.case.assertEqual(
            (last.status, last.error, last.finished_at),
            ("error", reason, self.now.astimezone(UTC).isoformat()),
        )

    async def assert_partial(self, size, *reasons, swaps=1):
        self.case.assertEqual(self.google.swaps, swaps)
        self.case.assertEqual(self.google.marker["status"], "partial")
        self.case.assertEqual(self.google.marker["day"], YESTERDAY.isoformat())
        self.case.assertEqual(len(self.google.read_rows("'ОзонRBM'")), size + 1)
        state = await self.state()
        self.case.assertEqual((state.status, state.last_success_at), ("partial", self.previous_success))
        for reason in (YESTERDAY.isoformat(), *reasons):
            self.case.assertIn(reason, state.error)
        last = (await self.history())[-1]
        self.case.assertEqual((last.status, last.error), ("partial", state.error))

    async def assert_published(self, size, *, swaps=1):
        self.case.assertEqual(self.google.swaps, swaps)
        self.case.assertEqual(self.google.marker["status"], "success")
        self.case.assertTrue(await self.sheet.published(YESTERDAY))
        self.case.assertNotEqual(self.google.markers, self.saved.markers)
        self.case.assertEqual(len(self.google.read_rows("'ОзонRBM'")), size + 1)
        state = await self.state()
        self.case.assertEqual(
            (state.status, state.error, state.last_success_at),
            ("success", None, self.now.astimezone(UTC).isoformat()),
        )
        published = self.google.snapshot()
        self.case.assertIsNone((await self.service.run(YESTERDAY)).error)
        self.case.assertEqual(self.google.snapshot(), published)
        self.case.assertEqual(self.google.swaps, swaps)


ACCOUNTS = (
    ("trusthome", "ByTrustHome", 501, 71),
    ("rockkiddo", "Роккидо", 502, 72),
    ("rimili", "ХочуШар", 503, 73),
    ("tris", "ТРИС", 504, 74),
    ("gogol", "Гоголь", 505, 75),
    ("sokoloff", "Соколофф", 506, 76),
    ("toyka", "TOYKA", 507, 77),
)


class ScheduledSheetCase(repository_tests.ProcurementDatabaseCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.flow = ScheduledSheet(self, self.db, self.repository())
        await self.flow.setup()

    async def seed_accounts(self, *, no_price=(), no_margin=(), invalid_sku=None, secret=False):
        article = "SECRET-ARTICLE" if secret else "A-1"
        product_id = "998877" if secret else "7001"
        async with self.batch():
            for store, _, price, buyout in ACCOUNTS:
                await self.product(
                    store=store,
                    article=article,
                    product_id=product_id,
                    stock=1,
                    sku="12X" if store == invalid_sku else "4455",
                )
                if store not in no_price:
                    await self.full_price(
                        store=store,
                        article=article,
                        product_id=product_id,
                        seller=4567 if secret else price,
                        storefront=4567 if secret else price,
                        card=price - 20,
                    )
                if store not in no_margin:
                    await self.margin(store=store, article=article, buyout=buyout)


class ProcurementRecoveryTests(ScheduledSheetCase):
    # Тест-кейс: потеря ответа с недоступной проверкой маркера.
    # allureid: 27676289-dea0-4a95-8ac4-d734ed2bd11b
    async def test_unknown_publication(self):
        """Тест-кейс: потерян ответ на частичную публикацию и недоступна метка.
        Ожидается ошибка до подтверждения и частичный результат без дублирования записи.
        """
        # Given
        await self.product(store="tris", article="A-1", product_id="7001", stock=1)
        await self.daily_price(store="tris", article="A-1", product_id="7001", seller=500)
        await self.margin(store="tris", article="A-1", buyout=75)
        flow = self.flow
        flow.google.fault = "lost_offline"
        # When
        retry = await flow.step()
        state = await flow.state()
        saved, writes = flow.google.snapshot(), flow.google.writes
        flow.now = retry.astimezone(TIME.moscow_timezone)
        flow.google.fault = ""
        await flow.step()
        # Then
        self.assertEqual((state.status, state.last_success_at), ("error", flow.previous_success))
        self.assertIn("publication_unconfirmed", state.error)
        self.assertEqual((flow.google.snapshot(), flow.google.writes), (saved, writes))
        await flow.assert_partial(1, "tris")
        self.assertEqual([run.status for run in await flow.history()], ["success", "error", "partial"])

    # Тест-кейс: Только идентификаторы во всём отчёте
    # allureid: f94f6de7-a326-4fd4-a995-adc5a7ce46f9
    async def test_identifiers_only(self):
        """Тест-кейс: во всём отчёте заполнены только A–D.
        Ожидается замена десяти строк двумя с прочерками в E–L и две причины ожидания.
        """
        # Given
        await self.product(store="tris", article="A-1", product_id="7001", stock=1)
        await self.product(store="tris", article="B-1", product_id="7002", stock=1)
        # When
        retry = await self.flow.step()
        # Then
        self.assertEqual(retry, self.flow.now + timedelta(seconds=60))
        rows = self.flow.google.cells[TARGET]
        self.assertEqual(
            rows[1:3], [["ТРИС", 4455, 7001, "A-1", *(["—"] * 8)], ["ТРИС", 4455, 7002, "B-1", *(["—"] * 8)]]
        )
        self.assertEqual(rows[3:], [[None] * 12] * 8)
        await self.flow.assert_partial(2, "tris", "missing_prices", "missing_economics")

    # Тест-кейс: Восстановление без смешивания ревизий
    # allureid: a37ae00d-bb3a-40ba-bc3d-4b8793834566
    async def test_recovery_on_fresh_revision(self):
        """Тест-кейс: на трёх ревизиях у кабинета разные пропуски.
        Ожидается дополнение E, затем F, G и L без замены H или добавления нового товара до следующей даты.
        """
        # Given
        flow = self.flow
        await self.seed_accounts(no_price={"tris"}, no_margin={"tris"})
        await self.margin(store="tris", article="A-1", buyout=75)
        prices = table_for(OzonPriceDailyRecord)
        margins = table_for(OzonMarginDailyRecord)

        def tris():
            return [r[3:] for r in flow.google.cells[TARGET] if r[0] == "ТРИС"]

        # When
        self.assertEqual(await flow.step(), flow.now + timedelta(seconds=60))
        await flow.assert_partial(7, "tris", "missing_prices")
        keys = [r[:4] for r in flow.google.cells[TARGET]]
        self.assertEqual(tris(), [["A-1", "—", "—", "—", 75, "—", "—", "—", "—"]])
        flow.now += timedelta(seconds=60)
        self.revision.return_value = ReportRevision((), uuid4())
        async with self.db.transaction(write=True) as db:
            await db.execute(margins.delete().where(margins.c.store_slug == "tris"))
        await self.daily_price(store="tris", article="A-1", product_id="7001", seller=500)
        self.assertEqual(await flow.step(), flow.now + timedelta(seconds=300))
        await flow.assert_partial(7, "tris", swaps=2)
        self.assertEqual(tris(), [["A-1", 500, "—", "—", 75, "—", "—", "—", "—"]])
        flow.now += timedelta(seconds=300)
        self.revision.return_value = ReportRevision((), uuid4())
        async with self.db.transaction(write=True) as db:
            await db.execute(prices.delete().where(prices.c.store_slug == "tris"))
        await self.product(store="tris", article="NEW", product_id="7002", stock=1)
        await self.full_price(
            store="tris", article="A-1", product_id="7001", seller=500, storefront=400, card=380
        )
        await self.margin(store="tris", article="A-1", buyout=65)
        await flow.step()
        # Then
        await flow.assert_published(7, swaps=3)
        self.assertEqual([r[:4] for r in flow.google.cells[TARGET]], keys)
        self.assertEqual(tris(), [["A-1", 500, 400, 380, 75, "—", "—", "—", 20]])
        self.assertEqual(
            [r.status for r in await flow.history()], ["success", "partial", "partial", "success"]
        )
        flow.now = flow.now.replace(hour=5, minute=0) + timedelta(days=1)
        await flow.step()
        self.assertEqual([r[0] for r in tris()], ["A-1", "NEW"])
