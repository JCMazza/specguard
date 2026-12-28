"""What a filter that was not run costs: check fails and init refuses, each saying why."""

import os
from pathlib import Path

import pytest

from specguard.domain.repository_filter import FILTER_NOT_RUN
from specguard.domain.results import FileChange, RuleStatus
from specguard.rules.touched_files_rule import TouchedFilesRule
from tests.builders import make_ctx
from tests.cli_helpers import INTENT, run_cli
from tests.conftest import change_set, git, init_repo
from tests.fake_base import UNCOMPARED

INIT = ("init", "calc", "-t", "calc.py", *INTENT, "--check-cmd", "git --version")


def _filter_everything(git_dir: Path, clean: str) -> None:
    """Send every file of the repository at git_dir through a filter defined in its config."""
    (git_dir / "info").mkdir(exist_ok=True)
    (git_dir / "info" / "attributes").write_text("* filter=own\n", encoding="utf-8")
    with (git_dir / "config").open("a", encoding="utf-8") as config:
        config.write(f'[filter "own"]\nclean = {clean}\n')


def test_a_file_that_cannot_be_compared_fails_the_gate_even_when_it_is_declared() -> None:
    """Declared, it would otherwise pass for modified without anybody having touched it."""
    unknown = FileChange(path="src/app.py", added=1, unrun_filter="own")
    result = TouchedFilesRule(UNCOMPARED).evaluate(make_ctx(diff=(unknown,)))
    assert (result.status, result.message) == (RuleStatus.FAIL, FILTER_NOT_RUN)
    assert result.findings == ("src/app.py (filter 'own' was not run)",)
    assert FILTER_NOT_RUN == (
        "specguard does not run filter commands from the repository's own git configuration, "
        "so it cannot tell whether these files changed. Define the filter in your user "
        "configuration (git config --global), or remove it from the repository's."
    )


def test_init_names_the_filter_instead_of_calling_the_file_a_leftover(git_repo: Path) -> None:
    """Committing would not help, and neither would --allow-dirty: check fails until it is run."""
    _filter_everything(git_repo / ".git", "tr a-z A-Z")
    (git_repo / "README.md").write_text("edited\n", encoding="utf-8")
    code, out = run_cli(git_repo, *INIT)
    refusal = f"error: README.md (filter 'own' was not run): {FILTER_NOT_RUN}"
    assert (code, out.strip()) == (2, refusal)


@pytest.fixture
def with_submodule(git_repo: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Provide a repository with a submodule, checked out at libs/lib."""
    library = init_repo(tmp_path_factory.mktemp("library"), commit=True)
    source = ("-c", "protocol.file.allow=always", "submodule", "--quiet", "add")
    git(git_repo, *source, library.as_posix(), "libs/lib")
    git(git_repo, "commit", "-q", "-m", "submodule")
    return git_repo


@pytest.mark.parametrize("flagged", [False, True])
def test_a_filter_inside_a_submodule_is_not_run_either(with_submodule: Path, flagged: bool) -> None:
    """Git looks into the submodule by its own configuration."""
    assert change_set(with_submodule).changes_since("HEAD") == ()
    _filter_everything(with_submodule / ".git" / "modules" / "libs" / "lib", "echo baseline")
    edited = with_submodule / "libs" / "lib" / "README.md"
    edited.write_text("BASELINE\n", encoding="utf-8")
    assert git(with_submodule, "diff", "--name-only") == ""
    # That call may have cached the file as unchanged, which docs/limits.md says is trusted.
    os.utime(edited, (1, 1))
    if flagged:
        git(with_submodule, "update-index", "--assume-unchanged", "libs/lib")
    (change,) = change_set(with_submodule).changes_since("HEAD")
    assert (change.path, change.unrun_filter) == ("libs/lib", "own")
