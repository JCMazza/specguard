"""Executable CLAUDE.md: every law, applied to every file (detectors live in law_checks*)."""

import ast
from pathlib import Path

import pytest

from specguard.rules.slop_detectors import python_comment_markers, python_stubs
from tests.law_checks import any_usages, domain_violations, imported_modules, layer_violations
from tests.law_checks_style import (
    dict_return_violations,
    elif_chain_violations,
    patch_violations,
    placeholder_violations,
)

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "specguard"
SRC_FILES = sorted(SRC.rglob("*.py"))
TEST_FILES = sorted((ROOT / "tests").rglob("*.py"))
PY_FILES = SRC_FILES + TEST_FILES
DOCUMENTED = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def _rel(path: Path) -> str:
    """Return a readable test id for a file."""
    return path.relative_to(ROOT).as_posix()


def _tree(path: Path) -> ast.Module:
    """Parse a file into an AST."""
    return ast.parse(path.read_text(encoding="utf-8"))


def _layer(path: Path) -> str:
    """Return the specguard layer (first package under src/specguard) of a source file."""
    parts = path.relative_to(SRC).parts
    return parts[0] if len(parts) > 1 else "top"


@pytest.mark.parametrize("path", PY_FILES, ids=_rel)
def test_size_laws(path: Path) -> None:
    """Law 1: files have at most 120 lines and functions at most 25 (docstrings included)."""
    tree = _tree(path)
    funcs = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]
    long = [f.name for f in funcs if (f.end_lineno or f.lineno) - f.lineno + 1 > 25]
    assert len(path.read_text(encoding="utf-8").splitlines()) <= 120
    assert long == []


@pytest.mark.parametrize("path", sorted((SRC / "rules").glob("*_rule.py")), ids=_rel)
def test_rule_files_stay_small(path: Path) -> None:
    """Each Strategy rule stays under 80 lines."""
    assert len(path.read_text(encoding="utf-8").splitlines()) < 80


@pytest.mark.parametrize("path", SRC_FILES, ids=_rel)
def test_dependency_laws(path: Path) -> None:
    """Law 2: imports follow the layer direction, and the domain stays pure (no I/O)."""
    tree = _tree(path)
    assert layer_violations(_layer(path), tree) == []
    assert (domain_violations(tree) if _layer(path) == "domain" else []) == []


@pytest.mark.parametrize("name", ["cli.py", "mcp_server.py"])
def test_entry_adapters_stay_thin(name: str) -> None:
    """Law 2: entry adapters do no parsing or regex work and delegate to specguard code."""
    roots = {m.split(".")[0] for m in imported_modules(_tree(SRC / "adapters" / name))}
    assert roots & {"re", "yaml", "tomllib", "json", "subprocess", "ast"} == set()
    assert "specguard" in roots


@pytest.mark.parametrize("path", SRC_FILES, ids=_rel)
def test_code_shape_laws(path: Path) -> None:
    """Laws 3-4: no Any, no pass/..., no dict returns, no long if/elif chains, no TODOs."""
    tree, source = _tree(path), path.read_text(encoding="utf-8")
    assert any_usages(tree) == []
    assert placeholder_violations(tree) == []
    assert dict_return_violations(tree) == []
    assert elif_chain_violations(tree) == []
    assert python_stubs(source) + python_comment_markers(source) == []


@pytest.mark.parametrize("path", PY_FILES, ids=_rel)
def test_every_module_class_and_function_is_documented(path: Path) -> None:
    """Every module, class, function and method carries a docstring summary."""
    tree = _tree(path)
    nodes = [n for n in ast.walk(tree) if isinstance(n, DOCUMENTED)]
    assert ast.get_docstring(tree)
    assert [n.name for n in nodes if not ast.get_docstring(n)] == []


@pytest.mark.parametrize("path", TEST_FILES, ids=_rel)
def test_tests_use_fakes_not_mocks_or_patching(path: Path) -> None:
    """Law 3: tests rely on in-memory fakes: no unittest.mock and no runtime patching."""
    tree = _tree(path)
    assert not {"mock", "unittest"} & {m.split(".")[0] for m in imported_modules(tree)}
    assert patch_violations(tree) == []
