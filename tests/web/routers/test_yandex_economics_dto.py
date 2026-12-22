import hashlib
import json
import unittest
from datetime import datetime
from unittest.mock import patch

from app.economics.yandex import target_prices
from app.repositories import yandex_economics as repository
from app.yandex import economics, economics_api, economics_sync
from app.yandex.economics_models import CapturedEconomics
from tests.web.api import test_yandex_unit_economics_v2 as v2
from tests.web.api.yandex_unit_economics_data_cases import ALPHA, BETA, PERIOD, SKU, STAMP, TODAY

API = "/api/unit-economics-1c/yandex-market"
SETTINGS = f"/settings/{ALPHA}?article={SKU}"
PRODUCT = f"/economics/{ALPHA}/{SKU}?scheme=FBY"
MANUAL = "Изменено на сайте"
SERVICES = [{"type": "FEE", "amount": 110}, {"type": "DELIVERY_TO_CUSTOMER", "amount": 25}]
DIMENSIONS = {"category_id": 123, "length": 10, "width": 20, "height": 30, "weight": 1}
TARIFF = {
    "signature": {
        **DIMENSIONS,
        "campaign_id": None,
        "seller_price": 1100,
        "quote_source": "campaign-v2",
        "scheme": "FBY",
    },
    "components": {"commission_percent": 10, "delivery_cost": 25, "payment_acceptance": 0},
    "services": SERVICES,
}


class YandexEconomicsDtoTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.fixture = v2.YandexUnitEconomicsV2Tests()
        self.fixture.addCleanup = self.addCleanup
        await self.fixture.asyncSetUp()
        for module in (
            "app.yandex.economics",
            "app.yandex.economics_history",
            "app.repositories.yandex_storefront",
            "app.economics.yandex.target_prices",
            "app.economics.yandex.calculations",
        ):
            clock = self.enterContext(patch(module + ".datetime", wraps=datetime))
            clock.now.side_effect = lambda tz: TODAY.astimezone(tz)
        self.enterContext(patch("app.web.routers.yandex_economics.has_store_marketplace", return_value=True))
        self.enterContext(
            patch("app.web.routers.yandex_reports.accessible_stores", return_value=(ALPHA, BETA))
        )
        self.enterContext(patch("app.repositories.yandex_economics.now", return_value=STAMP))

    async def api(self, path, method="GET", payload=None, status=200):
        response = await self.fixture.client.request(
            method,
            v2.MAIN_ORIGIN + API + path,
            headers={"Cookie": self.fixture.main_cookie, "Origin": v2.MAIN_ORIGIN},
            json=payload,
        )
        self.assertEqual(response.status_code, status, response.text[:500])
        return response.json()

    def assert_baseline(self, data, expected):
        # Эталоны ответов до замены DTO. Числа 0 и 0.0 эквивалентны в JSON.
        def normalized(value):
            if isinstance(value, dict):
                return {k: normalized(v) for k, v in value.items()}
            if isinstance(value, list):
                return [normalized(item) for item in value]
            if isinstance(value, float) and value.is_integer():
                return int(value)
            return value

        serialized = json.dumps(normalized(data), sort_keys=True, ensure_ascii=False)
        self.assertEqual(hashlib.sha256(serialized.encode()).hexdigest(), expected)

    def seed(self, article=SKU, store=ALPHA, *, tariff=True):
        self.fixture._storefront(article, store, seller_price=1100, checked_at=STAMP)
        self.fixture._source_1c(article, store)
        repository.save_source(store, article, "catalog", DIMENSIONS)
        repository.save_settings(store, article, "COMMON", {"commission_percent": 7}, 0, "fixture")
        if tariff:
            repository.save_source(store, article, "tariff:FBY", TARIFF)

    def mock_market(self):
        self.enterContext(
            patch(
                "app.yandex.category_commissions.store_campaigns",
                return_value=([{"scheme": "FBY", "id": 17}], None),
            )
        )
        self.enterContext(patch.object(economics_api.tokens, "get_api_key", return_value="fixture"))

        def reply(_path, _key, *, payload):
            return {"offers": [{"offer": offer, "tariffs": SERVICES} for offer in payload["offers"]]}

        self.enterContext(patch.object(economics_api.api, "request", side_effect=reply))

    # Тест-кейс: Частичное сохранение настроек.
    # allureid: 24dd91e7-8742-43b4-b738-8a3b9b6d58f1
    async def test_partial_settings(self):
        """Тест-кейс: Частичное сохранение настроек.
        Ожидается различение пропуска, null и нуля.
        """
        # Given
        before = {"commission_percent": 7, "loss_percent": 2, "disposal_cost": 4}
        for revision in range(3):
            repository.save_settings(ALPHA, SKU, "COMMON", before, revision, "fixture")
        # When
        saved = await self.api(
            SETTINGS,
            "PUT",
            {"scheme": "FBY", "revision": 3, "values": {"loss_percent": 0, "disposal_cost": None}},
        )
        current = await self.api(SETTINGS)
        state = (await self.api(PRODUCT))["economics"]
        # Then
        after = {"commission_percent": 7, "loss_percent": 0}
        self.assertEqual(saved, current)
        self.assertEqual(current["revision"], 4)
        self.assertEqual(current["overrides"], after)
        for key, value in after.items():
            for record in (current, state):
                self.assertEqual(record["values"][key], value)
                self.assertEqual(record["origins"][key], MANUAL)
        self.assertEqual(json.loads(repository.settings(ALPHA, SKU, "COMMON")["payload_json"]), after)
        self.assertIn(
            {"before": before, "after": after}, [row["changes"] for row in repository.audit(ALPHA, SKU)]
        )

    # Тест-кейс: Конфликт ревизии настроек.
    # allureid: 0e7caaf1-4b4f-4943-a618-89d73b1f3ab8
    async def test_settings_conflict(self):
        """Тест-кейс: Изменение устаревшей версии.
        Ожидается конфликт без изменения записи и аудита.
        """
        # Given
        for revision in range(4):
            repository.save_settings(
                ALPHA, SKU, "COMMON", {"commission_percent": 7, "loss_percent": 0}, revision, "fixture"
            )
        before = repository.settings(ALPHA, SKU, "COMMON")
        # When
        response = await self.api(
            SETTINGS, "PUT", {"scheme": "FBY", "revision": 3, "values": {"loss_percent": 15}}, 409
        )
        current = await self.api(SETTINGS)
        # Then
        self.assertEqual(response["detail"], "Параметры уже изменены. Обновите карточку перед сохранением.")
        self.assertEqual(current["revision"], 4)
        self.assertEqual(current["values"]["loss_percent"], 0)
        self.assertEqual(repository.settings(ALPHA, SKU, "COMMON"), before)
        self.assertEqual(len(repository.audit(ALPHA, SKU)), 4)

    # Тест-кейс: Сохранённый тариф FBY.
    # allureid: 4fad286d-0bf4-48ea-b708-0b954b67fbc4
    async def test_saved_tariff(self):
        """Тест-кейс: Чтение старого тарифа FBY.
        Ожидается действующий тариф и ручная комиссия.
        """
        # Given
        self.seed()
        # When
        detail = economics.detail(ALPHA, SKU)
        result = (await self.api(PRODUCT))["economics"]
        # Then
        self.assert_baseline(result, "78dff4eddee2117b63ed6f8385f24fe17bccf671ca2fb8d8f1a08ad91eeeccf6")
        self.assertTrue(result["tariff"]["valid"])
        self.assertEqual(result["tariff"]["services"], SERVICES)
        self.assertEqual(detail.values.commission_percent, 7)
        self.assertEqual(detail.origins.commission_percent, MANUAL)
        self.assertEqual(detail.tariff.services[0].type, "FEE")
        self.assertEqual(detail.result.margin, result["result"]["margin"])

    # Тест-кейс: Сценарий тарифа без записи.
    # allureid: 30ee9885-4ef2-4f14-a928-c71ad9f7714e
    async def test_tariff_scenario(self):
        """Тест-кейс: Сценарий с обновлением тарифа.
        Ожидается приоритет ручной комиссии и нулевой доставки.
        """
        # Given
        self.seed()
        self.mock_market()
        before = repository.settings(ALPHA, SKU, "COMMON")
        # When
        quote = economics_api.quote(ALPHA, SKU, "FBY", persist=False)
        result = (
            await self.api(
                f"/calculate/{ALPHA}/{SKU}",
                "POST",
                {
                    "scheme": "FBY",
                    "mode": "calculator",
                    "values": {"seller_price": 1100, "delivery_customer": 0},
                    "refresh_tariffs": True,
                },
            )
        )["economics"]
        # Then
        self.assert_baseline(result, "88424781c5adca41907ec420c62d74faf45c7b96e07d5d1bcf406ced51b45193")
        self.assertEqual(result["tariff"]["services"], SERVICES)
        self.assertEqual(result["calculator_values"]["commission_percent"], 7)
        self.assertEqual(result["calculator_origins"]["commission_percent"], MANUAL)
        self.assertEqual(result["calculator_values"]["delivery_customer"], 0)
        self.assertEqual(result["calculator_origins"]["delivery_customer"], "Сценарий")
        self.assertEqual(repository.settings(ALPHA, SKU, "COMMON"), before)
        self.assertEqual(repository.source(ALPHA, SKU, "tariff:FBY")["values"], TARIFF)
        self.assertEqual(repository.source(ALPHA, SKU, "tariff:COMMON"), {})
        self.assertEqual(quote.campaign_id, 17)
        self.assertEqual(quote.components.delivery_customer, 25)
        self.assertEqual(quote.services[0].amount, 110)

    # Тест-кейс: Предпросмотр целевой цены.
    # allureid: 3bc22f87-d728-4335-ae22-96c607177a79
    async def test_preview(self):
        """Тест-кейс: Сценарная цель.
        Ожидается пересчёт без изменения сохранённой цели.
        """
        # Given
        self.addCleanup(target_prices.reports_cache.revision.close)
        article = "SKU-A"
        self.fixture.add_product(ALPHA, article, 5)
        self.seed(article)
        target_prices.save_goals(ALPHA, article, {"target_roi_percent": 15}, 0, "fixture")
        before = repository.settings(ALPHA, article, target_prices.TARGET_SCOPE)
        # When
        preview = await self.api(
            f"/reports/target-price/{ALPHA}/preview",
            "POST",
            {"article": article, "target_roi_percent": 25, "target_drr_percent": 10},
        )
        report = await self.api(f"/reports/target-price?store={ALPHA}&article={article}")
        # Then
        self.assert_baseline(preview, "c2234e80eb2e70912e5284dba864801ab43da1eab534f1474042be6a7f254379")
        (row,) = preview["rows"]
        self.assertEqual(row["target_roi"], 25)
        self.assertIsNotNone(row["target_price"], row["target_warnings"])
        self.assertEqual(report["rows"][0]["target_roi"], 15)
        self.assertEqual(repository.settings(ALPHA, article, target_prices.TARGET_SCOPE), before)

    # Тест-кейс: Частичный отказ синхронизации тарифов.
    # allureid: 32bf0264-4021-4786-b759-3270767237b9
    async def test_store_sync(self):
        """Тест-кейс: Частичный отказ синхронизации тарифов.
        Ожидается разделение причин и счётчиков по кабинетам.
        """
        # Given
        products = ((ALPHA, "SKU-A"), (ALPHA, "SKU-B"), (BETA, "SKU-B"))
        for store, article in products:
            self.fixture.add_product(store, article, 2)
            self.seed(article, store, tariff=False)
        self.mock_market()
        self.enterContext(
            patch("app.repositories.yandex_assortment.storefront_products", return_value=set(products))
        )
        self.enterContext(
            patch(
                "app.repositories.yandex_assortment.active_articles",
                side_effect=lambda store: {"SKU-A", "SKU-B", "inactive"} if store == ALPHA else {"SKU-B"},
            )
        )
        self.enterContext(
            patch.object(
                economics_sync.tokens, "has_credentials", side_effect=lambda store: store in (ALPHA, BETA)
            )
        )
        self.enterContext(patch.object(economics, "bootstrap_1c"))
        self.enterContext(patch.object(economics_api, "refresh_catalog"))
        self.enterContext(patch.object(economics_api, "refresh_seller_prices"))
        self.enterContext(
            patch.object(economics, "capture_today", side_effect=[CapturedEconomics(2), CapturedEconomics(1)])
        )
        self.enterContext(patch.object(economics, "close_days", side_effect=[{"closed": 1}, {"closed": 0}]))
        parse = economics_api.parse_quote
        count = 0

        def with_failure(*args):
            nonlocal count
            count += 1
            if count == 2:
                raise ValueError("Тариф недоступен")
            return parse(*args)

        self.enterContext(patch.object(economics_api, "parse_quote", side_effect=with_failure))
        # When
        result = economics_sync.sync_all((ALPHA, BETA, "gamma"))
        # Then
        self.assertEqual(
            result.model_dump(exclude_unset=True),
            {
                ALPHA: {
                    "ok": False,
                    "captured": 2,
                    "closed": 1,
                    "updated": 1,
                    "selected": 2,
                    "skipped_inactive": 1,
                    "missing": {"SKU-B:COMMON": "Тариф недоступен"},
                    "error": "Тарифы не получены для 1 позиций. SKU-B:COMMON: Тариф недоступен",
                },
                BETA: {
                    "ok": True,
                    "captured": 1,
                    "closed": 0,
                    "updated": 1,
                    "selected": 1,
                    "skipped_inactive": 0,
                    "missing": {},
                },
            },
        )
        for store, article in products:
            self.assertEqual(
                bool(repository.source(store, article, "tariff:COMMON")), (store, article) != (ALPHA, "SKU-B")
            )
        (failure,) = result.root[ALPHA].missing
        self.assertEqual((failure.key, failure.error), ("SKU-B:COMMON", "Тариф недоступен"))

    # Тест-кейс: Старый JSON списка и карточки.
    # allureid: b0625114-9489-4552-8239-a2247fd783d9
    async def test_legacy_json(self):
        """Тест-кейс: Старый JSON двух кабинетов.
        Ожидается полный паритет списка и адресных ответов с исходной версией.
        """
        # Given
        self.fixture.stores = (ALPHA, BETA)
        self.fixture._seed_calculations()
        self.fixture._complete_calculation_period()
        self.fixture.add_product(ALPHA, "partial", 3)
        repository.save_day(
            ALPHA,
            "partial",
            "COMMON",
            "2026-10-01",
            {"day": "2026-10-01", "inputs": {"seller_price": None, "delivery_cost": 0}},
        )
        repository.save_source(ALPHA, SKU, "catalog", DIMENSIONS)
        repository.save_source(
            ALPHA, SKU, "tariff:FBY", {**TARIFF, "signature": {**TARIFF["signature"], "seller_price": 1000}}
        )

        def saved():
            return [repository.history(store, *PERIOD.values()) for store in (ALPHA, BETA)]

        before = saved()
        # When
        listing = await self.fixture._legacy_rows(**PERIOD)
        cards = [
            await self.fixture._legacy_rows(store=store, article=article, **PERIOD)
            for store, article in ((ALPHA, SKU), (BETA, SKU), (ALPHA, "partial"))
        ]
        # Then
        self.assertEqual(saved(), before)
        self.assertEqual(
            [(card["product"]["store_slug"], card["product"]["article"]) for card in cards],
            [(ALPHA, SKU), (BETA, SKU), (ALPHA, "partial")],
        )
        listing["products"].sort(key=lambda row: (row["store_slug"], row["article"]))
        self.assert_baseline(listing, "b25131aef51f8c99475b3e194d5a49e3d1bec0b87652b4bc4e5e0bf970a82d4a")
        self.assert_baseline(cards, "b230ecf1934d4bcfc9f6db928fd79b5eeb09adede3a7dc65a8d08484706da688")
