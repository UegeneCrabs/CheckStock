import os
import unittest
from urllib.parse import urlsplit, urlunsplit

import psycopg
from psycopg import sql

from tests.infrastructure.test_ozon_order_states import OrderStateTests
from tests.infrastructure.test_ozon_turnover import TurnoverTests
from tests.repositories.test_ozon_catalog import OzonCatalogTests
from tests.web.test_ozon_full_cache import (
    FullCacheTests,
    InboundReuseTests,
    ScopedReportCacheTests,
    SettingsCacheTests,
    WarehouseCacheTests,
)
from tests.web.test_ozon_target_price import TargetPriceTests

dsn = os.environ["OZON15_PG"]
address = urlsplit(dsn)
assert address.hostname == "127.0.0.1" and address.port is not None and address.port != 5432
load = unittest.defaultTestLoader
cases = [
    *load.loadTestsFromTestCase(OrderStateTests),
    *load.loadTestsFromTestCase(ScopedReportCacheTests),
    *load.loadTestsFromTestCase(TurnoverTests),
    *load.loadTestsFromTestCase(TargetPriceTests),
    FullCacheTests("test_order_status_invalidates_cached_report"),
    *load.loadTestsFromTestCase(WarehouseCacheTests),
    *load.loadTestsFromTestCase(InboundReuseTests),
    *load.loadTestsFromTestCase(SettingsCacheTests),
    OzonCatalogTests("test_build_addresses_stock_and_preserves_inbound_aliases"),
    OzonCatalogTests("test_addressed_catalog_large_and_empty"),
]


class PostgresSuite(unittest.TestSuite):
    def run(self, result, debug=False):
        with psycopg.connect(dsn, autocommit=True) as admin:
            for index, case in enumerate(self, 1):
                name = f"stage18_test_{index}"
                admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
                type(case).database_url = urlunsplit(
                    address._replace(scheme="postgresql+psycopg", path="/" + name)
                )
                try:
                    case(result)
                finally:
                    admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))
        return result


result = unittest.TextTestRunner(verbosity=2).run(PostgresSuite(cases))
raise SystemExit(0 if result.wasSuccessful() else 1)
