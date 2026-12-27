"""Ideas that used to rank the wrong files, framed against small in-memory repositories."""

from specguard.domain.framing import TaskFrame
from specguard.services.framing_service import FramingService
from tests.fake_runners import FakeRepoScanner
from tests.fakes import FakeRepository


def _frame(files: dict[str, str], idea: str) -> TaskFrame:
    """Frame idea against a repository holding exactly the given files."""
    return FramingService(FakeRepoScanner(tuple(files)), FakeRepository(files=files)).frame(idea)


def _ranking(frame: TaskFrame) -> list[tuple[str, int]]:
    """Return each candidate's path and score, best first."""
    return [(candidate.path, candidate.score) for candidate in frame.candidates]


def test_a_shared_prefix_does_not_make_a_file_a_candidate() -> None:
    """'report' is not 'repo', and 'spec' does not match every file under specguard/."""
    files = {
        "src/specguard/repo_scanner.py": "class RepoScanner:\n    def list_files(self): ...\n",
        "src/specguard/report.py": "def render_report(): ...\n",
    }
    frame = _frame(files, "verification report should skip the spec header")
    assert _ranking(frame) == [("src/specguard/report.py", 5)]
    assert frame.candidates[0].matched_terms == ("report",)


def test_inflected_forms_of_one_word_score_once() -> None:
    """'tests' and 'test' are one keyword, so a path under tests/ scores it once, not twice."""
    files = {
        "src/rules/tests_added_rule.py": "class TestsAddedRule: ...\n",
        "tests/test_git.py": "def helper(): ...\n",
    }
    frame = _frame(files, "tests-added gate should count renamed test files")
    assert frame.keywords == ("test", "gate", "count", "renamed", "files")
    assert frame.slug == "test-gate-count-renamed-files"
    assert _ranking(frame) == [("src/rules/tests_added_rule.py", 5), ("tests/test_git.py", 3)]


def test_a_keyword_matches_its_inflections_in_paths_and_symbols() -> None:
    """Endings bridge the idea's wording and the code's: scan/scanner, format/formatters."""
    files = {
        "src/repo_scanner.py": "def scan_repo(): ...\n",
        "src/formatters.py": "def format_report(): ...\n",
        "src/scandal.py": "def former(): ...\n",
    }
    frame = _frame(files, "scan every file and format the result")
    assert _ranking(frame) == [("src/formatters.py", 5), ("src/repo_scanner.py", 5)]
