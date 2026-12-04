from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256

from app.core.constants import (
    OZON_CABINET,
    OZON_ORDERS,
    OZON_UNIFIED_BUYOUT,
    TIME,
    OrderScheme,
    OzonBuyoutStage,
    OzonCancellationEvidence,
    OzonCancellationStage,
    OzonUnifiedBuyoutIssue,
)
from app.dto.ozon_unified_buyout import (
    OzonUnifiedBuyoutAttempt,
    OzonUnifiedBuyoutCounts,
    OzonUnifiedBuyoutEvidence,
    OzonUnifiedBuyoutProduct,
    OzonUnifiedBuyoutSettings,
    OzonUnifiedBuyoutSnapshot,
    OzonUnifiedCategory,
    OzonUnifiedOrderLine,
    OzonUnifiedReturn,
)

OrderKey = tuple[OrderScheme, str, str]
ArticleDay = tuple[str, date]


@dataclass(slots=True)
class Counts:
    delivered: int = 0
    returned: int = 0
    early: int = 0
    late: int = 0
    unknown: int = 0
    sources: Counter[OzonCancellationEvidence] = field(default_factory=Counter)
    issues: set[OzonUnifiedBuyoutIssue] = field(default_factory=set)

    def add_order(self, order: OzonUnifiedOrderLine, returned: int) -> None:
        self.delivered += order.delivered
        self.returned += returned
        if not order.cancelled:
            return
        self.sources[order.cancellation_evidence] += order.cancelled
        if order.cancellation_stage == OzonCancellationStage.BEFORE_DELIVERY:
            self.early += order.cancelled
        elif order.cancellation_stage == OzonCancellationStage.AFTER_HANDOFF:
            self.late += order.cancelled
        else:
            self.unknown += order.cancelled

    def add_counts(self, other: "Counts") -> None:
        self.delivered += other.delivered
        self.returned += other.returned
        self.early += other.early
        self.late += other.late
        self.unknown += other.unknown
        self.sources.update(other.sources)
        self.issues.update(other.issues)

    def as_dto(self) -> OzonUnifiedBuyoutCounts:
        return OzonUnifiedBuyoutCounts(
            delivered=self.delivered,
            returned=self.returned,
            early_cancellations=self.early,
            late_cancellations=self.late,
            unknown_cancellations=self.unknown,
            cancellation_sources=dict(sorted(self.sources.items())),
        )


@dataclass(slots=True, kw_only=True)
class Ledger:
    orders: dict[OrderKey, OzonUnifiedOrderLine]
    returns: Counter[OrderKey]
    issues: dict[ArticleDay, set[OzonUnifiedBuyoutIssue]]
    global_issues: set[OzonUnifiedBuyoutIssue]


def _verified_cancellation(line: OzonUnifiedOrderLine) -> bool:
    if line.cancellation_evidence is OzonCancellationEvidence.VERIFIED_EVENT:
        return True
    return (
        line.scheme is OrderScheme.FBS
        and line.cancellation_stage is OzonCancellationStage.AFTER_HANDOFF
        and line.cancellation_evidence
        in {
            OzonCancellationEvidence.FBS_MARKER_AND_ACCEPTANCE,
            OzonCancellationEvidence.FBS_MARKER_AND_RETURN,
        }
    )


def _ledger(evidence: OzonUnifiedBuyoutEvidence) -> Ledger:
    issues: dict[ArticleDay, set[OzonUnifiedBuyoutIssue]] = defaultdict(set)
    global_issues: set[OzonUnifiedBuyoutIssue] = set()
    orders: dict[OrderKey, OzonUnifiedOrderLine] = {}
    by_posting: dict[str, set[OrderKey]] = defaultdict(set)
    by_sku: dict[tuple[str, str], set[OrderKey]] = defaultdict(set)
    for line in evidence.orders:
        key = line.scheme, line.posting, line.sku
        previous = orders.setdefault(key, line)
        if (
            previous != line
            or line.delivered + line.cancelled > line.quantity
            or line.conflict
            or (
                line.cancelled
                and line.cancellation_stage != OzonCancellationStage.UNKNOWN
                and not _verified_cancellation(line)
            )
        ):
            issues[line.article, line.day].add(OzonUnifiedBuyoutIssue.ORDER_CONFLICT)
            issues[previous.article, previous.day].add(OzonUnifiedBuyoutIssue.ORDER_CONFLICT)
        by_posting[line.posting].add(key)
        by_sku[line.posting, line.sku].add(key)
    for keys in by_sku.values():
        if len(keys) > 1:
            for key in keys:
                line = orders[key]
                issues[line.article, line.day].add(OzonUnifiedBuyoutIssue.ORDER_CONFLICT)

    def flag_return(item: OzonUnifiedReturn, issue: OzonUnifiedBuyoutIssue) -> None:
        candidates = by_posting.get(item.posting, set())
        if item.scheme is not None:
            candidates = {key for key in candidates if key[0] == item.scheme} or candidates
        matching = {key for key in candidates if orders[key].article == item.article}
        if not candidates:
            global_issues.add(issue)
        for key in matching or candidates:
            line = orders[key]
            issues[line.article, line.day].add(issue)

    seen: dict[int, OzonUnifiedReturn] = {}
    conflicts: set[int] = set()
    for item in evidence.returns:
        if item.occurred_at is not None and item.occurred_at.utcoffset() is not None:
            if item.occurred_at > evidence.observed_at:
                continue
        previous_return = seen.setdefault(item.id, item)
        if previous_return != item:
            conflicts.add(item.id)
            flag_return(item, OzonUnifiedBuyoutIssue.RETURN_CONFLICT)
            flag_return(previous_return, OzonUnifiedBuyoutIssue.RETURN_CONFLICT)

    matched: dict[int, OrderKey] = {}
    for return_id, item in seen.items():
        if return_id in conflicts:
            continue
        candidates = by_sku.get((item.posting, item.sku), set())
        if item.scheme is not None:
            candidates = {key for key in candidates if key[0] == item.scheme}
        if len(candidates) != 1 or orders[next(iter(candidates))].article != item.article:
            flag_return(item, OzonUnifiedBuyoutIssue.RETURN_UNMATCHED)
        else:
            matched[return_id] = next(iter(candidates))

    valid_returns = {
        return_id
        for return_id in matched
        if (moment := seen[return_id].occurred_at) is not None
        and moment.utcoffset() is not None
        and seen[return_id].quantity
    }
    replacements: Counter[int] = Counter()
    for return_id in sorted(valid_returns):
        item = seen[return_id]
        previous_id = item.source_id
        if previous_id is None or previous_id not in seen:
            continue
        if previous_id >= return_id or matched.get(previous_id) != matched[return_id]:
            flag_return(item, OzonUnifiedBuyoutIssue.RETURN_CONFLICT)
            flag_return(seen[previous_id], OzonUnifiedBuyoutIssue.RETURN_CONFLICT)
            continue
        replacements[previous_id] += 1
        if replacements[previous_id] > 1:
            flag_return(item, OzonUnifiedBuyoutIssue.RETURN_CONFLICT)

    returned: Counter[OrderKey] = Counter()
    for return_id, key in matched.items():
        if return_id in replacements:
            continue
        if return_id not in valid_returns:
            flag_return(seen[return_id], OzonUnifiedBuyoutIssue.RETURN_CONFLICT)
        else:
            returned[key] += seen[return_id].quantity
    for key, quantity in returned.items():
        order = orders[key]
        if quantity > order.delivered:
            issues[order.article, order.day].add(OzonUnifiedBuyoutIssue.RETURNS_EXCEED_DELIVERED)
    return Ledger(orders=orders, returns=returned, issues=issues, global_issues=global_issues)


def missing_order_days(evidence: OzonUnifiedBuyoutEvidence, days: int) -> dict[OrderScheme, tuple[date, ...]]:
    requested = frozenset(evidence.day - timedelta(days=offset) for offset in range(1, days + 1))
    return {
        scheme: tuple(sorted(missing))
        for scheme in OZON_ORDERS.schemes
        if (missing := requested - evidence.complete_dates.get(scheme, frozenset()))
    }


@dataclass(slots=True, kw_only=True)
class Window:
    start: date
    end: date
    missing: dict[OrderScheme, tuple[date, ...]]
    product_counts: dict[str, Counts]
    category_counts: dict[str, Counts]
    members: dict[str, tuple[str, ...]]
    categories_complete: bool
    issues: set[OzonUnifiedBuyoutIssue]

    def attempt(
        self,
        stage: OzonBuyoutStage,
        article: str,
        category: OzonUnifiedCategory | None = None,
    ) -> OzonUnifiedBuyoutAttempt:
        issues = self.issues.copy()
        category_stage = stage in {OzonBuyoutStage.CATEGORY_PRIMARY, OzonBuyoutStage.CATEGORY_BACKUP}
        members: tuple[str, ...] = ()
        if category_stage:
            if category is None:
                issues.add(OzonUnifiedBuyoutIssue.CATEGORY_UNKNOWN)
                totals = Counts()
            else:
                if not self.categories_complete:
                    issues.add(OzonUnifiedBuyoutIssue.CATEGORIES_INCOMPLETE)
                totals = self.category_counts.get(category.category_id, Counts())
                cohort = self.members.get(category.category_id, ())
                members = cohort if article in cohort else tuple(sorted((*cohort, article)))
        else:
            totals = self.product_counts.get(article, Counts())
        issues.update(totals.issues)
        if totals.unknown:
            issues.add(OzonUnifiedBuyoutIssue.CANCELLATION_STAGE_UNKNOWN)
        if totals.delivered < OZON_UNIFIED_BUYOUT.minimum_delivered_units:
            issues.add(OzonUnifiedBuyoutIssue.MINIMUM_DELIVERIES)
        percent = (
            Decimal(totals.delivered - totals.returned)
            * OZON_CABINET.percent_factor
            / Decimal(totals.delivered + totals.late)
            if not issues
            else None
        )
        return OzonUnifiedBuyoutAttempt(
            stage=stage,
            period_from=self.start,
            period_to=self.end,
            counts=totals.as_dto(),
            missing_days=self.missing,
            issues=tuple(sorted(issues)),
            category_id=category.category_id if category else None,
            category_name=category.name if category else None,
            category_members=members,
            percent=percent,
        )


def _window(
    evidence: OzonUnifiedBuyoutEvidence,
    ledger: Ledger,
    categories: dict[str, OzonUnifiedCategory],
    days: int,
) -> Window:
    start = evidence.day - timedelta(days=days)
    end = evidence.day - timedelta(days=1)
    missing = missing_order_days(evidence, days)
    issues = ledger.global_issues.copy()
    if missing:
        issues.add(OzonUnifiedBuyoutIssue.ORDER_DAYS_MISSING)
    if not evidence.returns_complete:
        issues.add(OzonUnifiedBuyoutIssue.RETURNS_INCOMPLETE)
    if evidence.unassigned_order_issue or any(start <= day <= end for day in evidence.unassigned_order_dates):
        issues.add(OzonUnifiedBuyoutIssue.ORDER_CONFLICT)

    products: dict[str, Counts] = defaultdict(Counts)
    for key, order in ledger.orders.items():
        if start <= order.day <= end:
            totals = products[order.article]
            totals.add_order(order, ledger.returns[key])
            totals.issues.update(ledger.issues.get((order.article, order.day), ()))
    for (article, day), article_issues in ledger.issues.items():
        if start <= day <= end:
            products[article].issues.update(article_issues)
    category_totals: dict[str, Counts] = defaultdict(Counts)
    members: dict[str, list[str]] = defaultdict(list)
    for article in sorted(products.keys() & categories.keys()):
        category_id = categories[article].category_id
        category_totals[category_id].add_counts(products[article])
        members[category_id].append(article)
    return Window(
        start=start,
        end=end,
        missing=missing,
        product_counts=products,
        category_counts=category_totals,
        members={category_id: tuple(articles) for category_id, articles in members.items()},
        categories_complete=products.keys() <= categories.keys(),
        issues=issues,
    )


def unified_buyout(
    evidence: OzonUnifiedBuyoutEvidence, settings: OzonUnifiedBuyoutSettings
) -> OzonUnifiedBuyoutSnapshot:
    if evidence.observed_at.utcoffset() is None:
        raise ValueError("The observation time must have a timezone")
    if evidence.observed_at.astimezone(TIME.moscow_timezone).date() < evidence.day:
        raise ValueError("The last cohort day was not closed at observation time")
    categories: dict[str, OzonUnifiedCategory] = {}
    conflicts: set[str] = set()
    for category in evidence.categories:
        previous = categories.setdefault(category.article, category)
        if previous.category_id != category.category_id:
            conflicts.add(category.article)
    for article in conflicts:
        del categories[article]

    ledger = _ledger(evidence)
    primary = _window(evidence, ledger, categories, settings.primary_days)
    spare = (
        _window(evidence, ledger, categories, settings.backup_days)
        if settings.backup_days != settings.primary_days
        else None
    )
    stages = [(OzonBuyoutStage.PRODUCT_PRIMARY, primary, False)]
    if spare is not None:
        stages.append((OzonBuyoutStage.PRODUCT_BACKUP, spare, False))
    stages.append((OzonBuyoutStage.CATEGORY_PRIMARY, primary, True))
    if spare is not None:
        stages.append((OzonBuyoutStage.CATEGORY_BACKUP, spare, True))
    products = []
    for article in sorted(evidence.articles | {line.article for line in evidence.orders}):
        attempts = []
        stage = OzonBuyoutStage.MISSING
        percent = None
        for candidate, window, category_stage in stages:
            result = window.attempt(candidate, article, categories.get(article) if category_stage else None)
            attempts.append(result)
            if result.percent is not None:
                stage, percent = candidate, result.percent
                break
        if percent is None and settings.fallback_percent is not None:
            stage, percent = OzonBuyoutStage.CABINET_DEFAULT, settings.fallback_percent
        products.append(
            OzonUnifiedBuyoutProduct(
                article=article, selected_stage=stage, percent=percent, attempts=tuple(attempts)
            )
        )
    snapshot = OzonUnifiedBuyoutSnapshot(
        store=evidence.store,
        day=evidence.day,
        observed_at=evidence.observed_at,
        snapshot_id="",
        settings=settings,
        products=tuple(products),
    )
    fingerprint = sha256(snapshot.model_dump_json().encode()).hexdigest()
    return snapshot.model_copy(update={"snapshot_id": fingerprint})
