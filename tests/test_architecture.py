"""Executable CLAUDE.md: file/function size, layer boundaries, zero slop, no mocks."""

import ast
from pathlib import Path

import pytest

from specguard.rules.slop_detectors import python_comment_markers, python_stubs

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "specguard"
PY_FILES = sorted([*SRC.rglob("*.py"), *(ROOT / "tests").rglob("*.py")])
SRC_FILES = sorted(SRC.rglob("*.py"))
MAX_FILE_LINES = 120
MAX_FUNCTION_LINES = 25
MAX_RULE_LINES = 80
DOMAIN_BANNED = {"typer", "fastmcp", "subprocess", "rich", "os"}


def _rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _imported_roots(tree: ast.Module) -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    return roots


@pytest.mark.parametrize("path", PY_FILES, ids=_rel)
def test_no_god_files(path: Path) -> None:
    assert len(path.read_text(encoding="utf-8").splitlines()) <= MAX_FILE_LINES


@pytest.mark.parametrize("path", sorted((SRC / "rules").glob("*_rule.py")), ids=_rel)
def test_rule_files_stay_small(path: Path) -> None:
    assert len(path.read_text(encoding="utf-8").splitlines()) < MAX_RULE_LINES


@pytest.mark.parametrize("path", PY_FILES, ids=_rel)
def test_functions_stay_short(path: Path) -> None:
    funcs = (
        n for n in ast.walk(_tree(path)) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)
    )
    long = [f.name for f in funcs if (f.end_lineno or f.lineno) - f.lineno + 1 > MAX_FUNCTION_LINES]
    assert long == []


@pytest.mark.parametrize("path", sorted((SRC / "domain").glob("*.py")), ids=_rel)
def test_domain_has_no_framework_or_os_imports(path: Path) -> None:
    assert _imported_roots(_tree(path)) & DOMAIN_BANNED == set()


@pytest.mark.parametrize("name", ["cli.py", "mcp_server.py"])
def test_entry_adapters_stay_thin(name: str) -> None:
    roots = _imported_roots(_tree(SRC / "adapters" / name))
    assert roots & {"re", "yaml", "tomllib", "json", "subprocess", "ast"} == set()
    assert "specguard" in roots


@pytest.mark.parametrize("path", SRC_FILES, ids=_rel)
def test_zero_slop_in_implementation(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    assert python_stubs(source) + python_comment_markers(source) == []


@pytest.mark.parametrize("path", SRC_FILES, ids=_rel)
def test_no_any(path: Path) -> None:
    names = {n.id for n in ast.walk(_tree(path)) if isinstance(n, ast.Name)}
    assert "Any" not in names


@pytest.mark.parametrize("path", sorted((ROOT / "tests").rglob("*.py")), ids=_rel)
def test_tests_use_fakes_not_mocks(path: Path) -> None:
    assert not {"mock", "unittest"} & _imported_roots(_tree(path))
