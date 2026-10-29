"""Each law detector catches a violating snippet and accepts a compliant one."""

import ast
from collections.abc import Callable

import pytest

from tests.law_checks import any_usages, domain_violations, layer_violations
from tests.law_checks_style import (
    dict_return_violations,
    elif_chain_violations,
    patch_violations,
    placeholder_violations,
)

Detector = Callable[[ast.AST], list[str]]
ELIF4 = "if a:\n    x = 1\nelif b:\n    x = 2\nelif c:\n    x = 3\nelif d:\n    x = 4\n"
ELIF2 = "if a:\n    x = 1\nelif b:\n    x = 2\nelif c:\n    x = 3\nelse:\n    x = 0\n"

CASES: list[tuple[str, Detector, str, str]] = [
    ("any-name", any_usages, "x: Any = 1", "x: object = 1"),
    ("any-attribute", any_usages, "import typing\nx: typing.Any = 1", "x: int = 1"),
    ("any-alias", any_usages, "from typing import Any as A\nx: A = 1", "from typing import cast"),
    (
        "any-string",
        any_usages,
        "def f(x: 'list[Any]') -> None:\n    x = 1",
        "def f(x: 'int') -> None:\n    x = 1",
    ),
    (
        "any-in-annotated",
        any_usages,
        "x: Annotated['Any', Opt(help='h')] = 1",
        "x: Annotated[int, Opt(help='Any old text!')] = 1",
    ),
    ("any-union", any_usages, "x: 'int' | 'Any' = 1", "x: Literal['Any', 'not a type'] = 1"),
    ("domain-pathlib", domain_violations, "import pathlib", "import posixpath"),
    ("domain-io", domain_violations, "from io import StringIO", "from enum import Enum"),
    ("domain-open", domain_violations, "open('x')", "len('x')"),
    ("pass", placeholder_violations, "for _ in x:\n    pass", "for _ in x:\n    y = 1"),
    ("ellipsis", placeholder_violations, "def f():\n    ...", "def f():\n    'Doc.'"),
    (
        "dict-return",
        dict_return_violations,
        "def f() -> dict[str, int]:\n    return {}",
        "def f() -> tuple[int, ...]:\n    return ()",
    ),
    (
        "dict-attr-return",
        dict_return_violations,
        "def f() -> typing.Dict:\n    return {}",
        "def f() -> int:\n    return 1",
    ),
    ("elif-chain", elif_chain_violations, ELIF4, ELIF2),
    (
        "patching",
        patch_violations,
        "monkeypatch.setattr(m, 'run', f)",
        "monkeypatch.setenv('A', 'b')",
    ),
]


@pytest.mark.parametrize(("bad", "good"), [(c[2], c[3]) for c in CASES], ids=[c[0] for c in CASES])
def test_detector_catches_bad_and_accepts_good(bad: str, good: str) -> None:
    """The detector registered for each law flags the bad snippet and passes the good one."""
    detector = next(c[1] for c in CASES if c[2] == bad)
    assert detector(ast.parse(bad)) != []
    assert detector(ast.parse(good)) == []


@pytest.mark.parametrize(
    ("layer", "source", "violations"),
    [
        ("domain", "from specguard.services.x import y", ["specguard.services.x"]),
        ("rules", "from specguard.infrastructure.x import y", ["specguard.infrastructure.x"]),
        ("services", "import specguard.adapters.cli", ["specguard.adapters.cli"]),
        ("services", "from specguard.domain.models import x", []),
        ("adapters", "from specguard.infrastructure.x import y", []),
        ("top", "from specguard.adapters import x", []),
        ("rules", "import specguard", []),
    ],
)
def test_layer_direction(layer: str, source: str, violations: list[str]) -> None:
    """Inner layers may not depend on outer ones; adapters and the package root may."""
    assert layer_violations(layer, ast.parse(source)) == violations
