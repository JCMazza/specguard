"""AST detector for the immutability law: dataclasses and Pydantic models are frozen.

`frozen` is read where a class statement normally sets it: the dataclass decorator, the
class keywords and a plain `model_config = ...` assignment in the body. Any value there
but the literal True fails the law, and so does importing `dataclass` or a Pydantic
base under another name, which would hide the class from this detector.

Nothing else is followed: a config set without `model_config` occurring as a variable
(an import alias in the class body, `locals()`), a decorator or base renamed by
assignment, and whatever is done to the class after its statement go unseen.
"""

import ast

from tests.law_checks_frozen_settings import config_values, keyword_values
from tests.law_checks_types import type_name

# Pydantic's own bases are mutable, so a model deriving from one has to freeze itself.
MUTABLE_BASES = {"BaseModel", "RootModel"}


def _named(node: ast.expr) -> str:
    """Return the name a decorator or base goes by, without its call or `[T]`."""
    bare = node.func if isinstance(node, ast.Call) else node
    return type_name(bare.value if isinstance(bare, ast.Subscript) else bare)


def _decorators(node: ast.ClassDef) -> list[list[ast.expr]]:
    """Return what each dataclass decorator of the class passes as `frozen`."""
    found = [d for d in node.decorator_list if _named(d) == "dataclass"]
    return [keyword_values(d.keywords) if isinstance(d, ast.Call) else [] for d in found]


def _model(node: ast.ClassDef) -> list[ast.expr]:
    """Return what the class keywords and the body's `model_config` set `frozen` to."""
    return [*keyword_values(node.keywords), *config_values(node.body)]


def _unset(node: ast.ClassDef) -> bool:
    """Return True if the class has to set `frozen` and does not.

    A dataclass decorator has to, and so has a class deriving directly from a mutable
    base; a class deriving from a frozen model (domain.base.FrozenModel) inherits it.
    """
    root = any(_named(base) in MUTABLE_BASES for base in node.bases)
    return [] in _decorators(node) or (root and not _model(node))


def _not_true(node: ast.ClassDef) -> list[ast.expr]:
    """Return the values the class gives `frozen` that are not the literal True."""
    values = [*(v for passed in _decorators(node) for v in passed), *_model(node)]
    return [v for v in values if not (isinstance(v, ast.Constant) and v.value is True)]


def _renamed(tree: ast.AST) -> list[str]:
    """Find a name this detector goes by imported as another, which it does not follow."""
    imports = [node for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    return [
        f"line {node.lineno}: import {alias.name} under its own name, not as {alias.asname}"
        for node in imports
        for alias in node.names
        if alias.name in {"dataclass", *MUTABLE_BASES} and alias.asname not in {None, alias.name}
    ]


def unfrozen_violations(tree: ast.AST) -> list[str]:
    """Find classes that are mutable data, or whose immutability cannot be read.

    A dataclass and a direct subclass of a mutable base must set `frozen`. Where a class
    sets it (decorator, class keyword, a `model_config` assignment) the value must be
    the literal True, in a subclass of a frozen model as well, and a class body that
    uses the name `model_config` in any other way is refused as unreadable.
    """
    classes = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
    unset = [f"line {c.lineno}: {c.name} does not set frozen=True" for c in classes if _unset(c)]
    wrong = [
        f"line {v.lineno}: {c.name} takes frozen from {ast.unparse(v)!r}, not the literal True"
        for c in classes
        for v in _not_true(c)
    ]
    return [*unset, *wrong, *_renamed(tree)]
