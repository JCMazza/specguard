"""Runs the check commands, then every gate that judges files, into one VerificationReport."""

import logging

from specguard.domain.models import ApprovalRecord, LoadedSpec, LockedFile, Mode
from specguard.domain.ports import SpecRepositoryPort, VerificationRulePort
from specguard.domain.report import VerificationReport
from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.domain.state_ports import ApprovalStorePort
from specguard.domain.system_ports import ChangeSetPort
from specguard.services.active_spec import approval_of, load_active_spec
from specguard.services.gate_set import GateSet
from specguard.services.hidden_files import since_approval
from specguard.services.spec_assumptions import assumptions_of

logger = logging.getLogger(__name__)


class VerifierService:
    """Lets the check commands run first and judges the project as they leave it."""

    def __init__(
        self,
        repo: SpecRepositoryPort,
        store: ApprovalStorePort,
        changes: ChangeSetPort,
        gates: GateSet,
    ) -> None:
        """Create the service.

        Args:
            repo: Spec files in the project, and its assumption log.
            store: Names the active spec and holds its approval.
            changes: Reports files changed since the spec's base ref, with line counts.
            gates: The strategies to run, by when they look at the project.

        Raises:
            ValueError: No gate judges the files (such a verifier passes any of them).
        """
        if not gates.judges:
            msg = "VerifierService requires at least one verification rule."
            raise ValueError(msg)
        self._repo = repo
        self._store = store
        self._changes = changes
        self._gates = gates

    def verify(self, mode: Mode, *, strict: bool = False) -> VerificationReport:
        """Verify the working tree against the active spec; a strict run fails on a warning too.

        Raises:
            SpecGuardError: The spec cannot be loaded or the change set cannot be read.
        """
        loaded = load_active_spec(self._repo, self._store)
        results = self._results(loaded, mode)
        logged = assumptions_of(self._repo, loaded.spec.id)
        report = VerificationReport(
            spec_id=loaded.spec.id,
            mode=mode,
            results=results,
            assumptions=logged.entries,
            assumption_log_error=logged.log_error,
            strict=strict,
        )
        logger.info("Verified %s in %s mode: passed=%s", report.spec_id, mode, report.passed)
        return report

    def _results(self, loaded: LoadedSpec, mode: Mode) -> tuple[RuleResult, ...]:
        """Run the check commands, then judge everything, the spec included, as it is after them.

        The locked files are hashed first of all, and the approval is read only once: code
        under check could rewrite both. The spec has to be the approved one at both reads.
        When the first was not, it is the one judged, whatever the file says by now.
        """
        locked = self._gates.locked.snapshot(loaded.spec.policy.locked_patterns)
        record = self._store.approval(loaded.path)
        ran = self._evaluate(self._gates.commands, self._context(loaded, mode, record, locked))
        judged = self._repo.load_spec(loaded.path) if approval_of(record, loaded) else loaded
        after = self._context(judged, mode, record, locked)
        return (*(self._evaluate(rule, after) for rule in self._gates.judges), ran)

    def _context(
        self,
        loaded: LoadedSpec,
        mode: Mode,
        record: ApprovalRecord | None,
        locked: tuple[LockedFile, ...],
    ) -> VerificationContext:
        """Describe the project as it is now, for loaded and what the store holds for its path."""
        approval = approval_of(record, loaded)
        listed = self._changes.changes_since(loaded.spec.base_ref)
        return VerificationContext(
            loaded=loaded,
            diff=since_approval(listed, record, loaded),
            mode=mode,
            approval=approval,
            earlier_approval=None if approval else record,
            locked_before=locked,
        )

    def _evaluate(self, rule: VerificationRulePort, ctx: VerificationContext) -> RuleResult:
        """Run one rule, converting any crash into a FAIL result."""
        try:
            result = rule.evaluate(ctx)
        except Exception as exc:
            # Fail closed: a broken gate must never let an implementation through,
            # and one broken gate must not hide the verdicts of the others.
            error = f"{type(exc).__name__}: {exc}"
            logger.error("Rule %s crashed (%s); failing closed", rule.rule_id, error)
            # The scorecard already carries the error; a traceback ahead of it reads as
            # specguard itself crashing.
            logger.debug("Traceback of the crash in rule %s", rule.rule_id, exc_info=True)
            message = f"Rule crashed: {error}"
            return RuleResult(rule_id=rule.rule_id, status=RuleStatus.FAIL, message=message)
        logger.debug("Rule %s -> %s", result.rule_id, result.status)
        return result
