import asyncio
from datetime import timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, patch

from app.application.ozon_limits import OzonLimitsService
from app.core.constants import OZON_API, OZON_PRICE_CHANGES, OZON_PRICES, OzonPriceSource
from app.core.constants import OzonPriceChangeState as State
from app.dto.ozon_price_changes import OzonPriceChangeReceipt
from app.infrastructure.ozon_limits_repository import OzonLimitsRepository
from app.infrastructure.ozon_price_changes_repository import OzonPriceChangeRepository
from app.jobs.async_locks import hold
from tests.application.ozon_price_scenario import ARTICLE, STORE, PriceScenario, T


class PriceChanges(PriceScenario):
    # Тест-кейс: Один артикул во всех кабинетах
    # allureid: f610e6f3-b069-453e-a614-8e02d03d7527
    async def test_b01_stores(self):
        """Тест-кейс: Один артикул во всех кабинетах.

        Ожидается восемь независимых резервов и импортов.
        """
        # Given
        stores = ("GOGOL", "RIMILI", "ROCKKIDDO", "SOKOLOFF", "TOYKA", "TRIS", "TRUSTHOME", "FUTURE")
        services = [self.new_service(s) for s in stores]
        ops = await asyncio.gather(
            *(self.preview(service=svc, store=s) for svc, s in zip(services, stores, strict=True))
        )
        barrier = asyncio.Barrier(len(stores))
        self.on_write = barrier.wait
        # When
        await asyncio.gather(*(svc.begin(op) for svc, op in zip(services, ops, strict=True)))
        reserved = await self.owners()
        await asyncio.wait_for(
            asyncio.gather(*(svc.execute(op.id) for svc, op in zip(services, ops, strict=True))), 20
        )
        # Then
        self.assertEqual(reserved, {str(op.id) for op in ops})
        self.assertCountEqual([s for s, _ in self.imports], stores)
        for op in ops:
            self.assertEqual((await self.repo.get(op.id)).state, "succeeded")
        self.assertFalse(await self.owners())

    # Тест-кейс: Два автора в одном кабинете
    # allureid: 65e6e40f-0674-442b-9c66-76f9c03f7773
    async def test_b02_competitors(self):
        """Тест-кейс: Два автора в одном кабинете.

        Ожидается только один запуск и различимый конфликт.
        """
        # Given
        plans = (await self.preview(user=11), await self.preview(user=12, target_price=1200))
        barrier = asyncio.Barrier(2)
        release = asyncio.Event()
        self.on_write = release.wait

        async def submit(plan):
            await barrier.wait()
            return await self.post(plan, headers={"X-Test-User": str(plan.user_id)})

        # When
        try:
            responses = await asyncio.gather(*(submit(plan) for plan in plans))
            reserved = await self.owners()
        finally:
            release.set()
            await asyncio.gather(*self.spawned)
        # Then
        self.assertCountEqual([r.status_code for r in responses], [200, 409])
        winner = next(plan for plan in plans if str(plan.id) in reserved)
        other = next(r for r in responses if r.status_code == 409)
        self.assertEqual(other.json()["detail"], "ozon_price_change_in_progress")
        self.assertNotIn(str(winner.id), other.text)
        self.assertEqual([Decimal(r["price"]) for _, r in self.imports], [winner.plan.price])
        self.assertEqual((await self.repo.get(winner.id)).state, "succeeded")
        self.assertFalse(await self.owners())

    # Тест-кейс: Два запроса одного автора
    # allureid: 0cd5317e-e39c-4590-8d90-9b74d47d04ab
    async def test_b03_same_uuid(self):
        """Тест-кейс: Два запроса одного автора.

        Ожидается единственный запуск с возвратом результата.
        """
        # Given
        op = await self.preview()
        original = OzonPriceChangeRepository.claim
        gate = asyncio.Event()
        self.on_write = gate.wait

        async def slow_claim(repo, operation, *, expected):
            await asyncio.sleep(0.65)
            return await original(repo, operation, expected=expected)

        # When
        with patch.object(OzonPriceChangeRepository, "claim", slow_claim):
            try:
                both = await asyncio.wait_for(asyncio.gather(self.post(op), self.post(op)), 6)
            finally:
                gate.set()
        await asyncio.gather(*self.spawned)
        again = await self.post(op)
        # Then
        self.assertEqual([r.status_code for r in both], [200, 200])
        self.assertEqual(again.json()["state"], "succeeded")
        self.assertEqual((len(self.imports), len(self.spawned)), (1, 1))

    # Тест-кейс: Граница свободной отправки
    # allureid: be951c8c-3700-40f6-8ae1-427cca0c7b99
    async def test_b04_boundary(self):
        """Тест-кейс: Граница свободной отправки.

        Ожидается общий срок и снятие на 900-й секунде.
        """
        # Given
        op = await self.sent()
        self.empty = True
        # When
        for t in (0, 450, 899):
            self.at(t)
            views = await asyncio.gather(self.service.check(op), self.service.check(op))
            for view in views:
                self.assertEqual(view.verification_deadline_at, T + timedelta(seconds=900))
                self.assertEqual(view.state, "uncertain")
        # Then
        self.assertEqual(await self.owners(), {str(op.id)})
        await self.check_closed(op)

    # Тест-кейс: Старый формат времени
    # allureid: ee9dcc70-5321-42e7-8125-63b1842381c7
    async def test_b05_legacy(self):
        """Тест-кейс: Старый формат времени.

        Ожидается срок по единственной старой отметке.
        """
        # Given
        op = await self.sent(sent_at=None, updated_at=T + timedelta(seconds=850))
        # When
        result = await self.check_closed(op)
        # Then
        self.assertEqual(result.verification_deadline_at, T + timedelta(seconds=900))

    # Тест-кейс: Обратный порядок меток
    # allureid: 8d9ec306-d045-4a2f-86be-c8c41bca849c
    async def test_b06_first_attempt(self):
        """Тест-кейс: Обратный порядок меток.

        Ожидается отсчёт от более раннего времени.
        """
        # Given
        op = await self.sent(sent_at=T + timedelta(seconds=250))
        # When
        result = await self.check_closed(op)
        # Then
        self.assertEqual(result.verification_deadline_at, T + timedelta(seconds=900))

    # Тест-кейс: Работающий владелец на границе
    # allureid: dd519df3-2f8a-40a1-9f91-f633d3ac805f
    async def test_b07_active(self):
        """Тест-кейс: Работающий владелец на границе.

        Ожидается защита работающего владельца даже после порога.
        """
        # Given
        op = await self.claimed()
        entered, cancelling, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def delayed():
            entered.set()
            try:
                await asyncio.Event().wait()
            finally:
                cancelling.set()
                await release.wait()

        self.on_write = delayed
        task = asyncio.create_task(self.service.execute(op.id))
        await asyncio.wait_for(entered.wait(), 5)
        task.cancel()
        await asyncio.wait_for(cancelling.wait(), 5)
        # When
        try:
            self.at(900)
            (candidate,) = await self.repo.candidates(None, 1)
            outcome, result, busy = await asyncio.gather(
                self.new_service().recover(candidate, remote=False), self.service.check(op), self.plan_post()
            )
            self.at(904)
            owners = await self.owners()
            active = await self.service.check(op)
        finally:
            self.at(905)
            release.set()
            with self.assertRaises(asyncio.CancelledError):
                await task
        # Then
        self.assertEqual(owners, {str(op.id)})
        self.assertTrue(outcome.busy)
        self.assertEqual(outcome.overdue_seconds, 0)
        self.assertEqual((result.state, active.state), ("sending", "sending"))
        self.assertEqual(busy.status_code, 409)
        self.assertEqual((await self.service.check(op)).state, "closed_unconfirmed")
        self.assertFalse(await self.owners())
        self.assertEqual(len(self.imports), 1)

    # Тест-кейс: Срок самого плана
    # allureid: 36c137b4-e0e3-4805-9bbd-9edfcaad6b26
    async def test_b08_expiry(self):
        """Тест-кейс: Срок самого плана.

        Ожидается недействительность на границе.
        """
        # Given
        other = await self.preview()
        op = await self.preview()
        self.assertFalse(await self.owners())
        # When
        self.at(179)
        before = await self.service.begin(op)
        self.at(180)
        await self.service.check(await self.repo.get(op.id))
        after = await self.service.begin(other)
        # Then
        self.assertTrue(before.start)
        self.assertFalse(after.start)
        self.assertEqual(after.view.state, "expired")
        self.assertFalse(self.imports or await self.owners())

    # Тест-кейс: Доказанный срыв запуска
    # allureid: f0bd4930-e473-427e-85dc-5183b286d6bd
    async def test_b09_spawn(self):
        """Тест-кейс: Доказанный срыв запуска.

        Ожидается немедленное освобождение при срыве запуска.
        """
        # Given
        op = await self.preview()

        def refuse(coroutine, *, name):
            coroutine.close()
            raise RuntimeError("stopping")

        self.resources.spawn = refuse
        # When
        response = await self.post(op)
        stored = await self.repo.get(op.id)
        # Then
        self.assertEqual(response.json()["state"], "failed")
        self.assertEqual((stored.state, stored.issue), ("failed", "interrupted"))
        self.assertFalse(self.imports or await self.owners())

    # Тест-кейс: Авария между claim и spawn
    # allureid: 9fbc7005-8750-4a23-bfd0-56623d56db67
    async def test_b10_orphan(self):
        """Тест-кейс: Авария между claim и spawn.

        Ожидается сохранение исключительности до срока плана и отказ после.
        """
        # Given
        op = await self.claimed()
        self.at(179)
        # When
        before = await self.new_service().check(op)
        self.at(180)
        after = await self.new_service().check(op)
        await self.service.execute(op.id)
        # Then
        self.assertEqual(before.state, "checking")
        self.assertEqual((after.state, after.issue), ("failed", "interrupted"))
        self.assertFalse(self.imports or await self.owners())

    # Тест-кейс: Отмена после отправки
    # allureid: b48cd11d-c90f-4e26-aa2f-430c1f3b24ed
    async def test_b11_cancel(self):
        """Тест-кейс: Отмена после отправки.

        Ожидается защита после отмены и закрытие без повтора.
        """
        # Given
        op = await self.claimed()
        entered = asyncio.Event()

        async def hang():
            entered.set()
            await asyncio.Event().wait()

        self.on_write = hang
        # When
        task = asyncio.create_task(self.service.execute(op.id))
        await asyncio.wait_for(entered.wait(), 5)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        # Then
        self.assertEqual(await self.owners(), {str(op.id)})
        self.assertEqual((await self.repo.get(op.id)).state, "uncertain")
        await self.check_closed(op, 1)

    # Тест-кейс: Исключение до отправки
    # allureid: 1fbe6df4-071e-479a-bd73-699b5e930544
    async def test_b12_read_error(self):
        """Тест-кейс: Исключение до отправки.

        Ожидается отказ без записи и освобождение.
        """
        # Given
        op = await self.claimed()
        self.on_read = AsyncMock(side_effect=RuntimeError("test"))
        # When
        await self.service.execute(op.id)
        # Then
        self.assertEqual((await self.repo.get(op.id)).state, "failed")
        self.assertFalse(self.imports or await self.owners())

    # Тест-кейс: Исчерпан бюджет второго шага
    # allureid: a4cc867c-93d1-4482-bc7f-0883f597eff6
    async def test_b13_no_second_step(self):
        """Тест-кейс: Исчерпан бюджет второго шага.

        Ожидается только подтверждённый минимум.
        """
        # Given
        reads = 0

        async def jump(store):
            nonlocal reads
            if self.imports:
                reads += 1
                if reads == 2:
                    self.at(900)

        self.on_read = jump
        # When
        op = await self.run_plan(new_min_price=550)
        # Then
        self.assertEqual(op.state, "partial")
        self.assertIsNotNone(op.minimum_verified_at)
        self.assertIsNone(op.price_sent_at)
        self.assertEqual(len(self.imports), 1)
        self.assertFalse(await self.owners())

    # Тест-кейс: Подтверждение перед задержкой локального обновления
    # allureid: 847a9e5f-565e-4024-aecc-8c0434035333
    async def test_b14_busy_cache(self):
        """Тест-кейс: Подтверждение перед задержкой локального обновления.

        Ожидается ограниченное ожидание без потери успеха.
        """

        # Given
        async def near_deadline():
            self.at(899.9)

        self.on_write = near_deadline
        # When
        async with hold(OZON_PRICES.lock_prefix + STORE, self.db):
            op = await asyncio.wait_for(self.run_plan(), 3)
        # Then
        self.assertEqual(op.state, "succeeded")
        self.assertEqual(len(self.imports), 1)
        self.assertFalse(await self.owners())

    # Тест-кейс: Ошибка после доказанного успеха
    # allureid: ff3e9c7d-b135-4668-a7a0-0a706ed80fe6
    async def test_b15_refresh_error(self):
        """Тест-кейс: Ошибка после доказанного успеха.

        Ожидается сохранение результата при ошибке публикации.
        """
        # Given
        self.resources.prices.save.side_effect = RuntimeError("refresh")
        # When
        op = await self.run_plan()
        # Then
        self.assertEqual(op.state, "succeeded")
        self.assertEqual(op.observed.prices.price.price, 1100)
        self.assertFalse(await self.owners())

    # Тест-кейс: Последние секунды сверки
    # allureid: 590b5836-2292-4c13-b1b1-a91452a35cc8
    async def test_b16_bounded_read(self):
        """Тест-кейс: Последние секунды сверки.

        Ожидается отмена зависшего чтения без повторов.
        """
        # Given
        op = await self.claimed()

        async def hang(store):
            if self.imports:
                try:
                    await asyncio.Event().wait()
                finally:
                    self.at(900)

        async def last_second():
            self.at(899)

        self.on_write = last_second
        self.on_read = hang
        self.calls.clear()
        # When
        await asyncio.wait_for(self.service.execute(op.id), 5)
        self.at(904)
        result = await self.service.check(op)
        # Then
        self.assertEqual(result.state, "closed_unconfirmed")
        writes = [p for _, p in self.calls]
        self.assertEqual(writes[writes.index(OZON_PRICE_CHANGES.update_path) + 1 :], [OzonPriceSource.SELLER])
        self.assertEqual(len(self.imports), 1)
        self.assertFalse(await self.owners())

    # Тест-кейс: Запоздалый старт до записи
    # allureid: d4425906-c93f-45bf-8ba2-400752b7812b
    async def test_b17_late_start(self):
        """Тест-кейс: Запоздалый старт до записи.

        Ожидается отсутствие импорта, освобождение просроченного checking.
        """
        # Given
        op = await self.preview()
        self.at(179)
        await self.service.begin(op)
        # When
        async with self.service.lock(ARTICLE):
            task = asyncio.create_task(self.service.execute(op.id))
            await asyncio.sleep(0.02)
            self.at(180)
        await asyncio.wait_for(task, 2)
        view = await self.service.check(op)
        # Then
        self.assertEqual((view.state, view.issue), ("failed", "interrupted"))
        self.assertFalse(self.imports or await self.owners())

    # Тест-кейс: Сбой после фиксации sending
    # allureid: eed98563-3c59-4e5a-bbf2-d7a464c8320f
    async def test_b18_sending(self):
        """Тест-кейс: Сбой после фиксации sending.

        Ожидается только чтение после остановки в sending.
        """
        # Given
        op = await self.sent(state=State.SENDING)
        self.at(100)
        # When
        view = await self.new_service().check(op)
        await self.service.execute(op.id)
        early = await self.post(op)
        self.at(900)
        self.offline()
        repeat = await self.post(op)
        # Then
        self.assertEqual(view.state, "uncertain")
        self.assertEqual(early.json()["state"], "uncertain")
        self.assertEqual(repeat.json()["state"], "closed_unconfirmed")
        self.assertFalse(self.spawned or self.calls or self.imports)
        await self.check_closed(op)

    # Тест-кейс: Цена без изменения минимума
    # allureid: a6a2dfe1-b1b4-4814-8efe-0197445c9902
    async def test_v01_round(self):
        """Тест-кейс: Цена без изменения минимума.

        Ожидается округление половины вверх, одна запись.
        """
        # Given
        target = Decimal("1100.50")
        # When
        op = await self.run_plan(target_price=target)
        # Then
        self.assertEqual((op.plan.price, op.state), (1101, "succeeded"))
        self.assertEqual([Decimal(r["price"]) for _, r in self.imports], [1101])

    # Тест-кейс: Точное старое значение
    # allureid: 97ec2d54-34d0-485f-b200-e61ab4cb12cd
    async def test_v02_exact(self):
        """Тест-кейс: Точное старое значение.

        Ожидается подтверждение по свежей цене без записи.
        """
        # Given
        op = await self.sent()
        op = await self.replace(op, plan=op.plan.model_copy(update={"price": Decimal("1100.25")}))
        self.amounts["price"] = "1100"
        self.amounts["price"] = "1100.25"
        # When
        view = await self.service.check(op)
        # Then
        self.assertEqual(view.state, "succeeded")
        self.assertFalse(self.imports or await self.owners())

    # Тест-кейс: Допустимое округление старой суммы
    # allureid: d4905787-9fd0-4473-9252-85cec288134c
    async def test_v03_rounded(self):
        """Тест-кейс: Допустимое округление старой суммы.

        Ожидается подтверждение по свежей цене без записи.
        """
        # Given
        op = await self.sent()
        receipt = OzonPriceChangeReceipt.model_validate(
            dict(result=[dict(product_id=77, offer_id=ARTICLE, updated=True, errors=[])])
        )
        op = await self.replace(op, receipt=receipt)
        op = await self.replace(op, plan=op.plan.model_copy(update={"price": Decimal("1100.25")}))
        self.amounts["price"] = "1100"
        self.amounts["price"] = "1100"
        # When
        view = await self.service.check(op)
        # Then
        self.assertEqual(view.state, "succeeded")
        self.assertFalse(self.imports or await self.owners())

    # Тест-кейс: Нет доказательства округления
    # allureid: b602b6b6-0586-41ba-a705-6d1c1d5659a4
    async def test_v04_no_receipt(self):
        """Тест-кейс: Нет доказательства округления.

        Ожидается неопределённость до истечения срока без записи.
        """
        # Given
        op = await self.sent()
        op = await self.replace(op, plan=op.plan.model_copy(update={"price": Decimal("1100.25")}))
        self.amounts["price"] = "1100"
        self.amounts["price"] = "1100"
        # When
        view = await self.service.check(op)
        # Then
        self.assertEqual(view.state, "uncertain")
        self.assertEqual(await self.owners(), {str(op.id)})
        await self.check_closed(op)

    # Тест-кейс: Округление совпало с прежней ценой
    # allureid: d928d2af-9890-4b25-b285-6b3c9e7abd76
    async def test_v05_same(self):
        """Тест-кейс: Округление совпало с прежней ценой.

        Ожидается неопределённость до истечения срока без записи.
        """
        # Given
        op = await self.sent()
        receipt = OzonPriceChangeReceipt.model_validate(
            dict(result=[dict(product_id=77, offer_id=ARTICLE, updated=True, errors=[])])
        )
        op = await self.replace(op, receipt=receipt)
        op = await self.replace(op, plan=op.plan.model_copy(update={"price": Decimal("1000.25")}))
        self.amounts["price"] = "1100"
        self.amounts["price"] = "1000"
        # When
        view = await self.service.check(op)
        # Then
        self.assertEqual(view.state, "uncertain")
        self.assertEqual(await self.owners(), {str(op.id)})
        await self.check_closed(op)

    # Тест-кейс: Другая сумма
    # allureid: d98d5be0-2a86-47bd-800f-f2ae317da086
    async def test_v06_wrong_price(self):
        """Тест-кейс: Другая сумма.

        Ожидается неопределённость до истечения срока без записи.
        """
        # Given
        op = await self.sent()
        receipt = OzonPriceChangeReceipt.model_validate(
            dict(result=[dict(product_id=77, offer_id=ARTICLE, updated=True, errors=[])])
        )
        op = await self.replace(op, receipt=receipt)
        self.amounts["price"] = "1100"
        self.amounts.update(price="1101", marketing_seller_price="1100")
        # When
        view = await self.service.check(op)
        # Then
        self.assertEqual(view.state, "uncertain")
        self.assertEqual(await self.owners(), {str(op.id)})
        await self.check_closed(op)

    # Тест-кейс: Чужой offer_id
    # allureid: b5cd7598-6181-4b50-988b-3e0a4c2bee98
    async def test_v07_offer(self):
        """Тест-кейс: Чужой offer_id.

        Ожидается неопределённость до истечения срока без записи.
        """
        # Given
        op = await self.sent()
        self.amounts["price"] = "1100"
        self.article = "other"
        # When
        view = await self.service.check(op)
        # Then
        self.assertEqual(view.state, "uncertain")
        self.assertEqual(await self.owners(), {str(op.id)})
        await self.check_closed(op)

    # Тест-кейс: Чужой product_id
    # allureid: c0ef237e-853f-4a50-a9b3-de72184914a3
    async def test_v08_identity(self):
        """Тест-кейс: Чужой product_id.

        Ожидается неопределённость до истечения срока без записи.
        """
        # Given
        op = await self.sent()
        self.amounts["price"] = "1100"
        self.product = 78
        # When
        view = await self.service.check(op)
        # Then
        self.assertEqual(view.state, "uncertain")
        self.assertEqual(await self.owners(), {str(op.id)})
        await self.check_closed(op)

    # Тест-кейс: Чужой кабинет
    # allureid: 6332f7a9-5da5-4e9f-b868-2a1528995cfc
    async def test_v09_account(self):
        """Тест-кейс: Чужой кабинет.

        Ожидается неопределённость до истечения срока без записи.
        """
        # Given
        op = await self.sent()
        self.amounts["price"] = "1100"

        async def by_store(store):
            self.amounts["price"] = "1100" if store == "GOGOL" else "1000"

        self.on_read = by_store
        self.calls.clear()
        # When
        view = await self.service.check(op)
        # Then
        self.assertEqual(view.state, "uncertain")
        self.assertEqual(await self.owners(), {str(op.id)})
        self.assertEqual({s for s, _ in self.calls}, {STORE})
        await self.check_closed(op)

    # Тест-кейс: Другая валюта
    # allureid: 0257c498-4f06-4c78-adcd-e83162f8b8e6
    async def test_v10_currency(self):
        """Тест-кейс: Другая валюта.

        Ожидается неопределённость до истечения срока без записи.
        """
        # Given
        op = await self.sent()
        self.amounts["price"] = "1100"
        self.amounts["currency_code"] = "KZT"
        # When
        view = await self.service.check(op)
        # Then
        self.assertEqual(view.state, "uncertain")
        self.assertEqual(await self.owners(), {str(op.id)})
        await self.check_closed(op)

    # Тест-кейс: Другой минимум на втором шаге
    # allureid: 9c188417-8f3f-4814-9dd3-b826ff2fdfb5
    async def test_v11_minimum(self):
        """Тест-кейс: Другой минимум на втором шаге.

        Ожидается неопределённость до истечения срока без записи.
        """
        # Given
        op = await self.sent(both=True, minimum_verified_at=T, price_sent_at=T)
        self.amounts["price"] = "1100"
        self.amounts["min_price"] = "530"
        # When
        view = await self.service.check(op)
        # Then
        self.assertEqual(view.state, "uncertain")
        self.assertEqual(await self.owners(), {str(op.id)})
        self.assertEqual(view.minimum_verified_at, T)
        await self.check_closed(op)

    # Тест-кейс: Неполное чтение
    # allureid: df2e1480-d82c-4390-ae3a-932a5109def0
    async def test_v12_missing(self):
        """Тест-кейс: Неполное чтение.

        Ожидается неопределённость до истечения срока без записи.
        """
        # Given
        op = await self.sent()
        self.amounts["price"] = "1100"
        self.empty = True
        # When
        view = await self.service.check(op)
        # Then
        self.assertEqual(view.state, "uncertain")
        self.assertEqual(await self.owners(), {str(op.id)})
        await self.check_closed(op)

    # Тест-кейс: Неверный владелец квитанции
    # allureid: 83e9598c-4724-4c67-adc0-1125b5ac18d1
    async def test_v17_wrong_receipt(self):
        """Тест-кейс: Неверный владелец квитанции.

        Ожидается неопределённость до истечения срока без записи.
        """
        # Given
        op = await self.sent()
        receipt = OzonPriceChangeReceipt.model_validate(
            dict(result=[dict(product_id=77, offer_id="other", updated=True, errors=[])])
        )
        op = await self.replace(op, receipt=receipt)
        op = await self.replace(op, plan=op.plan.model_copy(update={"price": Decimal("1100.25")}))
        self.amounts["price"] = "1100"
        self.amounts["price"] = "1100"
        # When
        view = await self.service.check(op)
        # Then
        self.assertEqual(view.state, "uncertain")
        self.assertEqual(await self.owners(), {str(op.id)})
        await self.check_closed(op)

    # Тест-кейс: Таймаут импорта
    # allureid: 251c9b79-a620-4110-9291-83dec81b7d6c
    async def test_v13_lost(self):
        """Тест-кейс: Таймаут импорта.

        Ожидается подтверждение только чтением после таймаута.
        """
        # Given
        self.replies = ["timeout"]
        # When
        op = await self.run_plan()
        self.amounts["price"] = "1100"
        view = await self.service.check(op)
        # Then
        self.assertEqual((op.state, view.state), ("uncertain", "succeeded"))
        self.assertEqual(len(self.imports), 1)

    # Тест-кейс: Ограничение при записи
    # allureid: 887ac6cf-7b0d-4f02-a45e-6eb79e16bcca
    async def test_v14_quota(self):
        """Тест-кейс: Ограничение при записи.

        Ожидается отказ и пауза метода без повтора.
        """
        # Given
        self.replies = [429]
        repo = OzonLimitsRepository(self.db, clock=lambda: self.now)

        async def advance(seconds):
            self.now += timedelta(seconds=seconds)

        limits = OzonLimitsService(repo, clock=lambda: self.now, sleep=advance)
        self.http.limits = limits
        # When
        op = await self.run_plan()
        scopes = limits.seller_scopes(
            OZON_API.base_url + OZON_PRICE_CHANGES.update_path, {"Client-Id": STORE}
        )
        delay = await repo.reserve_rate(scopes, self.now)
        # Then
        self.assertEqual((op.state, op.issue), ("rejected", "rate_limit"))
        self.assertGreaterEqual(delay, 120)
        self.assertEqual(len(self.imports), 1)
        self.assertFalse(await self.owners())

    # Тест-кейс: Сбой площадки при записи
    # allureid: a2449445-8620-4633-9426-e62e2e0fb97f
    async def test_v15_server_error(self):
        """Тест-кейс: Сбой площадки при записи.

        Ожидается неопределённость при 503, одна запись.
        """
        # Given
        self.replies = [503]
        # When
        op = await self.run_plan()
        # Then
        self.assertEqual(op.state, "uncertain")
        await self.check_closed(op, 1)

    # Тест-кейс: Противоречивая квитанция
    # allureid: 5b1a8fea-63b3-4809-805f-c2cad037de06
    async def test_v16_double(self):
        """Тест-кейс: Противоречивая квитанция.

        Ожидается неопределённость при неоднозначной квитанции.
        """
        # Given
        self.replies = ["double"]
        self.apply = False
        # When
        op = await self.run_plan()
        # Then
        self.assertEqual(op.state, "uncertain")
        await self.check_closed(op, 1)

    # Тест-кейс: Явный отказ площадки
    # allureid: 600578b4-74f0-4242-be08-162808c9eeca
    async def test_v18_rejected(self):
        """Тест-кейс: Явный отказ площадки.

        Ожидается сохранение ошибки без повтора.
        """
        # Given
        self.replies = ["reject"]
        # When
        op = await self.run_plan()
        # Then
        self.assertEqual(op.state, "rejected")
        self.assertEqual(op.receipt.result[0].errors[0].code, "denied")
        self.assertEqual(len(self.imports), 1)
        self.assertFalse(await self.owners())

    # Тест-кейс: Только минимум
    # allureid: 8bf61d5b-f700-408a-8068-8b133dcfa04d
    async def test_v19_minimum_only(self):
        """Тест-кейс: Только минимум.

        Ожидается единственная запись с сохранением цен.
        """
        # Given
        self.amounts["price"] = "1000.27"
        # When
        op = await self.run_plan(minimum_only=True, new_min_price=550)
        # Then
        self.assertEqual(op.state, "succeeded")
        self.assertEqual(op.minimum_verified_at, T)
        self.assertIsNone(op.price_sent_at)
        self.assertEqual([(r["price"], r["old_price"]) for _, r in self.imports], [("1000.27", "1500")])

    # Тест-кейс: Цена изменилась при проверке минимума
    # allureid: 394bf6fa-ad8e-4344-9091-aeb8da0edc39
    async def test_v20_price_drift(self):
        """Тест-кейс: Цена изменилась при проверке минимума.

        Ожидается частичный результат без второго шага.
        """

        # Given
        async def drift(store):
            if self.imports:
                self.amounts["price"] = "1200"

        self.on_read = drift
        # When
        op = await self.run_plan(new_min_price=550)
        # Then
        self.assertEqual(op.state, "partial")
        self.assertEqual(op.minimum_verified_at, T)
        self.assertEqual(len(self.imports), 1)
        self.assertFalse(await self.owners())

    # Тест-кейс: Изменилась зачёркнутая цена
    # allureid: 9ca8bde8-ad61-4547-afe6-f0fba8bbf4d0
    async def test_v21_old_price_drift(self):
        """Тест-кейс: Изменилась зачёркнутая цена.

        Ожидается частичный результат без второго шага.
        """

        # Given
        async def drift(store):
            if self.imports:
                self.amounts["old_price"] = "1200"

        self.on_read = drift
        # When
        op = await self.run_plan(new_min_price=550)
        # Then
        self.assertEqual(op.state, "partial")
        self.assertEqual(op.minimum_verified_at, T)
        self.assertEqual(len(self.imports), 1)
        self.assertFalse(await self.owners())

    # Тест-кейс: Ожидание минимума
    # allureid: c8deba71-4b38-4d8f-81cc-7e466b0e7a39
    async def test_v22_not_applied(self):
        """Тест-кейс: Ожидание минимума.

        Ожидается запрет второго шага при несовпадении минимума.
        """
        # Given
        self.apply = False
        # When
        op = await self.run_plan(new_min_price=550)
        # Then
        self.assertEqual(op.state, "uncertain")
        self.assertIsNone(op.minimum_verified_at)
        await self.check_closed(op, 1)

    # Тест-кейс: Два подтверждённых шага
    # allureid: 58df8c71-1cf0-4df7-bf9f-4e73545b62e0
    async def test_p01_two(self):
        """Тест-кейс: Два подтверждённых шага.

        Ожидается два импорта с последовательной проверкой.
        """
        # Given
        minimum = 550
        # When
        op = await self.run_plan(new_min_price=minimum)
        # Then
        self.assertEqual(op.state, "succeeded")
        self.assertTrue(op.minimum_receipt and op.receipt)
        self.assertEqual((op.sent_at, op.price_sent_at), (T, T))
        self.assertEqual(
            [(int(r["min_price"]), int(r["price"])) for _, r in self.imports], [(550, 1000), (550, 1100)]
        )

    # Тест-кейс: Перезапуск между шагами
    # allureid: dd5a93bc-40a1-49cb-8a97-21db7300a86f
    async def test_p02_between(self):
        """Тест-кейс: Перезапуск между шагами.

        Ожидается частичное завершение без сети.
        """
        # Given
        op = await self.sent(both=True, state=State.VERIFYING, minimum_verified_at=T)
        self.offline()
        # When
        view = await self.new_service().check(op)
        # Then
        self.assertEqual(view.state, "partial")
        self.assertEqual(view.minimum_verified_at, T)
        self.assertFalse(self.calls or await self.owners())

    # Тест-кейс: Неизвестный результат второго импорта
    # allureid: 115d7b38-731e-4dbf-90db-f547f1d34c08
    async def test_p03_second_timeout(self):
        """Тест-кейс: Неизвестный результат второго импорта.

        Ожидается общий срок по первому импорту.
        """
        # Given
        self.replies = ["ok", "timeout"]

        async def step(store):
            if self.imports:
                self.at(120)

        self.on_read = step
        # When
        op = await self.run_plan(new_min_price=550)
        self.on_read = None
        self.at(899)
        before = await self.new_service().check(op)
        # Then
        self.assertEqual(before.state, "uncertain")
        self.assertEqual((before.sent_at, before.price_sent_at), (T, T + timedelta(seconds=120)))
        self.assertEqual(await self.owners(), {str(op.id)})
        view = await self.check_closed(op, 2)
        self.assertEqual(view.minimum_verified_at, before.minimum_verified_at)

    # Тест-кейс: Отказ по второму шагу
    # allureid: 454e6b20-4674-4b29-9e5c-7c3aed29bba5
    async def test_p04_partial_refusal(self):
        """Тест-кейс: Отказ по второму шагу.

        Ожидается подтверждённый минимум и ошибка цены.
        """
        # Given
        self.replies = ["ok", "reject"]
        # When
        op = await self.run_plan(new_min_price=550)
        again = await self.service.begin(op)
        # Then
        self.assertEqual(op.state, "partial")
        self.assertTrue(op.minimum_verified_at and op.receipt.result[0].errors)
        self.assertFalse(again.start or await self.owners())
        self.assertEqual(len(self.imports), 2)

    # Тест-кейс: Новые условия между шагами
    # allureid: efc4559c-bf86-40ec-934c-00ad5ca13fa7
    async def test_p05_freeze(self):
        """Тест-кейс: Новые условия между шагами.

        Ожидается остановка после минимума при заморозке.
        """

        # Given
        async def freeze():
            self.frozen = True

        self.on_write = freeze
        # When
        op = await self.run_plan(target_field="seller_price", target_price=990, new_min_price=600)
        self.frozen = False
        repeat = await self.service.begin(op)
        # Then
        self.assertEqual((op.state, op.issue), ("partial", "frozen"))
        self.assertEqual((op.plan.price, op.plan.min_price), (1100, 600))
        self.assertIsNotNone(op.minimum_verified_at)
        self.assertFalse(repeat.start or await self.owners())
        self.assertEqual(len(self.imports), 1)

    # Тест-кейс: Десятая попытка
    # allureid: bcfb6258-4ca5-4794-90fe-acc3ad1090fb
    async def test_p06_quota_8(self):
        """Тест-кейс: Десятая попытка.

        Ожидается десять попыток за час.
        """
        # Given
        await self.seed_attempts(8)
        # When
        op = await self.run_plan(new_min_price=550)
        # Then
        self.assertEqual(op.state, "succeeded")
        self.assertEqual(len(self.imports), 2)
        self.assertEqual(await self.repo.attempts(STORE, ARTICLE, T - timedelta(hours=1)), 10)

    # Тест-кейс: Выход за лимит двухшаговым планом
    # allureid: 53701d5d-5b33-4889-af8b-de2ab07f095c
    async def test_p07_quota_9(self):
        """Тест-кейс: Выход за лимит двухшаговым планом.

        Ожидается блокировка до отправки.
        """
        # Given
        await self.seed_attempts(9)
        # When
        op = await self.run_plan(new_min_price=550)
        # Then
        self.assertEqual((op.state, op.issue), ("blocked", "rate_limit"))
        self.assertFalse(self.imports or await self.owners())

    # Тест-кейс: Одиннадцатая попытка
    # allureid: d5c0d013-96ad-4a7f-af39-3f1c2b248d45
    async def test_p08_quota_10(self):
        """Тест-кейс: Одиннадцатая попытка.

        Ожидается блокировка до отправки.
        """
        # Given
        await self.seed_attempts(10)
        # When
        op = await self.run_plan()
        # Then
        self.assertEqual((op.state, op.issue), ("blocked", "rate_limit"))
        self.assertFalse(self.imports or await self.owners())
        self.at(3500)
        self.assertFalse((await self.service.begin(op)).start)
        fresh = await self.run_plan()
        self.assertEqual(fresh.state, "succeeded")
        self.assertEqual(len(self.imports), 1)

    # Тест-кейс: Конкурирующий подготовленный план
    # allureid: 837dc75f-166b-4dce-acce-88cb253bc552
    async def test_p09_obsolete(self):
        """Тест-кейс: Конкурирующий подготовленный план.

        Ожидается инвалидация подготовленного ранее плана.
        """
        # Given
        self.at(840)
        old = await self.preview()
        self.at(0)
        op = await self.sent(user_id=2)
        # When
        self.at(900)
        await self.service.check(op)
        result = await self.service.begin(old)
        # Then
        self.assertFalse(result.start)
        self.assertEqual(result.view.state, "changed")
        self.assertFalse(self.imports or await self.owners())

    # Тест-кейс: Новая операция после закрытия
    # allureid: b2f0f660-62dc-4113-a468-979f4f45041a
    async def test_p10_fresh(self):
        """Тест-кейс: Новая операция после закрытия.

        Ожидается свежий план и отдельное согласие.
        """
        # Given
        op = await self.sent()
        self.at(900)
        await self.service.check(op)
        self.amounts.update(price="1100", marketing_seller_price="1100", min_price="620", old_price="1700")
        self.action_id = 31
        self.at(901)
        self.assertEqual((await self.service.check(op)).state, "closed_unconfirmed")
        # When
        fresh = await self.preview(target_field="seller_price", target_price=1150)
        self.assertFalse(self.imports)
        start = await self.service.begin(fresh)
        await self.service.execute(fresh.id)
        # Then
        self.assertNotEqual(fresh.id, op.id)
        self.assertEqual((fresh.plan.previous_price, fresh.plan.previous_min_price), (1100, 620))
        self.assertEqual((fresh.plan.old_price, fresh.plan.currency), (1700, "RUB"))
        self.assertEqual([x.action_id for x in fresh.plan.impacts], [31])
        self.assertEqual((await self.repo.get(fresh.id)).state, "succeeded")
        self.assertEqual((await self.repo.get(op.id)).state, "closed_unconfirmed")
        self.assertEqual(fresh.evidence.promotions.checked_at, self.now)
        self.assertTrue(start.start)
        self.assertEqual([Decimal(item["price"]) for _, item in self.imports], [1150])
        self.assertFalse(await self.owners())

    # Тест-кейс: Архив после предпросмотра
    # allureid: b42e2998-f840-483c-a8d1-020e5cd781c2
    async def test_p11_archive(self):
        """Тест-кейс: Архив после предпросмотра.

        Ожидается запрет отправки архивного товара.
        """
        # Given
        op = await self.claimed()
        self.archived = True
        # When
        await self.service.execute(op.id)
        # Then
        self.assertEqual((await self.repo.get(op.id)).issue, "quarantined")
        self.assertFalse(self.imports or await self.owners())

    # Тест-кейс: Карантин товара
    # allureid: efc44a5d-4138-44c4-9f02-8ac492f7150c
    async def test_p12_quarantine(self):
        """Тест-кейс: Карантин товара.

        Ожидается блокировка товара на карантине.
        """
        # Given
        self.quarantine = True
        # When
        op = await self.preview(target_field="seller_price", target_price=990)
        # Then
        self.assertEqual((op.state, op.issue), ("blocked", "quarantined"))
        self.assertFalse(self.imports or await self.owners())

    # Тест-кейс: Изменение валюты
    # allureid: 343448d2-1668-41b4-b7b6-af345c683b30
    async def test_p13_changed_currency(self):
        """Тест-кейс: Изменение валюты.

        Ожидается отказ при смене валюты.
        """
        # Given
        op = await self.claimed()
        self.amounts["currency_code"] = "KZT"
        # When
        await self.service.execute(op.id)
        # Then
        self.assertEqual((await self.repo.get(op.id)).state, "changed")
        self.assertFalse(self.imports or await self.owners())

    # Тест-кейс: Неполная проверка акций
    # allureid: 148b422a-aa29-4032-b6a4-33a7b3ff2f19
    async def test_p14_incomplete(self):
        """Тест-кейс: Неполная проверка акций.

        Ожидается недоступность подтверждения.
        """
        # Given
        self.incomplete = True
        # When
        op = await self.preview(target_field="seller_price", target_price=990)
        # Then
        self.assertEqual((op.state, op.issue), ("blocked", "incomplete"))
        self.assertFalse(self.imports or await self.owners())

    # Тест-кейс: Позднее доказательство только минимума
    # allureid: 332685d2-48f5-4d4f-812a-7587114e08ef
    async def test_p15_late_minimum(self):
        """Тест-кейс: Позднее доказательство только минимума.

        Ожидается частичный результат после ручной проверки.
        """
        # Given
        self.apply = False
        op = await self.run_plan(new_min_price=550)
        self.amounts["min_price"] = "550"
        # When
        view = await self.service.check(op)
        # Then
        self.assertEqual(view.state, "partial")
        self.assertIsNotNone(view.minimum_verified_at)
        self.assertEqual(len(self.imports), 1)
        self.assertFalse(await self.owners())

    # Тест-кейс: Восстановление одношагового минимума
    # allureid: f10d3383-aaa8-40f7-bcad-4de8644ae872
    async def test_p16_minimum_recovery(self):
        """Тест-кейс: Восстановление одношагового минимума.

        Ожидается подтверждение одного минимума только чтением.
        """
        # Given
        op = await self.sent(minimum=True)
        self.amounts["min_price"] = "550"
        # When
        view = await self.new_service().check(op)
        # Then
        self.assertEqual(view.state, "succeeded")
        self.assertIsNotNone(view.minimum_verified_at)
        self.assertFalse(self.imports or await self.owners())

    # Тест-кейс: Ориентир продавца с акцией
    # allureid: c9d94326-9a43-48e5-8c1c-91163a6f0efb
    async def test_p17_seller_price(self):
        """Тест-кейс: Ориентир продавца с акцией.

        Ожидается отправка базовой цены 1100.
        """
        # Given
        target = Decimal("990")
        # When
        op = await self.run_plan(target_field="seller_price", target_price=target)
        # Then
        self.assertEqual((op.plan.price, op.state), (1100, "succeeded"))
        self.assertEqual([Decimal(r["price"]) for _, r in self.imports], [1100])

    # Тест-кейс: Ориентир с СПП
    # allureid: 6711672b-6ca8-4fae-90da-29dd9b2d8773
    async def test_p18_black_price(self):
        """Тест-кейс: Ориентир с СПП.

        Ожидается отправка базовой цены 1100.
        """
        # Given
        target = Decimal("891")
        # When
        op = await self.run_plan(target_field="black_price", target_price=target)
        # Then
        self.assertEqual((op.plan.price, op.state), (1100, "succeeded"))
        self.assertEqual([Decimal(r["price"]) for _, r in self.imports], [1100])

    # Тест-кейс: Ориентир с кошельком
    # allureid: 32efbc55-6106-439f-86fe-072031fa5431
    async def test_p19_green_price(self):
        """Тест-кейс: Ориентир с кошельком.

        Ожидается отправка базовой цены 1100.
        """
        # Given
        target = Decimal("801.90")
        # When
        op = await self.run_plan(target_field="green_price", target_price=target)
        # Then
        self.assertEqual((op.plan.price, op.state), (1100, "succeeded"))
        self.assertEqual([Decimal(r["price"]) for _, r in self.imports], [1100])
