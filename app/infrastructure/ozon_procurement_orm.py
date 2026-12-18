from sqlalchemy import Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.orm import OrmBase


class OzonProcurementPriceRecord(OrmBase):
    __tablename__ = "ozon_procurement_prices"
    __table_args__ = (Index("idx_procurement_price_close", "store_slug", "closed_at", "day"),)

    store_slug: Mapped[str] = mapped_column(String, primary_key=True)
    day: Mapped[str] = mapped_column(String, primary_key=True)
    product_id: Mapped[str] = mapped_column(String, primary_key=True)
    offer_id: Mapped[str] = mapped_column(String, primary_key=True)
    field: Mapped[str] = mapped_column(String, primary_key=True)
    payload: Mapped[str | None] = mapped_column(Text)
    conflict_at: Mapped[str | None]
    closed_at: Mapped[str | None]
    ambiguous: Mapped[int] = mapped_column(default=0)


class ProcurementDailyRecord(OrmBase):
    __tablename__ = "ozon_procurement_daily"
    __table_args__ = (Index("idx_procurement_card", "store_slug", "day", "product_id"),)

    store_slug: Mapped[str] = mapped_column(String, primary_key=True)
    day: Mapped[str] = mapped_column(String, primary_key=True)
    article: Mapped[str] = mapped_column(String, primary_key=True)
    product_id: Mapped[str | None]
    margin_payload: Mapped[str | None] = mapped_column(Text)
    buyout_payload: Mapped[str | None] = mapped_column(Text)
    volume_l: Mapped[str | None]
    volume_observed_at: Mapped[str | None]


class ProcurementRecoveryRecord(OrmBase):
    __tablename__ = "ozon_procurement_recovery"
    __table_args__ = (Index("idx_procurement_operations", "day", "cancelled"),)

    operation: Mapped[str] = mapped_column(String, primary_key=True)
    day: Mapped[str]
    created_at: Mapped[str]
    payload: Mapped[str] = mapped_column(Text)
    cancelled: Mapped[int] = mapped_column(default=0)


class ProcurementPublicationRecord(OrmBase):
    __tablename__ = "ozon_procurement_publications"
    __table_args__ = (Index("idx_procurement_destination", "day", "document_id", "sheet_id"),)

    token: Mapped[str] = mapped_column(String, primary_key=True)
    day: Mapped[str]
    document_id: Mapped[str]
    sheet_id: Mapped[int]
    checksum: Mapped[str]
    payload: Mapped[str] = mapped_column(Text)
    operations: Mapped[str] = mapped_column(Text, default="")
    confirmed: Mapped[int] = mapped_column(default=0)
