"""Which directory a command works in: -C, then $SPECGUARD_ROOT, then the working directory."""

from pathlib import Path

import pytest
from fastmcp.exceptions import ToolError

from specguard.adapters.cli import app
from specguard.adapters.cli_support import EXIT_ERROR
from specguard.adapters.root_check import ProjectRootError, existing_root
from specguard.adapters.wiring import ROOT_ENV, build_services, project_root
from tests.cli_helpers import RUNNER, WIDE, init_committed_spec
from tests.mcp_helpers import Arguments, call

TOOL_CALLS: list[tuple[str, Arguments]] = [
    ("get_active_spec", {}),
    ("frame_task", {"rough_idea": "fix login"}),
]
HINT = f"Run specguard from your project directory, pass -C <dir>, or set {ROOT_ENV}."


def _show(*args: str, root_env: str | None) -> tuple[int, str, str]:
    """Run `specguard <args> show` with $SPECGUARD_ROOT set to root_env, or unset."""
    result = RUNNER.invoke(app, [*args, "show"], env={**WIDE, ROOT_ENV: root_env})
    return result.exit_code, result.stdout, " ".join(result.stderr.split())


def test_the_cli_and_the_mcp_server_find_the_same_project_through_the_variable(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With only $SPECGUARD_ROOT set, both entry points answer for the same active spec."""
    init_committed_spec(git_repo)
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    code, out, _ = _show(root_env=str(git_repo))
    assert (code, "spec: calc" in out) == (0, True)
    assert call("get_active_spec")["path"] == "specs/calc.spec.yaml"


def test_the_option_outranks_the_variable_and_the_working_directory_comes_last(
    git_repo: Path, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """-C wins over the variable; with neither, the command works where it was started."""
    init_committed_spec(git_repo)
    elsewhere = tmp_path_factory.mktemp("elsewhere")
    assert _show("-C", str(git_repo), root_env=str(elsewhere))[0] == 0
    assert f"Project root '{elsewhere.resolve()}'" in _show(root_env=str(elsewhere))[2]
    monkeypatch.chdir(git_repo)
    assert [_show(root_env=unset)[0] for unset in (None, "")] == [0, 0]
    assert project_root(elsewhere) == elsewhere.resolve()


@pytest.mark.parametrize("kind", ["missing", "a-file"])
def test_a_root_that_is_not_a_directory_is_refused_in_one_line_by_both_entry_points(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    """Otherwise it would pass for an empty project: nothing matches, no spec is active."""
    (tmp_path / "a-file").write_text("x\n", encoding="utf-8")
    wrong = tmp_path / kind
    error = f"error: Project root '{wrong.resolve()}' is not an existing directory. {HINT}"
    assert _show("-C", str(wrong), root_env=None) == (EXIT_ERROR, "", error)
    assert _show(root_env=str(wrong)) == (EXIT_ERROR, "", error)
    monkeypatch.setenv(ROOT_ENV, str(wrong))
    for tool, arguments in TOOL_CALLS:
        with pytest.raises(ToolError, match="is not an existing directory"):
            call(tool, arguments)


def test_a_tilde_is_expanded_because_no_shell_reads_an_mcp_configuration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`~/project` in the variable means the home directory on every OS."""
    (tmp_path / "project").mkdir()
    for home in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(home, str(tmp_path))
    monkeypatch.setenv(ROOT_ENV, "~/project")
    assert project_root() == (tmp_path / "project").resolve()
    assert build_services(project_root()).spec is not None


def test_a_home_directory_nobody_has_is_a_refusal_not_a_crash(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`~typo/project` cannot be expanded; the refusal names it as it was written."""
    for variable in ("USERPROFILE", "HOMEPATH"):
        monkeypatch.delenv(variable, raising=False)
    with pytest.raises(ProjectRootError) as caught:
        existing_root(Path("~no-such-specguard-user/project"))
    expected = f"Project root '{Path('~no-such-specguard-user/project')}' is not an existing"
    assert str(caught.value).startswith(expected)
