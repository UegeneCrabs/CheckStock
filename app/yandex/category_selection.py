"""Quote a selected leaf category for a calculator scenario, without changing the offer."""

from app.dto.yandex_economics import EconomicsValues, StoredValues
from app.yandex import categories, economics, economics_api
from app.yandex.economics_models import EconomicsCategory, EconomicsDetail, EconomicsTariff


def select_category(store: str, article: str, scheme: str, scenario: EconomicsValues) -> EconomicsDetail:
    tree = categories.catalog(store)
    by_id = {item["id"]: item for item in tree["items"]}
    selected = by_id.get(scenario.category_id)
    if selected is None:
        raise ValueError("Выберите категорию из справочника ЯМ.")
    if not selected["leaf"]:
        raise ValueError("У категории есть подкатегории. Выберите конечную подкатегорию.")
    path, node = [], selected
    while node is not None:
        path.insert(0, {"id": node["id"], "name": node["name"]})
        node = by_id.get(node["parent_id"])
    scenario_values = {**scenario.model_dump(exclude_unset=True), "category_name": selected["name"]}
    scenario_values.pop("commission_percent", None)
    quoted = economics_api.quote(
        store, article, scheme, scenario=EconomicsValues.model_construct(**scenario_values), persist=False
    )
    if quoted.components.commission_percent is None:
        raise ValueError("ЯМ не вернул комиссию выбранной категории.")
    updated = {
        **scenario_values,
        **{
            key: value
            for key, value in quoted.components.model_dump(exclude_unset=True).items()
            if key == "commission_percent" or scenario_values.get(key) is None
        },
    }
    result = economics.detail(
        store, article, scheme, scenario=EconomicsValues.model_construct(**updated), mode="calculator"
    )
    for key in quoted.components.model_fields_set:
        if key == "commission_percent" or scenario_values.get(key) is None:
            setattr(result.origins, key, "API: тариф выбранной категории")
    result.category = EconomicsCategory(
        **{
            "category_id": selected["id"],
            "category_name": selected["name"],
            "path": path,
            "leaf": True,
        }
    )
    result.category_scenario = StoredValues(**updated)
    result.tariff = EconomicsTariff.model_construct(valid=True, approximate=True, services=quoted.services)
    return result
