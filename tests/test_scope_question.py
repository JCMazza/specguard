"""Question 1: the test file of a source file and the scopes on offer; where answers go."""

import pytest

from specguard.domain.framing import CandidateFile
from specguard.services.scope_question import best_source, existing_test, find_seam, scope_question
from tests.mcp_helpers import read_manual

PAIRS = (
    ("shop/coupons.py", "tests/test_coupons.py"),
    ("shop/coupons.py", "shop/coupons_test.py"),
    ("limiter.go", "limiter_test.go"),
    ("src/tags.js", "test/tags.test.js"),
    ("src/tags.js", "test/tags.js"),
    ("src/Cart.tsx", "src/__tests__/Cart.test.ts"),
    ("src/cart.service.ts", "src/cart.service.spec.ts"),
    ("src/parser.rs", "tests/parser.rs"),
    ("app/models/user.rb", "spec/models/user_spec.rb"),
    ("src/main/java/shop/Cart.java", "src/test/java/shop/CartTest.java"),
    ("MyApp/Cart.cs", "MyApp.Tests/CartTests.cs"),
    ("src/cart.cc", "tests/cart_test.cpp"),
    ("packages/a/src/cart.ts", "packages/a/test/unit/cart.test.ts"),
)
STRANGERS = (
    ("shop/cart.py", "tests/test_cart_api.py"),
    ("shop/cart.py", "tests/cart.py"),
    ("shop/cart.py", "tests/test_Cart.py"),
    ("shop/cart.py", "test/cart.test.js"),
    ("cart/total.go", "other/total_test.go"),
    ("src/a/index.ts", "src/b/index.test.ts"),
    ("packages/a/cart.ts", "packages/b/test/cart.test.ts"),
    ("src/parser.rs", "examples/parser.rs"),
    ("shop/cart.py", "tests/fixtures/README"),
)


@pytest.mark.parametrize(("source", "test"), PAIRS)
def test_the_test_file_is_found_by_the_naming_habit_of_its_language(source: str, test: str) -> None:
    """Each language's usual name and place for the tests of a file are recognised."""
    assert existing_test(source, ("README.md", source, test)) == test


@pytest.mark.parametrize(("source", "test"), STRANGERS)
def test_a_file_that_only_resembles_the_tests_is_not_offered(source: str, test: str) -> None:
    """Another subject, a helper, another language or another package is no match."""
    assert existing_test(source, (source, test)) is None


def test_of_two_test_files_the_one_in_the_like_folder_is_chosen() -> None:
    """tests/shop/ mirrors shop/; with no mirror, the first path wins."""
    files = ("tests/api/test_cart.py", "tests/shop/test_cart.py")
    assert existing_test("src/shop/cart.py", files) == "tests/shop/test_cart.py"
    assert existing_test("src/web/cart.py", files) == "tests/api/test_cart.py"


def _options(*paths: str) -> tuple[str, ...]:
    """Return the options of question 1 for matches at the given paths, best first."""
    matches = [CandidateFile(path=path, score=5, matched_terms=("cart",)) for path in paths]
    seam = find_seam(best_source(matches), paths, "tests/test_new.py")
    return scope_question(matches, seam).options


def test_no_option_locks_every_match_and_the_question_says_why() -> None:
    """A locked file must change, so the options hold one source, its tests, or the user's list."""
    matches = [CandidateFile(path="cart.py", score=5, matched_terms=("cart",))]
    prompt = scope_question(matches, find_seam("cart.py", (), "")).prompt
    assert prompt.endswith("one that stays unchanged fails the check.")
    assert _options("shop/cart.py", "shop/items.py", "tests/test_cart.py") == (
        "Only the top match: shop/cart.py",
        "shop/cart.py plus its test file tests/test_cart.py",
        "Other files, from this list or not: I will name them",
    )


def test_a_test_or_a_page_on_top_does_not_hide_the_source_file() -> None:
    """The top match may be what the user wants; the pair is built from the best source."""
    assert _options("tests/test_cart.py", "shop/cart.py")[:2] == (
        "Only the top match: tests/test_cart.py",
        "shop/cart.py plus its test file tests/test_cart.py",
    )
    assert _options("docs/cart.md", "cart.py")[1] == (
        "cart.py plus a new test file tests/test_new.py"
    )


@pytest.mark.parametrize("path", ["tests/test_cart.py", "docs/cart.md"])
def test_without_a_source_match_there_is_no_pair_to_offer(path: str) -> None:
    """Only the match itself and the free choice are left."""
    assert len(_options(path)) == 2


def test_init_spec_asks_for_the_intent_in_the_words_of_question_2() -> None:
    """An agent reads the question and the field that takes its answer; they agree."""
    tools = read_manual().tools
    intent = tools["init_spec"].parameters["intent"]
    assert "what must be true when the change is done" in intent
    assert "with one example and what happens at the edges" in intent
    assert "`unlisted_matches`" in tools["frame_task"].description
