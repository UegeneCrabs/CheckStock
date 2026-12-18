from dataclasses import dataclass
from datetime import date, timedelta
from hashlib import sha256

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.constants import OZON_PROCUREMENT, JobStatus, ProcurementColumn, ProcurementIssue
from app.dto.ozon_procurement import (
    ProcurementDates,
    ProcurementDestination,
    ProcurementError,
    ProcurementRow,
    ProcurementTable,
)
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.ozon_procurement_orm import ProcurementPublicationRecord, ProcurementRecoveryRecord

_PUBLICATIONS = table_for(ProcurementPublicationRecord)
_OPERATIONS = table_for(ProcurementRecoveryRecord)


class _Origin(BaseModel, extra="forbid", frozen=True):
    account: str
    sku: int | None
    product_id: int | None
    offer_id: str
    seller: str | None = None
    storefront: str | None = None
    card: str | None = None

    def verify(self, row: ProcurementRow, day: date) -> ProcurementDates:
        if (self.account, self.sku, self.product_id, self.offer_id) != row[:4]:
            raise ProcurementError(ProcurementIssue.PROVENANCE)
        earlier = day - timedelta(days=1)
        dates: list[date | None] = []
        for field, stamp, amount in (
            (ProcurementColumn.SELLER, self.seller, row.seller),
            (ProcurementColumn.STOREFRONT, self.storefront, row.storefront),
            (ProcurementColumn.CARD, self.card, row.card),
        ):
            if stamp is None and amount is None:
                dates.append(None)
            elif amount is not None and stamp in (day.isoformat(), OZON_PROCUREMENT.legacy_price):
                dates.append(day)
            elif amount is not None and stamp == earlier.isoformat():
                dates.append(earlier)
            else:
                raise ProcurementError(ProcurementIssue.PROVENANCE, field)
        return ProcurementDates(*dates)


class _Binding(BaseModel, extra="forbid", frozen=True):
    document_id: str
    sheet_id: int
    token: str
    day: date
    status: JobStatus
    checksum: str
    operations: str
    origins: tuple[_Origin, ...]

    def digest(self) -> str:
        return sha256(self.model_dump_json().encode()).hexdigest()


class _Payload(BaseModel, extra="forbid", frozen=True):
    digest: str
    origins: tuple[_Origin, ...]


def _stamp(value: date | None, previous: float | None, origin: str | None) -> str | None:
    if previous is not None and (origin is None or origin == OZON_PROCUREMENT.legacy_price):
        return OZON_PROCUREMENT.legacy_price
    return value.isoformat() if value else None


def _encode(table: ProcurementTable, saved: tuple[_Origin, ...]) -> tuple[_Origin, ...]:
    origins = []
    previous = table.expected
    for index, (row, dates) in enumerate(zip(table.rows, table.dates, strict=True)):
        old = previous.rows[index] if previous and previous.day == table.day else None
        origin = saved[index] if saved else None
        origins.append(
            _Origin(
                account=row.account,
                sku=row.sku,
                product_id=row.product_id,
                offer_id=row.offer_id,
                seller=_stamp(dates.seller, old.seller if old else None, origin.seller if origin else None),
                storefront=_stamp(
                    dates.storefront, old.storefront if old else None, origin.storefront if origin else None
                ),
                card=_stamp(dates.card, old.card if old else None, origin.card if origin else None),
            )
        )
    return tuple(origins)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Map:
    origins: tuple[_Origin, ...]
    dates: tuple[ProcurementDates, ...]


async def _read(
    connection: AsyncConnection,
    destination: ProcurementDestination,
    token: str,
    checksum: str,
    day: date,
    rows: tuple[ProcurementRow, ...],
    status: JobStatus,
    *,
    confirm: bool,
) -> _Map:
    key = (
        _PUBLICATIONS.c.token == token,
        _PUBLICATIONS.c.document_id == destination.document_id,
        _PUBLICATIONS.c.sheet_id == destination.sheet_id,
        _PUBLICATIONS.c.day == day.isoformat(),
        _PUBLICATIONS.c.checksum == checksum,
    )
    record = (await connection.execute(select(_PUBLICATIONS).where(*key).with_for_update())).one_or_none()
    if not record or (not confirm and not record.confirmed):
        raise ProcurementError(ProcurementIssue.PROVENANCE)
    payload = _Payload.model_validate_json(record.payload, strict=True)
    origins = payload.origins
    if len(origins) != len(rows):
        raise ProcurementError(ProcurementIssue.PROVENANCE)
    dates = tuple(origin.verify(row, day) for origin, row in zip(origins, rows, strict=True))
    binding = _Binding(
        document_id=destination.document_id,
        sheet_id=destination.sheet_id,
        token=token,
        day=day,
        status=status,
        checksum=checksum,
        operations=record.operations,
        origins=origins,
    )
    if binding.digest() != payload.digest or (
        status == JobStatus.SUCCESS and any(stamp and stamp != day for item in dates for stamp in item)
    ):
        raise ProcurementError(ProcurementIssue.PROVENANCE)
    if not record.confirmed:
        await connection.execute(_PUBLICATIONS.update().where(*key).values(confirmed=1))
    return _Map(origins=origins, dates=dates)


class OzonProcurementPublications:
    def __init__(self, database: AsyncDatabase):
        self.database = database

    async def prepare(
        self, destination: ProcurementDestination, token: str, checksum: str, table: ProcurementTable
    ) -> None:
        try:
            async with self.database.transaction(write=True) as connection:
                previous = table.expected
                saved: tuple[_Origin, ...] = ()
                if previous and previous.day == table.day and previous.dates:
                    known = await _read(
                        connection,
                        destination,
                        previous.token,
                        previous.checksum,
                        table.day,
                        previous.rows,
                        previous.status,
                        confirm=False,
                    )
                    if known.dates != previous.dates:
                        raise ProcurementError(ProcurementIssue.PROVENANCE)
                    saved = known.origins
                binding = _Binding(
                    document_id=destination.document_id,
                    sheet_id=destination.sheet_id,
                    token=token,
                    day=table.day,
                    status=table.status,
                    checksum=checksum,
                    operations=",".join(table.operations),
                    origins=_encode(table, saved),
                )
                await connection.execute(
                    _PUBLICATIONS.insert().values(
                        token=token,
                        day=table.day.isoformat(),
                        document_id=destination.document_id,
                        sheet_id=destination.sheet_id,
                        checksum=checksum,
                        payload=_Payload(digest=binding.digest(), origins=binding.origins).model_dump_json(),
                        operations="",
                        confirmed=0,
                    )
                )
        except (ValueError, SQLAlchemyError) as exc:
            raise ProcurementError(ProcurementIssue.PROVENANCE) from exc

    async def confirm(
        self,
        destination: ProcurementDestination,
        token: str,
        checksum: str,
        day: date,
        rows: tuple[ProcurementRow, ...],
        status: JobStatus,
    ) -> tuple[ProcurementDates, ...]:
        try:
            async with self.database.transaction(write=True) as connection:
                known = await _read(connection, destination, token, checksum, day, rows, status, confirm=True)
                return known.dates
        except (ValueError, SQLAlchemyError) as exc:
            raise ProcurementError(ProcurementIssue.PROVENANCE) from exc

    async def reserve(self, token: str, table: ProcurementTable) -> None:
        async with self.database.transaction(write=True) as connection:
            if table.operations:
                active = await connection.scalars(
                    select(_OPERATIONS.c.operation)
                    .where(
                        _OPERATIONS.c.operation.in_(table.operations),
                        _OPERATIONS.c.day.in_(
                            (table.day.isoformat(), (table.day - timedelta(days=1)).isoformat())
                        ),
                        _OPERATIONS.c.cancelled == 0,
                    )
                    .order_by(_OPERATIONS.c.operation)
                    .with_for_update()
                )
                if set(active) != set(table.operations):
                    raise ProcurementError(ProcurementIssue.STALE)
            updated = await connection.execute(
                _PUBLICATIONS.update()
                .where(
                    _PUBLICATIONS.c.token == token,
                    _PUBLICATIONS.c.confirmed == 0,
                    _PUBLICATIONS.c.operations == "",
                )
                .values(operations=",".join(table.operations))
            )
            if updated.rowcount != 1:
                raise ProcurementError(ProcurementIssue.PROVENANCE)

    async def discard(self, token: str) -> None:
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                _PUBLICATIONS.update()
                .where(_PUBLICATIONS.c.token == token, _PUBLICATIONS.c.confirmed == 0)
                .values(operations="")
            )
