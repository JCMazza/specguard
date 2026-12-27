"""Executes the deterministic command bound to each spec invariant."""

from collections.abc import Sequence

from specguard.domain.models import Invariant
from specguard.domain.results import CommandResult, RuleResult, RuleStatus, VerificationContext
from specguard.domain.system_ports import CommandRunnerPort
from specguard.rules.result import result

DEFAULT_TIMEOUT_S = 300.0


def _describe_failure(invariant: Invariant, result: CommandResult) -> str:
    """Summarise a failed invariant, including the last line of its output."""
    if result.timed_out:
        return f"{invariant.id}: timed out ({invariant.command})"
    tail = (result.stderr or result.stdout).strip().splitlines()[-1:]
    detail = f" - {tail[0]}" if tail else ""
    return f"{invariant.id}: exit {result.exit_code} ({invariant.command}){detail}"


class InvariantCommandRule:
    """Fails if any invariant command exits non-zero or times out."""

    def __init__(self, runner: CommandRunnerPort, timeout_s: float = DEFAULT_TIMEOUT_S) -> None:
        """Create the rule.

        Args:
            runner: Executes invariant commands.
            timeout_s: Per-command timeout in seconds.
        """
        self._runner = runner
        self._timeout_s = timeout_s

    @property
    def rule_id(self) -> str:
        """Identifier shown in reports."""
        return "invariants"

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Run every invariant command in declaration order, if a human approved them."""
        invariants = ctx.loaded.spec.invariants
        if invariants and not ctx.approved:
            # Commands written by an agent must never run until a human has seen them.
            message = (
                "Invariant commands not run: spec is not approved. "
                "Ask the user to run `specguard approve`."
            )
            return result(self.rule_id, RuleStatus.FAIL, message, [i.command for i in invariants])
        if not invariants:
            # A spec with nothing to prove is suspicious but not, by itself, a failure.
            return result(self.rule_id, RuleStatus.WARN, "No invariants declared; nothing proven.")
        failures = self._failures(invariants)
        if failures:
            message = f"{len(failures)} invariant(s) failed."
            return result(self.rule_id, RuleStatus.FAIL, message, failures)
        return result(self.rule_id, RuleStatus.PASS, f"All {len(invariants)} invariant(s) hold.")

    def _failures(self, invariants: Sequence[Invariant]) -> list[str]:
        """Run each invariant command and describe the ones that did not succeed."""
        return [
            _describe_failure(inv, outcome)
            for inv in invariants
            if not (outcome := self._runner.run(inv.argv, self._timeout_s)).ok
        ]
