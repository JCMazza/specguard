"""Each code-shape detector catches a violating snippet and accepts a compliant one."""

import ast
from collections.abc import Callable

import pytest

from tests.law_checks_style import (
    elif_chain_violations,
    patch_violations,
    placeholder_violations,
)

Detector = Callable[[ast.AST], list[str]]
ELIF4 = "if a:\n    x = 1\nelif b:\n    x = 2\nelif c:\n    x = 3\nelif d:\n    x = 4\n"
ELIF2 = "if a:\n    x = 1\nelif b:\n    x = 2\nelif c:\n    x = 3\nelse:\n    x = 0\n"

CASES: list[tuple[str, Detector, str, str]] = [
    ("pass", placeholder_violations, "for _ in x:\n    pass", "for _ in x:\n    y = 1"),
    ("ellipsis", placeholder_violations, "def f():\n    ...", "def f():\n    'Doc.'"),
    ("elif-chain", elif_chain_violations, ELIF4, ELIF2),
    (
        "monkeypatch",
        patch_violations,
        "monkeypatch.setattr(m, 'run', f)",
        "monkeypatch.setenv('A', 'b')",
    ),
    ("setattr", patch_violations, "setattr(mod, name, fake)", "getattr(mod, name)"),
    ("delattr", patch_violations, "delattr(mod, name)", "hasattr(mod, name)"),
    (
        "module-attribute",
        patch_violations,
        "from pkg import mod\nmod.run = fake",
        "from pkg import make\nobj = make()\nobj.run = fake",
    ),
    (
        "module-item",
        patch_violations,
        "import os\nos.environ['A'] = 'b'",
        "import os\nenv = dict(os.environ)\nenv['A'] = 'b'",
    ),
    ("module-delete", patch_violations, "import pkg.mod\ndel pkg.mod.run", "import pkg\ndel x"),
    ("module-augmented", patch_violations, "import m as n\nn.calls += 1", "import m\nm = 1"),
]


@pytest.mark.parametrize(
    ("detector", "bad", "good"), [c[1:] for c in CASES], ids=[c[0] for c in CASES]
)
def test_detector_catches_bad_and_accepts_good(detector: Detector, bad: str, good: str) -> None:
    """The detector registered for each law flags the bad snippet and passes the good one."""
    assert detector(ast.parse(bad)) != []
    assert detector(ast.parse(good)) == []
