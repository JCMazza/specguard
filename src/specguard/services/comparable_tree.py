"""What the clean-tree check of `init` leaves out, and what it cannot judge."""

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.repository_filter import FILTER_NOT_RUN, filter_finding
from specguard.domain.results import FileChange
from specguard.domain.system_ports import ChangeSetPort

# Files the refusal names: one is enough to find the filter, a few show what it covers.
_NAMED = 3


def uncommitted(changes: ChangeSetPort) -> list[FileChange]:
    """Return what differs from HEAD, without the new files that git itself does not list.

    A developer's private notes in .git/info/exclude are not work left behind.

    Raises:
        SpecValidationError: A filter was not run, so changed files cannot be told from
            unchanged ones. `check` would fail for the same reason.
        CommandExecutionError: The version control cannot list the changes.
    """
    found = [change for change in changes.changes_since("HEAD") if not change.hidden_by]
    unknown = [filter_finding(c.path, c.unrun_filter) for c in found if c.unrun_filter]
    if unknown:
        raise SpecValidationError(f"{', '.join(unknown[:_NAMED])}: {FILTER_NOT_RUN}")
    return found
