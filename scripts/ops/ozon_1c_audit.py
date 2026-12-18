import argparse
import json
from dataclasses import asdict, dataclass
from datetime import date

from app.core.constants import OzonSourceIssue
from app.economics.sources.ozon_1c_audit import SourceFinding, audit_all


@dataclass(frozen=True, slots=True, kw_only=True)
class LocalResult:
    reason: OzonSourceIssue
    action: str
    store: str | None
    article: str | None
    product_id: str | int | None
    sku: str | int | None
    sheet: str | None
    row: int | None
    identifier: str | None
    missing: tuple[str, ...]
    available: tuple[str, ...]
    day: str | None


def describe(finding: SourceFinding, day: date | None) -> LocalResult:
    actions = {
        OzonSourceIssue.INVALID_ID: "Уточнить у владельца точный целый идентификатор Ozon.",
        OzonSourceIssue.MISSING_ID: "Заполнить «Артикул ОЗОН» в указанной строке.",
        OzonSourceIssue.NO_CARD: "Сверить идентификатор с владельцем и проверить полноту каталога.",
        OzonSourceIssue.AMBIGUOUS_PRODUCT: "Уточнить кабинет и принадлежность карточки по product_id.",
        OzonSourceIssue.AMBIGUOUS_SKU: "Уточнить уникальный product_id у владельца источника.",
        OzonSourceIssue.DUPLICATE_CONFLICT: "Согласовать значения дублей перед повторным полным импортом.",
        OzonSourceIssue.EMPTY_CELL: "Заполнить пропуски подтверждёнными затратами в источнике.",
        OzonSourceIssue.FORMULA_ERROR: "Исправить формулу и проверить результат в источнике.",
        OzonSourceIssue.INVALID_NUMBER: "Проверить числовой формат и значение в источнике.",
        OzonSourceIssue.MISSING_LINK: "После проверки всех листов повторить полный импорт.",
        OzonSourceIssue.MISSING_ON_SHEETS: "Проверить идентификаторы и заполнить строку у владельца источника.",
        OzonSourceIssue.NO_SNAPSHOT: "Проверить дневной снимок и архив за указанную дату до восстановления.",
        OzonSourceIssue.MISSING_CATALOG_ID: "Проверить product_id и SKU в каталоге.",
        OzonSourceIssue.CHANGED_VALUES: "Уточнить расхождение со снимком и повторить полный импорт.",
        OzonSourceIssue.MATCHED: "Связь подтверждена. Проверить отдельные замечания по ячейкам.",
    }
    names = {
        "product_id": "Артикул ОЗОН",
        "purchase_price": "Себес, руб",
        "fulfillment_cost": "Проч.затр, руб",
        "team_commission_percent": "ДРР %",
    }
    item = finding.item
    fields = tuple(names[key] for key in finding.fields)
    linked = finding.reason in (
        OzonSourceIssue.MISSING_LINK,
        OzonSourceIssue.MATCHED,
        OzonSourceIssue.CHANGED_VALUES,
    )
    return LocalResult(
        reason=finding.reason,
        action=actions[finding.reason],
        store=item.store_slug if item else None,
        article=item.article if item else None,
        product_id=item.mp_product_id if item else None,
        sku=item.mp_sku if item else None,
        sheet=finding.sheet,
        row=finding.row,
        identifier=finding.identifier,
        missing=() if linked else fields,
        available=fields if linked else (),
        day=day.isoformat() if day and finding.reason == OzonSourceIssue.NO_SNAPSHOT else None,
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Сверить все листы OZON с каталогом и снимком 1С без записи."
    )
    parser.add_argument(
        "--day",
        type=date.fromisoformat,
        help="Дополнительно проверить наличие затрат за дату ГГГГ-ММ-ДД по Москве.",
    )
    day = parser.parse_args(argv).day
    for finding in audit_all(day=day).findings:
        print(json.dumps(asdict(describe(finding, day)), ensure_ascii=False))


if __name__ == "__main__":
    main()
