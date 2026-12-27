"""Ensures the locked files are still exactly the ones a human approved."""

from collections.abc import Sequence

from specguard.domain.locked_changes import ChangeKind, locked_changes
from specguard.domain.models import ApprovalRecord, LockedFile, Mode
from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.domain.system_ports import LockedFilesPort
from specguard.rules.locked_standing import unapproved, unchanged
from specguard.rules.result import result

DIFFERS = (
    "Locked tests differ from the approved snapshot. Revert the change, or the user reviews "
    "it and runs `specguard approve` again."
)
UNAPPROVED_DIFFERS = (
    "The spec is not approved, and locked tests differ from its last approved snapshot. "
    "Revert the change, or the user reviews it and runs `specguard approve`."
)
# Under the approved text the patterns are the approved ones, so a path leaves or enters
# the snapshot only when its file does.
_SINCE_APPROVAL = {
    ChangeKind.MODIFIED: "modified",
    ChangeKind.DROPPED: "deleted",
    ChangeKind.ADDED: "added after approval",
}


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
        patterns = ctx.loaded.spec.policy.locked_patterns
        current = self._locked.snapshot(patterns)
        if ctx.approval is None:
            return self._unapproved(ctx.earlier_approval, patterns, current)
        changes = locked_changes(ctx.approval.locked, current)
        if changes:
            named = [f"{_SINCE_APPROVAL[change.kind]}: {change.path}" for change in changes]
            return result(self.rule_id, RuleStatus.FAIL, DIFFERS, named)
        return result(self.rule_id, RuleStatus.PASS, unchanged(patterns, len(current)))

    def _unapproved(
        self, earlier: ApprovalRecord | None, patterns: Sequence[str], current: Sequence[LockedFile]
    ) -> RuleResult:
        """Fail unapproved: name what changed since an earlier approval, or say nothing did."""
        changes = locked_changes(earlier.locked, current) if earlier else ()
        if changes:
            named = [f"{change.kind}: {change.path}" for change in changes]
            return result(self.rule_id, RuleStatus.FAIL, UNAPPROVED_DIFFERS, named)
        message = unapproved(patterns, len(current), compared=earlier is not None)
        return result(self.rule_id, RuleStatus.FAIL, message)
