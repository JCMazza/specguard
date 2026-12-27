"""Where a spec's base commit stands in the repository, for the person who reviews the spec."""

from dataclasses import dataclass

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.system_ports import ChangeSetPort


@dataclass(frozen=True)
class BaseStanding:
    """What is known of a base commit.

    Attributes:
        is_head: Whether it is known to be the commit checked out now.
        problem: Why it cannot be found, in the words `check` will stop with; None when it is.
    """

    is_head: bool
    problem: str | None = None


def base_standing(changes: ChangeSetPort, base_ref: str) -> BaseStanding:
    """Look base_ref up without failing: a review must be printable whatever its base is."""
    try:
        base = changes.resolve_commit(base_ref)
    except CommandExecutionError as exc:
        return BaseStanding(is_head=False, problem=str(exc))
    try:
        return BaseStanding(is_head=base == changes.resolve_commit("HEAD"))
    except CommandExecutionError:
        # A branch without commits yet has no HEAD to compare with; the base is still there.
        return BaseStanding(is_head=False)
