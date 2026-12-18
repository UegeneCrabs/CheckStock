from datetime import date, datetime, timedelta

from fastapi import Request
from fastapi.concurrency import run_in_threadpool
from pydantic import JsonValue, ValidationError

from app.agents import reports
from app.analytics import analyzer
from app.core.constants import WB_ANALYZER
from app.core.domain import MOSCOW_TIMEZONE
from app.dto.agent_analyzer import (
    AnalyzerPeriods,
    AnalyzerProduct,
    AnalyzerTraffic,
    AnalyzerValues,
    WebsiteAnalyzerRow,
    WebsiteAnalyzerSnapshot,
)
from app.dto.agent_query import ReportQuery
from app.dto.identity import User


def validate_snapshot(source: object) -> WebsiteAnalyzerSnapshot:
    try:
        return WebsiteAnalyzerSnapshot.model_validate(source)
    except ValidationError as error:
        raise RuntimeError("invalid_analyzer_source") from error


def load_wb(store: str, week: date | None, user: User, now: datetime) -> WebsiteAnalyzerSnapshot:
    selected = week or now.date()
    selected -= timedelta(days=selected.weekday())
    if selected < WB_ANALYZER.first_week or selected > now.date():
        raise ValueError("invalid_week")
    source = analyzer.load((store,), selected, user, now=now, include_notes=False, include_current_roi=False)
    return validate_snapshot(source)


def project(row: WebsiteAnalyzerRow, periods: AnalyzerPeriods, *, wb: bool) -> AnalyzerProduct:
    if not wb and len(row.cart_sources) != len(periods.traffic_days):
        raise ValueError("invalid_cart_dates")
    traffic = tuple(
        AnalyzerTraffic(
            day=day,
            carts=carts,
            impressions=impressions,
            clicks=clicks,
            ctr_percent=ctr,
            cart_source=None if wb else row.cart_sources[index],
            ctr_quality=row.quality.get(f"ctr{index}"),
        )
        for index, (day, carts, impressions, clicks, ctr) in enumerate(
            zip(periods.traffic_days, row.carts, row.impressions, row.clicks, row.ctr, strict=True)
        )
    )
    return AnalyzerProduct(
        **{field: getattr(row, field) for field in AnalyzerValues.model_fields},
        metric_article=row.article.partition(" / ")[0].strip() if wb else row.article,
        traffic=traffic,
        period_impressions=row.weights.impressions,
        period_clicks=row.weights.clicks,
        period_ctr_quality=row.quality.get("totalCtr"),
        stock_days_quality=row.quality.get("stockDays"),
        forecast_unavailable_reason=row.reasons.get("forecast"),
    )


async def execute(
    request: Request, query: ReportQuery, user: User, *, paginate: bool
) -> dict[str, JsonValue]:
    assert query.store is not None
    wb = query.marketplace == "WB"
    if wb:
        snapshot = await run_in_threadpool(
            load_wb, query.store, query.week, user, datetime.now(MOSCOW_TIMEZONE)
        )
    else:
        service = request.app.state.container.yandex_analytics
        source = await run_in_threadpool(service.analyzer, (query.store,), query.week)
        snapshot = validate_snapshot(source)
    try:
        periods = AnalyzerPeriods.model_validate(
            {
                **snapshot.model_dump(exclude={"rows"}),
                "week": snapshot.period_from,
                "metric_identity": "wb_card" if wb else "full_article",
            }
        )
        rows = [
            project(item, periods, wb=wb).model_dump(mode="json")
            for item in snapshot.rows
            if not query.article
            or item.article == query.article
            or (wb and item.article.partition(" / ")[0].strip() == query.article)
        ]
    except ValueError as error:
        raise RuntimeError("invalid_analyzer_source") from error
    rows = reports.filtered(rows, query.model_copy(update={"article": None}))
    page_query = query.model_copy(
        update={
            "sort_by": query.sort_by or "turnover_today_rub",
            **({} if paginate else {"offset": 0, "limit": max(1, len(rows))}),
        }
    )
    result = reports.page(
        rows,
        page_query,
        sort_fields=("turnover_forecast_rub", "turnover_today_rub", "period_ctr_percent", "stock_days"),
    )
    warnings = [
        "CTR относится к рекламе. Корзины из отдельного источника не подтверждают рекламную конверсию.",
        "Прогноз ТО относится к текущему московскому дню. Запас в днях использует текущий сток площадки и спрос предыдущей завершённой недели.",
        "null означает неизвестное значение. При частичном остатке оценка запаса может быть неполной.",
    ]
    if wb:
        warnings.append(
            "Реклама, корзины, оборот и прогноз могут повторяться у размеров одной карточки WB внутри магазина."
        )
    else:
        warnings.append("Корзины привязаны к дате отчёта Маркета. Границы суток не подтверждены.")
    return reports.envelope(query, {**result, "context": periods.model_dump(mode="json")}, warnings)
