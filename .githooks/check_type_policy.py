import argparse
import ast
import importlib.util
import os
import subprocess
import sys
from collections.abc import Iterable, Iterator, Sequence
from difflib import SequenceMatcher
from io import BytesIO
from pathlib import Path

FORBIDDEN_TYPES = {
    "Any": "Any",
    "typing.Any": "Any",
    "typing_extensions.Any": "Any",
    "dict": "dict",
    "Dict": "dict",
    "builtins.dict": "dict",
    "typing.Dict": "dict",
    "typing_extensions.Dict": "dict",
    "Mapping": "Mapping",
    "typing.Mapping": "Mapping",
    "typing_extensions.Mapping": "Mapping",
    "collections.abc.Mapping": "Mapping",
    "MutableMapping": "MutableMapping",
    "typing.MutableMapping": "MutableMapping",
    "typing_extensions.MutableMapping": "MutableMapping",
    "collections.abc.MutableMapping": "MutableMapping",
    "object": "object",
    "builtins.object": "object",
    "JsonValue": "JsonValue",
    "pydantic.JsonValue": "JsonValue",
    "pydantic.types.JsonValue": "JsonValue",
}
TYPE_ALIASES = {"TypeAlias", "typing.TypeAlias", "typing_extensions.TypeAlias"}
TYPE_VARS = {"TypeVar", "typing.TypeVar", "typing_extensions.TypeVar"}
LITERALS = {"Literal", "typing.Literal", "typing_extensions.Literal"}
ANNOTATED = {"Annotated", "typing.Annotated", "typing_extensions.Annotated"}
UNIONS = {"typing.Union", "typing.Optional", "typing_extensions.Union", "typing_extensions.Optional"}
HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "trace", "route", "api_route"}
ROUTER_TYPES = {
    "fastapi.APIRouter",
    "fastapi.routing.APIRouter",
    "fastapi.FastAPI",
    "fastapi.applications.FastAPI",
}
RESPONSE_TYPES = {"fastapi.Response", "fastapi.responses.Response", "starlette.responses.Response"}
REQUEST_TYPES = {"fastapi.Request", "fastapi.requests.Request", "starlette.requests.Request"}
QUERY_TYPES = {"fastapi.Query", "fastapi.param_functions.Query", "fastapi.params.Query"}
BUILTIN_QUERY_TYPES = {
    "bool",
    "bytearray",
    "bytes",
    "complex",
    "dict",
    "float",
    "frozenset",
    "int",
    "list",
    "memoryview",
    "object",
    "range",
    "set",
    "str",
    "tuple",
}
NON_MODEL_QUERY_TYPES = (
    REQUEST_TYPES
    | FORBIDDEN_TYPES.keys()
    | {
        "datetime.date",
        "datetime.datetime",
        "datetime.time",
        "datetime.timedelta",
        "decimal.Decimal",
        "uuid.UUID",
    }
)
DEFAULT_PATHS = (Path("app"), Path("scripts"), Path("run.py"), Path(".githooks/check_type_policy.py"))

type Function = ast.FunctionDef | ast.AsyncFunctionDef
type Diagnostic = tuple[int, int, str]


def unquote(node: ast.AST) -> ast.AST:
    while isinstance(node, ast.Constant) and isinstance(node.value, str):
        try:
            node = ast.parse(node.value, mode="eval").body
        except SyntaxError:
            break
    return node


class AnnotationScope:
    def __init__(
        self,
        package: str = "",
        parent: "AnnotationScope | None" = None,
    ) -> None:
        self.package = package
        self.parent = parent
        self.bindings: dict[str, str | tuple[ast.expr, ...]] = {}
        self.alias_scopes: dict[ast.expr, AnnotationScope] = {}

    def owner(self, name: str) -> "AnnotationScope":
        if name in self.bindings or self.parent is None:
            return self
        return self.parent.owner(name)

    def qualified_name(self, node: ast.AST) -> str:
        if isinstance(node, ast.Name):
            binding = self.owner(node.id).bindings.get(node.id, node.id)
            return binding if isinstance(binding, str) else node.id
        if isinstance(node, ast.Attribute):
            if isinstance(node.value, ast.Name) and isinstance(
                self.owner(node.value.id).bindings.get(node.value.id), tuple
            ):
                return ""
            base = self.qualified_name(node.value)
            return f"{base}.{node.attr}" if base else ""
        return ""

    def import_module(self, node: ast.ImportFrom) -> str:
        if node.level == 0:
            return node.module or ""
        try:
            return importlib.util.resolve_name("." * node.level + (node.module or ""), self.package)
        except ImportError:
            return ""

    def add_type_parameters(self, parameters: Sequence[ast.type_param]) -> None:
        for parameter in parameters:
            parts: tuple[ast.expr | None, ...]
            if isinstance(parameter, ast.TypeVar):
                parts = (parameter.bound, parameter.default_value)
            elif isinstance(parameter, ast.ParamSpec | ast.TypeVarTuple):
                parts = (parameter.default_value,)
            else:
                continue
            self.bindings[parameter.name] = tuple(part for part in parts if part is not None)

    def collect(self, body: Sequence[ast.stmt]) -> None:
        for statement in body:
            if isinstance(statement, ast.Import):
                for item in statement.names:
                    root = item.name.split(".", 1)[0]
                    self.bindings[item.asname or root] = item.name if item.asname else root
            elif isinstance(statement, ast.ImportFrom):
                module = self.import_module(statement)
                if module:
                    for item in statement.names:
                        self.bindings[item.asname or item.name] = f"{module}.{item.name}"
            elif isinstance(statement, ast.TypeAlias):
                scope = AnnotationScope(self.package, self)
                scope.add_type_parameters(statement.type_params)
                self.bindings[statement.name.id] = (statement.value,)
                self.alias_scopes[statement.value] = scope
            elif isinstance(statement, ast.AnnAssign):
                if (
                    isinstance(statement.target, ast.Name)
                    and statement.value is not None
                    and (
                        isinstance(statement.value, ast.Call)
                        or self.qualified_name(unquote(statement.annotation)) in TYPE_ALIASES
                    )
                ):
                    self.bindings[statement.target.id] = (statement.value,)
            elif isinstance(statement, ast.Assign):
                value = statement.value
                if isinstance(value, ast.Call) and self.qualified_name(value.func) in TYPE_VARS:
                    definitions = (
                        *value.args[1:],
                        *(keyword.value for keyword in value.keywords if keyword.arg in {"bound", "default"}),
                    )
                elif isinstance(
                    value, ast.Name | ast.Attribute | ast.Subscript | ast.BinOp | ast.Constant | ast.Call
                ):
                    definitions = (value,)
                else:
                    definitions = ()
                for target in statement.targets:
                    if isinstance(target, ast.Name):
                        self.bindings[target.id] = definitions
            elif isinstance(statement, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
                self.bindings[statement.name] = ()


class Snapshot:
    def __init__(self) -> None:
        self.indexed_sources: dict[Path, bytes] | None = None
        self.scopes: dict[str, AnnotationScope | None] = {}

    def source(self, path: Path) -> bytes:
        if self.indexed_sources is None:
            return path.read_bytes()
        if path not in self.indexed_sources:
            raise FileNotFoundError(path)
        return self.indexed_sources[path]

    def module_scope(self, module_name: str) -> AnnotationScope | None:
        if module_name not in self.scopes:
            directory = Path(*module_name.split("."))
            self.scopes[module_name] = None
            for path in (directory / "__init__.py", directory.with_suffix(".py")):
                try:
                    module = ast.parse(self.source(path), filename=str(path))
                except (OSError, SyntaxError):
                    continue
                self.scopes[module_name] = module_scope(path, module)
                break
        return self.scopes[module_name]


def module_scope(path: Path, module: ast.Module) -> AnnotationScope:
    try:
        relative = path.resolve().relative_to(Path.cwd())
    except ValueError:
        relative = path
    package = ".".join(relative.parent.parts)
    scope = AnnotationScope(package)
    scope.collect(module.body)
    return scope


class AnnotationPolicy:
    def __init__(self, snapshot: Snapshot) -> None:
        self.snapshot = snapshot

    def imported_binding(self, qualified: str) -> tuple[AnnotationScope, str] | None:
        module, separator, name = qualified.rpartition(".")
        if separator:
            scope = self.snapshot.module_scope(module)
            if scope is not None and name in scope.bindings:
                return scope, name
        return None

    def resolve_reference(
        self,
        node: ast.AST,
        scope: AnnotationScope,
        *,
        stop_at_type_alias: bool = False,
    ) -> tuple[ast.AST, AnnotationScope] | None:
        visited: set[tuple[AnnotationScope, str]] = set()
        while True:
            node = unquote(node)
            if isinstance(node, ast.Name):
                owner = scope.owner(node.id)
                binding = owner.bindings.get(node.id)
                if binding is not None:
                    key = (owner, node.id)
                    if key in visited:
                        return None
                    visited.add(key)
                if isinstance(binding, tuple):
                    if len(binding) != 1:
                        return node, owner
                    expression = binding[0]
                    alias_scope = owner.alias_scopes.get(expression)
                    if stop_at_type_alias and alias_scope is not None:
                        return node, owner
                    node, scope = expression, alias_scope or owner
                    continue
            qualified = scope.qualified_name(node)
            if qualified in LITERALS or qualified in ANNOTATED:
                return node, scope
            imported = self.imported_binding(qualified)
            if imported is None:
                return node, scope
            scope, name = imported
            node = ast.Name(id=name)

    def reference_origin(self, node: ast.AST, scope: AnnotationScope) -> str:
        resolved = self.resolve_reference(node, scope)
        if resolved is None:
            return ""
        node, scope = resolved
        if isinstance(node, ast.Name) and isinstance(scope.owner(node.id).bindings.get(node.id), tuple):
            return ""
        return scope.qualified_name(node)

    def type_names(
        self,
        node: ast.AST,
        scope: AnnotationScope,
        visited: frozenset[tuple[AnnotationScope, str]] = frozenset(),
    ) -> Iterator[str]:
        node = unquote(node)
        if isinstance(node, ast.Name) and node.id in scope.owner(node.id).bindings:
            yield from self.resolve_binding(node.id, scope.owner(node.id), visited)
        elif isinstance(node, ast.Name | ast.Attribute):
            yield from self.resolve_name(scope.qualified_name(node), visited)
        elif isinstance(node, ast.Subscript):
            name = self.reference_origin(node.value, scope)
            if name in LITERALS:
                return
            yield from self.type_names(node.value, scope, visited)
            if name in ANNOTATED and isinstance(node.slice, ast.Tuple):
                if node.slice.elts:
                    yield from self.type_names(node.slice.elts[0], scope, visited)
            else:
                yield from self.type_names(node.slice, scope, visited)
        elif isinstance(node, ast.Tuple | ast.List) or (
            isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr)
        ):
            for child in ast.iter_child_nodes(node):
                yield from self.type_names(child, scope, visited)

    def resolve_binding(
        self,
        name: str,
        scope: AnnotationScope,
        visited: frozenset[tuple[AnnotationScope, str]],
    ) -> Iterator[str]:
        key = (scope, name)
        if key in visited:
            return
        visited = visited | {key}
        binding = scope.bindings[name]
        if isinstance(binding, str):
            yield from self.resolve_name(binding, visited)
        else:
            for expression in binding:
                yield from self.type_names(expression, scope.alias_scopes.get(expression, scope), visited)

    def resolve_name(
        self,
        name: str,
        visited: frozenset[tuple[AnnotationScope, str]],
    ) -> Iterator[str]:
        if name in FORBIDDEN_TYPES or name in RESPONSE_TYPES:
            yield name
        elif (imported := self.imported_binding(name)) is not None:
            scope, attribute = imported
            yield from self.resolve_binding(attribute, scope, visited)

    def diagnostics(
        self,
        node: Function,
        scope: AnnotationScope,
        *,
        method: bool,
    ) -> Iterator[Diagnostic]:
        args = node.args
        positional = (*args.posonlyargs, *args.args)
        annotations = []
        for parameter in (*positional, args.vararg, *args.kwonlyargs, args.kwarg):
            if parameter is None:
                continue
            if parameter.annotation is not None:
                annotations.append(parameter.annotation)
            elif not (method and positional and parameter is positional[0]):
                yield (
                    parameter.lineno,
                    parameter.col_offset,
                    f"TP001 missing type for parameter '{parameter.arg}'",
                )
        if node.returns is None:
            yield node.lineno, node.col_offset, f"TP001 missing return type for function '{node.name}'"
        else:
            annotations.append(node.returns)
        for annotation in annotations:
            forbidden = {
                FORBIDDEN_TYPES[name]
                for name in self.type_names(annotation, scope)
                if name in FORBIDDEN_TYPES
            }
            for name in sorted(forbidden):
                yield annotation.lineno, annotation.col_offset, f"TP002 forbidden type '{name}'"

    def is_http_route(self, node: Function, scope: AnnotationScope) -> bool:
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute):
                continue
            if decorator.func.attr not in HTTP_METHODS:
                continue
            resolved = self.resolve_reference(decorator.func.value, scope)
            if resolved is not None:
                receiver, owner = resolved
                if (
                    isinstance(receiver, ast.Call)
                    and self.reference_origin(receiver.func, owner) in ROUTER_TYPES
                ):
                    return True
        return False

    def uses_unnamed_union(self, annotation: ast.expr, scope: AnnotationScope) -> bool:
        resolved = self.resolve_reference(annotation, scope, stop_at_type_alias=True)
        if resolved is None:
            return False
        node, owner = resolved
        if isinstance(node, ast.BinOp):
            return isinstance(node.op, ast.BitOr)
        return isinstance(node, ast.Subscript) and self.reference_origin(node.value, owner) in UNIONS

    def annotated_parts(self, annotation: ast.expr, scope: AnnotationScope) -> Sequence[ast.expr]:
        node = unquote(annotation)
        if (
            isinstance(node, ast.Subscript)
            and isinstance(node.slice, ast.Tuple)
            and self.reference_origin(node.value, scope) in ANNOTATED
        ):
            return node.slice.elts
        return ()

    def is_query(self, value: ast.expr | None, scope: AnnotationScope) -> bool:
        return isinstance(value, ast.Call) and self.reference_origin(value.func, scope) in QUERY_TYPES

    def is_named_query_type(self, annotation: ast.expr, scope: AnnotationScope) -> bool:
        resolved = self.resolve_reference(annotation, scope)
        if resolved is None:
            return False
        node, owner = resolved
        if not isinstance(node, ast.Name | ast.Attribute):
            return False
        name = owner.qualified_name(node)
        # FastAPI validates the fields of the named type. Here only obvious non-model types are excluded.
        if isinstance(node, ast.Name) and isinstance(owner.owner(node.id).bindings.get(node.id), tuple):
            return True
        return (
            bool(name)
            and name not in NON_MODEL_QUERY_TYPES
            and name.removeprefix("builtins.") not in BUILTIN_QUERY_TYPES
        )

    def needs_query_model(
        self,
        node: Function,
        scope: AnnotationScope,
        parameters: Sequence[ast.arg],
        body: Sequence[ast.AST],
    ) -> bool:
        request_names = set()
        declares_query = False
        for parameter in parameters:
            annotation = parameter.annotation
            if annotation is None:
                continue
            parts = self.annotated_parts(annotation, scope)
            request_type = parts[0] if parts else annotation
            if self.reference_origin(request_type, scope) in REQUEST_TYPES:
                request_names.add(parameter.arg)
            if any(self.is_query(metadata, scope) for metadata in parts[1:]):
                if self.is_named_query_type(parts[0], scope):
                    return False
                declares_query = True
        if not request_names:
            return False
        defaults = (*node.args.defaults, *node.args.kw_defaults)
        return (
            declares_query
            or any(self.is_query(default, scope) for default in defaults)
            or any(
                isinstance(child, ast.Attribute)
                and child.attr == "query_params"
                and isinstance(child.ctx, ast.Load)
                and isinstance(child.value, ast.Name)
                and child.value.id in request_names
                for child in body
            )
        )

    def http_diagnostics(self, node: Function, scope: AnnotationScope) -> Iterator[Diagnostic]:
        if not self.is_http_route(node, scope):
            return
        if node.returns is not None:
            annotation = node.returns
            if any(name in RESPONSE_TYPES for name in self.type_names(annotation, scope)):
                yield annotation.lineno, annotation.col_offset, "TP003 use a concrete HTTP response type"
            if self.uses_unnamed_union(annotation, scope):
                yield (
                    annotation.lineno,
                    annotation.col_offset,
                    "TP005 declare the return union with the type statement",
                )

        body = tuple(function_body(node.body))
        args = node.args
        parameters = tuple(
            parameter
            for parameter in (*args.posonlyargs, *args.args, args.vararg, *args.kwonlyargs, args.kwarg)
            if parameter is not None
        )
        if self.needs_query_model(node, scope, parameters, body):
            yield node.lineno, node.col_offset, "TP004 use a named query model with Annotated and Query()"

        body_scope = AnnotationScope(scope.package, scope)
        body_scope.bindings.update((parameter.arg, ()) for parameter in parameters)
        body_scope.collect(node.body)
        for child in body:
            if (
                isinstance(child, ast.Return)
                and isinstance(child.value, ast.Call)
                and self.reference_origin(child.value.func, body_scope) in RESPONSE_TYPES
            ):
                yield (
                    child.value.lineno,
                    child.value.col_offset,
                    "TP003 construct a concrete HTTP response type",
                )


def function_body(statements: Iterable[ast.AST]) -> Iterator[ast.AST]:
    for statement in statements:
        if not isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda):
            yield statement
            yield from function_body(ast.iter_child_nodes(statement))


def scan_functions(
    node: ast.AST,
    scope: AnnotationScope,
    policy: AnnotationPolicy,
    selected: set[Function] | None,
    *,
    in_class: bool = False,
) -> Iterator[Diagnostic]:
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        inner = AnnotationScope(scope.package, scope)
        inner.add_type_parameters(node.type_params)
        if selected is None or node in selected:
            method = in_class and not any(
                scope.qualified_name(decorator) in {"staticmethod", "builtins.staticmethod"}
                for decorator in node.decorator_list
            )
            yield from policy.diagnostics(node, inner, method=method)
            yield from policy.http_diagnostics(node, inner)
        inner.collect(node.body)
        for statement in node.body:
            yield from scan_functions(statement, inner, policy, selected)
    elif isinstance(node, ast.ClassDef):
        inner = AnnotationScope(scope.package, scope)
        inner.add_type_parameters(node.type_params)
        inner.collect(node.body)
        for statement in node.body:
            yield from scan_functions(statement, inner, policy, selected, in_class=True)
    else:
        for child in ast.iter_child_nodes(node):
            yield from scan_functions(child, scope, policy, selected, in_class=in_class)


def type_diagnostics(
    path: Path,
    source: bytes,
    snapshot: Snapshot | None = None,
    previous: bytes | None = None,
) -> Iterator[Diagnostic]:
    module = ast.parse(source, filename=str(path))
    snapshot = snapshot or Snapshot()
    scope = module_scope(path, module)
    selected = changed_functions(previous, source, module) if previous is not None else None
    yield from scan_functions(module, scope, AnnotationPolicy(snapshot), selected)


def line_owners(module: ast.Module, length: int) -> list[Function | None]:
    owners: list[Function | None] = [None] * length
    for node in ast.walk(module):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            start = node.decorator_list[0].lineno if node.decorator_list else node.lineno
            end = node.end_lineno or node.lineno
            owners[start - 1 : end] = [node] * (end - start + 1)
    return owners


def changed_functions(previous: bytes, source: bytes, module: ast.Module) -> set[Function]:
    old_lines, new_lines = previous.splitlines(), source.splitlines()
    new_owners = line_owners(module, len(new_lines))
    try:
        old_module = ast.parse(previous)
    except SyntaxError:
        return {node for node in new_owners if node is not None}
    old_owners = line_owners(old_module, len(old_lines))
    changes = SequenceMatcher(None, old_lines, new_lines, autojunk=False).get_opcodes()
    selected: set[Function] = set()
    deleted_from: set[Function] = set()
    surviving: dict[Function, Function] = {}
    for operation, old_start, old_end, new_start, new_end in changes:
        if operation == "equal":
            for old, new in zip(old_owners[old_start:old_end], new_owners[new_start:new_end], strict=True):
                if old is not None and new is not None and old.name == new.name:
                    surviving[old] = new
        else:
            deleted_from.update(owner for owner in old_owners[old_start:old_end] if owner is not None)
            selected.update(owner for owner in new_owners[new_start:new_end] if owner is not None)
    selected.update(surviving[owner] for owner in deleted_from if owner in surviving)
    return selected


def git_output(*arguments: str, input_bytes: bytes | None = None) -> bytes:
    return subprocess.run(
        ["git", *arguments],
        input=input_bytes,
        stdout=subprocess.PIPE,
        check=True,
    ).stdout


def read_blobs(ids: Sequence[bytes]) -> list[bytes]:
    if not ids:
        return []
    stream = BytesIO(git_output("cat-file", "--batch", input_bytes=b"\n".join(ids) + b"\n"))
    blobs = []
    for object_id in ids:
        header = stream.readline().split()
        if len(header) != 3 or header[:2] != [object_id, b"blob"] or not header[2].isdigit():
            raise OSError(f"Git could not read indexed blob {object_id.decode()}")
        size = int(header[2])
        source = stream.read(size)
        if len(source) != size or stream.read(1) != b"\n":
            raise OSError(f"Git returned an incomplete blob for {object_id.decode()}")
        blobs.append(source)
    return blobs


def in_scope(path: Path, requested: Sequence[Path]) -> bool:
    return any(path == candidate or path.is_relative_to(candidate) for candidate in requested)


class IndexSnapshot(Snapshot):
    def __init__(self, requested: Sequence[Path]) -> None:
        super().__init__()
        records = git_output("ls-files", "--stage", "-z", "--").split(b"\0")
        entries = []
        for record in filter(None, records):
            metadata, raw_path = record.split(b"\t", 1)
            if raw_path.endswith(b".py"):
                mode, object_id, stage = metadata.split()
                path = Path(os.fsdecode(raw_path))
                if stage != b"0":
                    if in_scope(path, requested):
                        raise OSError(f"Unmerged Python file in the Git index: {path.as_posix()}")
                    continue
                if mode.startswith(b"100"):
                    entries.append((path, object_id))
        blobs = read_blobs([object_id for _, object_id in entries])
        self.indexed_sources = dict(zip((path for path, _ in entries), blobs, strict=True))
        self.paths = sorted(path for path in self.indexed_sources if in_scope(path, requested))

    def changes(self) -> Iterator[tuple[Path, bytes | None]]:
        records = iter(
            git_output(
                "diff",
                "--cached",
                "--raw",
                "--no-abbrev",
                "--find-renames",
                "-z",
                "--",
            ).split(b"\0")
        )
        entries = []
        for metadata in filter(None, records):
            old_mode, _, old_id, new_id, status = metadata.split()
            path = Path(os.fsdecode(next(records)))
            if status.startswith((b"R", b"C")):
                path = Path(os.fsdecode(next(records)))
            if path in self.paths and old_id != new_id:
                entries.append((path, old_id if old_mode.startswith(b":100") else None))
        entries.sort()
        previous = iter(read_blobs([old_id for _, old_id in entries if old_id is not None]))
        for path, previous_id in entries:
            yield path, next(previous) if previous_id is not None else None


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check Python function signatures against the CheckStock type policy."
    )
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="Python files or directories (default: app scripts run.py .githooks/check_type_policy.py)",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--index", action="store_true", help="Audit all selected Python files in the Git index")
    mode.add_argument(
        "--changed-functions",
        action="store_true",
        help="Audit new and changed functions in the Git index compared with HEAD",
    )
    arguments = parser.parse_args()
    requested = arguments.paths or DEFAULT_PATHS
    snapshot: Snapshot
    try:
        if arguments.index or arguments.changed_functions:
            checkout = Path.cwd()
            indexed_paths = [Path(os.path.relpath(path, checkout)) for path in requested]
            indexed = IndexSnapshot(indexed_paths)
            snapshot = indexed
            files = (
                list(indexed.changes())
                if arguments.changed_functions
                else [(path, None) for path in indexed.paths]
            )
        else:
            snapshot = Snapshot()
            existing = arguments.paths or [path for path in DEFAULT_PATHS if path.exists()]
            paths = {
                source for path in existing for source in (path.rglob("*.py") if path.is_dir() else (path,))
            }
            files = [(path, None) for path in sorted(paths)]
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Cannot check the Git index: {error}", file=sys.stderr)
        return 2
    count = 0
    failed_to_read = False
    for path, previous in files:
        try:
            diagnostics = sorted(type_diagnostics(path, snapshot.source(path), snapshot, previous))
        except (OSError, SyntaxError) as error:
            print(f"{path.as_posix()}: {error}", file=sys.stderr)
            failed_to_read = True
            continue
        for line, column, message in diagnostics:
            print(f"{path.as_posix()}:{line}:{column + 1}: {message}")
        count += len(diagnostics)
    print(f"{count} type policy violations in {len(files)} Python files.")
    if failed_to_read:
        return 2
    return int(count > 0)


if __name__ == "__main__":
    raise SystemExit(main())
