"""Load the complete Stage 18 Ozon control snapshot into empty PostgreSQL."""

import argparse
import asyncio
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

import psycopg
from psycopg import sql
from sqlalchemy import create_engine, inspect

from app.core.constants import AdvertisingState
from app.dto.ozon_advertising import AdvertisingSourceStatus
from app.infrastructure.orm import OrmBase
from app.infrastructure.ozon_article_daily_repository import open_article_repository
from app.ozon.advertising_article_days import article_days
from app.repositories import schema as schema

TABLES = set(
    """
catalog_barcodes catalog_article_aliases stock_items ff_stock mp_stock mp_warehouse_stock
fulfillments fulfillment_stock_daily_history marketplace_stock_daily_history sales_order_lines
sales_sync_state sync_health sync_job_states sync_job_settings inbound_supply_snapshots economics_daily
economics_source_days product_dimensions unit_economics_product_comments failed_logistics_shipments ephemerides
""".split()
)
MARKET_FILTERS = {
    "sales_order_lines",
    "economics_daily",
    "marketplace_stock_daily_history",
    "economics_source_days",
}


def loopback_dsn() -> str:
    dsn = os.environ["OZON_STAGE17_TEST_DSN"]
    url = urlsplit(dsn)
    if url.scheme != "postgresql" or url.hostname != "127.0.0.1" or url.port in (None, 5432):
        raise ValueError("An isolated loopback PostgreSQL instance on a dedicated port is required")
    return dsn


def open_sample(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def populate(sample: Path, dsn: str) -> None:
    engine = create_engine(dsn.replace("postgresql://", "postgresql+psycopg://", 1))
    try:
        if inspect(engine).get_table_names():
            raise ValueError("The test database must be empty")
        OrmBase.metadata.create_all(engine)
    finally:
        engine.dispose()

    with closing(open_sample(sample)) as source, psycopg.connect(dsn) as target:
        target.execute("SET session_replication_role=replica")
        present = {row[0] for row in source.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for name in sorted(present & OrmBase.metadata.tables.keys()):
            if name == "ozon_cache_source_revisions":
                continue
            if name not in TABLES and not name.startswith(("ozon_", "unit_economics_1c_")):
                continue
            available = {row[1] for row in source.execute(f'PRAGMA table_info("{name}")')}
            fields = [
                column.name for column in OrmBase.metadata.tables[name].columns if column.name in available
            ]
            columns = ", ".join(f'"{field}"' for field in fields)
            predicate = (
                " WHERE marketplace='OZON'" if name in MARKET_FILTERS and "marketplace" in fields else ""
            )
            statement = sql.SQL("COPY {} ({}) FROM STDIN").format(
                sql.Identifier(name), sql.SQL(", ").join(map(sql.Identifier, fields))
            )
            with target.cursor().copy(statement) as copy:
                for row in source.execute(f'SELECT {columns} FROM "{name}"{predicate}'):
                    copy.write_row(row)
        target.commit()
        target.autocommit = True
        target.execute("ANALYZE")


async def populate_sidecar(sample: Path, output: Path) -> None:
    with closing(open_sample(sample)) as source:
        rows = source.execute(
            "SELECT payload FROM ozon_advertising_source_windows "
            "WHERE source IN ('all_products','cpc') AND period_from<=? AND period_to>=?",
            ("2026-11-26", "2026-10-01"),
        ).fetchall()
    states = [AdvertisingSourceStatus.model_validate_json(payload) for (payload,) in rows]
    recorded = 0
    async with open_article_repository(output) as repo:
        for state in sorted(
            states, key=lambda value: value.snapshot.synced_at if value.snapshot else value.attempted_at
        ):
            if state.state != AdvertisingState.READY or not state.snapshot or state.period.end.day % 3 == 0:
                continue
            try:
                days = article_days(state.snapshot)
            except ValueError:
                continue
            for day in days:
                if day.context is not None:
                    await repo.record(state.store_slug, state.source, day.day, state.snapshot.synced_at, day)
                    recorded += 1
    print(f"Recorded {recorded} advertising fixture rows")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", required=True, type=Path)
    parser.add_argument("--sidecar", required=True, type=Path)
    args = parser.parse_args()
    if args.sidecar.exists():
        parser.error("--sidecar must name a new file")
    populate(args.sample, loopback_dsn())
    asyncio.run(populate_sidecar(args.sample, args.sidecar))


if __name__ == "__main__":
    main()
