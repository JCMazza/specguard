"""Shared constructor for rule verdicts, so every rule reports the same way."""

from collections.abc import Iterable

from specguard.domain.results import RuleResult, RuleStatus


def result(
    rule_id: str, status: RuleStatus, message: str, findings: Iterable[str] = ()
) -> RuleResult:
    """Build a RuleResult; findings may be any iterable of strings."""
    return RuleResult(rule_id=rule_id, status=status, message=message, findings=tuple(findings))
