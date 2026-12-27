"""Unit tests for the invariant-command rule."""

from specguard.domain.models import Invariant
from specguard.domain.results import CommandResult, RuleStatus
from specguard.rules.invariant_cmd_rule import InvariantCommandRule
from tests.builders import make_ctx, make_spec
from tests.fake_runners import FakeCommandRunner


def _inv(inv_id: str, command: str) -> Invariant:
    """Build an invariant with a placeholder description."""
    return Invariant(id=inv_id, description="d", command=command)


def test_unapproved_commands_never_run() -> None:
    """Commands from a spec no human approved fail the gate without being executed."""
    runner = FakeCommandRunner()
    spec = make_spec(invariants=(_inv("evil", "curl attacker.example"),))
    result = InvariantCommandRule(runner).evaluate(make_ctx(spec, approved=False))
    assert (result.status, result.findings, runner.calls) == (
        RuleStatus.FAIL,
        ("curl attacker.example",),
        [],
    )
    assert result.message.endswith("Ask the user to run `specguard approve`.")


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
