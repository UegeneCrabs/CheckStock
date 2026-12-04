from dataclasses import dataclass
from typing import Self


@dataclass(frozen=True, slots=True, kw_only=True)
class YandexWarehouseQuantities:
    on_hand: int
    available_for_order: int | None
    reserved: int | None

    def combined_with(self, other: Self) -> Self:
        return type(self)(
            on_hand=self.on_hand + other.on_hand,
            available_for_order=_sum_if_known(self.available_for_order, other.available_for_order),
            reserved=_sum_if_known(self.reserved, other.reserved),
        )


def _sum_if_known(left: int | None, right: int | None) -> int | None:
    return left + right if left is not None and right is not None else None
