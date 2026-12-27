"""A spec's base_ref is a full commit id: nothing that can move is accepted anywhere."""

import re
from pathlib import Path

import pytest
from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from specguard.adapters.cli_support import EXIT_ERROR
from specguard.adapters.wiring import ROOT_ENV
from specguard.domain.exceptions import CommandExecutionError, SpecValidationError
from specguard.domain.refusals import problems
from specguard.infrastructure.spec_parser import parse_spec
from tests.builders import YAML_BASE, make_spec
from tests.cli_helpers import INTENT, run_as_person, run_cli
from tests.conftest import git
from tests.fake_runners import HEAD_SHA, FakeChangeSet
from tests.mcp_helpers import call

ADVICE = (
    "base_ref must be a full commit id; run `git rev-parse HEAD` and paste the result in quotes."
)
SHA256_ID = "0123456789abcdef" * 4
UNPINNED = "id: loose\ntitle: T\nintent: I\ntouches: [a.py]\n"
REFS = ["HEAD", "main", "v1.0", "85dc238", ""]
NOT_QUITE_IDS = ["A" * 40, "g" * 40, "a" * 39, "a" * 41, f"{HEAD_SHA}\n"]
PROJECT_SPECS = sorted((Path(__file__).resolve().parents[1] / "specs").glob("*.spec.*"))


def _one_line(output: str) -> str:
    """Undo the terminal's line wrapping, so a long message can be searched for."""
    return " ".join(output.split())


@pytest.mark.parametrize("commit_id", [HEAD_SHA, SHA256_ID], ids=["sha-1", "sha-256"])
def test_a_full_commit_id_is_accepted(commit_id: str) -> None:
    """Both object formats git has are full ids: 40 and 64 lowercase hex characters."""
    assert make_spec(base_ref=commit_id).base_ref == commit_id


@pytest.mark.parametrize("moving", REFS + NOT_QUITE_IDS)
def test_anything_but_a_full_commit_id_is_rejected_with_advice(moving: str) -> None:
    """A ref, an abbreviated id, upper case, a wrong length or a stray newline are all refused."""
    with pytest.raises(ValidationError) as refused:
        make_spec(base_ref=moving)
    assert problems(refused.value) == (f"base_ref: {ADVICE}",)


@pytest.mark.parametrize("base", [None, "HEAD", "main", "", "~", "1" * 40, "0" * 40, "[a]", '""'])
def test_a_hand_written_spec_needs_a_pinned_base(base: str | None) -> None:
    """A base_ref that is absent, empty, null or a number gets the advice a moving ref gets.

    YAML reads an unquoted id made of digits only as a number, hence "in quotes".
    """
    base_line = "" if base is None else f"base_ref: {base}\n"
    with pytest.raises(SpecValidationError, match=re.escape(f"invalid spec - base_ref: {ADVICE}")):
        parse_spec(UNPINNED + base_line, ".yaml", "loose.spec.yaml")
    assert parse_spec(UNPINNED + YAML_BASE, ".yaml", "loose.spec.yaml").base_ref == HEAD_SHA


def test_a_document_that_is_not_a_mapping_is_still_reported_as_such() -> None:
    """Looking for a missing base_ref does not trip over a spec file that holds a list."""
    with pytest.raises(SpecValidationError, match="valid dictionary"):
        parse_spec("- a\n- b\n", ".yaml", "list.spec.yaml")


def test_use_refuses_a_hand_written_spec_without_a_pinned_base(git_repo: Path) -> None:
    """`use` does not activate a spec whose changes would be measured from a moving HEAD."""
    (git_repo / "loose.spec.yaml").write_text(UNPINNED, encoding="utf-8")
    code, out = run_cli(git_repo, "use", "loose.spec.yaml")
    assert (code, ADVICE in _one_line(out)) == (EXIT_ERROR, True)
    assert run_cli(git_repo, "show")[0] == EXIT_ERROR
    head = git(git_repo, "rev-parse", "HEAD").strip()
    (git_repo / "loose.spec.yaml").write_text(f"{UNPINNED}base_ref: {head}\n", encoding="utf-8")
    assert run_cli(git_repo, "use", "loose.spec.yaml")[0] == 0


def _loosen_active_spec(root: Path) -> None:
    """Create and activate a spec, then put HEAD where its commit id was, as an edit would."""
    assert run_cli(root, "init", "calc", "-t", "calc.py", *INTENT)[0] == 0
    spec_file = root / "specs/calc.spec.yaml"
    pinned = git(root, "rev-parse", "HEAD").strip()
    spec_file.write_text(spec_file.read_text("utf-8").replace(pinned, "HEAD"), encoding="utf-8")


@pytest.mark.parametrize("command", [("show",), ("check",), ("approve", "--yes")])
def test_an_active_spec_edited_to_a_moving_base_is_refused(
    git_repo: Path, command: tuple[str, ...]
) -> None:
    """Loosening base_ref after activation is caught wherever the spec is read again."""
    _loosen_active_spec(git_repo)
    code, out = run_as_person(git_repo, *command)
    assert (code, ADVICE in _one_line(out)) == (EXIT_ERROR, True)


@pytest.mark.parametrize("tool", ["get_active_spec", "verify_implementation"])
def test_an_agent_gets_the_same_refusal_over_mcp(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, tool: str
) -> None:
    """The MCP tools read the spec through the same model and refuse it in one line."""
    _loosen_active_spec(git_repo)
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    with pytest.raises(ToolError, match=re.escape(ADVICE)):
        call(tool)


@pytest.mark.parametrize("path", PROJECT_SPECS, ids=lambda path: path.name)
def test_every_spec_of_this_project_still_loads(path: Path) -> None:
    """The project's own contracts, written by earlier versions too, are all pinned."""
    spec = parse_spec(path.read_text("utf-8"), path.suffix, path.name)
    assert f"{spec.id}.spec{path.suffix}" == path.name


def test_the_fake_vcs_resolves_a_commit_it_knows_to_itself() -> None:
    """Like git, the fake returns a full id unchanged, but only for a commit that exists."""
    changes = FakeChangeSet()
    assert [changes.resolve_commit(ref) for ref in ("HEAD", HEAD_SHA)] == [HEAD_SHA, HEAD_SHA]
    with pytest.raises(CommandExecutionError, match="does not resolve"):
        changes.resolve_commit("b" * 40)
