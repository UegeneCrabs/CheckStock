from contextlib import AsyncExitStack, asynccontextmanager
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock, patch

from httpx import ASGITransport, AsyncClient

from app.agents.ozon_reports import execute
from app.application.agent_ozon import AgentOzonService
from app.application.agent_ozon_analysis import summary
from app.application.ozon_history import OzonHistoryService
from app.application.ozon_reports import OzonReportsService
from app.config import settings
from app.dto.agent_query import ReportQuery
from app.dto.agent_summary import SummaryQuery
from app.dto.identity import User
from app.dto.ozon_advertising import AdvertisingPeriod
from app.dto.ozon_cabinet import OzonEffectiveParameters
from app.dto.ozon_economics import OzonCoverage, OzonTurnoverData
from app.dto.ozon_history import OzonHistoryEvidence
from app.dto.ozon_storage import StorageData
from app.dto.ozon_tariffs import OzonProductCategorySelection
from app.infrastructure import ozon_economics_repository as economics
from app.infrastructure.ozon_list_cache import OzonListCache
from app.infrastructure.ozon_list_revision import ListRevision, OzonListRevisionReader
from app.infrastructure.ozon_reports_repository import OzonReportsRepository
from app.main import create_app
from app.ozon.advertising_normalizer import period_days
from app.web.json_gzip import OZON_API
from tests.economics.ozon_margin_fixture import NOW, OWN, D, S, T, fact, orders, reports, saved
from tests.web.test_ozon_product_list import product

E = OZON_API
P = E + "/reports/unit-profit"
XLSX = "/sales/unit-economics-1c/ozon/reports/unit-profit.xlsx"
Y = T - timedelta(days=1)
USER = User(id=1, login=S, full_name="Test", created_at=NOW)


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


async def categories(store, articles):
    return tuple(
        OzonProductCategorySelection(
            category_id=1, category_name="Техника", type_id=2, type_name="Связь", received_at=NOW, article=a
        )
        for a in articles
    )


class MarginAPI:
    articles = ("A", "B")
    unallocated = True
    split_days = False
    older_window = False

    def __init__(self, resources, client, daily_path):
        self.client = client
        self.resources = resources
        self.daily_path = daily_path
        self.history = OzonHistoryService(self)
        store = OzonReportsRepository(resources.database, resources.inbound)
        self.report = OzonReportsService(store, lambda: NOW, categories)
        coverage = OzonCoverage(dates=(str(D),), days=1, expected_days=1, complete=True, missing_dates=())
        self.service = AgentOzonService(
            SimpleNamespace(order_coverage=AsyncMock(return_value=coverage)),
            economics.OzonEconomicsRepository(resources.database, inbound=resources.inbound),
            self.report,
            self.history,
            None,
        )

    async def get(self, path, start=D, end=D, store=S, **params):
        if path != E + "/history":
            params.update(date_from=start, date_to=end)
        if store:
            params.update(store=store)
        return await self.client.get(path, params=params)

    async def agent(self, name, start=D, end=D, **params):
        period = dict(store=S, marketplace="OZON", date_from=start, date_to=end)
        if name == "profit-summary":
            previous = start - timedelta(days=1)
            result = await summary(self.service, SummaryQuery(**period), (S,), USER, previous, previous)
            return result.model_dump(mode="json")
        request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(async_resources=self.resources)))
        return await execute(name, request, USER, ReportQuery(**period, **params))

    def catalog(self, stores, article, start, end, **kwargs):
        for store in stores:
            for code in self.articles:
                if article and article != code:
                    continue
                row = product(store, partial=False).model_dump()
                row.update(id=f"{store}-{code}", article=code, name=code, data_errors=[])
                row["manager"] = "Иван" if code == "A" else "Ольга"
                row["stock"]["total"] = 1
                for section in ("advertising", "economics_7d"):
                    row[section].update(period_from=str(start), period_to=str(end))
                yield row

    def turnover(self, query, **kwargs):
        products = {}
        days = frozenset(period_days(AdvertisingPeriod(start=query.period_from, end=query.period_to)))
        activity = {Y: ("A",), T: ("B",)} if self.split_days else {D: self.articles, T: self.articles}
        for store in query.stores:
            for day in days.intersection(activity):
                by_article = orders(day, store).products
                for article in activity[day]:
                    if article == "C":
                        continue
                    base = "B" if article == "F" else article
                    row = by_article[store, base][0].model_copy(update={"article": article})
                    key = (store, article)
                    products[key] = (*products.get(key, ()), row)
        return OzonTurnoverData(
            products=products,
            confirmed_days=dict.fromkeys(query.stores, days - {T}),
            eligible_days=dict.fromkeys(query.stores, days),
            stale_stores=frozenset(),
            updated_at={(store, day): NOW for store in query.stores for day in days},
        )

    def advertising(self, database, path, stores, period, article):
        statuses = []
        for store in stores:
            if self.older_window:
                previous = AdvertisingPeriod(start=D - timedelta(days=1), end=D)
                for source in reports(D, store, extra=(("cpc", "312"),)):
                    stamp = source.attempted_at - timedelta(minutes=5)
                    snapshot = source.snapshot.model_copy(update={"period": previous, "synced_at": stamp})
                    statuses.append(
                        source.model_copy(
                            update={"period": previous, "attempted_at": stamp, "snapshot": snapshot}
                        )
                    )
            for day in (D, Y, T):
                active = day == Y if self.split_days else day in (D, T)
                extra = (("cpc", "59.94" if store == S else "312"),) if active and self.unallocated else ()
                for state in reports(day, store, own=OWN if active else (), extra=extra):
                    if "C" in self.articles and day == D and state.source == "cpc":
                        snapshot = state.snapshot
                        facts = (*snapshot.facts, fact(day, "cpc", "40", "C", "1003"))
                        state = state.model_copy(
                            update={"snapshot": snapshot.model_copy(update={"facts": facts})}
                        )
                    statuses.append(state)
        return tuple(statuses)

    def snapshots(self, stores, start, end, **kwargs):
        for store in stores:
            for day in period_days(AdvertisingPeriod(start=start, end=end)):
                for article in self.articles:
                    value = saved(article, day, store)
                    if article == "F":
                        inputs = value.inputs.model_copy(update={"seller_price": None})
                        value = value.model_copy(update={"inputs": inputs, "seller_price_day": None})
                    yield value

    async def load(self, query, start, end):
        stores = (query.store,)
        period = AdvertisingPeriod(start=start, end=end)
        database = self.resources.database
        advertising = await economics.article_advertising_history(
            database, self.daily_path, stores, period, query.article
        )
        margins = await economics.OzonMarginRepository(database).history(
            stores, start, end, article=query.article
        )
        selection = economics.OzonProductsQuery(stores=stores, period_from=start, period_to=end)
        return OzonHistoryEvidence(
            turnover=self.turnover(selection), advertising=advertising, margins=margins, stocks=(), prices=()
        )


@asynccontextmanager
async def margin_api(*, database=None, daily_path=None, cache_enabled=False):
    cached = cache_enabled or database is not None
    config = settings.model_copy(
        update={
            "ozon_advertising_daily_path": daily_path,
            "ozon_list_cache_enabled": cached,
            "ozon_full_cache_enabled": cached,
        }
    )
    if database is None:
        db = MagicMock()
        revision = AsyncMock(return_value=ListRevision((), None))
    else:
        db = database
        revision = OzonListRevisionReader(db, None, advertising_daily=daily_path)
    cache = OzonListCache(config, revision, today=lambda: T)
    resources = SimpleNamespace(
        database=db, ozon_list_cache=cache, inbound=SimpleNamespace(snapshots=AsyncMock(return_value=()))
    )
    identity = SimpleNamespace(user_for_token=Mock(return_value=USER))
    app = create_app(SimpleNamespace(identity=identity))
    app.state.async_resources = resources
    async with AsyncExitStack() as stack:
        client = await stack.enter_async_context(
            AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test", cookies={"paketa_session": "test"}
            )
        )
        api = MarginAPI(resources, client, daily_path)
        wrap = stack.enter_context
        for module in (
            "app.dto.ozon_economics",
            "app.dto.ozon_reports",
            "app.application.agent_ozon",
            "app.ozon.advertising_normalizer",
            "app.infrastructure.ozon_economics_repository",
        ):
            wrap(patch(f"{module}.datetime", Clock))
        for router in ("ozon_economics", "ozon_reports"):
            wrap(patch(f"app.web.routers.{router}.require_preview"))
            wrap(
                patch(
                    f"app.web.routers.{router}.accessible_stores",
                    side_effect=lambda user, market: (user.login,),
                )
            )
        wrap(patch("app.web.routers.ozon_economics.settings", config))
        wrap(patch("app.infrastructure.ozon_products_report.settings", config))
        wrap(patch("app.web.routers.ozon_reports.ozon_reports_service", return_value=api.report))
        wrap(patch("app.web.routers.ozon_economics.ozon_history_service", return_value=api.history))
        wrap(patch("app.container.agent_ozon_service", return_value=api.service))
        wrap(patch("app.application.agent_ozon_analysis.STORES", {S: {"name": S}}))
        wrap(patch.object(economics.tokens, "has_performance_credentials", return_value=True))
        wrap(patch.object(economics.ozon, "load_products", side_effect=api.catalog))
        wrap(patch.object(economics.AsyncReadModels, "read", side_effect=lambda loader: loader()))
        wrap(patch.object(economics, "read_ozon_fulfillment_stock", return_value=()))
        if database is None:
            db.transaction.return_value.__aenter__.return_value.execute = AsyncMock(
                side_effect=lambda statement: tuple(
                    SimpleNamespace(store_slug=S, article=a) for a in api.articles
                )
            )
            wrap(patch.object(economics, "article_advertising_history", side_effect=api.advertising))
            wrap(
                patch.object(
                    economics.OzonMarginRepository,
                    "read_history",
                    side_effect=lambda *a, **k: tuple(api.snapshots(*a, **k)),
                )
            )
            wrap(patch.object(economics.OzonCalendarRepository, "read_journals", return_value={}))
        wrap(patch.object(economics.AsyncTurnoverRepository, "load", side_effect=api.turnover))
        source = SimpleNamespace(today=T, view=api.turnover, order_states=())
        wrap(patch.object(economics.AsyncTurnoverRepository, "read", return_value=source))
        cabinet = OzonEffectiveParameters(
            target_drr_percent=5,
            target_roi_percent=10,
            expenses={},
            buyout={"percent": 50, "state": "available"},
        )
        params = SimpleNamespace(for_product=Mock(return_value=cabinet))
        storage = SimpleNamespace(
            resolve=Mock(return_value=SimpleNamespace(data=StorageData(), estimate=None)),
            apply=lambda value: value,
        )
        for model, method, result in (
            (economics.OzonStockRepository, "paused_products", ()),
            (economics.AsyncOrdersRepository, "state_evidence", ()),
            (economics.AsyncOrdersRepository, "fbo_localities", {}),
            (economics.AsyncPricesRepository, "load", ()),
            (economics.AsyncCommissionsRepository, "load", ()),
            (economics.AsyncLogisticsRepository, "latest", ()),
            (economics.OzonNewnessRepository, "load", {}),
            (economics.OzonStorageCostsRepository, "load", storage),
            (economics.OzonCabinetRepository, "parameters", {S: params, "z": params}),
            (economics.OzonCabinetRepository, "product_goals", {}),
        ):
            wrap(patch.object(model, method, return_value=result))
        wrap(
            patch.object(
                economics.ozon_margin,
                "snapshot",
                side_effect=lambda src, *args: saved(src.article, T, src.store_slug),
            )
        )
        wrap(
            patch.object(
                economics.OzonMarginRepository,
                "with_logistics_estimates",
                side_effect=lambda current, *a, **k: current,
            )
        )
        api.identity = identity
        stack.push_async_callback(cache.close)
        yield api
