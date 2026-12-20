import argparse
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
from app.dto.stores import Store
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.async_resources import AsyncResources
from app.infrastructure.database import database_for_path
from app.infrastructure.orm import MarketplaceStockRecord, OrmBase, StockItemRecord
from app.repositories import core
from app.repositories import schema as schema


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--ui-origin", required=True)
    options = parser.parse_args()
    object.__setattr__(settings, "database_url", None)
    object.__setattr__(settings, "log_file", None)
    object.__setattr__(settings, "ui_origin", options.ui_origin)
    object.__setattr__(settings, "session_cookie_secure", False)
    object.__setattr__(settings, "economics_preview_enabled", True)

    from app import container as assembly
    from app.core.feature_toggles import FEATURE_TOGGLES, FeatureToggleDefinition
    from app.core.stores import STORES
    from app.main import create_app
    from app.web.routers import ui_auth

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
                )
            )
            sku = {"store_slug": "rimili", "marketplace": "YANDEX MARKET", "article": "ym-e2e-sku"}
            connection.execute(
                insert(table_for(StockItemRecord)).values(**sku, name="Тестовый товар ЯМ", barcode="46010001")
            )
            connection.execute(
                insert(table_for(MarketplaceStockRecord)).values(**sku, scheme="fbo", quantity=5)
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
                patch.object(ui_auth, "LOCAL_UI_ORIGIN", options.ui_origin),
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
                uvicorn.run(app, host="127.0.0.1", port=options.port)
        finally:
            database.dispose()


if __name__ == "__main__":
    main()
