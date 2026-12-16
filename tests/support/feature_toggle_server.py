import argparse
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import uvicorn
from fastapi import FastAPI

from app.config import settings
from app.dto.identity import CreateUserCommand, PasswordHashRequest, UserActiveChange
from app.infrastructure.async_database import AsyncDatabase
from app.infrastructure.async_resources import AsyncResources
from app.infrastructure.database import database_for_path
from app.infrastructure.orm import OrmBase
from app.repositories import schema as schema


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    options = parser.parse_args()
    object.__setattr__(settings, "database_url", None)
    object.__setattr__(settings, "log_file", None)
    assert settings.ui_origin == os.environ["CHECKSTOCK_UI_ORIGIN"]

    from app import container as assembly
    from app.core.constants import FEATURE_TOGGLES, FeatureToggleDefinition
    from app.main import create_app

    registry = replace(
        FEATURE_TOGGLES,
        definitions=(
            FeatureToggleDefinition(
                key="alpha", name="Alpha", description="Тестовое описание", page="Остатки"
            ),
        ),
    )

    with TemporaryDirectory(prefix="checkstock-feature-toggles-e2e-") as directory:
        path = Path(directory) / "checkstock.sqlite"
        database = database_for_path(path)
        OrmBase.metadata.create_all(database.engine)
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
            with patch.object(assembly, "FEATURE_TOGGLES", registry):
                uvicorn.run(app, host="127.0.0.1", port=options.port)
        finally:
            database.dispose()


if __name__ == "__main__":
    main()
