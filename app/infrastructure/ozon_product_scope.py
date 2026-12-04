from collections.abc import Iterator
from itertools import batched

from sqlalchemy import tuple_
from sqlalchemy.sql.elements import ColumnElement

from app.core.constants import DATABASE, DatabaseDialect


def product_text_values(dialect: str) -> str:
    if dialect == DatabaseDialect.POSTGRESQL:
        return "SELECT json_array_elements_text(CAST(? AS json))"
    return "SELECT value FROM json_each(?)"


type OzonProductKeys = frozenset[tuple[str, str]]


def product_key_filters(
    store: ColumnElement[str], product: ColumnElement[str], keys: OzonProductKeys | None
) -> Iterator[tuple[ColumnElement[bool], ...]]:
    if keys is None:
        yield ()
        return
    for batch in batched(sorted(keys), DATABASE.product_key_batch_size, strict=False):
        if len(batch) == 1:
            ((store_slug, value),) = batch
            yield store == store_slug, product == value
        else:
            yield (tuple_(store, product).in_(batch),)
