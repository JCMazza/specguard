"""Question 1: which files the change goes into, with the test file that belongs to them."""

import posixpath
import re
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import takewhile

from specguard.domain.conventions import is_code
from specguard.domain.file_kinds import is_test_dir, is_test_path
from specguard.domain.framing import CandidateFile, TriageQuestion

# test_cart.py, cart_test.go, cart.spec.ts and CartTests.cs all name the tests of `cart`.
_TEST_NAME = re.compile(r"(?:test_)?(.+?)(?:[._-](?:test|spec)|Tests?|Spec)?\.\w+")
_JS = frozenset({".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts"})
_CPP = frozenset({".c", ".h", ".cc", ".hh", ".cpp", ".hpp", ".cxx"})
_RUST = frozenset({".rs"})
# Their test runners take any file in the tests folder, so its name needs no affix.
_PLAIN_NAMES = (_JS, _RUST)


@dataclass(frozen=True)
class Seam:
    """Where the evidence says the change belongs.

    Attributes:
        source: The best match that is code and not a test, or None without one.
        test: The test file that goes with it, or None when none can be named.
        test_exists: Whether the project already has that file.
    """

    source: str | None = None
    test: str | None = None
    test_exists: bool = False


def _language(path: str) -> frozenset[str]:
    """Return the suffixes a test of path may have: those of the same language."""
    suffix = posixpath.splitext(path)[1].lower()
    return next((family for family in (_JS, _CPP) if suffix in family), frozenset({suffix}))


def _is_named_after(test: str, source: str) -> bool:
    """Tell whether test is what its language calls the test file of source."""
    name, language = posixpath.basename(test), _language(source)
    stem = posixpath.splitext(posixpath.basename(source))[0]
    match = _TEST_NAME.fullmatch(name)
    if match is None or match[1] != stem or _language(test) != language:
        return False
    return language in _PLAIN_NAMES or posixpath.splitext(name)[0] != stem


def _detour(test: str, source: str) -> int | None:
    """Count the folders inside the tests folder that source is not in.

    None means that the tests folder belongs to another package than source.
    """
    folders, own = test.split("/")[:-1], set(source.split("/")[:-1])
    home = list(takewhile(lambda folder: not is_test_dir(folder), folders))
    inside = folders[len(home) + 1 :]
    return len(set(inside) - own) if own.issuperset(home) else None


def existing_test(source: str, files: Sequence[str]) -> str | None:
    """Return the project's test file for source, the one in the most similar folder."""
    named = (path for path in files if _is_named_after(path, source) and is_test_path(path))
    detours = ((_detour(path, source), path) for path in named)
    return min(((d, path) for d, path in detours if d is not None), default=(0, None))[1]


def best_source(candidates: Sequence[CandidateFile]) -> str:
    """Return the best match that is code and not a test, else the best test, else ""."""
    code = [candidate.path for candidate in candidates if is_code(candidate.path)]
    return next((path for path in code if not is_test_path(path)), code[0] if code else "")


def find_seam(source: str, files: Sequence[str], new_test: str) -> Seam:
    """Pair source with its test file: an existing one, else new_test.

    Args:
        source: The answer of best_source. A test there is its own test file.
        files: Every file of the project.
        new_test: A path for a new test file, "" when the language has no safe default.
    """
    if not source or is_test_path(source):
        return Seam(test=source or None, test_exists=bool(source))
    test = existing_test(source, files) or new_test
    return Seam(source=source, test=test or None, test_exists=test in files)


def _options(top: str, seam: Seam) -> tuple[str, ...]:
    """Offer the best match, the source file with its tests, and a free choice."""
    kind = "its" if seam.test_exists else "a new"
    test = f"{kind} test file {seam.test}" if seam.test else "a new test file: I will name it"
    paired = (f"{seam.source} plus {test}",) if seam.source else ()
    free = "Other files, from this list or not: I will name them"
    return (f"Only the top match: {top}", *paired, free)


def scope_question(candidates: Sequence[CandidateFile], seam: Seam) -> TriageQuestion:
    """Q1: which files the spec should lock into `touches`; with no evidence, an open question."""
    prompt = "No files matched the idea. Where should the change live?"
    options: tuple[str, ...] = (
        "Create a new module: I will name it",
        "Existing files the scan missed: I will name them",
    )
    if candidates:
        prompt = (
            "Which files will the change modify or create? They become `touches`, and one "
            "that stays unchanged fails the check."
        )
        options = _options(candidates[0].path, seam)
    return TriageQuestion(index=1, category="Scope & owning seam", prompt=prompt, options=options)
