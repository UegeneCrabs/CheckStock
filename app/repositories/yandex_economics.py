import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select

from app.dto.yandex_economics import StoredValues
from app.infrastructure.yandex_economics_orm import yandex_economics_settings
from app.repositories.core import WRITE_LOCK, get_connection, read_connection


def now():
    return datetime.now(UTC).isoformat()


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True)


def settings(store, article, scheme):
    if scheme == "COMMON":
        from app.yandex.economics_shared import settings as common_settings

        return common_settings(all_settings(store), article)
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM yandex_economics_settings WHERE store_slug=? AND article=? AND scheme=?",
            (store, article, scheme),
        ).fetchone()
    return {**dict(row), "values": json.loads(row["payload_json"])} if row else {"revision": 0, "values": {}}


def all_settings(store):
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM yandex_economics_settings WHERE store_slug=?", (store,)).fetchall()
    return {
        (row["article"], row["scheme"]): {**dict(row), "values": json.loads(row["payload_json"])}
        for row in rows
    }


@dataclass(frozen=True, slots=True)
class CalculationSetting:
    article: str
    scheme: str
    updated_at: str
    values: StoredValues


def get_calculation_settings(store: str, article: str) -> list[CalculationSetting]:
    settings = yandex_economics_settings.c
    statement = select(settings.article, settings.scheme, settings.updated_at, settings.payload_json).where(
        settings.store_slug == store, settings.article.in_(("", article))
    )
    with read_connection() as conn:
        return [
            CalculationSetting(sku, scheme, updated_at, StoredValues.model_validate_json(payload))
            for sku, scheme, updated_at, payload in conn.execute(statement)
        ]


def save_settings(store, article, scheme, changes, revision, actor):
    timestamp = now()
    with WRITE_LOCK, get_connection() as conn:
        row = conn.execute(
            "SELECT revision,payload_json FROM yandex_economics_settings WHERE store_slug=? AND article=? AND scheme=?",
            (store, article, scheme),
        ).fetchone()
        old_revision = row["revision"] if row else 0
        if old_revision != revision:
            raise ValueError("Параметры уже изменены. Обновите карточку перед сохранением.")
        before = json.loads(row["payload_json"]) if row else {}
        if row is None and scheme == "COMMON":
            from app.yandex.economics_shared import settings as common_settings

            legacy = conn.execute(
                "SELECT * FROM yandex_economics_settings WHERE store_slug=? AND article=?",
                (store, article),
            ).fetchall()
            records = {
                (article, item["scheme"]): {**dict(item), "values": json.loads(item["payload_json"])}
                for item in legacy
            }
            before = common_settings(records, article)["values"]
        after = {**before, **changes}
        after = {key: value for key, value in after.items() if value is not None}
        result = conn.execute(
            """INSERT INTO yandex_economics_settings
               (store_slug,article,scheme,revision,payload_json,updated_at,updated_by)
               VALUES (?,?,?,?,?,?,?)
               ON CONFLICT(store_slug,article,scheme) DO UPDATE SET
               revision=excluded.revision,payload_json=excluded.payload_json,
               updated_at=excluded.updated_at,updated_by=excluded.updated_by
               WHERE yandex_economics_settings.revision=?""",
            (store, article, scheme, revision + 1, encode(after), timestamp, actor, revision),
        )
        if result.rowcount != 1:
            raise ValueError("Параметры уже изменены. Обновите карточку.")
        conn.execute(
            "INSERT INTO yandex_economics_audit (id,store_slug,article,scheme,payload_json,created_at,actor) VALUES (?,?,?,?,?,?,?)",
            (
                uuid.uuid4().hex,
                store,
                article,
                scheme,
                encode({"before": before, "after": after}),
                timestamp,
                actor,
            ),
        )
        # Cabinet taxes and company commission do not depend on the selling model.
        shared_changes = {
            key: changes[key]
            for key in ("company_commission_percent", "vat_percent", "usn_percent")
            if key in changes
        }
        if not article and shared_changes and scheme in {"FBY", "FBS"}:
            other_scheme = "FBS" if scheme == "FBY" else "FBY"
            other = conn.execute(
                "SELECT revision,payload_json FROM yandex_economics_settings "
                "WHERE store_slug=? AND article='' AND scheme=?",
                (store, other_scheme),
            ).fetchone()
            other_before = json.loads(other["payload_json"]) if other else {}
            other_after = {
                **other_before,
                **shared_changes,
            }
            other_after = {key: value for key, value in other_after.items() if value is not None}
            other_revision = other["revision"] if other else 0
            updated = conn.execute(
                "INSERT INTO yandex_economics_settings "
                "(store_slug,article,scheme,revision,payload_json,updated_at,updated_by) VALUES (?,'',?,?,?,?,?) "
                "ON CONFLICT(store_slug,article,scheme) DO UPDATE SET revision=excluded.revision, "
                "payload_json=excluded.payload_json,updated_at=excluded.updated_at,updated_by=excluded.updated_by "
                "WHERE yandex_economics_settings.revision=?",
                (
                    store,
                    other_scheme,
                    other_revision + 1,
                    encode(other_after),
                    timestamp,
                    actor,
                    other_revision,
                ),
            )
            if updated.rowcount != 1:
                raise ValueError("Параметры кабинета уже изменены. Обновите страницу.")
            conn.execute(
                "INSERT INTO yandex_economics_audit (id,store_slug,article,scheme,payload_json,created_at,actor) "
                "VALUES (?,?,'',?,?,?,?)",
                (
                    uuid.uuid4().hex,
                    store,
                    other_scheme,
                    encode({"before": other_before, "after": other_after}),
                    timestamp,
                    actor,
                ),
            )
        conn.commit()
    return settings(store, article, scheme)


def source(store, article, name):
    with get_connection() as conn:
        row = conn.execute(
            "SELECT payload_json,updated_at FROM yandex_economics_sources WHERE store_slug=? AND article=? AND source=?",
            (store, article, name),
        ).fetchone()
    return {"values": json.loads(row["payload_json"]), "updated_at": row["updated_at"]} if row else {}


def sources(store, articles=None, *, include_day_inputs=True):
    if articles is not None and not articles:
        return {}
    article_filter = ""
    parameters = (store,)
    if articles is not None:
        article_filter = " AND article IN (" + ",".join("?" for _ in articles) + ")"
        parameters += tuple(articles)
    if not include_day_inputs:
        article_filter += " AND source NOT LIKE ?"
        parameters += ("day-input:%",)
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM yandex_economics_sources WHERE store_slug=?" + article_filter, parameters).fetchall()
    return {
        (row["article"], row["source"]): {
            "values": json.loads(row["payload_json"]),
            "updated_at": row["updated_at"],
        }
        for row in rows
    }


def current_sources(store, articles=None):
    return sources(store, articles, include_day_inputs=False)


def catalog_group_ids(store):
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT article,payload_json FROM yandex_economics_sources "
            "WHERE store_slug=? AND source='catalog_group'",
            (store,),
        ).fetchall()
    return {
        row["article"]: group_id
        for row in rows
        if (group_id := str(json.loads(row["payload_json"]).get("group_id") or "").strip())
    }


def save_source(store, article, source, values, *, updated_at=None, initial_only=False):
    timestamp = updated_at or now()
    conflict = (
        "DO NOTHING"
        if initial_only
        else "DO UPDATE SET payload_json=excluded.payload_json,updated_at=excluded.updated_at"
    )
    with WRITE_LOCK, get_connection() as conn:
        conn.execute(
            "INSERT INTO yandex_economics_sources (store_slug,article,source,payload_json,updated_at) VALUES (?,?,?,?,?) "
            "ON CONFLICT(store_slug,article,source) " + conflict,
            (store, article, source, encode(values), timestamp),
        )
        conn.commit()


def save_sources(store, entries, *, updated_at=None):
    """Publish one store's category checks atomically, without touching manual settings."""
    timestamp = updated_at or now()
    rows = [(store, article, source, encode(values), timestamp) for article, source, values in entries]
    with WRITE_LOCK, get_connection() as conn:
        conn.executemany(
            "INSERT INTO yandex_economics_sources (store_slug,article,source,payload_json,updated_at) "
            "VALUES (?,?,?,?,?) ON CONFLICT(store_slug,article,source) DO UPDATE SET "
            "payload_json=excluded.payload_json,updated_at=excluded.updated_at",
            rows,
        )
        conn.commit()


def save_day(store, article, scheme, day, payload):
    with WRITE_LOCK, get_connection() as conn:
        conn.execute(
            """INSERT INTO yandex_economics_daily (store_slug,article,scheme,day,payload_json,captured_at)
               VALUES (?,?,?,?,?,?) ON CONFLICT(store_slug,article,scheme,day) DO NOTHING""",
            (store, article, scheme, day, encode(payload), now()),
        )
        conn.commit()


def history(store, start, end, *, articles=None):
    if articles is not None and not articles:
        return []
    article_filter = ""
    parameters = (store, start, end)
    if articles is not None:
        article_filter = " AND article IN (" + ",".join("?" for _ in articles) + ")"
        parameters += tuple(articles)
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM yandex_economics_daily WHERE store_slug=? AND day>=? AND day<=?" + article_filter + " ORDER BY day",
            parameters,
        ).fetchall()
    from app.repositories import daily_economics

    result = {(row["article"], row["scheme"], row["day"]): {**dict(row), "data": json.loads(row["payload_json"])} for row in rows}
    for row in daily_economics.records("YANDEX MARKET", (store,), start, end, articles=articles, compact=True):
        result[(row["article"], "COMMON", row["day"])] = daily_economics.yandex_report_row(row)
    return list(result.values())


def audit(store, article):
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM yandex_economics_audit WHERE store_slug=? AND article=? ORDER BY created_at DESC LIMIT 30",
            (store, article),
        ).fetchall()
    return [{**dict(row), "changes": json.loads(row["payload_json"])} for row in rows]
