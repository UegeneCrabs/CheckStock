from datetime import datetime
from uuid import UUID

from sqlalchemy import RowMapping, Table, and_, case, delete, insert, or_, select, tuple_, union, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncConnection
from sqlalchemy.sql.elements import ColumnElement

from app.core.constants import (
    OZON_PRICE_CHANGE_PENDING,
    OZON_PRICE_CHANGES,
    DatabaseDialect,
    PriceConflict,
)
from app.core.constants import (
    OzonPriceChangeState as State,
)
from app.dto.ozon_price_changes import OzonPriceChangeOperation, PriceCandidate, PriceReservation
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.ozon_price_changes_orm import OzonPriceChangeRecord, OzonPriceChangeReservation
from app.infrastructure.ozon_promotion_entry_orm import (
    OzonPromotionEntryRecord,
    OzonPromotionEntryReservation,
)

JOURNAL = table_for(OzonPriceChangeRecord)
CURRENT = table_for(OzonPriceChangeReservation)
LEGACY = table_for(OzonPromotionEntryReservation)
PROMOTIONS = table_for(OzonPromotionEntryRecord)


def _pair(table: Table, store: str, article: str) -> ColumnElement[bool]:
    return and_(table.c.store_slug == store, table.c.article == article)


def price_operation(row: RowMapping) -> OzonPriceChangeOperation:
    op = OzonPriceChangeOperation.model_validate_json(row["payload"])
    if (
        str(op.id) != row["id"]
        or op.request.store != row["store_slug"]
        or op.request.article != row["article"]
        or op.user_id != row["user_id"]
        or op.state != row["state"]
    ):
        raise ValueError("Inconsistent price operation")
    return op


def _last_attempt(operation: OzonPriceChangeOperation) -> str | None:
    latest = max((value for value in (operation.sent_at, operation.price_sent_at) if value), default=None)
    return latest.isoformat() if latest else None


async def _reservation(
    connection: AsyncConnection, store: str, article: str, *, lock: bool = False
) -> PriceReservation:
    owner = None
    legacy = False
    ids = select(JOURNAL.c.id).where(_pair(JOURNAL, store, article)).correlate(None)
    for table in (CURRENT, LEGACY):
        statement = (
            select(
                table.c.operation_id,
                table.c.store_slug.label("store"),
                table.c.article.label("offer"),
                JOURNAL,
                PROMOTIONS.c.id.label("promotion"),
                PROMOTIONS.c.store_slug.label("promotion_store"),
                PROMOTIONS.c.article.label("promotion_article"),
            )
            .select_from(
                table.outerjoin(JOURNAL, JOURNAL.c.id == table.c.operation_id).outerjoin(
                    PROMOTIONS, PROMOTIONS.c.id == table.c.operation_id
                )
            )
            .where(or_(_pair(table, store, article), table.c.operation_id.in_(ids)))
        )
        if lock:
            statement = statement.with_for_update(of=table)
        rows = (await connection.execute(statement)).mappings()
        for row in rows:
            if row["store"] != store or row["offer"] != article:
                return PriceReservation(conflict=PriceConflict.PAIR)
            if row["promotion"] is not None:
                if table is CURRENT or row["id"] is not None:
                    return PriceReservation(conflict=PriceConflict.JOURNALS)
                if row["promotion_store"] != store or row["promotion_article"] != article:
                    return PriceReservation(conflict=PriceConflict.PAIR)
                continue
            if row["id"] is None:
                return PriceReservation(conflict=PriceConflict.MISSING)
            if row["store_slug"] != store or row["article"] != article:
                return PriceReservation(conflict=PriceConflict.PAIR)
            try:
                operation = price_operation(row)
            except ValueError:
                return PriceReservation(conflict=PriceConflict.PAYLOAD)
            if operation.state == State.PREPARED:
                return PriceReservation(conflict=PriceConflict.PAYLOAD)
            if owner is not None and owner != operation.id:
                return PriceReservation(conflict=PriceConflict.OWNERS)
            owner = operation.id
            legacy = table is LEGACY
    return PriceReservation(owner=owner, legacy=legacy)


def _can_save(
    reservation: PriceReservation,
    expected: OzonPriceChangeOperation,
    operation: OzonPriceChangeOperation,
    *,
    unreserved: bool,
) -> bool:
    if reservation.conflict:
        return False
    if unreserved:
        return (
            reservation.owner != expected.id
            and expected.state == State.UNCERTAIN
            and operation.state == State.CLOSED_UNCONFIRMED
        )
    if expected.state == State.PREPARED:
        return reservation.owner is None and operation.state in (State.EXPIRED, State.CHANGED)
    if reservation.owner != expected.id:
        return False
    return expected.state in OZON_PRICE_CHANGE_PENDING or operation == expected


async def _replace(
    connection: AsyncConnection, expected: OzonPriceChangeOperation, operation: OzonPriceChangeOperation
) -> bool:
    if (
        expected.id != operation.id
        or expected.request != operation.request
        or expected.user_id != operation.user_id
    ):
        return False
    key = str(expected.id)
    row = (
        (await connection.execute(select(JOURNAL).where(JOURNAL.c.id == key).with_for_update()))
        .mappings()
        .one_or_none()
    )
    if row is None or price_operation(row) != expected:
        return False
    if operation == expected:
        return True
    result = await connection.scalar(
        update(JOURNAL)
        .where(
            JOURNAL.c.id == key,
            _pair(JOURNAL, expected.request.store, expected.request.article),
            JOURNAL.c.state == expected.state,
            JOURNAL.c.user_id == expected.user_id,
            JOURNAL.c.payload == row["payload"],
        )
        .values(
            state=operation.state.value, sent_at=_last_attempt(operation), payload=operation.model_dump_json()
        )
        .returning(JOURNAL.c.id)
    )
    return result is not None


class _ClaimLost(Exception):
    pass


class OzonPriceChangeRepository:
    def __init__(self, database: AsyncDatabase):
        self.database = database

    async def create(self, operation: OzonPriceChangeOperation) -> None:
        async with self.database.transaction(write=True) as connection:
            await connection.execute(
                insert(JOURNAL).values(
                    id=str(operation.id),
                    store_slug=operation.request.store,
                    article=operation.request.article,
                    user_id=operation.user_id,
                    state=operation.state.value,
                    created_at=operation.created_at.isoformat(),
                    sent_at=_last_attempt(operation),
                    payload=operation.model_dump_json(),
                )
            )

    async def get(self, operation_id: UUID) -> OzonPriceChangeOperation:
        async with self.database.transaction() as connection:
            row = (
                (await connection.execute(select(JOURNAL).where(JOURNAL.c.id == str(operation_id))))
                .mappings()
                .one_or_none()
            )
        if row is None:
            raise LookupError("Price operation not found")
        return price_operation(row)

    async def reservation(self, store: str, article: str) -> PriceReservation:
        async with self.database.transaction() as connection:
            return await _reservation(connection, store, article)

    async def candidates(self, after: PriceCandidate | None, limit: int) -> tuple[PriceCandidate, ...]:
        pending = select(JOURNAL.c.id.label("operation_id"), JOURNAL.c.store_slug, JOURNAL.c.article).where(
            JOURNAL.c.state.in_(OZON_PRICE_CHANGE_PENDING)
        )
        current = select(CURRENT.c.operation_id, CURRENT.c.store_slug, CURRENT.c.article)
        legacy = select(LEGACY.c.operation_id, LEGACY.c.store_slug, LEGACY.c.article).where(
            ~select(CURRENT.c.operation_id)
            .where(CURRENT.c.store_slug == LEGACY.c.store_slug, CURRENT.c.article == LEGACY.c.article)
            .exists(),
            or_(
                ~select(PROMOTIONS.c.id).where(PROMOTIONS.c.id == LEGACY.c.operation_id).exists(),
                select(JOURNAL.c.id)
                .where(JOURNAL.c.id == LEGACY.c.operation_id)
                .scalar_subquery()
                .is_not(None),
            ),
        )
        queue = union(pending, current, legacy).subquery()
        key = (queue.c.operation_id, queue.c.store_slug, queue.c.article)
        cursor = after or PriceCandidate(operation_id="", store="", article="")
        statement = select(queue).where(tuple_(*key) > (cursor.operation_id, cursor.store, cursor.article))
        async with self.database.transaction() as connection:
            rows = await connection.execute(statement.order_by(*key).limit(limit))
            return tuple(
                PriceCandidate(store=row.store_slug, article=row.article, operation_id=row.operation_id)
                for row in rows
            )

    async def history(self, store: str, article: str, user_id: int) -> tuple[OzonPriceChangeOperation, ...]:
        async with self.database.transaction() as connection:
            reservation = await _reservation(connection, store, article)
            active = and_(
                JOURNAL.c.state.in_(OZON_PRICE_CHANGE_PENDING), JOURNAL.c.id == str(reservation.owner)
            )
            rows = await connection.execute(
                select(JOURNAL)
                .where(_pair(JOURNAL, store, article), JOURNAL.c.user_id == user_id)
                .order_by(case((active, 0), else_=1), JOURNAL.c.created_at.desc(), JOURNAL.c.id.desc())
                .limit(OZON_PRICE_CHANGES.history_limit)
            )
            result = []
            for row in rows.mappings():
                try:
                    result.append(price_operation(row))
                except ValueError:
                    continue
            return tuple(result)

    async def superseded(self, operation: OzonPriceChangeOperation) -> bool:
        async with self.database.transaction() as connection:
            rows = await connection.execute(
                select(JOURNAL).where(
                    _pair(JOURNAL, operation.request.store, operation.request.article),
                    JOURNAL.c.state == State.CLOSED_UNCONFIRMED,
                )
            )
            for row in rows.mappings():
                try:
                    if price_operation(row).updated_at > operation.created_at:
                        return True
                except ValueError:
                    return True
            return False

    async def save(
        self,
        operation: OzonPriceChangeOperation,
        *,
        expected: OzonPriceChangeOperation,
        release: bool = False,
        unreserved: bool = False,
    ) -> bool:
        store, article = expected.request.store, expected.request.article
        async with self.database.transaction(write=True) as connection:
            reservation = await _reservation(connection, store, article, lock=True)
            if not _can_save(reservation, expected, operation, unreserved=unreserved):
                return False
            if not await _replace(connection, expected, operation):
                return False
            if release and reservation.owner == expected.id:
                tables = (CURRENT, LEGACY) if reservation.legacy else (CURRENT,)
                for table in tables:
                    await connection.execute(
                        delete(table).where(
                            _pair(table, store, article), table.c.operation_id == str(expected.id)
                        )
                    )
            return True

    async def claim(self, operation: OzonPriceChangeOperation, *, expected: OzonPriceChangeOperation) -> bool:
        if expected.state != State.PREPARED or operation.state != State.CHECKING:
            return False
        store, article = expected.request.store, expected.request.article
        try:
            async with self.database.transaction(write=True) as connection:
                reservation = await _reservation(connection, store, article, lock=True)
                if reservation.conflict or reservation.owner:
                    return False
                if not await _replace(connection, expected, operation):
                    return False
                statement = (
                    postgres_insert(CURRENT)
                    if self.database.dialect == DatabaseDialect.POSTGRESQL
                    else sqlite_insert(CURRENT)
                )
                claimed = await connection.scalar(
                    statement.values(store_slug=store, article=article, operation_id=str(operation.id))
                    .on_conflict_do_nothing()
                    .returning(CURRENT.c.operation_id)
                )
                if claimed is None:
                    raise _ClaimLost
                return True
        except _ClaimLost:
            return False

    async def attempts(self, store: str, article: str, since: datetime) -> int:
        async with self.database.transaction() as connection:
            rows = await connection.execute(
                select(JOURNAL).where(_pair(JOURNAL, store, article), JOURNAL.c.sent_at >= since.isoformat())
            )
            count = 0
            for row in rows.mappings():
                operation = price_operation(row)
                times = (operation.sent_at, operation.price_sent_at)
                attempts = sum(1 for sent in times if sent is not None and sent >= since)
                count += attempts if operation.plan and operation.plan.changes_minimum else min(1, attempts)
            return count
