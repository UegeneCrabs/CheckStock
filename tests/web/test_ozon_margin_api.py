import unittest
from datetime import timedelta
from io import BytesIO

from openpyxl import load_workbook

from tests.economics.ozon_margin_fixture import D, S, T
from tests.web.ozon_margin_api import USER, XLSX, E, P, Y, margin_api


def cpc(items):
    (value,) = (item for item in items if item["kind"] == "cpc")
    return value


def rows_by_article(rows):
    return {row["article"]: row for row in rows}


def workbook_rows(content):
    book = load_workbook(BytesIO(content), data_only=True)
    sheets = {}
    for sheet in book:
        header, *rows = sheet.values
        sheets[sheet.title] = [dict(zip(header, row, strict=True)) for row in rows]
    return sheets


class OzonMarginAPITests(unittest.IsolatedAsyncioTestCase):
    def payload(self, response):
        self.assertEqual(response.status_code, 200, response.text[:300])
        return response.json()

    def assert_projection(self, response, control):
        data = self.payload(response)
        original = self.payload(control)
        self.assertEqual(data.keys(), original.keys())
        self.assertEqual(len(data["products"]), 2)
        actual = rows_by_article(data["products"])
        baseline = rows_by_article(original["products"])
        for article, amount, unit, profit, roi in (
            ("A", 2952.88, 1515.71, 4547.12, 151.57),
            ("B", 0, 2726.44, 5452.88, 272.64),
        ):
            item = actual[article]
            self.assertEqual(item["store_slug"], S)
            self.assertEqual(item.keys(), baseline[article].keys())
            current, period = item["current_economics"], item["economics_7d"]
            self.assertEqual(current["margin"], unit)
            self.assertEqual(current["advertising_spend"], amount)
            self.assertEqual(float(current["day_profit"]), profit)
            self.assertEqual(current["period_to"], str(T))
            self.assertTrue(current["complete"] and current["daily_complete"])
            self.assertEqual(current["calculation"]["issues"], [])
            self.assertEqual(current["calculation"]["missing"], [])
            self.assertEqual(period["margin"], profit)
            self.assertEqual(period["roi"], roi)
            for key in ("margin_coverage", "roi_coverage"):
                coverage = period[key]
                self.assertEqual(coverage["days"], 1)
                self.assertTrue(coverage["complete"])
                self.assertEqual(coverage["missing_dates"], [])
            for field in ("current_economics", "economics_7d"):
                self.assertEqual(item[field], baseline[article][field])
        return data

    def assert_profit(self, row, profit=10000, roi=200):
        self.assertEqual(row["margin"], profit)
        self.assertTrue(row["margin_complete"])
        self.assertEqual(row["margin_missing_days"], [])
        self.assertAlmostEqual(row["roi"], roi)

    def assert_day(self, row, article):
        self.assertEqual(row["article"], article)
        (day,) = row["daily_calculations"]
        self.assertEqual(day["date"], str(D))
        self.assertTrue(day["available"] and day["complete"])
        self.assertEqual(day["missing"], [])
        self.assertEqual(day["issues"], [])
        if article == "A":
            self.assert_profit(row, 4547.12, 151.57)
            self.assertEqual(day["advertising_spend"], 2952.88)
            self.assertEqual(day["advertising_per_unit"], 984.29)
            self.assertEqual(day["net_profit"], 1515.71)
            self.assertEqual(day["day_profit"], 4547.12)
        else:
            self.assert_profit(row, 5452.88, 272.64)
            self.assertEqual(day["advertising_spend"], 0)
            self.assertEqual(day["day_profit"], 5452.88)

    # Тест-кейс: полная экономика за сегодня и закрытый день с рекламой без артикула.
    # allureid: df8b9da6-c7a0-4c27-8904-b708fb45adf0
    async def test_full_economics(self):
        """Тест-кейс: полная экономика за сегодня и закрытый день.
        Ожидается полная маржа обоих товаров и отдельный расход кабинета только за период.
        """
        # Given
        async with margin_api() as api:
            # When
            response = await api.get(E)
            api.unallocated = False
            control = await api.get(E)
        # Then
        data = self.assert_projection(response, control)
        (store,) = data["advertising_unallocated"]
        self.assertEqual(store["period"], {"start": str(D), "end": str(D)})
        self.assertEqual(float(cpc(store["unallocated"])["amount"]), 59.94)
        for product in data["products"]:
            period = product["economics_7d"]
            self.assertTrue(period["complete"])
            self.assertEqual(period["margin_coverage"]["partial_dates"], [])
            self.assertEqual(period["roi_coverage"]["partial_dates"], [])
            (day,) = period["daily"]
            self.assertEqual((day["day"], day["missing"], day["issues"]), (str(D), [], []))
            (spend,) = product["advertising"]["spend_summary"]["days"]
            self.assertEqual(set(spend), {"day", "amount", "breakdown", "complete", "stale"})
            self.assertFalse(spend["complete"])
            self.assertEqual(set(cpc(spend["breakdown"])), {"kind", "state", "amount", "stale", "raw_types"})

    # Тест-кейс: облегчённая проекция таблицы с рекламой без артикула.
    # allureid: 02a8b3bb-5ed4-4752-b2b1-2f68ece8ca04
    async def test_product_list(self):
        """Тест-кейс: облегчённый список за закрытый день.
        Ожидается полная маржа без ложной диагностики и расширения ответа.
        """
        # Given
        async with margin_api() as api:
            # When
            response = await api.get(E + "/products")
            api.unallocated = False
            control = await api.get(E + "/products")
        # Then
        data = self.assert_projection(response, control)
        self.assertNotIn("advertising_unallocated", data)
        for item in data["products"]:
            period = item["economics_7d"]
            self.assertTrue(period["complete"])
            self.assertEqual(period["diagnostic_days"], [])
            self.assertNotIn("daily", period)
            self.assertNotIn("partial_dates", period["margin_coverage"])
            self.assertNotIn("partial_dates", period["roi_coverage"])
            self.assertEqual(set(item["current_economics"]["calculation"]), {"day", "missing", "issues"})

    # Тест-кейс: показатели таблицы Ozon при частичной привязке рекламы.
    # allureid: a57f3ff5-c89b-47e2-b307-4e752e59b27a
    async def test_metrics(self):
        """Тест-кейс: показатели таблицы с неполной рекламой.
        Ожидается полное покрытие прибыли без отдельных причин неполноты периода.
        """
        # Given
        async with margin_api() as api:
            # When
            response = await api.get(E + "/metrics")
            api.unallocated = False
            control = await api.get(E + "/metrics")
        # Then
        data = self.assert_projection(response, control)
        self.assertNotIn("advertising_unallocated", data)
        for item in data["products"]:
            self.assertEqual(item["period_issues"], [])
            period = item["economics_7d"]
            self.assertNotIn("daily", period)
            self.assertNotIn("complete", period)
            self.assertEqual(period["margin_coverage"]["partial_dates"], [])
            self.assertEqual(period["roi_coverage"]["partial_dates"], [])

    # Тест-кейс: отчёт по одной строке на страницу.
    # allureid: 4c130294-90e4-4595-89f1-8307e9768123
    async def test_profit_pages(self):
        """Тест-кейс: две страницы подробного отчёта.
        Ожидается одинаковая полная прибыль 10 000 ₽ на обеих страницах.
        """
        # Given
        async with margin_api() as api:
            # When
            pages = [self.payload(await api.get(P, daily_details=True, page_size=1, page=i)) for i in (1, 2)]
        # Then
        for page, article in zip(pages, ("A", "B"), strict=True):
            self.assert_profit(page["totals"])
            self.assertEqual(page["totals"]["roi_purchase_value"], 5000)
            self.assertEqual(page["pagination"]["total_pages"], 2)
            (row,) = page["rows"]
            self.assert_day(row, article)

    # Тест-кейс: группировка по категории и отбор по менеджеру и артикулу.
    # allureid: 23f3d2fd-73d5-4676-b256-9f778607a42b
    async def test_profit_filters(self):
        """Тест-кейс: прибыль категории и выбранного товара.
        Ожидается 10 000 ₽ в группе и 5 452,88 ₽ после отбора B с правильным ROI.
        """
        # Given
        filters = dict(subject="Связь", manager="Ольга", article="B")
        async with margin_api() as api:
            # When
            all_products = self.payload(await api.get(P, group_by="subject", page_size=1, daily_details=True))
            selected = self.payload(await api.get(P, group_by="subject", **filters))
            product = self.payload(await api.get(P, **filters))
        # Then
        (group,) = all_products["rows"]
        self.assertEqual((group["subject"], group["product_count"]), ("Связь", 2))
        self.assertFalse(all_products["pagination"]["enabled"])
        self.assert_profit(group)
        self.assert_profit(all_products["totals"])
        for data, roi in ((selected, 272.644), (product, 272.64)):
            (row,) = data["rows"]
            self.assert_profit(row, 5452.88, roi)
            self.assert_profit(data["totals"], 5452.88, 272.644)
        self.assertEqual(product["rows"][0]["article"], "B")

    # Тест-кейс: закрытый и открытый день в одном отчёте.
    # allureid: 89cfa4f2-509f-4593-813c-5da15eceb96b
    async def test_profit_with_today(self):
        """Тест-кейс: вчера продавался A, сегодня B.
        Ожидается полная прибыль двух дней без переноса расхода между датами.
        """
        # Given
        async with margin_api() as api:
            api.split_days = True
            # When
            data = self.payload(await api.get(P, Y, T, daily_details=True))
            api.unallocated = False
            control = self.payload(await api.get(P, Y, T, daily_details=True))
        # Then
        self.assert_profit(data["totals"])
        self.assertEqual(data["totals"]["margin_available_days"], 2)
        rows = rows_by_article(data["rows"])
        for article, amounts in (("A", [4547.12, 0]), ("B", [0, 5452.88])):
            days = rows[article]["daily_calculations"]
            self.assertEqual([day["date"] for day in days], [str(Y), str(T)])
            self.assertEqual([day["day_profit"] for day in days], amounts)
            self.assertEqual(days, rows_by_article(control["rows"])[article]["daily_calculations"])

    # Тест-кейс: выгрузка XLSX из подробного отчёта на второй странице.
    # allureid: 274325ea-2d2f-445e-8d39-94faa611e27b
    async def test_profit_export(self):
        """Тест-кейс: выгрузка по двум товарам при размере страницы один.
        Ожидается один полный итог 10 000 ₽ и две записи на каждом листе.
        """
        # Given
        params = dict(page=2, page_size=1, daily_details=True)
        async with margin_api() as api:
            # When
            response = await api.get(XLSX, **params)
            api.unallocated = False
            control = await api.get(XLSX, **params)
        # Then
        self.assertEqual(response.status_code, 200)
        self.assertEqual(control.status_code, 200)
        sheets = workbook_rows(response.content)
        self.assertEqual(list(sheets), ["Юниточная прибыль Ozon", "Расчёт по дням Ozon"])
        totals, first, second = sheets["Юниточная прибыль Ozon"]
        self.assertEqual(totals["Товар"], "Итого")
        self.assertEqual(totals["Прибыль периода, ₽"], 10000)
        self.assertEqual(totals["ROI, %"], 200)
        self.assertTrue(totals["Полный расчёт"])
        self.assertIsNone(totals["Неполные даты"])
        self.assertEqual([first["Артикул"], second["Артикул"]], ["A", "B"])
        for day, expected in zip(
            sheets["Расчёт по дням Ozon"], (("A", 4547.12, 2952.88), ("B", 5452.88, 0)), strict=True
        ):
            self.assertEqual((day["Артикул"], day["Прибыль дня, ₽"], day["Реклама за день, ₽"]), expected)
            self.assertTrue(day["Полный расчёт"] and day["Прибыль доступна"])
            self.assertIsNone(day["Коды предупреждений"])
            self.assertIsNone(day["Коды недостающих данных"])
        baseline = workbook_rows(control.content)
        self.assertEqual(sheets["Расчёт по дням Ozon"], baseline["Расчёт по дням Ozon"])
        for actual, expected in zip(
            sheets["Юниточная прибыль Ozon"], baseline["Юниточная прибыль Ozon"], strict=True
        ):
            for key in ("Прибыль периода, ₽", "ROI, %", "Полный расчёт", "Неполные даты"):
                self.assertEqual(actual[key], expected[key])

    # Тест-кейс: прибыль в API агента при разбиении на страницы.
    # allureid: 109ec6c8-21ce-49c9-aad8-7d88659e343e
    async def test_agent_profit_pages(self):
        """Тест-кейс: страницы profit для двух артикулов.
        Ожидается полная прибыль до пагинации и отсутствие дневных расчётов.
        """
        # Given
        async with margin_api() as api:
            # When
            first = await api.agent("profit", limit=1)
            second = await api.agent("profit", limit=1, offset=first["next_offset"])
            web = self.payload(await api.get(P))
        # Then
        self.assertIsNone(second["next_offset"])
        for page in (first, second):
            self.assert_profit(page["context"]["website_totals"])
            self.assertEqual(page["context"]["website_totals"]["margin"], web["totals"]["margin"])
            (row,) = page["rows"]
            self.assertNotIn("daily_calculations", row)
            self.assertTrue(row["orders_complete"])
        rows = rows_by_article(first["rows"] + second["rows"])
        self.assert_profit(rows["A"], 4547.12, 151.57)
        self.assert_profit(rows["B"], 5452.88, 272.64)

    # Тест-кейс: детализация прибыли артикула A через API агента.
    # allureid: 8739f1a3-079c-4bc5-b14d-4bf7a73680f9
    async def test_agent_details(self):
        """Тест-кейс: ozon-profit-details с фильтром A.
        Ожидается полная детализация A и его же прибыль в отфильтрованном итоге.
        """
        # Given
        async with margin_api() as api:
            # When
            data = await api.agent("ozon-profit-details", article="A")
            web = self.payload(await api.get(P, article="A", daily_details=True))
        # Then
        (row,) = data["rows"]
        self.assert_day(row, "A")
        self.assertEqual(row["daily_calculations"], web["rows"][0]["daily_calculations"])
        self.assert_profit(data["context"]["website_totals"], 4547.12, 4547.12 / 3000 * 100)

    # Тест-кейс: сводка агента исключает нулевое ТО и неполную маржу.
    # allureid: 42442ffc-df0f-492c-8453-a482bb532438
    async def test_agent_summary(self):
        """Тест-кейс: у C нет заказов, у F нет цены, у A и B полные данные.
        Ожидается сумма 10 000 ₽ за два товара и исключение только F.
        """
        # Given
        async with margin_api() as api:
            api.articles = ("A", "B", "C", "F")
            # When
            full = rows_by_article((await api.agent("profit"))["rows"])
            summary = await api.agent("profit-summary")
            api.articles = ("A", "B", "C")
            control = await api.agent("profit-summary")
        # Then
        self.assertEqual(full["C"]["orders_amount"], 0)
        self.assertEqual(full["C"]["margin"], -40)
        self.assertGreater(full["F"]["orders_amount"], 0)
        self.assertFalse(full["F"]["margin_complete"])
        for data, excluded in ((summary, 1), (control, 0)):
            (row,) = data["rows"]
            self.assertEqual(row["store"], S)
            current = row["current"]
            self.assertEqual(current["ordered_products_report_margin"], 10000)
            self.assertEqual(current["margin_included_products"], 2)
            self.assertEqual(current["margin_excluded_products"], excluded)
            self.assertEqual(current["margin_complete"], not excluded)
            self.assertTrue(current["orders_complete"])

    # Тест-кейс: разбивка расходов без артикула в перекрывающихся окнах.
    # allureid: 1932d6d3-70e8-45e0-b2c6-1624812c8a77
    async def test_unallocated_breakdown(self):
        """Тест-кейс: прежнее окно с расходом 312 ₽ перекрыто новым.
        Ожидается 59,94 ₽ у кабинета и частичная реклама A в экономике и у агентов.
        """
        # Given
        start = D - timedelta(days=1)
        async with margin_api() as api:
            api.older_window = True
            # When
            data = self.payload(await api.get(E, start))
            agent = await api.agent("advertising", start)
            details = await api.agent("ozon-advertising-breakdown", start)
        # Then
        for stores in (
            data["advertising_unallocated"],
            agent["context"]["unallocated_advertising"],
            details["context"]["unallocated_advertising"],
        ):
            (store,) = stores
            self.assertEqual(store["store_slug"], S)
            value = cpc(store["unallocated"])
            self.assertEqual(float(value["amount"]), 59.94)
            self.assertEqual(
                [(v["day"], float(v["amount"])) for v in value["days"]], [(str(start), 0), (str(D), 59.94)]
            )
        ads = rows_by_article(data["products"])["A"]["advertising"]
        summary = ads["spend_summary"]
        self.assertEqual(float(summary["amount"]), 2952.88)
        self.assertFalse(summary["complete"])
        self.assertEqual(summary["partial_dates"], [str(D)])
        self.assertIsNone(cpc(ads["breakdown"])["amount"])
        day = cpc(summary["days"][-1]["breakdown"])
        self.assertEqual((float(day["amount"]), day["state"]), (1200, "partial"))

    # Тест-кейс: прогретый кеш другого магазина с таким же артикулом.
    # allureid: 62c5c05f-eef6-4f9b-bf64-0ba77f81d2ac
    async def test_store_access(self):
        """Тест-кейс: пользователю S недоступен магазин Z.
        Ожидается изоляция сумм и отказ 403 на прямые обращения к Z.
        """
        # Given
        async with margin_api(cache_enabled=True) as api:
            api.identity.user_for_token.return_value = USER.model_copy(update={"id": 2, "login": "z"})
            other = self.payload(await api.get(E, store="z"))
            api.identity.user_for_token.return_value = USER
            # When
            data = self.payload(await api.get(E, store=None))
            denied = [await api.get(E + suffix, store="z") for suffix in ("", "/products", "/metrics")]
            denied.append(await api.get(E + "/history", store="z", article="A"))
        # Then
        self.assertEqual(float(cpc(other["advertising_unallocated"][0]["unallocated"])["amount"]), 312)
        self.assertEqual({row["store_slug"] for row in data["products"]}, {S})
        (store,) = data["advertising_unallocated"]
        self.assertEqual(store["store_slug"], S)
        self.assertEqual(float(cpc(store["unallocated"])["amount"]), 59.94)
        for response in denied:
            self.assertEqual(response.status_code, 403)
            self.assertNotIn("products", response.json())
            self.assertNotIn("advertising_unallocated", response.json())
        self.assertEqual(rows_by_article(data["products"])["A"]["economics_7d"]["margin"], 4547.12)

    # Тест-кейс: открытый день не входит в период таблицы Ozon.
    # allureid: 6226097e-ac93-4be6-aa34-ba2b08211089
    async def test_period_boundary(self):
        """Тест-кейс: запрос за вчера и сегодня в таблице.
        Ожидается 422 и доступная текущая прибыль после исправления даты.
        """
        # Given
        async with margin_api() as api:
            # When
            invalid = await api.get(E, Y, T)
            valid = await api.get(E, Y, Y)
        # Then
        self.assertEqual(invalid.status_code, 422)
        item = rows_by_article(self.payload(valid)["products"])["A"]
        self.assertEqual(item["economics_7d"]["period_to"], str(Y))
        self.assertEqual(item["economics_7d"]["margin"], 0)
        self.assertEqual(item["current_economics"]["period_to"], str(T))
        self.assertEqual(item["current_economics"]["day_profit"], "4547.12")
