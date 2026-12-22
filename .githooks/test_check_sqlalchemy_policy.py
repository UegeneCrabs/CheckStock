import os
import re
import shlex
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import dedent

HOOKS = Path(__file__).resolve().parent
REPOSITORY = "app/repositories/probe.py"
LOCK_REPOSITORY = "app/infrastructure/wb_hourly_price_repository.py"
CORE = """\
    from sqlalchemy import Connection, literal, select

    def read(conn: Connection) -> int:
        return conn.execute(select(literal(1))).scalar_one()
"""
LOCK_OPERATION = """\
    from sqlalchemy import Connection, text as sql_text

    def _lock_price_history(conn: Connection, lock_id: int) -> None:
        conn.execute(sql_text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": lock_id})
"""


class SqlalchemyPolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
        self.env.update(
            GIT_CEILING_DIRECTORIES=str(self.directory.parent),
            GIT_CONFIG_COUNT="1",
            GIT_CONFIG_KEY_0="safe.directory",
            GIT_CONFIG_VALUE_0=self.directory.as_posix(),
            PYTHONUTF8="1",
        )
        self.git("init", "-q")
        self.commit("base")

    def commit(self, message: str) -> None:
        self.git(
            "-c",
            "user.name=CheckStock",
            "-c",
            "user.email=checkstock@example.invalid",
            "-c",
            "core.hooksPath=" + self.directory.as_posix(),
            "commit",
            "--allow-empty",
            "-qm",
            message,
        )

    def run_command(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            args, cwd=self.directory, env=self.env, capture_output=True, encoding="utf-8", timeout=30
        )

    def git(self, *args: str) -> str:
        result = self.run_command("git", *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def write(self, name: str, source: str) -> Path:
        path = self.directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(dedent(source), encoding="utf-8", newline="\n")
        return path

    def stage(self, source: str, path: str = REPOSITORY) -> None:
        self.write(path, source)
        self.git("add", "--", path)

    def check_policy(self, *options: str) -> subprocess.CompletedProcess[str]:
        return self.run_command(sys.executable, "-B", str(HOOKS / "check_sqlalchemy_policy.py"), *options)

    def configure_hook(self) -> None:
        self.git("config", "core.hooksPath", ".githooks")
        for name in (
            "pre-commit",
            "check_type_policy.py",
            "check_class_policy.py",
            "check_sqlalchemy_policy.py",
        ):
            source = HOOKS / name
            if source.is_file():
                self.write(f".githooks/{name}", source.read_text(encoding="utf-8")).chmod(0o755)
        python = shlex.quote(Path(sys.executable).as_posix())
        # Keep the real policy checks and stub the unrelated test suites.
        self.write(
            ".venv/bin/python",
            f"""\
            #!/bin/sh
            if [ "$2" = "-m" ] || [ "$1" = "-m" ]; then
                exit 0
            fi
            exec {python} "$@"
            """,
        ).chmod(0o755)
        for command in ("node", "npm"):
            self.write(f"bin/{command}", "#!/bin/sh\nexit 0\n").chmod(0o755)
        self.env["PATH"] = str(self.directory / "bin") + os.pathsep + self.env["PATH"]

    def assert_diagnostics(self, result: subprocess.CompletedProcess[str], *patterns: str) -> None:
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, output)
        diagnostics = re.findall(r"^\S+\.py:\d+:\d+: .+$", output, re.MULTILINE)
        self.assertEqual(len(diagnostics), len(patterns), output)
        for pattern in patterns:
            self.assertRegex("\n".join(diagnostics), rf"(?im)^{pattern}")

    # Тест-кейс: Прямой вызов драйвера через псевдонимы.
    # allureid: 8fda7efc-a598-4799-a34f-9e2804ef0b26
    def test_driver_calls_with_import_aliases(self) -> None:
        """Тест-кейс: Прямой вызов драйвера через псевдонимы.

        Ожидается диагностика обоих типов соединения и прямого connect().
        """
        # Given
        self.stage("""\
            import sqlite3 as lite
            from asyncpg import Connection as PgConnection

            def read(conn: lite.Connection) -> None:
                conn.execute("SELECT 1")
                lite.connect(":memory:")

            async def fetch(conn: PgConnection) -> None:
                await conn.fetch("SELECT 1")
            """)
        # When
        result = self.check_policy()
        # Then
        self.assert_diagnostics(result, *(rf"{REPOSITORY}:{line}:\d+: .*driver" for line in (5, 6, 9)))

    # Тест-кейс: Строковый запрос через адаптер совместимости.
    # allureid: d35029fa-4ac8-40f0-bec8-1a76d08d9dd3
    def test_legacy_connection_from_alias_and_parameter(self) -> None:
        """Тест-кейс: Строковый запрос через адаптер совместимости.

        Ожидается диагностика вызова с литералом и вызова со строковой переменной.
        """
        # Given
        self.stage("""\
            from app.db import get_connection as open_db
            from app.infrastructure.database import DatabaseConnection as LegacyConnection

            def from_factory() -> None:
                with open_db() as conn:
                    conn.execute("SELECT 1")

            def from_parameter(db: LegacyConnection, statement: str) -> None:
                db.execute(statement)
            """)
        # When
        result = self.check_policy()
        # Then
        self.assert_diagnostics(
            result, *(rf"{REPOSITORY}:{line}:\d+: .*(compat|adapter|legacy)" for line in (6, 9))
        )

    # Тест-кейс: Обход Core и ORM через exec_driver_sql().
    # allureid: c1a9b13f-1aee-41c5-810d-33d35b202d08
    def test_exec_driver_sql_on_aliased_connection(self) -> None:
        """Тест-кейс: Обход Core и ORM через exec_driver_sql().

        Ожидается диагностика на вызове exec_driver_sql().
        """
        # Given
        self.stage("""\
            from sqlalchemy import Connection as SAConnection

            def read(conn: SAConnection) -> None:
                conn.exec_driver_sql("SELECT 1")
            """)
        # When
        result = self.check_policy()
        # Then
        self.assert_diagnostics(result, rf"{REPOSITORY}:4:\d+: .*exec_driver_sql")

    # Тест-кейс: Типизированные запросы Core и ORM.
    # allureid: d12bb172-c856-4e72-85c7-1c096914b87c
    def test_typed_core_and_orm_queries(self) -> None:
        """Тест-кейс: Типизированные запросы Core и ORM.

        Ожидается, что оба валидатора принимают синхронные и асинхронные запросы.
        """
        # Given
        self.stage("""\
            from dataclasses import dataclass
            from datetime import date

            import sqlalchemy as sa
            from sqlalchemy.ext.asyncio import AsyncConnection as CoreAsync, AsyncSession as OrmAsync
            from sqlalchemy.orm import DeclarativeBase, Mapped, Session as Orm, mapped_column

            class Base(DeclarativeBase):
                pass

            class Record(Base):
                __tablename__ = "record"
                article: Mapped[str] = mapped_column(primary_key=True)
                day: Mapped[date]

            @dataclass
            class Item:
                article: str

            def read_core(conn: sa.Connection, day: date, article: str | None = None) -> Item | None:
                query = sa.select(Record.article).where(Record.day == day)
                if article is not None:
                    query = query.where(Record.article == article)
                row = conn.execute(query).one_or_none()
                return Item(row.article) if row is not None else None

            async def read_async_core(conn: CoreAsync, day: date) -> int:
                query = sa.select(sa.func.count()).select_from(Record).where(Record.day == day)
                return (await conn.execute(query)).scalar_one()

            def read_orm(session: Orm, day: date) -> list[Item]:
                return [Item(row.article) for row in session.scalars(sa.select(Record).where(Record.day == day))]

            async def read_async_orm(session: OrmAsync, day: date) -> list[Item]:
                rows = await session.scalars(sa.select(Record).where(Record.day == day))
                return [Item(row.article) for row in rows]
            """)
        # When
        sql = self.check_policy()
        typing = self.run_command(
            sys.executable, "-B", str(HOOKS / "check_type_policy.py"), "--changed-functions"
        )
        # Then
        for result in (sql, typing):
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    # Тест-кейс: Параметризованный text() для разрешённой инфраструктурной операции.
    # allureid: 76e9e4eb-b900-43c3-81dd-20ce76abfb29
    def test_bound_text_for_advisory_lock(self) -> None:
        """Тест-кейс: Параметризованный text() для разрешённой инфраструктурной операции.

        Ожидается допуск существующей операции блокировки истории цен WB.
        """
        # Given
        self.stage(LOCK_OPERATION, LOCK_REPOSITORY)
        # When
        result = self.check_policy()
        # Then
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    # Тест-кейс: text() вне перечня инфраструктурных операций.
    # allureid: 28d67e90-0c55-40cb-bdd7-9bc57d218cb8
    def test_bound_text_in_application_repository(self) -> None:
        """Тест-кейс: text() вне перечня инфраструктурных операций.

        Ожидается диагностика даже при отдельной передаче параметра.
        """
        # Given
        self.stage("""\
            from sqlalchemy import Connection, text as sql_text

            def lookup(conn: Connection, item_id: int) -> int:
                return conn.execute(sql_text("SELECT id FROM items WHERE id = :id"), {"id": item_id}).scalar_one()
            """)
        # When
        result = self.check_policy()
        # Then
        self.assert_diagnostics(result, rf"{REPOSITORY}:4:\d+: .*text")

    # Тест-кейс: Обычный execute() приложения.
    # allureid: 492898ca-5765-47bb-83e6-67701e93fe27
    def test_application_method_named_execute(self) -> None:
        """Тест-кейс: Обычный execute() приложения.

        Ожидается допуск вызова Job.execute() со строковыми данными.
        """
        # Given
        self.stage(
            """\
            class Job:
                def execute(self, value: str) -> str:
                    return value

            def run(job: Job) -> str:
                return job.execute("SELECT 1")
            """,
            "app/application/probe.py",
        )
        # When
        result = self.check_policy()
        # Then
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    # Тест-кейс: Новые объявления относительно HEAD.
    # allureid: 26af5311-0931-46ea-8a69-9bfe97ee5f44
    def test_only_new_definitions_in_application_paths(self) -> None:
        """Тест-кейс: Новые объявления относительно HEAD.

        Ожидается диагностика только в трёх новых объявлениях в области правила.
        """
        # Given
        old = """\
            import sqlite3 as lite

            def legacy_read() -> None:
                lite.connect(":memory:")
                marker = "before"
            """
        run_base = "from sqlalchemy import Connection\n\nclass Runner:\n    pass\n"
        self.stage(old)
        self.stage(run_base, "run.py")
        self.commit("old definitions")
        self.stage(
            dedent(old).replace("before", "after")
            + '\ndef new_read() -> None:\n    lite.connect(":memory:")\n'
        )
        self.stage(
            """\
            from asyncpg import Connection as PgConnection

            async def fetch(conn: PgConnection) -> None:
                await conn.fetch("SELECT 1")
            """,
            "scripts/probe.py",
        )
        self.stage(
            run_base
            + '    def read(self, conn: Connection) -> None:\n        conn.exec_driver_sql("SELECT 1")\n',
            "run.py",
        )
        self.stage(old, "tests/probe.py")
        # When
        result = self.check_policy()
        # Then
        self.assert_diagnostics(
            result,
            rf"{REPOSITORY}:8:\d+: .*driver",
            r"scripts/probe.py:4:\d+: .*driver",
            r"run.py:6:\d+: .*exec_driver_sql",
        )

    # Тест-кейс: Частичный staging и явный --worktree.
    # allureid: 14274a9b-fd0a-4326-8c52-4f9db3f97ff1
    def test_hook_checks_index_and_worktree_mode_checks_worktree(self) -> None:
        """Тест-кейс: Частичный staging и явный --worktree.

        Ожидается, что хук и явный ручной режим проверяют разные снимки.
        """
        # Given
        self.stage("from sqlalchemy import Connection, literal, select\n")
        self.commit("before adding the query")
        self.configure_hook()
        allowed = CORE
        forbidden = CORE.replace("conn.execute(select(literal(1)))", 'conn.exec_driver_sql("SELECT 1")')
        self.stage(allowed)
        self.write(REPOSITORY, forbidden)
        cached = self.git("diff", "--cached", "--", REPOSITORY)
        working = self.git("diff", "--", REPOSITORY)
        self.assertIn("+    return conn.execute(select(literal(1)))", cached)
        self.assertIn("+    return conn.exec_driver_sql(", working)
        # When
        first_hook = self.run_command("git", "hook", "run", "pre-commit")
        first_worktree = self.check_policy("--worktree")
        self.stage(forbidden)
        self.write(REPOSITORY, allowed)
        second_hook = self.run_command("git", "hook", "run", "pre-commit")
        second_worktree = self.check_policy("--worktree")
        # Then
        self.assertEqual(first_hook.returncode, 0, first_hook.stdout + first_hook.stderr)
        self.assert_diagnostics(second_hook, rf"{REPOSITORY}:4:\d+: .*exec_driver_sql")
        self.assert_diagnostics(first_worktree, rf"{REPOSITORY}:4:\d+: .*exec_driver_sql")
        self.assertEqual(second_worktree.returncode, 0, second_worktree.stdout + second_worktree.stderr)

    # Тест-кейс: Корректный Core с отсутствующей аннотацией.
    # allureid: e537a63e-9d7b-4091-b4cd-02faa9a59b56
    def test_hook_rejects_missing_annotation_for_core_query(self) -> None:
        """Тест-кейс: Корректный Core с отсутствующей аннотацией.

        Ожидается TP001 от хука при успешной проверке SQLAlchemy.
        """
        # Given
        self.configure_hook()
        self.stage(
            """\
            from datetime import date
            from sqlalchemy import Connection, column, select, table

            def read(conn: Connection, day: date, article=None) -> int:
                items = table("items", column("id"), column("day"), column("article"))
                query = select(items.c.id).where(items.c.day == day)
                if article is not None:
                    query = query.where(items.c.article == article)
                return conn.execute(query).scalar_one()
            """
        )
        # When
        sql = self.check_policy()
        hook = self.run_command("git", "hook", "run", "pre-commit")
        # Then
        self.assert_diagnostics(hook, rf"{REPOSITORY}:4:\d+: TP001 .*article")
        self.assertEqual(sql.returncode, 0, sql.stdout + sql.stderr)

    # Тест-кейс: Корректный Core с недопустимой аннотацией.
    # allureid: 65c5bca2-be6a-4708-9831-c4c327ae13b3
    def test_hook_rejects_raw_row_result_for_core_query(self) -> None:
        """Тест-кейс: Корректный Core с недопустимой аннотацией.

        Ожидается TP011 от хука при успешной проверке SQLAlchemy.
        """
        # Given
        self.configure_hook()
        self.stage(
            """\
            from datetime import date
            from sqlalchemy import Connection, Row, column, select, table

            def read(conn: Connection, day: date, article: str) -> list[Row]:
                items = table("items", column("id"), column("day"), column("article"))
                query = select(items.c.id).where(items.c.day == day, items.c.article == article)
                return list(conn.execute(query))
            """
        )
        # When
        sql = self.check_policy()
        hook = self.run_command("git", "hook", "run", "pre-commit")
        # Then
        self.assert_diagnostics(hook, rf"{REPOSITORY}:4:\d+: TP011")
        self.assertEqual(sql.returncode, 0, sql.stdout + sql.stderr)

    # Тест-кейс: Значение внутри текста запроса в разрешённой операции.
    # allureid: 4d38ddfa-2e7c-4a68-9850-488d5b507b09
    def test_interpolated_text_for_advisory_lock(self) -> None:
        """Тест-кейс: Значение внутри текста запроса в разрешённой операции.

        Ожидается диагностика подстановки переменной вместо bind-параметра.
        """
        # Given
        self.stage(
            LOCK_OPERATION.replace(
                'sql_text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": lock_id}',
                'sql_text(f"SELECT pg_advisory_xact_lock({lock_id})")',
            ),
            LOCK_REPOSITORY,
        )
        # When
        result = self.check_policy()
        # Then
        self.assert_diagnostics(result, rf"{LOCK_REPOSITORY}:4:\d+: .*(bind|param)")
