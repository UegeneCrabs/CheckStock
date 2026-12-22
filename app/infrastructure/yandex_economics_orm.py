from sqlalchemy import Column, Index, Integer, String, Table, Text

from app.core.constants import YANDEX_ECONOMICS
from app.infrastructure.orm import OrmBase

for table_name, keys, fields in (
    (
        "yandex_report_limits",
        ("business_id", "report"),
        (Column("next_request_at", String, nullable=False),),
    ),
    (
        "yandex_economics_settings",
        ("store_slug", "article", "scheme"),
        (
            Column("revision", Integer, nullable=False),
            Column("payload_json", Text, nullable=False),
            Column("updated_at", String, nullable=False),
            Column("updated_by", String, nullable=False),
        ),
    ),
    (
        "yandex_economics_sources",
        ("store_slug", "article", "source"),
        (Column("payload_json", Text, nullable=False), Column("updated_at", String, nullable=False)),
    ),
    (
        "yandex_economics_daily",
        ("store_slug", "article", "scheme", "day"),
        (Column("payload_json", Text, nullable=False), Column("captured_at", String, nullable=False)),
    ),
    (
        "yandex_economics_audit",
        ("id",),
        (
            Column("store_slug", String, nullable=False),
            Column("article", String, nullable=False),
            Column("scheme", String, nullable=False),
            Column("payload_json", Text, nullable=False),
            Column("created_at", String, nullable=False),
            Column("actor", String, nullable=False),
        ),
    ),
):
    Table(table_name, OrmBase.metadata, *(Column(key, String, primary_key=True) for key in keys), *fields)


yandex_economics_settings = OrmBase.metadata.tables["yandex_economics_settings"]
yandex_economics_sources = OrmBase.metadata.tables["yandex_economics_sources"]
yandex_economics_daily = OrmBase.metadata.tables["yandex_economics_daily"]
Index(
    YANDEX_ECONOMICS.day_sources_index,
    yandex_economics_sources.c.store_slug,
    yandex_economics_sources.c.source,
)
Index(
    YANDEX_ECONOMICS.daily_index,
    yandex_economics_daily.c.store_slug,
    yandex_economics_daily.c.scheme,
    yandex_economics_daily.c.day,
)
