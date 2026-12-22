from dataclasses import asdict

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from app.access.authentication import is_active_user
from app.access.resources import has_store_marketplace
from app.core.stores import STORES
from app.dto.yandex_economics import (
    CalculationRequest,
    EconomicsOrigins,
    EconomicsResult,
    Scheme,
    SettingsChange,
    StoredValues,
)
from app.repositories import yandex_assortment
from app.repositories import yandex_economics as repository
from app.yandex import categories, category_selection, economics, economics_api, economics_history
from app.yandex import economics_shared as shared
from app.yandex.economics_advertising import apply_calculator_drr
from app.yandex.economics_calculation import CABINET_DEFAULTS, DERIVED_FIELDS, REMOVED_FIELDS, calculate
from app.yandex.economics_models import EconomicsDetail, EconomicsSettings, EconomicsTariff

router = APIRouter(prefix="/api/unit-economics-1c/yandex-market")

CABINET_FIELDS = {
    "vat_percent",
    "usn_percent",
    "company_commission_percent",
    "loss_percent",
    "disposal_cost",
    "transit_cost",
    "frequency",
    "payment_delay_weeks",
    "acquiring_percent",
}
SCENARIO_FIELDS = {
    "fulfillment_cost",
    "seller_price",
    "buyer_price",
    "pay_price",
    "advertising_mode",
    "plan_drr",
    "advertising_spend",
    "advertising_per_buyout",
    "delivery_customer",
    "middle_mile",
    "delivery_other",
    "logistics_total",
    "logistics_returns",
    "repeat_delivery",
}


def validate_manual_costs(changes):
    if any(changes.get(key) is not None for key in DERIVED_FIELDS):
        raise HTTPException(422, "Объём и возвраты рассчитываются автоматически по габаритам")


def authorize_settings(request, store, article, *, write=False):
    if not is_active_user(request.state.user):
        raise HTTPException(403, "Параметры доступны в разделе API-ключи и фоновые выгрузки администратору")
    if store not in STORES:
        raise HTTPException(404, "Кабинет не найден")
    authorize(request, store, article, write=write)


def settings_payload(store: str, article: str, scheme: str) -> EconomicsSettings:
    saved = repository.settings(store, article, shared.SCHEME)
    saved_values = {key: value for key, value in saved["values"].items() if key not in REMOVED_FIELDS}
    if article:
        state = economics.effective(store, article, scheme)
        values, origins = state.values, state.origins
    else:
        values = {**CABINET_DEFAULTS, **saved_values}
        origins = {
            **{key: "По умолчанию" for key in CABINET_DEFAULTS},
            **{key: "Настройки кабинета" for key in saved_values},
        }
    return EconomicsSettings(
        ok=True,
        article=article,
        scheme=scheme,
        revision=saved["revision"],
        overrides=saved_values,
        values=values,
        origins=origins,
        articles=sorted(yandex_assortment.active_articles(store)),
    )


@router.get("/settings/{store}")
async def read_settings(
    request: Request, store: str, article: str = "", scheme: Scheme = "FBY"
) -> JSONResponse:
    authorize_settings(request, store, article)
    return JSONResponse(
        (await run_in_threadpool(settings_payload, store, article, scheme)).model_dump(exclude_unset=True)
    )


@router.put("/settings/{store}")
async def update_settings(
    request: Request, store: str, payload: SettingsChange, article: str = ""
) -> JSONResponse:
    authorize_settings(request, store, article, write=True)
    changes = payload.values.model_dump(exclude_unset=True)
    validate_manual_costs(changes)
    if article and "company_commission_percent" in changes:
        raise HTTPException(422, "Комиссия компании задаётся в общих параметрах кабинета")
    if changes.keys() & SCENARIO_FIELDS or (not article and changes.keys() - CABINET_FIELDS):
        raise HTTPException(
            422, "Цены и план рекламы задаются в калькуляторе; закупка и тарифы — отдельно для товара"
        )
    try:
        await run_in_threadpool(
            repository.save_settings,
            store,
            article,
            shared.SCHEME,
            changes,
            payload.revision,
            str(request.state.user["full_name"]),
        )
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    await run_in_threadpool(economics.capture_today, (store,), only_article=article or None)
    return JSONResponse(
        (await run_in_threadpool(settings_payload, store, article, payload.scheme)).model_dump(
            exclude_unset=True
        )
    )


def authorize(request, store, article, *, write=False):
    if not has_store_marketplace(request.state.user, store, "YANDEX MARKET") or not is_active_user(
        request.state.user
    ):
        raise HTTPException(403, "Нет доступа к этому кабинету")
    if article and article not in yandex_assortment.active_articles(store):
        raise HTTPException(404, "Товар не входит в актуальный ассортимент YM")


def economics_response(state: EconomicsDetail) -> JSONResponse:
    return JSONResponse({"ok": True, "economics": state.model_dump(mode="json", exclude_unset=True)})


@router.get("/economics/{store}/{article:path}")
async def product_economics(
    request: Request, store: str, article: str, scheme: Scheme = "FBY"
) -> JSONResponse:
    authorize(request, store, article)
    data = await run_in_threadpool(economics.detail, store, article, scheme)
    return economics_response(data)


@router.get("/categories/{store}")
async def category_catalog(request: Request, store: str):
    authorize(request, store, "")
    try:
        tree = await run_in_threadpool(categories.catalog, store)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    return {"ok": True, **tree}


@router.post("/category-tariff/{store}/{article:path}")
async def category_tariff(
    request: Request, store: str, article: str, payload: CalculationRequest
) -> JSONResponse:
    authorize(request, store, article)
    if payload.mode != "calculator":
        raise HTTPException(400, "Категория выбирается в калькуляторе.")
    try:
        state = await run_in_threadpool(
            category_selection.select_category,
            store,
            article,
            payload.scheme,
            payload.values,
        )
    except Exception as error:
        raise HTTPException(400, safe_error(error)) from error
    return economics_response(state)


@router.put("/economics/{store}/{article:path}")
async def save_economics(request: Request, store: str, article: str, payload: SettingsChange) -> JSONResponse:
    authorize(request, store, article, write=True)
    changes = payload.values.model_dump(exclude_unset=True)
    validate_manual_costs(changes)
    if "company_commission_percent" in changes:
        raise HTTPException(422, "Комиссия компании задаётся в общих параметрах кабинета")
    try:
        await run_in_threadpool(
            repository.save_settings,
            store,
            article,
            shared.SCHEME,
            changes,
            payload.revision,
            str(request.state.user["full_name"]),
        )
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    await run_in_threadpool(economics.capture_today, (store,), only_article=article)
    return economics_response(await run_in_threadpool(economics.detail, store, article, payload.scheme))


@router.post("/calculate/{store}/{article:path}")
async def simulate(request: Request, store: str, article: str, payload: CalculationRequest) -> JSONResponse:
    """Saved manual values and explicit scenario edits retain priority."""
    authorize(request, store, article)
    scenario = payload.values.model_dump(exclude_unset=True)
    if payload.break_even:
        if payload.mode != "calculator" or payload.refresh_tariffs:
            raise HTTPException(400, "Цена без убытка рассчитывается по текущим параметрам калькулятора.")
        try:
            state = await run_in_threadpool(
                economics.break_even_scenario, store, article, payload.scheme, scenario=payload.values
            )
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        return economics_response(state)
    state = await run_in_threadpool(
        economics.detail, store, article, payload.scheme, scenario=payload.values, mode=payload.mode
    )
    if payload.refresh_tariffs:
        if payload.mode == "current":
            raise HTTPException(400, "Обновите текущий тариф отдельной кнопкой в параметрах товара.")
        try:
            quoted = await run_in_threadpool(
                economics_api.quote, store, article, payload.scheme, scenario=payload.values, persist=False
            )
        except Exception as error:
            raise HTTPException(400, safe_error(error)) from error

        overrides = {
            key: value
            for key, value in state.overrides.model_dump(exclude_unset=True).items()
            if value is not None
        }
        values = {
            **state.values.model_dump(exclude_unset=True),
            **quoted.components.model_dump(exclude_unset=True),
            **overrides,
            **{key: value for key, value in scenario.items() if value is not None},
        }
        origins = state.origins.model_dump(exclude_unset=True)
        for key in quoted.components.model_fields_set:
            if scenario.get(key) is not None:
                origins[key] = "Сценарий"
            elif overrides.get(key) is not None:
                origins[key] = "Изменено на сайте"
            else:
                origins[key] = "API: тариф сценария"
        economics.apply_sheet_logistics(values, origins, scenario=scenario)
        apply_calculator_drr(
            values, origins, state.calculator_advertising.model_dump(exclude_unset=True), scenario
        )
        state.origins = EconomicsOrigins(**origins)
        state.calculator_origins = state.origins
        state.values = StoredValues(**values)
        state.result = EconomicsResult.model_validate(
            calculate(
                values,
                advertising_spend=state.advertising_spend,
                orders_count=state.orders_count,
                scenario=scenario,
            )
        )
        state.calculator_values = state.values
        state.calculator_result = state.result
        state.tariff = EconomicsTariff.model_construct(valid=True, approximate=True, services=quoted.services)
    return economics_response(state)


def safe_error(error):
    if isinstance(error, (ValueError, KeyError)):
        return str(error)[:400]
    return "Не удалось получить данные ЯМ. Проверьте доступ API и повторите обновление."


@router.post("/refresh-tariff/{store}/{article:path}")
async def refresh_tariff(
    request: Request, store: str, article: str, payload: CalculationRequest
) -> JSONResponse:
    authorize(request, store, article, write=True)
    try:
        await run_in_threadpool(economics_api.refresh_catalog, store)
        await run_in_threadpool(economics_api.refresh_seller_prices, store)
        await run_in_threadpool(economics_api.quote, store, article, payload.scheme)
    except Exception as error:
        raise HTTPException(400, safe_error(error)) from error
    await run_in_threadpool(economics.capture_today, (store,), only_article=article)
    return economics_response(await run_in_threadpool(economics.detail, store, article, payload.scheme))


@router.get("/economics-history/{store}/{article:path}")
async def history(request: Request, store: str, article: str, scheme: Scheme = "FBY") -> JSONResponse:
    authorize(request, store, article)
    data = await run_in_threadpool(economics_history.product_history, store, article, scheme)
    payload = {
        "ok": True,
        **asdict(data),
        "audit": await run_in_threadpool(repository.audit, store, article),
    }
    return JSONResponse(jsonable_encoder(payload, exclude_unset=True))
