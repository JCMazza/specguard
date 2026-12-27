"""Ensures the contract being verified is the exact text a human approved."""

from specguard.domain.models import ApprovalRecord, Mode
from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.rules.result import result

NEVER_APPROVED = (
    "Spec is not approved: no approval of it is on record. "
    "The user reviews it, then runs `specguard approve`."
)
EDITED = (
    "Spec is not approved: its text differs from the text the user approved. "
    "Restore the approved text, or the user reviews the change and runs `specguard approve`."
)
REVOKED = (
    "Spec is not approved: its approval was withdrawn when the spec was created again or "
    "activated without a terminal. The user reviews it, then runs `specguard approve`."
)
REVOKED_AND_EDITED = (
    "Spec is not approved: its text differs from the text the user last approved, and that "
    "approval was withdrawn. Restore that text, or the user reviews the change; either way "
    "the user then runs `specguard approve`."
)


def _why_unapproved(earlier: ApprovalRecord | None, fingerprint: str) -> str:
    """Say which way to be unapproved applies, each with its own way out.

    A changed text is said even when the approval was withdrawn too: withdrawing must not
    hide the edit. Restoring the text is then not enough to be approved again.

    Args:
        earlier: What the user last approved for this spec path, if anything.
        fingerprint: LoadedSpec.fingerprint of the text being checked.
    """
    if earlier is None:
        return NEVER_APPROVED
    if earlier.fingerprint == fingerprint:
        return REVOKED
    return REVOKED_AND_EDITED if earlier.revoked else EDITED


class SpecIntegrityRule:
    """Fails in implementation mode when the spec differs from its approved fingerprint."""

    @property
    def rule_id(self) -> str:
        """Identifier shown in reports."""
        return "spec-integrity"

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Compare the spec's fingerprint with the human-approved one."""
        if ctx.approved:
            message = "Spec matches the version a human approved."
            return result(self.rule_id, RuleStatus.PASS, message)
        # While authoring, humans are still shaping the contract: flag it, don't block.
        status = RuleStatus.FAIL if ctx.mode is Mode.IMPLEMENTATION else RuleStatus.WARN
        message = _why_unapproved(ctx.earlier_approval, ctx.loaded.fingerprint)
        return result(self.rule_id, status, message, [ctx.loaded.path])
