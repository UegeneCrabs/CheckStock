import argparse
import ast
import importlib.util
import os
import subprocess
import sys
from collections.abc import Callable, Container, Iterable, Iterator, Sequence
from difflib import SequenceMatcher
from io import BytesIO
from pathlib import Path
from typing import NamedTuple, NewType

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
    "map": "map",
    "builtins.map": "map",
    "collections.ChainMap": "ChainMap",
    "typing.ChainMap": "ChainMap",
    "collections.Counter": "Counter",
    "typing.Counter": "Counter",
    "collections.defaultdict": "defaultdict",
    "typing.DefaultDict": "defaultdict",
    "collections.OrderedDict": "OrderedDict",
    "typing.OrderedDict": "OrderedDict",
    "collections.UserDict": "UserDict",
    "types.MappingProxyType": "MappingProxyType",
    "TypedDict": "TypedDict",
    "typing.TypedDict": "TypedDict",
    "typing_extensions.TypedDict": "TypedDict",
    "object": "object",
    "builtins.object": "object",
    "JsonValue": "JsonValue",
    "pydantic.JsonValue": "JsonValue",
    "pydantic.types.JsonValue": "JsonValue",
}
DICT_BASES = {"dict", "builtins.dict", "typing.Dict", "typing_extensions.Dict"}
MAPPING_TYPES = {
    name
    for name, family in FORBIDDEN_TYPES.items()
    if family
    in {
        "dict",
        "Mapping",
        "MutableMapping",
        "ChainMap",
        "Counter",
        "defaultdict",
        "OrderedDict",
        "UserDict",
        "MappingProxyType",
    }
}
FORBIDDEN_MODEL_BASES = (
    DICT_BASES
    | {name for name, family in FORBIDDEN_TYPES.items() if family in {"Mapping", "MutableMapping"}}
    | {"tuple", "builtins.tuple", "typing.Tuple", "typing_extensions.Tuple"}
)
PROTOCOL_BASES = {"typing.Protocol", "typing_extensions.Protocol"}
DATABASE_ROW_TYPES = {
    "asyncpg.Record",
    "asyncpg.protocol.Record",
    "asyncpg.protocol.record.Record",
    "sqlalchemy.Row",
    "sqlalchemy.RowMapping",
    "sqlalchemy.engine.Row",
    "sqlalchemy.engine.RowMapping",
    "sqlalchemy.engine.row.Row",
    "sqlalchemy.engine.row.RowMapping",
    "sqlite3.Row",
    "sqlite3.dbapi2.Row",
}
BUILTIN_COLLECTIONS = {"tuple", "list", "set", "frozenset"}
ABC_COLLECTIONS = {
    "AsyncGenerator",
    "AsyncIterable",
    "AsyncIterator",
    "Collection",
    "Container",
    "Generator",
    "ItemsView",
    "Iterable",
    "Iterator",
    "KeysView",
    "MappingView",
    "MutableSequence",
    "MutableSet",
    "Reversible",
    "Sequence",
    "ValuesView",
}
COLLECTION_TYPES = {
    **{name: name for name in BUILTIN_COLLECTIONS},
    **{f"builtins.{name}": name for name in BUILTIN_COLLECTIONS},
    **{name: name for name in ABC_COLLECTIONS},
    **{f"collections.abc.{name}": name for name in ABC_COLLECTIONS | {"Set"}},
    **{f"typing.{name}": name for name in ABC_COLLECTIONS | {"AbstractSet"}},
    **{f"typing_extensions.{name}": name for name in ABC_COLLECTIONS | {"AbstractSet"}},
    "typing.Tuple": "tuple",
    "typing.List": "list",
    "typing.Set": "set",
    "typing.FrozenSet": "frozenset",
    "collections.deque": "deque",
    "typing.Deque": "deque",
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
DEFAULT_PATHS = (
    Path("app"),
    Path("scripts"),
    Path("run.py"),
    Path(".githooks/check_type_policy.py"),
    Path(".githooks/check_class_policy.py"),
)

type Function = ast.FunctionDef | ast.AsyncFunctionDef
AnnotationName = NewType("AnnotationName", str)
type BindingVisit = tuple[AnnotationScope, AnnotationName] | ast.AST


class Diagnostic(NamedTuple):
    line: int
    column: int
    message: str


class AnnotationIssue(NamedTuple):
    code: str
    message: str


type TypeUse = AnnotationName | AnnotationIssue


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
        self.class_bases: dict[str, Sequence[ast.expr]] = {}
        self.alias_parameters: tuple[ast.TypeVar, ...] = ()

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
                parameters = tuple(p for p in statement.type_params if isinstance(p, ast.TypeVar))
                if len(parameters) == len(statement.type_params):
                    scope.alias_parameters = parameters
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
                if isinstance(statement, ast.ClassDef):
                    self.class_bases[statement.name] = statement.bases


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

    def imported_binding(self, qualified: str) -> tuple[AnnotationScope, AnnotationName] | None:
        module, separator, name = qualified.rpartition(".")
        if separator:
            scope = self.snapshot.module_scope(module)
            if scope is not None and name in scope.bindings:
                return scope, AnnotationName(name)
        return None

    def resolve_reference(
        self,
        node: ast.AST,
        scope: AnnotationScope,
        *,
        stop_at_type_alias: bool = False,
        allow_forward_reference: bool = True,
    ) -> tuple[ast.AST, AnnotationScope] | None:
        visited: set[tuple[AnnotationScope, str]] = set()
        while True:
            if allow_forward_reference:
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

    def has_class_base(
        self,
        base: ast.expr,
        scope: AnnotationScope,
        names: Container[AnnotationName],
        visited: frozenset[ast.expr] = frozenset(),
    ) -> bool:
        if base in visited:
            return False
        result = self.resolve_reference(base, scope, stop_at_type_alias=True, allow_forward_reference=False)
        if result is None:
            return False
        node, scope = result
        visited = visited | {base}
        if isinstance(node, ast.Subscript):
            return self.has_class_base(node.value, scope, names, visited)
        if isinstance(node, ast.Name):
            owner = scope.owner(node.id)
            if isinstance(owner.bindings.get(node.id), tuple):
                return any(
                    self.has_class_base(parent, owner, names, visited)
                    for parent in owner.class_bases.get(node.id, ())
                )
        return AnnotationName(scope.qualified_name(node)) in names

    def specialize_alias(
        self, node: ast.Subscript, scope: AnnotationScope
    ) -> tuple[ast.expr, AnnotationScope] | None:
        resolved = self.resolve_reference(node.value, scope, stop_at_type_alias=True)
        if resolved is None:
            return None
        name, owner = resolved
        if not isinstance(name, ast.Name):
            return None
        binding = owner.bindings.get(name.id)
        if not isinstance(binding, tuple) or len(binding) != 1:
            return None
        expression = binding[0]
        alias = owner.alias_scopes.get(expression)
        if alias is None or not alias.alias_parameters:
            return None
        arguments = node.slice.elts if isinstance(node.slice, ast.Tuple) else (node.slice,)
        if len(arguments) > len(alias.alias_parameters) or any(
            isinstance(arg, ast.Starred) for arg in arguments
        ):
            return None
        specialized = AnnotationScope(alias.package, alias)
        for parameter, argument in zip(alias.alias_parameters, arguments, strict=False):
            specialized.bindings[parameter.name] = (
                argument,
                *(part for part in (parameter.bound, parameter.default_value) if part is not None),
            )
            specialized.alias_scopes[argument] = scope
        return expression, specialized

    def type_uses(
        self,
        node: ast.AST,
        scope: AnnotationScope,
        visited: frozenset[BindingVisit] = frozenset(),
    ) -> Iterator[TypeUse]:
        reference = node
        node = unquote(node)
        if isinstance(node, ast.Name) and node.id in scope.owner(node.id).bindings:
            yield from self.resolve_binding(node.id, scope.owner(node.id), visited)
        elif isinstance(node, ast.Name | ast.Attribute):
            yield from self.resolve_name(scope.qualified_name(node), visited)
        elif isinstance(node, ast.Subscript):
            name = self.reference_origin(node.value, scope)
            if name in LITERALS:
                return
            if name in ANNOTATED and isinstance(node.slice, ast.Tuple):
                if node.slice.elts:
                    yield from self.type_uses(node.slice.elts[0], scope, visited)
            elif name in MAPPING_TYPES:
                yield AnnotationName(name)
                yield from (use for use in self.type_uses(node.slice, scope, visited) if use != "str")
            else:
                collection = COLLECTION_TYPES.get(name)
                if collection is None:
                    specialized = self.specialize_alias(node, scope) if not name else None
                    if specialized is None:
                        yield from self.type_uses(node.value, scope, visited)
                    elif reference not in visited:
                        expression, owner = specialized
                        yield from self.type_uses(expression, owner, visited | {reference})
                for use in self.type_uses(node.slice, scope, visited):
                    if use != "str" or name in UNIONS:
                        yield use
                    elif collection is not None:
                        yield AnnotationIssue(
                            "TP006", f"use a named element type in '{collection}' instead of 'str'"
                        )
        elif isinstance(node, ast.Call):
            if FORBIDDEN_TYPES.get(self.reference_origin(node.func, scope)) == "TypedDict":
                yield AnnotationName("TypedDict")
        elif isinstance(node, ast.Starred):
            yield from self.type_uses(node.value, scope, visited)
        elif isinstance(node, ast.Tuple | ast.List) or (
            isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr)
        ):
            for child in ast.iter_child_nodes(node):
                yield from self.type_uses(child, scope, visited)

    def resolve_binding(
        self,
        name: str,
        scope: AnnotationScope,
        visited: frozenset[BindingVisit],
    ) -> Iterator[TypeUse]:
        key = (scope, AnnotationName(name))
        if key in visited:
            return
        visited = visited | {key}
        binding = scope.bindings[name]
        if isinstance(binding, str):
            yield from self.resolve_name(binding, visited)
        else:
            for expression in binding:
                yield from self.type_uses(expression, scope.alias_scopes.get(expression, scope), visited)
            bases = scope.class_bases.get(name, ())
            if any(
                isinstance(use, str) and FORBIDDEN_TYPES.get(use) == "TypedDict"
                for base in bases
                for use in self.type_uses(
                    base.value if isinstance(base, ast.Subscript) else base, scope, visited
                )
            ):
                yield AnnotationName("TypedDict")
            if any(self.has_class_base(base, scope, PROTOCOL_BASES) for base in bases):
                yield AnnotationName("typing.Protocol")
            if any(self.has_class_base(base, scope, FORBIDDEN_MODEL_BASES) for base in bases):
                yield AnnotationIssue(
                    "TP009",
                    "models in function signatures must not inherit from dict, Mapping, MutableMapping or tuple",
                )

    def resolve_name(
        self,
        name: str,
        visited: frozenset[BindingVisit],
    ) -> Iterator[TypeUse]:
        if name in {"str", "builtins.str"}:
            yield AnnotationName("str")
        elif (
            name in FORBIDDEN_TYPES
            or name in RESPONSE_TYPES
            or name in PROTOCOL_BASES
            or name in DATABASE_ROW_TYPES
        ):
            yield AnnotationName(name)
        elif (collection := COLLECTION_TYPES.get(name)) is not None:
            yield AnnotationIssue("TP006", f"specify element types for '{collection}'")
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
        parameters = tuple(
            parameter
            for parameter in (*positional, args.vararg, *args.kwonlyargs, args.kwarg)
            if parameter is not None
        )
        annotations = []
        for parameter in parameters:
            if parameter.annotation is not None:
                annotations.append(parameter.annotation)
            elif not (method and positional and parameter is positional[0]):
                yield Diagnostic(
                    parameter.lineno,
                    parameter.col_offset,
                    f"TP001 missing type for parameter '{parameter.arg}'",
                )
        if node.returns is None:
            yield Diagnostic(
                node.lineno, node.col_offset, f"TP001 missing return type for function '{node.name}'"
            )
        else:
            annotations.append(node.returns)
        for annotation in annotations:
            messages = set()
            uses_protocol = False
            for use in self.type_uses(annotation, scope):
                if isinstance(use, AnnotationIssue):
                    messages.add(f"{use.code} {use.message}")
                elif use in FORBIDDEN_TYPES:
                    messages.add(f"TP002 forbidden type '{FORBIDDEN_TYPES[use]}'")
                elif use in PROTOCOL_BASES:
                    uses_protocol = True
                elif annotation is node.returns and use in DATABASE_ROW_TYPES:
                    messages.add("TP011 convert database rows to named DTOs before returning them")
            for message in sorted(messages):
                yield Diagnostic(annotation.lineno, annotation.col_offset, message)
            if uses_protocol and annotation is node.returns:
                yield from self.dictionary_return_diagnostics(node, scope, parameters)
        yield from self.query_diagnostics(node, scope, parameters)

    def dictionary_return_diagnostics(
        self, node: Function, scope: AnnotationScope, parameters: Sequence[ast.arg]
    ) -> Iterator[Diagnostic]:
        body_scope = AnnotationScope(scope.package, scope)
        body_scope.bindings.update((parameter.arg, ()) for parameter in parameters)
        body_scope.collect(node.body)
        for child in function_body(node.body):
            if isinstance(child, ast.Return) and child.value is not None:
                for value in return_branches(child.value):
                    if isinstance(value, ast.Dict | ast.DictComp) or (
                        isinstance(value, ast.Call)
                        and self.reference_origin(value.func, body_scope) in DICT_BASES
                    ):
                        yield Diagnostic(
                            value.lineno,
                            value.col_offset,
                            "TP008 return a named DTO instead of a dictionary as a Protocol",
                        )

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

    def query_diagnostics(
        self,
        node: Function,
        scope: AnnotationScope,
        parameters: Sequence[ast.arg],
    ) -> Iterator[Diagnostic]:
        request_names = set()
        declares_query = False
        has_query_model = False
        for parameter in parameters:
            annotation = parameter.annotation
            if annotation is None:
                continue
            parts = self.annotated_parts(annotation, scope)
            request_type = parts[0] if parts else annotation
            if self.reference_origin(request_type, scope) in REQUEST_TYPES:
                request_names.add(parameter.arg)
            if any(self.is_query(metadata, scope) for metadata in parts[1:]):
                declares_query = True
                has_query_model |= self.is_named_query_type(parts[0], scope)
        if not request_names:
            return
        if any(
            isinstance(child, ast.Attribute)
            and child.attr == "query_params"
            and isinstance(child.ctx, ast.Load)
            and isinstance(child.value, ast.Name)
            and child.value.id in request_names
            for child in function_body(node.body)
        ):
            yield Diagnostic(node.lineno, node.col_offset, "TP004 pass query values through typed parameters")
        elif not has_query_model:
            defaults = (*node.args.defaults, *node.args.kw_defaults)
            if declares_query or any(self.is_query(default, scope) for default in defaults):
                yield Diagnostic(
                    node.lineno, node.col_offset, "TP004 use a named query model with Annotated and Query()"
                )

    def http_diagnostics(self, node: Function, scope: AnnotationScope) -> Iterator[Diagnostic]:
        if not self.is_http_route(node, scope):
            return
        if node.returns is not None:
            annotation = node.returns
            if any(use in RESPONSE_TYPES for use in self.type_uses(annotation, scope)):
                yield Diagnostic(
                    annotation.lineno, annotation.col_offset, "TP003 use a concrete HTTP response type"
                )
            if self.uses_unnamed_union(annotation, scope):
                yield Diagnostic(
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
        body_scope = AnnotationScope(scope.package, scope)
        body_scope.bindings.update((parameter.arg, ()) for parameter in parameters)
        body_scope.collect(node.body)
        for child in body:
            if (
                isinstance(child, ast.Return)
                and isinstance(child.value, ast.Call)
                and self.reference_origin(child.value.func, body_scope) in RESPONSE_TYPES
            ):
                yield Diagnostic(
                    child.value.lineno,
                    child.value.col_offset,
                    "TP003 construct a concrete HTTP response type",
                )


def function_body(statements: Iterable[ast.AST]) -> Iterator[ast.AST]:
    for statement in statements:
        if not isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda):
            yield statement
            yield from function_body(ast.iter_child_nodes(statement))


def return_branches(value: ast.expr) -> Iterator[ast.expr]:
    if isinstance(value, ast.IfExp):
        yield from return_branches(value.body)
        yield from return_branches(value.orelse)
    else:
        yield value


def scan_functions(
    node: ast.AST,
    scope: AnnotationScope,
    policy: AnnotationPolicy,
    functions: set[Function] | None,
    *,
    in_class: bool = False,
) -> Iterator[Diagnostic]:
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        inner = AnnotationScope(scope.package, scope)
        inner.add_type_parameters(node.type_params)
        if functions is None or node in functions:
            method = in_class and not any(
                scope.qualified_name(decorator) in {"staticmethod", "builtins.staticmethod"}
                for decorator in node.decorator_list
            )
            yield from policy.diagnostics(node, inner, method=method)
            yield from policy.http_diagnostics(node, inner)
        inner.collect(node.body)
        for statement in node.body:
            yield from scan_functions(statement, inner, policy, functions)
    elif isinstance(node, ast.ClassDef):
        inner = AnnotationScope(scope.package, scope)
        inner.add_type_parameters(node.type_params)
        inner.collect(node.body)
        for statement in node.body:
            yield from scan_functions(statement, inner, policy, functions, in_class=True)
    else:
        for child in ast.iter_child_nodes(node):
            yield from scan_functions(child, scope, policy, functions, in_class=in_class)


def type_diagnostics(
    path: Path,
    source: bytes,
    snapshot: Snapshot | None = None,
    previous: bytes | None = None,
) -> Iterator[Diagnostic]:
    module = ast.parse(source, filename=str(path))
    snapshot = snapshot or Snapshot()
    scope = module_scope(path, module)
    functions = None
    if previous is not None:
        try:
            old_module = ast.parse(previous)
        except SyntaxError:
            pass
        else:
            functions = changed_functions(previous, source, old_module, module)
    yield from scan_functions(module, scope, AnnotationPolicy(snapshot), functions)


def line_owners(module: ast.Module, length: int) -> list[Function | None]:
    owners: list[Function | None] = [None] * length
    for node in ast.walk(module):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            start = node.decorator_list[0].lineno if node.decorator_list else node.lineno
            end = node.end_lineno or node.lineno
            owners[start - 1 : end] = [node] * (end - start + 1)
    return owners


def changed_functions(
    previous: bytes, source: bytes, old_module: ast.Module, module: ast.Module
) -> set[Function]:
    old_lines, new_lines = previous.splitlines(), source.splitlines()
    new_owners = line_owners(module, len(new_lines))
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
            raise OSError(f"Git could not read blob {object_id.decode()}")
        size = int(header[2])
        source = stream.read(size)
        if len(source) != size or stream.read(1) != b"\n":
            raise OSError(f"Git returned an incomplete blob for {object_id.decode()}")
        blobs.append(source)
    return blobs


def in_scope(path: Path, requested: Sequence[Path]) -> bool:
    return any(path == candidate or path.is_relative_to(candidate) for candidate in requested)


def git_changes(*arguments: str) -> Iterator[tuple[Path, bytes | None, bool]]:
    records = iter(
        git_output(
            "--no-optional-locks", "diff", "--raw", "--no-abbrev", "--find-renames", "-z", *arguments
        ).split(b"\0")
    )
    for metadata in filter(None, records):
        old_mode, _, old_id, new_id, status = metadata.split()
        path = Path(os.fsdecode(next(records)))
        if status.startswith((b"R", b"C")):
            path = Path(os.fsdecode(next(records)))
        yield path, old_id if old_mode.startswith(b":100") else None, old_id != new_id


def previous_sources(entries: Iterable[tuple[Path, bytes | None]]) -> Iterator[tuple[Path, bytes | None]]:
    ordered = sorted(entries)
    previous = iter(read_blobs([object_id for _, object_id in ordered if object_id is not None]))
    for path, object_id in ordered:
        yield path, next(previous) if object_id is not None else None


def worktree_changes(requested: Sequence[Path]) -> Iterator[tuple[Path, bytes | None]]:
    head = subprocess.run(["git", "rev-parse", "--verify", "--quiet", "HEAD"], stdout=subprocess.DEVNULL)
    if head.returncode == 1:
        candidates: dict[Path, bytes | None] = {}
        list_options = ("--cached", "--others")
    else:
        head.check_returncode()
        candidates = {path: previous_id for path, previous_id, _ in git_changes("HEAD", "--", "*.py")}
        list_options = ("--others",)
    records = git_output("ls-files", *list_options, "--exclude-standard", "-z", "--", "*.py").split(b"\0")
    for raw_path in filter(None, records):
        candidates.setdefault(Path(os.fsdecode(raw_path)), None)
    return previous_sources(
        (path, previous_id)
        for path, previous_id in candidates.items()
        if path.suffix == ".py" and in_scope(path, requested) and not path.is_symlink() and path.is_file()
    )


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
        selected = set(self.paths)
        return previous_sources(
            (path, previous_id)
            for path, previous_id, content_changed in git_changes("--cached", "--")
            if path in selected and content_changed
        )


def run_policy(
    check: Callable[[Path, bytes, Snapshot, bytes | None], Iterator[Diagnostic]],
    *,
    description: str,
    changed_option: str,
    changed_help: str,
) -> int:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help=f"Python files or directories (default: {' '.join(path.as_posix() for path in DEFAULT_PATHS)})",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--index", action="store_true", help="Audit all selected Python files in the Git index")
    mode.add_argument(
        changed_option,
        dest="changed",
        action="store_true",
        help=changed_help,
    )
    parser.add_argument(
        "--worktree",
        action="store_true",
        help=f"With {changed_option}, audit the working tree, including untracked Python files",
    )
    arguments = parser.parse_args()
    if arguments.worktree and not arguments.changed:
        parser.error(f"--worktree requires {changed_option}")
    requested = arguments.paths or DEFAULT_PATHS
    snapshot = Snapshot()
    try:
        if arguments.index or arguments.changed:
            checkout = Path.cwd()
            git_paths = [Path(os.path.relpath(path, checkout)) for path in requested]
            if arguments.worktree:
                files = list(worktree_changes(git_paths))
            else:
                indexed = IndexSnapshot(git_paths)
                snapshot = indexed
                files = (
                    list(indexed.changes()) if arguments.changed else [(path, None) for path in indexed.paths]
                )
        else:
            existing = arguments.paths or [path for path in DEFAULT_PATHS if path.exists()]
            paths = {
                source for path in existing for source in (path.rglob("*.py") if path.is_dir() else (path,))
            }
            files = [(path, None) for path in sorted(paths)]
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        input_name = "working tree" if arguments.worktree else "Git index"
        print(f"Cannot check the {input_name}: {error}", file=sys.stderr)
        return 2
    count = 0
    failed_to_read = False
    for path, previous in files:
        try:
            diagnostics = sorted(check(path, snapshot.source(path), snapshot, previous))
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


def main() -> int:
    return run_policy(
        type_diagnostics,
        description="Check Python function and method declarations against the CheckStock type policy.",
        changed_option="--changed-functions",
        changed_help="Audit new and changed functions and methods versus HEAD (Git index by default)",
    )


if __name__ == "__main__":
    raise SystemExit(main())
