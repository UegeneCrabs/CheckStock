import argparse
import sqlite3
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import NamedTuple

from app.config import settings as app_settings
from app.core.constants import (
    ORDER_NORMALIZATION,
    OZON_CABINET,
    OZON_LOGISTICS,
    OZON_ORDERS,
    OZON_UNIFIED_BUYOUT,
    OrderScheme,
    OzonBuyoutStage,
    OzonCancellationEvidence,
    OzonCancellationStage,
)
from app.core.stores import STORES
from app.dto.common import DtoModel
from app.dto.ozon_buyout import OzonBuyoutEvidence, OzonBuyoutLine
from app.dto.ozon_cabinet import OzonBuyoutSnapshot, OzonCabinetValues
from app.dto.ozon_economics import OzonOrderDay, OzonTurnoverData
from app.dto.ozon_logistics import LogisticsReturn, ReturnLogistic, ReturnProduct
from app.dto.ozon_unified_buyout import (
    OzonUnifiedBuyoutEvidence,
    OzonUnifiedBuyoutSettings,
    OzonUnifiedBuyoutSnapshot,
    OzonUnifiedCategory,
    OzonUnifiedOrderLine,
    OzonUnifiedReturn,
)
from app.ozon.cabinet_normalizer import buyout_snapshot, effective_buyout
from app.ozon.unified_buyout import missing_order_days, unified_buyout
from scripts.diagnostics.capture_ozon_buyout import (
    CapturedOrder,
    CategoriesCapture,
    OrdersCapture,
    ReturnsCapture,
    read_capture,
    write_capture,
)


class ArchivedCabinet(NamedTuple):
    revision: int
    default_percent: float | None
    updated_at: str


class MatchedRates(DtoModel):
    article: str
    old: Decimal | None
    new: Decimal | None
    source: OzonBuyoutStage


class WindowComparison(DtoModel):
    snapshot: OzonUnifiedBuyoutSnapshot
    sources: dict[OzonBuyoutStage, int]
    rates: tuple[MatchedRates, ...]


class StoreComparison(DtoModel):
    format_version: int = OZON_UNIFIED_BUYOUT.file_format_version
    store: str
    fallback_from_local_copy: bool
    settings_updated_at: str | None
    legacy_replay_status: str
    covered_days: dict[int, dict[OrderScheme, int]]
    orders_without_article: int
    order_lines: int
    missing_categories: int
    returns_complete: bool
    known_late_fbs_units: int
    unknown_fbo_units: int
    unknown_fbs_units: int
    fbs_marker_crosscheck: dict[str, int]
    windows: tuple[WindowComparison, ...]


def _returned_at(raw: str | None) -> datetime | None:
    if not raw or raw.startswith(("0001-", "1970-")):
        return None
    try:
        moment = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return moment if moment.utcoffset() is not None else None


def _return_scheme(raw: str | None) -> OrderScheme | None:
    scheme = raw.casefold() if raw else ""
    return OrderScheme(scheme) if scheme in OrderScheme else None


def _load_evidence(
    directory: Path, day: date, store: str
) -> tuple[OzonUnifiedBuyoutEvidence, int, dict[str, int]]:
    dates: dict[OrderScheme, set[date]] = {scheme: set() for scheme in OZON_ORDERS.schemes}
    start = day - timedelta(days=OZON_CABINET.max_period_days)
    window = {start + timedelta(days=offset) for offset in range((day - start).days)}
    observed: list[datetime] = []
    raw_lines: dict[tuple[OrderScheme, str, str], list[CapturedOrder]] = defaultdict(list)
    unassigned_dates: set[date] = set()
    unassigned_count = 0
    returns_path = directory / f"{store}-returns.json.gz"
    categories_path = directory / f"{store}-categories.json.gz"
    returns = read_capture(returns_path, ReturnsCapture) if returns_path.is_file() else None
    categories = read_capture(categories_path, CategoriesCapture) if categories_path.is_file() else None
    for scheme in OZON_ORDERS.schemes:
        for path in sorted(directory.glob(f"{store}-{scheme.value}-*.json.gz")):
            chunk = read_capture(path, OrdersCapture)
            if chunk.start >= chunk.end or chunk.end > day:
                raise ValueError(f"{store}/{scheme}: incompatible posting capture period")
            observed.append(chunk.observed_at)
            covered = {
                chunk.start + timedelta(days=offset) for offset in range((chunk.end - chunk.start).days)
            }
            if not chunk.issues:
                dates[scheme].update(covered & window)
            for line in chunk.lines:
                if not start <= line.day < day:
                    continue
                if not line.article:
                    unassigned_count += 1
                    unassigned_dates.add(line.day)
                    continue
                key = (scheme, line.posting, line.sku)
                if line not in raw_lines[key]:
                    raw_lines[key].append(line)
    if not observed:
        raise ValueError(f"{store}: no captured evidence")
    order_observation = max(observed)
    if returns and returns.observed_at >= order_observation:
        observed.append(returns.observed_at)
    else:
        returns = None
    if categories and categories.observed_at >= order_observation:
        observed.append(categories.observed_at)
    else:
        categories = None
    observation = max(observed)

    corroborated: Counter[tuple[str, str, str]] = Counter()
    if returns:
        superseded = {item.source_id for item in returns.rows if item.source_id}
        for item in returns.rows:
            moment = _returned_at(item.occurred_at)
            if (
                item.id not in superseded
                and _return_scheme(item.scheme) is OrderScheme.FBS
                and item.kind == OZON_UNIFIED_BUYOUT.cancellation_return_type
                and item.sku is not None
                and item.article
                and item.quantity is not None
                and item.quantity > 0
                and moment is not None
                and moment <= observation
            ):
                corroborated[item.posting, str(item.sku), item.article] += item.quantity
    lines = []
    crosscheck: Counter[str] = Counter()
    for key, variants in raw_lines.items():
        scheme, _, _ = key
        for raw in variants:
            status = raw.status
            cancelled = raw.quantity if ORDER_NORMALIZATION.cancellation_status_marker in status else 0
            delivered = (
                raw.quantity if not cancelled and status in ORDER_NORMALIZATION.delivered_statuses else 0
            )
            stage = OzonCancellationStage.UNKNOWN
            source = OzonCancellationEvidence.ABSENT
            if scheme is OrderScheme.FBS and cancelled:
                supported = corroborated[raw.posting, raw.sku, raw.article] == cancelled
                if raw.cancelled_after_ship is not None:
                    source = OzonCancellationEvidence.FBS_MARKER_UNCONFIRMED
                    label = "true" if raw.cancelled_after_ship else "false"
                    corroboration = "matched_cancel_return" if supported else "no_matching_full_cancel_return"
                    crosscheck[f"{label}_{corroboration}"] += cancelled
                if raw.cancelled_after_ship is True and (raw.acceptance_present or supported):
                    stage = OzonCancellationStage.AFTER_HANDOFF
                    source = (
                        OzonCancellationEvidence.FBS_MARKER_AND_ACCEPTANCE
                        if raw.acceptance_present
                        else OzonCancellationEvidence.FBS_MARKER_AND_RETURN
                    )
            lines.append(
                OzonUnifiedOrderLine(
                    scheme=scheme,
                    posting=raw.posting,
                    sku=raw.sku,
                    article=raw.article,
                    day=raw.day,
                    quantity=raw.quantity,
                    delivered=delivered,
                    cancelled=cancelled,
                    cancellation_stage=stage,
                    cancellation_evidence=source,
                    conflict=len(variants) > 1
                    or (
                        not cancelled
                        and not delivered
                        and status not in OZON_UNIFIED_BUYOUT.in_transit_statuses
                    )
                    or any(
                        type(value) is not int or value != cancelled for value in raw.partial_cancellations
                    ),
                )
            )
    client_returns = tuple(
        OzonUnifiedReturn(
            id=row.id,
            source_id=row.source_id,
            scheme=_return_scheme(row.scheme),
            posting=row.posting,
            sku=str(row.sku) if row.sku is not None else "",
            article=row.article or "",
            quantity=row.quantity if row.quantity is not None and row.quantity > 0 else 0,
            occurred_at=_returned_at(row.occurred_at),
        )
        for row in (returns.rows if returns else ())
        if row.kind == OZON_LOGISTICS.client_return_type
    )
    return (
        OzonUnifiedBuyoutEvidence(
            store=store,
            day=day,
            observed_at=observation,
            complete_dates={s: frozenset(v) for s, v in dates.items()},
            orders=tuple(lines),
            returns=client_returns,
            returns_complete=returns is not None,
            categories=tuple(
                OzonUnifiedCategory(article=row.article, category_id=str(row.category_id), name=row.name)
                for row in (categories.rows if categories else ())
                if row.category_id and row.article and str(row.category_id) != "0"
            ),
            unassigned_order_dates=frozenset(unassigned_dates),
        ),
        unassigned_count,
        dict(sorted(crosscheck.items())),
    )


def _read_settings(path: Path) -> dict[str, ArchivedCabinet]:
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.execute("PRAGMA query_only=ON")
        placeholders = ", ".join("?" for _ in STORES)
        return {
            store: ArchivedCabinet(
                revision, OzonCabinetValues.model_validate_json(payload).buyout.default_percent, updated
            )
            for store, revision, payload, updated in db.execute(
                "SELECT store_slug, revision, payload, updated_at FROM ozon_cabinet_settings "
                f"WHERE store_slug IN ({placeholders})",
                tuple(STORES),
            )
        }


def _legacy_snapshot(evidence: OzonUnifiedBuyoutEvidence) -> tuple[OzonBuyoutSnapshot | None, str]:
    start = evidence.day - timedelta(days=OZON_CABINET.default_period_days)
    items = tuple(item for item in evidence.orders if start <= item.day < evidence.day)
    if not evidence.returns_complete or missing_order_days(evidence, OZON_CABINET.default_period_days):
        return None, "coverage_incomplete"
    if any(item.conflict for item in items) or any(day >= start for day in evidence.unassigned_order_dates):
        return None, "order_conflict"
    orders = defaultdict(list)
    for item in items:
        orders[evidence.store, item.article].append(
            OzonOrderDay(
                store_slug=evidence.store,
                article=item.article,
                day=item.day,
                amount=Decimal(0),
                ordered=item.quantity - item.cancelled,
                received=item.delivered,
                cancelled=item.cancelled,
            )
        )
    days = frozenset.intersection(*(evidence.complete_dates[scheme] for scheme in OZON_ORDERS.schemes))
    turnover = OzonTurnoverData(
        products={key: tuple(rows) for key, rows in orders.items()},
        confirmed_days={evidence.store: days},
        stale_stores=frozenset(),
        eligible_days={evidence.store: days},
        updated_at={},
    )
    selected = {item.posting for item in items}
    try:
        snapshot = buyout_snapshot(
            evidence.store,
            tuple(evidence.articles),
            OzonBuyoutEvidence(
                turnover=turnover,
                lines=tuple(
                    OzonBuyoutLine(
                        order_key=item.posting,
                        line_key=item.sku,
                        article=item.article,
                        sold_quantity=item.delivered,
                        cancelled_quantity=item.cancelled,
                    )
                    for item in items
                ),
                returns=tuple(
                    LogisticsReturn(
                        id=item.id,
                        source_id=item.source_id,
                        posting_number=item.posting,
                        type=OZON_LOGISTICS.client_return_type,
                        product=ReturnProduct(sku=item.sku, offer_id=item.article, quantity=item.quantity),
                        logistic=ReturnLogistic(return_date=item.occurred_at),
                    )
                    for item in evidence.returns
                    if item.posting in selected
                ),
            ),
            evidence.observed_at,
        )
    except ValueError:
        return None, "legacy_validation_failed"
    if snapshot.day != evidence.day:
        return None, "different_legacy_calendar_day"
    return snapshot, "replayed"


def _compare(
    evidence: OzonUnifiedBuyoutEvidence,
    archived: ArchivedCabinet | None,
    primary: int,
    backups: tuple[int, ...],
    missing_articles: int,
    crosscheck: dict[str, int],
) -> StoreComparison:
    legacy, status = _legacy_snapshot(evidence)
    fallback = archived.default_percent if archived else None
    old_rates: dict[str, Decimal | None] = {}
    if legacy is not None:
        for article in sorted({item.article for item in evidence.orders}):
            old = effective_buyout(article, legacy, evidence.observed_at, fallback).percent
            old_rates[article] = Decimal(str(old)) if old is not None else None
    windows = []
    for backup in backups:
        settings = OzonUnifiedBuyoutSettings(
            primary_days=primary,
            backup_days=backup,
            fallback_percent=Decimal(str(fallback)) if fallback is not None else None,
            revision=archived.revision if archived else None,
        )
        snapshot = unified_buyout(evidence, settings)
        windows.append(
            WindowComparison(
                snapshot=snapshot,
                sources=dict(Counter(row.selected_stage for row in snapshot.products)),
                rates=tuple(
                    MatchedRates(
                        article=row.article,
                        old=old_rates.get(row.article),
                        new=row.percent,
                        source=row.selected_stage,
                    )
                    for row in snapshot.products
                ),
            )
        )
    covered = {
        days: {
            scheme: days - len(missing_order_days(evidence, days).get(scheme, ()))
            for scheme in OZON_ORDERS.schemes
        }
        for days in sorted({primary, *backups})
    }
    categories = {entry.article for entry in evidence.categories}
    active_articles = {line.article for line in evidence.orders}
    return StoreComparison(
        store=evidence.store,
        fallback_from_local_copy=fallback is not None,
        settings_updated_at=archived.updated_at if archived else None,
        legacy_replay_status=status,
        covered_days=covered,
        orders_without_article=missing_articles,
        order_lines=len(evidence.orders),
        missing_categories=len(active_articles - categories),
        returns_complete=evidence.returns_complete,
        known_late_fbs_units=sum(
            line.cancelled
            for line in evidence.orders
            if line.scheme is OrderScheme.FBS
            and line.cancellation_stage == OzonCancellationStage.AFTER_HANDOFF
        ),
        unknown_fbo_units=sum(line.cancelled for line in evidence.orders if line.scheme is OrderScheme.FBO),
        unknown_fbs_units=sum(
            line.cancelled
            for line in evidence.orders
            if line.scheme is OrderScheme.FBS and line.cancellation_stage == OzonCancellationStage.UNKNOWN
        ),
        fbs_marker_crosscheck=crosscheck,
        windows=tuple(windows),
    )


def _write(path: Path, content: str) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def _rounded(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _show(value: Decimal | None) -> str:
    if value is None:
        return "—"
    return format(_rounded(value), "f").replace(".", ",") + "%"


def _report(results: tuple[StoreComparison, ...], day: date) -> str:
    coverage = [
        "| Кабинет | Дни с завершённым обходом FBO/FBS | Возвраты | Строки заказов | FBO с неизвестным моментом, шт. | FBS с неизвестным моментом, шт. | FBS поздние по двум признакам, шт. | Без категории, артикулов |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]
    comparison = [
        "| Кабинет | Окно | Товар осн. / зап. | Категория осн. / зап. | Настройка | Нет данных | Оба процента | Изменились | Из них ≥ 10 п. п. | % → нет данных | Нет данных → % | Повтор версии 2 |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    examples = [
        "| Кабинет | Окно | Артикул | Версия 2 | Версия 3 | Ступень версии 3 |",
        "|---|---|---|---:|---:|---|",
    ]
    for result in results:
        name = STORES[result.store].name
        days = "; ".join(
            f"{span} дн. {counts[OrderScheme.FBO]}/{counts[OrderScheme.FBS]}"
            for span, counts in result.covered_days.items()
        )
        returns = "обход завершён" if result.returns_complete else "неполные"
        coverage.append(
            f"| {name} | {days} | {returns} | {result.order_lines} | {result.unknown_fbo_units} | "
            f"{result.unknown_fbs_units} | {result.known_late_fbs_units} | {result.missing_categories} |"
        )
        for window in result.windows:
            values = window.sources
            counts = {stage: values.get(stage, 0) for stage in OzonBuyoutStage}
            pair = tuple(
                (row.old, row.new) for row in window.rates if row.old is not None and row.new is not None
            )
            differences = tuple(_rounded(new) - _rounded(old) for old, new in pair)
            changed = sum(difference != 0 for difference in differences)
            major = sum(abs(difference) >= 10 for difference in differences)
            lost = sum(row.old is not None and row.new is None for row in window.rates)
            gained = (
                str(sum(row.old is None and row.new is not None for row in window.rates))
                if result.legacy_replay_status == "replayed"
                else "—"
            )
            span = f"{window.snapshot.settings.primary_days}/{window.snapshot.settings.backup_days}"
            comparison.append(
                f"| {name} | {span} | {counts[OzonBuyoutStage.PRODUCT_PRIMARY]} / {counts[OzonBuyoutStage.PRODUCT_BACKUP]} | "
                f"{counts[OzonBuyoutStage.CATEGORY_PRIMARY]} / {counts[OzonBuyoutStage.CATEGORY_BACKUP]} | "
                f"{counts[OzonBuyoutStage.CABINET_DEFAULT]} | {counts[OzonBuyoutStage.MISSING]} | {len(pair)} | "
                f"{changed} | {major} | {lost} | {gained} | {result.legacy_replay_status} |"
            )
            sample = sorted(
                (
                    row
                    for row in window.rates
                    if result.legacy_replay_status == "replayed" and _show(row.old) != _show(row.new)
                ),
                key=lambda row: (
                    -abs(row.old - row.new) if row.old is not None and row.new is not None else Decimal(0),
                    row.article,
                ),
            )[:3]
            for row in sample:
                examples.append(
                    f"| {name} | {span} | {row.article} | {_show(row.old)} | {_show(row.new)} | {row.source.value} |"
                )
    return "\n".join(
        [
            "# Сравнение выкупа Ozon",
            "",
            f"Дата расчёта {day:%d.%m.%Y}. Заказы отбираются по московским датам.",
            "Версия 2 воспроизведена на той же выгрузке с окном 30 дней. Запасной процент и ревизия взяты из локальной копии настроек.",
            "Выгрузка хранит статусы отправлений. Самостоятельный признак отмены по коду причины из действующего нормализатора в этом сравнении не восстановлен.",
            "В сравнении участвуют артикулы с заказами в 90-дневной выборке. Изменения считаются по отображаемому проценту с двумя знаками после запятой.",
            "Категории соответствуют состоянию при наблюдении. Неизвестные отмены исключают достоверную оценку ступени.",
            "Полнота обхода заказов относится к ответам API за период. Полнота классификации отмен проверяется отдельно.",
            "",
            "## Покрытие",
            "",
            *coverage,
            "",
            "## Сравнение",
            "",
            *comparison,
            "",
            "## Примеры различий",
            "",
            *examples,
            "",
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Сравнить старую и новую методологии выкупа вне рабочих расчётов."
    )
    parser.add_argument("--capture", type=Path, required=True)
    parser.add_argument("--day", type=date.fromisoformat, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--local-settings", type=Path, default=app_settings.database_path)
    parser.add_argument("--primary-days", type=int, default=OZON_CABINET.default_period_days)
    parser.add_argument("--backup-days", type=int, action="append")
    parser.add_argument("--store", choices=STORES, action="append")
    args = parser.parse_args()
    backups = tuple(
        sorted(
            set(args.backup_days or (OZON_UNIFIED_BUYOUT.backup_period_days, OZON_CABINET.max_period_days))
        )
    )
    for backup in backups:
        OzonUnifiedBuyoutSettings(primary_days=args.primary_days, backup_days=backup)
    cabinets = _read_settings(args.local_settings)
    results = tuple(
        _compare(evidence, cabinets.get(store), args.primary_days, backups, missing, crosscheck)
        for store in (args.store or STORES)
        for evidence, missing, crosscheck in (_load_evidence(args.capture, args.day, store),)
    )
    args.output.mkdir(parents=True, exist_ok=True)
    for result in results:
        write_capture(args.output / f"{result.store}.json.gz", result)
    _write(args.output / "comparison.md", _report(results, args.day))


if __name__ == "__main__":
    main()
