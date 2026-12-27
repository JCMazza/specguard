"""In-memory fake for the base-commit reader, and comparisons built on it. No unittest.mock."""

from specguard.rules.base_comparison import BaseComparison
from tests.fake_runners import HEAD_SHA
from tests.fakes import FakeRepository


class FakeBase:
    """Dict-backed BaseReaderPort that knows one commit, HEAD_SHA."""

    def __init__(self, files: dict[str, str] | None = None) -> None:
        """Start with the files that commit holds."""
        self.files = dict(files or {})

    def read_at(self, commit: str, rel_path: str) -> str | None:
        """Return a file of HEAD_SHA, or None."""
        return self.files.get(rel_path) if commit == HEAD_SHA else None


def comparison(
    now: dict[str, str] | None = None, base: dict[str, str] | None = None
) -> BaseComparison:
    """Compare the files of now with those of base."""
    return BaseComparison(FakeRepository(files=now), FakeBase(base))


# For tests about paths alone: with no text to read, every change counts as work.
UNCOMPARED = comparison()
