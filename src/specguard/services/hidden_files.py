"""Files hidden from git that were there when the user approved, which are not the task's work."""

from collections.abc import Sequence
from dataclasses import dataclass

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.models import ApprovalRecord, LoadedSpec, LockedFile
from specguard.domain.results import FileChange
from specguard.domain.runner_config import steers_checks
from specguard.domain.system_ports import ChangeSetPort


@dataclass(frozen=True)
class HiddenFile:
    """A file, or a folder with all it holds, that git does not list and specguard does.

    Attributes:
        pin: What an approval records of it (see FileChange).
        hidden_by: What hides it from git.
        steers_checks: Whether it is a file that decides what the check command runs.
    """

    pin: LockedFile
    hidden_by: str
    steers_checks: bool


def hidden_files(changes: ChangeSetPort, base_ref: str) -> tuple[HiddenFile, ...]:
    """Return what is hidden from git now, one entry per file or folder, sorted by path.

    When the changes cannot be listed nothing is known to be hidden: `check` stops at the
    same problem, and after that is solved it reports each hidden file as a change.
    """
    try:
        listed = changes.changes_since(base_ref)
    except CommandExecutionError:
        return ()
    found = {
        change.pin.path: HiddenFile(change.pin, change.hidden_by, steers_checks(change.pin.path))
        for change in listed
        if change.pin is not None
    }
    return tuple(found[path] for path in sorted(found))


def _is_known(change: FileChange, record: ApprovalRecord, declared: Sequence[str]) -> bool:
    """Return True for a hidden file that is as it was when the user approved.

    What a hidden folder holds is not compared: a package installed into node_modules/ is no
    work either. A file in one that the spec declares is work, whenever it was written.
    """
    if change.pin is None or change.pin not in record.hidden:
        return False
    return change.pin.path == change.path or change.path not in declared


def since_approval(
    listed: Sequence[FileChange], record: ApprovalRecord | None, loaded: LoadedSpec
) -> tuple[FileChange, ...]:
    """Return listed without the hidden files that the user knew of when approving.

    Args:
        listed: Every change since the spec's base commit.
        record: What the user last approved for the spec, whichever text it was: a spec
            that is not approved fails for that, not for files the user has seen.
        loaded: The spec under check.
    """
    if record is None:
        return tuple(listed)
    declared = loaded.spec.touches
    return tuple(change for change in listed if not _is_known(change, record, declared))
