"""The check command of a new spec: the author's, else the test command its files call for."""

import pytest

from specguard.domain.exceptions import SpecValidationError
from specguard.services.check_command import CheckCommand
from specguard.services.framing_service import FramingService
from tests.fake_runners import FakeRepoScanner
from tests.fakes import FakeRepository

NAME_ONE = "Name the command that proves this spec with --check-cmd."
RUST_CRATE = ("Cargo.toml", "README.md", "src/lib.rs", "src/main.rs")


def _service(*files: str) -> tuple[FramingService, FakeRepoScanner]:
    """Build the service over a project that holds the given files."""
    scanner = FakeRepoScanner(files)
    return FramingService(scanner, FakeRepository()), scanner


def _refusal(service: FramingService, *touches: str) -> str:
    """Return the one-line refusal for a spec that touches the given files and names no command."""
    with pytest.raises(SpecValidationError) as caught:
        service.check_command(None, touches)
    return str(caught.value)


def test_a_command_the_author_named_is_kept_as_it_is() -> None:
    """Nothing is chosen, so there is no reason to give and the project is not scanned."""
    service, scanner = _service(*RUST_CRATE)
    assert service.check_command("make check", ["src/lib.rs"]) == CheckCommand("make check")
    assert service.check_command("", ["src/lib.rs"]) == CheckCommand("")
    assert scanner.scans == 0


@pytest.mark.parametrize(
    ("touches", "command", "evidence"),
    [
        (["src/lib.rs", "README.md"], "cargo test", "src/lib.rs"),
        (["notes.txt", "pkg/cart.go", "pkg/cart_test.go"], "go test ./...", "pkg/cart.go"),
        (["web/cart.ts", "web/Cart.tsx", "web/old.js"], "npm test", "web/cart.ts"),
        (["src\\calc.py", " tests/test_calc.py "], "pytest -q", "src\\calc.py"),
        (["SRC/LIB.RS"], "cargo test", "SRC/LIB.RS"),
    ],
)
def test_the_touched_files_decide(touches: list[str], command: str, evidence: str) -> None:
    """One language among the touched files is enough; the first such file is the evidence."""
    service, scanner = _service("tools/gen.py")
    assert service.check_command(None, touches) == CheckCommand(
        command, f"the spec touches {evidence}"
    )
    assert scanner.scans == 0


def test_the_project_decides_when_no_touched_file_names_a_language() -> None:
    """A spec for Cargo.toml in a Rust crate is checked with cargo, and the reason says so."""
    service, _ = _service(*RUST_CRATE)
    chosen = service.check_command(None, ["Cargo.toml", "docs/guide.md"])
    assert chosen == CheckCommand("cargo test", "the project has src/lib.rs")


@pytest.mark.parametrize("files", [(), ("README.md", "Makefile", "app/Main.kt")])
def test_nothing_is_guessed_for_files_without_a_known_test_command(files: tuple[str, ...]) -> None:
    """No pytest for a Kotlin project: the author is asked for the command in one line."""
    service, _ = _service(*files)
    assert _refusal(service, "app/Main.kt", "notes") == (
        "No test command is known for the files the spec touches or for any other file in "
        f"the project. {NAME_ONE}"
    )


def test_touched_files_in_two_languages_are_not_settled_by_the_project() -> None:
    """Each command is named with the file that calls for it, in the order touched."""
    service, scanner = _service("src/app.py")
    assert _refusal(service, "web/cart.ts", "src/app.py", "web/menu.ts") == (
        "No single test command fits the files the spec touches: `npm test` (web/cart.ts), "
        f"`pytest -q` (src/app.py). {NAME_ONE}"
    )
    assert scanner.scans == 0


def test_a_project_in_two_languages_is_not_settled_by_a_count() -> None:
    """Most files being Python does not make pytest the command for a spec that names neither."""
    service, _ = _service("a.py", "b.py", "c.py", "web/site.js")
    assert _refusal(service, "README.md") == (
        "No single test command fits the files the project has: `pytest -q` (a.py), "
        f"`npm test` (web/site.js). {NAME_ONE}"
    )
