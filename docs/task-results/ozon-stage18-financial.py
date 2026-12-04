"""Reproduce the 5,265 Decimal day-margin checks on a Stage 18 snapshot."""

import argparse
import asyncio
import hashlib
import json
import os
import sqlite3
import time
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

from app.infrastructure.async_database import AsyncDatabase
from app.infrastructure.ozon_margin_repository import OzonMarginRepository
from app.ozon.margin_normalizer import day_margin


async def financial(sample: Path, database_url: str):
    db = AsyncDatabase(path=sample, url=database_url)
    try:
        snapshots = await OzonMarginRepository(db).read_history(
            ("trusthome",), date(2026, 10, 18), date(2026, 10, 24)
        )
    finally:
        await db.close()
    cohort = sorted(
        (row for row in snapshots if row.inputs.seller_price is not None and row.inputs.purchase is not None),
        key=lambda row: (row.day, row.article),
    )
    choices = (
        (0, "0"),
        (None, "0"),
        (0, "8.34"),
        (2, "0"),
        (2, "23.41"),
        (42, "234.11"),
        (42, "42000.01"),
        (10, None),
        (None, None),
    )
    digest = hashlib.sha256()
    classes = Counter()
    rois = Counter()
    started = time.process_time()
    for row in cohort:
        for orders, spend in choices:
            value = day_margin(row.day, row, orders, Decimal(spend) if spend is not None else None)
            digest.update(value.model_dump_json().encode())
            profit = value.profit
            classes[
                "unknown"
                if profit is None
                else "positive"
                if profit > 0
                else "negative"
                if profit < 0
                else "zero"
            ] += 1
            roi = value.roi
            rois[
                "unknown" if roi is None else "positive" if roi > 0 else "negative" if roi < 0 else "zero"
            ] += 1
    assert len(cohort) * len(choices) == 5265
    with sqlite3.connect(sample.resolve().as_uri() + "?mode=ro", uri=True) as db:
        history_count = {
            str(days): db.execute(
                "SELECT COUNT(*) FROM ozon_margin_daily WHERE day BETWEEN ? AND '2026-10-24'", (start,)
            ).fetchone()[0]
            for days, start in (
                (7, "2026-10-18"),
                (14, "2026-10-11"),
                (30, "2026-09-25"),
                (35, "2026-09-20"),
                (90, "2026-07-27"),
            )
        }
    return dict(
        snapshots=len(cohort),
        checks=len(cohort) * len(choices),
        sha256=digest.hexdigest(),
        profit=dict(classes),
        roi=dict(rois),
        cpu_ms=(time.process_time() - started) * 1000,
        all_stores_period_snapshots=history_count,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--postgresql", action="store_true")
    args = parser.parse_args()
    dsn = os.environ.get("OZON_STAGE17_TEST_DSN", "") if args.postgresql else ""
    if args.postgresql:
        addr = urlsplit(dsn)
        if addr.hostname != "127.0.0.1" or addr.port in (None, 5432):
            parser.error("Use an isolated PostgreSQL database on loopback")
    stats = asyncio.run(financial(args.sample, dsn))
    assert stats["sha256"] == "5ad37e8fe3320eb8ef92d3d1b13b46aa0b658b4012d4e18ac4073c0900e677fa"
    args.output.write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
