"""Unit tests for the anti-slop rule: what it reports in each kind of declared file."""

import pytest

from specguard.domain.results import RuleStatus
from specguard.rules.anti_slop_rule import AntiSlopRule
from tests.builders import make_ctx, make_spec
from tests.fakes import FakeRepository

CLEAN = "def add(a: int, b: int) -> int:\n    return a + b\n"
PLACEHOLDERS = ', placeholders such as todo!() or panic("not implemented")'


def _slop(files: dict[str, str]) -> AntiSlopRule:
    """Build an AntiSlopRule over in-memory files."""
    return AntiSlopRule(FakeRepository(files=files))


def test_anti_slop_passes_clean_code() -> None:
    """Complete code produces no findings."""
    result = _slop({"src/app.py": CLEAN}).evaluate(make_ctx())
    assert (result.rule_id, result.status) == ("anti-slop", RuleStatus.PASS)
    assert result.message == (
        "No slop detected in 1 declared file(s), the only ones read: "
        "looked for marker words such as TODO, stub bodies in Python."
    )


@pytest.mark.parametrize(
    ("paths", "beyond"),
    [
        (("README.md", "api.pyi"), ""),
        (("a.rs", "b.go"), PLACEHOLDERS),
        (("a.ts", "README.md", "b.py"), f"{PLACEHOLDERS}, stub bodies in Python"),
    ],
)
def test_a_clean_result_names_only_what_these_files_were_searched_for(
    paths: tuple[str, ...], beyond: str
) -> None:
    """A Rust or Go project reads that its placeholders were looked for, and nothing on Python."""
    ctx = make_ctx(make_spec(touches=paths))
    message = _slop(dict.fromkeys(paths, "text = 1\n")).evaluate(ctx).message
    assert message.endswith(f"the only ones read: looked for marker words such as TODO{beyond}.")


def test_anti_slop_flags_python_stub_and_marker_with_path() -> None:
    """Stub bodies and marker comments are both reported, prefixed with the file path."""
    source = "def f() -> None:\n    pass  # TODO later\n"
    result = _slop({"src/app.py": source}).evaluate(make_ctx())
    assert (result.status, result.message) == (
        RuleStatus.FAIL,
        "2 finding(s) in declared files.",
    )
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


def test_anti_slop_reports_unparseable_python() -> None:
    """Syntax errors and NUL bytes become a finding instead of crashing the rule."""
    for source in ("def broken(:\n", "x = 1\0\n"):
        result = _slop({"src/app.py": source}).evaluate(make_ctx())
        assert result.status is RuleStatus.FAIL
        assert result.findings[0].startswith("src/app.py: not parseable by Python ")


def test_anti_slop_treats_stub_files_as_declarations() -> None:
    """.pyi placeholder bodies are expected; markers and syntax errors still fail."""
    ctx = make_ctx(make_spec(touches=("src/app.pyi",)))
    assert _slop({"src/app.pyi": "def f() -> int: ...\n"}).evaluate(ctx).status is RuleStatus.PASS
    flagged = _slop({"src/app.pyi": "def f() -> int: ...  # TODO\n"}).evaluate(ctx)
    assert flagged.findings == ("src/app.pyi: line 1: # TODO",)
    broken = _slop({"src/app.pyi": 'x = """\n'}).evaluate(ctx)
    assert "not parseable by Python" in broken.findings[0]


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
