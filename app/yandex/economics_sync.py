"""Scheduled and manual economics updates; never writes to a marketplace or sheet."""

from pydantic import BaseModel, RootModel

from app.core.stores import StoreSlug
from app.yandex import economics, economics_api, tokens
from app.yandex.economics_models import TariffFailures

JOB = "yandex_economics_sync"


class StoreEconomicsSync(BaseModel):
    ok: bool
    captured: int
    closed: int
    updated: int | None = None
    selected: int | None = None
    skipped_inactive: int | None = None
    missing: TariffFailures | None = None
    error: str | None = None


class EconomicsSync(RootModel[dict[str, StoreEconomicsSync]]):
    pass


def sync_all(store_slugs: tuple[StoreSlug, ...] | None = None) -> EconomicsSync:
    stores = tuple(
        store
        for store in (store_slugs if store_slugs is not None else tokens.stores_with_credentials())
        if tokens.has_credentials(store)
    )
    result = {}
    economics.bootstrap_1c(stores)
    for store in stores:
        try:
            report = economics_api.refresh_store(store)
            missing = report.missing
            payload = {"ok": not missing, **report.model_dump()}
            if missing:
                examples = "; ".join(f"{item.key}: {item.error}" for item in missing[:5])
                payload["error"] = f"Тарифы не получены для {len(missing)} позиций. {examples}"
        except Exception as error:
            payload = {"ok": False, "error": f"{type(error).__name__}: {str(error)[:700]}"}
        result[store] = StoreEconomicsSync(
            **payload,
            captured=economics.capture_today((store,)).captured,
            closed=economics.close_days((store,))["closed"],
        )
    return EconomicsSync(result)
