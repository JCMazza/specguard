"""Unit tests for quality rules: anti-slop scanning and invariant commands."""

from specguard.domain.models import CommandResult, Invariant, RuleStatus
from specguard.rules.anti_slop_rule import AntiSlopRule
from specguard.rules.invariant_cmd_rule import InvariantCommandRule
from tests.fakes import FakeCommandRunner, FakeRepository, make_ctx, make_spec

CLEAN = "def add(a: int, b: int) -> int:\n    return a + b\n"


def _slop(files: dict[str, str]) -> AntiSlopRule:
    return AntiSlopRule(FakeRepository(files=files))


def test_anti_slop_passes_clean_code() -> None:
    result = _slop({"src/app.py": CLEAN}).evaluate(make_ctx())
    assert result.status is RuleStatus.PASS
    assert result.rule_id == "anti-slop"


def test_anti_slop_flags_python_stub_and_marker_with_path() -> None:
    source = "def f() -> None:\n    pass  # TODO later\n"
    result = _slop({"src/app.py": source}).evaluate(make_ctx())
    assert result.status is RuleStatus.FAIL
    assert result.findings == (
        "src/app.py: line 1: stub body in f()",
        "src/app.py: line 2: # TODO later",
    )


def test_anti_slop_scans_non_python_text() -> None:
    ctx = make_ctx(make_spec(touches=("web/app.ts", "pkg.v2/Makefile")))
    files = {"web/app.ts": "// FIXME: wire up\n", "pkg.v2/Makefile": "all:\n\t# XXX\n"}
    result = _slop(files).evaluate(ctx)
    assert result.findings == (
        "web/app.ts: line 1: // FIXME: wire up",
        "pkg.v2/Makefile: line 2: # XXX",
    )


def test_anti_slop_skips_missing_files() -> None:
    assert _slop({}).evaluate(make_ctx()).status is RuleStatus.PASS


def test_anti_slop_reports_unparseable_python() -> None:
    result = _slop({"src/app.py": "def broken(:\n"}).evaluate(make_ctx())
    assert result.status is RuleStatus.FAIL
    assert "unparseable Python" in result.findings[0]


def test_anti_slop_reports_null_bytes_as_unparseable() -> None:
    result = _slop({"src/app.py": "x = 1\0\n"}).evaluate(make_ctx())
    assert "unparseable Python" in result.findings[0]


def test_anti_slop_scans_stub_files() -> None:
    ctx = make_ctx(make_spec(touches=("src/app.pyi",)))
    assert _slop({"src/app.pyi": "def f() -> int: ...\n"}).evaluate(ctx).status is RuleStatus.FAIL


def _inv(inv_id: str, command: str) -> Invariant:
    return Invariant(id=inv_id, description="d", command=command)


def test_invariants_warn_when_none_declared() -> None:
    result = InvariantCommandRule(FakeCommandRunner()).evaluate(make_ctx())
    assert result.status is RuleStatus.WARN
    assert result.rule_id == "invariants"


def test_invariants_pass_and_forward_argv_and_timeout() -> None:
    runner = FakeCommandRunner()
    spec = make_spec(invariants=(_inv("unit", "pytest -q"), _inv("lint", "ruff check .")))
    result = InvariantCommandRule(runner, timeout_s=7).evaluate(make_ctx(spec))
    assert result.status is RuleStatus.PASS
    assert runner.calls == [(("pytest", "-q"), 7), (("ruff", "check", "."), 7)]


def test_invariants_describe_each_failure_kind() -> None:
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
