"""GitRepoScanner against a real repository, and its walk fallback outside git."""

from pathlib import Path

from specguard.domain.results import CommandResult
from specguard.infrastructure.git_cli import git_argv
from specguard.infrastructure.repo_scanner import GitRepoScanner
from specguard.infrastructure.subprocess_runner import SubprocessRunner
from tests.conftest import git
from tests.fake_runners import FakeCommandRunner

LS_FILES = git_argv("ls-files", "-z", "--cached", "--others", "--exclude-standard")


def _write(root: Path, *paths: str) -> None:
    """Create each file (and its parent directories) under root."""
    for rel in paths:
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("x = 1\n", encoding="utf-8")


def test_git_lists_tracked_and_untracked_but_not_ignored(git_repo: Path) -> None:
    """Committed and new files are listed, sorted; gitignored files are not."""
    _write(git_repo, ".gitignore", "src/cart.py", "build.log")
    (git_repo / ".gitignore").write_text("*.log\n", encoding="utf-8")
    git(git_repo, "add", ".gitignore")
    scanner = GitRepoScanner(SubprocessRunner(git_repo), git_repo)
    assert scanner.list_files() == (".gitignore", "README.md", "src/cart.py")


def test_nested_repository_is_not_offered_as_a_file(git_repo: Path) -> None:
    """Git prints a directory with its own .git as one entry; only real files are listed."""
    _write(git_repo, "vendor/lib.py")
    git(git_repo / "vendor", "init", "-q")
    scanner = GitRepoScanner(SubprocessRunner(git_repo, max_output_bytes=None), git_repo)
    assert git(git_repo, "ls-files", "--others") == "vendor/\n"
    assert scanner.list_files() == ("README.md",)


def test_walk_fallback_skips_hidden_and_vendored_paths(tmp_path: Path) -> None:
    """Outside git, a deterministic walk skips hidden, vendored and cache paths."""
    _write(
        tmp_path,
        "src/b.py",
        "src/a.py",
        ".hidden/secret.py",
        ".env",
        "node_modules/pkg/index.js",
        "pkg/__pycache__/m.pyc",
        "README.md",
    )
    scanner = GitRepoScanner(SubprocessRunner(tmp_path), tmp_path)
    assert scanner.list_files() == ("README.md", "src/a.py", "src/b.py")


def test_walk_fallback_cap_is_deterministic(tmp_path: Path) -> None:
    """The cap stops the walk early yet always returns the same first files."""
    _write(tmp_path, *(f"d{i}/f{j}.py" for i in range(3) for j in range(3)))
    failing = FakeCommandRunner({LS_FILES: CommandResult(exit_code=128, stderr="not a repo")})
    first = GitRepoScanner(failing, tmp_path, max_files=4).list_files()
    again = GitRepoScanner(failing, tmp_path, max_files=4).list_files()
    assert first == again == ("d0/f0.py", "d0/f1.py", "d0/f2.py", "d1/f0.py")


def test_git_listing_is_complete_sorted_and_deduplicated(tmp_path: Path) -> None:
    """Every path git prints is kept: the walk's cap does not apply to a git listing."""
    listing = "c.py\0a.py\0b.py\0a.py\0"
    runner = FakeCommandRunner({LS_FILES: CommandResult(exit_code=0, stdout=listing)})
    files = GitRepoScanner(runner, tmp_path, max_files=2).list_files()
    assert files == ("a.py", "b.py", "c.py")
