import asyncio
import json
import os
import tempfile
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from unittest import IsolatedAsyncioTestCase, skipUnless
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from sqlalchemy import event, inspect, select
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from app.application.ozon_price_changes import OzonPriceChangeService
from app.core.constants import OzonPriceChangeState as State
from app.dto.ozon_price_changes import (
    OzonPriceChangeBusyError,
    OzonPriceChangeEvidence,
    OzonPriceChangeOperation,
    OzonPriceChangeRequest,
)
from app.dto.ozon_prices import PriceValues, SellerPriceItem
from app.dto.ozon_promotions import OzonPromotions
from app.economics.ozon_price_changes import plan
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.database import Database
from app.infrastructure.ozon_price_changes_orm import OzonPriceChangeRecord, OzonPriceChangeReservation
from app.infrastructure.ozon_price_changes_repository import OzonPriceChangeRepository
from app.infrastructure.ozon_prices_orm import OzonPriceCurrentRecord, OzonPriceDailyRecord
from app.infrastructure.ozon_promotion_entry_orm import (
    OzonPromotionEntryRecord,
    OzonPromotionEntryReservation,
)
from app.jobs.async_locks import hold, is_running
from app.jobs.locks import SyncJobBusyError
from app.repositories import schema

POSTGRES_URL = os.environ.get("CHECKSTOCK_TEST_OZON_PRICE_POSTGRES_URL", "")
OPERATIONS = table_for(OzonPriceChangeRecord)
CURRENT = table_for(OzonPriceChangeReservation)
LEGACY = table_for(OzonPromotionEntryReservation)
PROMOTIONS = table_for(OzonPromotionEntryRecord)
PRICES = table_for(OzonPriceCurrentRecord)
DAILY = table_for(OzonPriceDailyRecord)
TABLES = (OPERATIONS, CURRENT, LEGACY, PROMOTIONS, PRICES, DAILY)


def prices(article, amount):
    return SellerPriceItem(
        product_id=17,
        offer_id=article,
        price={"price": amount, "min_price": 500, "old_price": 1500, "currency_code": "RUB"},
    )


def operation(now, *, article="A-17", store="TRIS", age=901, state=State.UNCERTAIN):
    request = OzonPriceChangeRequest(
        store=store, article=article, target_field="base_price", target_price=1100
    )
    sent = state not in (State.CHECKING, State.PREPARED)
    start = now - timedelta(seconds=age) if sent else now
    evidence = OzonPriceChangeEvidence(
        identity={"id": 17, "offer_id": article, "is_archived": False, "is_autoarchived": False},
        prices=prices(article, 1000),
        promotions=OzonPromotions(product_id=17, items=(), complete=True, checked_at=start),
        received_at=start,
    )
    receipt = {"result": [{"offer_id": article, "product_id": 17, "updated": True, "errors": []}]}
    return OzonPriceChangeOperation(
        id=uuid4(),
        user_id=1,
        user_name="Тест",
        request=request,
        state=state,
        created_at=start,
        updated_at=start,
        expires_at=start + timedelta(seconds=180),
        sent_at=start if sent else None,
        price_sent_at=start if sent else None,
        evidence=evidence,
        plan=plan(request, evidence),
        observed=evidence if sent else None,
        receipt=receipt if sent else None,
        issue="verify_failed" if state == State.UNCERTAIN else None,
    )


class RecoveryScenarios(IsolatedAsyncioTestCase):
    postgres = False

    async def asyncSetUp(self):
        self.now = datetime.now(UTC)
        directory = self.enterContext(tempfile.TemporaryDirectory())
        path = Path(directory) / "prices.db"
        url = ""
        if self.postgres:
            target = make_url(POSTGRES_URL)
            self.assertIn(target.host, ("localhost", "127.0.0.1", "::1"))
            namespace = "price_test_" + uuid4().hex
            admin = AsyncDatabase(url=POSTGRES_URL)
            self.addAsyncCleanup(admin.close)
            async with admin.transaction(write=True) as conn:
                await conn.execute(CreateSchema(namespace))

            async def cleanup():
                async with admin.transaction(write=True) as conn:
                    await conn.execute(DropSchema(namespace, cascade=True))

            self.addAsyncCleanup(cleanup)
            url = target.update_query_dict({"search_path": namespace}).render_as_string(hide_password=False)
            sync_url = target.set(drivername="postgresql+psycopg").update_query_dict(
                {"options": f"-c search_path={namespace}"}
            )
            self.sync = Database(url=sync_url.render_as_string(hide_password=False))
        else:
            self.sync = Database(path)
        self.addCleanup(self.sync.dispose)
        self.primary = AsyncDatabase(url=url, path=path)
        self.other = AsyncDatabase(url=url, path=path)
        self.addAsyncCleanup(self.primary.close)
        self.addAsyncCleanup(self.other.close)
        self.repo = OzonPriceChangeRepository(self.primary)
        self.reader = OzonPriceChangeRepository(self.other)
        self.client = AsyncMock()
        self.client.price.side_effect = AssertionError("Неожиданное обращение к Ozon")
        self.locks = []
        self.refresh = AsyncMock(return_value=PriceValues())
        self.initialize()
        await self.seed(
            operation(self.now, store="GOGOL", article="B-18", state=State.SUCCEEDED), reserve=False
        )
        await self.promotion("B-18", store="GOGOL")
        async with self.other.transaction(write=True) as conn:
            await conn.execute(
                PRICES.insert().values(
                    store_slug="GOGOL", product_id="18", offer_id="B-18", payload='{"price":1000}'
                )
            )
            await conn.execute(
                DAILY.insert().values(
                    store_slug="GOGOL",
                    product_id="18",
                    offer_id="B-18",
                    day="2026-10-01",
                    first_payload="{}",
                    last_payload="{}",
                    complete=1,
                )
            )
        self.controls = await self.snapshot("GOGOL")

    async def asyncTearDown(self):
        self.client.update.assert_not_awaited()
        self.assertEqual(self.controls, await self.snapshot("GOGOL"))

    def initialize(self):
        schema.OrmBase.metadata.create_all(self.sync.engine, tables=TABLES)
        schema._migrate_ozon_price_change_reservations(self.sync)

    async def seed(self, op, *, reserve=True, legacy=False, payload=None):
        pair = {"store_slug": op.request.store, "article": op.request.article}
        async with self.other.transaction(write=True) as conn:
            await conn.execute(
                OPERATIONS.insert().values(
                    **pair,
                    id=str(op.id),
                    user_id=op.user_id,
                    state=op.state.value,
                    created_at=op.created_at.isoformat(),
                    sent_at=op.sent_at.isoformat() if op.sent_at else None,
                    payload=payload or op.model_dump_json(),
                )
            )
            for table, active in ((CURRENT, reserve), (LEGACY, legacy)):
                if active:
                    await conn.execute(table.insert().values(**pair, operation_id=str(op.id)))
        return op

    async def promotion(self, article, *, store="TRIS", operation_id=None):
        key = str(operation_id or uuid4())
        async with self.other.transaction(write=True) as conn:
            await conn.execute(
                PROMOTIONS.insert().values(
                    id=key,
                    store_slug=store,
                    article=article,
                    user_id=2,
                    state="checking",
                    created_at=self.now.isoformat(),
                    payload="{}",
                )
            )
            await conn.execute(LEGACY.insert().values(operation_id=key, store_slug=store, article=article))

    async def snapshot(self, store="TRIS", *, tables=TABLES, exclude=None):
        rows = []
        async with self.other.transaction() as conn:
            for table in tables:
                query = select(table).where(table.c.store_slug == store).order_by(*table.primary_key.columns)
                if exclude and "article" in table.c:
                    query = query.where(table.c.article != exclude)
                rows.append((await conn.execute(query)).all())
        return rows

    async def owners(self, op):
        result = []
        async with self.other.transaction() as conn:
            for table in (CURRENT, LEGACY):
                result.append(
                    await conn.scalar(
                        select(table.c.operation_id).where(
                            table.c.store_slug == op.request.store, table.c.article == op.request.article
                        )
                    )
                )
        return result

    def service(self, store="TRIS"):
        @asynccontextmanager
        async def lock(prefix, article):
            name = f"{prefix}:{store}:{article}"
            self.locks.append(name)
            try:
                async with hold(name, self.primary):
                    yield
            except SyncJobBusyError:
                raise OzonPriceChangeBusyError() from None

        promotions = Mock()
        promotions.for_product = AsyncMock(
            return_value=OzonPromotions(product_id=17, items=(), complete=True, checked_at=self.now)
        )
        return OzonPriceChangeService(
            self.repo,
            lambda: self.client,
            lambda: promotions,
            lambda article: lock("ozon-price-change", article),
            self.refresh,
            lambda: self.now,
            promotion_lock=lambda article: lock("ozon-promotion-entry", article),
        )

    async def sweep(self):
        after = None
        results = []
        while batch := await self.repo.candidates(after, 2):
            self.assertLessEqual(len(batch), 2)
            self.assertNotEqual(batch[-1], after)
            after = batch[-1]
            for candidate in batch:
                outcome = await self.service(candidate.store).recover(candidate, remote=False)
                results.append((candidate, outcome))
        return results

    async def closed(self, op):
        updated = await self.reader.get(op.id)
        self.assertEqual(updated.state, "closed_unconfirmed")
        self.assertEqual(updated.sent_at, op.sent_at)
        self.assertEqual(updated.receipt, op.receipt)
        self.assertEqual(updated.observed, op.observed)
        self.assertNotIn(str(op.id), await self.owners(op))
        return updated

    # Тест-кейс: Откат при ошибке второго удаления.
    async def atomic_release(self):
        """Тест-кейс: Ошибка после обновления журнала и первого удаления.
        Ожидается откат журнала и двух резервов, затем идемпотентное закрытие.
        """
        # Given
        op = await self.seed(operation(self.now), legacy=True)
        before = await self.snapshot()
        deletes = []

        def fail_second_delete(conn, cursor, statement, parameters, context, many):
            if statement.startswith("DELETE") and "reservations" in statement:
                deletes.append(statement)
                if len(deletes) == 2:
                    raise RuntimeError("Второе удаление")

        engine = self.primary.engine.sync_engine
        # When
        event.listen(engine, "before_cursor_execute", fail_second_delete)
        try:
            with self.assertRaisesRegex(RuntimeError, "Второе удаление"):
                await self.service().check(op)
        finally:
            event.remove(engine, "before_cursor_execute", fail_second_delete)
        # Then
        self.assertEqual(before, await self.snapshot())
        await self.sweep()
        await self.closed(op)
        after = await self.snapshot()
        await self.sweep()
        self.assertEqual(after, await self.snapshot())

    # Тест-кейс: Устаревший захват.
    async def lost_claim(self):
        """Тест-кейс: Устаревший захват после истечения плана.
        Ожидается сохранение конкурентной версии без строки резерва.
        """
        # Given
        op = await self.seed(operation(self.now, state=State.PREPARED), reserve=False)
        stale = await self.repo.get(op.id)
        expired = op.model_copy(update={"state": State.EXPIRED})
        async with self.other.transaction(write=True) as conn:
            await conn.execute(
                OPERATIONS.update()
                .where(OPERATIONS.c.id == str(op.id))
                .values(state="expired", payload=expired.model_dump_json())
            )
        # When
        claimed = await self.repo.claim(stale.model_copy(update={"state": State.CHECKING}), expected=stale)
        # Then
        self.assertFalse(claimed)
        self.assertEqual(await self.reader.get(op.id), expired)
        self.assertEqual(await self.owners(op), [None, None])

    async def delayed_verification(self, op, replacement, successor=None):
        active = set()
        event.listen(self.primary.engine.sync_engine, "begin", active.add)
        event.listen(self.primary.engine.sync_engine, "commit", active.discard)
        event.listen(self.primary.engine.sync_engine, "rollback", active.discard)
        trace = []

        async def concurrent_commit(article, product_id):
            trace.append(len(active))
            async with self.other.transaction(write=True) as conn:
                await conn.execute(
                    OPERATIONS.update()
                    .where(OPERATIONS.c.id == str(op.id))
                    .values(state=replacement.state.value, payload=replacement.model_dump_json())
                )
                if successor:
                    await conn.execute(
                        CURRENT.update()
                        .where(CURRENT.c.operation_id == str(op.id))
                        .values(operation_id=str(successor.id))
                    )
            return prices(article, 1100)

        self.client.price.side_effect = concurrent_commit
        async with asyncio.timeout(5):
            result = await self.service().check(op)
        self.assertEqual(trace, [0])
        self.refresh.assert_not_awaited()
        return result

    # Тест-кейс: Поздний ответ и новый владелец.
    async def new_owner(self):
        """Тест-кейс: Поздний ответ и новый владелец.
        Ожидается сохранение обоих результатов без повторного запуска.
        """
        # Given
        op = await self.seed(operation(self.now, age=100))
        successor = await self.seed(operation(self.now, state=State.CHECKING), reserve=False)
        closed = op.model_copy(update={"state": State.CLOSED_UNCONFIRMED})
        # When
        result = await self.delayed_verification(op, closed, successor)
        repeat = await self.service().begin(await self.repo.get(op.id))
        # Then
        self.assertEqual(result.state, "closed_unconfirmed")
        self.assertFalse(repeat.start)
        self.assertEqual(repeat.view, result)
        self.assertEqual(await self.reader.get(op.id), closed)
        self.assertEqual(await self.reader.get(successor.id), successor)
        self.assertEqual(await self.owners(op), [str(successor.id), None])

    # Тест-кейс: Новая версия того же состояния.
    async def new_version(self):
        """Тест-кейс: Независимый писатель обновил наблюдение до фиксации.
        Ожидается возврат новой версии без изменения резерва.
        """
        # Given
        op = await self.seed(operation(self.now, age=100))
        evidence = op.evidence.model_copy(update={"prices": prices("A-17", 1070), "received_at": self.now})
        newer = op.model_copy(update={"observed": evidence, "updated_at": self.now})
        # When
        result = await self.delayed_verification(op, newer)
        # Then
        self.assertEqual(result, self.service().view(newer))
        self.assertEqual(await self.reader.get(op.id), newer)
        self.assertEqual(await self.owners(op), [str(op.id), None])

    # Тест-кейс: Блокировка акции уже занята.
    async def busy_promotion(self):
        """Тест-кейс: Занятость защиты акции для парного резерва.
        Ожидается пропуск занятой пары и обработка соседа без ожидания.
        """
        # Given
        op = await self.seed(operation(self.now), legacy=True)
        other = await self.seed(operation(self.now, article="A-19"))
        price_lock = "ozon-price-change:TRIS:A-17"
        promo_lock = "ozon-promotion-entry:TRIS:A-17"
        # When
        async with hold(promo_lock, self.other), asyncio.timeout(5):
            await self.sweep()
            self.assertFalse(await is_running(price_lock, self.other))
            self.assertEqual(await self.reader.get(op.id), op)
            self.assertEqual(await self.owners(op), [str(op.id), str(op.id)])
            await self.closed(other)
        # Then
        self.assertEqual([x for x in self.locks if x.endswith(":A-17")], [price_lock, promo_lock])
        await self.sweep()
        await self.closed(op)
        self.assertFalse(await is_running(price_lock, self.other))
        self.assertFalse(await is_running(promo_lock, self.other))

    # Тест-кейс: Перенос активного старого резерва.
    async def migrate_active(self):
        """Тест-кейс: Двойная инициализация при старой активной записи.
        Ожидается один владелец, затем освобождение ровно через 900 секунд.
        """
        # Given
        op = await self.seed(operation(self.now, age=400), reserve=False, legacy=True)
        # When
        self.initialize()
        self.initialize()
        # Then
        self.assertEqual(await self.owners(op), [str(op.id), str(op.id)])
        with self.assertRaises(OzonPriceChangeBusyError):
            await self.service().preview(op.request, 2, "Другой")
        self.now = op.sent_at + timedelta(seconds=900)
        await self.sweep()
        self.initialize()
        await self.closed(op)
        self.client.price.assert_not_awaited()

    # Тест-кейс: Перенос просроченного резерва.
    async def skip_expired(self):
        """Тест-кейс: Миграция старой просроченной записи.
        Ожидается локальное завершение без воскрешения активной блокировки.
        """
        # Given
        op = await self.seed(operation(self.now), reserve=False, legacy=True)
        # When
        self.initialize()
        # Then
        self.assertEqual(await self.owners(op), [None, str(op.id)])
        await self.sweep()
        self.initialize()
        await self.sweep()
        await self.closed(op)
        self.client.price.assert_not_awaited()

    # Тест-кейс: Семь прежних неопределённых записей.
    async def released_history(self):
        """Тест-кейс: Семь неопределённых записей без резервов и новый владелец.
        Ожидается локальное закрытие старых записей без изменения новой.
        """
        # Given
        store = "TRUSTHOME"
        ops = [
            await self.seed(operation(self.now, store=store, article=f"A-{i:02}", age=172800), reserve=False)
            for i in range(1, 8)
        ]
        async with self.other.transaction(write=True) as conn:
            for i, op in enumerate(ops):
                await conn.execute(
                    PRICES.insert().values(
                        store_slug=store,
                        product_id=str(i + 1),
                        offer_id=op.request.article,
                        payload='{"price":1100}',
                    )
                )
        previous = ops[-1]
        ops[-1] = previous.model_copy(
            update={
                "plan": previous.plan.model_copy(update={"min_price": Decimal("550")}),
                "minimum_verified_at": previous.sent_at,
                "price_sent_at": None,
                "receipt": None,
                "minimum_receipt": previous.receipt,
            }
        )
        async with self.other.transaction(write=True) as conn:
            await conn.execute(
                OPERATIONS.update()
                .where(OPERATIONS.c.id == str(previous.id))
                .values(payload=ops[-1].model_dump_json())
            )
        current = await self.seed(operation(self.now, store=store, article="A-07", state=State.CHECKING))
        before = await self.snapshot(store, tables=(PRICES,))
        # When
        self.initialize()
        for op in ops:
            history = await self.repo.history(store, op.request.article, 1)
            self.assertIn(op, history)
            reservation = await self.repo.reservation(store, op.request.article)
            self.assertEqual(reservation.owner, current.id if op == ops[-1] else None)
        service = self.service(store)
        await service.check(ops[0])
        await self.sweep()
        for op in ops:
            await service.check(op)
        self.initialize()
        # Then
        for op in ops:
            closed = await self.closed(op)
            self.assertEqual(closed.minimum_verified_at, op.minimum_verified_at)
            self.assertEqual(closed.minimum_receipt, op.minimum_receipt)
        self.assertEqual(await self.reader.get(current.id), current)
        self.assertEqual(await self.owners(current), [str(current.id), None])
        self.assertEqual(before, await self.snapshot(store, tables=(PRICES,)))
        self.client.price.assert_not_awaited()

    # Тест-кейс: Остаток завершённого резерва.
    async def terminal_owner(self):
        """Тест-кейс: Собственный резерв после успеха.
        Ожидается только снятие блокировки без изменения журнала.
        """
        # Given
        op = await self.seed(operation(self.now, state=State.SUCCEEDED))
        before = await self.snapshot(tables=(OPERATIONS,))
        # When
        await self.sweep()
        self.assertEqual(await self.owners(op), [None, None])
        await self.sweep()
        # Then
        self.assertEqual(before, await self.snapshot(tables=(OPERATIONS,)))
        self.assertEqual(await self.owners(op), [None, None])
        self.client.price.assert_not_awaited()

    # Тест-кейс: Независимая акция.
    async def genuine_promotion(self):
        """Тест-кейс: У цены и акции разные владельцы.
        Ожидается сохранение акции и снятие только ценового резерва.
        """
        # Given
        op = await self.seed(operation(self.now))
        await self.promotion("A-17")
        before = await self.snapshot(tables=(LEGACY, PROMOTIONS))
        # When
        self.initialize()
        await self.sweep()
        self.initialize()
        # Then
        await self.closed(op)
        self.assertEqual(before, await self.snapshot(tables=(LEGACY, PROMOTIONS)))
        self.assertIsNone((await self.repo.reservation("TRIS", "A-17")).owner)

    # Тест-кейс: Конфликты принадлежности.
    async def inconsistent(self):
        """Тест-кейс: Шесть конфликтов и исправный сосед.
        Ожидается сохранение спорных данных и независимое завершение исправной операции.
        """
        # Given
        for article in ("A-21", "A-22"):
            await self.seed(operation(self.now, article=article, age=400), reserve=False, legacy=True)
        async with self.other.transaction(write=True) as conn:
            await conn.execute(LEGACY.update().where(LEGACY.c.article == "A-21").values(store_slug="OTHER"))
            await conn.execute(LEGACY.update().where(LEGACY.c.article == "A-22").values(article="A-22-X"))
            await conn.execute(
                CURRENT.insert().values(store_slug="TRIS", article="A-25", operation_id=str(uuid4()))
            )
        await self.seed(operation(self.now, article="A-23"))
        await self.seed(operation(self.now, article="A-23"), reserve=False, legacy=True)
        overlap = await self.seed(operation(self.now, article="A-24", age=400), reserve=False)
        await self.promotion("A-24", operation_id=overlap.id)
        await self.seed(operation(self.now, article="A-26"), payload="{")
        valid = await self.seed(operation(self.now, article="A-27"))
        before = await self.snapshot(exclude="A-27")
        other = await self.snapshot("OTHER")
        # When
        self.initialize()
        self.assertEqual(before, await self.snapshot(exclude="A-27"))
        conflicts = {result.conflict for _, result in await self.sweep() if result.conflict}
        await self.sweep()
        # Then
        self.assertEqual(
            conflicts,
            {"pair_mismatch", "owner_conflict", "journal_conflict", "missing_operation", "invalid_payload"},
        )
        self.assertEqual(before, await self.snapshot(exclude="A-27"))
        self.assertEqual(other, await self.snapshot("OTHER"))
        await self.closed(valid)

    # Тест-кейс: Индекс и устойчивая очередь.
    async def indexed_queue(self):
        """Тест-кейс: Чистая схема и обновление большой истории.
        Ожидается обход всех восьми кандидатов по две записи без загрузки истории.
        """

        # Given
        def state_indexes():
            return [
                idx["name"]
                for idx in inspect(self.sync.engine).get_indexes(OPERATIONS.name)
                if idx["column_names"] == ["state", "id"]
            ]

        self.initialize()
        self.assertEqual(len(state_indexes()), 1)
        with self.sync.engine.begin() as conn:
            conn.exec_driver_sql("DROP INDEX " + state_indexes()[0])
            sample = operation(self.now, state=State.SUCCEEDED, store="ARCHIVE")
            raw = sample.model_dump_json()
            keys = [str(uuid4()) for _ in range(10000)]
            conn.execute(
                OPERATIONS.insert(),
                [
                    dict(
                        id=key,
                        store_slug="ARCHIVE",
                        article="A-17",
                        user_id=1,
                        state="succeeded",
                        created_at=self.now.isoformat(),
                        sent_at=sample.sent_at.isoformat(),
                        payload=raw.replace(str(sample.id), key),
                    )
                    for key in keys
                ],
            )
        ops = [
            await self.seed(operation(self.now, store=f"STORE-{i}", age=100 if i < 5 else 901))
            for i in range(8)
        ]
        self.initialize()
        self.initialize()
        self.assertEqual(len(state_indexes()), 1)
        async with self.other.transaction(write=True) as conn:
            await conn.exec_driver_sql("ANALYZE ozon_price_change_operations")
        queries = []

        def record(conn, cursor, statement, parameters, context, many):
            if "ozon_price_change_operations" in statement and "UNION" in statement:
                queries.append((statement, parameters))

        engine = self.primary.engine.sync_engine
        # When
        event.listen(engine, "before_cursor_execute", record)
        try:
            scanned = await self.sweep()
        finally:
            event.remove(engine, "before_cursor_execute", record)
        # Then
        self.assertEqual(sorted(x.operation_id for x, _ in scanned), sorted(str(op.id) for op in ops))
        self.assertTrue(queries)
        self.assertNotIn("payload", queries[0][0])
        explain = "EXPLAIN " if self.postgres else "EXPLAIN QUERY PLAN "
        async with self.other.transaction() as conn:
            sql, args = queries[0]
            plan_rows = (await conn.exec_driver_sql(explain + sql, args)).all()
            self.assertIn(state_indexes()[0], str(plan_rows))
            archive = await conn.execute(
                select(OPERATIONS.c.id, OPERATIONS.c.payload).where(OPERATIONS.c.store_slug == "ARCHIVE")
            )
            self.assertEqual({key: raw.replace(str(sample.id), key) for key in keys}, dict(archive.all()))
        for op in ops[:5]:
            self.assertEqual(await self.reader.get(op.id), op)
        for op in ops[5:]:
            await self.closed(op)

    # Тест-кейс: Чтение при смене форматов.
    async def compatible_history(self):
        """Тест-кейс: Чтение при остановке и возобновлении новых переходов.
        Ожидается сохранение истории и отсутствие полей представления в JSON.
        """
        # Given
        from app.config import settings

        op = operation(self.now).model_copy(update={"price_sent_at": None})
        await self.seed(op, payload=op.model_dump_json(exclude={"price_sent_at"}))
        with patch.dict(settings.__dict__, ozon_price_recovery_enabled=False):
            self.assertEqual((await self.repo.history("TRIS", "A-17", 1))[0], op)
            self.assertEqual(await self.reader.get(op.id), op)
            await self.sweep()
            self.assertEqual(await self.owners(op), [str(op.id), None])
        # When
        await self.sweep()
        updated = await self.closed(op)
        with patch.dict(settings.__dict__, ozon_price_recovery_enabled=False):
            self.initialize()
            await self.sweep()
            history = await self.repo.history("TRIS", "A-17", 1)
            reader = await self.reader.get(op.id)
        # Then
        self.assertEqual(history, (updated,))
        self.assertEqual(reader, updated)
        view = self.service().view(reader)
        self.assertEqual(view.state, "closed_unconfirmed")
        self.assertEqual(view.verification_deadline_at, op.sent_at + timedelta(seconds=900))
        async with self.other.transaction() as conn:
            payload = json.loads(
                await conn.scalar(select(OPERATIONS.c.payload).where(OPERATIONS.c.id == str(op.id)))
            )
        self.assertNotIn("verification_deadline_at", payload)
        self.assertNotIn("price_change_in_progress", payload)
        self.assertEqual(await self.owners(op), [None, None])

    # Тест-кейс: Изменение владельца перед захватом.
    async def stale_queue(self):
        """Тест-кейс: Между выборкой и захватом товар сменил владельца.
        Ожидается пропуск закрытой операции без повторной сверки.
        """
        # Given
        op = await self.seed(operation(self.now, age=100))
        (candidate,) = await self.repo.candidates(None, 2)
        service = self.service()
        self.client.price.side_effect = None
        self.client.price.return_value = prices("A-17", 1100)
        self.assertEqual((await service.check(op)).state, "succeeded")
        successor = await self.seed(operation(self.now, state=State.PREPARED), reserve=False)
        self.assertTrue((await service.begin(successor)).start)
        self.client.price.reset_mock()
        before = await self.snapshot()
        # When
        await service.recover(candidate, remote=True)
        # Then
        self.client.price.assert_not_awaited()
        self.assertEqual(before, await self.snapshot())
        self.assertEqual(await self.owners(op), [str(successor.id), None])
        self.assertEqual((await self.reader.get(op.id)).state, "succeeded")
        self.assertEqual((await self.reader.get(successor.id)).state, "checking")


class SQLiteRecoveryTests(RecoveryScenarios):
    # Тест-кейс: D01 · Атомарность закрытия.
    # allureid: 586959de-4c42-47e6-a7ca-8d905c92d598
    test_atomic_release = RecoveryScenarios.atomic_release

    # Тест-кейс: D02 · Проигрыш claim.
    # allureid: 95065a7b-b798-490d-9c20-0d7dd1b23739
    test_lost_claim = RecoveryScenarios.lost_claim

    # Тест-кейс: D03 · Поздний ответ прежнего владельца.
    # allureid: 40caa1b4-4fc7-4c46-8134-c7afa54346e2
    test_new_owner = RecoveryScenarios.new_owner

    # Тест-кейс: D04 · Та же операция с новой версией.
    # allureid: b67a7c25-0dcb-475d-b62e-79fd82178c0b
    test_new_version = RecoveryScenarios.new_version

    # Тест-кейс: D05 · Занята защита акции.
    # allureid: 5a0efd80-21d7-4b29-b0d6-6be280458e0b
    test_busy_promotion = RecoveryScenarios.busy_promotion

    # Тест-кейс: D06 · Единственный прежний резерв.
    # allureid: 078e55a6-60e7-4527-b03c-3b2536303c32
    test_migrate_active = RecoveryScenarios.migrate_active

    # Тест-кейс: D07 · Просроченная старая запись.
    # allureid: 8d592716-24a0-4d36-9bad-fe50b389992b
    test_skip_expired = RecoveryScenarios.skip_expired

    # Тест-кейс: D08 · Семь освобождённых записей.
    # allureid: 917292ec-5518-40b9-85e8-3ae0107dee49
    test_released_history = RecoveryScenarios.released_history

    # Тест-кейс: D09 · Остаток после завершения.
    # allureid: 2c80e1d2-11ba-4257-a4ca-9414034bd7b9
    test_terminal_owner = RecoveryScenarios.terminal_owner

    # Тест-кейс: D10 · Самостоятельная акция.
    # allureid: 81e68970-11b9-4387-95da-e8f0729ac645
    test_genuine_promotion = RecoveryScenarios.genuine_promotion

    # Тест-кейс: D11 · Спорная принадлежность.
    # allureid: 03d2b040-df8d-4a3b-b14d-323dc7a855ed
    test_inconsistent = RecoveryScenarios.inconsistent

    # Тест-кейс: D12 · Схема и выборка кандидатов.
    # allureid: ea1fbe03-60eb-4f0e-81a9-d079483fb0de
    test_indexed_queue = RecoveryScenarios.indexed_queue

    # Тест-кейс: D13 · Совместимое чтение и остановка новых переходов.
    # allureid: df3fa605-8f5c-4847-9b43-418dd5db0ec3
    test_compatible_history = RecoveryScenarios.compatible_history

    # Тест-кейс: D14 · Смена владельца до захвата.
    # allureid: 9085bad9-c5ab-413a-8eb4-0022929adf24
    test_stale_queue = RecoveryScenarios.stale_queue


@skipUnless(POSTGRES_URL, "CHECKSTOCK_TEST_OZON_PRICE_POSTGRES_URL is not configured")
class PostgresRecoveryTests(RecoveryScenarios):
    postgres = True

    # Тест-кейс: G01 · Атомарность закрытия.
    # allureid: ad1af1bc-937c-4855-8e13-3a7571471c67
    test_atomic_release = RecoveryScenarios.atomic_release

    # Тест-кейс: G02 · Проигрыш claim.
    # allureid: 5861e6f8-bf32-4aae-ba7b-768a6c851bd5
    test_lost_claim = RecoveryScenarios.lost_claim

    # Тест-кейс: G03 · Поздний ответ прежнего владельца.
    # allureid: 00c6897b-80af-4181-8da1-0f6bc97da6d3
    test_new_owner = RecoveryScenarios.new_owner

    # Тест-кейс: G04 · Та же операция с новой версией.
    # allureid: e522302c-7a67-4d4f-90fb-a1565bf10f58
    test_new_version = RecoveryScenarios.new_version

    # Тест-кейс: G05 · Занята защита акции.
    # allureid: 856049d1-132e-4252-b962-c84d86186037
    test_busy_promotion = RecoveryScenarios.busy_promotion

    # Тест-кейс: G06 · Единственный прежний резерв.
    # allureid: cf887673-6baa-435f-ab5e-c9e90cbb96d7
    test_migrate_active = RecoveryScenarios.migrate_active

    # Тест-кейс: G07 · Просроченная старая запись.
    # allureid: e865a898-b583-4076-8b71-18415e35a736
    test_skip_expired = RecoveryScenarios.skip_expired

    # Тест-кейс: G08 · Семь освобождённых записей.
    # allureid: 305bd990-bcec-4fc1-9d95-d0eb2749973f
    test_released_history = RecoveryScenarios.released_history

    # Тест-кейс: G09 · Остаток после завершения.
    # allureid: d96e51f6-6461-49c3-9c61-f6df0057ae43
    test_terminal_owner = RecoveryScenarios.terminal_owner

    # Тест-кейс: G10 · Самостоятельная акция.
    # allureid: 2544871b-ef02-403b-b65a-0b7638b32a1e
    test_genuine_promotion = RecoveryScenarios.genuine_promotion

    # Тест-кейс: G11 · Спорная принадлежность.
    # allureid: e56b02ea-99ac-40bc-93d1-48440f16cf76
    test_inconsistent = RecoveryScenarios.inconsistent

    # Тест-кейс: G12 · Схема и выборка кандидатов.
    # allureid: da63456b-ebed-4f08-8e71-83101b05d75a
    test_indexed_queue = RecoveryScenarios.indexed_queue

    # Тест-кейс: G13 · Совместимое чтение и остановка новых переходов.
    # allureid: 7855c219-ecdb-40c0-a78b-eb63c8ef4041
    test_compatible_history = RecoveryScenarios.compatible_history

    # Тест-кейс: G14 · Смена владельца до захвата.
    # allureid: 666a16e4-823f-4132-8ac1-d163a254cc48
    test_stale_queue = RecoveryScenarios.stale_queue
