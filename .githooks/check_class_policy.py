import ast
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

from check_type_policy import (
    DATABASE_ROW_TYPES,
    FORBIDDEN_MODEL_BASES,
    FORBIDDEN_TYPES,
    AnnotationIssue,
    AnnotationPolicy,
    AnnotationScope,
    Diagnostic,
    Snapshot,
    module_scope,
    run_policy,
)


class ClassDeclaration(NamedTuple):
    header: str
    node: ast.ClassDef


class ClassChanges(NamedTuple):
    headers: set[ast.ClassDef]
    fields: set[ast.AnnAssign]


def class_fields(node: ast.ClassDef) -> Iterator[ast.AnnAssign]:
    for statement in node.body:
        if isinstance(statement, ast.AnnAssign) and statement.simple:
            yield statement


def class_declarations(node: ast.AST, scope: str = "") -> Iterator[ClassDeclaration]:
    if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
        scope = f"{scope}/{type(node).__name__}:{node.name}"
    if isinstance(node, ast.ClassDef):
        header = ast.ClassDef(
            name=node.name,
            bases=node.bases,
            keywords=node.keywords,
            type_params=node.type_params,
            decorator_list=node.decorator_list,
            body=[],
        )
        yield ClassDeclaration(f"{scope}/{ast.dump(header)}", node)
    for child in ast.iter_child_nodes(node):
        yield from class_declarations(child, scope)


def changed_classes(previous: ast.Module, module: ast.Module) -> ClassChanges:
    old_classes = tuple(class_declarations(previous))
    remaining_headers = Counter(declaration.header for declaration in old_classes)
    remaining_fields = Counter(
        (declaration.header, ast.dump(field))
        for declaration in old_classes
        for field in class_fields(declaration.node)
    )
    headers = set()
    fields = set()
    for declaration in class_declarations(module):
        if remaining_headers[declaration.header]:
            remaining_headers[declaration.header] -= 1
        else:
            headers.add(declaration.node)
        for field in class_fields(declaration.node):
            key = declaration.header, ast.dump(field)
            if remaining_fields[key]:
                remaining_fields[key] -= 1
            else:
                fields.add(field)
    return ClassChanges(headers, fields)


def field_diagnostics(
    field: ast.AnnAssign, scope: AnnotationScope, policy: AnnotationPolicy
) -> Iterator[Diagnostic]:
    if not isinstance(field.target, ast.Name):
        return
    name = field.target.id
    annotation = field.annotation
    uses = tuple(policy.type_uses(annotation, scope))
    forbidden = sorted(
        {FORBIDDEN_TYPES[use] for use in uses if isinstance(use, str) and use in FORBIDDEN_TYPES}
    )
    if forbidden:
        yield Diagnostic(
            annotation.lineno,
            annotation.col_offset,
            f"TP010 forbidden types on field '{name}' ({', '.join(forbidden)})",
        )
    if any(isinstance(use, AnnotationIssue) and use.code == "TP009" for use in uses):
        yield Diagnostic(
            annotation.lineno,
            annotation.col_offset,
            f"TP010 models for field '{name}' must not inherit from dict, Mapping, MutableMapping or tuple",
        )
    if any(use in DATABASE_ROW_TYPES for use in uses):
        yield Diagnostic(
            annotation.lineno,
            annotation.col_offset,
            f"TP011 convert database rows to named DTOs for field '{name}'",
        )


def scan_classes(
    node: ast.AST, scope: AnnotationScope, policy: AnnotationPolicy, changes: ClassChanges | None
) -> Iterator[Diagnostic]:
    if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
        scope = AnnotationScope(scope.package, scope)
        scope.add_type_parameters(node.type_params)
        if isinstance(node, ast.ClassDef) and (changes is None or node in changes.headers):
            if any(policy.has_class_base(base, scope, FORBIDDEN_MODEL_BASES) for base in node.bases):
                yield Diagnostic(
                    node.lineno,
                    node.col_offset,
                    "TP007 classes must not inherit from dict, Mapping, MutableMapping or tuple",
                )
        scope.collect(node.body)
        if isinstance(node, ast.ClassDef):
            for field in class_fields(node):
                if changes is None or field in changes.fields:
                    yield from field_diagnostics(field, scope, policy)
        for statement in node.body:
            yield from scan_classes(statement, scope, policy, changes)
    else:
        for child in ast.iter_child_nodes(node):
            yield from scan_classes(child, scope, policy, changes)


def class_diagnostics(
    path: Path, source: bytes, snapshot: Snapshot | None = None, previous: bytes | None = None
) -> Iterator[Diagnostic]:
    module = ast.parse(source, filename=str(path))
    changes = None
    if previous is not None:
        try:
            old_module = ast.parse(previous)
        except SyntaxError:
            pass
        else:
            changes = changed_classes(old_module, module)
    yield from scan_classes(
        module, module_scope(path, module), AnnotationPolicy(snapshot or Snapshot()), changes
    )


def main() -> int:
    return run_policy(
        class_diagnostics,
        description="Check Python class declarations against the CheckStock type policy.",
        changed_option="--changed-classes",
        changed_help="Audit new and changed class headers and fields versus HEAD (Git index by default)",
    )


if __name__ == "__main__":
    raise SystemExit(main())
