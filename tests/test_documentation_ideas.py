"""An idea about documentation lists documentation files, and 'plan changes' its subject."""

import pytest

from specguard.domain.file_kinds import is_documentation
from specguard.domain.framing import TaskFrame
from specguard.services.framing_service import FramingService
from tests.fake_runners import FakeRepoScanner
from tests.fakes import FakeRepository

PAGES = ("README.md", "CHANGELOG.md", "guide.rst", "doc/api.txt", "docs/logo.svg", "pkg/README")
OTHERS = ("docs/conf.py", "requirements.txt", "src/document.rs", "docstrings/list.json")
COURIER = {
    "README.md": "",
    "courier/retry.py": "class RetryPolicy: ...\n",
    "courier/document.py": "",
    "docs/configuration.md": "",
    "docs/guide.md": "",
    "tests/test_retry.py": "",
}


def _frame(files: dict[str, str], idea: str) -> TaskFrame:
    """Frame idea against a repository holding exactly the given files."""
    return FramingService(FakeRepoScanner(tuple(files)), FakeRepository(files=files)).frame(idea)


def _scores(idea: str) -> dict[str, int]:
    """Return the score of every match of idea in the courier project."""
    return {c.path: c.score for c in _frame(COURIER, idea).candidates}


@pytest.mark.parametrize("path", [*PAGES, *OTHERS])
def test_documentation_is_told_from_code_and_data(path: str) -> None:
    """Prose suffixes, a README and what a docs folder holds count; code never does."""
    assert is_documentation(path) is (path in PAGES)


def test_an_idea_that_starts_with_document_lists_the_docs_folder() -> None:
    """`document` means `docs/`, so the page that never says "retry" in its name is offered."""
    scores = _scores("document the retry settings")
    assert scores["docs/configuration.md"] == scores["docs/guide.md"] == 3
    assert scores["courier/retry.py"] == 5


@pytest.mark.parametrize("word", ["docs", "documentation", "documenting"])
def test_every_way_to_say_documentation_means_the_folder(word: str) -> None:
    """The folder's name and the idea's word need not be spelled alike."""
    assert _scores(f"retry {word}")["docs/configuration.md"] == 3


def test_the_page_an_idea_names_comes_before_the_other_pages() -> None:
    """A guide or a README named outright outranks pages listed for the topic alone."""
    guide, readme = _scores("explain retries in the guide"), _scores("shorten the readme")
    assert (guide["docs/guide.md"], guide["docs/configuration.md"], guide["README.md"]) == (3, 2, 2)
    assert readme == {"README.md": 3, "docs/configuration.md": 2, "docs/guide.md": 2}


def test_other_ideas_get_no_documentation_for_free() -> None:
    """The rule is about one topic; `document` in a source path is an ordinary word."""
    assert _scores("retry settings") == {"courier/retry.py": 5, "tests/test_retry.py": 3}
    assert _scores("upload a document")["courier/document.py"] == 3


def test_change_can_be_the_subject_of_an_idea() -> None:
    """In "plan changes" the word names `change_plan`; dropped, it hid the owning file."""
    files = {
        "billing/plans.py": "class Plan: ...\n",
        "billing/subscriptions.py": "def change_plan(): ...\ndef next_cycle(): ...\n",
    }
    frame = _frame(files, "prorate plan changes mid-cycle")
    assert frame.slug == "prorate-plan-changes-mid-cycle"
    assert [(c.path, c.score) for c in frame.candidates] == [
        ("billing/subscriptions.py", 6),
        ("billing/plans.py", 5),
    ]


def test_able_says_nothing_about_an_idea() -> None:
    """It reached spec ids such as config-files-able-comments."""
    assert _frame({}, "config files should be able to have comments").keywords == (
        "config",
        "files",
        "comments",
    )
