"""What a first-time user is told outside a repository and in a sub-directory of one."""

from pathlib import Path

import pytest
from fastmcp.exceptions import ToolError

from specguard.adapters.cli_support import EXIT_ERROR
from specguard.adapters.wiring import ROOT_ENV
from specguard.infrastructure.work_tree import enclosing_work_tree
from tests.cli_helpers import INTENT, init_committed_spec, run_cli
from tests.conftest import git
from tests.mcp_helpers import call

INIT = ("init", "pkg", "-t", "a.py", *INTENT, "--check-cmd", "git --version")
OUTSIDE = (
    "Project root '{root}' is not in a git repository, and specguard checks work against a "
    "commit. Run it in your repository or pass -C <repository>; for a new project, run "
    "`git init` and make a first commit."
)
NESTED = (
    "No active spec in project root '{root}', a sub-directory of the git repository '{top}'. "
    'If the spec belongs to the whole repository, pass -C "{top}". CLI: `specguard init'
)
ROOT_NOTE = (
    "Project root: {root}, a sub-directory of the git repository {top}. "
    'If you meant the whole repository, pass -C "{top}".'
)


@pytest.fixture
def package(git_repo: Path) -> Path:
    """Provide a sub-directory of a repository that has an active spec of its own."""
    init_committed_spec(git_repo)
    (git_repo / "pkg").mkdir()
    return (git_repo / "pkg").resolve()


@pytest.mark.parametrize("command", ["check", "show", "done", "assumptions"])
def test_outside_a_repository_every_command_says_so_first(
    tmp_path_factory: pytest.TempPathFactory, command: str
) -> None:
    """A hint at init would only lead to the next refusal."""
    plain = tmp_path_factory.mktemp("plain").resolve()
    assert run_cli(plain, command) == (EXIT_ERROR, f"error: {OUTSIDE.format(root=plain)}\n")


def test_init_outside_a_repository_gives_git_s_reason_and_writes_nothing(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    """The advice about a first commit is for a repository that lacks one."""
    plain = tmp_path_factory.mktemp("plain")
    code, out = run_cli(plain, *INIT)
    assert (code, "git cannot read the project: fatal: not a git repository" in out) == (2, True)
    assert ("initial commit" in out, list(plain.iterdir())) == (False, [])


def test_a_sub_directory_without_a_spec_names_the_repository_around_it(package: Path) -> None:
    """The user most likely meant the repository's spec, and -C with that path shows it."""
    code, out = run_cli(package, "show")
    expected = NESTED.format(root=package, top=package.parent)
    assert (code, out.startswith(f"error: {expected}")) == (EXIT_ERROR, True)
    assert run_cli(package.parent, "show")[0] == 0


def test_an_agent_in_a_sub_directory_is_told_the_same(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The MCP server takes its root from a variable that may name the wrong directory."""
    monkeypatch.setenv(ROOT_ENV, str(package))
    with pytest.raises(ToolError) as refused:
        call("get_active_spec")
    assert str(refused.value).startswith(NESTED.format(root=package, top=package.parent))


def test_init_says_which_root_it_used_only_in_a_sub_directory(package: Path) -> None:
    """A package of a monorepo is a valid root, so init goes ahead and names it."""
    code, out = run_cli(package, *INIT)
    note = ROOT_NOTE.format(root=package, top=package.parent)
    assert (code, note in out.splitlines()) == (0, True)
    assert (package / "specs" / "pkg.spec.yaml").is_file()
    code, out = run_cli(package.parent, *INIT, "--allow-dirty")
    assert (code, "Project root:" in out) == (0, False)


def test_a_linked_worktree_is_a_repository_of_its_own(git_repo: Path) -> None:
    """Its .git is a file; the repository it was made from does not enclose it."""
    linked = git_repo / "linked"
    git(git_repo, "worktree", "add", "-q", "--detach", str(linked))
    assert enclosing_work_tree(linked) == linked
    assert "sub-directory" not in run_cli(linked, "show")[1]
