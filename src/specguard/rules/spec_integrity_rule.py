"""Ensures the contract being verified is the exact text a human approved."""

from specguard.domain.models import Mode
from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.rules.result import result

UNAPPROVED = (
    "Spec is not approved: it was proposed by an agent or edited since approval. "
    "The user reviews it, then runs `specguard approve`."
)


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
        return result(self.rule_id, status, UNAPPROVED, [ctx.loaded.path])
