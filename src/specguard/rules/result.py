"""Shared constructor for rule verdicts, so every rule reports the same way and as briefly.

A report is read on a terminal and returned whole to an MCP client, which rejects a tool
result that is too large. One gate with thousands of findings (every file of an
un-ignored build directory) would cost the agent the verdict of all the others.
"""

from collections.abc import Iterable

from specguard.domain.results import RuleResult, RuleStatus

# Findings one gate lists; the rest are counted in a final entry.
MAX_FINDINGS = 50
# Characters of one finding that are kept: room for any path and a line of code.
MAX_FINDING_CHARS = 300


def clipped(finding: str, limit: int = MAX_FINDING_CHARS) -> str:
    """Return finding, cut at limit characters with a note of how much was cut."""
    extra = len(finding) - limit
    if extra <= 0:
        return finding
    return f"{finding[:limit]}... ({extra} more characters)"


def _bounded(findings: Iterable[str], limit: int) -> tuple[str, ...]:
    """Return the first MAX_FINDINGS findings, clipped, then how many more there were."""
    found = tuple(findings)
    listed = tuple(clipped(finding, limit) for finding in found[:MAX_FINDINGS])
    extra = len(found) - MAX_FINDINGS
    return (*listed, f"... and {extra} more") if extra > 0 else listed


def result(
    rule_id: str,
    status: RuleStatus,
    message: str,
    findings: Iterable[str] = (),
    *,
    max_chars: int = MAX_FINDING_CHARS,
) -> RuleResult:
    """Build a RuleResult; findings may be any iterable of strings, and are bounded.

    max_chars is the bound of one finding, for a rule whose findings carry an excerpt.
    """
    listed = _bounded(findings, max_chars)
    return RuleResult(rule_id=rule_id, status=status, message=message, findings=listed)
