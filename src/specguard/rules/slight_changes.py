"""Declared files that changed without a change to their code, and what the scope gate says."""

from dataclasses import dataclass

from specguard.domain.results import RuleResult, RuleStatus

_COSMETIC = (
    "Declared files changed only in comments or spacing. Confirm that this was the whole task."
)


@dataclass(frozen=True)
class SlightChanges:
    """Findings, each a path and what changed in it, by what the change is worth.

    Attributes:
        layout: Files that are as good as untouched.
        cosmetic: Files changed only in ways that are seldom, but can be, the whole task.
    """

    layout: tuple[str, ...] = ()
    cosmetic: tuple[str, ...] = ()


def remarked(verdict: RuleResult, slight: SlightChanges) -> RuleResult:
    """Return verdict with the cosmetic changes named; one that passed becomes a warning."""
    if not slight.cosmetic:
        return verdict
    passed = verdict.status is RuleStatus.PASS
    return RuleResult(
        rule_id=verdict.rule_id,
        status=RuleStatus.WARN if passed else verdict.status,
        message=_COSMETIC if passed else f"{verdict.message} {_COSMETIC}",
        findings=(*slight.cosmetic, *verdict.findings),
    )
