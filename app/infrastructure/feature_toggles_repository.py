from collections import defaultdict
from typing import Final

from sqlalchemy import delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.application.feature_toggles import UnknownFeatureToggleUsers
from app.core.constants import DatabaseDialect
from app.dto.feature_toggles import FeatureToggleAdminSnapshot, FeatureToggleUser
from app.infrastructure.async_database import AsyncDatabase
from app.infrastructure.feature_toggles_orm import FeatureToggleAssignmentRecord
from app.infrastructure.orm import UserRecord

POSTGRES_USER_ID_MAX: Final = 2**31 - 1
SQLITE_USER_ID_MAX: Final = 2**63 - 1


class SqlAlchemyFeatureToggleRepository:
    def __init__(self, database: AsyncDatabase) -> None:
        self._database = database

    async def enabled_keys(self, user_id: int) -> frozenset[str]:
        statement = select(FeatureToggleAssignmentRecord.feature_key).where(
            FeatureToggleAssignmentRecord.user_id == user_id
        )
        async with self._database.transaction() as connection:
            return frozenset(await connection.scalars(statement))

    async def admin_snapshot(self) -> FeatureToggleAdminSnapshot:
        statement = (
            select(
                UserRecord.id,
                UserRecord.full_name,
                UserRecord.login,
                UserRecord.is_active,
                FeatureToggleAssignmentRecord.feature_key,
            )
            .select_from(UserRecord)
            .outerjoin(FeatureToggleAssignmentRecord, FeatureToggleAssignmentRecord.user_id == UserRecord.id)
            .order_by(UserRecord.id)
        )
        users: dict[int, FeatureToggleUser] = {}
        assignments: defaultdict[str, list[int]] = defaultdict(list)
        async with self._database.transaction() as connection:
            for user_id, full_name, login, is_active, key in await connection.execute(statement):
                if user_id not in users:
                    users[user_id] = FeatureToggleUser(
                        id=user_id, full_name=full_name, login=login, is_active=bool(is_active)
                    )
                if key is not None:
                    assignments[key].append(user_id)
        return FeatureToggleAdminSnapshot(
            users=tuple(users.values()),
            assignments={key: tuple(user_ids) for key, user_ids in assignments.items()},
        )

    async def replace_enabled_users(self, key: str, user_ids: tuple[int, ...]) -> tuple[int, ...]:
        postgres = self._database.dialect == DatabaseDialect.POSTGRESQL
        max_id = POSTGRES_USER_ID_MAX if postgres else SQLITE_USER_ID_MAX
        if any(user_id > max_id for user_id in user_ids):
            raise UnknownFeatureToggleUsers
        async with self._database.transaction(write=True) as connection:
            if postgres:
                await connection.execute(
                    select(
                        func.pg_advisory_xact_lock(
                            func.hashtext(FeatureToggleAssignmentRecord.__tablename__), func.hashtext(key)
                        )
                    )
                )
            selected = await _existing_users(connection, user_ids, postgres=postgres)
            await connection.execute(
                delete(FeatureToggleAssignmentRecord).where(FeatureToggleAssignmentRecord.feature_key == key)
            )
            if selected:
                await connection.execute(
                    insert(FeatureToggleAssignmentRecord),
                    [{"feature_key": key, "user_id": user_id} for user_id in selected],
                )
        return selected


async def _existing_users(
    connection: AsyncConnection, user_ids: tuple[int, ...], *, postgres: bool
) -> tuple[int, ...]:
    if not user_ids:
        return ()
    statement = select(UserRecord.id).where(UserRecord.id.in_(user_ids)).order_by(UserRecord.id)
    if postgres:
        statement = statement.with_for_update(read=True, key_share=True)
    existing = tuple(await connection.scalars(statement))
    if len(existing) != len(user_ids):
        raise UnknownFeatureToggleUsers
    return existing
