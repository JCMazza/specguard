"""AST detector for the immutability law: dataclasses and Pydantic models are frozen."""

import ast

from tests.law_checks_types import type_name


def _sets_frozen(node: ast.AST) -> bool:
    """Return True for a call that passes the literal `frozen=True`."""
    return isinstance(node, ast.Call) and any(
        k.arg == "frozen" and isinstance(k.value, ast.Constant) and k.value.value is True
        for k in node.keywords
    )


def _is_dataclass(decorator: ast.expr) -> bool:
    """Return True for `@dataclass`, `@dataclasses.dataclass` and their called forms."""
    target = decorator.func if isinstance(decorator, ast.Call) else decorator
    return type_name(target) == "dataclass"


def _freezes_itself(node: ast.ClassDef) -> bool:
    """Return True if the class body assigns `model_config` a call with frozen=True."""
    return any(
        isinstance(stmt, ast.Assign)
        and [type_name(target) for target in stmt.targets] == ["model_config"]
        and _sets_frozen(stmt.value)
        for stmt in node.body
    )


def _stays_mutable(node: ast.ClassDef) -> bool:
    """Return True for a thawed dataclass, or a direct BaseModel subclass left mutable."""
    thawed = any(_is_dataclass(d) and not _sets_frozen(d) for d in node.decorator_list)
    model = any(type_name(base) == "BaseModel" for base in node.bases)
    return thawed or (model and not _freezes_itself(node))


def unfrozen_violations(tree: ast.AST) -> list[str]:
    """Find dataclasses without frozen=True and Pydantic models that are not frozen.

    A model that inherits from a frozen base (domain.base.FrozenModel) needs nothing.
    """
    return [
        f"line {node.lineno}: {node.name} is not frozen"
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef) and _stays_mutable(node)
    ]
