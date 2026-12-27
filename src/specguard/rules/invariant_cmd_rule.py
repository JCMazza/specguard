"""Executes the deterministic command bound to each spec invariant."""

from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.domain.system_ports import CommandRunnerPort
from specguard.rules.invariant_report import describe
from specguard.rules.result import result

DEFAULT_TIMEOUT_S = 300.0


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
            message = "Invariant commands not run: spec is not approved (`specguard approve`)."
            return result(self.rule_id, RuleStatus.FAIL, message, [i.command for i in invariants])
        if not invariants:
            # A spec with nothing to prove is suspicious but not, by itself, a failure.
            return result(self.rule_id, RuleStatus.WARN, "No invariants declared; nothing proven.")
        runs = [(inv, self._runner.run(inv.argv, self._timeout_s)) for inv in invariants]
        failures = [describe(inv, outcome) for inv, outcome in runs if not outcome.ok]
        if failures:
            message = f"{len(failures)} invariant(s) failed."
            return result(self.rule_id, RuleStatus.FAIL, message, failures)
        # Naming what ran lets a reader check a PASS against the commands in the spec.
        message = f"All {len(invariants)} invariant(s) hold."
        return result(self.rule_id, RuleStatus.PASS, message, [describe(*run) for run in runs])
