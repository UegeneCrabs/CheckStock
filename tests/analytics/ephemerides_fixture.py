import json
from contextlib import ExitStack, contextmanager
from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

from app.analytics import analyzer, ephemerides
from app.dto.unit_economics_1c import UnitEconomics1CCabinetSettings
from app.economics.sources.purchase_prices import _split_tag

TODAY = date(2026, 12, 16)


class ReportData:
    """Локальные данные за декабрь 2026 для отчёта и его HTTP-обработчика."""

    def __init__(self):
        self.catalog = {}
        self.references = []
        self.saved = []
        self.orders = []
        self.rnp = []
        self.advertising = []
        self.covered = {}

    def product(self, article="123", tag="70/10/good/52", *, store="rimili"):
        self.catalog.setdefault(store, []).append({"article": article})
        self.covered.setdefault(store, set())
        self.references.append({"store_slug": store, "article": article, **_split_tag(tag)})

    def history(self, day, tag, *, article="123", store="rimili"):
        self.saved.append(
            {
                "store_slug": store,
                "article": article,
                "day": day,
                "reference_json": json.dumps(_split_tag(tag)),
            }
        )

    def funnel(self, day, opens, carts, orders, *, store="rimili", nm_id="123", cancels=0, confirmed=True):
        self.orders.append(
            {
                "store_slug": store,
                "article": nm_id,
                "day": day,
                "open_count": opens,
                "cart_count": carts,
                "orders_count": orders,
                "orders_amount": orders * 100,
                "cancel_count": cancels,
                "net_orders_count": orders - cancels,
            }
        )
        if confirmed:
            self.covered[store].add(day)

    @contextmanager
    def sources(self):
        def daily(stores, start, end):
            return [r for r in self.orders if r["store_slug"] in stores and start <= r["day"] <= end]

        def coverage(stores, start, end):
            return {
                s: {"orders": {d for d in self.covered[s] if start <= d <= end}, "advertising": set()}
                for s in stores
            }

        with ExitStack() as stack:
            db = stack.enter_context(patch.object(analyzer, "db", autospec=True))
            db.get_stock_items.side_effect = lambda store, market: self.catalog[store]
            db.get_unit_economics_1c_product_reference_rows.return_value = self.references
            db.get_unit_economics_1c_funnel_daily_order_rows.side_effect = daily
            db.get_unit_economics_1c_daily_margin_snapshots.return_value = self.saved
            db.get_unit_economics_1c_daily_advertising.return_value = self.advertising
            db.list_unit_economics_1c_cabinet_settings.return_value = [
                UnitEconomics1CCabinetSettings(store_slug=s) for s in self.catalog
            ]
            stack.enter_context(patch.object(analyzer, "wb_days", side_effect=coverage))
            stack.enter_context(patch.object(analyzer.repository, "daily_metrics", return_value=self.rnp))
            stack.enter_context(patch.object(analyzer.calculations, "load_product_metrics", return_value={}))
            stack.enter_context(patch.object(analyzer.history, "calculate_snapshot_row", return_value={}))
            stack.enter_context(
                patch.object(
                    ephemerides.repository,
                    "dated_sources",
                    side_effect=lambda *args, references: ([], sorted(references, key=lambda r: r["day"])),
                )
            )
            stack.enter_context(patch.object(ephemerides.repository, "weekly_stock", return_value={}))
            stack.enter_context(patch.object(ephemerides.repository, "comments", return_value=[]))
            stack.enter_context(
                patch.object(
                    ephemerides.stock_sheet_inbound, "load", return_value=SimpleNamespace(quantities={})
                )
            )
            yield

    def rows(self, week=TODAY, *, today=TODAY):
        with self.sources():
            result = ephemerides.load(tuple(self.catalog), week, {"login": "test"}, today=today)
        return {r["id"]: r for r in result["rows"]}
