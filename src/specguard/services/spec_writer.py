"""Turns a draft into a spec file, checking everything that can be checked before writing."""

from dataclasses import dataclass

from specguard.domain.conventions import (
    ASSUMPTION_LOG,
    MAX_SPEC_CHARS,
    MAX_SPEC_LINES,
    is_filed_contract,
)
from specguard.domain.exceptions import DirtyTreeError, SpecValidationError
from specguard.domain.models import AtomicSpec
from specguard.domain.ports import SpecRepositoryPort
from specguard.domain.system_ports import ChangeSetPort
from specguard.services.comparable_tree import uncommitted
from specguard.services.spec_draft import SpecDraft
from specguard.services.spec_template import render_spec_yaml

# Leftover paths the clean-tree refusal names; any beyond these are only counted, so
# that the error stays one line.
_LEFTOVERS_NAMED = 5


@dataclass(frozen=True)
class SizeBudget:
    """How large a spec file may be, so that the contract stays short enough to review.

    Attributes:
        max_lines: Largest allowed number of lines.
        max_chars: Largest allowed number of characters, so that long lines count too.
    """

    max_lines: int = MAX_SPEC_LINES
    max_chars: int = MAX_SPEC_CHARS

    def check(self, lines: int, chars: int, label: str) -> None:
        """Raise if a spec text of that size is over the budget in lines or in characters.

        Raises:
            SpecValidationError: Names the spec, both counts and both limits.
        """
        if lines > self.max_lines or chars > self.max_chars:
            msg = (
                f"Spec '{label}' is {lines} lines and {chars} characters; the limit is "
                f"{self.max_lines} lines and {self.max_chars} characters. Split it."
            )
            raise SpecValidationError(msg)


def _require_clean_tree(changes: ChangeSetPort) -> None:
    """Raise if any file other than a filed spec or the assumption log differs from HEAD.

    Every gate reads a spec's work as the difference from its base commit, so whatever
    an earlier task left uncommitted would pass as work done for the new spec. What is
    let through here is what the gates leave out for a spec that lies in SPEC_DIR.

    Raises:
        DirtyTreeError: Names the first leftover paths and says how to clear them.
        SpecValidationError: Changes cannot be told from what a filter does.
        CommandExecutionError: The version control cannot list the changes.
    """
    changed = (change.path for change in uncommitted(changes))
    leftovers = [
        path for path in changed if not (is_filed_contract(path) or path == ASSUMPTION_LOG)
    ]
    if leftovers:
        rest = len(leftovers) - _LEFTOVERS_NAMED
        listed = ", ".join(leftovers[:_LEFTOVERS_NAMED]) + (f" and {rest} more" if rest > 0 else "")
        msg = (
            f"Uncommitted changes would be counted as this spec's work: {listed}. "
            "Commit them or run `git stash -u`, then create the spec again."
        )
        raise DirtyTreeError(msg)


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


def write_spec(repo: SpecRepositoryPort, spec: AtomicSpec, budget: SizeBudget) -> str:
    """Render spec and save it as a new file, unless the text exceeds the size budget.

    Returns:
        The project-relative path of the new spec file.

    Raises:
        SpecValidationError: Over budget, or the spec already exists.
    """
    content = render_spec_yaml(spec, budget.max_lines)
    # Checked before writing, so a bloated spec never lands on disk.
    budget.check(len(content.splitlines()), len(content), spec.id)
    return repo.save_spec(spec.id, content)
