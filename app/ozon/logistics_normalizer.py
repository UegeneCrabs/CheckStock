from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from app.core.constants import OZON_LOGISTICS, OzonLogisticsPart, OzonLogisticsState
from app.dto.ozon_logistics import (
    LogisticsCalculation,
    LogisticsCharge,
    LogisticsCohorts,
    LogisticsEvidence,
    LogisticsInputs,
    LogisticsScenario,
    LogisticsSnapshot,
    LogisticsStoreSnapshot,
    moscow_day,
)


def modeled_cost(values: LogisticsInputs | LogisticsScenario) -> Decimal | None:
    percent = values.buyout_percent
    if (
        percent is None
        or percent <= 0
        or percent > 100
        or values.forward is None
        or values.last_mile is None
        or values.extra is None
    ):
        return None
    share = percent / 100
    reverse_cost = Decimal(0)
    if share < 1:
        if values.reverse is None or values.handling is None:
            return None
        reverse_cost = (values.reverse + values.handling) * (1 - share) / share
    return (values.forward + values.markup) / share + reverse_cost + values.last_mile + values.extra


def calculate(values: LogisticsScenario) -> LogisticsCalculation:
    modeled = modeled_cost(values)
    amount = values.cohorts.per_unit(values.buyout_percent) if values.cohorts else modeled
    return LogisticsCalculation(
        total=values.total if values.total is not None else amount,
        modeled=modeled,
        manual=values.total is not None,
    )


@dataclass(slots=True, kw_only=True)
class PostingFees:
    expenses: Decimal = Decimal(0)
    units: int = 0
    entries: int = 0

    def add(self, expense: Decimal, units: int) -> None:
        self.expenses += expense
        self.units = max(self.units, units)
        self.entries += 1

    def coverage_known(self, quantity: int) -> bool:
        return self.entries <= 1 or self.units == quantity


@dataclass(slots=True, kw_only=True)
class ChargedItem:
    article: str
    quantity: int
    status: str
    returned: int = 0
    early: PostingFees = field(default_factory=PostingFees)
    delivery: PostingFees = field(default_factory=PostingFees)
    amounts: dict[int, Decimal] = field(default_factory=dict)
    quantities: dict[int, int] = field(default_factory=dict)
    confirmed_quantities: dict[int, int] = field(default_factory=dict)


def matched_cohorts(lines: list[ChargedItem]) -> LogisticsCohorts:
    completed_expenses = early_expenses = pending_expenses = Decimal(0)
    completed = retained = early_units = early_cancelled = 0
    early_known = retained_known = True
    for line in lines:
        early, delivery = line.early, line.delivery
        cancelled = line.status == OZON_LOGISTICS.cancelled_status
        early_expenses += early.expenses
        early_units += early.units
        if cancelled:
            early_cancelled += early.units
        else:
            early_known &= early.coverage_known(line.quantity)
        if not (cancelled or line.status == OZON_LOGISTICS.delivered_status):
            pending_expenses += delivery.expenses
            continue
        completed_expenses += delivery.expenses
        completed += delivery.units
        if not cancelled and delivery.units and line.returned < line.quantity:
            retained_known &= delivery.coverage_known(line.quantity)
            if delivery.units < line.quantity and 0 < line.returned < line.quantity:
                retained_known = False
            retained += max(0, delivery.units - line.returned)
    return LogisticsCohorts(
        completed_expenses=completed_expenses,
        completed_units=completed,
        retained_units=retained,
        early_expenses=early_expenses,
        early_units=early_units,
        early_cancelled_units=early_cancelled,
        pending_delivery_expenses=pending_expenses,
        quantities_known=retained_known and (early_known or early_expenses == 0),
    )


def normalize(
    store: str,
    evidence: LogisticsEvidence,
    articles: tuple[str, ...],
    now: datetime,
    buyout_percent: Callable[[str], float | None],
) -> LogisticsStoreSnapshot:
    types = {item.id: item.name for item in evidence.types}
    if len(types) != len(evidence.types):
        raise ValueError("Duplicate Ozon accrual type")
    parts = dict(OZON_LOGISTICS.accrual_parts)
    if not {name for name, part in OZON_LOGISTICS.accrual_parts if part != OzonLogisticsPart.EXTRA} <= set(
        types.values()
    ):
        raise ValueError("Missing Ozon logistics accrual types")
    items: dict[tuple[str, str], ChargedItem] = {}
    posting_items: dict[str, list[ChargedItem]] = {}
    for posting in evidence.postings:
        if not posting.posting_number or not posting.products:
            raise ValueError("Ozon posting has no products")
        for product in posting.products:
            key = (posting.posting_number, product.sku)
            if not product.offer_id or not product.sku or key in items:
                raise ValueError("Missing or ambiguous posting product")
            items[key] = ChargedItem(
                article=product.offer_id, quantity=product.quantity, status=posting.status
            )
            posting_items.setdefault(posting.posting_number, []).append(items[key])
    for posting_accruals in evidence.accruals:
        for accrual in posting_accruals.accruals:
            if not evidence.period.start <= accrual.accrual_date <= evidence.period.end:
                continue
            if accrual.type_id not in types:
                raise ValueError("Unknown Ozon accrual type")
            service = types[accrual.type_id]
            if service not in parts:
                continue
            early_service = service in OZON_LOGISTICS.early_services
            shared_charge = not accrual.sku and (
                early_service or service in OZON_LOGISTICS.return_packaging_services
            )
            matched = (
                [items[(posting_accruals.posting_number, accrual.sku)]]
                if (posting_accruals.posting_number, accrual.sku) in items
                else []
            )
            if not accrual.sku:
                matched = posting_items.get(posting_accruals.posting_number, [])
                if not shared_charge and len(matched) != 1:
                    raise ValueError("Unallocated logistics service shared by multiple SKUs")
            if not matched or accrual.accrued.currency != OZON_LOGISTICS.currency:
                raise ValueError("Unallocated or incompatible logistics accrual")
            total_quantity = sum(item.quantity for item in matched)
            for item in matched:
                count = item.quantity if shared_charge or accrual.quantity is None else accrual.quantity
                if count > item.quantity:
                    raise ValueError("Accrual quantity exceeds posting quantity")
                amount = accrual.accrued.amount * item.quantity / total_quantity
                fees = item.early if early_service else item.delivery
                fees.add(-amount, count)
                item.amounts[accrual.type_id] = item.amounts.get(accrual.type_id, Decimal(0)) - amount
                if amount < 0:
                    identified = accrual.quantity if len(matched) == 1 and accrual.quantity is not None else 1
                    item.confirmed_quantities[accrual.type_id] = max(
                        item.confirmed_quantities.get(accrual.type_id, 0), min(identified, item.quantity)
                    )
                    item.quantities[accrual.type_id] = max(item.quantities.get(accrual.type_id, 0), count)
    handed_off = {
        posting
        for (posting, _), item in items.items()
        if item.status == OZON_LOGISTICS.cancelled_status
        and any(
            parts[types[type_id]]
            in (OzonLogisticsPart.FORWARD, OzonLogisticsPart.REVERSE, OzonLogisticsPart.LAST_MILE)
            and amount > 0
            for type_id, amount in item.amounts.items()
        )
    }
    replaced_returns = {returned.source_id for returned in evidence.returns if returned.source_id}
    for returned in evidence.returns:
        if returned.id in replaced_returns:
            continue
        if (
            returned.type == OZON_LOGISTICS.cancellation_return_type
            and returned.logistic.return_date is not None
            and moscow_day(returned.logistic.return_date) <= evidence.period.end
            and (returned.posting_number, returned.product.sku) in items
        ):
            handed_off.add(returned.posting_number)
        if returned.type != OZON_LOGISTICS.client_return_type:
            continue
        moment = returned.logistic.return_date
        if moment is None or moscow_day(moment) > evidence.period.end:
            continue
        return_item = items.get((returned.posting_number, returned.product.sku))
        if return_item is None:
            raise ValueError("Unallocated customer return")
        return_item.returned += returned.product.quantity
        if return_item.returned > return_item.quantity:
            raise ValueError("Customer returns exceed posting quantity")
    by_article: dict[str, list[ChargedItem]] = {article: [] for article in articles}
    for item in items.values():
        by_article.setdefault(item.article, []).append(item)
    volumes = {item.offer_id: item.volume() for item in evidence.dimensions}
    products: list[LogisticsSnapshot] = []
    for article, lines in sorted(by_article.items()):
        totals = {part: Decimal(0) for part in OzonLogisticsPart}
        counts = {part: 0 for part in OzonLogisticsPart}
        charge_amounts: dict[int, Decimal] = {}
        charge_units: dict[int, int] = {}
        paid = received = returned_units = cancelled = pending = confirmed = 0
        issues: set[str] = set()
        for line in lines:
            has_expense = any(value != 0 for value in line.amounts.values())
            line_counts = {part: 0 for part in OzonLogisticsPart}
            confirmed_counts = {part: 0 for part in (OzonLogisticsPart.FORWARD, OzonLogisticsPart.LAST_MILE)}
            for type_id, amount in line.amounts.items():
                part = parts[types[type_id]]
                totals[part] += amount
                charge_amounts[type_id] = charge_amounts.get(type_id, Decimal(0)) + amount
                count = line.quantities.get(type_id, 0) if amount > 0 else 0
                charge_units[type_id] = charge_units.get(type_id, 0) + count
                line_counts[part] = max(line_counts[part], count)
                if part in confirmed_counts and amount > 0:
                    confirmed_counts[part] = max(
                        confirmed_counts[part], line.confirmed_quantities.get(type_id, 0)
                    )
            for part in OzonLogisticsPart:
                counts[part] += line_counts[part]
            if not has_expense:
                continue
            paid += line.quantity
            if line.status == OZON_LOGISTICS.delivered_status:
                received += line.quantity
                returned_units += line.returned
                confirmed += max(
                    0,
                    sum(confirmed_counts.values()) - line.quantity - line.returned,
                )
            elif line.status == OZON_LOGISTICS.cancelled_status:
                cancelled += line.quantity
            else:
                pending += line.quantity
        retained = received - returned_units
        forward_units = counts[OzonLogisticsPart.FORWARD]
        reverse_units = counts[OzonLogisticsPart.REVERSE]
        ordered = sum(line.quantity for line in lines)
        total = sum(totals.values(), Decimal(0))
        if pending:
            issues.add("pending_paid_postings")
        if not evidence.dimensions_available or volumes.get(article) is None:
            issues.add("volume_unavailable")
        inputs = LogisticsInputs(
            forward=totals[OzonLogisticsPart.FORWARD] / forward_units if forward_units else None,
            reverse=totals[OzonLogisticsPart.REVERSE] / reverse_units if reverse_units else None,
            handling=totals[OzonLogisticsPart.HANDLING] / reverse_units if reverse_units else None,
            last_mile=totals[OzonLogisticsPart.LAST_MILE] / retained if retained else None,
            extra=totals[OzonLogisticsPart.EXTRA] / retained if retained else None,
            buyout_percent=Decimal(retained) / paid * 100 if paid else None,
        )
        products.append(
            LogisticsSnapshot(
                cohorts=matched_cohorts(lines),
                store_slug=store,
                article=article,
                period=evidence.period,
                observed_at=now,
                state=OzonLogisticsState.INSUFFICIENT,
                inputs=inputs,
                actual_per_unit=None,
                modeled_per_unit=modeled_cost(inputs) if paid == forward_units else None,
                total_expenses=total,
                volume_l=volumes.get(article),
                ordered_units=ordered,
                paid_units=paid,
                forward_units=forward_units,
                reverse_units=reverse_units,
                handling_units=counts[OzonLogisticsPart.HANDLING],
                received_units=received,
                returned_units=returned_units,
                retained_units=retained,
                confirmed_units=confirmed,
                cancelled_units=cancelled,
                pending_paid_units=pending,
                unpaid_units=ordered - paid,
                charges=tuple(
                    LogisticsCharge(
                        type_id=type_id,
                        name=types[type_id],
                        part=parts[types[type_id]],
                        amount=amount,
                        charged_units=charge_units[type_id],
                    )
                    for type_id, amount in sorted(charge_amounts.items())
                ),
                issues=tuple(sorted(issues)),
            ).with_buyout_percent(buyout_percent(article))
        )
    return LogisticsStoreSnapshot(
        store_slug=store,
        period=evidence.period,
        observed_at=now,
        products=tuple(products),
        handed_off_cancellations=tuple(sorted(handed_off)),
    )
