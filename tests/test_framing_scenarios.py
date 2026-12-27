"""Whole-frame scenarios: which files an idea ranks, framed against small in-memory repositories."""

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


def test_the_owning_module_outranks_its_descriptive_tests() -> None:
    """Test names read like the idea itself, yet the module that owns the behaviour is first."""
    tests = "def test_kill_the_whole_process_tree(): ...\ndef test_command_times_out(): ...\n"
    files = {
        "src/process_tree.py": "def kill_tree(pid): ...\n",
        "tests/test_process_tree.py": tests,
    }
    frame = _frame(files, "kill the whole process tree when an invariant command times out")
    assert _ranking(frame) == [("src/process_tree.py", 10), ("tests/test_process_tree.py", 6)]


def test_a_weak_match_is_not_offered_as_scope() -> None:
    """One shared word in a symbol is not enough to list a file next to the real owner."""
    files = {
        "src/rules/anti_slop_rule.py": "class AntiSlopRule: ...\n",
        "src/git_changes.py": "def flagged_paths(): ...\n",
    }
    frame = _frame(files, "anti-slop should flag stub bodies")
    assert _ranking(frame) == [("src/rules/anti_slop_rule.py", 10)]
    assert frame.triage_template[0].options[1].endswith("plus a new focused test file")


def test_typescript_hooks_and_kotlin_functions_are_symbols() -> None:
    """Declarations beyond `def` and `function` put the right file on the list."""
    files = {
        "src/hooks/index.ts": "export const useCartTotals = () => {\n  return 1;\n};\n",
        "app/Checkout.kt": "class Screen {\n    private suspend fun loadCartTotals() {}\n}\n",
        "src/other.ts": "const cartTotals = 1;\n",
    }
    frame = _frame(files, "cart totals are wrong")
    assert _ranking(frame) == [("app/Checkout.kt", 4), ("src/hooks/index.ts", 4)]


def test_the_suggested_spec_id_is_one_no_spec_file_uses() -> None:
    """A slug that would make `init` fail is replaced by the next free numbered one."""
    files = {"specs/task-framer.spec.yaml": "", "specs/task-framer-2.spec.toml": ""}
    frame = _frame(files, "task framer")
    assert frame.slug == "task-framer-3"
    assert frame.triage_template[1].prompt.startswith("When the unhappy path of 'task framer' ")
    assert _frame({"specs/task.spec.yml": ""}, "please fix the bug").slug == "task-2"
    assert _frame({"specs/other.spec.yaml": ""}, "task framer").slug == "task-framer"


def test_a_go_project_is_not_told_to_run_pytest() -> None:
    """Question 3 offers the test command of the language the top candidate is written in."""
    files = {"cart/total.go": "func CartTotal() int {}\n", "cart/total_test.go": ""}
    gate = _frame(files, "cart total is wrong").triage_template[2]
    assert gate.options[1] == "The full suite: go test ./..."
    assert "pytest" not in " ".join(gate.options)


def test_short_words_match_their_plural_and_doubled_forms() -> None:
    """'keys' finds `key` and 'logging' finds `log`; `use_cache` is still not about users."""
    files = {
        "src/log.py": "def log_event(): ...\n",
        "src/api_key.py": "def rotate_key(): ...\n",
        "src/hooks.py": "def use_cache(): ...\n",
    }
    frame = _frame(files, "logging leaks the API keys of a user")
    assert frame.keywords == ("logging", "leaks", "api", "keys", "user")
    assert _ranking(frame) == [("src/api_key.py", 8), ("src/log.py", 5)]
