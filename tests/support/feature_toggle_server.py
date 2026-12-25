import argparse
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import uvicorn
from fastapi import FastAPI
from sqlalchemy import insert

from app.config import settings
from app.dto.identity import CreateUserCommand, PasswordHashRequest, UserActiveChange
from app.dto.inbound_supplies import InboundItem, InboundSupply
from app.dto.stores import Store
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_resources import AsyncResources
from app.infrastructure.database import database_for_path
from app.infrastructure.orm import (
    InboundSupplySnapshotRecord,
    MarketplaceStockRecord,
    OrmBase,
    StockItemRecord,
    UnitEconomicsYandexSourceValueRecord,
    YandexStorefrontPriceRecord,
)
from app.repositories import core, unit_economics_yandex
from app.repositories import schema as schema


def seed_yandex_economics() -> None:
    store, article = "rimili", "ym-e2e-sku"
    now = datetime.now(UTC).isoformat()
    sold_day, zero_day = "2026-10-01", "2026-10-02"
    unit_economics_yandex.save_daily(
        store,
        "orders",
        [{"article": article, "day": sold_day, "orders_count": 2, "orders_amount": 1800}],
        sold_day,
        sold_day,
        now,
    )
    unit_economics_yandex.save_daily(store, "orders", [], zero_day, zero_day, now)
    unit_economics_yandex.save_advertising_day(
        store,
        [{"article": article, "day": sold_day, "spend": 24, "impressions": 50, "clicks": 3}],
        sold_day,
        now,
    )
    unit_economics_yandex.save_advertising_day(store, [], zero_day, now)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--ui-origin", required=True)
    parser.add_argument("--api-origin")
    options = parser.parse_args()
    object.__setattr__(settings, "database_url", None)
    object.__setattr__(settings, "log_file", None)
    object.__setattr__(settings, "ui_origin", options.ui_origin)
    object.__setattr__(settings, "legacy_origin", options.api_origin or f"http://localhost:{options.port}")
    object.__setattr__(settings, "session_cookie_secure", False)
    object.__setattr__(settings, "economics_preview_enabled", True)

    from app import container as assembly
    from app.core.feature_toggles import FEATURE_TOGGLES, FeatureToggleDefinition
    from app.core.stores import STORES
    from app.main import create_app

    registry = replace(
        FEATURE_TOGGLES,
        definitions=(
            *FEATURE_TOGGLES.definitions,
            FeatureToggleDefinition(
                key="alpha", name="Alpha", description="Тестовое описание", page="Остатки"
            ),
        ),
    )

    with TemporaryDirectory(prefix="checkstock-feature-toggles-e2e-") as directory:
        path = Path(directory) / "checkstock.sqlite"
        database = database_for_path(path)
        with database.engine.begin() as connection:
            OrmBase.metadata.create_all(connection)
            connection.execute(
                insert(table_for(StockItemRecord)).values(
                    marketplace="OZON",
                    store_slug="test-ozon",
                    article="QA / 16",
                    name="Термокружка QA",
                    barcode="46010001",
                    mp_sku="16",
                    mp_product_id="16",
                    image_url="/static/images/favicon.svg",
                )
            )
            sku = {"store_slug": "rimili", "marketplace": "YANDEX MARKET", "article": "ym-e2e-sku"}
            connection.execute(
                insert(table_for(StockItemRecord)).values(**sku, name="Тестовый товар ЯМ", barcode="46010001")
            )
            connection.execute(
                insert(table_for(MarketplaceStockRecord)).values(**sku, scheme="fbo", quantity=5)
            )
            connection.execute(
                insert(table_for(UnitEconomicsYandexSourceValueRecord)).values(
                    store_slug=sku["store_slug"],
                    article=sku["article"],
                    purchase_price=120,
                    fulfillment_cost=25,
                    goal_day=0,
                    source_sheet_id=1,
                    source_sheet_title="Тест ЯМ",
                    source_row=1,
                    synced_at=datetime.now(UTC).isoformat(),
                )
            )
            connection.execute(
                insert(table_for(YandexStorefrontPriceRecord)).values(
                    store_slug=sku["store_slug"],
                    article=sku["article"],
                    seller_price=1000,
                    buyer_price=850,
                    spp_percent=10,
                    status="ok",
                    target_json="{}",
                    checked_at="2026-10-01T09:00:00Z",
                    price_checked_at="2026-10-01T09:00:00Z",
                )
            )
            supplies = (
                InboundSupply(
                    key="e2e-1",
                    supply_id="e2e-1",
                    status="VALIDATED",
                    status_label="Согласовано",
                    stage="planned",
                    items=(InboundItem(article=sku["article"], quantity=5),),
                ),
                InboundSupply(
                    key="e2e-2",
                    supply_id="e2e-2",
                    status="VALIDATED",
                    status_label="Согласовано",
                    stage="planned",
                    unavailable=True,
                    items=(InboundItem(article=sku["article"], quantity=3),),
                ),
            )
            connection.execute(
                insert(table_for(InboundSupplySnapshotRecord)).values(
                    store_slug=sku["store_slug"],
                    marketplace=sku["marketplace"],
                    status="partial",
                    last_success=datetime.now(UTC).isoformat(),
                    payload_json=json.dumps(
                        [item.model_dump(mode="json", exclude_computed_fields=True) for item in supplies]
                    ),
                )
            )
        app_container = assembly.ApplicationContainer(lambda: path)
        password_hash = app_container.passwords.hash(
            PasswordHashRequest.model_validate({"password": "feature-test-password"})
        ).root
        accounts = (
            ("admin", "Администратор"),
            ("a", "Пользователь A"),
            ("b", "Пользователь B"),
            ("inactive", "Пользователь 4"),
        )
        for login, name in accounts:
            app_container.identity.create_user(
                CreateUserCommand(
                    login=login, full_name=name, password_hash=password_hash, created_at=datetime.now(UTC)
                )
            )
        app_container.identity.set_active(UserActiveChange(user_id=4, is_active=False))
        app = create_app(app_container)

        @asynccontextmanager
        async def lifespan(application: FastAPI) -> AsyncIterator[None]:
            async with AsyncResources(database=AsyncDatabase(url="", path=path)) as resources:
                application.state.async_resources = resources
                yield

        app.router.lifespan_context = lifespan
        try:
            with (
                patch.object(assembly, "FEATURE_TOGGLES", registry),
                patch.object(core, "DB_PATH", path),
                patch(
                    "app.infrastructure.ozon_analytics_repository.tokens.has_performance_credentials",
                    return_value=False,
                ),
                patch.dict(
                    STORES,
                    {
                        "qa-warehouse-2": Store(name="Склад QA", color="#3A86FF", initials="QA", text="#fff"),
                        "test-ozon": Store(name="Тестовый Ozon", color="#E63946", initials="OZ", text="#fff"),
                        "rimili": Store(
                            name="Тестовый Яндекс Маркет", color="#E63946", initials="ЯМ", text="#fff"
                        ),
                    },
                    clear=True,
                ),
            ):
                seed_yandex_economics()
                uvicorn.run(app, host="127.0.0.1", port=options.port)
        finally:
            database.dispose()


if __name__ == "__main__":
    main()
