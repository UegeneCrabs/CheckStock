import argparse
import ast
import importlib.util
import os
import subprocess
import sys
from collections.abc import Iterator, Sequence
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
        self.alias_scopes: dict[str, AnnotationScope] = {}

    def owner(self, name: str) -> "AnnotationScope":
        if name in self.bindings or self.parent is None:
            return self
        return self.parent.owner(name)

    def qualified_name(self, node: ast.AST) -> str:
        if isinstance(node, ast.Name):
            binding = self.owner(node.id).bindings.get(node.id, node.id)
            return binding if isinstance(binding, str) else node.id
        if isinstance(node, ast.Attribute):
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
                self.alias_scopes[statement.name.id] = scope
            elif isinstance(statement, ast.AnnAssign):
                if (
                    isinstance(statement.target, ast.Name)
                    and statement.value is not None
                    and self.qualified_name(unquote(statement.annotation)) in TYPE_ALIASES
                ):
                    self.bindings[statement.target.id] = (statement.value,)
            elif isinstance(statement, ast.Assign):
                value = statement.value
                if isinstance(value, ast.Call) and self.qualified_name(value.func) in TYPE_VARS:
                    definitions = (
                        *value.args[1:],
                        *(keyword.value for keyword in value.keywords if keyword.arg in {"bound", "default"}),
                    )
                elif isinstance(value, ast.Name | ast.Attribute | ast.Subscript | ast.BinOp | ast.Constant):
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

    def subscript_origin(self, node: ast.AST, scope: AnnotationScope) -> str:
        visited: set[tuple[AnnotationScope, str]] = set()
        while True:
            node = unquote(node)
            if isinstance(node, ast.Name) and node.id in scope.owner(node.id).bindings:
                scope, name = scope.owner(node.id), node.id
                key = (scope, name)
                if key in visited:
                    return ""
                visited.add(key)
                binding = scope.bindings[name]
                if not isinstance(binding, str):
                    if len(binding) != 1 or not isinstance(binding[0], ast.Name | ast.Attribute):
                        return ""
                    scope, node = scope.alias_scopes.get(name, scope), binding[0]
                    continue
                qualified = binding
            else:
                qualified = scope.qualified_name(node)
            if qualified in LITERALS or qualified in ANNOTATED or "." not in qualified:
                return qualified
            module, _, name = qualified.rpartition(".")
            imported = self.snapshot.module_scope(module)
            if imported is None or name not in imported.bindings:
                return qualified
            scope, node = imported, ast.Name(id=name)

    def forbidden_types(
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
            name = self.subscript_origin(node.value, scope)
            if name in LITERALS:
                return
            yield from self.forbidden_types(node.value, scope, visited)
            if name in ANNOTATED and isinstance(node.slice, ast.Tuple):
                if node.slice.elts:
                    yield from self.forbidden_types(node.slice.elts[0], scope, visited)
            else:
                yield from self.forbidden_types(node.slice, scope, visited)
        elif isinstance(node, ast.Tuple | ast.List) or (
            isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr)
        ):
            for child in ast.iter_child_nodes(node):
                yield from self.forbidden_types(child, scope, visited)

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
                yield from self.forbidden_types(expression, scope.alias_scopes.get(name, scope), visited)

    def resolve_name(
        self,
        name: str,
        visited: frozenset[tuple[AnnotationScope, str]],
    ) -> Iterator[str]:
        if name in FORBIDDEN_TYPES:
            yield FORBIDDEN_TYPES[name]
        elif "." in name:
            module, _, attribute = name.rpartition(".")
            scope = self.snapshot.module_scope(module)
            if scope is not None and attribute in scope.bindings:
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
            for name in sorted(set(self.forbidden_types(annotation, scope))):
                yield annotation.lineno, annotation.col_offset, f"TP002 forbidden type '{name}'"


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
