"""Whole-frame scenarios for an idea's words: forms count once, stopwords prove nothing."""

from specguard.services.framing_service import FramingService
from tests.fake_runners import FakeRepoScanner
from tests.fakes import FakeRepository


def _ranking(files: dict[str, str], idea: str) -> list[tuple[str, int, tuple[str, ...]]]:
    """Frame idea against exactly the given files; return each candidate's path, score and terms."""
    frame = FramingService(FakeRepoScanner(tuple(files)), FakeRepository(files=files)).frame(idea)
    return [(c.path, c.score, c.matched_terms) for c in frame.candidates]


def test_two_forms_without_their_base_word_score_a_file_word_once() -> None:
    """'tests' and 'testing' both match `test`; counted twice, that hides the source file."""
    files = {
        "src/shop/cart.py": "def apply_discount(): ...\n",
        "tests/test_cart.py": "def helper(): ...\n",
    }
    assert _ranking(files, "tests for testing discounts") == [
        ("tests/test_cart.py", 3, ("tests",)),
        ("src/shop/cart.py", 2, ("discounts",)),
    ]


def test_a_file_matches_a_keyword_through_any_form_the_idea_spells() -> None:
    """'logging ... logs' is one keyword: a file named for either form is found, and scores once."""
    files = {
        "src/assumption_log.py": "def append_log(): ...\n",
        "src/logging_setup.py": "def configure(): ...\n",
        "src/repo_scanner.py": "def scan_repo(): ...\n",
    }
    assert _ranking(files, "logging should rotate old logs") == [
        ("src/assumption_log.py", 5, ("logs",)),
        ("src/logging_setup.py", 3, ("logs",)),
    ]
    assert _ranking(files, "the scanner scans ignored directories") == [
        ("src/repo_scanner.py", 5, ("scans",)),
    ]


def test_a_stopword_in_a_file_is_no_evidence() -> None:
    """`set_name` says nothing about settings, nor `get_name` about getting started."""
    files = {
        "src/profile.py": "def set_name(): ...\ndef get_name(): ...\n",
        "src/handlers.py": "def handle_event(): ...\n",
    }
    assert _ranking(files, "settings page") == []
    assert _ranking(files, "getting started section is outdated") == []
    assert _ranking(files, "the event handler drops clicks") == [
        ("src/handlers.py", 5, ("event", "handler")),
    ]
