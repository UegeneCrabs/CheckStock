"""Current 1C source values for Yandex, including offers not yet in the catalog."""

from dataclasses import dataclass

from sqlalchemy import select

from app.infrastructure.orm import UnitEconomicsYandexSourceValueRecord
from app.repositories.core import WRITE_LOCK, get_connection, read_connection


def get_values(store_slug: str) -> dict[str, dict]:
    with get_connection() as connection:
        return {
            row["article"]: dict(row)
            for row in connection.execute(
                "SELECT * FROM unit_economics_yandex_source_values WHERE store_slug=?",
                (store_slug,),
            )
        }


@dataclass(frozen=True, slots=True)
class ArticleSourceValues:
    purchase_price: float | None
    fulfillment_cost: float | None


def get_article_values(store_slug: str, article: str) -> ArticleSourceValues | None:
    source = UnitEconomicsYandexSourceValueRecord
    statement = select(source.purchase_price, source.fulfillment_cost).where(
        source.store_slug == store_slug, source.article == article
    )
    with read_connection() as conn:
        row = conn.execute(statement).one_or_none()
    return ArticleSourceValues(row.purchase_price, row.fulfillment_cost) if row is not None else None


@dataclass(frozen=True, slots=True)
class CalculationSource:
    article: str
    source_1c: ArticleSourceValues


def get_calculation_values(store_slug: str) -> list[CalculationSource]:
    source = UnitEconomicsYandexSourceValueRecord
    statement = select(source.article, source.purchase_price, source.fulfillment_cost).where(
        source.store_slug == store_slug
    )
    with read_connection() as conn:
        return [
            CalculationSource(row.article, ArticleSourceValues(row.purchase_price, row.fulfillment_cost))
            for row in conn.execute(statement)
        ]


def replace_values(rows: list[dict], synced_at: str) -> int:
    columns = (
        "store_slug",
        "article",
        "purchase_price",
        "fulfillment_cost",
        "manager",
        "tag_raw",
        "goal_week",
        "goal_day",
        "stock_status",
        "stock_end_week",
        "supplier_external_raw",
        "abc_code",
        "fact_sales",
        "plan_sales",
        "source_sheet_id",
        "source_sheet_title",
        "source_row",
        "synced_at",
    )
    with WRITE_LOCK, get_connection() as connection:
        connection.execute("DELETE FROM unit_economics_yandex_source_values")
        connection.executemany(
            f"INSERT INTO unit_economics_yandex_source_values ({', '.join(columns)}) "
            f"VALUES ({', '.join('?' for _ in columns)})",
            [[row.get(column) if column != "synced_at" else synced_at for column in columns] for row in rows],
        )
        connection.commit()
    return len(rows)
