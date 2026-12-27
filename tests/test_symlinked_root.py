"""A project reached through a link: absolute paths spelled through the link are inside it."""

from pathlib import Path

import pytest

from specguard.adapters.cli import app
from specguard.adapters.root_check import working_directory
from specguard.adapters.wiring import ROOT_ENV, project_root
from tests.cli_helpers import RUNNER, WIDE, init_committed_spec
from tests.conftest import NO_SYMLINKS

SPEC = "specs/calc.spec.yaml"


@pytest.fixture
def alias(git_repo: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Provide a link to a repository that holds the committed spec SPEC."""
    init_committed_spec(git_repo)
    link = tmp_path_factory.mktemp("links") / "alias"
    try:
        link.symlink_to(git_repo, target_is_directory=True)
    except OSError:  # Windows without the symlink privilege
        pytest.skip(NO_SYMLINKS)
    return link


def _use(path: Path, *options: str, env: dict[str, str]) -> tuple[int, str]:
    """Run `specguard <options> use <path>` with env added to the environment."""
    result = RUNNER.invoke(app, [*options, "use", str(path)], env={**WIDE, **env})
    return result.exit_code, result.output


def test_a_spec_named_through_the_link_given_as_root_is_activated(alias: Path) -> None:
    """With -C or $SPECGUARD_ROOT naming the link, a path spelled through it is in the project."""
    for options, env in ((("-C", str(alias)), {}), ((), {ROOT_ENV: str(alias)})):
        code, out = _use(alias / SPEC, *options, env=env)
        assert (code, f"File: {SPEC} " in out) == (0, True)


def test_a_spec_named_through_the_shells_spelling_of_the_working_directory_is_activated(
    alias: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After `cd alias` the shell keeps the link in $PWD, and "$PWD/..." must stay inside."""
    monkeypatch.chdir(alias)
    monkeypatch.setenv("PWD", str(alias))
    for options in ((), ("-C", ".")):
        code, out = _use(alias / SPEC, *options, env={ROOT_ENV: ""})
        assert (code, f"File: {SPEC} " in out) == (0, True)
    assert project_root() == alias


def test_a_path_through_a_link_nobody_named_is_still_refused(alias: Path, git_repo: Path) -> None:
    """Only the spellings the command was given count: the text decides, before any lookup."""
    code, out = _use(alias / SPEC, "-C", str(git_repo), env={})
    assert (code, "escapes the project root" in out) == (2, True)


def test_the_shells_working_directory_is_believed_only_when_it_is_this_directory(
    tmp_path: Path,
) -> None:
    """$PWD is inherited, so it may be stale, relative or absent; then the real one is used."""
    (tmp_path / "sub").mkdir()
    spelled = tmp_path / "sub" / ".."
    assert working_directory({"PWD": str(spelled)}, tmp_path) == spelled
    stale = ("", "sub", str(tmp_path / "sub"), str(tmp_path / "gone"))
    assert [working_directory({"PWD": pwd}, tmp_path) for pwd in stale] == [tmp_path] * 4
    assert working_directory({}, tmp_path) == tmp_path
