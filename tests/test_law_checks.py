"""Each dependency-law detector catches a violating snippet and accepts a compliant one."""

import ast
from pathlib import Path

import pytest

from tests.law_checks import LAYERS, domain_violations, layer_violations, unplaced_modules

DOMAIN_CASES = [
    ("pathlib", "import pathlib", "import posixpath"),
    ("io", "from io import StringIO", "from enum import Enum"),
    ("open", "open('x')", "len('x')"),
    ("builtins-open", "import builtins\nbuiltins.open('x')", "from typing import Protocol"),
    ("sys", "import sys", "import shlex"),
    ("logging", "import logging", "from abc import abstractmethod"),
    ("database", "import sqlite3", "from datetime import datetime"),
    ("network", "import urllib.request", "from collections.abc import Sequence"),
    ("relative", "from . import os", "from specguard.domain.base import FrozenModel"),
    ("host-case-match", "from fnmatch import fnmatch", "from fnmatch import fnmatchcase"),
    ("host-case-filter", "import fnmatch\nfnmatch.filter(a, b)", "import fnmatch\nfnmatch.x(a)"),
]


@pytest.mark.parametrize(
    ("bad", "good"), [c[1:] for c in DOMAIN_CASES], ids=[c[0] for c in DOMAIN_CASES]
)
def test_domain_detector_catches_bad_and_accepts_good(bad: str, good: str) -> None:
    """The pure-domain detector flags the bad snippet and passes the good one."""
    assert domain_violations(ast.parse(bad)) != []
    assert domain_violations(ast.parse(good)) == []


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
        ("domain", "from specguard import adapters", ["specguard.adapters"]),
        ("rules", "from specguard import domain, services", ["specguard.services"]),
        ("services", "from specguard import __version__", []),
        ("domain", "from specguard.util import run", ["specguard.util"]),
        ("domain", "import specguard.util", ["specguard.util"]),
        ("rules", "import specguard.plugins.shell", ["specguard.plugins.shell"]),
        ("services", "from specguard import util", ["specguard.util"]),
        ("domain", "from specguard import installed_version", ["specguard.installed_version"]),
        ("domain", "from ..infrastructure.git_cli import x", ["..infrastructure.git_cli"]),
        ("domain", "from .. import infrastructure", ["..infrastructure"]),
        ("services", "from . import ranking", [".ranking"]),
        ("services", "from .ranking import top", [".ranking"]),
        ("adapters", "from ..infrastructure import x", []),
    ],
)
def test_layer_direction(layer: str, source: str, violations: list[str]) -> None:
    """A constrained layer imports from specguard only the layers in its row of the table.

    A module that is no layer is refused like a forbidden one, in each form an import
    statement takes; only `__version__` may come from the package root. A relative import
    is refused even inside its own layer, because its target cannot be read from the
    statement alone. Adapters and the package root may import every layer.
    """
    assert layer_violations(layer, ast.parse(source)) == violations


@pytest.mark.parametrize(
    ("source", "violations"),
    [
        ("from specguard.infrastructure.x import y", ["specguard.infrastructure.x"]),
        ("from specguard.rules import paths", ["specguard.rules"]),
        ("from specguard import infrastructure", ["specguard.infrastructure"]),
        ("from ..rules.paths import normalize", ["..rules.paths"]),
        ("from specguard.util import run", ["specguard.util"]),
        ("import specguard.util", ["specguard.util"]),
        ("import specguard.plugins.shell", ["specguard.plugins.shell"]),
        ("from specguard import __version__", []),
        ("from specguard.adapters.wiring import build_services", []),
        ("from specguard.services.spec_draft import SpecDraft", []),
        ("from specguard.domain.models import Mode", []),
    ],
)
def test_entry_adapters_reach_only_adapters_services_and_domain(
    source: str, violations: list[str]
) -> None:
    """Of specguard, the CLI and MCP modules import those three layers and the version only.

    Rules and infrastructure reach them through the composition root.
    """
    assert layer_violations("entry-adapters", ast.parse(source)) == violations


def test_whatever_sits_beside_the_layers_has_to_be_in_the_layer_table(tmp_path: Path) -> None:
    """A module and a directory without an __init__.py count; a layer missing on disk does too."""
    layers = [f"{layer}/__init__.py" for layer in LAYERS - {"rules"}]
    for name in ("__init__.py", "py.typed", "util.py", "plugins/shell.py", *layers):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text("", encoding="utf-8")
    (tmp_path / "__pycache__").mkdir()
    assert unplaced_modules(tmp_path) == ["plugins", "rules", "util"]
