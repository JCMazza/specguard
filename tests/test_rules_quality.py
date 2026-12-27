"""Unit tests for the anti-slop rule: markers, stubs and unreadable files."""

from specguard.domain.results import RuleStatus
from specguard.rules.anti_slop_rule import AntiSlopRule
from tests.builders import make_ctx, make_spec
from tests.fakes import FakeRepository

CLEAN = "def add(a: int, b: int) -> int:\n    return a + b\n"


def _slop(files: dict[str, str]) -> AntiSlopRule:
    """Build an AntiSlopRule over in-memory files."""
    return AntiSlopRule(FakeRepository(files=files))


def test_anti_slop_passes_clean_code() -> None:
    """Complete code produces no findings."""
    result = _slop({"src/app.py": CLEAN}).evaluate(make_ctx())
    assert result.status is RuleStatus.PASS
    assert result.rule_id == "anti-slop"


def test_anti_slop_flags_python_stub_and_marker_with_path() -> None:
    """Stub bodies and marker comments are both reported, prefixed with the file path."""
    source = "def f() -> None:\n    pass  # TODO later\n"
    result = _slop({"src/app.py": source}).evaluate(make_ctx())
    assert result.status is RuleStatus.FAIL
    assert result.findings == (
        "src/app.py: line 1: stub body in f()",
        "src/app.py: line 2: # TODO later",
    )


def test_anti_slop_scans_non_python_text() -> None:
    """Non-Python files get a line scan; dotted directories don't confuse suffix detection."""
    ctx = make_ctx(make_spec(touches=("web/app.ts", "pkg.v2/Makefile")))
    files = {"web/app.ts": "// FIXME: wire up\n", "pkg.v2/Makefile": "all:\n\t# XXX\n"}
    result = _slop(files).evaluate(ctx)
    assert result.findings == (
        "web/app.ts: line 1: // FIXME: wire up",
        "pkg.v2/Makefile: line 2: # XXX",
    )


def test_anti_slop_uses_markdown_rules_for_docs() -> None:
    """README-style docs may quote markers in code spans; prose markers still fail."""
    ctx = make_ctx(make_spec(touches=("README.md", "docs/guide.markdown")))
    files = {"README.md": "Catches `TODO` markers.\n", "docs/guide.markdown": "FIXME: finish\n"}
    assert _slop(files).evaluate(ctx).findings == ("docs/guide.markdown: line 1: FIXME: finish",)


def test_anti_slop_fails_closed_on_unreadable_declared_files() -> None:
    """A declared file that cannot be read cannot be verified, so it is a finding, not a pass."""
    result = _slop({}).evaluate(make_ctx())
    assert result.status is RuleStatus.FAIL
    assert result.findings == (
        "src/app.py: cannot be read (deleted, binary, not UTF-8 or outside the project)",
    )


def test_anti_slop_reports_unparseable_python() -> None:
    """Syntax errors become a finding instead of crashing the rule."""
    result = _slop({"src/app.py": "def broken(:\n"}).evaluate(make_ctx())
    assert result.status is RuleStatus.FAIL
    assert "unparseable Python" in result.findings[0]


def test_anti_slop_reports_null_bytes_as_unparseable() -> None:
    """Source containing NUL bytes is reported, not raised."""
    result = _slop({"src/app.py": "x = 1\0\n"}).evaluate(make_ctx())
    assert "unparseable Python" in result.findings[0]


def test_anti_slop_treats_stub_files_as_declarations() -> None:
    """.pyi placeholder bodies are expected; markers and syntax errors still fail."""
    ctx = make_ctx(make_spec(touches=("src/app.pyi",)))
    assert _slop({"src/app.pyi": "def f() -> int: ...\n"}).evaluate(ctx).status is RuleStatus.PASS
    flagged = _slop({"src/app.pyi": "def f() -> int: ...  # TODO\n"}).evaluate(ctx)
    assert flagged.findings == ("src/app.pyi: line 1: # TODO",)
    broken = _slop({"src/app.pyi": 'x = """\n'}).evaluate(ctx)
    assert "unparseable Python" in broken.findings[0]


def test_anti_slop_reads_python_docstrings_for_markers() -> None:
    """A marker written in a docstring fails the gate; .pyi declarations are read the same way."""
    ctx = make_ctx(make_spec(touches=("src/app.py", "src/app.pyi")))
    source = 'def charge() -> bool:\n    """TODO: call the gateway."""\n    return True\n'
    result = _slop({"src/app.py": source, "src/app.pyi": source}).evaluate(ctx)
    assert result.findings == (
        "src/app.py: line 2: TODO: call the gateway.",
        "src/app.pyi: line 2: TODO: call the gateway.",
    )


def test_anti_slop_flags_placeholder_idioms_outside_python() -> None:
    """Rust macros and a Go panic that only say 'not done' fail a declared file."""
    ctx = make_ctx(make_spec(touches=("src/line.rs", "pkg/store.go")))
    files = {
        "src/line.rs": "fn strip(line: &str) -> String {\n    todo!()\n}\nfn main() {\n"
        '    unimplemented!("not yet")\n}\n',
        "pkg/store.go": 'func Save() error {\n\tpanic("not implemented")\n}\n',
    }
    assert _slop(files).evaluate(ctx).findings == (
        "src/line.rs: line 2: todo!()",
        'src/line.rs: line 5: unimplemented!("not yet")',
        'pkg/store.go: line 2: panic("not implemented")',
    )
