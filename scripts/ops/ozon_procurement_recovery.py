import argparse
import asyncio
from datetime import date
from functools import partial
from pathlib import Path
from uuid import UUID

from pydantic import TypeAdapter

from app.application.ozon_procurement_recovery import RecoveryService
from app.config import settings
from app.core.constants import JobStatus
from app.core.stores import STORES, StoreSlug
from app.dto.ozon_procurement import ProcurementError, ProcurementEvidence
from app.infrastructure.async_database import AsyncDatabase
from app.infrastructure.ozon_list_revision import OzonListRevisionReader
from app.infrastructure.ozon_procurement_recovery import RecoveryRepository
from app.infrastructure.ozon_procurement_repository import OzonProcurementRepository
from app.infrastructure.ozon_source_revisions import RevisionReport


def parser() -> argparse.ArgumentParser:
    command = argparse.ArgumentParser(description="Сверка истории снабжения Ozon")
    command.add_argument("--day", required=True, type=date.fromisoformat)
    command.add_argument("--store", required=True, action="append", choices=tuple(STORES))
    command.add_argument("--archive", type=Path)
    command.add_argument("--backup-confirmed", action="store_true")
    command.add_argument("--checksum")
    mode = command.add_mutually_exclusive_group()
    mode.add_argument("--apply", metavar="VERSION")
    mode.add_argument("--cancel", metavar="VERSION")
    mode.add_argument("--supplement", type=UUID, metavar="PUBLICATION_UUID")
    return command


async def run(args: argparse.Namespace, rows: tuple[ProcurementEvidence, ...]) -> int:
    stores = tuple(sorted({StoreSlug(slug) for slug in args.store}))
    if args.supplement:
        from app.infrastructure.async_resources import AsyncResources
        from app.jobs.ozon_procurement import operator_supplement

        if set(stores) != set(STORES) or args.archive or not args.checksum:
            raise ValueError("Supplement requires the complete publication scope, checksum and no archive")
        async with AsyncResources() as resources:
            result = await operator_supplement(resources, args.day, str(args.supplement), args.checksum)
        print(result.status, result.error or result.diagnostic or "")
        return int(result.status == JobStatus.ERROR)
    database = AsyncDatabase()
    try:
        path = settings.ozon_advertising_daily_path
        reader = OzonListRevisionReader(
            database,
            settings.ozon_products_cache_import_marker,
            advertising_daily=path,
            advertising_credentials=settings.ozon_tokens_path,
        )
        revision = partial(reader.report_revision, RevisionReport.PROCUREMENT, stores)
        source = OzonProcurementRepository(database, path, revision)
        service = RecoveryService(source, RecoveryRepository(database, revision))
        if args.cancel:
            if args.archive:
                raise ValueError("Cancellation takes only an existing operation ID")
            await service.cancel(args.day, stores, args.cancel)
            print("cancelled", args.cancel)
            return 0
        if args.apply:
            report = await service.apply(
                args.day, stores, rows, version=args.apply, backup=args.backup_confirmed
            )
        else:
            report = await service.preview(args.day, stores, rows)
        print(report.model_dump_json(indent=2))
        return 0
    finally:
        await database.close()


def main() -> int:
    args = parser().parse_args()
    evidence = TypeAdapter(tuple[ProcurementEvidence, ...])
    rows = evidence.validate_json(args.archive.read_bytes()) if args.archive else ()
    try:
        return asyncio.run(run(args, rows))
    except (ValueError, ProcurementError) as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    raise SystemExit(main())
