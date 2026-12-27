"""A person's mistakes: each ends in exit code 2 and one line that says what to do next."""

from collections.abc import Callable
from dataclasses import dataclass

import pytest

from tests.e2e.programs import git, specguard
from tests.e2e.sample_project import BASELINE, INIT, committed, proposed, snapshot, write
from tests.e2e.sandbox import Sandbox

USAGE_ERROR = 2


@dataclass(frozen=True)
class Mistake:
    """One command run where it cannot work.

    Attributes:
        name: The row's test id.
        arrange: Brings the sandbox to the state the person is in.
        command: What the person then runs.
        guidance: Words of the remedy the error line must give.
    """

    name: str
    arrange: Callable[[Sandbox], object]
    command: tuple[str, ...]
    guidance: str


def _uncommitted_edit(sandbox: Sandbox) -> None:
    """Commit the calculator, then leave an edit to it uncommitted."""
    write(committed(sandbox), {"calc.py": "VERSION = 2\n"})


MISTAKES = (
    Mistake("not-a-git-repository", lambda box: write(box, BASELINE), INIT, "git repository"),
    Mistake("no-commit-yet", lambda box: git(box, "init", "-q"), INIT, "initial commit"),
    Mistake("dirty-tree-at-init", _uncommitted_edit, INIT, "git stash"),
    Mistake("approve-without-a-terminal", proposed, ("approve", "--yes"), "terminal"),
    Mistake("check-with-no-active-spec", committed, ("check",), "specguard init"),
)


@pytest.mark.parametrize("mistake", MISTAKES, ids=lambda row: row.name)
def test_a_mistake_gets_one_line_of_guidance_and_changes_nothing(
    mistake: Mistake, sandbox: Sandbox
) -> None:
    """Exit code 2, a single `error:` line naming the remedy, and no file written anywhere."""
    mistake.arrange(sandbox)
    before = snapshot(sandbox.root)
    ran = specguard(sandbox, *mistake.command)
    assert ran.code == USAGE_ERROR
    assert [line.startswith("error: ") for line in ran.err.splitlines()] == [True]
    assert mistake.guidance in ran.err
    assert snapshot(sandbox.root) == before
