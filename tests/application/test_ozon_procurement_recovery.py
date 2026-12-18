from contextlib import redirect_stderr
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from sqlalchemy import select

from app.dto.ozon_procurement import ProcurementEvidence
from app.infrastructure.async_database import table_for
from app.infrastructure.ozon_procurement_orm import ProcurementPublicationRecord, ProcurementRecoveryRecord
from tests.infrastructure.test_ozon_procurement_repository import (
    ARTICLE,
    DAY,
    OBSERVED,
    STORE,
    ProcurementDatabaseCase,
)

OPS = table_for(ProcurementRecoveryRecord)


def field(name="storefront", amount=400, **changes):
    return ProcurementEvidence(
        store_slug=STORE,
        article=ARTICLE,
        product_id="2233",
        day=DAY,
        field=name,
        amount=Decimal(amount),
        source="archive",
        received_at=OBSERVED,
    ).model_copy(update=changes)


class RecoveryTests(ProcurementDatabaseCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.daily_price(store=STORE, article=ARTICLE, product_id="2233", seller=500)
        await self.product(stock=1, product_id="2233")

    def service(self):
        from app.application.ozon_procurement_recovery import RecoveryService
        from app.infrastructure.ozon_procurement_recovery import RecoveryRepository

        return RecoveryService(self.repository(), RecoveryRepository(self.db, self.revision))

    async def preview(self, *rows):
        return await self.service().preview(DAY, (STORE,), rows)

    async def apply(self, *rows, backup=True, version=None):
        token = version or (await self.preview(*rows)).version
        return await self.service().apply(DAY, (STORE,), rows, version=token, backup=backup)

    async def operations(self):
        async with self.db.transaction() as conn:
            return (await conn.execute(select(OPS))).all()

    # Тест-кейс: Обязательная дата
    # allureid: 83098905-cd5a-40ba-b3a5-1c27997287ad
    async def test_day(self):
        """Тест-кейс: Обязательная дата.
        Ожидается следующий результат. Отказ до расчёта и записи
        """
        # Given
        from scripts.ops.ozon_procurement_recovery import parser

        args = ["--store", "tris"]
        # When
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as exc:
            parser().parse_args(args)
        # Then
        self.assertNotEqual(exc.exception.code, 0)
        self.assertFalse(await self.operations())

    # Тест-кейс: Обязательная область
    # allureid: dec265f8-b73c-426a-9657-26ada1c53b30
    async def test_scope(self):
        """Тест-кейс: Обязательная область.
        Ожидается следующий результат. Отказ без обработки всех магазинов
        """
        # Given
        from scripts.ops.ozon_procurement_recovery import parser

        args = ["--day", "2026-12-17"]
        # When
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as exc:
            parser().parse_args(args)
        # Then
        self.assertNotEqual(exc.exception.code, 0)
        self.assertFalse(await self.operations())

    # Тест-кейс: Предварительный расчёт
    # allureid: 2b10b175-8033-45e8-b9c6-5af41e765150
    async def test_preview(self):
        """Тест-кейс: Предварительный расчёт.
        Ожидается следующий результат. По умолчанию локальная сверка трёх товаров без записей
        """
        # Given
        await self.daily_price(store=STORE, article="second", product_id="2234", seller=1000)
        await self.orders(article="second")
        await self.margin(article="second")
        await self.daily_price(store=STORE, article="third", product_id="2235", seller=800)
        # When
        result = await self.preview(field())
        # Then
        self.assertEqual(result, await self.preview(field()))
        self.assertEqual(result.additions, (field(),))
        by_article = {r.article: r for r in result.rows}
        self.assertEqual(len(by_article), 3)
        self.assertIn("margin", by_article["second"].available)
        self.assertIn("purchase", by_article["third"].missing)
        self.assertFalse(await self.operations())

    # Тест-кейс: Старый день и современный каталог
    # allureid: 4d05227c-2973-4cb3-9717-c926a780cd77
    async def test_past(self):
        """Тест-кейс: Старый день и современный каталог.
        Ожидается следующий результат. Показано только доказуемое за 10.12, состав листа не выдуман
        """
        # Given
        await self.product(article="NEW", stock=1, product_id="7000")
        # When
        report = await self.preview(field())
        # Then
        self.assertEqual([r.article for r in report.rows], [ARTICLE])
        self.assertFalse(await self.operations())

    # Тест-кейс: Применение архива и повтор
    # allureid: 49708849-ed63-4048-86b9-267be65f4db3
    async def test_apply_twice(self):
        """Тест-кейс: Применение архива и повтор.
        Ожидается следующий результат. Добавлены только два пропуска в отдельном слое, повтор идемпотентен
        """
        # Given
        from app.dto.ozon_margin import OzonMarginSnapshot
        from app.dto.ozon_prices import PriceValue, PriceValues
        from app.infrastructure.ozon_margin_orm import OzonMarginDailyRecord
        from app.infrastructure.ozon_prices_orm import OzonPriceDailyRecord

        await self.margin()
        m = table_for(OzonMarginDailyRecord)
        t = table_for(OzonPriceDailyRecord)
        payload = PriceValues(
            green_price=PriceValue(amount=0, state="available", received_at=OBSERVED)
        ).model_dump_json()
        async with self.db.transaction(write=True) as conn:
            await conn.execute(t.update().values(last_payload=payload))
            saved = OzonMarginSnapshot.model_validate_json(await conn.scalar(select(m.c.payload)))
            original = saved.model_copy(
                update={"inputs": saved.inputs.model_copy(update={"fulfillment": None})}
            ).model_dump_json()
            await conn.execute(m.update().values(payload=original))
        rows = (field(), field("fulfillment", 15), field("card", 99), field("buyout_percent", 99))
        version = (await self.preview(*rows)).version
        # When
        one = await self.apply(*rows, version=version)
        two = await self.apply(*rows, version=version)
        # Then
        self.assertEqual(one, two)
        self.assertEqual(len(await self.operations()), 1)
        self.assertEqual(one.additions, rows[:2])
        (item,) = await self.repository().load((STORE,), DAY)
        self.assertEqual(
            (item.storefront, item.card, item.economics.inputs.fulfillment, item.economics.buyout_percent),
            (400, 0, 15, 80),
        )
        async with self.db.transaction() as conn:
            self.assertEqual(await conn.scalar(select(t.c.last_payload)), payload)
            self.assertEqual(await conn.scalar(select(m.c.payload)), original)

    # Тест-кейс: Нет резервной копии
    # allureid: 10613182-79b8-48f2-bf9d-058e83a59e5d
    async def test_backup(self):
        """Тест-кейс: Нет резервной копии.
        Ожидается следующий результат. Отказ в применении
        """
        # Given
        version = (await self.preview(field())).version

        # When
        with self.assertRaises(ValueError):
            await self.apply(field(), backup=False, version=version)
        # Then
        self.assertFalse(await self.operations())

    # Тест-кейс: Непроверенный источник
    # allureid: bf04cb6f-35e7-4f69-b2dd-6be5c6261663
    async def test_approval(self):
        """Тест-кейс: Непроверенный источник.
        Ожидается следующий результат. Расширение источников заблокировано
        """
        # Given
        version = (await self.preview(field())).version

        # When
        with self.assertRaises(ValueError):
            await self.apply(field(), field("card", 350, source="unknown"), version=version)
        # Then
        self.assertFalse(await self.operations())

    # Тест-кейс: Изменение входов после сверки
    # allureid: b95385f7-f963-4df3-be5d-f4b0d95278a1
    async def test_changed(self):
        """Тест-кейс: Изменение входов после сверки.
        Ожидается следующий результат. Устаревший расчёт отклонён целиком
        """
        # Given
        version = (await self.preview(field())).version
        await self.margin()
        # When
        with self.assertRaises(ValueError):
            await self.apply(field(), version=version)
        # Then
        self.assertFalse(await self.operations())

    # Тест-кейс: Исправление с явной датой
    # allureid: 6227b723-bbe4-4678-a16e-75d99370c5a9
    async def test_zero(self):
        """Тест-кейс: Исправление с явной датой.
        Ожидается следующий результат. Принят исторический ноль с происхождением
        """
        # Given
        row = field("fulfillment", 0, source="correction", received_at=OBSERVED + timedelta(days=1))
        # When
        result = await self.apply(row)
        # Then
        self.assertEqual(result.additions, (row,))
        self.assertIn("correction", (await self.operations())[0].payload)

    # Тест-кейс: Недоказанные суммы
    # allureid: 8eead05b-af25-4a26-b430-9a8c1b85c54f
    async def test_unproven(self):
        """Тест-кейс: Недоказанные суммы.
        Ожидается следующий результат. Ни одного допустимого доказательства для закупки
        """
        # Given
        values = tuple(field("purchase", 0, source=kind) for kind in ("current", "average", "guess")) + (
            field("purchase", 300, article="neighbor"),
        )
        # When
        report = await self.preview(*values)
        # Then
        self.assertFalse(report.additions)
        self.assertEqual(len(report.rejected), 4)
        costs = await self.preview(field("commission_amount", 10), field("advertising_amount", 2))
        self.assertFalse(costs.additions)
        self.assertEqual(len(costs.rejected), 2)
        self.assertFalse(await self.operations())

    # Тест-кейс: Архив другой карточки
    # allureid: bbf13041-2d51-44d4-ae17-767de03f6e1f
    async def test_wrong_card(self):
        """Тест-кейс: Архив другой карточки.
        Ожидается следующий результат. Нет восстановления цены чужой карточки
        """
        # Given
        wrong = field(product_id="7799")
        # When
        report = await self.preview(wrong)
        # Then
        self.assertFalse(report.additions)
        self.assertTrue(report.rejected)

    # Тест-кейс: Запасной день при восстановлении
    # allureid: be389f5e-f8ff-4a6a-a3af-197c1b7d50b7
    async def test_carry(self):
        """Тест-кейс: Запасной день при восстановлении.
        Ожидается следующий результат. Для отчёта 17.12 цена временная, факта E на Y нет
        """
        # Given
        from app.dto.ozon_prices import PriceValue, PriceValues
        from app.infrastructure.ozon_prices_orm import OzonPriceDailyRecord

        t = table_for(OzonPriceDailyRecord)
        day = DAY - timedelta(days=1)
        payload = PriceValues(
            seller_price=PriceValue(amount=500, state="available", received_at=OBSERVED - timedelta(days=1))
        ).model_dump_json()
        async with self.db.transaction(write=True) as conn:
            await conn.execute(
                t.update().values(day=day.isoformat(), first_payload=payload, last_payload=payload)
            )
        # When
        report = await self.preview(field("seller", 500, day=day, received_at=OBSERVED - timedelta(days=1)))
        (item,) = await self.repository().load((STORE,), DAY)
        # Then
        self.assertFalse(report.additions)
        self.assertEqual((item.seller, item.dates.seller), (500, day))

        await self.daily_price(store=STORE, article=ARTICLE, product_id="2233", seller=520)
        await self.apply(field("storefront", 410))
        (next_item,) = await self.repository().load((STORE,), DAY + timedelta(days=1))
        self.assertEqual((next_item.storefront, next_item.dates.storefront), (410, DAY))
        self.assertFalse(next_item.has_margin_snapshot)

    # Тест-кейс: Отмена до публикации
    # allureid: 25ba17a8-6dec-417b-858a-075b4b7eed06
    async def test_cancel(self):
        """Тест-кейс: Отмена до публикации.
        Ожидается следующий результат. Отменяется только дополнение A
        """
        # Given
        from app.application.ozon_procurement import build_table
        from app.core.constants import JobStatus
        from app.dto.ozon_procurement import ProcurementVersion

        await self.daily_price(store=STORE, article="control", product_id="3000", seller=500)
        await self.product(article="control", stock=1, product_id="3000")
        original = await self.repository().load((STORE,), DAY)
        control = next(item for item in original if item.product.article == "control")
        first = build_table(DAY, (control,))
        previous = ProcurementVersion(
            day=DAY,
            rows=first.rows,
            dates=first.dates,
            token="v1",
            published_at=OBSERVED,
            status=JobStatus.PARTIAL,
        )
        a = await self.apply(field())
        await self.apply(field("card", 350))
        updated = build_table(DAY, await self.repository().load((STORE,), DAY), previous)
        from app.dto.ozon_procurement import ProcurementDestination
        from app.infrastructure.ozon_procurement_publications import OzonProcurementPublications

        plan = build_table(DAY, await self.repository().load((STORE,), DAY))
        await OzonProcurementPublications(self.db).prepare(
            ProcurementDestination(document_id="doc", sheet_id=2), "prepared", "sum", plan
        )
        self.assertEqual(updated.operations, ())
        # When
        await self.service().cancel(DAY, (STORE,), a.version)
        # Then
        item = next(i for i in await self.repository().load((STORE,), DAY) if i.product.article == ARTICLE)
        self.assertEqual((item.storefront, item.card), (None, 350))
        self.assertCountEqual([row.cancelled for row in await self.operations()], [1, 0])

    # Тест-кейс: Защита опубликованной операции
    # allureid: 0a5ba50c-4816-4d1b-9b5f-583e120af004
    async def test_published(self):
        """Тест-кейс: Защита опубликованной операции.
        Ожидается следующий результат. Отмена после публикации заблокирована
        """
        # Given
        a = await self.apply(field())
        await self.insert(
            table_for(ProcurementPublicationRecord),
            token="published",
            day=DAY.isoformat(),
            document_id="doc",
            sheet_id=2,
            checksum="sum",
            payload="[]",
            confirmed=1,
            operations=a.version,
        )
        # When
        with self.assertRaises(ValueError):
            await self.service().cancel(DAY, (STORE,), a.version)
        # Then
        self.assertEqual((await self.operations())[0].cancelled, 0)

    # Тест-кейс: Применение за прошлый срок
    # allureid: 944cae19-62d3-42f8-8c1f-081fb4b4ed83
    async def test_no_publish(self):
        """Тест-кейс: Применение за прошлый срок.
        Ожидается следующий результат. Пропуск за 10.12 закрыт только в CheckStock
        """
        # Given
        with patch("app.container.ozon_procurement_service") as publish:
            # When
            await self.apply(field())
            # Then
            publish.assert_not_called()
        self.assertEqual((await self.operations())[0].day, DAY.isoformat())
