"""FramingService orchestration with in-memory scanner and repository fakes."""

import pytest

from specguard.domain.exceptions import SpecValidationError
from specguard.services.framing_service import FramingService
from specguard.services.triage import AGENT_INSTRUCTION
from tests.fake_runners import FakeRepoScanner
from tests.fakes import FakeRepository

IDEA = "fix race condition when user interrupts voice stream during cart update"
FILES = {
    "src/cart/update.py": "def apply_update(cart): ...\n",
    "src/voice/stream.py": "class VoiceStream:\n    def on_interrupt(self): ...\n",
    "src/billing/invoice.py": "def total(): ...\n",
    "docs/voice-guide.md": "def cart(): this is prose, never scanned for symbols\n",
    "specs/race-condition.spec.yaml": "id: race-condition-user-interrupts-voice\n",
}


def _service(files: dict[str, str]) -> tuple[FramingService, FakeRepoScanner]:
    """Build a service whose scanner lists exactly the given in-memory files."""
    scanner = FakeRepoScanner(tuple(files))
    return FramingService(scanner, FakeRepository(files=files)), scanner


def test_frame_grounds_idea_in_ranked_candidates() -> None:
    """Path and symbol evidence rank the owning files; a weak match is last, a spec left out."""
    frame = _service(FILES)[0].frame(f"  {IDEA}  ")
    assert frame.raw_idea == IDEA
    assert frame.slug == "race-condition-user-interrupts-voice"
    assert frame.keywords[:3] == ("race", "condition", "user")
    assert [(c.path, c.score) for c in frame.candidates] == [
        ("src/voice/stream.py", 12),
        ("src/cart/update.py", 8),
        ("docs/voice-guide.md", 3),
    ]
    assert frame.unlisted_matches == 0
    assert frame.candidates[0].matched_terms == ("interrupts", "voice", "stream")


def test_frame_builds_three_question_triage_and_stop_instruction() -> None:
    """Scope, behaviour and verification questions are numbered 1-3 with 3 options each."""
    frame = _service(FILES)[0].frame(IDEA)
    assert [q.index for q in frame.triage_template] == [1, 2, 3]
    assert [q.category for q in frame.triage_template] == [
        "Scope & owning seam",
        "Wanted behaviour",
        "Verification gate",
    ]
    assert all(len(q.options) == 3 for q in frame.triage_template)
    new_test = "tests/test_race_condition_user_interrupts_voice.py"
    assert frame.triage_template[0].options[1] == (
        f"src/voice/stream.py plus a new test file {new_test}"
    )
    assert new_test in frame.triage_template[2].options[0]
    assert frame.agent_instruction == AGENT_INSTRUCTION
    assert AGENT_INSTRUCTION.startswith("STOP. Do NOT write code yet.")


def test_frame_lists_as_many_matches_as_asked_and_counts_the_rest() -> None:
    """max_candidates is the length of the list, and a match beyond it is not dropped unsaid."""
    frame = _service(FILES)[0].frame(IDEA, max_candidates=1)
    assert [c.path for c in frame.candidates] == ["src/voice/stream.py"]
    assert frame.unlisted_matches == 2


def test_frame_in_empty_repo_asks_where_the_change_lives() -> None:
    """With nothing to match, the scope question asks the human to name the seam."""
    frame = _service({})[0].frame(IDEA)
    scope = frame.triage_template[0]
    assert frame.candidates == ()
    assert scope.prompt.startswith("No files matched")
    assert scope.options == (
        "Create a new module: I will name it",
        "Existing files the scan missed: I will name them",
    )


def test_frame_without_keywords_skips_the_scan() -> None:
    """An all-stopword idea gets the fallback slug and never touches the repository."""
    service, scanner = _service(FILES)
    frame = service.frame("please fix the bug")
    assert (frame.slug, frame.keywords, frame.candidates, scanner.scans) == ("task", (), (), 0)


def test_frame_reads_sources_within_budget_by_path_strength() -> None:
    """Every path is scored, but only the best path matches are read for symbols."""
    files = {
        "a/helpers.py": "def cart_total(): ...\n",
        "z/cart.py": "x = 1\n",
    }
    scanner = FakeRepoScanner(tuple(files))
    budget = FramingService(scanner, FakeRepository(files=files), max_source_files=1)
    assert [c.path for c in budget.frame("cart total").candidates] == ["z/cart.py"]
    full = FramingService(scanner, FakeRepository(files=files))
    assert [c.path for c in full.frame("cart total").candidates] == ["a/helpers.py", "z/cart.py"]


def test_frame_scores_oversized_sources_and_prose_by_path_only() -> None:
    """Huge (generated) sources and non-code files are never scanned; their paths still count."""
    declaration = "def cart_total(): ...\n"
    files = {"docs/cart.md": declaration, "gen/cart_pb2.py": declaration + "#" * 600_000}
    frame = _service(files)[0].frame("cart total")
    assert [(c.path, c.matched_terms) for c in frame.candidates] == [
        ("docs/cart.md", ("cart",)),
        ("gen/cart_pb2.py", ("cart",)),
    ]


@pytest.mark.parametrize(("idea", "limit"), [("", 5), ("   ", 5), (IDEA, 0)])
def test_frame_rejects_blank_ideas_and_empty_limits(idea: str, limit: int) -> None:
    """Blank ideas and limits below 1 are rejected with a domain error."""
    with pytest.raises(SpecValidationError, match="Describe the idea"):
        _service(FILES)[0].frame(idea, max_candidates=limit)
