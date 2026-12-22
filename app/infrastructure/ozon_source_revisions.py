from enum import StrEnum

from sqlalchemy import Connection, Engine, inspect, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.constants import OZON_CALENDAR, DatabaseDialect, Marketplace
from app.infrastructure.async_database import AsyncDatabase, table_for
from app.infrastructure.orm import StockItemRecord
from app.infrastructure.ozon_cabinet_orm import OzonSourceRevisionRecord

HISTORY_SOURCES = (
    "stock_items",
    "marketplace_stock_daily_history",
    "fulfillment_stock_daily_history",
    "ozon_prices_daily",
    "ozon_analytics_funnel_daily",
    "sales_order_lines",
    "sales_sync_state",
    "ozon_order_days",
    "economics_source_days",
    "ozon_fbo_handoff",
    "ozon_buyout_daily",
    "ozon_margin_daily",
    "ozon_storage_daily",
    "ozon_storage_runs",
    OZON_CALENDAR.records_table,
    "ozon_advertising_source_windows",
)
PROFIT_SOURCES = (
    *(source for source in HISTORY_SOURCES if source != "ozon_analytics_funnel_daily"),
    "ff_stock",
    "mp_stock",
    "mp_warehouse_stock",
    "fulfillments",
    "ozon_prices_current",
    "ozon_fbo_commissions_current",
    "ozon_logistics_daily",
    "ozon_logistics_runs",
    "ozon_buyout_runs",
    "ozon_advertising_daily_facts",
    "ozon_cabinet_settings",
    "unit_economics_1c_source_values",
    "unit_economics_1c_product_settings",
    "unit_economics_1c_product_classifications",
    "unit_economics_1c_product_reputation",
    "unit_economics_product_comments",
    "catalog_barcodes",
    "catalog_article_aliases",
)
PROCUREMENT_SOURCES = (
    *PROFIT_SOURCES,
    "ozon_fbo_commissions_daily",
    "ozon_procurement_prices",
    "ozon_procurement_daily",
    "ozon_procurement_recovery",
)
TRACKED_SOURCES = tuple(sorted(set(HISTORY_SOURCES) | set(PROCUREMENT_SOURCES)))
REVISION_TABLE = OzonSourceRevisionRecord.__tablename__
SCHEMA_MARKER = "__policy__"
SCHEMA_VERSION = 3
GLOBAL_SCOPE = ""
CATALOG = StockItemRecord.__tablename__


class RevisionReport(StrEnum):
    HISTORY = "history"
    PROFIT = "profit"
    PROCUREMENT = "procurement"


def _scope(fields: tuple[str, ...]) -> str:
    if "stock_item_id" in fields and "store_slug" not in fields:
        return "catalog"
    if "store_slug" not in fields:
        return "global"
    if "marketplace" in fields:
        return "marketplace"
    return "store"


def _name(source: str, action: str) -> str:
    return f"ozrev_{source}_{action}"


def _sqlite_scopes(mode: str, rows: tuple[str, ...]) -> str:
    parts = []
    for row in rows:
        match mode:
            case "catalog":
                part = (
                    f"SELECT store_slug AS affected_store FROM {CATALOG} "
                    f"WHERE id = {row}.stock_item_id AND marketplace = '{Marketplace.OZON}'"
                )
            case "marketplace":
                part = (
                    f"SELECT {row}.store_slug AS affected_store "
                    f"WHERE {row}.marketplace = '{Marketplace.OZON}'"
                )
            case "store":
                part = f"SELECT {row}.store_slug AS affected_store"
            case _:
                part = f"SELECT '{GLOBAL_SCOPE}' AS affected_store"
        parts.append(part)
    return " UNION ".join(parts)


def _sqlite_triggers(connection: Connection, source: str, fields: tuple[str, ...]) -> None:
    mode = _scope(fields)
    for action, rows in (("insert", ("NEW",)), ("delete", ("OLD",)), ("update", ("NEW", "OLD"))):
        scopes = _sqlite_scopes(mode, rows)
        changed = " OR ".join(f'OLD."{col}" IS NOT NEW."{col}"' for col in fields)
        guard = f"WHEN ({changed})" if action == "update" else ""
        name = _name(source, action)
        connection.exec_driver_sql(f"DROP TRIGGER IF EXISTS {name}")
        connection.exec_driver_sql(f"""
            CREATE TRIGGER {name}
            AFTER {action} ON {source}
            {guard}
            BEGIN
                INSERT INTO {REVISION_TABLE} (store_slug, source, version)
                SELECT affected_store, '{source}', 1 FROM ({scopes}) AS changed
                WHERE affected_store IS NOT NULL
                ON CONFLICT (source, store_slug) DO UPDATE SET version = version + 1;
            END
        """)


def _postgresql_function(connection: Connection) -> None:
    connection.exec_driver_sql(f"""
        CREATE OR REPLACE FUNCTION ozon_cache_capture_change() RETURNS trigger
        LANGUAGE plpgsql
        AS $ozon_cache$
        DECLARE
            affected text;
            scope_sql text;
            scopes text := '';
            relation text;
        BEGIN
            IF TG_OP = 'TRUNCATE' THEN
                scopes := 'SELECT ' || quote_literal('{GLOBAL_SCOPE}') || ' AS store_slug';
            ELSE
                FOREACH relation IN ARRAY ARRAY['oz_old', 'oz_new'] LOOP
                    IF (TG_OP = 'INSERT' AND relation = 'oz_old')
                       OR (TG_OP = 'DELETE' AND relation = 'oz_new') THEN
                        CONTINUE;
                    END IF;
                    affected := quote_ident(relation) || ' r';
                    IF TG_ARGV[0] = 'catalog' THEN
                        scope_sql := 'SELECT s.store_slug FROM ' || affected ||
                            ' JOIN {CATALOG} s ON s.id = r.stock_item_id WHERE s.marketplace = ' ||
                            quote_literal('{Marketplace.OZON}');
                    ELSIF TG_ARGV[0] = 'marketplace' THEN
                        scope_sql := 'SELECT r.store_slug FROM ' || affected ||
                            ' WHERE r.marketplace = ' || quote_literal('{Marketplace.OZON}');
                    ELSIF TG_ARGV[0] = 'global' THEN
                        scope_sql := 'SELECT ' || quote_literal('{GLOBAL_SCOPE}') ||
                             ' AS store_slug WHERE EXISTS (SELECT 1 FROM ' || affected || ')';
                    ELSE
                        scope_sql := 'SELECT r.store_slug FROM ' || affected;
                    END IF;
                    scopes := CASE WHEN scopes = '' THEN scope_sql ELSE scopes || ' UNION ' || scope_sql END;
                END LOOP;
            END IF;
            EXECUTE 'INSERT INTO {REVISION_TABLE} (store_slug, source, version) ' ||
                'SELECT DISTINCT store_slug, ' || quote_literal(TG_TABLE_NAME) ||
                ', 1 FROM (' || scopes || ') affected WHERE store_slug IS NOT NULL ORDER BY store_slug ' ||
                'ON CONFLICT (source, store_slug) DO UPDATE SET version = {REVISION_TABLE}.version + 1';
            RETURN NULL;
        END;
        $ozon_cache$
    """)


def _postgresql_triggers(connection: Connection, source: str, mode: str) -> None:
    for action, transition in (
        ("insert", "REFERENCING NEW TABLE AS oz_new"),
        ("delete", "REFERENCING OLD TABLE AS oz_old"),
        ("update", "REFERENCING OLD TABLE AS oz_old NEW TABLE AS oz_new"),
        ("truncate", ""),
    ):
        name = _name(source, action)
        connection.exec_driver_sql(f"DROP TRIGGER IF EXISTS {name} ON {source}")
        connection.exec_driver_sql(
            f"CREATE TRIGGER {name} AFTER {action} ON {source} {transition} "
            f"FOR EACH STATEMENT EXECUTE FUNCTION ozon_cache_capture_change('{mode}')"
        )


def _trigger_set_complete(connection: Connection) -> bool:
    postgres = connection.dialect.name == DatabaseDialect.POSTGRESQL
    actions = ("insert", "delete", "update", "truncate") if postgres else ("insert", "delete", "update")
    if postgres:
        statement = """
            SELECT t.tgname FROM pg_trigger t
            JOIN pg_class c ON c.oid = t.tgrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = current_schema() AND t.tgenabled IN ('O', 'A')
        """
    else:
        statement = "SELECT name FROM sqlite_schema WHERE type = 'trigger'"
    existing: frozenset[str] = frozenset(connection.exec_driver_sql(statement).scalars())
    return all(_name(source, action) in existing for source in TRACKED_SOURCES for action in actions)


def migrate_source_revisions(engine: Engine) -> None:
    revisions = table_for(OzonSourceRevisionRecord)
    with engine.begin() as connection:
        postgres = connection.dialect.name == DatabaseDialect.POSTGRESQL
        if postgres:
            connection.exec_driver_sql(
                "SELECT pg_advisory_xact_lock(hashtext('ozon_source_revision_schema'))"
            )
        else:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
        revisions.create(connection, checkfirst=True)
        version = connection.scalar(select(revisions.c.version).where(revisions.c.source == SCHEMA_MARKER))
        if version == SCHEMA_VERSION and _trigger_set_complete(connection):
            return
        if postgres:
            _postgresql_function(connection)
        columns = inspect(connection).get_multi_columns(filter_names=TRACKED_SOURCES)
        for source in TRACKED_SOURCES:
            fields = tuple(field["name"] for field in columns[(None, source)])
            if postgres:
                _postgresql_triggers(connection, source, _scope(fields))
            else:
                _sqlite_triggers(connection, source, fields)
        if version is not None:
            for source in TRACKED_SOURCES:
                connection.exec_driver_sql(
                    f"INSERT INTO {REVISION_TABLE} (store_slug, source, version) "
                    f"VALUES ('{GLOBAL_SCOPE}', '{source}', 1) "
                    f"ON CONFLICT (source, store_slug) DO UPDATE SET version = {REVISION_TABLE}.version + 1"
                )
        connection.execute(revisions.delete().where(revisions.c.source == SCHEMA_MARKER))
        connection.execute(
            revisions.insert().values(store_slug=GLOBAL_SCOPE, source=SCHEMA_MARKER, version=SCHEMA_VERSION)
        )


async def source_revisions_ready(database: AsyncDatabase) -> bool:
    revisions = table_for(OzonSourceRevisionRecord)
    try:
        async with database.transaction() as connection:
            present = await connection.run_sync(lambda sync: inspect(sync).has_table(REVISION_TABLE))
            if not present:
                return False
            version = await connection.scalar(
                select(revisions.c.version).where(revisions.c.source == SCHEMA_MARKER)
            )
            return version == SCHEMA_VERSION and await connection.run_sync(_trigger_set_complete)
    except SQLAlchemyError:
        return False
