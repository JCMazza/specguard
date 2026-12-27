"""Ensures the locked files are still exactly the ones a human approved."""

from specguard.domain.locked_changes import ChangeKind, LockedChange, locked_changes
from specguard.domain.models import ApprovalRecord, Mode
from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.domain.system_ports import LockedFilesPort
from specguard.rules.result import result

NO_SNAPSHOT = (
    "No approved snapshot of locked tests: the spec is not approved. "
    "The user runs `specguard approve`."
)
DIFFERS = (
    "Locked tests differ from the approved snapshot. If the change is intended, the user "
    "runs `specguard approve` again."
)
UNAPPROVED_DIFFERS = (
    "The spec is not approved, and locked tests differ from its last approved snapshot. "
    "The user reviews them, then runs `specguard approve`."
)
NOTHING_LOCKED = "No file matches locked_patterns; nothing is locked."
# Under the approved text the patterns are the approved ones, so a path leaves or enters
# the snapshot only when its file does.
_SINCE_APPROVAL = {
    ChangeKind.MODIFIED: "modified",
    ChangeKind.DROPPED: "deleted",
    ChangeKind.ADDED: "added after approval",
}


def _unchanged(count: int) -> str:
    """Say how many files are locked, plainly when none is: a PASS must not imply a lock."""
    return f"{count} locked file(s) match the approved snapshot." if count else NOTHING_LOCKED


class LockedTestRule:
    """Fails in implementation mode when the locked files differ from the approved snapshot.

    The comparison is by content, not by git diff, so it does not depend on the base
    commit, on what was committed since, or on index flags that hide an edit.
    """

    def __init__(self, locked: LockedFilesPort) -> None:
        """Create the rule.

        Args:
            locked: Takes the snapshot of the files the spec locks, as they are now.
        """
        self._locked = locked

    @property
    def rule_id(self) -> str:
        """Identifier shown in reports."""
        return "locked-tests"

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Compare the locked files with the approval, unless humans are still authoring them."""
        if ctx.mode is not Mode.IMPLEMENTATION:
            return result(self.rule_id, RuleStatus.PASS, "Authoring mode: locked tests editable.")
        if ctx.approval is None:
            return self._unapproved(ctx)
        changes = self._changes(ctx, ctx.approval)
        if changes:
            named = [f"{_SINCE_APPROVAL[change.kind]}: {change.path}" for change in changes]
            return result(self.rule_id, RuleStatus.FAIL, DIFFERS, named)
        return result(self.rule_id, RuleStatus.PASS, _unchanged(len(ctx.approval.locked)))

    def _unapproved(self, ctx: VerificationContext) -> RuleResult:
        """Fail unapproved, still naming what changed since an approval of an earlier text."""
        earlier = ctx.earlier_approval
        changes = [f"{c.kind}: {c.path}" for c in self._changes(ctx, earlier)] if earlier else []
        message = UNAPPROVED_DIFFERS if changes else NO_SNAPSHOT
        return result(self.rule_id, RuleStatus.FAIL, message, changes)

    def _changes(self, ctx: VerificationContext, since: ApprovalRecord) -> tuple[LockedChange, ...]:
        """Compare what an approval pinned with the files the spec locks as they are now."""
        current = self._locked.snapshot(ctx.loaded.spec.policy.locked_patterns)
        return locked_changes(since.locked, current)
