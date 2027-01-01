import gzip
import json
from datetime import datetime, timedelta
from hashlib import sha256
from typing import NamedTuple
from uuid import UUID

from httpx import Headers
from pydantic import TypeAdapter
from sqlalchemy import Row

from app.application.ozon_cache_revision import ReportRevision
from app.core.constants import OZON_LOGISTICS, OZON_MARGIN, OzonStockView
from app.dto.ozon_economics import OzonProducts, OzonProductsQuery
from app.infrastructure.ozon_list_cache import FULL_NAMESPACE
from app.web.json_gzip import OZON_API
from tests.web.ozon_stock_fixture import BASE, StockTableCase
from tests.web.ozon_stock_sources import seed


class PublicationHashes(NamedTuple):
    scope: str
    source: str


async def publication_hashes(
    case: StockTableCase,
    *,
    store: str | None = None,
    period_days: int = 7,
    stock: str = "in_stock",
    namespace: str = FULL_NAMESPACE,
) -> PublicationHashes:
    access = sorted(set(case.stores))
    selection = OzonProductsQuery(
        stores=(store,) if store else tuple(access),
        period_from=case.day - timedelta(days=period_days),
        period_to=case.day - timedelta(days=1),
        stock=OzonStockView(stock),
    )
    scope = [
        namespace,
        OZON_LOGISTICS.formula_version,
        OZON_MARGIN.formula_version,
        access,
        selection.model_dump(mode="json"),
        False,
        case.day.isoformat(),
        case.config.json_gzip_level if case.config.ozon_json_gzip else None,
    ]
    revision = (await case.reader()).scoped(selection.stores)
    return PublicationHashes(
        sha256(json.dumps(scope, sort_keys=True).encode("utf-8")).hexdigest(),
        sha256(TypeAdapter(ReportRevision).dump_json(revision)).hexdigest(),
    )


class RawReport(NamedTuple):
    status: int
    headers: Headers
    body: bytes

    @property
    def varies_by_encoding(self) -> bool:
        return "accept-encoding" in {
            token.strip().lower() for token in self.headers.get("vary", "").split(",")
        }


class StockPublicationTests(StockTableCase):
    async def raw_report(
        self,
        encoding: str = "identity",
        *,
        store: str | None = None,
        period_days: int = 7,
        stock: str = "in_stock",
    ) -> RawReport:
        params = {"period_days": period_days, "stock": stock}
        if store:
            params["store"] = store
        async with self.client.stream(
            "GET",
            OZON_API,
            params=params,
            headers={"Accept-Encoding": encoding, "Accept": "application/json"},
        ) as response:
            body = b"".join([chunk async for chunk in response.aiter_raw()])
            return RawReport(response.status_code, response.headers, body)

    def assert_published(self, row: Row, reply: RawReport, *, compressed: bool = False) -> OzonProducts:
        self.assertEqual(reply.status, 200)
        self.assertEqual(reply.headers.get("Content-Encoding"), "gzip" if compressed else None)
        self.assertEqual(reply.varies_by_encoding, self.config.ozon_json_gzip)
        self.assertEqual(UUID(reply.headers["X-Ozon-Report-Version"]), UUID(row.version))
        published = datetime.fromisoformat(reply.headers["X-Ozon-Report-Published-At"])
        self.assertIsNotNone(published.utcoffset())
        self.assertEqual(published, datetime.fromisoformat(row.published_at))
        if compressed:
            self.assertEqual(reply.body, row.payload)
        actual = gzip.decompress(reply.body) if compressed else reply.body
        saved = gzip.decompress(row.payload) if self.config.ozon_json_gzip else row.payload
        self.assertEqual(actual, saved)
        self.assertEqual(row.identity_size, len(actual) if self.config.ozon_json_gzip else 0)
        return OzonProducts.model_validate_json(actual)

    def assert_cache_reuse(self, *, scopes: int) -> None:
        cache = self.cache.full_cache
        self.assertEqual(cache.stats.builds, scopes)
        self.assertEqual(cache.stats.hits, 1)
        self.assertEqual(cache.entries, scopes)
        self.assertEqual(cache.stats.oversized, 0)

    async def single_publication(self) -> Row:
        rows = await self.publications()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual((row.scope, row.source), await publication_hashes(self))
        return row

    async def measure_identity(self, *, threshold_offset: int) -> int:
        await self.configure(ozon_full_cache_enabled=False)
        control = await self.raw_report()
        self.assertEqual(control.status, 200)
        self.assertNotIn("Content-Encoding", control.headers)
        self.assertFalse(await self.publications())
        size = len(control.body)
        await self.configure(
            ozon_full_cache_enabled=True,
            ozon_json_gzip=True,
            json_gzip_min_bytes=size + threshold_offset,
            ozon_large_identity_limit=1,
        )
        return size

    def assert_baseline(self, report: OzonProducts, *, product_count: int = 1) -> None:
        self.assertEqual(len(report.products), product_count)
        (product,) = (p for p in report.products if p.store_slug == "trusthome")
        self.assertEqual((product.store_slug, product.article), ("trusthome", "X"))
        stock = product.stock
        self.assertEqual(
            (stock.total, stock.fbs, stock.fbo, stock.fulfillment, stock.days, stock.inbound),
            BASE,
        )
        self.assertEqual(stock.orders_21d, 42)
        self.assertTrue(stock.coverage.complete)
        self.assertFalse(stock.inbound_partial)

    # Тест-кейс: два SHA-256 и повторное чтение.
    # allureid: aa616620-503a-4b39-9695-013ce0ba9e67
    async def test_repeat_same_revision(self):
        """Тест-кейс: запрос магазина A с правами A+B дважды.
        Ожидается одна неизменная публикация с вычисленными SHA-256 выборки и ревизии A.
        """
        # Given
        await seed(self.db, self.day, self.now)
        await seed(self.db, self.day, self.now, store="tris")
        self.stores = ("trusthome", "tris")
        self.assertEqual(self.config.json_gzip_level, 5)
        self.assertEqual(self.cache.full_cache.entries, 0)
        self.assertFalse(await self.publications())
        hashes = await publication_hashes(self, store="trusthome")
        self.assertNotEqual(hashes.source, (await publication_hashes(self)).source)

        # When
        first = await self.raw_report(store="trusthome")
        before = await self.publications()
        repeated = await self.raw_report(store="trusthome")
        after = await self.publications()

        # Then
        self.assert_cache_reuse(scopes=1)
        self.assertEqual(hashes, await publication_hashes(self, store="trusthome"))
        self.assertEqual(len(before), 1)
        self.assertEqual(before, after)
        row = before[0]
        self.assertEqual((row.scope, row.source), hashes)
        self.assert_baseline(self.assert_published(row, first))
        self.assert_baseline(self.assert_published(row, repeated))

    # Тест-кейс: разные права при одинаковом запросе.
    # allureid: 6932aed0-29cb-4d7c-8c76-c10cfec0cc60
    async def test_access_scopes(self):
        """Тест-кейс: явный выбор A и общий отчёт при правах A+B и A.
        Ожидается три области публикации. Строка B видна только в общем отчёте с правами A+B.
        """
        # Given
        await seed(self.db, self.day, self.now)
        await seed(self.db, self.day, self.now, store="tris")
        both, one = ("trusthome", "tris"), ("trusthome",)
        results = {}

        # When
        for store in ("trusthome", None):
            for access in (both, one):
                self.stores = access
                hashes = await publication_hashes(self, store=store)
                results[access, store] = hashes, await self.raw_report(store=store)

        # Then
        rows = {row.scope: row for row in await self.publications()}
        self.assert_cache_reuse(scopes=3)
        self.assertEqual(len(rows), 3)
        self.assertEqual(results[one, "trusthome"][0], results[one, None][0])
        self.assertNotEqual(results[both, "trusthome"][0].scope, results[one, "trusthome"][0].scope)
        for (access, store), (hashes, reply) in results.items():
            row = rows[hashes.scope]
            self.assertEqual(row.source, hashes.source)
            report = self.assert_published(row, reply)
            expected = [("trusthome", "X", 21)]
            if access == both and store is None:
                expected.append(("tris", "X", 12))
            self.assertCountEqual(
                [(p.store_slug, p.article, p.stock.total) for p in report.products], expected
            )

    # Тест-кейс: разные периоды.
    # allureid: 7febd2a4-efdf-4974-8f04-2d05777208f3
    async def test_period_scopes(self):
        """Тест-кейс: переход с 7 дней на 14 и обратно.
        Ожидается две публикации с разным оборотом и одинаковым 21-дневным запасом.
        """
        # Given
        await seed(self.db, self.day, self.now, split_turnover=True)
        periods = (7, 14, 7)

        # When
        replies = [await self.raw_report(period_days=days) for days in periods]

        # Then
        rows = {row.scope: row for row in await self.publications()}
        self.assert_cache_reuse(scopes=2)
        self.assertEqual(len(rows), 2)
        self.assertEqual(len({row.source for row in rows.values()}), 1)
        for days, turnover, reply in zip(periods, (2100, 3150, 2100), replies, strict=True):
            hashes = await publication_hashes(self, period_days=days)
            row = rows[hashes.scope]
            self.assertEqual(row.source, hashes.source)
            report = self.assert_published(row, reply)
            self.assertEqual(report.period_from, self.day - timedelta(days=days))
            self.assertEqual(report.period_to, self.day - timedelta(days=1))
            self.assertEqual(report.products[0].economics_7d.turnover, turnover)
            self.assert_baseline(report)

    # Тест-кейс: разные фильтры.
    # allureid: 09b3ca56-19d5-4c0e-8b4d-cff8f2f6d414
    async def test_stock_scopes(self):
        """Тест-кейс: четыре фильтра и повторное открытие товаров с остатками.
        Ожидается отдельная выборка по каждому фильтру при общей ревизии магазина.
        """
        # Given
        await seed(self.db, self.day, self.now, extra_products=True)
        articles = {"in_stock": ["X"], "all": ["X", "Z", "U"], "out_of_stock": ["Z"], "working": ["X", "U"]}

        # When
        replies = [(stock, await self.raw_report(stock=stock)) for stock in (*articles, "in_stock")]

        # Then
        rows = {row.scope: row for row in await self.publications()}
        self.assert_cache_reuse(scopes=4)
        self.assertEqual(len(rows), 4)
        self.assertEqual(len({row.source for row in rows.values()}), 1)
        for stock, reply in replies:
            hashes = await publication_hashes(self, stock=stock)
            row = rows[hashes.scope]
            self.assertEqual(row.source, hashes.source)
            report = self.assert_published(row, reply)
            self.assertCountEqual(
                [(p.article, p.stock_paused) for p in report.products],
                [(article, article == "Z") for article in articles[stock]],
            )

    # Тест-кейс: байты одной публикации на пороге gzip.
    # allureid: aea793f5-18c7-4c90-93a1-e329d36fd948
    async def test_gzip_at_threshold(self):
        """Тест-кейс: gzip и потоковый identity для отчёта размером ровно в порог.
        Ожидается совпадение исходных байтов с публикацией, включая неполные данные B/Y.
        """
        # Given
        await seed(self.db, self.day, self.now)
        await seed(self.db, self.day, self.now, store="tris", article="Y", missing=True, stale=True)
        self.stores = ("trusthome", "tris")
        size = await self.measure_identity(threshold_offset=0)

        # When
        compressed = await self.raw_report("gzip, identity")
        plain = await self.raw_report()

        # Then
        row = await self.single_publication()
        self.assertEqual(row.identity_size, size)
        self.assert_published(row, compressed, compressed=True)
        report = self.assert_published(row, plain)
        self.assert_baseline(report, product_count=2)
        products = {(p.store_slug, p.article): p for p in report.products}
        self.assertEqual(products["trusthome", "X"].economics_7d.turnover, 4200)
        stock = products["tris", "Y"].stock
        self.assertFalse(stock.coverage.complete)
        self.assertIsNone(stock.days)
        self.assertIsNone(stock.inbound)
        self.assertTrue(stock.inbound_partial)
        self.assertEqual(stock.inbound_state, "unavailable")

    # Тест-кейс: размер меньше порога.
    # allureid: 7f427e49-6206-4d1b-87dd-29b6e597fa5b
    async def test_identity_below_threshold(self):
        """Тест-кейс: размер JSON на один байт меньше порога.
        Ожидается несжатый ответ при наличии сжатого снимка в БД.
        """
        # Given
        await seed(self.db, self.day, self.now)
        size = await self.measure_identity(threshold_offset=1)

        # When
        reply = await self.raw_report("gzip, identity")

        # Then
        row = await self.single_publication()
        self.assertEqual(row.identity_size, size)
        self.assert_baseline(self.assert_published(row, reply))

    # Тест-кейс: сжатие отключено.
    # allureid: a953dc1c-cc73-464b-a2d0-269c57f4f477
    async def test_disabled_compression(self):
        """Тест-кейс: клиент допускает gzip при отключённом сжатии.
        Ожидается исходный JSON в публикации и в обоих ответах без согласования кодировок.
        """
        # Given
        await seed(self.db, self.day, self.now)
        await self.configure(ozon_json_gzip=False)

        # When
        either = await self.raw_report("gzip, identity")
        plain = await self.raw_report()

        # Then
        row = await self.single_publication()
        self.assertEqual(row.identity_size, 0)
        self.assert_baseline(self.assert_published(row, either))
        self.assert_baseline(self.assert_published(row, plain))

    # Тест-кейс: полный кеш отключён.
    # allureid: cb5af564-4579-4958-8add-d73e9a5b4256
    async def test_disabled_full_cache(self):
        """Тест-кейс: отчёт по товарам с остатками при отключённом полном кеше.
        Ожидается заполненная таблица без публикации и её метаданных.
        """
        # Given
        await seed(self.db, self.day, self.now)
        await self.configure(ozon_full_cache_enabled=False)

        # When
        reply = await self.raw_report()
        metadata = await self.get("/table-version", view="full")

        # Then
        self.assertEqual(reply.status, 200)
        for header in ("Content-Encoding", "X-Ozon-Report-Version", "X-Ozon-Report-Published-At"):
            self.assertNotIn(header, reply.headers)
        self.assert_baseline(OzonProducts.model_validate_json(reply.body))
        self.assertEqual(metadata.status_code, 200)
        self.assertIsNone(metadata.json())
        self.assertFalse(await self.publications())

    # Тест-кейс: разрешён только gzip ниже порога.
    # allureid: 21936eb6-fefc-4bce-987f-fc2065931c28
    async def test_gzip_required_below_threshold(self):
        """Тест-кейс: запрет identity для ответа на один байт меньше порога.
        Ожидается gzip из публикации даже при малом размере отчёта.
        """
        # Given
        await seed(self.db, self.day, self.now)
        size = await self.measure_identity(threshold_offset=1)

        # When
        compressed = await self.raw_report("gzip, identity;q=0")
        plain = await self.raw_report()

        # Then
        row = await self.single_publication()
        self.assertEqual(row.identity_size, size)
        self.assert_published(row, compressed, compressed=True)
        self.assert_baseline(self.assert_published(row, plain))

    # Тест-кейс: нет допустимого кодирования.
    # allureid: 6829c21b-8a5a-4b59-8d5e-9ef855d3fd9d
    async def test_unacceptable_encoding(self):
        """Тест-кейс: между чтениями клиент запрещает все доступные кодировки.
        Ожидается 406 без данных таблицы, после снятия запрета доступна та же публикация.
        """
        # Given
        await seed(self.db, self.day, self.now)
        first = await self.raw_report()
        row = await self.single_publication()
        self.assert_published(row, first)

        # When
        rejected = await self.raw_report("gzip;q=0, identity;q=0")
        repeated = await self.raw_report()

        # Then
        self.assertEqual(rejected.status, 406)
        self.assertTrue(rejected.varies_by_encoding)
        self.assertEqual(rejected.body, b"")
        self.assertEqual(row, await self.single_publication())
        self.assert_baseline(self.assert_published(row, repeated))
