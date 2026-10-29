"""Unit tests for quality rules: anti-slop scanning and invariant commands."""

from specguard.domain.models import Invariant
from specguard.domain.results import CommandResult, RuleStatus
from specguard.rules.anti_slop_rule import AntiSlopRule
from specguard.rules.invariant_cmd_rule import InvariantCommandRule
from tests.builders import make_ctx, make_spec
from tests.fake_runners import FakeCommandRunner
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


def test_anti_slop_skips_missing_files() -> None:
    """Missing files are left to TouchedFilesRule instead of being double-reported."""
    assert _slop({}).evaluate(make_ctx()).status is RuleStatus.PASS


def test_anti_slop_reports_unparseable_python() -> None:
    """Syntax errors become a finding instead of crashing the rule."""
    result = _slop({"src/app.py": "def broken(:\n"}).evaluate(make_ctx())
    assert result.status is RuleStatus.FAIL
    assert "unparseable Python" in result.findings[0]


def test_anti_slop_reports_null_bytes_as_unparseable() -> None:
    """Source containing NUL bytes is reported, not raised."""
    result = _slop({"src/app.py": "x = 1\0\n"}).evaluate(make_ctx())
    assert "unparseable Python" in result.findings[0]


def test_anti_slop_scans_stub_files() -> None:
    """.pyi files use the Python detectors too."""
    ctx = make_ctx(make_spec(touches=("src/app.pyi",)))
    assert _slop({"src/app.pyi": "def f() -> int: ...\n"}).evaluate(ctx).status is RuleStatus.FAIL


def _inv(inv_id: str, command: str) -> Invariant:
    """Build an invariant with a placeholder description."""
    return Invariant(id=inv_id, description="d", command=command)


def test_invariants_warn_when_none_declared() -> None:
    """A spec that proves nothing warns."""
    result = InvariantCommandRule(FakeCommandRunner()).evaluate(make_ctx())
    assert result.status is RuleStatus.WARN
    assert result.rule_id == "invariants"


def test_invariants_pass_and_forward_argv_and_timeout() -> None:
    """Each invariant runs once, in order, with its argv and the configured timeout."""
    runner = FakeCommandRunner()
    spec = make_spec(invariants=(_inv("unit", "pytest -q"), _inv("lint", "ruff check .")))
    result = InvariantCommandRule(runner, timeout_s=7).evaluate(make_ctx(spec))
    assert result.status is RuleStatus.PASS
    assert runner.calls == [(("pytest", "-q"), 7), (("ruff", "check", "."), 7)]


def test_invariants_describe_each_failure_kind() -> None:
    """Failures cite the stderr tail, else stdout, else nothing, and timeouts explicitly."""
    runner = FakeCommandRunner(
        {
            ("a",): CommandResult(exit_code=1, stderr="first\nlast err\n"),
            ("b",): CommandResult(exit_code=2, stdout="out only"),
            ("c",): CommandResult(exit_code=3),
            ("d",): CommandResult(exit_code=124, timed_out=True),
        }
    )
    invariants = tuple(_inv(n, n) for n in ("a", "b", "c", "d", "ok"))
    result = InvariantCommandRule(runner).evaluate(make_ctx(make_spec(invariants=invariants)))
    assert result.status is RuleStatus.FAIL
    assert result.findings == (
        "a: exit 1 (a) - last err",
        "b: exit 2 (b) - out only",
        "c: exit 3 (c)",
        "d: timed out (d)",
    )
