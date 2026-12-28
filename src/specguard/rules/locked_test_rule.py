"""Ensures the locked files are still exactly the ones a human approved."""

from specguard.domain.locked_changes import ChangeKind
from specguard.domain.models import Mode
from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.domain.system_ports import LockedFilesPort
from specguard.rules.locked_standing import unapproved, unchanged
from specguard.rules.locked_timing import locked_differences
from specguard.rules.result import result

DIFFERS = (
    "Locked tests differ from the approved snapshot. Revert the change, or the user reviews "
    "it and runs `specguard approve` again."
)
CHANGED_BY_THE_RUN = (
    "The check command changed locked tests while it ran. Remove the code that does it, then "
    "restore the files."
)
UNAPPROVED_DIFFERS = (
    "The spec is not approved, and locked tests differ from its last approved snapshot. "
    "Revert the change, or the user reviews it and runs `specguard approve`."
)
# Under the approved text the patterns are the approved ones, so a path leaves or enters
# the snapshot only when its file does. Under another text the kinds are worded as they are.
_SINCE_APPROVAL = {
    ChangeKind.MODIFIED: "modified",
    ChangeKind.DROPPED: "deleted",
    ChangeKind.ADDED: "added after approval",
}
_WORDS = {True: _SINCE_APPROVAL, False: {kind: kind.value for kind in ChangeKind}}


class LockedTestRule:
    """Fails in implementation mode when the locked files differ from the approved snapshot.

    They are compared twice: as they were before the check commands ran, and as those left
    them. The comparison is by content, not by git diff, so it does not depend on the base
    commit, on what was committed since, or on index flags that hide an edit. A file that
    was written during the run fails too, even when its content is back.
    """

    def __init__(self, locked: LockedFilesPort) -> None:
        """Create the rule; locked takes the snapshot of the files the spec locks, as they are."""
        self._locked = locked

    @property
    def rule_id(self) -> str:
        """Identifier shown in reports."""
        return "locked-tests"

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Compare the locked files with the approval, unless humans are still authoring them."""
        if ctx.mode is not Mode.IMPLEMENTATION:
            return result(self.rule_id, RuleStatus.PASS, "Authoring mode: locked tests editable.")
        patterns = ctx.loaded.spec.policy.locked_patterns
        current = self._locked.snapshot(patterns)
        before = current if ctx.locked_before is None else ctx.locked_before
        record = ctx.approval or ctx.earlier_approval
        found = locked_differences(record, before, current, _WORDS[ctx.approved])
        if found.findings:
            since = CHANGED_BY_THE_RUN if found.by_the_run else DIFFERS
            message = since if ctx.approved else UNAPPROVED_DIFFERS
            return result(self.rule_id, RuleStatus.FAIL, message, found.findings)
        if ctx.approved or not current:
            # With nothing locked there is nothing to approve here either: one cause, an
            # unapproved spec, does not fail a gate that has no part in it.
            return result(self.rule_id, RuleStatus.PASS, unchanged(patterns, len(current)))
        message = unapproved(len(current), compared=record is not None)
        return result(self.rule_id, RuleStatus.FAIL, message)
