import ast
from datetime import UTC, datetime

from sqlalchemy import and_, inspect, or_, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.schema import CreateIndex

from app.core.constants import OZON_PRICE_CHANGE_PENDING, DatabaseDialect, OzonPriceChangeState
from app.infrastructure import daily_economics_orm as daily_economics_orm
from app.infrastructure import economics_coverage_orm as economics_coverage_orm
from app.infrastructure import ephemerides_orm as ephemerides_orm
from app.infrastructure import fbo_stock_orm as fbo_stock_orm
from app.infrastructure import feature_toggles_orm as feature_toggles_orm
from app.infrastructure import google_week_orm as google_week_orm
from app.infrastructure import ozon_advertising_orm as ozon_advertising_orm
from app.infrastructure import ozon_analytics_orm as ozon_analytics_orm
from app.infrastructure import ozon_cabinet_orm as ozon_cabinet_orm
from app.infrastructure import ozon_commissions_orm as ozon_commissions_orm
from app.infrastructure import ozon_limits_orm as ozon_limits_orm
from app.infrastructure import ozon_logistics_orm as ozon_logistics_orm
from app.infrastructure import ozon_margin_orm as ozon_margin_orm
from app.infrastructure import ozon_price_changes_orm as ozon_price_changes_orm
from app.infrastructure import ozon_prices_orm as ozon_prices_orm
from app.infrastructure import ozon_procurement_orm as ozon_procurement_orm
from app.infrastructure import ozon_promotion_entry_orm as ozon_promotion_entry_orm
from app.infrastructure import ozon_storage_orm as ozon_storage_orm
from app.infrastructure import wb_standard_costs_orm as wb_standard_costs_orm
from app.infrastructure import yandex_analytics_orm as yandex_analytics_orm
from app.infrastructure import yandex_economics_orm as yandex_economics_orm
from app.infrastructure.background_indexes import ensure_background_indexes
from app.infrastructure.database import Database, DatabaseConnection, database_for_path
from app.infrastructure.orm import FulfillmentRecord, OrmBase, StockItemRecord
from app.infrastructure.ozon_source_revisions import migrate_source_revisions
from app.repositories import core, yandex_assortment
from app.repositories.analyzer_notes_migration import migrate_analyzer_daily_notes
from app.repositories.ozon_warehouse_migration import migrate_order_warehouses
from app.repositories.retired_reports_migration import retire_report_tables
from app.repositories.seed_data import FULFILLMENTS, STOCK_ITEMS
from app.repositories.stock_sheet_export import MARKETPLACES


def init_db() -> None:
    database = database_for_path(core.DB_PATH)
    from app.repositories.identity_migration import retire_access_control

    retire_access_control(database)
    migrate_analyzer_daily_notes(database)
    retire_report_tables(database)
    _preserve_legacy_wb_funnel_daily_orders(database)
    target_table_was_rebuilt = _prepare_stock_sheet_export_target_migration(database)
    OrmBase.metadata.create_all(database.engine)
    _migrate_inbound_version(database)
    _migrate_ozon_price_change_reservations(database)
    migrate_order_warehouses(database)
    _migrate_ozon_funnel_metrics(database)
    ensure_background_indexes(database)
    _migrate_ephemerides_applied_goals(database)
    _migrate_marketplace_warehouse_quantities(database)
    _migrate_wb_hourly_spp_percent(database)
    _migrate_wb_hourly_turnover(database)
    _index_wb_hourly_report(database)
    _migrate_project_sheet_export_urls(database)
    _migrate_project_sheet_export_orders_column(database)
    _migrate_project_sheet_export_fbo_columns(database)
    _migrate_stock_operation_item_purchase_price(database)
    _migrate_stock_operation_transit_batch(database)
    _migrate_stock_transit_kind(database)
    _migrate_manual_supply_note(database)
    _backfill_sync_job_runs(database)
    _migrate_yandex_sync_settings(database)
    _migrate_yandex_price_discounts(database)
    _migrate_yandex_daily_orders(database)
    _remove_legacy_catalog_product_exclusions(database)
    _remove_legacy_unit_economics(database)
    _migrate_unit_economics_1c_cabinet_settings(database)
    from app.repositories.yandex_economics_migration import migrate_company_commission

    migrate_company_commission(database)
    _migrate_unit_economics_1c_product_settings(database)
    _migrate_unit_economics_1c_source_values(database)
    _migrate_unit_economics_1c_daily_prices(database)
    _migrate_unit_economics_1c_product_categories(database)
    _migrate_unit_economics_1c_daily_advertising(database)
    _migrate_wb_funnel_daily_orders(database)
    if target_table_was_rebuilt:
        _finish_stock_sheet_export_target_migration(database)
    _backfill_stock_sheet_export_marketplace_urls(database)
    if database.dialect_name != "sqlite":
        _sync_yandex_assortment(database)
        migrate_source_revisions(database.engine)
        return
    with core.get_connection() as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        _migrate_stock_to_unified(connection)
        _migrate_ff_stock_marketplace(connection)
        _migrate_catalog_marketplace(connection)
        _migrate_operation_note(connection)
        _migrate_trash_checked(connection)
        _migrate_mp_updated_at(connection)
        _migrate_image_url(connection)
        _migrate_delivery_marketplace(connection)
        _migrate_activity_log_operation(connection)
        _migrate_manual_supply_store_slug(connection)
        connection.execute("PRAGMA optimize")
        connection.commit()

    _sync_yandex_assortment(database)
    migrate_source_revisions(database.engine)


def _migrate_inbound_version(database: Database) -> None:
    with core.WRITE_LOCK, database.connect() as connection:
        if connection.dialect_name == DatabaseDialect.SQLITE:
            connection.execute("BEGIN IMMEDIATE")
        if "payload_version" not in connection.column_names("inbound_supply_snapshots"):
            exists = "IF NOT EXISTS " if connection.dialect_name == DatabaseDialect.POSTGRESQL else ""
            connection.execute(
                f"ALTER TABLE inbound_supply_snapshots ADD COLUMN {exists}payload_version VARCHAR"
            )
        if connection.dialect_name == DatabaseDialect.SQLITE:
            connection.execute(
                """
                CREATE TRIGGER IF NOT EXISTS ozon_inbound_payload_insert
                AFTER INSERT ON inbound_supply_snapshots
                WHEN NEW.marketplace = 'OZON' AND NEW.payload_version IS NULL
                BEGIN
                    UPDATE inbound_supply_snapshots SET payload_version = lower(hex(randomblob(16)))
                    WHERE store_slug = NEW.store_slug AND marketplace = NEW.marketplace;
                END
                """
            )
            connection.execute(
                """
                CREATE TRIGGER IF NOT EXISTS ozon_inbound_payload_update
                AFTER UPDATE OF payload_json ON inbound_supply_snapshots
                WHEN NEW.marketplace = 'OZON' AND NEW.payload_version IS OLD.payload_version
                BEGIN
                    UPDATE inbound_supply_snapshots SET payload_version = lower(hex(randomblob(16)))
                    WHERE store_slug = NEW.store_slug AND marketplace = NEW.marketplace;
                END
                """
            )
        else:
            connection.execute(
                """
                CREATE OR REPLACE FUNCTION ozon_inbound_assign_payload_version()
                RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN
                    NEW.payload_version := replace(gen_random_uuid()::text, '-', '');
                    RETURN NEW;
                END;
                $$
                """
            )
            connection.execute(
                """
                CREATE OR REPLACE TRIGGER ozon_inbound_payload_insert
                BEFORE INSERT ON inbound_supply_snapshots
                FOR EACH ROW WHEN (NEW.marketplace = 'OZON' AND NEW.payload_version IS NULL)
                EXECUTE FUNCTION ozon_inbound_assign_payload_version()
                """
            )
            connection.execute(
                """
                CREATE OR REPLACE TRIGGER ozon_inbound_payload_update
                BEFORE UPDATE OF payload_json ON inbound_supply_snapshots
                FOR EACH ROW WHEN (
                    NEW.marketplace = 'OZON' AND NEW.payload_version IS NOT DISTINCT FROM OLD.payload_version
                )
                EXECUTE FUNCTION ozon_inbound_assign_payload_version()
                """
            )
        connection.commit()


def _migrate_ozon_price_change_reservations(database: Database) -> None:
    from app.application.ozon_price_recovery import verification_deadline
    from app.infrastructure.ozon_price_changes_repository import (
        CURRENT,
        JOURNAL,
        LEGACY,
        PROMOTIONS,
        price_operation,
    )

    postgres = database.dialect_name == DatabaseDialect.POSTGRESQL
    reservations = (
        select(JOURNAL)
        .join(LEGACY, LEGACY.c.operation_id == JOURNAL.c.id)
        .where(
            JOURNAL.c.state.in_(OZON_PRICE_CHANGE_PENDING),
            LEGACY.c.store_slug == JOURNAL.c.store_slug,
            LEGACY.c.article == JOURNAL.c.article,
            ~select(PROMOTIONS.c.id).where(PROMOTIONS.c.id == JOURNAL.c.id).exists(),
            ~select(CURRENT.c.operation_id)
            .where(
                or_(
                    CURRENT.c.operation_id == JOURNAL.c.id,
                    and_(
                        CURRENT.c.store_slug == JOURNAL.c.store_slug, CURRENT.c.article == JOURNAL.c.article
                    ),
                )
            )
            .exists(),
        )
        .with_for_update(of=(LEGACY, JOURNAL))
    )
    with core.WRITE_LOCK, database.engine.begin() as connection:
        if not postgres:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
        connection.execute(CreateIndex(ozon_price_changes_orm.RECOVERY_INDEX, if_not_exists=True))
        for row in connection.execute(reservations).mappings():
            try:
                operation = price_operation(row)
                deadline = verification_deadline(operation)
            except (ValueError, OverflowError):
                continue
            if deadline is None:
                if operation.state != OzonPriceChangeState.CHECKING:
                    continue
                deadline = operation.expires_at
            if deadline <= datetime.now(UTC):
                continue
            statement = postgres_insert(CURRENT) if postgres else sqlite_insert(CURRENT)
            connection.execute(
                statement.values(
                    store_slug=operation.request.store,
                    article=operation.request.article,
                    operation_id=str(operation.id),
                ).on_conflict_do_nothing()
            )


def _migrate_ozon_funnel_metrics(database: Database) -> None:
    table = "ozon_analytics_funnel_staging"
    with core.WRITE_LOCK, database.connect() as connection:
        if connection.dialect_name == DatabaseDialect.SQLITE:
            connection.execute("BEGIN IMMEDIATE")
        columns = connection.column_names(table)
        exists = "IF NOT EXISTS " if connection.dialect_name == DatabaseDialect.POSTGRESQL else ""
        for name, kind in (
            ("card_views", "INTEGER"),
            ("total_views", "INTEGER"),
            ("search_position", "FLOAT"),
            ("cart_conversion", "FLOAT"),
        ):
            if name not in columns:
                connection.execute(f"ALTER TABLE {table} ADD COLUMN {exists}{name} {kind}")
        connection.commit()


def _migrate_ephemerides_applied_goals(database: Database) -> None:
    with core.WRITE_LOCK, database.connect() as connection:
        table = "ephemerides_weekly_goals"
        if "applied_quantity" in connection.column_names(table):
            return
        if connection.dialect_name == DatabaseDialect.SQLITE:
            connection.execute("BEGIN IMMEDIATE")
            if "applied_quantity" not in connection.column_names(table):
                connection.execute("ALTER TABLE ephemerides_weekly_goals ADD COLUMN applied_quantity INTEGER")
        else:
            connection.execute(
                "ALTER TABLE ephemerides_weekly_goals ADD COLUMN IF NOT EXISTS applied_quantity INTEGER"
            )
        connection.commit()


def _migrate_marketplace_warehouse_quantities(database: Database) -> None:
    with core.WRITE_LOCK, database.connect() as connection:
        columns = connection.column_names("mp_warehouse_stock")
        exists = "IF NOT EXISTS " if connection.dialect_name == DatabaseDialect.POSTGRESQL else ""
        for column in ("available_for_order", "reserved"):
            if column not in columns:
                connection.execute(f"ALTER TABLE mp_warehouse_stock ADD COLUMN {exists}{column} INTEGER")
        connection.commit()


def _migrate_wb_hourly_spp_percent(database: Database) -> None:
    with core.WRITE_LOCK, database.connect() as connection:
        if "spp_percent" in connection.column_names("wb_hourly_prices"):
            return
        connection.execute("ALTER TABLE wb_hourly_prices ADD COLUMN spp_percent FLOAT")
        connection.commit()


def _migrate_wb_hourly_turnover(database: Database) -> None:
    with core.WRITE_LOCK, database.connect() as connection:
        columns = connection.column_names("wb_hourly_prices")
        if "orders_turnover_rub" not in columns:
            connection.execute("ALTER TABLE wb_hourly_prices ADD COLUMN orders_turnover_rub FLOAT")
        if "orders_turnover_updated_at" not in columns:
            connection.execute("ALTER TABLE wb_hourly_prices ADD COLUMN orders_turnover_updated_at VARCHAR")
        connection.commit()


def _index_wb_hourly_report(database: Database) -> None:
    with core.WRITE_LOCK, database.connect() as connection:
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_wb_hourly_prices_store_time "
            "ON wb_hourly_prices (store_slug, observed_at)"
        )
        connection.commit()


def _migrate_project_sheet_export_urls(database: Database) -> None:
    """Preserve a previously saved common URL when upgrading to marketplace destinations."""
    with core.WRITE_LOCK, database.connect() as connection:
        if "spreadsheet_url" in connection.column_names("project_sheet_export_targets"):
            return
        connection.execute(
            "ALTER TABLE project_sheet_export_targets ADD COLUMN spreadsheet_url TEXT NOT NULL DEFAULT ''"
        )
        connection.execute(
            """UPDATE project_sheet_export_targets
               SET spreadsheet_url = COALESCE(
                   (SELECT spreadsheet_url FROM project_sheet_export_settings WHERE id = 1), ''
               )"""
        )
        connection.commit()


def _migrate_project_sheet_export_orders_column(database: Database) -> None:
    with core.WRITE_LOCK, database.connect() as connection:
        if "orders_quantity_column" in connection.column_names("project_sheet_export_targets"):
            return
        connection.execute(
            "ALTER TABLE project_sheet_export_targets ADD COLUMN orders_quantity_column TEXT NOT NULL DEFAULT 'C'"
        )
        connection.commit()


def _migrate_project_sheet_export_fbo_columns(database: Database) -> None:
    with core.WRITE_LOCK, database.connect() as connection:
        columns = connection.column_names("project_sheet_export_targets")
        for name, default in (
            ("fbo_sheet_name", ""),
            ("fbo_to_customer_column", "J"),
            ("fbo_from_customer_column", "L"),
        ):
            if name not in columns:
                connection.execute(
                    f"ALTER TABLE project_sheet_export_targets ADD COLUMN {name} TEXT NOT NULL DEFAULT '{default}'"
                )
        connection.commit()


def _sync_yandex_assortment(database: Database) -> None:
    active = yandex_assortment.load_active_products()
    with core.WRITE_LOCK, database.connect() as connection:
        yandex_assortment.refresh(connection, active, datetime.now(UTC).isoformat())
        connection.commit()


def _migrate_yandex_price_discounts(database: Database) -> None:
    from app.yandex.price_calculation import discount_percent, paired_at

    with core.WRITE_LOCK, database.connect() as connection:
        columns = connection.column_names("yandex_storefront_prices")
        additions = {
            "buyer_seller_price": "FLOAT",
            "pay_price": "FLOAT",
            "pay_checked_at": "TEXT",
            "pay_seller_price": "FLOAT",
            "pay_buyer_price": "FLOAT",
            "spp_percent": "FLOAT",
            "spp_checked_at": "TEXT",
            "pay_discount_percent": "FLOAT",
            "pay_discount_checked_at": "TEXT",
        }
        for name, kind in additions.items():
            if name not in columns:
                connection.execute(f"ALTER TABLE yandex_storefront_prices ADD COLUMN {name} {kind}")
        # Legacy rows have no seller snapshot. Only backfill an ordered, recent pair;
        # a later seller refresh may already belong to a different price.
        if "spp_percent" not in columns:
            for raw in connection.execute("SELECT * FROM yandex_storefront_prices").fetchall():
                row = dict(raw)
                percent = discount_percent(row["seller_price"], row["buyer_price"])
                if percent is not None and paired_at(row["seller_checked_at"], row["price_checked_at"]):
                    connection.execute(
                        "UPDATE yandex_storefront_prices SET spp_percent=?, spp_checked_at=?, buyer_seller_price=? WHERE store_slug=? AND article=?",
                        (
                            percent,
                            row["price_checked_at"],
                            row["seller_price"],
                            row["store_slug"],
                            row["article"],
                        ),
                    )
        connection.commit()


def _migrate_yandex_daily_orders(database: Database) -> None:
    from app.repositories.unit_economics_yandex import migrate_order_snapshot

    with core.WRITE_LOCK, database.connect() as connection:
        for row in connection.execute(
            "SELECT * FROM unit_economics_yandex_snapshots WHERE source='orders'"
        ).fetchall():
            migrate_order_snapshot(connection, dict(row))
        connection.commit()


def _migrate_yandex_sync_settings(database: Database) -> None:
    """Preserve the combined job's switches without overriding independent settings."""
    with database.connect() as connection:
        for name in ("yandex_orders_sync", "yandex_reputation_sync", "yandex_advertising_sync"):
            connection.execute(
                """
                INSERT INTO sync_job_settings (name, store_slug, marketplace, enabled, updated_at)
                SELECT ?, store_slug, marketplace, enabled, updated_at
                  FROM sync_job_settings WHERE name = 'yandex_unit_economics_sync'
                ON CONFLICT(name, store_slug, marketplace) DO NOTHING
                """,
                (name,),
            )
        for name in ("yandex_buyout_sync", "yandex_orders_previous_day_close_00_msk"):
            connection.execute(
                """
                INSERT INTO sync_job_settings (name, store_slug, marketplace, enabled, updated_at)
                SELECT ?, store_slug, marketplace, enabled, updated_at
                  FROM sync_job_settings WHERE name = 'yandex_orders_sync'
                ON CONFLICT(name, store_slug, marketplace) DO NOTHING
                """,
                (name,),
            )
        connection.commit()


def _migrate_stock_operation_item_purchase_price(database: Database) -> None:
    """Store the purchase price that was valid when a stock movement was recorded."""

    with database.connect() as connection:
        columns = connection.column_names("stock_operation_items")
        if columns and "purchase_price" not in columns:
            connection.execute("ALTER TABLE stock_operation_items ADD COLUMN purchase_price FLOAT")
        if columns and "purchase_price_recorded" not in columns:
            connection.execute(
                "ALTER TABLE stock_operation_items "
                "ADD COLUMN purchase_price_recorded INTEGER NOT NULL DEFAULT 0"
            )
        connection.commit()


def _migrate_stock_operation_transit_batch(database: Database) -> None:
    """Link new dispatch, receipt and cancellation operations to their transit batch."""

    with database.connect() as connection:
        columns = connection.column_names("stock_operations")
        if columns and "transit_batch_id" not in columns:
            connection.execute("ALTER TABLE stock_operations ADD COLUMN transit_batch_id INTEGER")
        connection.commit()


def _migrate_stock_transit_kind(database: Database) -> None:
    """Existing transit batches keep their FF-to-FF receipt behavior."""
    with database.connect() as connection:
        columns = connection.column_names("ff_transit_batches")
        if columns and "kind" not in columns:
            connection.execute(
                "ALTER TABLE ff_transit_batches ADD COLUMN kind VARCHAR NOT NULL DEFAULT 'ff_transfer'"
            )
        connection.commit()


def _migrate_manual_supply_note(database: Database) -> None:
    """Add a required explanatory note to manually planned supplies."""

    with database.connect() as connection:
        columns = connection.column_names("manual_supplies")
        if columns and "note" not in columns:
            connection.execute("ALTER TABLE manual_supplies ADD COLUMN note TEXT NOT NULL DEFAULT ''")
        connection.commit()


def _backfill_sync_job_runs(database: Database) -> None:
    """Preserve the last pre-history state as the first visible run."""

    with database.connect() as connection:
        connection.execute(
            """
            INSERT INTO sync_job_runs (
                id, name, trigger, status, started_at, finished_at, duration_ms, error
            )
            SELECT 'legacy:' || state.name || ':' || state.last_started_at,
                   state.name,
                   COALESCE(state.last_trigger, 'scheduled'),
                   COALESCE(state.status, 'running'),
                   state.last_started_at,
                   state.last_finished_at,
                   state.duration_ms,
                   state.error
              FROM sync_job_states state
             WHERE state.last_started_at IS NOT NULL
               AND NOT EXISTS (
                   SELECT 1
                     FROM sync_job_runs run
                    WHERE run.name = state.name
                      AND run.started_at = state.last_started_at
               )
            ON CONFLICT DO NOTHING
            """
        )
        connection.commit()


def _remove_legacy_catalog_product_exclusions(database: Database) -> None:
    """Remove the retired per-product catalog exclusion storage."""

    with database.connect() as connection:
        connection.execute("DROP TABLE IF EXISTS catalog_product_exclusions")
        connection.commit()


def _remove_legacy_unit_economics(database: Database) -> None:
    """Remove the retired unit-economics storage without changing current economics data."""

    with database.connect() as connection:
        connection.execute(
            "DELETE FROM sync_health WHERE scope IN ('unit_cost', 'unit_prices', 'unit_reference')"
        )
        for table in ("fulfillment_unit_rates", "wb_unit_metrics", "unit_costs"):
            connection.execute(f"DROP TABLE IF EXISTS {table}")
        connection.commit()


def _migrate_unit_economics_1c_cabinet_settings(database: Database) -> None:
    """Keep cabinet settings aligned with the current manual parameter set."""

    table_name = "unit_economics_1c_cabinet_settings"
    with database.connect() as connection:
        columns = connection.column_names(table_name)
        for goal, default in (("target_drr_percent", 8), ("target_roi_percent", 50)):
            if columns and goal not in columns:
                connection.execute(
                    f"ALTER TABLE {table_name} ADD COLUMN {goal} FLOAT NOT NULL DEFAULT {default}"
                )
                columns.add(goal)
        if columns and "target_roi_by_code" not in columns:
            connection.execute(
                f"ALTER TABLE {table_name} ADD COLUMN target_roi_by_code TEXT NOT NULL DEFAULT '{{}}'"
            )
            columns.add("target_roi_by_code")
        if columns and "hourly_d_coefficients" not in columns:
            connection.execute(f"ALTER TABLE {table_name} ADD COLUMN hourly_d_coefficients TEXT")
            columns.add("hourly_d_coefficients")
        if columns and "default_buyout_percent" not in columns:
            connection.execute(f"ALTER TABLE {table_name} ADD COLUMN default_buyout_percent FLOAT")
            columns.add("default_buyout_percent")
        if columns and "buyout_period_days" not in columns:
            connection.execute(
                f"ALTER TABLE {table_name} ADD COLUMN buyout_period_days INTEGER NOT NULL DEFAULT 14"
            )
            columns.add("buyout_period_days")
        if columns and "acquiring_percent" not in columns:
            connection.execute(
                f"ALTER TABLE {table_name} ADD COLUMN acquiring_percent FLOAT NOT NULL DEFAULT 3.8"
            )
            columns.add("acquiring_percent")
        if columns and "team_commission_percent" not in columns:
            connection.execute(
                f"ALTER TABLE {table_name} ADD COLUMN team_commission_percent FLOAT NOT NULL DEFAULT 0"
            )
            if "team_percent" in columns:
                connection.execute(f"UPDATE {table_name} SET team_commission_percent=team_percent")
            columns.add("team_commission_percent")
        if columns and "vat_percent" not in columns:
            connection.execute(f"ALTER TABLE {table_name} ADD COLUMN vat_percent FLOAT NOT NULL DEFAULT 9")
            if "tax_percent" in columns:
                connection.execute(f"UPDATE {table_name} SET vat_percent=tax_percent")
            columns.add("vat_percent")
        if columns and "usn_percent" not in columns:
            connection.execute(f"ALTER TABLE {table_name} ADD COLUMN usn_percent FLOAT NOT NULL DEFAULT 0")
            columns.add("usn_percent")
        if columns and "osno_percent" not in columns:
            connection.execute(f"ALTER TABLE {table_name} ADD COLUMN osno_percent FLOAT NOT NULL DEFAULT 0")
            columns.add("osno_percent")
        if columns and "tax_system" not in columns:
            connection.execute(
                f"ALTER TABLE {table_name} ADD COLUMN tax_system VARCHAR NOT NULL DEFAULT 'usn'"
            )
            columns.add("tax_system")
        retired_columns = (
            "annual_capital_rate_percent",
            "days_in_year",
            "custom_parameter_1",
            "custom_parameter_2",
            "overhead_percent",
            "team_percent",
            "contrib_percent",
            "tax_percent",
        )
        for column in retired_columns:
            if column in columns:
                connection.execute(f"ALTER TABLE {table_name} DROP COLUMN {column}")
        connection.commit()


def _migrate_unit_economics_1c_product_settings(database: Database) -> None:
    """Migrate per-product calculator and target settings."""

    table_name = "unit_economics_1c_product_settings"
    with database.connect() as connection:
        columns = connection.column_names(table_name)
        if "buyout_percent" in columns:
            connection.execute(f"ALTER TABLE {table_name} DROP COLUMN buyout_percent")
        for column in ("target_drr_percent", "target_roi_percent"):
            if columns and column not in columns:
                connection.execute(f"ALTER TABLE {table_name} ADD COLUMN {column} FLOAT")
        connection.commit()


def _migrate_unit_economics_1c_source_values(database: Database) -> None:
    """Add source snapshot fields introduced after the table was first deployed."""

    table_name = "unit_economics_1c_source_values"
    with database.connect() as connection:
        columns = connection.column_names(table_name)
        if columns and "team_commission_percent" not in columns:
            connection.execute(f"ALTER TABLE {table_name} ADD COLUMN team_commission_percent FLOAT")
        if columns and "manager" not in columns:
            connection.execute(f"ALTER TABLE {table_name} ADD COLUMN manager VARCHAR")
        connection.commit()


def _migrate_unit_economics_1c_daily_prices(database: Database) -> None:
    """Add the independently refreshed public WB Wallet price."""

    table_name = "unit_economics_1c_wb_daily_prices"
    column_types = {
        str(column["name"]): str(column["type"]).upper()
        for column in inspect(database.engine).get_columns(table_name)
    }
    with database.connect() as connection:
        columns = connection.column_names(table_name)
        if columns and "customer_price_with_wallet" not in columns:
            connection.execute(f"ALTER TABLE {table_name} ADD COLUMN customer_price_with_wallet FLOAT")
        if database.dialect_name == "postgresql" and column_types.get("size_id") == "INTEGER":
            connection.execute(f"ALTER TABLE {table_name} ALTER COLUMN size_id TYPE BIGINT")
        connection.commit()


def _migrate_unit_economics_1c_product_categories(database: Database) -> None:
    """Remember WB metadata needed for glue and product-age calculations."""

    table_name = "unit_economics_1c_product_categories"
    column_types = {
        str(column["name"]): str(column["type"]).upper()
        for column in inspect(database.engine).get_columns(table_name)
    }
    with database.connect() as connection:
        columns = connection.column_names(table_name)
        if columns and "imt_id" not in columns:
            connection.execute(f"ALTER TABLE {table_name} ADD COLUMN imt_id BIGINT")
        elif database.dialect_name == "postgresql" and column_types.get("imt_id") == "INTEGER":
            connection.execute(f"ALTER TABLE {table_name} ALTER COLUMN imt_id TYPE BIGINT")
        if columns and "created_at" not in columns:
            connection.execute(f"ALTER TABLE {table_name} ADD COLUMN created_at TEXT")
            connection.execute(f"UPDATE {table_name} SET synced_at='' ")
        if columns and "brand" not in columns:
            connection.execute(f"ALTER TABLE {table_name} ADD COLUMN brand TEXT")
            connection.execute(f"UPDATE {table_name} SET synced_at='' ")
        connection.commit()


def _migrate_unit_economics_1c_daily_advertising(database: Database) -> None:
    """Add traffic counters needed for seven-day CTR and CPC."""

    table_name = "unit_economics_1c_wb_daily_advertising"
    with database.connect() as connection:
        columns = connection.column_names(table_name)
        for column in ("impressions", "clicks"):
            if columns and column not in columns:
                connection.execute(f"ALTER TABLE {table_name} ADD COLUMN {column} INTEGER NOT NULL DEFAULT 0")
        connection.commit()


def _migrate_wb_funnel_daily_orders(database: Database) -> None:
    """Add raw funnel fields without pretending legacy rows contain them."""

    table_name = "wb_funnel_daily_orders"
    with database.connect() as connection:
        columns = connection.column_names(table_name)
        if columns and "source_version" not in columns:
            connection.execute(
                f"ALTER TABLE {table_name} ADD COLUMN source_version INTEGER NOT NULL DEFAULT 1"
            )
        for column, definition in (
            ("cancel_count", "INTEGER NOT NULL DEFAULT 0"),
            ("cancel_amount", "FLOAT NOT NULL DEFAULT 0"),
            ("buyout_count", "INTEGER"),
            ("buyout_amount", "FLOAT"),
            ("buyout_percent", "FLOAT"),
            ("cart_count", "INTEGER"),
            ("open_count", "INTEGER"),
        ):
            if columns and column not in columns:
                connection.execute(f"ALTER TABLE {table_name} ADD COLUMN {column} {definition}")

        metrics_table = "wb_funnel_product_metrics"
        metric_columns = connection.column_names(metrics_table)
        for column, definition in (
            ("cancel_count", "INTEGER NOT NULL DEFAULT 0"),
            ("cancel_amount", "FLOAT NOT NULL DEFAULT 0"),
            ("source_version", "INTEGER NOT NULL DEFAULT 1"),
        ):
            if metric_columns and column not in metric_columns:
                connection.execute(f"ALTER TABLE {metrics_table} ADD COLUMN {column} {definition}")
        connection.commit()


def _preserve_legacy_wb_funnel_daily_orders(database: Database) -> None:
    """Keep the pre-product aggregate table instead of silently losing its data.

    The first local prototype stored one total per store and day. Product-level
    export requires a separate row for every WB nmId, so the primary key and
    product columns are different. This one-time rename lets metadata.create_all
    create the correct table on both SQLite and PostgreSQL.
    """

    inspector = inspect(database.engine)
    table_name = "wb_funnel_daily_orders"
    legacy_name = "wb_funnel_daily_orders_legacy"
    if not inspector.has_table(table_name):
        return
    columns = {str(column["name"]) for column in inspector.get_columns(table_name)}
    required = {"article", "vendor_code", "product_name"}
    if required.issubset(columns):
        return
    if inspector.has_table(legacy_name):
        raise RuntimeError(
            "Найдена устаревшая таблица воронки. Сохраните её резервную копию и переименуйте "
            "wb_funnel_daily_orders_legacy перед обновлением."
        )
    with database.connect() as connection:
        connection.execute(f"ALTER TABLE {table_name} RENAME TO {legacy_name}")
        connection.commit()


def _backfill_stock_sheet_export_marketplace_urls(database: Database) -> None:
    """Copy the former store-wide URL into each marketplace on first upgrade."""

    with database.connect() as connection:
        settings_rows = connection.execute(
            "SELECT store_slug, spreadsheet_url FROM stock_sheet_export_settings"
        ).fetchall()
        existing_rows = connection.execute(
            "SELECT store_slug, marketplace FROM stock_sheet_export_marketplaces"
        ).fetchall()
        existing = {(str(row["store_slug"]), str(row["marketplace"])) for row in existing_rows}
        missing = [
            (str(row["store_slug"]), marketplace, str(row["spreadsheet_url"] or ""))
            for row in settings_rows
            for marketplace in MARKETPLACES
            if (str(row["store_slug"]), marketplace) not in existing
        ]
        if not missing:
            return
        connection.executemany(
            """
            INSERT INTO stock_sheet_export_marketplaces
                (store_slug, marketplace, spreadsheet_url)
            VALUES (?, ?, ?)
            """,
            missing,
        )
        connection.commit()


def _prepare_stock_sheet_export_target_migration(database: Database) -> bool:
    """Allow more than one export target for the same metric.

    Earlier versions used (store, marketplace, metric) as the primary key.  A
    separate export row needs its own article column, so the replacement table
    has an autoincrementing id instead.  The old configuration is copied after
    SQLAlchemy creates the new table.
    """
    inspector = inspect(database.engine)
    table_name = "stock_sheet_export_targets"
    pending_name = "stock_sheet_export_targets_migration_v1"
    backup_name = "stock_sheet_export_targets_backup_v1"
    if not inspector.has_table(table_name):
        if inspector.has_table(pending_name):
            return True
        if inspector.has_table(backup_name):
            raise RuntimeError(
                "Не найдена рабочая таблица настроек выгрузки, но сохранена её резервная копия. "
                "Остановите приложение и восстановите stock_sheet_export_targets."
            )
        return False
    columns = {str(column["name"]) for column in inspector.get_columns(table_name)}
    if "id" in columns:
        return inspector.has_table(pending_name)
    if inspector.has_table(pending_name) or inspector.has_table(backup_name):
        raise RuntimeError(
            "Найдена незавершённая миграция настроек выгрузки. "
            "Сделайте резервную копию базы и обратитесь в поддержку."
        )
    with database.connect() as connection:
        connection.execute(f"ALTER TABLE {table_name} RENAME TO {pending_name}")
        connection.commit()
    return True


def _finish_stock_sheet_export_target_migration(database: Database) -> None:
    table_name = "stock_sheet_export_targets"
    pending_name = "stock_sheet_export_targets_migration_v1"
    backup_name = "stock_sheet_export_targets_backup_v1"
    columns = (
        "store_slug",
        "marketplace",
        "metric",
        "sheet_name",
        "key_column_name",
        "value_column_name",
    )
    selected_columns = ", ".join(columns)
    order_by = ", ".join(columns)
    inspector = inspect(database.engine)
    if not inspector.has_table(pending_name):
        raise RuntimeError("Не найдена исходная таблица для переноса настроек Google-выгрузки")
    if inspector.has_table(backup_name):
        raise RuntimeError(
            "Резервная таблица stock_sheet_export_targets_backup_v1 уже существует; "
            "автоматическая миграция остановлена."
        )
    with database.connect() as connection:
        table_columns = connection.column_names(table_name)
        if table_columns and "id" not in table_columns:
            raise RuntimeError("Новая таблица настроек выгрузки создана в неожиданном формате")

        source_rows = connection.execute(
            f"SELECT {selected_columns} FROM {pending_name} ORDER BY {order_by}"
        ).fetchall()
        target_rows = connection.execute(
            f"SELECT {selected_columns} FROM {table_name} ORDER BY {order_by}"
        ).fetchall()
        if not target_rows:
            connection.execute(
                f"""
                INSERT INTO {table_name} ({selected_columns})
                SELECT {selected_columns} FROM {pending_name}
                """
            )
            target_rows = connection.execute(
                f"SELECT {selected_columns} FROM {table_name} ORDER BY {order_by}"
            ).fetchall()

        source_values = [tuple(row[column] for column in columns) for row in source_rows]
        target_values = [tuple(row[column] for column in columns) for row in target_rows]
        if target_values != source_values:
            raise RuntimeError(
                "Проверка переноса настроек Google-выгрузки не пройдена; "
                "исходная таблица сохранена, миграция отменена."
            )
        connection.execute(f"ALTER TABLE {pending_name} RENAME TO {backup_name}")
        connection.commit()


def _column_names(connection: DatabaseConnection, table: str) -> set[str]:
    return connection.column_names(table)


def _migrate_mp_updated_at(connection: DatabaseConnection) -> None:
    columns = _column_names(connection, "stock_items")
    if columns and "mp_updated_at" not in columns:
        connection.execute("ALTER TABLE stock_items ADD COLUMN mp_updated_at TEXT")


def _migrate_image_url(connection: DatabaseConnection) -> None:
    columns = _column_names(connection, "stock_items")
    if columns and "image_url" not in columns:
        connection.execute("ALTER TABLE stock_items ADD COLUMN image_url TEXT")

    rows = connection.execute("SELECT id, image_url FROM stock_items WHERE image_url LIKE '[%'").fetchall()
    for row in rows:
        try:
            values = ast.literal_eval(str(row["image_url"]))
        except (SyntaxError, ValueError):
            continue
        if not isinstance(values, list):
            continue
        image_url = next(
            (
                str(value).strip()
                for value in values
                if str(value).strip().startswith(("https://", "http://"))
            ),
            "",
        )
        if image_url:
            connection.execute(
                "UPDATE stock_items SET image_url = ? WHERE id = ?",
                (image_url, row["id"]),
            )


def _migrate_delivery_marketplace(connection: DatabaseConnection) -> None:
    columns = _column_names(connection, "ff_stock_deliveries")
    if columns and "marketplace" not in columns:
        connection.execute(
            "ALTER TABLE ff_stock_deliveries ADD COLUMN marketplace TEXT NOT NULL DEFAULT 'WB'"
        )


def _migrate_stock_to_unified(connection: DatabaseConnection) -> None:
    existing = {
        str(row["name"]) for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    moves = (
        ("fbs_stock", "fbs", None),
        ("fbo_stock", "fbo", None),
        ("fbs_ff_stock", "fbs", "fulfillment"),
        ("fbo_warehouse_stock", "fbo", "warehouse"),
    )

    for table, scheme, warehouse_column in moves:
        if table not in existing:
            continue
        if warehouse_column is None:
            connection.execute(
                f"""
                INSERT OR IGNORE INTO mp_stock
                    (store_slug, article, marketplace, scheme, quantity, updated_at)
                SELECT store_slug, article, 'WB', ?, quantity, updated_at FROM {table}
                """,
                (scheme,),
            )
        else:
            connection.execute(
                f"""
                INSERT OR IGNORE INTO mp_warehouse_stock
                    (store_slug, article, marketplace, scheme, warehouse, quantity, updated_at)
                SELECT store_slug, article, 'WB', ?, {warehouse_column}, quantity, updated_at
                FROM {table}
                """,
                (scheme,),
            )
        connection.execute(f"DROP TABLE {table}")


def _migrate_trash_checked(connection: DatabaseConnection) -> None:
    columns = _column_names(connection, "trash_stock")
    if columns and "checked" not in columns:
        connection.execute("ALTER TABLE trash_stock ADD COLUMN checked INTEGER NOT NULL DEFAULT 0")


def _migrate_operation_note(connection: DatabaseConnection) -> None:
    columns = _column_names(connection, "stock_operations")
    if columns and "note" not in columns:
        connection.execute("ALTER TABLE stock_operations ADD COLUMN note TEXT")


def _migrate_catalog_marketplace(connection: DatabaseConnection) -> None:
    columns = _column_names(connection, "stock_items")
    if not columns or "marketplace" in columns:
        return
    connection.executescript(
        """
        ALTER TABLE stock_items RENAME TO stock_items_old;
        CREATE TABLE stock_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            store_slug TEXT NOT NULL,
            marketplace TEXT NOT NULL DEFAULT 'WB',
            article TEXT NOT NULL,
            barcode TEXT NOT NULL,
            name TEXT NOT NULL,
            mp_sku TEXT,
            mp_product_id TEXT,
            image_url TEXT,
            is_service INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT,
            mp_updated_at TEXT,
            UNIQUE(store_slug, marketplace, article)
        );
        INSERT INTO stock_items (id, store_slug, marketplace, article, barcode, name)
        SELECT id, store_slug, 'WB', article, barcode, name FROM stock_items_old;
        DROP TABLE stock_items_old;
        """
    )


def _migrate_activity_log_operation(connection: DatabaseConnection) -> None:
    columns = _column_names(connection, "activity_log")
    if columns and "operation_id" not in columns:
        connection.execute("ALTER TABLE activity_log ADD COLUMN operation_id INTEGER")


def _migrate_manual_supply_store_slug(connection: DatabaseConnection) -> None:
    columns = _column_names(connection, "manual_supplies")
    if columns and "store_slug" not in columns:
        connection.execute("ALTER TABLE manual_supplies ADD COLUMN store_slug TEXT NOT NULL DEFAULT ''")


def _migrate_ff_stock_marketplace(connection: DatabaseConnection) -> None:
    columns = _column_names(connection, "ff_stock")
    if not columns or "marketplace" in columns:
        return
    connection.executescript(
        """
        ALTER TABLE ff_stock RENAME TO ff_stock_old;
        CREATE TABLE ff_stock (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            store_slug TEXT NOT NULL,
            article TEXT NOT NULL,
            fulfillment TEXT NOT NULL,
            marketplace TEXT NOT NULL DEFAULT 'WB',
            quantity INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT,
            UNIQUE(store_slug, article, fulfillment, marketplace)
        );
        INSERT INTO ff_stock (store_slug, article, fulfillment, marketplace, quantity, updated_at)
        SELECT store_slug, article, fulfillment, 'WB', quantity, updated_at FROM ff_stock_old;
        DROP TABLE ff_stock_old;
        """
    )


def seed_defaults() -> None:
    database = database_for_path(core.DB_PATH)
    with database.unit_of_work() as unit_of_work:
        if unit_of_work.session is None:
            raise RuntimeError("UnitOfWork is not active")
        session = unit_of_work.session
        existing_fulfillments = set(session.scalars(select(FulfillmentRecord.name)))
        session.add_all(
            FulfillmentRecord(name=name) for name in FULFILLMENTS if name not in existing_fulfillments
        )
        for store_slug, article, barcode, name in STOCK_ITEMS:
            exists = session.scalar(
                select(StockItemRecord.id).where(
                    StockItemRecord.store_slug == store_slug,
                    StockItemRecord.marketplace == "WB",
                    StockItemRecord.article == article,
                )
            )
            if exists is None:
                session.add(
                    StockItemRecord(
                        store_slug=store_slug,
                        marketplace="WB",
                        article=article,
                        barcode=barcode,
                        name=name,
                    )
                )
        unit_of_work.commit()
