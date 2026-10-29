"""Verification-side domain models: command outcomes, rule results and reports."""

from enum import StrEnum

from pydantic import computed_field

from specguard.domain.models import FrozenModel, LoadedSpec, Mode


class RuleStatus(StrEnum):
    """Outcome of one verification gate. Only FAIL makes a report fail."""

    PASS = "pass"  # noqa: S105 - status label, not a credential
    WARN = "warn"
    FAIL = "fail"


class CommandResult(FrozenModel):
    """Captured outcome of running an external command.

    Attributes:
        exit_code: Process exit status (124 on timeout, 127 if it could not start).
        stdout: Captured standard output.
        stderr: Captured standard error.
        timed_out: True when the command was killed for exceeding its timeout.
    """

    exit_code: int
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        """Return True only for a zero exit that did not time out."""
        return self.exit_code == 0 and not self.timed_out


class VerificationContext(FrozenModel):
    """Everything a rule may inspect; built once per verification run.

    Attributes:
        loaded: The active spec and its file metadata.
        changed_files: Project-relative paths changed since the spec's base ref.
        mode: Workflow phase the verification runs in.
    """

    loaded: LoadedSpec
    changed_files: tuple[str, ...]
    mode: Mode


class RuleResult(FrozenModel):
    """Verdict of a single rule.

    Attributes:
        rule_id: Identifier of the rule that produced this result.
        status: PASS, WARN or FAIL.
        message: One-line human summary.
        findings: Specific offending items (paths, lines, commands).
    """

    rule_id: str
    status: RuleStatus
    message: str
    findings: tuple[str, ...] = ()


class VerificationReport(FrozenModel):
    """Aggregated scorecard for one verification run.

    Attributes:
        spec_id: Spec that was verified.
        mode: Workflow phase the run used.
        results: One result per rule, in rule order.
    """

    spec_id: str
    mode: Mode
    results: tuple[RuleResult, ...]

    @computed_field
    @property
    def passed(self) -> bool:
        """Return True when no rule failed; warnings do not block."""
        return all(r.status is not RuleStatus.FAIL for r in self.results)
