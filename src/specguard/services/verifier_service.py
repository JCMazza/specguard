"""Runs every injected verification strategy and aggregates a VerificationReport."""

import logging
from collections.abc import Sequence

from specguard.domain.models import (
    Mode,
    RuleResult,
    RuleStatus,
    VerificationContext,
    VerificationReport,
)
from specguard.domain.ports import ChangeSetPort, SpecRepositoryPort, VerificationRulePort

logger = logging.getLogger(__name__)


class VerifierService:
    """Builds one VerificationContext and evaluates each rule against it, in order."""

    def __init__(
        self,
        repo: SpecRepositoryPort,
        changes: ChangeSetPort,
        rules: Sequence[VerificationRulePort],
    ) -> None:
        if not rules:
            msg = "VerifierService requires at least one verification rule."
            raise ValueError(msg)
        self._repo = repo
        self._changes = changes
        self._rules = tuple(rules)

    def verify(self, mode: Mode) -> VerificationReport:
        loaded = self._repo.load_active()
        changed = self._changes.changed_files(loaded.spec.base_ref)
        ctx = VerificationContext(loaded=loaded, changed_files=changed, mode=mode)
        results = tuple(self._evaluate(rule, ctx) for rule in self._rules)
        report = VerificationReport(spec_id=loaded.spec.id, mode=mode, results=results)
        logger.info("Verified %s in %s mode: passed=%s", report.spec_id, mode, report.passed)
        return report

    def _evaluate(self, rule: VerificationRulePort, ctx: VerificationContext) -> RuleResult:
        try:
            result = rule.evaluate(ctx)
        except Exception as exc:
            logger.exception("Rule %s crashed; failing closed", rule.rule_id)
            return RuleResult(
                rule_id=rule.rule_id,
                status=RuleStatus.FAIL,
                message=f"Rule crashed: {type(exc).__name__}: {exc}",
            )
        logger.debug("Rule %s -> %s", result.rule_id, result.status)
        return result
