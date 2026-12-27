"""A NUL in a path: no file can have one, so it is refused in words, never by a crash."""

from pathlib import Path

import pytest
from fastmcp.exceptions import ToolError

from specguard.adapters.wiring import ROOT_ENV, state_dir
from specguard.domain.exceptions import SpecValidationError
from specguard.infrastructure.fs_repository import FsSpecRepository
from specguard.infrastructure.user_state import UserStateStore
from tests.builders import TOML_BASE
from tests.cli_helpers import run_cli
from tests.mcp_helpers import Arguments, call

NOT_A_PATH = "is not a project-relative file path: it contains a NUL character."
SPEC = (
    'id = "t"\ntitle = "T"\nintent = "I"\ntouches = ["src/a.py", "src/b\\u0000.py"]\n' + TOML_BASE
)


@pytest.mark.parametrize("path", ["a\x00b.py", "pkg\x00/sub/a.py", "\x00"])
def test_the_repository_refuses_a_nul_path_where_it_would_have_to_open_it(
    tmp_path: Path, path: str
) -> None:
    """Loading or deleting names the path with its NUL spelled out; nothing is there to digest."""
    repo = FsSpecRepository(tmp_path)
    refusal = f"Path {path!r} contains a NUL character. Remove it."
    for refused in (repo.load_spec, repo.discard_spec):
        with pytest.raises(SpecValidationError) as caught:
            refused(path)
        assert str(caught.value) == refusal
    assert (repo.digest(path), repo.is_file(path)) == (None, False)


def test_a_spec_file_with_a_nul_in_touches_cannot_be_activated(git_repo: Path) -> None:
    """Approved, it would fail touched-files for ever, for a file that nobody can create."""
    (git_repo / "t.spec.toml").write_text(SPEC, encoding="utf-8")
    code, out = run_cli(git_repo, "use", "t.spec.toml")
    assert (code, out.count("\n")) == (2, 1)
    assert f"touches.1: 'src/b\\x00.py' {NOT_A_PATH} Declare each file relative to" in out


def test_an_agent_cannot_declare_a_nul_path(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """init_spec answers with the same one-line refusal and writes no spec."""
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    proposal: Arguments = {
        "spec_id": "m",
        "touches": ["src/a.py\x00"],
        "intent": "I",
        "check_cmd": "true",
    }
    with pytest.raises(ToolError, match=r"touches\.0: 'src/a\.py\\x00' is not a project-rel"):
        call("init_spec", proposal)
    assert not (git_repo / "specs").exists()


def test_a_state_record_that_points_at_a_nul_path_is_an_error_line_not_a_traceback(
    git_repo: Path,
) -> None:
    """The pointer is read from a file a person can edit; `show` must survive what it holds."""
    UserStateStore(state_dir(), git_repo).set_active("specs\x00/x.spec.yaml")
    code, out = run_cli(git_repo, "show")
    assert (code, out.count("\n")) == (2, 1)
    assert out.startswith("error: Path 'specs\\x00/x.spec.yaml' contains a NUL character")
