"""What the touched-files gate can hold against a change: one message per kind of problem.

Every problem is reported with its own files, so that no kind hides another, and each file
carries its reason, because one list holds them all.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from specguard.domain.repository_filter import FILTER_NOT_RUN, filter_finding
from specguard.domain.results import FileChange, RuleResult, RuleStatus
from specguard.domain.runner_config import steers_checks
from specguard.rules.result import result
from specguard.rules.slight_changes import SlightChanges

OWN_FILE = (
    "The spec declares its own file, which changes with every edit and proves nothing. "
    "Remove it from touches."
)
UNTOUCHED = "Declared files were not modified."
STEERS_CHECKS = (
    "Undeclared files changed that decide what the check command runs, and can switch tests "
    "off. Revert them, or ask the user to add them to touches."
)
# Closes the message when git hides one of the files, which reverting may not be right for.
HIDDEN = " A hidden file of the user's own stops counting with their next `specguard approve`."
COSMETIC = (
    "Declared files changed only in comments or spacing. Confirm that this was the whole task."
)
# What any other change outside `touches` costs, keyed by policy.strict_scope.
_OUTSIDE: dict[bool, tuple[RuleStatus, str]] = {
    False: (RuleStatus.WARN, "Files changed outside spec scope."),
    True: (
        RuleStatus.FAIL,
        "Files changed outside spec scope, which strict_scope forbids. Revert them, or ask "
        "the user to add them to touches.",
    ),
}


@dataclass(frozen=True)
class Concern:
    """One kind of problem.

    Attributes:
        status: What it costs when it has findings.
        message: What is wrong, and what to do about it.
        findings: The files it applies to, each with its reason; empty when there are none.
    """

    status: RuleStatus
    message: str
    findings: Sequence[str]


def declared_concerns(
    own: Sequence[str], untouched: Sequence[str], slight: SlightChanges
) -> tuple[Concern, ...]:
    """Return what can be wrong with the files the spec declares."""
    named = [f"{path} (the spec's own file)" for path in own]
    return (
        Concern(RuleStatus.FAIL, OWN_FILE, named),
        Concern(RuleStatus.FAIL, UNTOUCHED, sorted([*untouched, *slight.layout])),
        Concern(RuleStatus.WARN, COSMETIC, slight.cosmetic),
    )


def _outside(change: FileChange, reason: str) -> str:
    """Name an undeclared change with its reason and with what hides it from git, if anything."""
    hidden = f", hidden by {change.hidden_by}" if change.hidden_by else ""
    return f"{change.path} ({reason}{hidden})"


def undeclared_concerns(
    undeclared: Sequence[FileChange], *, strict_scope: bool
) -> tuple[Concern, ...]:
    """Return what can be wrong with changes to files the spec does not declare."""
    steering = [c for c in undeclared if steers_checks(c.path)]
    others = [c for c in undeclared if not steers_checks(c.path)]
    remark = HIDDEN if any(change.hidden_by for change in undeclared) else ""
    status, outside = _OUTSIDE[strict_scope]
    return (
        Concern(
            RuleStatus.FAIL,
            STEERS_CHECKS + remark,
            [_outside(c, "undeclared, read by the check command") for c in steering],
        ),
        Concern(
            status,
            outside if steering else outside + remark,
            [_outside(c, "outside the declared scope") for c in others],
        ),
    )


def unknown_concern(changes: Sequence[FileChange]) -> Concern:
    """Return the problem of files that a filter specguard does not run leaves unknown."""
    unknown = [filter_finding(c.path, c.unrun_filter) for c in changes if c.unrun_filter]
    return Concern(RuleStatus.FAIL, FILTER_NOT_RUN, unknown)


def combined(rule_id: str, concerns: Sequence[Concern], passed: str) -> RuleResult:
    """Return the verdict of all concerns: the failing ones first, or a PASS that says passed."""
    raised = [concern for concern in concerns if concern.findings]
    raised.sort(key=lambda concern: concern.status is not RuleStatus.FAIL)
    if not raised:
        return result(rule_id, RuleStatus.PASS, passed)
    message = " ".join(concern.message for concern in raised)
    findings = [finding for concern in raised for finding in concern.findings]
    return result(rule_id, raised[0].status, message, findings)
