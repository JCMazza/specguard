"""A base commit the repository does not hold: what is said about it, and that it is said early."""

from pathlib import Path

import pytest

from specguard.adapters.cli_support import EXIT_ERROR
from specguard.domain.exceptions import CommandExecutionError
from specguard.infrastructure.git_changes import GitChangeSet
from specguard.infrastructure.subprocess_runner import SubprocessRunner
from tests.cli_helpers import INTENT, run_as_person, run_cli
from tests.conftest import git, init_repo

SPEC = "specs/calc.spec.yaml"
GONE = "0123456789abcdef0123456789abcdef01234567"
UNKNOWN = (
    f"Base commit {GONE} is not in this repository. Check the id for a typing mistake, or "
    "fetch the branch that holds the commit."
)
SHALLOW = (
    "Base commit {base} is not in this repository, which is a shallow clone without its older "
    "history. Run `git fetch --unshallow`."
)


@pytest.fixture
def shallow(git_repo: Path, tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, str]:
    """Provide a clone cut off after the last commit, and the base its spec names before that."""
    base = git(git_repo, "rev-parse", "HEAD").strip()
    assert run_cli(git_repo, "init", "calc", "-t", "calc.py", *INTENT)[0] == 0
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "spec")
    clone = tmp_path_factory.mktemp("clones") / "shallow"
    git(git_repo, "clone", "-q", "--depth", "1", git_repo.as_uri(), str(clone))
    return clone, base


def _mistype_base(root: Path) -> None:
    """Create and activate a spec, then replace its base with the id of no commit."""
    assert run_cli(root, "init", "calc", "-t", "calc.py", *INTENT)[0] == 0
    head, text = git(root, "rev-parse", "HEAD").strip(), (root / SPEC).read_text("utf-8")
    (root / SPEC).write_text(text.replace(head, GONE), encoding="utf-8")


def test_check_says_that_a_mistyped_base_is_not_in_the_repository(git_repo: Path) -> None:
    """The repository has history, so advice about an initial commit would mislead."""
    _mistype_base(git_repo)
    assert run_cli(git_repo, "check") == (EXIT_ERROR, f"error: {UNKNOWN}\n")
    other = ("init", "x", "-t", "x.py", *INTENT, "--base", GONE, "--allow-dirty")
    assert run_cli(git_repo, *other) == (EXIT_ERROR, f"error: {UNKNOWN}\n")


@pytest.mark.parametrize("command", [("use", SPEC), ("show",), ("approve", "--yes")])
def test_every_review_says_what_check_will_say(git_repo: Path, command: tuple[str, ...]) -> None:
    """A person learns that the contract cannot be checked before approving it, not after."""
    _mistype_base(git_repo)
    code, out = run_as_person(git_repo, *command)
    shown = " ".join(out.replace("│", " ").split())
    assert code == 0
    assert f"Base: {GONE} (NOT FOUND) `specguard check` will stop with: {UNKNOWN}" in shown


def test_a_shallow_clone_is_named_with_the_command_that_completes_it(
    shallow: tuple[Path, str],
) -> None:
    """The id is right and the history is short; after the named command the base is found."""
    clone, base = shallow
    code, out = run_as_person(clone, "use", SPEC)
    assert (code, f"Base: {base} (NOT FOUND)" in out) == (0, True)
    assert run_cli(clone, "check") == (EXIT_ERROR, f"error: {SHALLOW.format(base=base)}\n")
    git(clone, "fetch", "-q", "--unshallow")
    assert "(NOT the current HEAD)" in run_cli(clone, "show")[1]


def test_outside_a_repository_nothing_is_said_about_the_commit(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    """No claim is made about a repository that is not there; a fresh one just lacks the id."""
    plain = tmp_path_factory.mktemp("plain")
    changes = GitChangeSet(SubprocessRunner(plain))
    with pytest.raises(
        CommandExecutionError, match=r"^git cannot read the project: fatal: not a git"
    ):
        changes.resolve_commit(GONE)
    init_repo(plain, commit=False)
    with pytest.raises(CommandExecutionError) as refused:
        changes.resolve_commit(GONE)
    assert str(refused.value) == UNKNOWN
