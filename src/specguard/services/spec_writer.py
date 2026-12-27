"""Turns a draft into a spec file, checking everything that can be checked before writing."""

from specguard.domain.conventions import ASSUMPTION_LOG, is_contract
from specguard.domain.exceptions import SpecValidationError
from specguard.domain.models import AtomicSpec
from specguard.domain.ports import SpecRepositoryPort
from specguard.domain.system_ports import ChangeSetPort
from specguard.services.spec_draft import SpecDraft
from specguard.services.spec_template import render_spec_yaml

# Leftover paths the clean-tree refusal names; any beyond these are only counted, so
# that the error stays one line.
_LEFTOVERS_NAMED = 5


def check_line_budget(line_count: int, label: str, max_lines: int) -> None:
    """Raise if a spec of line_count lines exceeds the atomic line budget.

    Raises:
        SpecValidationError: Names the spec, its size and the limit.
    """
    if line_count > max_lines:
        msg = f"Spec '{label}' is {line_count} lines; the limit is {max_lines}."
        raise SpecValidationError(msg)


def _require_clean_tree(changes: ChangeSetPort) -> None:
    """Raise if any file other than a spec or the assumption log differs from HEAD.

    Every gate reads a spec's work as the difference from its base commit, so whatever
    an earlier task left uncommitted would pass as work done for the new spec.

    Raises:
        SpecValidationError: Names the first leftover paths and says how to clear them.
        CommandExecutionError: The version control cannot list the changes.
    """
    changed = (change.path for change in changes.changes_since("HEAD"))
    leftovers = [path for path in changed if not (is_contract(path) or path == ASSUMPTION_LOG)]
    if leftovers:
        rest = len(leftovers) - _LEFTOVERS_NAMED
        listed = ", ".join(leftovers[:_LEFTOVERS_NAMED]) + (f" and {rest} more" if rest > 0 else "")
        msg = (
            f"Uncommitted changes would be counted as this spec's work: {listed}. "
            "Commit them or run `git stash -u`, then create the spec again."
        )
        raise SpecValidationError(msg)


def pin_draft(changes: ChangeSetPort, draft: SpecDraft, *, allow_dirty: bool) -> AtomicSpec:
    """Validate draft into a spec pinned to the commit its base names, on a clean tree.

    Args:
        changes: Resolves draft.base and lists what differs from HEAD.
        draft: The spec to create.
        allow_dirty: Skip the clean-tree check (see _require_clean_tree).

    Raises:
        CommandExecutionError: draft.base does not resolve to a commit.
        SpecValidationError: Invalid draft, or uncommitted changes.
    """
    # Pin the sha now: if the agent later commits its work, HEAD moves but the
    # recorded base does not, so the gates still see every change.
    spec = draft.to_spec(changes.resolve_commit(draft.base))
    if not allow_dirty:
        _require_clean_tree(changes)
    return spec


def write_spec(repo: SpecRepositoryPort, spec: AtomicSpec, max_lines: int) -> str:
    """Render spec and save it as a new file, unless the text exceeds the line budget.

    Returns:
        The project-relative path of the new spec file.

    Raises:
        SpecValidationError: Over budget, or the spec already exists.
    """
    content = render_spec_yaml(spec, max_lines)
    check_line_budget(len(content.splitlines()), spec.id, max_lines)
    return repo.save_spec(spec.id, content)
