"""CLI `frame` and `init --intent` against a real git repository."""

import json
from pathlib import Path

import pytest
from fastmcp.exceptions import ToolError

from specguard.adapters.cli import app
from specguard.adapters.cli_support import EXIT_ERROR
from specguard.adapters.frame_formatter import triage_prompt
from specguard.adapters.wiring import ROOT_ENV
from specguard.domain.framing import TaskFrame
from tests.cli_helpers import RUNNER, WIDE, run_cli
from tests.conftest import git
from tests.mcp_helpers import call

IDEA = "user interrupts voice stream during cart update"


def _seed(root: Path) -> None:
    """Commit a tiny codebase with one obvious owning file."""
    (root / "voice").mkdir()
    (root / "voice" / "stream.py").write_text("def on_interrupt(): return 1\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "code")


def test_frame_renders_slug_candidates_and_triage(git_repo: Path) -> None:
    """The panel shows the slug, the ranked file with its terms, and the answer format."""
    _seed(git_repo)
    code, out = run_cli(git_repo, "frame", IDEA)
    assert code == 0
    assert "Slug: user-interrupts-voice-stream-cart" in out
    assert "voice/stream.py" in out
    assert "interrupts, voice, stream" in out
    assert "Answer in shorthand, e.g. '1a 2b 3a'. Where no option fits, answer in words:" in out
    assert "not listed" not in out
    assert "[a] Only the top match: voice/stream.py" in out


def test_frame_json_is_a_valid_task_frame(git_repo: Path) -> None:
    """--json emits a TaskFrame that round-trips through the model, honouring --top."""
    _seed(git_repo)
    code, out = run_cli(git_repo, "frame", IDEA, "--json", "--top", "1")
    frame = TaskFrame.model_validate(json.loads(out))
    assert code == 0
    assert [c.path for c in frame.candidates] == ["voice/stream.py"]


def test_frame_says_how_many_matches_it_leaves_out(git_repo: Path) -> None:
    """A list that stops at --top names the rest by number and the option that shows it."""
    _seed(git_repo)
    (git_repo / "voice" / "codec.py").write_text("RATE = 1\n", encoding="utf-8")
    _, out = run_cli(git_repo, "frame", IDEA, "--top", "1")
    assert "1 more file(s) match and are not listed; a higher --top shows them (at most 20)." in out


def test_frame_without_matches_explains_itself(git_repo: Path) -> None:
    """When nothing matches, the CLI says so and the triage asks where the change lives."""
    code, out = run_cli(git_repo, "frame", "please fix the bug")
    assert code == 0
    assert "Keywords: (none: every word was a stopword)" in out
    assert "No candidate files matched" in out
    assert "Slug: task" in out


def test_frame_rejects_blank_ideas_and_bad_limits(git_repo: Path) -> None:
    """A blank idea is a domain error; --top below 1 is a usage error. Both exit 2."""
    assert run_cli(git_repo, "frame", "   ")[0] == EXIT_ERROR
    assert run_cli(git_repo, "frame", IDEA, "--top", "0")[0] == EXIT_ERROR


def test_frame_refuses_an_idea_that_is_not_utf8_in_one_line(git_repo: Path) -> None:
    """Bytes that are not UTF-8 reach Python as lone surrogates, which no report can carry."""
    result = RUNNER.invoke(app, ["-C", str(git_repo), "frame", "caf\udce9 menu"], env=WIDE)
    assert (result.exit_code, result.stdout) == (EXIT_ERROR, "")
    assert result.stderr == "error: The idea is not valid UTF-8. Type it again as plain text.\n"


def test_init_intent_locks_the_triage_answer(git_repo: Path) -> None:
    """The --intent option writes the chosen invariant into the contract."""
    args = ("init", "cart-race", "-t", "cart.py", "--intent", "Last write wins; no lost items.")
    assert run_cli(git_repo, *args)[0] == 0
    spec = (git_repo / "specs/cart-race.spec.yaml").read_text(encoding="utf-8")
    assert 'intent: "Last write wins; no lost items."' in spec


def test_a_multi_line_intent_reaches_the_file_as_separate_lines(git_repo: Path) -> None:
    """A pasted paragraph stays readable: no escaped line breaks, one file line per line."""
    intent = "Last write wins.\nNo item is lost: not even a 'quoted' one."
    assert run_cli(git_repo, "init", "cart-race", "-t", "cart.py", "--intent", intent)[0] == 0
    spec = (git_repo / "specs/cart-race.spec.yaml").read_text(encoding="utf-8")
    assert "intent: |-\n  Last write wins.\n  No item is lost: not even a 'quoted' one.\n" in spec
    assert "\\n" not in spec


def test_an_agent_cannot_propose_a_spec_without_an_intent(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The MCP tool has no default intent either, so a proposal always states a behaviour."""
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    with pytest.raises(ToolError, match="intent"):
        call("init_spec", {"spec_id": "cart-race", "touches": ["cart.py"], "check_cmd": "true"})
    assert not (git_repo / "specs").exists()


def test_triage_prompt_letters_every_option(git_repo: Path) -> None:
    """The copy-paste prompt letters options [a].. per question and ends with the init hint."""
    _seed(git_repo)
    frame = TaskFrame.model_validate(json.loads(run_cli(git_repo, "frame", IDEA, "--json")[1]))
    prompt = triage_prompt(frame)
    assert prompt.count("[a]") == prompt.count("[c]") == 3
    assert prompt.endswith('--intent "<what must be true>" --check-cmd "<command>"')
