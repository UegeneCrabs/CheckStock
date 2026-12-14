import unittest
from datetime import date

from tests.analytics.ephemerides_fixture import ReportData


class WbEphemeridesTests(unittest.TestCase):
    def setUp(self):
        self.data = ReportData()

    # Тест-кейс: Статус и неделя.
    # allureid: ad2ae88f-88ab-4d16-84bd-7b49c7394788
    def test_stock_fields(self):
        """Тест-кейс: Статус и неделя.

        Ожидается сохранение статуса, текста недели и цели.
        """
        # Given
        self.data.product("123", "70 / 10 / short / 03")
        self.data.product("124", "70/10/good/51")
        self.data.product("125", "70/10/over/12")
        # When
        rows = self.data.rows()
        # Then
        self.assertEqual(
            {key: (r["stockStatus"], r["stockEnds"], r["current"]["goal"]) for key, r in rows.items()},
            {
                "rimili:123": ("short", "03", 70),
                "rimili:124": ("good", "51", 70),
                "rimili:125": ("over", "12", 70),
            },
        )
        self.assertEqual(self.data.references[0]["goal_day"], 10)

    # Тест-кейс: Разделение товаров.
    # allureid: fec80f05-3b24-4e16-8418-71726ab6705f
    def test_stock_by_size_and_store(self):
        """Тест-кейс: Разделение товаров.

        Ожидается независимое отсутствие каждого поля по полному артикулу.
        """
        # Given
        self.data.product("123 / S", "70/10/good/")
        self.data.product("123 / M", "70/10//07")
        self.data.product("123 / S", "70/10/short/11", store="tris")
        # When
        rows = self.data.rows()
        # Then
        self.assertEqual(
            {key: (r["stockStatus"], r["stockEnds"]) for key, r in rows.items()},
            {
                "rimili:123 / S": ("good", None),
                "rimili:123 / M": (None, "07"),
                "tris:123 / S": ("short", "11"),
            },
        )

    # Тест-кейс: Прошлая неделя.
    # allureid: 6685fecd-2439-4da0-a3c0-231cd0fc6448
    def test_historical_stock(self):
        """Тест-кейс: Прошлая неделя.

        Ожидается последняя запись именно за выбранную неделю.
        """
        # Given
        self.data.product(tag="20/3/over/03")
        self.data.history("2026-12-12", "70/10/good/52")
        self.data.history("2026-12-08", "21/3/short/50")
        self.data.history("2026-12-14", "20/3/over/03")
        # When
        row = self.data.rows(date(2026, 12, 9))["rimili:123"]
        # Then
        self.assertEqual((row["stockStatus"], row["stockEnds"], row["current"]["goal"]), ("good", "52", 70))

    # Тест-кейс: Нет исторического тега.
    # allureid: 460e316a-c55e-411b-86ad-e47d0a277b9e
    def test_missing_historical_stock(self):
        """Тест-кейс: Нет исторического тега.

        Ожидается пустой прогноз без подмены актуальным или соседним тегом.
        """
        # Given
        self.data.product()
        self.data.history("2026-12-06", "70/10/short/51")
        # When
        row = self.data.rows(date(2026, 12, 9))["rimili:123"]
        # Then
        self.assertIsNone(row["stockStatus"])
        self.assertIsNone(row["stockEnds"])

    # Тест-кейс: Взвешенные проценты.
    # allureid: 9d43736e-c11f-4fc6-862f-a4a738a4b4db
    def test_weighted_conversions(self):
        """Тест-кейс: Взвешенные проценты.

        Ожидается отношение сумм с заказами до вычета отмен.
        """
        # Given
        self.data.product()
        self.data.funnel("2026-12-14", 100, 30, 6, cancels=3)
        self.data.funnel("2026-12-15", 300, 30, 9)
        # When
        week = self.data.rows()["rimili:123"]["current"]
        # Then
        self.assertEqual((week["cartConversion"], week["orderConversion"]), (15, 25))
        self.assertEqual((week["weights"]["cartOpens"], week["weights"]["orderCount"]), (400, 15))

    # Тест-кейс: Границы текущей недели.
    # allureid: e44c2582-c42c-402b-a2a9-c9327cb50391
    def test_this_week(self):
        """Тест-кейс: Границы текущей недели.

        Ожидается разделение недель с учётом сегодняшних данных без будущих дат.
        """
        # Given
        self.data.product()
        self.data.funnel("2026-12-13", 200, 40, 10)
        self.data.funnel("2026-12-14", 60, 6, 2)
        self.data.funnel("2026-12-15", 20, 2, 1)
        self.data.funnel("2026-12-16", 20, 2, 1)
        self.data.funnel("2026-12-17", 3000, 70, 2)
        # When
        row = self.data.rows()["rimili:123"]
        # Then
        self.assertEqual((row["previous"]["cartConversion"], row["previous"]["orderConversion"]), (20, 25))
        self.assertEqual((row["current"]["cartConversion"], row["current"]["orderConversion"]), (10, 40))
        self.assertEqual(
            row["current"]["coverage"]["cartConversionDetails"], {"expected": 3, "known": 3, "complete": True}
        )
        self.assertEqual(row["previous"]["coverage"]["orderConversionDetails"]["expected"], 7)

    # Тест-кейс: Исторический выбор.
    # allureid: 7534861d-0293-423b-a654-ace66098ed61
    def test_past_weeks(self):
        """Тест-кейс: Исторический выбор.

        Ожидается сравнение двух выбранных календарных недель, включая воскресенья.
        """
        # Given
        self.data.product()
        self.data.funnel("2026-11-30", 100, 30, 10)
        self.data.funnel("2026-12-06", 100, 20, 5)
        self.data.funnel("2026-12-07", 300, 30, 4)
        self.data.funnel("2026-12-13", 100, 10, 6)
        self.data.funnel("2026-12-14", 100, 90, 70)
        # When
        row = self.data.rows(date(2026, 12, 9))["rimili:123"]
        # Then
        self.assertEqual((row["previous"]["cartConversion"], row["previous"]["orderConversion"]), (25, 30))
        self.assertEqual((row["current"]["cartConversion"], row["current"]["orderConversion"]), (10, 25))
        self.assertEqual(row["current"]["coverage"]["orderConversionDetails"]["expected"], 7)

    # Тест-кейс: Независимые пропуски.
    # allureid: 924e65c9-5319-45e6-9ea8-bcd80b24da5c
    def test_independent_coverage(self):
        """Тест-кейс: Независимые пропуски.

        Ожидается раздельный подбор данных для двух отношений и их итогов.
        """
        # Given
        self.data.product()
        self.data.funnel("2026-12-14", 100, 20, 4)
        self.data.funnel("2026-12-15", None, 30, 11)
        # When
        week = self.data.rows(today=date(2026, 12, 15))["rimili:123"]["current"]
        # Then
        self.assertEqual((week["cartConversion"], week["orderConversion"]), (20, 30))
        self.assertEqual((week["weights"]["cartAdds"], week["weights"]["orderCarts"]), (20, 50))
        self.assertEqual(
            week["coverage"]["cartConversionDetails"], {"known": 1, "expected": 2, "complete": False}
        )
        self.assertEqual(
            week["coverage"]["orderConversionDetails"], {"known": 2, "expected": 2, "complete": True}
        )

    # Тест-кейс: Знаменатель равен нулю.
    # allureid: e5383f94-bbf6-475e-8cad-2b5c6a2a6d5f
    def test_zero_base(self):
        """Тест-кейс: Знаменатель равен нулю.

        Ожидается ноль для подтверждённого числителя и пропуск при делении на ноль.
        """
        # Given
        self.data.product()
        self.data.funnel("2026-12-14", 100, 0, 0)
        # When
        week = self.data.rows()["rimili:123"]["current"]
        # Then
        self.assertEqual(week["cartConversion"], 0)
        self.assertIsNone(week["orderConversion"])
        self.assertEqual(week["weights"]["orderCarts"], 0)

    # Тест-кейс: Нет пары наблюдений.
    # allureid: 1b4aaeea-e439-443f-b6e5-5503e4fc6307
    def test_unconfirmed_day(self):
        """Тест-кейс: Нет пары наблюдений.

        Ожидается отсутствие процентов при недоказанном покрытии источника.
        """
        # Given
        self.data.product()
        self.data.funnel("2026-12-15", 100, 20, 4, confirmed=False)
        self.data.rnp.append(
            {
                "store_slug": "rimili",
                "article": "123",
                "day": "2026-12-14",
                "traffic_carts": 25,
                "traffic_orders": 10,
            }
        )
        self.data.advertising.append(
            {"store_slug": "rimili", "nm_id": "123", "day": "2026-12-14", "clicks": 100, "impressions": 200}
        )
        # When
        week = self.data.rows()["rimili:123"]["current"]
        # Then
        self.assertIsNone(week["cartConversion"])
        self.assertIsNone(week["orderConversion"])
        self.assertIsNone(week["weights"]["cartAdds"])
        self.assertIsNone(week["weights"]["orderCount"])
        self.assertEqual(
            week["coverage"]["cartConversionDetails"], {"known": 0, "expected": 3, "complete": False}
        )

    # Тест-кейс: Магазины и размеры.
    # allureid: 3386bf6a-3d77-4a24-a523-39927ca68bdf
    def test_card_identity(self):
        """Тест-кейс: Магазины и размеры.

        Ожидается общий результат для размеров в одном магазине и отдельный для другого магазина.
        """
        # Given
        self.data.product("123 / S")
        self.data.product("123 / M")
        self.data.product("123", store="tris")
        self.data.funnel("2026-12-14", 200, 40, 10)
        self.data.funnel("2026-12-14", 100, 10, 1, store="tris")
        # When
        rows = self.data.rows()
        # Then
        self.assertEqual(
            {
                key: (r["current"]["cartConversion"], r["current"]["orderConversion"])
                for key, r in rows.items()
            },
            {
                "rimili:123 / S": (20, 25),
                "rimili:123 / M": (20, 25),
                "tris:123": (10, 10),
            },
        )
