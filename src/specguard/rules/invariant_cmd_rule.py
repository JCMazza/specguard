"""Executes the deterministic command bound to each spec invariant."""

from collections.abc import Sequence

from specguard.domain.models import Invariant
from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.domain.system_ports import CommandRunnerPort
from specguard.rules.invariant_report import MAX_REPORT_CHARS, describe
from specguard.rules.result import clipped, result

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
            # Why it is unapproved decides what to do, and that is for spec-integrity to say.
            message = "Invariant commands not run: the spec is not approved (see spec-integrity)."
            skipped = [f"{inv.id}: `{clipped(inv.command)}` was not run" for inv in invariants]
            return result(self.rule_id, RuleStatus.FAIL, message, skipped)
        if not invariants:
            # A spec with nothing to prove is suspicious but not, by itself, a failure.
            return result(self.rule_id, RuleStatus.WARN, "No invariants declared; nothing proven.")
        return self._run(invariants)

    def _run(self, invariants: Sequence[Invariant]) -> RuleResult:
        """Run every command; describe the failed ones, or all of them when none failed.

        Naming what ran lets a reader check a PASS against the commands in the spec.
        """
        runs = [(inv, self._runner.run(inv.argv, self._timeout_s)) for inv in invariants]
        failed = [run for run in runs if not run[1].ok]
        status, message = RuleStatus.PASS, f"All {len(runs)} invariant(s) hold."
        if failed:
            status, message = RuleStatus.FAIL, f"{len(failed)} invariant(s) failed."
        findings = [describe(*run) for run in failed or runs]
        return result(self.rule_id, status, message, findings, max_chars=MAX_REPORT_CHARS)
