"""`specguard init` without --check-cmd on real repositories: a command that fits, or none."""

from pathlib import Path

import pytest

from specguard.adapters.cli_support import EXIT_ERROR
from specguard.adapters.wiring import ROOT_ENV
from tests.cli_helpers import INTENT, run_cli
from tests.conftest import git
from tests.mcp_helpers import Arguments, ask

SPEC = "specs/limit.spec.yaml"
CHOSEN = (
    "No --check-cmd given: the invariant runs `cargo test` because {reason}. "
    "Edit the spec file to run another command.\n"
    "Review it, then run `specguard approve`.\n"
)


@pytest.fixture
def crate(git_repo: Path) -> Path:
    """Provide a committed Rust crate: a manifest and one source file, no Python anywhere."""
    (git_repo / "src").mkdir()
    (git_repo / "Cargo.toml").write_text('[package]\nname = "limit"\n', encoding="utf-8")
    (git_repo / "src" / "lib.rs").write_text("pub fn limit() {}\n", encoding="utf-8")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "crate")
    return git_repo


@pytest.mark.parametrize(
    ("touched", "reason"),
    [("src/lib.rs", "the spec touches src/lib.rs"), ("Cargo.toml", "the project has src/lib.rs")],
)
def test_a_rust_crate_is_checked_with_cargo_and_told_why(
    crate: Path, touched: str, reason: str
) -> None:
    """The spec runs cargo, its description names cargo, and the last lines say why."""
    code, out = run_cli(crate, "init", "limit", "-t", touched, *INTENT)
    written = (crate / SPEC).read_text("utf-8")
    assert (code, out.endswith(CHOSEN.format(reason=reason))) == (0, True)
    assert 'description: "`cargo test` exits 0"\n    command: "cargo test"\n' in written
    assert "pytest" not in written + out


def test_a_command_the_author_named_is_written_without_comment(crate: Path) -> None:
    """With --check-cmd nothing was chosen, so nothing is explained."""
    code, out = run_cli(crate, "init", "limit", "-t", "src/lib.rs", *INTENT, "--check-cmd", "make")
    assert (code, "--check-cmd" in out) == (0, False)
    assert 'command: "make"\n' in (crate / SPEC).read_text("utf-8")


def test_init_refuses_in_one_line_when_no_test_command_is_known(git_repo: Path) -> None:
    """A project with no source file in a known language gets no spec, and is told what to pass."""
    code, out = run_cli(git_repo, "init", "limit", "-t", "notes.txt", *INTENT)
    assert (code, out.count("\n"), (git_repo / "specs").exists()) == (EXIT_ERROR, 1, False)
    assert out == (
        "error: No test command is known for the files the spec touches or for any other file "
        "in the project. Name the command that proves this spec with --check-cmd.\n"
    )


def test_the_help_promises_no_pytest_default(git_repo: Path) -> None:
    """--check-cmd is listed without a default value, since the default depends on the files."""
    code, out = run_cli(git_repo, "init", "--help")
    assert (code, "pytest" in out, "[default: HEAD]" in out) == (0, False, True)
    assert "Default: the test command for the touched files' language." in " ".join(out.split())


def test_the_invariant_an_agent_proposes_names_its_command(
    crate: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Through MCP the description says what is run, as it does at the CLI."""
    monkeypatch.setenv(ROOT_ENV, str(crate))
    proposal: Arguments = {"spec_id": "limit", "touches": ["src/lib.rs"], "intent": INTENT[1]}
    answer = ask("init_spec", {**proposal, "check_cmd": "cargo test --lib"})
    written = (crate / SPEC).read_text("utf-8")
    assert '"description": "`cargo test --lib` exits 0"' in answer.wire
    assert 'description: "`cargo test --lib` exits 0"\n    command: "cargo test --lib"\n' in written
    assert "Checks pass" not in answer.wire + written
