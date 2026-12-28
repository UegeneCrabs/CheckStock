import asyncio
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from hashlib import sha256
from http import HTTPStatus
from typing import Literal
from urllib.parse import quote
from uuid import UUID, uuid4

from pydantic import UUID4, AwareDatetime, BaseModel, Field, TypeAdapter

from app.application.ozon_procurement import price_dates, validate_transition
from app.application.ports import ProcurementPublications
from app.core.constants import GOOGLE_WEEK, OZON_PROCUREMENT, JobStatus, ProcurementColumn, ProcurementIssue
from app.dto.google_week import GridBounds, GridRange, SheetProperties, WeekError
from app.dto.ozon_procurement import (
    ProcurementDates,
    ProcurementDestination,
    ProcurementError,
    ProcurementRow,
    ProcurementTable,
    ProcurementVersion,
)
from app.integrations.google_week_client import GoogleWeekClient


class _Version(BaseModel, extra="forbid"):
    day: date
    version: UUID4
    published_at: AwareDatetime
    stage_id: int = Field(gt=0, le=OZON_PROCUREMENT.max_sheet_id)


class _Publication(_Version):
    provenance: Literal[True] | None = None
    status: Literal[JobStatus.PARTIAL, JobStatus.SUCCESS]
    row_count: int = Field(gt=0)
    checksum: str = Field(pattern=r"^[a-f0-9]{64}$")


_MARKER: TypeAdapter[_Publication | _Version] = TypeAdapter(_Publication | _Version)
_ROW = TypeAdapter(ProcurementRow)


class _Metadata(BaseModel):
    metadataId: int
    metadataKey: str
    metadataValue: str = ""


class _Properties(SheetProperties):
    hidden: bool = False

    def is_stage(self) -> bool:
        return (
            self.hidden
            and self.sheetType == "GRID"
            and self.gridProperties.columnCount in (OZON_PROCUREMENT.legacy_width, OZON_PROCUREMENT.width)
            and re.fullmatch(
                re.escape(OZON_PROCUREMENT.stage_title) + r"_[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}",
                self.title,
            )
            is not None
        )


class _Sheet(BaseModel):
    properties: _Properties
    developerMetadata: tuple[_Metadata, ...] = ()
    merges: tuple[GridRange, ...] = ()


class _DocumentProperties(BaseModel):
    locale: str


class _Document(BaseModel):
    spreadsheetId: str
    properties: _DocumentProperties
    sheets: tuple[_Sheet, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _State:
    target: _Properties
    width: int
    sheets: tuple[_Properties, ...]
    metadata: _Metadata | None
    marker: _Version | None

    @property
    def last_stage_id(self) -> int:
        return max(
            (
                self.marker.stage_id if self.marker else 0,
                *(sheet.sheetId for sheet in self.sheets if sheet.is_stage()),
            )
        )

    def next_stage(self, version: UUID, rows: int) -> _Properties:
        occupied = {sheet.sheetId for sheet in self.sheets}
        next_id = self.last_stage_id + 1
        while next_id in occupied:
            next_id += 1
        if next_id > OZON_PROCUREMENT.max_sheet_id:
            raise ProcurementError(ProcurementIssue.STAGING)
        return _Properties(
            sheetId=next_id,
            title=f"{OZON_PROCUREMENT.stage_title}_{version.hex}",
            hidden=True,
            gridProperties=GridBounds(rowCount=rows, columnCount=OZON_PROCUREMENT.width),
        )


type _Row = tuple[str | int | float, ...]


def _raw(row: ProcurementRow) -> _Row:
    return tuple(OZON_PROCUREMENT.dash if cell is None else cell for cell in row)


def _checksum(rows: tuple[_Row, ...]) -> str:
    canonical = tuple(
        tuple(int(cell) if isinstance(cell, float) and cell.is_integer() else cell for cell in row)
        for row in rows
    )
    return sha256(
        json.dumps(canonical, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    ).hexdigest()


class _SheetValues(BaseModel, frozen=True):
    values: tuple[_Row, ...] = ()

    def products(self, width: int) -> tuple[ProcurementRow, ...]:
        products: list[ProcurementRow] = []
        for line in self.values:
            if len(line) != width:
                raise ProcurementError(ProcurementIssue.CONTENT)
            cells = tuple(
                None
                if value == OZON_PROCUREMENT.dash and i not in (0, 3)
                else int(value)
                if isinstance(value, float) and value.is_integer()
                else value
                for i, value in enumerate(line)
            )
            try:
                products.append(_ROW.validate_python(cells, strict=True))
            except ValueError as exc:
                raise ProcurementError(ProcurementIssue.CONTENT) from exc
        return tuple(products)

    @property
    def checksum(self) -> str:
        return _checksum(self.values)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Chunk:
    address: str
    rows: tuple[_Row, ...]

    def check(self, actual: _SheetValues) -> None:
        if len(actual.values) != len(self.rows):
            raise ProcurementError(ProcurementIssue.ROW_COUNT)
        if actual.values != self.rows:
            raise ProcurementError(ProcurementIssue.CONTENT)


def _chunks(title: str, raw: _SheetValues) -> Iterator[_Chunk]:
    rows: tuple[_Row, ...] = (OZON_PROCUREMENT.header, *raw.values)
    last = ProcurementColumn.DRR
    widest = f"'{title}'!A{len(rows)}:{last}{len(rows)}"
    envelope = {"valueInputOption": "RAW", "data": [{"range": widest, "values": []}]}
    available = GOOGLE_WEEK.max_payload_bytes - len(json.dumps(envelope, separators=(",", ":")).encode())
    start = size = 0
    for index, row in enumerate(rows):
        length = len(json.dumps(row, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode())
        if length > available:
            raise ProcurementError(ProcurementIssue.STAGING)
        if size + length > available:
            yield _Chunk(address=f"'{title}'!A{start + 1}:{last}{index}", rows=rows[start:index])
            start, size = index, 0
        size += length + len(",")
    yield _Chunk(address=f"'{title}'!A{start + 1}:{last}{len(rows)}", rows=rows[start:])


class OzonProcurementSheet:
    def __init__(
        self,
        google: GoogleWeekClient,
        destination: ProcurementDestination,
        publications: ProcurementPublications,
    ):
        self.publications = publications
        self.google = google
        self.destination = destination

    async def _read(self, address: str, *, formulas: bool = False) -> _SheetValues:
        response = await self.google.request(
            "GET",
            f"{self.destination.document_id}/values/{quote(address, safe='')}",
            params=[("valueRenderOption", "FORMULA" if formulas else "UNFORMATTED_VALUE")],
        )
        try:
            return _SheetValues.model_validate_json(response.content, strict=True)
        except ValueError as exc:
            raise ProcurementError(ProcurementIssue.CONTENT) from exc

    async def _inspect(self) -> _State:
        doc_id = self.destination.document_id
        if doc_id != OZON_PROCUREMENT.document_id or self.destination.sheet_id != OZON_PROCUREMENT.sheet_id:
            raise ProcurementError(ProcurementIssue.DESTINATION)
        try:
            response = await self.google.request(
                "GET", doc_id, params=[("fields", OZON_PROCUREMENT.metadata_fields)]
            )
            document = _Document.model_validate(response.json())
            target = next(
                sheet for sheet in document.sheets if sheet.properties.sheetId == self.destination.sheet_id
            )
            props = target.properties
            if (
                document.spreadsheetId != doc_id
                or document.properties.locale != OZON_PROCUREMENT.locale
                or props.title != OZON_PROCUREMENT.sheet_title
                or props.sheetType != "GRID"
                or props.hidden
                or any(area.startColumnIndex < OZON_PROCUREMENT.width for area in target.merges)
            ):
                raise ValueError
            markers = [m for m in target.developerMetadata if m.metadataKey == OZON_PROCUREMENT.marker_key]
            if len(markers) > 1:
                raise ValueError
            marker = _MARKER.validate_json(markers[0].metadataValue, strict=True) if markers else None
            if (
                isinstance(marker, _Publication)
                and "provenance" in marker.model_fields_set
                and not marker.provenance
            ):
                raise ValueError
            title = f"'{props.title}'"
            header = (await self._read(f"{title}!1:1", formulas=True)).values
            width = 0
            if header:
                width = len(header[0])
                if (
                    width not in (OZON_PROCUREMENT.legacy_width, OZON_PROCUREMENT.width)
                    or tuple(header[0]) != OZON_PROCUREMENT.header[:width]
                ):
                    raise ValueError
                if not isinstance(marker, _Publication):
                    if marker and width != OZON_PROCUREMENT.legacy_width:
                        raise ValueError
                    if props.gridProperties.columnCount >= OZON_PROCUREMENT.width:
                        column = ProcurementColumn.DRR
                        address = f"{title}!{column}2:{column}"
                        formulas = await self._read(address, formulas=True)
                        if formulas.values or (await self._read(address)).values:
                            raise ValueError
            elif marker or (await self._read(title, formulas=True)).values:
                raise ValueError
            return _State(
                target=props,
                width=width,
                sheets=tuple(sheet.properties for sheet in document.sheets),
                metadata=markers[0] if markers else None,
                marker=marker,
            )
        except (WeekError, StopIteration, ValueError, AttributeError) as exc:
            raise ProcurementError(ProcurementIssue.DESTINATION) from exc

    async def _confirmed_rows(self, marker: _Publication, state: _State) -> tuple[ProcurementRow, ...]:
        last = (
            ProcurementColumn.DRR
            if state.target.gridProperties.columnCount >= OZON_PROCUREMENT.width
            else ProcurementColumn.DISCOUNT
        )
        address = f"'{OZON_PROCUREMENT.sheet_title}'!A2:{last}"
        stored = await self._read(address)
        if len(stored.values) != marker.row_count:
            raise ProcurementError(ProcurementIssue.ROW_COUNT)
        rows = stored.products(state.width)
        if stored.checksum != marker.checksum:
            raise ProcurementError(ProcurementIssue.CONTENT)
        _Chunk(address=address, rows=stored.values).check(await self._read(address, formulas=True))
        return rows

    async def _version(self, state: _State, day: date) -> ProcurementVersion | None:
        marker = state.marker
        if not marker:
            return None
        if marker.day > day:
            raise ProcurementError(ProcurementIssue.NEWER)
        rows: tuple[ProcurementRow, ...] = ()
        status = JobStatus.SUCCESS
        dates: tuple[ProcurementDates, ...] = ()
        if isinstance(marker, _Publication):
            status = marker.status
            try:
                checked = await self._confirmed_rows(marker, state)
            except (WeekError, ValueError, AttributeError) as exc:
                raise ProcurementError(ProcurementIssue.DESTINATION) from exc
            verified: tuple[ProcurementDates, ...] = ()
            if marker.provenance:
                verified = await self.publications.confirm(
                    self.destination, str(marker.version), marker.checksum, marker.day, checked, status
                )
            if marker.day == day and status == JobStatus.PARTIAL:
                rows = checked
                dates = verified
        return ProcurementVersion(
            width=state.width,
            day=marker.day,
            status=status,
            token=str(marker.version),
            checksum=marker.checksum if isinstance(marker, _Publication) else "",
            dates=dates,
            published_at=marker.published_at,
            rows=rows,
        )

    async def read(self, day: date) -> ProcurementVersion | None:
        return await self._version(await self._inspect(), day)

    async def published(self, day: date) -> bool:
        version = await self.read(day)
        return version is not None and version.day == day and version.status == JobStatus.SUCCESS

    async def _stage(self, state: _State, stage: _Properties, rows: _SheetValues) -> None:
        chunks = tuple(_chunks(stage.title, rows))
        requests: list[dict[str, object]] = [
            {"deleteSheet": {"sheetId": tab.sheetId}} for tab in state.sheets if tab.is_stage()
        ]
        requests.append({"addSheet": {"properties": stage.model_dump()}})
        doc_id = self.destination.document_id
        await self.google.request("POST", f"{doc_id}:batchUpdate", body={"requests": requests})
        for chunk in chunks:
            await self.google.request(
                "POST",
                f"{doc_id}/values:batchUpdate",
                body={"valueInputOption": "RAW", "data": [{"range": chunk.address, "values": chunk.rows}]},
            )

    @staticmethod
    def _copy(requests: list[dict[str, object]], target: _Properties, stage: _Properties) -> None:
        grid = target.gridProperties
        size = stage.gridProperties
        if grid.rowCount < size.rowCount or grid.columnCount < size.columnCount:
            dimensions = GridBounds(
                rowCount=max(grid.rowCount, size.rowCount),
                columnCount=max(grid.columnCount, size.columnCount),
            )
            requests.append(
                {
                    "updateSheetProperties": {
                        "properties": {"sheetId": target.sheetId, "gridProperties": dimensions.model_dump()},
                        "fields": "gridProperties.rowCount,gridProperties.columnCount",
                    }
                }
            )
        area = GridRange(sheetId=target.sheetId, endColumnIndex=size.columnCount)
        requests.append(
            {"updateCells": {"range": area.model_dump(exclude_none=True), "fields": "userEnteredValue"}}
        )
        destination = area.model_copy(update={"endRowIndex": size.rowCount})
        requests.append(
            {
                "copyPaste": {
                    "source": destination.model_copy(update={"sheetId": stage.sheetId}).model_dump(),
                    "destination": destination.model_dump(),
                    "pasteType": "PASTE_VALUES",
                }
            }
        )

    async def _commit(
        self, state: _State, stage: _Properties | None, marker: _Publication
    ) -> ProcurementVersion:
        requests: list[dict[str, object]] = []
        if stage:
            self._copy(requests, state.target, stage)
        if state.metadata is None:
            requests.append(
                {
                    "createDeveloperMetadata": {
                        "developerMetadata": {
                            "location": {"sheetId": state.target.sheetId},
                            "visibility": "DOCUMENT",
                            "metadataKey": OZON_PROCUREMENT.marker_key,
                            "metadataValue": marker.model_dump_json(),
                        }
                    }
                }
            )
        else:
            lookup: dict[str, object] = {"metadataId": state.metadata.metadataId}
            if stage is None:
                lookup["metadataValue"] = state.metadata.metadataValue
            requests.append(
                {
                    "updateDeveloperMetadata": {
                        "dataFilters": [{"developerMetadataLookup": lookup}],
                        "developerMetadata": {"metadataValue": marker.model_dump_json()},
                        "fields": "metadataValue",
                    }
                }
            )
        requests.extend(
            {"deleteSheet": {"sheetId": sheet.sheetId}} for sheet in state.sheets if sheet.is_stage()
        )
        try:
            await self.google.request(
                "POST", f"{self.destination.document_id}:batchUpdate", body={"requests": requests}
            )
        except WeekError as exc:
            if (
                exc.problem.status
                and exc.problem.status < HTTPStatus.INTERNAL_SERVER_ERROR
                and exc.problem.status != HTTPStatus.REQUEST_TIMEOUT
            ):
                raise ProcurementError(ProcurementIssue.PUBLISH) from exc
        try:
            current = await self._inspect()
            if current.marker != marker:
                raise ProcurementError(ProcurementIssue.UNKNOWN)
            version = await self._version(current, marker.day)
            if version is None:
                raise ProcurementError(ProcurementIssue.UNKNOWN)
            return version
        except ProcurementError as exc:
            raise ProcurementError(ProcurementIssue.UNKNOWN) from exc

    async def publish(self, table: ProcurementTable) -> ProcurementVersion:
        state = await self._inspect()
        previous = await self._version(state, table.day)
        if previous != table.expected:
            raise ProcurementError(ProcurementIssue.CONTENT)
        if not table.rows:
            raise ProcurementError(ProcurementIssue.EMPTY)
        status = table.status
        if status not in (JobStatus.PARTIAL, JobStatus.SUCCESS):
            raise ProcurementError(ProcurementIssue.CONTENT)
        marker_only = False
        if previous and previous.day == table.day:
            if previous.status == JobStatus.SUCCESS:
                return previous
            marker_only = previous.width == OZON_PROCUREMENT.width and previous.rows == table.rows
        validate_transition(table)
        if not table.dates:
            table = replace(table, dates=tuple(price_dates(row, table.day) for row in table.rows))
        if (
            previous
            and marker_only
            and table.status == previous.status
            and (not previous.dates or previous.dates == table.dates)
        ):
            return previous

        raw = _SheetValues(values=tuple(_raw(row) for row in table.rows))
        version = uuid4()
        stage = None
        if not marker_only:
            stage = state.next_stage(version, len(raw.values) + 1)
            try:
                await self._stage(state, stage, raw)
            except (WeekError, ValueError, AttributeError) as exc:
                raise ProcurementError(ProcurementIssue.STAGING) from exc
        checksum = raw.checksum
        await self.publications.prepare(self.destination, str(version), checksum, table)
        try:
            if stage:
                try:
                    for chunk in _chunks(stage.title, raw):
                        chunk.check(await self._read(chunk.address))
                        chunk.check(await self._read(chunk.address, formulas=True))
                except (WeekError, ValueError, AttributeError) as exc:
                    raise ProcurementError(ProcurementIssue.STAGING) from exc
            current = await self._inspect()
            if (
                await self._version(current, table.day) != previous
                or current.metadata != state.metadata
                or current.width != state.width
            ):
                raise ProcurementError(ProcurementIssue.CONTENT)
            if stage and stage not in current.sheets:
                raise ProcurementError(ProcurementIssue.STAGING)
            marker = _Publication(
                day=table.day,
                version=version,
                published_at=datetime.now(UTC),
                stage_id=stage.sheetId if stage else current.last_stage_id,
                status=status,
                row_count=len(raw.values),
                checksum=checksum,
                provenance=True,
            )
            if table.operations:
                await self.publications.reserve(str(version), table)
            if table.guard:
                await table.guard()
        except (Exception, asyncio.CancelledError):
            if table.operations:
                await self.publications.discard(str(version))
            raise
        try:
            return await self._commit(current, stage, marker)
        except ProcurementError as exc:
            if table.operations and exc.code == ProcurementIssue.PUBLISH:
                await self.publications.discard(str(version))
            raise
