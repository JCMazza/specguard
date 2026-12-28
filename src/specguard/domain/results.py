"""Verification-side domain models: command outcomes, changed files and rule results."""

from enum import StrEnum

from pydantic import Field

from specguard.domain.base import FrozenModel
from specguard.domain.models import ApprovalRecord, LoadedSpec, LockedFile, Mode


class RuleStatus(StrEnum):
    """Outcome of one verification gate. FAIL fails a report; WARN only that of a strict run."""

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
        hidden_by: What keeps a new file out of git's listing although no .gitignore of
            the project does, such as '.git/info/exclude'; '' for every other change.
        pin: What an approval records of a hidden file, to recognise it by: its path and
            hash, or the outermost folder hidden as a whole around it, with a final '/'.
        unrun_filter: The filter git applies to the file and specguard does not run (see
            repository_filter), which alone may be why it looks changed; '' if none.
    """

    path: str = Field(min_length=1)
    added: int = Field(default=0, ge=0)
    deleted: int = Field(default=0, ge=0)
    untracked: bool = False
    binary: bool = False
    hidden_by: str = ""
    pin: LockedFile | None = None
    unrun_filter: str = ""


class VerificationContext(FrozenModel):
    """Everything a rule may inspect; built once per verification run.

    Attributes:
        loaded: The active spec and its file metadata.
        diff: Files changed since the spec's base ref, sorted by path.
        mode: Workflow phase the verification runs in.
        approval: What a human approved, if it is this exact spec text; otherwise None.
        earlier_approval: What a human last approved for this spec, when that approves
            nothing now: the text was another, or the approval was revoked. None when
            nothing is recorded or the record is `approval`.
        locked_before: The locked files as they were before any check command ran; None
            when no snapshot was taken then.
    """

    loaded: LoadedSpec
    diff: tuple[FileChange, ...]
    mode: Mode
    approval: ApprovalRecord | None
    earlier_approval: ApprovalRecord | None = None
    locked_before: tuple[LockedFile, ...] | None = None

    @property
    def approved(self) -> bool:
        """Return True when a human approved this exact spec text."""
        return self.approval is not None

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
        findings: Specific offending items (paths, lines, commands). A failed command
            brings an excerpt of its output, on indented lines of the same entry.
    """

    rule_id: str
    status: RuleStatus
    message: str
    findings: tuple[str, ...] = ()
