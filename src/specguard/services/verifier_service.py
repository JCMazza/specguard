"""Runs every injected verification strategy and aggregates a VerificationReport."""

import logging
from collections.abc import Sequence

from specguard.domain.models import Mode
from specguard.domain.ports import SpecRepositoryPort, VerificationRulePort
from specguard.domain.report import VerificationReport
from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.domain.state_ports import ApprovalStorePort
from specguard.domain.system_ports import ChangeSetPort
from specguard.services.active_spec import approval_of, earlier_approval, load_active_spec
from specguard.services.spec_assumptions import assumptions_of

logger = logging.getLogger(__name__)


class VerifierService:
    """Builds one VerificationContext and evaluates each rule against it, in order."""

    def __init__(
        self,
        repo: SpecRepositoryPort,
        store: ApprovalStorePort,
        changes: ChangeSetPort,
        rules: Sequence[VerificationRulePort],
    ) -> None:
        """Create the service.

        Args:
            repo: Spec files in the project, and its assumption log.
            store: Names the active spec and holds its approval.
            changes: Reports files changed since the spec's base ref, with line counts.
            rules: Strategies to run, in report order.

        Raises:
            ValueError: rules is empty (a verifier that checks nothing always passes).
        """
        if not rules:
            msg = "VerifierService requires at least one verification rule."
            raise ValueError(msg)
        self._repo = repo
        self._store = store
        self._changes = changes
        self._rules = tuple(rules)

    def verify(self, mode: Mode, *, strict: bool = False) -> VerificationReport:
        """Verify the working tree against the active spec; a strict run fails on a warning too.

        Raises:
            SpecGuardError: The spec cannot be loaded or the change set cannot be read.
        """
        loaded = load_active_spec(self._repo, self._store)
        diff = self._changes.changes_since(loaded.spec.base_ref)
        approval = approval_of(self._store, loaded)
        earlier = earlier_approval(self._store, loaded)
        ctx = VerificationContext(
            loaded=loaded, diff=diff, mode=mode, approval=approval, earlier_approval=earlier
        )
        results = tuple(self._evaluate(rule, ctx) for rule in self._rules)
        logged = assumptions_of(self._repo, loaded.spec.id)
        report = VerificationReport(
            spec_id=loaded.spec.id,
            mode=mode,
            results=results,
            assumptions=logged.entries,
            assumption_log_error=logged.log_error,
            strict=strict,
        )
        logger.info("Verified %s in %s mode: passed=%s", report.spec_id, mode, report.passed)
        return report

    def _evaluate(self, rule: VerificationRulePort, ctx: VerificationContext) -> RuleResult:
        """Run one rule, converting any crash into a FAIL result."""
        try:
            result = rule.evaluate(ctx)
        except Exception as exc:
            # Fail closed: a broken gate must never let an implementation through,
            # and one broken gate must not hide the verdicts of the others.
            error = f"{type(exc).__name__}: {exc}"
            logger.error("Rule %s crashed (%s); failing closed", rule.rule_id, error)
            # The scorecard already carries the error; a traceback ahead of it reads as
            # specguard itself crashing.
            logger.debug("Traceback of the crash in rule %s", rule.rule_id, exc_info=True)
            message = f"Rule crashed: {error}"
            return RuleResult(rule_id=rule.rule_id, status=RuleStatus.FAIL, message=message)
        logger.debug("Rule %s -> %s", result.rule_id, result.status)
        return result
