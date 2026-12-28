import json
import re
import unittest
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from typing import Any, NamedTuple
from unittest.mock import AsyncMock, patch
from urllib.parse import unquote
from uuid import UUID, uuid4

import httpx
from sqlalchemy import select

from app.application.ozon_cache_revision import ReportRevision
from app.application.ozon_procurement import ProcurementService, build_table
from app.config import settings
from app.core.constants import GOOGLE_WEEK, TIME, JobStatus, ProcurementIssue, WeekIssue
from app.dto.google_week import WeekError
from app.dto.ozon_procurement import (
    ProcurementDates,
    ProcurementDestination,
    ProcurementError,
    ProcurementItem,
    ProcurementRow,
    ProcurementTable,
)
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_job_repository import RUNS, SCHEDULES, SETTINGS, STATES, AsyncJobRepository
from app.infrastructure.orm import OrmBase
from app.infrastructure.ozon_margin_orm import OzonMarginDailyRecord
from app.infrastructure.ozon_prices_orm import OzonPriceDailyRecord
from app.infrastructure.ozon_procurement_orm import ProcurementPublicationRecord
from app.infrastructure.ozon_procurement_publications import OzonProcurementPublications
from app.integrations.google_week_client import GoogleWeekClient
from app.integrations.ozon_procurement_sheet import OzonProcurementSheet
from app.jobs import ozon_procurement
from app.jobs.async_scheduling import run_scheduled_step
from tests.infrastructure import test_ozon_procurement_repository as repository_tests

DOC = "1bbYq1_LywTzXUdkNefInpzWGoBLNMh38M6qf3o0Zz3s"
TARGET = 456853784
YESTERDAY = date(2026, 12, 15)
PREVIOUS = date(2026, 12, 14)
REPORT = date(2026, 12, 27)
HEADER = [
    "УчетнаяЗапись",
    "SKU",
    "product_id",
    "offer_id",
    "ЦенаСУчетомАкций",
    "ЦенаВитрины",
    "ЦенаСКартой",
    "ПроцентВыкупа",
    "Маржа",
    "ROI",
    "Маржинальность",
    "ПроцентСоинвеста",
    "ДРР",
]
PRODUCT = ["ТРИС", 7001, 2233, "0005", 500, 400, "—", 80, 100, 50, 20, 20]
PRICES = ProcurementDates(REPORT, REPORT, REPORT)
NO_CARD = ProcurementDates(REPORT, REPORT, None)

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
        self.ranges: list[str] = []
        self.reads: list[tuple[str, str]] = []
        self.merges: list[GoogleObject] = []
        self.formulas: dict[tuple[int, int], str] = {}
        self.after_check = None
        self.before_check = None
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

    def region(self, address: str) -> tuple[int, int, int | None, int, int]:
        title, a1 = unquote(address).split("!")
        tab = next(t for t in self.tabs.values() if t["title"] == title.strip("'"))
        match = re.fullmatch(r"([AM])(\d*):([LM])(\d*)", a1)
        assert match, a1
        left, start, right, end = match.groups()
        return tab["sheetId"], int(start or 1) - 1, int(end) if end else None, ord(left) - 65, ord(right) - 64

    def read_rows(self, address: str, mode="UNFORMATTED_VALUE") -> list[list[Cell]]:
        if unquote(address) == "'ОзонRBM'":
            key, start, end, left, right = TARGET, 0, None, 0, None
        elif unquote(address) == "'ОзонRBM'!1:1":
            key, start, end, left, right = TARGET, 0, 1, 0, None
        else:
            key, start, end, left, right = self.region(address)
        rows = [row[left:right] for row in self.cells[key][start:end]]
        if key == TARGET and mode == "FORMULA":
            for (index, column), formula in self.formulas.items():
                if start <= index < start + len(rows) and left <= column < left + len(rows[index - start]):
                    rows[index - start][column - left] = formula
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
                for row in cells[key]:
                    row.extend([None] * (grid["columnCount"] - len(row)))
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
                width = source["endColumnIndex"]
                assert width == dest["endColumnIndex"] and width in (12, 13)
                assert width <= tabs[TARGET]["gridProperties"]["columnCount"]
                assert source["endRowIndex"] == dest["endRowIndex"] <= len(cells[TARGET])
                for index in range(source["endRowIndex"]):
                    cells[TARGET][index][:width] = cells[source["sheetId"]][index][:width]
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
                            {
                                "properties": tab,
                                "developerMetadata": self.markers if key == TARGET else [],
                                "merges": self.merges if key == TARGET else [],
                            }
                            for key, tab in self.tabs.items()
                        ],
                    },
                )
            assert path.startswith(f"{DOC}/values/")
            address = path.split("/", 2)[2]
            assert params
            mode = dict(params)["valueRenderOption"]
            assert mode in ("FORMULA", "UNFORMATTED_VALUE")
            if self.before_check and not unquote(address).startswith("'ОзонRBM'"):
                action, self.before_check = self.before_check, None
                action()
            self.reads.append((unquote(address), mode))
            rows = self.read_rows(address, mode)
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
                key, start, end, left, right = self.region(block["range"])
                self.ranges.append(block["range"])
                assert self.tabs[key]["hidden"] and start + len(block["values"]) == end
                for index, row in enumerate(block["values"], start):
                    assert len(row) == right - left and right <= len(self.cells[key][index])
                    self.cells[key][index][left:right] = [None if value == "" else value for value in row]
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
        if self.fault == "lost_drr":
            self.cells[TARGET][1][12] = 12.6
        if self.fault == "lost_offline":
            self.fault = "offline"
            raise WeekError(WeekIssue.GOOGLE, detail="ReadTimeout")
        if self.fault in ("lost", "lost_corrupt", "lost_drr"):
            raise WeekError(WeekIssue.GOOGLE, detail="ReadTimeout")
        return result


class PublicationDatabaseCase(unittest.IsolatedAsyncioTestCase):
    database_url = ""
    publications = table_for(ProcurementPublicationRecord)

    async def open_maps(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "width.sqlite"
        self.db = AsyncDatabase(url=self.database_url, path=path)
        self.addAsyncCleanup(self.db.close)
        async with self.db.transaction(write=True) as conn:
            await conn.run_sync(self.publications.create)

    async def maps(self):
        async with self.db.transaction() as conn:
            return {r.token: r for r in await conn.execute(select(self.publications))}


class ProcurementSheetTests(PublicationDatabaseCase):
    def setUp(self) -> None:
        self.sheet_type = OzonProcurementSheet
        self.destination = ProcurementDestination(document_id=DOC, sheet_id=TARGET)
        self.issue = ProcurementIssue
        self.error = ProcurementError
        self.google = SheetsEmulator()
        self.sheet = self.sheet_type(self.google, self.destination, self.google.publications)

    @staticmethod
    def table(size: int = 6, *, day: date = YESTERDAY, padding: int = 0) -> ProcurementTable:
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
                7 + i if day == PREVIOUS else (12.5 if i == size - 1 else i),
            )
            for i in range(size)
        )
        return ProcurementTable(day=day, rows=rows)

    async def asyncSetUp(self) -> None:
        self.google.cells[TARGET][0] = HEADER[:12]
        self.previous = await self.sheet.publish(self.table(10, day=PREVIOUS))
        self.saved = self.google.snapshot()
        self.google.swaps = self.google.writes = 0
        self.google.chunks.clear()
        self.google.ranges.clear()
        self.google.reads.clear()

    def next_table(self, *args, **kwargs):
        table = self.table(*args, **kwargs)
        return replace(table, expected=self.previous)

    async def use_stored_map(self, width=13):
        await self.open_maps()
        self.sheet = self.sheet_type(self.google, self.destination, OzonProcurementPublications(self.db))
        previous = self.table(10, day=PREVIOUS)
        if width == 12:
            previous = replace(previous, rows=tuple(row._replace(drr=None) for row in previous.rows))
            for row in self.google.cells[TARGET]:
                row[12] = None
        previous = replace(previous, dates=(ProcurementDates(PREVIOUS, PREVIOUS, PREVIOUS),) * 10)
        await install_release(self.google, self.sheet, previous, width=width)
        self.previous = await self.sheet.read(YESTERDAY)
        self.saved = self.google.snapshot()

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
        self.assertEqual(self.saved.rows[3][12], 9)
        self.assertTrue(all(":M" in address for address in self.google.ranges))
        self.assertLessEqual(max(self.google.chunks), limit.max_payload_bytes)
        self.assertEqual(self.google.snapshot(), self.saved)

    # Тест-кейс: Google отклоняет атомарную замену.
    # allureid: 81ba0563-2fbe-46e1-8918-811a9fd5ded1
    async def test_rejected_publication(self) -> None:
        """Тест-кейс: проверенные строки не удалось перенести на рабочий лист.

        Ожидается ошибка публикации, прежние значения, дата и время успеха сохранены.
        """
        # Given
        await self.use_stored_map()
        self.google.fault = "reject"
        # When
        with self.assertRaises(self.error) as error:
            await self.sheet.publish(self.next_table(8))
        # Then
        self.assertEqual(error.exception.code, self.issue.PUBLISH)
        self.assertEqual(self.google.swaps, 1)
        self.assertEqual(self.google.snapshot(), self.saved)
        self.assertEqual([row[12] for row in self.saved.rows[-2:]], [15, 16])
        self.sheet = self.sheet_type(self.google, self.destination, OzonProcurementPublications(self.db))
        self.assertTrue(await self.sheet.published(PREVIOUS))
        self.assertCountEqual([row.confirmed for row in (await self.maps()).values()], [1, 0])

    # Тест-кейс: подтверждение применённой версии после потери ответа.
    # allureid: cd908980-87ab-43b1-a759-1ff6f92bc5e1
    async def test_lost_response(self) -> None:
        """Тест-кейс: ответ на успешно применённую замену потерян.

        Ожидается одна подтверждённая версия без повторной или устаревшей замены.
        """
        # Given
        await self.use_stored_map(width=12)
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
        self.assertEqual((self.google.cells[TARGET][1][12], self.google.cells[TARGET][6][12]), (0, 12.5))
        self.assertEqual(self.google.marker["checksum"], signature(self.google.cells[TARGET][1:7]))
        record = (await self.maps())[version.token]
        self.assertEqual((record.confirmed, record.checksum), (1, version.checksum))
        self.assertEqual(self.google.before_commit, self.saved)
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

        Ожидается прежний адрес, чистый хвост A8:M11 и текстовые прочерки в G2 и M2.
        """
        # Given
        table = self.next_table()
        table = replace(
            table,
            status=JobStatus.PARTIAL,
            rows=(table.rows[0]._replace(card=None, drr=None), *table.rows[1:]),
        )
        self.assertEqual(self.saved.rows[1][6], 380)
        self.assertEqual(self.saved.rows[1][12], 7)
        self.google.tabs[TARGET]["gridProperties"]["columnCount"] = 15
        for row in self.google.cells[TARGET]:
            row.extend([None, None])
        self.google.cells[TARGET][1][13] = "N2"
        self.google.cells[TARGET][10][14] = "O11"
        saved = self.google.snapshot()
        # When
        await self.sheet.publish(table)
        # Then
        props, rows, markers = self.google.snapshot()
        self.assertEqual((props["sheetId"], props["title"]), (TARGET, "ОзонRBM"))
        self.assertEqual(rows[1][6], "—")
        self.assertEqual(rows[1][12], "—")
        self.assertEqual([r[13:] for r in rows], [r[13:] for r in saved.rows])
        self.assertEqual(self.google.before_commit, saved)
        self.assertEqual(
            [row[:13] for row in rows[:7]],
            [list(table.header), *[["—" if cell is None else cell for cell in row] for row in table.rows]],
        )
        self.assertEqual([row[:13] for row in rows[7:11]], [[None] * 13 for _ in range(4)])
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
        """Тест-кейс: именно прочерк в M выводит очередную строку за предел пакета.
        Ожидается расширение рабочего диапазона после проверки нескольких пакетов RAW.
        """
        # Given
        base = self.next_table(41)
        rows = tuple(type(row)(row.account, None, None, row.offer_id, *([None] * 9)) for row in base.rows)
        raw = [["ТРИС", "—", "—", r.offer_id, *(["—"] * 9)] for r in rows]
        limit = replace(GOOGLE_WEEK, max_payload_bytes=raw_size([HEADER, raw[0][:12]]))
        self.assertGreater(raw_size([HEADER, raw[0]]), limit.max_payload_bytes)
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
        self.assertEqual(self.google.cells[TARGET], [HEADER, *raw])
        self.assertEqual(self.google.marker["checksum"], signature(raw))
        self.assertTrue(self.google.ranges[0].endswith("!A1:M1"))
        for address in self.google.ranges:
            self.assertIn(":M", address)
            for mode in ("FORMULA", "UNFORMATTED_VALUE"):
                self.assertIn((address, mode), self.google.reads)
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
        for row in self.google.cells[TARGET]:
            row[12] = None
        self.google.set_marker(day=str(YESTERDAY), version=str(uuid4()), stage_id=1, published_at=published)
        self.google.cells[TARGET][1][6] = None
        before = self.google.snapshot()
        # When
        version = await self.sheet.read(YESTERDAY)
        result = await self.sheet.publish(replace(self.next_table(), expected=version))
        # Then
        self.assertEqual((result.status, result.published_at), ("success", datetime.fromisoformat(published)))
        self.assertEqual(version.width, 12)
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
            self.incomplete(storefront=None, coinvest=None, drr=None),
            storefront=500,
            coinvest=0,
            drr=10,
            status=JobStatus.PARTIAL,
        )
        p1 = self.google.snapshot()
        first, second = table.expected.rows
        p2 = replace(
            table,
            day=day,
            expected=await self.sheet.read(day),
            rows=(first._replace(card=380, drr=12), second),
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
        self.assertEqual(self.google.cells[TARGET][1][12], 12)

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
        """Тест-кейс: закрытие источников подтвердило неприменимость I–K и M.
        Ожидается замена только метки, контрольная сумма прежняя.
        """
        # Given
        await self.use_stored_map()
        table = await self.supplement(
            self.incomplete(card=380, margin=None, roi=None, margin_percent=None, drr=None)
        )
        before = self.google.snapshot()
        checksum = self.google.marker["checksum"]
        # When
        version = await self.sheet.publish(table)
        await self.sheet.publish(replace(table, expected=version))
        # Then
        self.assertEqual(version.status, "success")
        self.assertEqual(self.google.marker["checksum"], checksum)
        self.assertEqual(checksum, signature(before.rows[1:3]))
        self.assertEqual(before.rows[1][12], "—")
        self.assertNotEqual(version.token, table.expected.token)
        record = (await self.maps())[version.token]
        self.assertEqual((record.confirmed, record.checksum), (1, checksum))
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
        previous = ProcurementSheetTests.table(10, day=self.now.date() - timedelta(days=1))
        self.google.cells[TARGET][0] = HEADER[:12]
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


def signature(rows):
    canonical = [[int(v) if isinstance(v, float) and v.is_integer() else v for v in row] for row in rows]
    return sha256(json.dumps(canonical, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def raw_size(values, *, last="M", start=1):
    title = "_checkstock_ozon_procurement_" + "0" * 32
    address = f"'{title}'!A{start}:{last}{start + len(values) - 1}"
    body = {"valueInputOption": "RAW", "data": [{"range": address, "values": values}]}
    return len(httpx.Request("POST", "https://example.test", json=body).content)


async def install_release(google, sheet, table, *, width=12, mapped=True, values=None):
    rows = values or [["—" if field is None else field for field in row[:width]] for row in table.rows]
    google.cells[TARGET][0][:width] = HEADER[:width]
    for index, row in enumerate(rows, start=1):
        google.cells[TARGET][index][:width] = row
    token = str(uuid4())
    checksum = signature(rows)
    marker = dict(
        day=str(table.day),
        version=token,
        published_at=f"{table.day}T23:00:00+00:00",
        stage_id=10,
        row_count=len(rows),
        status=table.status,
        checksum=checksum,
    )
    if mapped:
        marker["provenance"] = True
        await sheet.publications.prepare(sheet.destination, token, checksum, table)
        await sheet.publications.confirm(
            sheet.destination, token, checksum, table.day, table.rows, table.status
        )
    google.markers = [
        {"metadataId": 81, "metadataKey": "checkstock_ozon_procurement", "metadataValue": json.dumps(marker)}
    ]
    return token


class PublicationWidthCase(PublicationDatabaseCase):
    async def asyncSetUp(self):
        await self.open_maps()
        self.source = AsyncMock()
        self.flow = ScheduledSheet(self, self.db, self.source)
        self.flow.now = datetime(2026, 12, 27, 5, tzinfo=TIME.moscow_timezone)
        self.flow.previous_success = self.flow.now.astimezone(UTC).isoformat()
        await self.flow.setup()
        self.google = SheetsEmulator()
        self.restart()
        self.source.load.return_value = (self.item(),)

    def restart(self):
        self.sheet = OzonProcurementSheet(
            self.google,
            ProcurementDestination(document_id=DOC, sheet_id=TARGET),
            OzonProcurementPublications(self.db),
        )
        self.flow.service.sheet = self.sheet

    @staticmethod
    def item(*, card=380, storefront=400, orders=1, drr="12.5", issue=None):
        from tests.application.test_ozon_procurement import economics, product

        daily = economics(purchase=200, expenses=200, orders=orders, buyout=80).model_copy(
            update={"day": REPORT, "margin": Decimal(100), "roi": Decimal(50), "margin_percent": Decimal(20)}
        )
        return ProcurementItem(
            product=product("tris", "0005", "7001", "2233"),
            seller=Decimal(500),
            storefront=Decimal(storefront),
            card=Decimal(card) if card is not None else None,
            dates=PRICES if card is not None else NO_CARD,
            has_margin_snapshot=True,
            economics=daily,
            drr=Decimal(drr) if drr is not None else None,
            drr_issue=issue,
        )

    async def seed(
        self, *, row=PRODUCT, dates=NO_CARD, mapped=True, extra=False, day=REPORT, status=JobStatus.PARTIAL
    ):
        self.google.tabs[TARGET]["gridProperties"].update(rowCount=1000, columnCount=14)
        self.google.cells[TARGET] = [[None] * 14 for _ in range(1000)]
        self.google.cells[TARGET][1][13] = "контроль"
        values = [row]
        if extra:
            values.append(["TOYKA", 7002, 2234, "0005", 500, 400, 0, 80, 100, 50, 20, 20])
        rows = tuple(ProcurementRow(*(None if v == "—" else v for v in fields)) for fields in values)
        table = ProcurementTable(
            day=day, rows=rows, dates=(dates, PRICES) if extra else (dates,), status=status
        )
        self.token = await install_release(
            self.google, self.sheet, table, width=len(row), mapped=mapped, values=values
        )
        self.saved = self.google.snapshot()
        self.initial_maps = await self.maps()

    async def assert_blocked(self, *, expected=None, reason=None):
        before = expected or self.google.snapshot()
        known = await self.maps()
        await self.flow.step()
        state = await self.flow.state()
        self.assertEqual(state.status, "error", state.error)
        self.assertEqual(state.last_success_at, self.flow.previous_success)
        self.assertEqual((await self.flow.history())[-1].error, state.error)
        if reason:
            self.assertIn(reason, state.error)
        self.assertEqual(self.google.snapshot(), before)
        self.assertEqual((self.google.swaps, self.google.marker_updates), (0, 0))
        self.assertEqual({k: r for k, r in (await self.maps()).items() if r.confirmed}, known)
        self.assertEqual(self.google.cells[0], [["Ракета"]])
        self.assertEqual(self.google.cells[982581636], [["Озон"]])

    async def assert_published(self, expected, *, status=JobStatus.SUCCESS, dates=PRICES):
        state = await self.flow.state()
        self.assertEqual(state.status, status, state.error)
        self.assertEqual((self.google.swaps, self.google.marker_updates), (1, 0))
        self.assertEqual(self.google.before_commit, self.saved)
        for mode in ("FORMULA", "UNFORMATTED_VALUE"):
            self.assertEqual(self.google.read_rows("'ОзонRBM'!A1:M", mode), [HEADER, expected])
        marker = self.google.marker
        version = marker["version"]
        self.assertEqual(UUID(version).version, 4)
        self.assertEqual(
            (marker["day"], marker["row_count"], marker["status"], marker["provenance"]),
            (str(REPORT), 1, status, True),
        )
        self.assertEqual(marker["checksum"], signature([expected]))
        self.assertEqual(
            state.last_success_at,
            marker["published_at"].replace("Z", "+00:00")
            if status == JobStatus.SUCCESS
            else self.flow.previous_success,
        )
        maps = await self.maps()
        record = maps[version]
        self.assertEqual(
            (record.document_id, record.sheet_id, record.confirmed, record.day, record.checksum),
            (DOC, TARGET, 1, str(REPORT), marker["checksum"]),
        )
        self.assertEqual(
            json.loads(record.payload)["origins"],
            [
                dict(
                    account="ТРИС",
                    sku=7001,
                    product_id=2233,
                    offer_id="0005",
                    seller=str(dates.seller),
                    storefront=str(dates.storefront),
                    card=str(dates.card) if dates.card else None,
                )
            ],
        )
        if self.saved.markers:
            self.assertEqual(self.google.cells[TARGET][1][13], "контроль")
            self.assertNotEqual(version, self.token)
            self.assertNotEqual(marker["checksum"], self.initial_maps[self.token].checksum)
            self.assertEqual(maps[self.token], self.initial_maps[self.token])
            self.assertEqual(len(maps), 2)
        else:
            self.assertEqual(len(maps), 1)
        writes = self.google.writes
        self.restart()
        result = await self.flow.service.run(REPORT)
        self.assertEqual(result.status, status)
        self.assertEqual(result.published_at, datetime.fromisoformat(marker["published_at"]))
        self.assertEqual((self.google.writes, self.google.marker), (writes, marker))
        self.assertEqual(await self.maps(), maps)
        self.assertEqual(self.google.cells[0], [["Ракета"]])
        self.assertEqual(self.google.cells[982581636], [["Озон"]])


class SheetWidthTests(PublicationWidthCase):
    # Тест-кейс: первая выдача на пустой сетке из двенадцати столбцов.
    # allureid: ad8f1cd0-b901-422f-af85-8e179db55a0b
    async def test_empty_grid(self):
        """Тест-кейс: первая выдача на пустой сетке из двенадцати столбцов.
        Ожидается одна атомарная запись A–M и карты без повторной замены.
        """
        # Given
        self.saved = self.google.snapshot()
        self.assertEqual(self.saved.properties["gridProperties"], {"rowCount": 2, "columnCount": 12})
        # When
        await self.flow.step()
        # Then
        self.assertEqual(self.google.tabs[TARGET]["gridProperties"], {"rowCount": 2, "columnCount": 13})
        await self.assert_published([*PRODUCT[:6], 380, *PRODUCT[7:], 12.5])

    # Тест-кейс: нулевое значение в M1000 за пределами старой выдачи.
    # allureid: deb75351-4839-4e43-8c9d-bb33314324b7
    async def test_zero_at_bottom(self):
        """Тест-кейс: нулевое значение в M1000 за пределами старой выдачи.
        Ожидается отказ с сохранением чужого нуля и прежнего выпуска.
        """
        # Given
        await self.seed()
        self.google.cells[TARGET][999][12] = 0
        # When
        await self.assert_blocked()
        # Then
        self.assertEqual(self.google.cells[TARGET][999][12], 0)
        self.assertIsNone(self.google.cells[TARGET][0][12])

    # Тест-кейс: внешняя формула с пустым результатом в M2.
    # allureid: ea9c3bc2-2513-40f1-bced-90eb44fb29c5
    async def test_empty_formula(self):
        """Тест-кейс: внешняя формула с пустым результатом в M2.
        Ожидается сохранение формулы и исходной строки A–L.
        """
        # Given
        await self.seed()
        self.google.formulas[1, 12] = '=""'
        self.assertEqual(self.google.read_rows("'ОзонRBM'!M2:M2"), [])
        # When
        await self.assert_blocked()
        # Then
        self.assertEqual(self.google.read_rows("'ОзонRBM'!M2:M2", "FORMULA"), [['=""']])

    # Тест-кейс: при проверке скрытого листа объединены M1000 и N1000.
    # allureid: 94c66092-2a3a-4fa1-b4ce-293489d25360
    async def test_merged_during_staging(self):
        """Тест-кейс: при проверке скрытого листа объединены M1000 и N1000.
        Ожидается блокировка копирования при неизменных данных и метке.
        """
        # Given
        await self.seed()
        area = dict(
            sheetId=TARGET, startRowIndex=999, endRowIndex=1000, startColumnIndex=12, endColumnIndex=14
        )
        self.google.after_check = lambda: self.google.merges.append(area)
        # When
        await self.assert_blocked()
        # Then
        self.assertEqual(self.google.merges, [area])
        self.assertTrue(self.google.chunks)

    # Тест-кейс: над данными A–L добавлен латинский заголовок DRR.
    # allureid: 9f1cf5f8-6a4f-4297-932c-dd309e0b0684
    async def test_latin_header(self):
        """Тест-кейс: над данными A–L добавлен латинский заголовок DRR.
        Ожидается ошибка назначения до первой записи.
        """
        # Given
        await self.seed()
        self.google.cells[TARGET][0][12] = "DRR"
        # When
        await self.assert_blocked(reason=ProcurementIssue.DESTINATION)
        # Then
        self.assertEqual(self.google.writes, 0)

    # Тест-кейс: в M2 появилось чужое число после подготовки скрытого листа.
    # allureid: b387af7b-a541-4acc-bf77-17841c459ee9
    async def test_manual_drr_during_staging(self):
        """Тест-кейс: в M2 появилось чужое число после подготовки скрытого листа.
        Ожидается сохранение числа 77 и прежней метки.
        """
        # Given
        await self.seed()
        changed = self.google.snapshot()
        changed.rows[1][12] = 77
        self.google.after_check = lambda: self.google.install(changed)
        # When
        await self.assert_blocked(expected=changed)
        # Then
        self.assertTrue(self.google.chunks)
        self.assertEqual(self.google.cells[TARGET][1][12], 77)

    # Тест-кейс: из старой версии без карты исчезла последняя строка.
    # allureid: 69c349ef-57d6-4fc0-bc9f-4a572a3784a4
    async def test_legacy_count(self):
        """Тест-кейс: из старой версии без карты исчезла последняя строка.
        Ожидается отказ из-за расхождения числа строк с меткой V1.
        """
        # Given
        await self.seed(mapped=False, extra=True)
        self.google.cells[TARGET][2][:12] = [None] * 12
        # When
        await self.assert_blocked(reason=ProcurementIssue.ROW_COUNT)
        # Then
        self.assertEqual(self.google.marker["row_count"], 2)

    # Тест-кейс: контрольная сумма старой версии включает текстовый ноль в E.
    # allureid: dbaef3f7-508d-4e58-969c-657ed71ca1af
    async def test_legacy_text_number(self):
        """Тест-кейс: контрольная сумма старой версии включает текстовый ноль в E.
        Ожидается блокировка расширения из-за неверного типа цены.
        """
        # Given
        row = [*PRODUCT[:4], "0", *PRODUCT[5:11], "—"]
        await self.seed(row=row, mapped=False)
        # When
        await self.assert_blocked(reason=ProcurementIssue.CONTENT)
        # Then
        self.assertEqual(self.google.marker["checksum"], signature([row]))

    # Тест-кейс: число в L2 старой версии заменено формулой с тем же результатом.
    # allureid: 69952b1d-1b75-49d5-b40b-40f76cf2e111
    async def test_legacy_formula(self):
        """Тест-кейс: число в L2 старой версии заменено формулой с тем же результатом.
        Ожидается блокировка дополнения при совпадении контрольной суммы значений.
        """
        # Given
        await self.seed(mapped=False)
        self.google.formulas[1, 11] = "=10+10"
        self.assertEqual(self.google.read_rows("'ОзонRBM'!A2:L"), [PRODUCT])
        # When
        await self.assert_blocked(reason=ProcurementIssue.CONTENT)
        # Then
        self.assertEqual(self.google.read_rows("'ОзонRBM'!A2:L", "FORMULA")[0][11], "=10+10")

    # Тест-кейс: в сетке без метки и заголовка заполнена только M1000.
    # allureid: 1af8aac9-745b-4784-8c53-6fe53464108f
    async def test_no_header_with_tail(self):
        """Тест-кейс: в сетке без метки и заголовка заполнена только M1000.
        Ожидается отказ без перезаписи или подготовки карты.
        """
        # Given
        self.google.tabs[TARGET]["gridProperties"].update(rowCount=1000, columnCount=13)
        self.google.cells[TARGET] = [[None] * 13 for _ in range(1000)]
        self.google.cells[TARGET][-1][12] = 7
        # When
        await self.assert_blocked(reason=ProcurementIssue.DESTINATION)
        # Then
        self.assertEqual(self.google.writes, 0)
        self.assertFalse(await self.maps())

    # Тест-кейс: в последней порции M стала строкой вместо числа.
    # allureid: 83b7732d-a7fd-424c-ae29-dd97592f92c7
    async def test_last_drr_type(self):
        """Тест-кейс: в последней порции M стала строкой вместо числа.
        Ожидается отказ до копирования и подтверждения новой карты.
        """
        # Given
        previous = REPORT - timedelta(days=1)
        await self.seed(
            row=[*PRODUCT[:6], 380, *PRODUCT[7:], 9],
            dates=ProcurementDates(previous, previous, previous),
            day=previous,
            status=JobStatus.SUCCESS,
        )
        item = self.item(drr="0")
        self.source.load.return_value = tuple(
            replace(
                item,
                product=item.product.model_copy(
                    update={"article": f"{n:06}", "mp_product_id": str(2000 + n), "mp_sku": str(7000 + n)}
                ),
            )
            for n in range(1, 51)
        )

        def corrupt():
            key = next(key for key, tab in self.google.tabs.items() if tab.get("hidden"))
            rows = self.google.cells[key]
            self.assertEqual([row[12] for row in rows[1:]], [0] * 50)
            rows[-1][12] = "0"

        self.google.before_check = corrupt
        # When
        with patch(
            "app.integrations.ozon_procurement_sheet.GOOGLE_WEEK",
            replace(GOOGLE_WEEK, max_payload_bytes=1024),
        ):
            await self.assert_blocked(reason=ProcurementIssue.CONTENT)
        # Then
        self.assertGreaterEqual(len(self.google.chunks), 3)
        self.assertIsNone(self.google.before_check)
        self.assertEqual(self.google.marker["day"], str(previous))

    # Тест-кейс: число в M подменено формулой с тем же результатом.
    # allureid: 010f1c80-49a2-438f-ac8b-856741c47bc1
    async def test_formula_in_drr(self):
        """Тест-кейс: число в M подменено формулой с тем же результатом.
        Ожидается сохранение формулы и запрет дополнения G.
        """
        # Given
        row = [*PRODUCT, 12]
        await self.seed(row=row)
        self.google.formulas[1, 12] = "=6+6"
        self.assertEqual(signature(self.google.read_rows("'ОзонRBM'!A2:M")), self.google.marker["checksum"])
        # When
        await self.assert_blocked(reason=ProcurementIssue.CONTENT)
        # Then
        self.assertEqual(self.google.read_rows("'ОзонRBM'!M2:M", "FORMULA"), [["=6+6"]])
        self.assertEqual(self.google.cells[TARGET][1][6], "—")

    # Тест-кейс: полная строка A–M превышает предел RAW из-за одного прочерка.
    # allureid: 9c6467da-d632-4ba7-80de-74a441ef768e
    async def test_oversized_row(self):
        """Тест-кейс: полная строка A–M превышает предел RAW из-за одного прочерка.
        Ожидается отказ до отправки без усечения строки.
        """
        # Given
        previous = REPORT - timedelta(days=1)
        await self.seed(
            row=[*PRODUCT[:6], 380, *PRODUCT[7:], 9],
            dates=ProcurementDates(previous, previous, previous),
            day=previous,
            status=JobStatus.SUCCESS,
        )
        item = self.item(drr=None)
        item = replace(item, product=item.product.model_copy(update={"article": "0005" + "Ш" * 500}))
        self.source.load.return_value = (item,)
        row = [v if v is not None else "—" for v in build_table(REPORT, (item,)).rows[0]]
        limit = raw_size([row[:12]], last="L", start=2)
        self.assertLess(raw_size([HEADER]), limit)
        self.assertGreater(raw_size([row], start=2), limit)
        # When
        with patch(
            "app.integrations.ozon_procurement_sheet.GOOGLE_WEEK",
            replace(GOOGLE_WEEK, max_payload_bytes=limit),
        ):
            await self.assert_blocked(reason=ProcurementIssue.STAGING)
        # Then
        self.assertTrue(all(size <= limit for size in self.google.chunks))

    # Тест-кейс: кандидат меняет только известный ДРР.
    # allureid: a8f62d71-f1f1-4900-be96-02554a35e251
    async def test_known_drr(self):
        """Тест-кейс: кандидат меняет только известный ДРР.
        Ожидается сохранение M при дополнении и отказ при прямой попытке замены.
        """
        # Given
        await self.seed(row=[*PRODUCT, 12.5])
        self.source.load.return_value = (self.item(card=None, drr="15"),)
        original = await self.sheet.read(REPORT)
        # When
        await self.flow.step()
        changed = replace(
            build_table(REPORT, self.source.load.return_value, original),
            rows=(original.rows[0]._replace(drr=15),),
        )
        with self.assertRaises(ProcurementError) as error:
            await self.sheet.publish(changed)
        # Then
        self.assertEqual(error.exception.code, ProcurementIssue.CONTENT)
        state = await self.flow.state()
        self.assertEqual((state.status, state.last_success_at), ("partial", self.flow.previous_success))
        self.assertIn("tris G", state.error)
        self.assertNotIn("tris M", state.error)
        self.assertEqual(self.google.snapshot(), self.saved)
        self.assertEqual(self.google.writes, 0)
        self.assertEqual(await self.maps(), self.initial_maps)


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
        Ожидается замена десяти строк двумя с прочерками в E–M и две причины ожидания.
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
            rows[1:3], [["ТРИС", 4455, 7001, "A-1", *(["—"] * 9)], ["ТРИС", 4455, 7002, "B-1", *(["—"] * 9)]]
        )
        self.assertEqual(rows[3:], [[None] * 13] * 8)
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
        self.assertEqual(tris(), [["A-1", "—", "—", "—", 75, "—", "—", "—", "—", "—"]])
        flow.now += timedelta(seconds=60)
        self.revision.return_value = ReportRevision((), uuid4())
        async with self.db.transaction(write=True) as db:
            await db.execute(margins.delete().where(margins.c.store_slug == "tris"))
        await self.daily_price(store="tris", article="A-1", product_id="7001", seller=500)
        self.assertEqual(await flow.step(), flow.now + timedelta(seconds=300))
        await flow.assert_partial(7, "tris", swaps=2)
        self.assertEqual(tris(), [["A-1", 500, "—", "—", 75, "—", "—", "—", "—", "—"]])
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
        self.assertEqual(tris(), [["A-1", 500, 400, 380, 75, "—", "—", "—", 20, "—"]])
        self.assertEqual(
            [r.status for r in await flow.history()], ["success", "partial", "partial", "success"]
        )
        flow.now = flow.now.replace(hour=5, minute=0) + timedelta(days=1)
        await flow.step()
        self.assertEqual([r[0] for r in tris()], ["A-1", "NEW"])
