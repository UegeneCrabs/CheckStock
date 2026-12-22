import asyncio
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from sqlalchemy import event, select

from app.dto.ozon_storage import StorageSnapshot
from app.infrastructure.async_database import table_for
from app.infrastructure.ozon_margin_repository import OzonMarginRepository
from app.infrastructure.ozon_storage_orm import OzonStorageDailyRecord, OzonStorageRunRecord
from app.web.json_gzip import OZON_API
from tests.infrastructure.ozon_storage_fixture import StorageFixture, stamp
from tests.web.routers.test_ozon_storage_api import DAY, HISTORY, REPORT, A, B, StorageApiCase, number

PREVIOUS = DAY - timedelta(days=1)
STORAGE = table_for(OzonStorageDailyRecord)
RUNS = table_for(OzonStorageRunRecord)


def daily(product, date):
    return next(row for row in product["economics_7d"]["daily"] if row["day"] == date.isoformat())


def profit(row):
    return number(row["profit"] if "profit" in row else row["margin_rub"]), number(row["margin_percent"])


class StorageHistoryTests(StorageApiCase):
    async def detail(self, store=A, article="X", days=7):
        response = await self.client.get(
            OZON_API, params={"store": store, "article": article, "period_days": days}
        )
        return self.success(response)["product"]

    async def history(self, store=A, article="X", days=7):
        response = await self.client.get(HISTORY, params={"store": store, "article": article, "days": days})
        return {day["date"]: day for day in self.success(response)["days"]}

    async def table(self, store=A, days=7):
        response = await self.client.get(OZON_API, params={"store": store, "period_days": days})
        return {product["article"]: product for product in self.success(response)["products"]}

    # Тест-кейс: нет исходного снимка дня.
    # allureid: bd38f33e-d4a8-4122-8439-9796e69de218
    async def test_no_snapshot(self):
        """Тест-кейс: за закрытый день есть заказы и отчёт, но нет снимка.
        Ожидается пропуск без подстановки расходов соседнего дня или записи снимка.
        """
        # Given
        await self.sample(snapshot=False)
        await self.source.snapshot(self.day, storage=0, profit=660, percent=33)
        original = await self.original_data()
        # When
        row = daily(await self.detail(), DAY)
        point = (await self.history())[DAY.isoformat()]
        # Then
        self.assertIn("snapshot", row["missing"])
        self.assertEqual(profit(row), (None, None))
        self.assertEqual(profit(point), (None, None))
        self.assertIs(point.get("storage_estimated"), False)
        self.assertEqual(await self.original_data(), original)

    # Тест-кейс: устаревшие итоги при пропуске CPC.
    # allureid: 2609876a-ad9c-4199-8ab3-74abc6817af4
    async def test_missing_cpc(self):
        """Тест-кейс: сохранённые итоги за день без подтверждения CPC.
        Ожидается пропуск в пересчёте и устаревшая точка 510 ₽ и 25,5% в истории.
        """
        # Given
        await self.sample(snapshot=False, missing="cpc")
        await self.source.snapshot(DAY, profit=510, percent="25.5")
        original = await self.original_data()
        # When
        row = daily(await self.detail(), DAY)
        point = (await self.history())[DAY.isoformat()]
        # Then
        self.assertIn("advertising_spend", row["missing"])
        self.assertIsNone(row["profit"])
        self.assertEqual(profit(point), (510, Decimal("25.5")))
        self.assertIn("margin", point["stale_fields"])
        self.assertIs(point.get("storage_estimated"), False)
        self.assertEqual(await self.original_data(), original)

    async def prepare_comparison(self, first):
        second = StorageFixture(self.db, A, "Y")
        for source, offset in ((self.source, 29), (second, 30)):
            await source.product()
            await source.stock(first - timedelta(days=40))
            await source.order(first - timedelta(days=offset), "fbo", 1, cancelled=1)
            for day in (first, first + timedelta(days=1)):
                await source.order(day)
                await source.snapshot(day)
        for day in (first, first + timedelta(days=1)):
            await self.source.advertising(day, articles=("X", "Y"))
        await self.source.coverage(first - timedelta(days=30), self.day, today=self.day)
        report = await self.source.report(first - timedelta(days=1))
        x = next(product for product in report.products if product.article == "X")
        y = x.model_copy(update={"article": "Y"})
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                STORAGE.insert().values(
                    store_slug=A,
                    day=y.period.day.isoformat(),
                    article=y.article,
                    period_from=y.period.start.isoformat(),
                    period_to=y.period.end.isoformat(),
                    observed_at=y.observed_at.isoformat(),
                    payload=y.model_dump_json(),
                )
            )

    async def counted_query(self, query):
        count = 0

        def count_reads(conn, cursor, statement, params, context, many):
            nonlocal count
            if any(
                name in statement.lower()
                for name in (
                    "sales_order_lines",
                    "ozon_order_days",
                    "ozon_storage_daily",
                    "ozon_storage_runs",
                )
            ):
                count += 1

        engine = self.db.engine.sync_engine
        event.listen(engine, "before_cursor_execute", count_reads)
        try:
            result = await query
        finally:
            event.remove(engine, "before_cursor_execute", count_reads)
        return result, count

    # Тест-кейс: первая точка сравнения и окно заказов за 30 дней.
    # allureid: 912139ca-186d-4afc-8569-a61ef3a83189
    async def test_comparison_week_and_batch(self):
        """Тест-кейс: на левой границе 37 точек истории разные даты отменённого FBO у X и Y.
        Ожидается пропуск только в первой точке X и пакетное чтение источников за весь период.
        """
        # Given
        first = self.day - timedelta(days=36)
        await self.prepare_comparison(first)
        # Оба диапазона содержат снимок и требуют чтения отчёта хранения.
        await self.source.snapshot(self.day - timedelta(days=1))
        # When
        with (
            patch.object(self.cache, "full_enabled", False),
            patch.object(self.cache, "source_revisions", False),
        ):
            x, single_reads = await self.counted_query(self.detail(article="X", days=36))
            y = await self.detail(article="Y", days=36)
            group, group_reads = await self.counted_query(self.table(days=36))
            short, short_reads = await self.counted_query(self.history(days=7))
            history_x, long_reads = await self.counted_query(self.history(days=30))
            history_y = await self.history(article="Y", days=30)
        # Then
        self.assertEqual(len(short), 14)
        self.assertGreater(single_reads, 0)
        self.assertGreater(short_reads, 0)
        self.assertLessEqual(group_reads, single_reads)
        self.assertLessEqual(long_reads, short_reads)
        for item, points in ((x, history_x), (y, history_y)):
            self.assertEqual(len(points), 37)
            self.assertEqual(next(iter(points)), first.isoformat())
            self.assertEqual(next(reversed(points)), self.day.isoformat())
            article = item["article"]
            for offset in range(2):
                day = first + timedelta(days=offset)
                expected = (None, None) if article == "X" and offset == 0 else (660, 33)
                self.assertEqual(profit(points[day.isoformat()]), expected)
                self.assertEqual(profit(daily(item, day)), expected)
                self.assertEqual(profit(daily(group[article], day)), expected)

    async def read_both(self):
        result = {}
        for store in (A, B):
            detail = await self.detail(store)
            table = (await self.table(store))["X"]
            points = await self.history(store, days=14)
            result[store] = (
                detail["storage"],
                [
                    (
                        profit(daily(detail, day)),
                        profit(daily(table, day)),
                        profit(points[day.isoformat()]),
                        points[day.isoformat()].get("storage_estimated"),
                    )
                    for day in (PREVIOUS, DAY)
                ],
            )
        return result

    async def prepare_cache(self, *, incomplete=False):
        self.assertTrue(self.cache.full_enabled and self.cache.history_enabled)
        source = await self.sample(charges=(20,) if incomplete else ())
        await self.sample(B)
        await source.order(PREVIOUS)
        await source.advertising(PREVIOUS)
        await source.snapshot(PREVIOUS)
        if incomplete:
            await source.report(DAY)
            await self.set_completion(None)
        self.before = await self.original_data(include_storage=False)
        self.warm = await self.read_both()
        self.assertEqual(self.warm, await self.read_both())

    async def set_completion(self, stamp):
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                RUNS.update()
                .where(RUNS.c.store_slug == A, RUNS.c.day == DAY.isoformat())
                .values(completed_at=stamp)
            )

    async def change_expenses(self):
        scope = (STORAGE.c.store_slug == A, STORAGE.c.day == REPORT.isoformat(), STORAGE.c.article == "X")
        async with self.db.transaction(write=True) as conn:
            snapshot = StorageSnapshot.model_validate_json(
                await conn.scalar(select(STORAGE.c.payload).where(*scope))
            )
            first = snapshot.days[0].model_copy(update={"expenses": Decimal(20), "report_rows": 1})
            changed = snapshot.model_copy(
                update={"expenses": Decimal(20), "days": (first, *snapshot.days[1:])}
            )
            await conn.execute(STORAGE.update().where(*scope).values(payload=changed.model_dump_json()))

    async def refreshed(self):
        await self.cache._refresh_reports()
        await self.read_both()
        async with asyncio.timeout(10):
            while self.cache.detail_cache.flights or self.cache.history_cache.flights:
                await asyncio.sleep(0.005)
        cached = await self.read_both()
        with (
            patch.object(self.cache, "full_enabled", False),
            patch.object(self.cache, "source_revisions", False),
        ):
            without_cache = await self.read_both()
        self.assertEqual(cached, without_cache)
        self.assertEqual(cached[B], self.warm[B])
        self.assertEqual(await self.original_data(include_storage=False), self.before)
        self.assertEqual(cached[B][1][1], ((650, Decimal("32.5")),) * 3 + (False,))
        return cached[A]

    def assert_values(self, view, *, active, previous, current):
        storage, rows = view
        self.assertIs(storage.get("fbs_only_zero"), active)
        for result, known in zip(rows, (previous, current), strict=True):
            expected = (660, 33) if known else (None, None)
            self.assertEqual(result, (expected, expected, expected, False))

    # Тест-кейс: отменённый заказ FBO после прогрева.
    # allureid: 7ba9bf05-8d06-473b-a8c8-57082daa20ad
    async def test_invalidate_order(self):
        """Тест-кейс: новый отменённый FBO в одном магазине после прогрева.
        Ожидается пропуск с даты заказа при неизменных вчерашнем дне и втором кабинете.
        """
        # Given
        await self.prepare_cache()
        # When
        await self.source.order(DAY, "fbo", 1, cancelled=1)
        result = await self.refreshed()
        # Then
        self.assert_values(self.warm[A], active=True, previous=True, current=True)
        self.assert_values(result, active=False, previous=True, current=False)

    # Тест-кейс: изменение только строки хранения после прогрева.
    # allureid: 0feee7f6-a2c6-4b42-8c45-a2a0e1f68960
    async def test_invalidate_daily(self):
        """Тест-кейс: после прогрева начислены 20 ₽ при базе ноль.
        Ожидается пропуск в первом магазине, второй и исходные снимки не меняются.
        """
        # Given
        await self.prepare_cache()
        # When
        await self.change_expenses()
        result = await self.refreshed()
        # Then
        self.assert_values(self.warm[A], active=True, previous=True, current=True)
        self.assertEqual(number(result[0]["snapshot"]["expenses"]), 20)
        self.assert_values(result, active=False, previous=False, current=False)

    # Тест-кейс: завершение подготовленного отчёта после прогрева.
    # allureid: c7cf335d-3113-4467-872f-5229211687e3
    async def test_invalidate_run(self):
        """Тест-кейс: меняется только время завершения запуска нового отчёта.
        Ожидается появление прибыли с даты завершённого отчёта в первом кабинете.
        """
        # Given
        await self.prepare_cache(incomplete=True)
        # When
        await self.set_completion(stamp(DAY).isoformat())
        result = await self.refreshed()
        # Then
        self.assert_values(self.warm[A], active=False, previous=False, current=False)
        self.assertEqual(result[0]["report_period"]["day"], DAY.isoformat())
        self.assert_values(result, active=True, previous=False, current=True)

    # Тест-кейс: сохранение только нового наблюдения текущего дня.
    # allureid: 59a8c559-1086-4308-a89d-ff5993ae6b5c
    async def test_save_today_read_yesterday(self):
        """Тест-кейс: повторное наблюдение сегодня и чтение вчерашнего снимка.
        Ожидается единственная запись с 660 ₽ и 33% сегодня и такой же расчёт за вчера без записи.
        """
        # Given
        self.day = DAY
        source = await self.sample(snapshot=False)
        await source.order(PREVIOUS)
        await source.advertising(PREVIOUS)
        prior = await source.snapshot(PREVIOUS)
        early = await source.snapshot(DAY)
        now = stamp(DAY, "18:00")
        current = early.model_copy(update={"observed_at": now})
        repository = OzonMarginRepository(self.db)
        # When
        await repository.save((current,), now)
        original = await self.original_data()
        saved = await repository.read_history((A,), PREVIOUS, DAY)
        for _ in range(2):
            day = daily(await self.detail(), PREVIOUS)
            points = await self.history()
        # Then
        self.assertEqual(len(saved), 2)
        by_date = {row.day: row for row in saved}
        self.assertEqual(by_date[PREVIOUS], prior)
        self.assertEqual(by_date[DAY].observed_at, now)
        self.assertEqual((by_date[DAY].daily_profit_rub, by_date[DAY].daily_margin_percent), (660, 33))
        self.assertEqual(profit(day), (660, 33))
        self.assertEqual(profit(points[PREVIOUS.isoformat()]), (660, 33))
        self.assertEqual(profit(points[DAY.isoformat()]), (660, 33))
        self.assertEqual(await self.original_data(), original)
