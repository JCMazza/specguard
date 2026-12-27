"""Ensures the locked files are still exactly the ones a human approved."""

from collections.abc import Sequence

from specguard.domain.models import LockedFile, Mode
from specguard.domain.ports import LockedFilesPort
from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.rules.result import result

NO_SNAPSHOT = (
    "No approved snapshot of locked tests: the spec is not approved. "
    "The user runs `specguard approve`."
)
DIFFERS = (
    "Locked tests differ from the approved snapshot. If the change is intended, the user "
    "runs `specguard approve` again."
)
NOTHING_LOCKED = "No file matches locked_patterns; nothing is locked."


def _differences(approved: Sequence[LockedFile], current: Sequence[LockedFile]) -> list[str]:
    """Name each file that is not as it was approved, sorted by path."""
    before = {file.path: file.sha256 for file in approved}
    after = {file.path: file.sha256 for file in current}
    kept = before.keys() & after.keys()
    changed = (
        *((path, "deleted") for path in before.keys() - after.keys()),
        *((path, "added after approval") for path in after.keys() - before.keys()),
        *((path, "modified") for path in kept if before[path] != after[path]),
    )
    return [f"{change}: {path}" for path, change in sorted(changed)]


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
            return result(self.rule_id, RuleStatus.FAIL, NO_SNAPSHOT)
        approved = ctx.approval.locked
        current = self._locked.snapshot(ctx.loaded.spec.policy.locked_patterns)
        changes = _differences(approved, current)
        if changes:
            return result(self.rule_id, RuleStatus.FAIL, DIFFERS, changes)
        return result(self.rule_id, RuleStatus.PASS, _unchanged(len(approved)))
