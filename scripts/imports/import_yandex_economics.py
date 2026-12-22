"""One-time local JSON migration; never connects to Google Sheets.

python -m scripts.imports.import_yandex_economics --input file.json
Existing source fields and website overrides are preserved on repeated imports.
"""

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, PlainSerializer, TypeAdapter

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app import db
from app.dto.yandex_economics import EconomicsValues
from app.repositories import yandex_economics as repository
from app.repositories.yandex_assortment import active_articles
from app.yandex import economics
from app.yandex.economics_calculation import REMOVED_FIELDS


class EconomicsImportRow(BaseModel):
    store_slug: str
    article: str | int
    scheme: str
    values: Annotated[
        EconomicsValues,
        BeforeValidator(
            lambda values: (
                {
                    key: value
                    for key, value in values.items()
                    if key not in REMOVED_FIELDS and key != "company_commission_percent"
                }
                if isinstance(values, dict)
                else values
            )
        ),
    ]
    source: Annotated[str, BeforeValidator(json.dumps), PlainSerializer(json.loads)] = "{}"


@dataclass(frozen=True, slots=True)
class EconomicsImportResult:
    imported: int
    skipped_inactive: int
    captured: int


def import_rows(rows: list[EconomicsImportRow]) -> EconomicsImportResult:
    stores = {row.store_slug for row in rows}
    economics.bootstrap_1c(stores)
    caches = {store: repository.sources(store) for store in stores}
    active = {store: active_articles(store) for store in stores}
    prepared, skipped = [], 0
    for row in rows:
        store, article, scheme = row.store_slug, str(row.article), row.scheme
        if scheme not in ("FBY", "FBS"):
            raise ValueError("Unknown scheme")
        if article not in active[store]:
            skipped += 1
            continue
        incoming = row.values.model_dump(exclude_none=True)
        existing = caches[store].get((article, "initial:" + scheme), {}).get("values", {})
        # Existing purchase data takes precedence; obsolete costs cannot be reintroduced.
        merged = {
            **incoming,
            **{
                key: value
                for key, value in existing.items()
                if value is not None and key not in REMOVED_FIELDS
            },
        }
        prepared.append((store, article, scheme, merged, json.loads(row.source)))
    for store, article, scheme, values, source in prepared:
        repository.save_source(store, article, "initial:" + scheme, values)
        repository.save_source(store, article, "migration:" + scheme, source, initial_only=True)
    return EconomicsImportResult(
        imported=len(prepared),
        skipped_inactive=skipped,
        captured=economics.capture_today(stores).captured,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    args = parser.parse_args()
    db.init_db()
    rows = TypeAdapter(list[EconomicsImportRow]).validate_json(args.input.read_text(encoding="utf-8"))
    print(json.dumps(asdict(import_rows(rows)), ensure_ascii=False))
