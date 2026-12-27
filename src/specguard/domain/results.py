"""Verification-side domain models: command outcomes, rule results and reports."""

from enum import StrEnum

from pydantic import Field, computed_field

from specguard.domain.base import FrozenModel
from specguard.domain.models import LoadedSpec, Mode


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


class FileChange(FrozenModel):
    """One file changed since the base ref, with its line counts.

    Attributes:
        path: Posix-style project-relative path. An untracked directory that is itself
            a git repository is a single path ending in '/'; its files are not listed.
        added: Lines added (0 for binary files and untracked files).
        deleted: Lines deleted (0 for binary files and untracked files).
        untracked: True for new files git does not track yet; their size must be
            measured from disk because git reports no line counts for them.
        binary: True for a tracked file git gave no line counts for: binary content, or
            text under a `-diff` or `binary` attribute. Also measured from disk.
    """

    path: str = Field(min_length=1)
    added: int = Field(default=0, ge=0)
    deleted: int = Field(default=0, ge=0)
    untracked: bool = False
    binary: bool = False


class VerificationContext(FrozenModel):
    """Everything a rule may inspect; built once per verification run.

    Attributes:
        loaded: The active spec and its file metadata.
        diff: Files changed since the spec's base ref, sorted by path.
        mode: Workflow phase the verification runs in.
        approved: True when a human approved this exact spec text.
    """

    loaded: LoadedSpec
    diff: tuple[FileChange, ...]
    mode: Mode
    approved: bool

    @property
    def changed_files(self) -> tuple[str, ...]:
        """Return the changed paths, in diff order."""
        return tuple(change.path for change in self.diff)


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
