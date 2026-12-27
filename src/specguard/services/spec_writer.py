"""Turns a draft into a spec file, checking everything that can be checked before writing."""

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.ports import SpecRepositoryPort
from specguard.domain.system_ports import ChangeSetPort
from specguard.services.spec_draft import SpecDraft
from specguard.services.spec_template import render_spec_yaml


def check_line_budget(line_count: int, label: str, max_lines: int) -> None:
    """Raise if a spec of line_count lines exceeds the atomic line budget.

    Raises:
        SpecValidationError: Names the spec, its size and the limit.
    """
    if line_count > max_lines:
        msg = f"Spec '{label}' is {line_count} lines; the limit is {max_lines}."
        raise SpecValidationError(msg)


def write_spec(
    repo: SpecRepositoryPort, changes: ChangeSetPort, draft: SpecDraft, max_lines: int
) -> str:
    """Validate draft, pin its base commit, and save the rendered spec file.

    Nothing is written unless the draft is valid, its base resolves and the rendered
    text fits the budget, so a rejected draft leaves no file behind.

    Returns:
        The project-relative path of the new spec file.

    Raises:
        SpecValidationError: Invalid draft, over budget, or the spec already exists.
        CommandExecutionError: draft.base does not resolve to a commit.
    """
    spec = draft.to_spec()
    # Pin the sha now: if the agent later commits its work, HEAD moves but the
    # recorded base does not, so the gates still see every change.
    spec = spec.model_copy(update={"base_ref": changes.resolve_commit(draft.base)})
    content = render_spec_yaml(spec, max_lines)
    check_line_budget(len(content.splitlines()), spec.id, max_lines)
    return repo.save_spec(spec.id, content)
