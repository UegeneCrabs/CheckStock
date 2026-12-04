from typing import cast

from sqlalchemy import Table, text
from sqlalchemy.schema import CreateIndex

from app.core.constants import LOCKS, OZON_API_LIMITS, OZON_ORDERS, YANDEX_ECONOMICS, DatabaseDialect
from app.infrastructure.database import Database
from app.infrastructure.orm import SalesOrderLineRecord
from app.infrastructure.ozon_limits_orm import OzonPerformanceBudgetRecord
from app.infrastructure.yandex_economics_orm import yandex_economics_daily, yandex_economics_sources


def ensure_background_indexes(database: Database) -> None:
    names = {
        OZON_ORDERS.pending_index,
        OZON_API_LIMITS.budget_store_time_index,
        YANDEX_ECONOMICS.day_sources_index,
        YANDEX_ECONOMICS.daily_index,
    }
    indexes = tuple(
        index
        for table in (
            cast(Table, SalesOrderLineRecord.__table__),
            cast(Table, OzonPerformanceBudgetRecord.__table__),
            yandex_economics_daily,
            yandex_economics_sources,
        )
        for index in table.indexes
        if index.name in names
    )
    if database.dialect_name != DatabaseDialect.POSTGRESQL:
        with database.engine.begin() as connection:
            for index in indexes:
                index.create(connection, checkfirst=True)
        return
    with database.engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.execute(
            text("SELECT pg_advisory_lock(hashtext(:name))"), {"name": LOCKS.background_indexes_name}
        )
        try:
            for index in indexes:
                valid = connection.execute(
                    text("SELECT i.indisvalid FROM pg_index i WHERE i.indexrelid=to_regclass(:name)"),
                    {"name": index.name},
                ).scalar_one_or_none()
                if valid:
                    continue
                if valid is False:
                    connection.exec_driver_sql(f'DROP INDEX CONCURRENTLY IF EXISTS "{index.name}"')
                statement = str(CreateIndex(index, if_not_exists=True).compile(dialect=connection.dialect))
                connection.exec_driver_sql(
                    statement.replace(
                        "CREATE INDEX IF NOT EXISTS", "CREATE INDEX CONCURRENTLY IF NOT EXISTS", 1
                    )
                )
        finally:
            connection.execute(
                text("SELECT pg_advisory_unlock(hashtext(:name))"), {"name": LOCKS.background_indexes_name}
            )
