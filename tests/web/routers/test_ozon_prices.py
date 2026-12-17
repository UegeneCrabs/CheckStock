from datetime import datetime, timedelta
from uuid import uuid4

from app.core.constants import OzonPriceChangeState as State
from tests.application.ozon_price_scenario import API, STORE, PriceScenario, T


class PriceRoutes(PriceScenario):
    # Тест-кейс: Личная история при чужом резерве
    # allureid: 299ccc1d-7bf5-470a-ba18-74b58d63f173
    async def test_h01_private_history(self):
        """Тест-кейс: Личная история при чужом резерве.

        Ожидается только свой план и флаг занятости.
        """
        # Given
        own = await self.preview()
        other = await self.sent(user_id=2, user_name="Private")
        # When
        resp = await self.history()
        # Then
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["price_change_in_progress"])
        self.assertEqual([x["id"] for x in data["items"]], [str(own.id)])
        self.assertIsNone(data["items"][0]["verification_deadline_at"])
        self.assertNotIn(str(other.id), resp.text)
        self.assertNotIn("Private", resp.text)

    # Тест-кейс: Лимит, порядок и срок истории
    # allureid: 60f77370-6979-4b7c-bc75-cc89be3c1879
    async def test_h02_priority(self):
        """Тест-кейс: Лимит, порядок и срок истории.

        Ожидается десять строк с активной в начале и сроком в UTC.
        """
        # Given
        closed = await self.sent()
        self.at(900)
        await self.service.check(closed)
        self.at(901)
        active = await self.sent(sent_at=self.now, price_sent_at=self.now)
        for i in range(12):
            self.at(910 + i)
            await self.repo.create(
                closed.model_copy(
                    update={
                        "id": uuid4(),
                        "created_at": self.now,
                        "state": State.PREPARED,
                        "sent_at": None,
                        "price_sent_at": None,
                    }
                )
            )
        # When
        items = (await self.history()).json()["items"]
        # Then
        self.assertEqual(len(items), 10)
        self.assertEqual(items[0]["id"], str(active.id))
        self.assertEqual(
            datetime.fromisoformat(items[0]["verification_deadline_at"]), T + timedelta(seconds=1801)
        )
        self.assertNotIn(str(closed.id), str(items))

    # Тест-кейс: GET при просрочке
    # allureid: 80e38b1e-bf42-41df-b7a5-c8e77a033107
    async def test_h03_read_only(self):
        """Тест-кейс: GET при просрочке.

        Ожидается неизменный резерв при повторном GET.
        """
        # Given
        op = await self.sent()
        self.at(950)
        self.offline()
        # When
        data = (await self.history()).json()
        again = (await self.history()).json()
        # Then
        self.assertEqual(data, again)
        self.assertTrue(data["price_change_in_progress"])
        self.assertEqual(await self.repo.get(op.id), op)
        self.assertEqual(await self.owners(), {str(op.id)})
        self.assertFalse(self.calls)

    # Тест-кейс: Проверка через preview без worker
    # allureid: 7c7f32a0-bf3a-4a96-9dfe-12a29f20eff5
    async def test_h04_local_preview(self):
        """Тест-кейс: Проверка через preview без worker.

        Ожидается конфликт до срока и новый план на границе.
        """
        # Given
        op = await self.sent(user_id=2)
        self.at(899)
        # When
        busy = await self.plan_post()
        self.at(900)
        fresh = await self.plan_post()
        # Then
        self.assertEqual((busy.status_code, busy.json()["detail"]), (409, "ozon_price_change_in_progress"))
        self.assertNotIn(str(op.id), busy.text + fresh.text)
        self.assertEqual(fresh.json()["state"], "prepared")
        self.assertEqual((await self.repo.get(op.id)).state, "closed_unconfirmed")
        self.assertFalse(self.imports)

    # Тест-кейс: Проверка через confirm без worker
    # allureid: 85b8ded1-630e-47ed-9883-c8979b049955
    async def test_h05_stale_confirmation(self):
        """Тест-кейс: Проверка через confirm без worker.

        Ожидается конфликт, затем отказ от старого подтверждения.
        """
        # Given
        self.at(840)
        old = await self.preview()
        self.at(0)
        op = await self.sent(user_id=2)
        self.at(899)
        # When
        busy = await self.post(old)
        self.at(900)
        result = await self.post(old)
        # Then
        self.assertEqual(busy.status_code, 409)
        self.assertEqual(result.json()["state"], "changed")
        self.assertEqual((await self.repo.get(op.id)).state, "closed_unconfirmed")
        self.assertFalse(self.spawned)
        self.assertFalse(await self.owners())

    # Тест-кейс: Проверка через check без worker
    # allureid: 1b2ab7ef-c082-4bab-b1ff-e26a9232bf26
    async def test_h06_no_credentials(self):
        """Тест-кейс: Проверка через check без worker.

        Ожидается повторное чтение закрытого итога без доступа к API.
        """
        # Given
        op = await self.sent()
        self.at(900)
        self.offline()
        # When
        responses = [await self.post(op, action) for action in ("check", "check", "confirm")]
        # Then
        for resp in responses:
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.json()["state"], "closed_unconfirmed")
        self.assertFalse(self.spawned or self.calls or await self.owners())

    # Тест-кейс: Изоляция чужого UUID
    # allureid: f38e131a-958a-4dbb-9bd7-6d1203d26d2e
    async def test_h07_foreign_uuid(self):
        """Тест-кейс: Изоляция чужого UUID.

        Ожидается 404 без раскрытия данных.
        """
        # Given
        op = await self.sent(user_id=2)
        # When
        responses = [await self.post(op, action) for action in ("check", "confirm")]
        # Then
        for resp in responses:
            self.assertEqual(resp.status_code, 404)
            self.assertNotIn(str(op.id), resp.text)
        self.assertEqual(await self.repo.get(op.id), op)

    # Тест-кейс: Недоступный магазин
    # allureid: 9a189b8d-3718-4234-95c3-ace566121234
    async def test_h08_store_access(self):
        """Тест-кейс: Недоступный магазин.

        Ожидается 403 на всех маршрутах.
        """
        # Given
        op = await self.preview()
        self.access.return_value = []
        # When
        responses = [
            await self.history(),
            await self.plan_post(),
            await self.post(op),
            await self.post(op, "check"),
        ]
        # Then
        self.assertEqual([r.status_code for r in responses], [403] * 4)
        self.assertFalse(self.spawned or await self.owners())

    # Тест-кейс: Сессия отсутствует
    # allureid: e51246e5-fbbf-4694-ad8b-da955ba91cd9
    async def test_h09_login(self):
        """Тест-кейс: Сессия отсутствует.

        Ожидается 401 без сессии.
        """
        # Given
        await self.preview()
        # When
        resp = await self.anonymous.get(API, params=dict(store=STORE, article="A-17"))
        # Then
        self.assertEqual(resp.status_code, 401)
        self.assertNotIn("items", resp.json())

    # Тест-кейс: Приостановка по остатку
    # allureid: 2b6f1ec2-fb8e-4245-a28a-9a35d5048c90
    async def test_h10_stock(self):
        """Тест-кейс: Приостановка по остатку.

        Ожидается отдельный 409 для новых записей и доступность старой проверки.
        """
        # Given
        plan = await self.preview()
        op = await self.sent()
        self.at(901)
        self.stock.return_value = "no_stock"
        # When
        responses = [await self.plan_post(), await self.post(plan)]
        history = await self.history()
        check = await self.post(op, "check")
        # Then
        for r in responses:
            self.assertEqual((r.status_code, r.json()["detail"]), (409, "ozon_product_no_stock"))
        self.assertEqual(history.status_code, 200)
        self.assertEqual(check.json()["state"], "closed_unconfirmed")
        self.assertFalse(self.spawned)

    # Тест-кейс: Нет явного согласия
    # allureid: e52eb213-fb34-454a-9c6b-fbecb0531e89
    async def test_h11_explicit_consent(self):
        """Тест-кейс: Нет явного согласия.

        Ожидается 422 до резервирования.
        """
        # Given
        op = await self.preview()
        # When
        resp = await self.post(op, json={"confirmed": False})
        # Then
        self.assertEqual(resp.status_code, 422)
        self.assertFalse(self.spawned or await self.owners())

    # Тест-кейс: Выключена предварительная экономика
    # allureid: c3907281-d983-4741-b4d3-28b08a5ea479
    async def test_h12_feature(self):
        """Тест-кейс: Выключена предварительная экономика.

        Ожидается 404 без создания плана.
        """
        # Given
        self.preview_settings.economics_preview_enabled = False
        # When
        resp = await self.plan_post()
        # Then
        self.assertEqual(resp.status_code, 404)
        self.assertFalse(self.calls)

    # Тест-кейс: Товар отсутствует
    # allureid: 245e16c6-2016-4be1-83ec-a87bd927ebed
    async def test_h13_unknown(self):
        """Тест-кейс: Товар отсутствует.

        Ожидается 404 без обращения к Ozon.
        """
        # Given
        self.stock.return_value = "not_found"
        # When
        resp = await self.plan_post()
        # Then
        self.assertEqual(resp.status_code, 404)
        self.assertFalse(self.calls)

    # Тест-кейс: Недопустимый формат ответа
    # allureid: 71094cf3-8cfb-4c88-b811-8193946d9a53
    async def test_h14_response_encoding(self):
        """Тест-кейс: Недопустимый формат ответа.

        Ожидается 406 с Vary без запуска.
        """
        # Given
        op = await self.preview()
        # When
        resp = await self.post(op, headers={"Accept-Encoding": "gzip;q=0, identity;q=0, *;q=0"})
        # Then
        self.assertEqual(resp.status_code, 406)
        self.assertIn("accept-encoding", resp.headers["vary"].lower())
        self.assertFalse(self.spawned or await self.owners())

    # Тест-кейс: Неверный запрос минимума
    # allureid: 39fbb581-c12e-413a-858e-89457746654a
    async def test_h15_missing_minimum(self):
        """Тест-кейс: Неверный запрос минимума.

        Ожидается ошибка валидации 422.
        """
        # Given
        body = self.body | dict(minimum_only=True)
        # When
        resp = await self.web.post(API + "/preview", json=body)
        # Then
        self.assertEqual(resp.status_code, 422)
        self.assertFalse(self.calls)
