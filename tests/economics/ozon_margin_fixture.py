from datetime import date, datetime, timedelta
from decimal import Decimal

from app.core.constants import (
    TIME,
    AdvertisingAllocation,
    AdvertisingKind,
    AdvertisingSource,
    AdvertisingState,
)
from app.dto.ozon_advertising import (
    AdvertisingFact,
    AdvertisingPeriod,
    AdvertisingSnapshot,
    AdvertisingSourceStatus,
)
from app.dto.ozon_economics import OzonOrderDay, OzonPeriodEconomics, OzonTurnoverData
from app.dto.ozon_margin import OzonMarginInputs, OzonMarginSnapshot
from app.economics.ozon_margin import calculate_day, period
from app.ozon.advertising_normalizer import kind_source, refresh_slot, source_days, spend_days
from app.ozon.advertising_read_index import AdvertisingReadIndex

T = date(2027, 1, 1)
D = date(2026, 12, 29)
S = "s"
NOW = datetime(2027, 1, 1, 14, 25, tzinfo=TIME.moscow_timezone)
OWN = (("cpc", "1200"), ("cpo_selected", "700"), ("cpo_combo", "52.88"), ("cpo_all", "1000"))


def saved(article="A", day=D, store=S):
    return OzonMarginSnapshot(
        store_slug=store,
        article=article,
        day=day,
        observed_at=NOW - (T - day),
        seller_price_day=day,
        inputs=OzonMarginInputs(
            seller_price="4226.44" if article == "B" else "4000",
            purchase=1000,
            fulfillment=50,
            commission_amount=300,
            logistics_amount=100,
            storage_amount=50,
            acquiring_amount=0,
            team_amount=0,
            vat_amount=0,
            usn_amount=0,
        ),
        buyout_percent=50,
    )


def orders(day=D, store=S):
    a = OzonOrderDay(
        store_slug=store,
        article="A",
        day=day,
        amount=20000,
        gross_amount=24000,
        cancelled_amount=4000,
        early_cancelled_amount=4000,
        ordered=5,
        cancelled=1,
        cancelled_before=1,
        fbo_ordered=3,
        fbo_cancelled=1,
        fbs_ordered=2,
    )
    b = OzonOrderDay(
        store_slug=store,
        article="B",
        day=day,
        amount="16905.76",
        gross_amount="16905.76",
        ordered=4,
        fbo_ordered=2,
        fbs_ordered=2,
    )
    return OzonTurnoverData(
        products={(store, "A"): (a,), (store, "B"): (b,)},
        confirmed_days={store: frozenset({day})},
        eligible_days={store: frozenset({day})},
        stale_stores=frozenset(),
        updated_at={(store, day): NOW - (T - day)},
    )


def fact(day, kind, amount, article, sku):
    cpc = kind == "cpc"
    return AdvertisingFact(
        day=day,
        kind=kind,
        amount=amount,
        raw_type=str(kind),
        advertised_sku=sku,
        purchased_sku=None if cpc else sku,
        article=article,
        impressions=15 if cpc else None,
        clicks=2 if cpc else None,
        allocation=AdvertisingAllocation.DIRECT if article else AdvertisingAllocation.UNALLOCATED,
    )


def reports(
    day=D,
    store=S,
    *,
    assigned=False,
    extra=None,
    own=OWN,
    missing=None,
    unavailable=(),
    over=0,
    stale=None,
    now=NOW,
):
    if extra is None:
        extra = (("cpc", "59.94"),)
    facts = [fact(day, k, v, "A", "1001") for k, v in own]
    facts.extend(fact(day, k, v, "A" if assigned else None, "9001") for k, v in extra)
    window = AdvertisingPeriod(start=day, end=day)
    today = now.date()
    stamp = now if day == today else now - (today - day) + timedelta(days=1)
    statuses = []
    for source in AdvertisingSource:
        if source == missing:
            continue
        blocked = tuple(AdvertisingKind(k) for k in unavailable if kind_source(AdvertisingKind(k)) == source)
        if source == AdvertisingSource.SELECTED and over:
            blocked = (AdvertisingKind.CPO_SELECTED, AdvertisingKind.CPO_COMBO)
        snapshot = AdvertisingSnapshot(
            store_slug=store,
            source=source,
            period=window,
            synced_at=stamp,
            finalized=day != today,
            refresh_slot=refresh_slot(stamp) if day == today else None,
            facts=tuple(f for f in facts if kind_source(f.kind) == source),
            traffic_collected=source == AdvertisingSource.CPC,
            includes_cpc=source == AdvertisingSource.CPC,
            unavailable_kinds=blocked,
            over_expenses=Decimal(over) if source == AdvertisingSource.SELECTED else 0,
        )
        statuses.append(
            AdvertisingSourceStatus(
                store_slug=store,
                source=source,
                period=window,
                snapshot=snapshot,
                state=AdvertisingState.ERROR if source == stale else AdvertisingState.READY,
                error="timeout" if source == stale else None,
                refresh_slot=snapshot.refresh_slot,
                attempted_at=stamp + timedelta(minutes=1) if source == stale else stamp,
            )
        )
    return tuple(statuses)


def result(article="A", day=D, store=S, *, statuses=None):
    statuses = reports(day, store) if statuses is None else statuses
    index = AdvertisingReadIndex(source_days(AdvertisingPeriod(start=day, end=day), statuses))
    (spend,) = spend_days((day,), index.article(article), article=article, credentials_present=True)
    return calculate_day(store, article, day, saved(article, day, store), orders(day, store), spend)


def period_result(*days):
    start, end = days[0].day, days[-1].day
    original = OzonPeriodEconomics(
        turnover=None,
        turnover_coverage=None,
        margin=None,
        roi=None,
        period_from=start.isoformat(),
        period_to=end.isoformat(),
    )
    return period(original, days, start, end)
