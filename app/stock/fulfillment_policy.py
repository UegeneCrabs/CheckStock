from app.core.constants import FULFILLMENT_POLICY, StockErrorCode
from app.core.errors import StockValidationError


def can_dispatch_from(fulfillment: str) -> bool:
    name = " ".join(fulfillment.split()).upper()
    return bool(name) and name not in FULFILLMENT_POLICY.inbound_only


def outbound_fulfillments(names: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(name for name in names if can_dispatch_from(name))


def require_outbound_fulfillment(fulfillment: str) -> None:
    if not can_dispatch_from(fulfillment):
        raise StockValidationError(StockErrorCode.INBOUND_ONLY_FULFILLMENT)
