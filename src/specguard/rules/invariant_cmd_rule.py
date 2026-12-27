"""Executes the deterministic command bound to each spec invariant."""

from collections.abc import Sequence

from specguard.domain.models import Invariant
from specguard.domain.results import CommandResult, RuleResult, RuleStatus, VerificationContext
from specguard.domain.system_ports import CommandRunnerPort
from specguard.rules.output_excerpt import excerpt
from specguard.rules.result import clipped, result

DEFAULT_TIMEOUT_S = 300.0
# Room for the invariant's id, a clipped command and a full excerpt of its output.
MAX_FAILURE_CHARS = 3_000


def _describe_failure(invariant: Invariant, outcome: CommandResult) -> str:
    """Say how an invariant failed, with an excerpt of its output indented below."""
    how = "timed out" if outcome.timed_out else f"exit {outcome.exit_code}"
    heading = f"{invariant.id}: {how} ({clipped(invariant.command)})"
    return "\n    ".join([heading, *excerpt(outcome)])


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
            skipped = [f"not run: {invariant.command}" for invariant in invariants]
            return result(self.rule_id, RuleStatus.FAIL, message, skipped)
        if not invariants:
            # A spec with nothing to prove is suspicious but not, by itself, a failure.
            return result(self.rule_id, RuleStatus.WARN, "No invariants declared; nothing proven.")
        failures = self._failures(invariants)
        if failures:
            message = f"{len(failures)} invariant(s) failed."
            return result(
                self.rule_id, RuleStatus.FAIL, message, failures, max_chars=MAX_FAILURE_CHARS
            )
        return result(self.rule_id, RuleStatus.PASS, f"All {len(invariants)} invariant(s) hold.")

    def _failures(self, invariants: Sequence[Invariant]) -> list[str]:
        """Run each invariant command and describe the ones that did not succeed."""
        return [
            _describe_failure(inv, outcome)
            for inv in invariants
            if not (outcome := self._runner.run(inv.argv, self._timeout_s)).ok
        ]
