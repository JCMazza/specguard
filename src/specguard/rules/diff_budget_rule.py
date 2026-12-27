"""Caps how large a change may be, keeping each spec's implementation reviewable."""

from collections.abc import Sequence

from specguard.domain.ports import SourceReaderPort
from specguard.domain.results import FileChange, RuleResult, RuleStatus, VerificationContext
from specguard.rules.paths import is_bookkeeping
from specguard.rules.result import result

NESTED_REPOSITORY = (
    "{path}: has its own .git, so its files are not listed; gitignore it or move it out"
)


def _is_nested_repository(change: FileChange) -> bool:
    """Git lists an untracked directory that has its own `.git` as one path ending in '/'."""
    return change.untracked and change.path.endswith("/")


def _breaches(limits: Sequence[tuple[str, int, int | None]]) -> list[str]:
    """Describe every declared limit that the measured value exceeds."""
    return [
        f"{label}: {actual} > {cap}"
        for label, actual, cap in limits
        if cap is not None and actual > cap
    ]


class DiffBudgetRule:
    """Fails when changed files or changed lines exceed the spec's policy limits."""

    def __init__(self, reader: SourceReaderPort) -> None:
        """Create the rule.

        Args:
            reader: Reads the files git reports no line counts for.
        """
        self._reader = reader

    @property
    def rule_id(self) -> str:
        """Identifier shown in reports."""
        return "diff-budget"

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Measure the diff (minus bookkeeping files) against the declared limits."""
        policy = ctx.loaded.spec.policy
        counted = [c for c in ctx.diff if not is_bookkeeping(c.path, ctx.loaded.path)]
        files, lines = len(counted), sum(self._size(c) for c in counted)
        limits = (
            ("changed files", files, policy.max_changed_files),
            ("changed lines", lines, policy.max_diff_lines),
        )
        summary = f"{files} file(s), {lines} line(s)"
        if all(cap is None for _, _, cap in limits):
            return result(self.rule_id, RuleStatus.PASS, f"No budget declared ({summary}).", [])
        nested = [c.path for c in counted if _is_nested_repository(c)]
        problems = [NESTED_REPOSITORY.format(path=path) for path in nested] + _breaches(limits)
        if problems:
            verdict = "cannot be measured" if nested else "exceeds budget"
            return result(self.rule_id, RuleStatus.FAIL, f"Diff {verdict} ({summary}).", problems)
        return result(self.rule_id, RuleStatus.PASS, f"Within budget ({summary}).", [])

    def _size(self, change: FileChange) -> int:
        """Lines changed; a file git gave no counts for counts every line it contains."""
        if not (change.untracked or change.binary):
            return change.added + change.deleted
        text = self._reader.read_file(change.path)
        return len(text.splitlines()) if text is not None else 0
