from app.core.constants import OZON_WAREHOUSES, DatabaseDialect, Marketplace
from app.infrastructure.database import Database
from app.orders.normalizers.ozon_warehouse import posting_warehouse
from app.repositories.core import WRITE_LOCK


def migrate_order_warehouses(database: Database) -> None:
    with WRITE_LOCK, database.connect() as connection:
        if "dispatch_warehouse" in connection.column_names("sales_order_lines"):
            return
        if connection.dialect_name == DatabaseDialect.SQLITE:
            connection.execute("BEGIN IMMEDIATE")
        else:
            connection.execute("LOCK TABLE sales_order_lines IN ACCESS EXCLUSIVE MODE")
        if "dispatch_warehouse" in connection.column_names("sales_order_lines"):
            return
        connection.execute("ALTER TABLE sales_order_lines ADD COLUMN dispatch_warehouse VARCHAR")
        cursor = ("", "", "")
        while rows := connection.execute(
            "SELECT store_slug, order_key, line_key, scheme, raw_json FROM sales_order_lines "
            "WHERE marketplace = ? AND (store_slug, order_key, line_key) > (?, ?, ?) "
            "ORDER BY store_slug, order_key, line_key LIMIT ?",
            (Marketplace.OZON, *cursor, OZON_WAREHOUSES.migration_batch_size),
        ).fetchall():
            updates = []
            for row in rows:
                raw = row["raw_json"]
                name = posting_warehouse(raw if isinstance(raw, str) else None, str(row["scheme"]))
                cursor = (str(row["store_slug"]), str(row["order_key"]), str(row["line_key"]))
                if name:
                    updates.append((name, Marketplace.OZON, *cursor))
            if updates:
                connection.executemany(
                    "UPDATE sales_order_lines SET dispatch_warehouse = ? "
                    "WHERE marketplace = ? AND store_slug = ? AND order_key = ? AND line_key = ?",
                    updates,
                )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_sales_article_ordered "
            "ON sales_order_lines (marketplace, store_slug, article, ordered_at)"
        )
        connection.commit()
