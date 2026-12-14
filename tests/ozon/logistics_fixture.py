from datetime import UTC, datetime
from decimal import Decimal

from app.dto.ozon_logistics import (
    AccrualType,
    LogisticsAccrual,
    LogisticsAccrued,
    LogisticsEvidence,
    LogisticsPeriod,
    LogisticsReturn,
    PostingAccruals,
)
from app.dto.ozon_orders import OzonPosting

NOW = datetime(2026, 12, 13, 12, tzinfo=UTC)
PERIOD = LogisticsPeriod.for_day(NOW.date())
TYPES = (
    AccrualType(id=1, name="Logistic"),
    AccrualType(id=2, name="ReturnFlowLogistic"),
    AccrualType(id=3, name="PickUpPointReturnAcceptance"),
    AccrualType(id=4, name="LastMileCourier"),
    AccrualType(id=5, name="DeliveryToHandoverPlaceByOzon"),
    AccrualType(id=38, name="PackageCost"),
    AccrualType(id=39, name="PackingFee"),
    AccrualType(id=84, name="ItemPacking"),
)


def charge(kind: int, amount: int, units: int = 1, sku: str = "1") -> LogisticsAccrual:
    return LogisticsAccrual(
        type_id=kind,
        sku=sku,
        quantity=units,
        accrued=LogisticsAccrued(amount=Decimal(amount), currency="RUB"),
        accrual_date=PERIOD.start,
    )


def shipment(number: str, status: str, units: int, *charges: LogisticsAccrual, second: bool = False):
    products = [{"offer_id": "A", "sku": "1", "quantity": units}]
    if second:
        products.append({"offer_id": "B", "sku": "2", "quantity": 1})
    return (
        OzonPosting.model_validate({"posting_number": number, "status": status, "products": products}),
        PostingAccruals(posting_number=number, accruals=charges),
    )


def evidence(*shipments, returns: tuple[LogisticsReturn, ...] = ()) -> LogisticsEvidence:
    return LogisticsEvidence(
        period=PERIOD,
        types=TYPES,
        postings=tuple(posting for posting, _ in shipments),
        accruals=tuple(fees for _, fees in shipments),
        returns=returns,
    )
