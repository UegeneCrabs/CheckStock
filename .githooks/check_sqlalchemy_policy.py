"""Check database calls in new Python functions relative to HEAD."""

import argparse
import ast
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

from check_type_policy import (
    AnnotationScope,
    Diagnostic,
    Function,
    IndexSnapshot,
    Snapshot,
    module_scope,
    unquote,
    worktree_changes,
)

PATHS = (Path("app"), Path("scripts"), Path("run.py"))
DRIVERS = {"aiosqlite", "asyncpg", "psycopg", "psycopg2", "sqlite3", "_sqlite3"}
SQLALCHEMY_DRIVER_TYPES = {"AdaptedConnection", "DBAPIConnection", "PoolProxiedConnection"}
LEGACY_CONNECTION = "app.infrastructure.database.DatabaseConnection"
LEGACY_TYPES = {LEGACY_CONNECTION, "app.infrastructure.async_read_models.AsyncReadConnection"}
LEGACY_FACTORIES = {
    "app.db.get_connection",
    "app.repositories.core.get_connection",
    "app.infrastructure.database.repository_connection",
    "app.infrastructure.read_context.current_read_connection",
}
LEGACY_METHODS = {"execute", "executemany", "executescript", "stream"}
SQLALCHEMY_RECEIVERS = {"AsyncConnection", "AsyncSession", "Connection", "Session"}
SQLALCHEMY_CONNECTABLES = SQLALCHEMY_RECEIVERS | {"AsyncEngine", "Engine"}
SQLALCHEMY_CONNECTION = "sqlalchemy.Connection"
SQLALCHEMY_READ_CONNECTION = "app.repositories.core.read_connection"
SQLALCHEMY_EXECUTE = {"execute", "scalar", "scalars", "stream", "stream_scalars"}
ALLOWED_TEXT = {
    ("app/infrastructure/wb_hourly_price_repository.py", "_lock_price_history"): (
        "SELECT pg_advisory_xact_lock(:lock_id)",
        "lock_id",
    ),
}


def sqlalchemy_symbol(name: str, symbols: set[str]) -> bool:
    return name.startswith("sqlalchemy.") and name.rsplit(".", 1)[-1] in symbols


def driver_symbol(name: str) -> bool:
    root, *parts = name.split(".")
    return root in DRIVERS or root == "sqlalchemy" and not SQLALCHEMY_DRIVER_TYPES.isdisjoint(parts)


def argument(call: ast.Call, index: int, *names: str) -> ast.expr | None:
    if len(call.args) > index:
        return call.args[index]
    return next((keyword.value for keyword in call.keywords if keyword.arg in names), None)


def definitions(
    node: ast.AST, scope: AnnotationScope, parent: str = "", owner: ast.ClassDef | None = None
) -> Iterator[tuple[str, Function, AnnotationScope, ast.ClassDef | None]]:
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        name = f"{parent}.{node.name}" if parent else node.name
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            yield name, node, scope, owner
            owner = None
        else:
            owner = node
        inner = AnnotationScope(scope.package, scope)
        inner.collect(node.body)
        for statement in node.body:
            yield from definitions(statement, inner, name, owner)
    else:
        for child in ast.iter_child_nodes(node):
            yield from definitions(child, scope, parent, owner)


class DatabaseCalls(ast.NodeVisitor):
    def __init__(
        self, path: Path, name: str, node: Function, parent: AnnotationScope, owner: ast.ClassDef | None
    ) -> None:
        self.scope = AnnotationScope(parent.package, parent)
        self.values: dict[str, str] = {}
        self.texts: dict[str, ast.Call] = {}
        self.text_uses: dict[ast.Call, list[ast.Call]] = {}
        self.diagnostics: list[Diagnostic] = []
        self.allowed_text = ALLOWED_TEXT.get((path.as_posix(), name))

        positional = (*node.args.posonlyargs, *node.args.args)
        if owner is not None and positional:
            for item in owner.body:
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    self.values[f"{positional[0].arg}.{item.target.id}"] = self.annotation(item.annotation)
        for parameter in (*positional, *node.args.kwonlyargs, node.args.vararg, node.args.kwarg):
            if parameter:
                self.values[parameter.arg] = self.annotation(parameter.annotation)
        for statement in node.body:
            self.visit(statement)
        for text, uses in self.text_uses.items():
            for call in uses or [text]:
                if self.allowed_text and self.is_bound_text(text, call, *self.allowed_text):
                    continue
                message = (
                    "parameterize the approved text() statement with its named bind value"
                    if self.allowed_text
                    else "text() is restricted to explicitly allowed infrastructure operations"
                )
                self.report(call, "SA004", message)

    def annotation(self, node: ast.expr | None) -> str:
        if node is None:
            return ""
        expression = unquote(node)
        if isinstance(expression, ast.BinOp) and isinstance(expression.op, ast.BitOr):
            left = self.annotation(expression.left)
            right = self.annotation(expression.right)
            if isinstance(expression.left, ast.Constant) and expression.left.value is None:
                return right
            if isinstance(expression.right, ast.Constant) and expression.right.value is None:
                return left
        if isinstance(expression, ast.Subscript):
            base = self.scope.qualified_name(expression.value)
            if base in {"typing.Optional", "typing_extensions.Optional"}:
                return self.annotation(expression.slice)
            if base in {"typing.Annotated", "typing_extensions.Annotated"} and isinstance(
                expression.slice, ast.Tuple
            ):
                return self.annotation(expression.slice.elts[0])
        return self.scope.qualified_name(expression)

    def symbol(self, node: ast.AST) -> str:
        if isinstance(node, ast.Name):
            return self.values.get(node.id, self.scope.qualified_name(node))
        if isinstance(node, ast.Attribute):
            if isinstance(node.value, ast.Name):
                key = f"{node.value.id}.{node.attr}"
                if key in self.values:
                    return self.values[key]
            owner = self.symbol(node.value)
            if owner in LEGACY_TYPES and node.attr == "sqlalchemy_connection":
                return SQLALCHEMY_CONNECTION
            if node.attr == "connection" and sqlalchemy_symbol(owner, {"Connection"}):
                return "sqlalchemy.PoolProxiedConnection"
            return f"{owner}.{node.attr}" if owner else ""
        if isinstance(node, ast.Await):
            return self.symbol(node.value)
        if isinstance(node, ast.Call):
            name = self.symbol(node.func)
            if name in LEGACY_FACTORIES:
                return LEGACY_CONNECTION
            if name == SQLALCHEMY_READ_CONNECTION:
                return SQLALCHEMY_CONNECTION
            if sqlalchemy_symbol(name, SQLALCHEMY_CONNECTABLES):
                return name
            if sqlalchemy_symbol(name, {"create_engine", "create_async_engine"}):
                return (
                    "sqlalchemy.AsyncEngine" if name.endswith(".create_async_engine") else "sqlalchemy.Engine"
                )
            if isinstance(node.func, ast.Attribute) and node.func.attr in {"begin", "connect", "connection"}:
                owner = self.symbol(node.func.value)
                if sqlalchemy_symbol(owner, {"Engine", "Session", "AsyncEngine", "AsyncSession"}):
                    return "sqlalchemy.AsyncConnection" if "Async" in owner else "sqlalchemy.Connection"
            if driver_symbol(name):
                return name
            if name in {"str", "builtins.str"}:
                return "str"
        if isinstance(node, ast.JoinedStr) or isinstance(node, ast.Constant) and isinstance(node.value, str):
            return "str"
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add | ast.Mod):
            return self.symbol(node.left)
        return ""

    def report(self, node: ast.Call, code: str, reason: str) -> None:
        self.diagnostics.append(Diagnostic(node.lineno, node.col_offset, f"{code} {reason}"))

    @staticmethod
    def is_bound_text(text: ast.Call, use: ast.Call, sql: str, bind: str) -> bool:
        if use is text:
            return False
        statement = argument(text, 0, "text")
        if not isinstance(statement, ast.Constant) or statement.value != sql:
            return False
        params = argument(use, 1, "parameters", "params")
        return (
            isinstance(params, ast.Dict)
            and len(params.keys) == 1
            and isinstance(params.keys[0], ast.Constant)
            and params.keys[0].value == bind
        )

    def text_call(self, node: ast.expr | None) -> ast.Call | None:
        if isinstance(node, ast.Call) and sqlalchemy_symbol(self.symbol(node.func), {"text"}):
            return node
        if isinstance(node, ast.Name):
            return self.texts.get(node.id)
        return None

    def visit_Call(self, node: ast.Call) -> None:
        callee = self.symbol(node.func)
        if driver_symbol(callee):
            self.report(node, "SA001", "use SQLAlchemy Core or ORM instead of a direct database driver call")
        if self.text_call(node):
            self.text_uses.setdefault(node, [])
        receiver, _, method = callee.rpartition(".")
        if isinstance(node.func, ast.Attribute):
            method = node.func.attr
            receiver = self.symbol(node.func.value)
        if receiver in LEGACY_TYPES and method in LEGACY_METHODS:
            self.report(
                node, "SA002", "use SQLAlchemy Core or ORM instead of SQL through the compatibility adapter"
            )
        sa_receiver = sqlalchemy_symbol(receiver, SQLALCHEMY_CONNECTABLES)
        if method == "exec_driver_sql" or sa_receiver and method in {"raw_connection", "get_raw_connection"}:
            self.report(node, "SA003", f"{method}() bypasses SQLAlchemy Core and ORM")
        if sa_receiver and method in SQLALCHEMY_EXECUTE:
            statement = argument(node, 0, "statement")
            if text := self.text_call(statement):
                self.text_uses.setdefault(text, []).append(node)
            elif statement is not None and self.symbol(statement) in {"str", "builtins.str"}:
                self.report(node, "SA005", "pass a SQLAlchemy Core or ORM statement instead of SQL text")
        self.generic_visit(node)

    def bind(self, target: ast.expr, value: ast.expr | None, annotation: ast.expr | None = None) -> None:
        if isinstance(target, ast.Name):
            key = target.id
        elif isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
            key = f"{target.value.id}.{target.attr}"
        else:
            return
        self.values[key] = self.annotation(annotation) or (self.symbol(value) if value is not None else "")
        text = self.text_call(value)
        self.texts.pop(key, None)
        if text is not None:
            self.texts[key] = text

    def visit_Assign(self, node: ast.Assign) -> None:
        self.visit(node.value)
        for target in node.targets:
            self.bind(target, node.value)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if node.value is not None:
            self.visit(node.value)
        self.bind(node.target, node.value, node.annotation)

    def visit_With(self, node: ast.With | ast.AsyncWith) -> None:
        for item in node.items:
            self.visit(item.context_expr)
            if item.optional_vars is not None:
                self.bind(item.optional_vars, item.context_expr)
        for statement in node.body:
            self.visit(statement)

    visit_AsyncWith = visit_With

    def visit_Import(self, node: ast.Import | ast.ImportFrom) -> None:
        self.scope.collect([node])
        for item in node.names:
            self.values.pop(item.asname or item.name.split(".", 1)[0], None)

    visit_ImportFrom = visit_Import

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> None:
        self.values[node.name] = ""

    visit_AsyncFunctionDef = visit_FunctionDef
    visit_ClassDef = visit_FunctionDef


def diagnostics(path: Path, source: bytes, previous: bytes | None) -> Iterator[Diagnostic]:
    module = ast.parse(source, filename=str(path))
    existing: Counter[tuple[str, type[ast.AST]]] = Counter()
    if previous is not None:
        old = ast.parse(previous, filename=str(path))
        existing.update((name, type(node)) for name, node, _, _ in definitions(old, module_scope(path, old)))
    for name, node, scope, owner in definitions(module, module_scope(path, module)):
        identity = name, type(node)
        if existing[identity]:
            existing[identity] -= 1
        else:
            yield from DatabaseCalls(path, name, node, scope, owner).diagnostics


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--worktree", action="store_true", help="Check the working tree instead of the Git index"
    )
    args = parser.parse_args()
    try:
        if args.worktree:
            snapshot = Snapshot()
            changes = worktree_changes(PATHS)
        else:
            indexed = IndexSnapshot(PATHS)
            snapshot = indexed
            changes = indexed.changes()
        count = files = 0
        for path, previous in changes:
            for line, column, message in sorted(diagnostics(path, snapshot.source(path), previous)):
                print(f"{path.as_posix()}:{line}:{column + 1}: {message}")
                count += 1
            files += 1
    except (OSError, SyntaxError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Cannot check SQLAlchemy policy: {error}", file=sys.stderr)
        return 2
    print(f"{count} SQLAlchemy policy violations in {files} Python files.")
    return int(count > 0)


if __name__ == "__main__":
    raise SystemExit(main())
