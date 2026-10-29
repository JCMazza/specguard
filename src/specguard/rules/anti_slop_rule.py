"""Scans touched files for lazy implementations: markers, stubs, NotImplementedError."""

from collections.abc import Callable
from pathlib import PurePosixPath
from tokenize import TokenError

from specguard.domain.ports import SpecRepositoryPort
from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.rules.slop_detectors import (
    markdown_markers,
    python_comment_markers,
    python_stubs,
    text_markers,
)

Detector = Callable[[str], list[str]]


def _scan_python(source: str) -> list[str]:
    """Run the AST stub detector and the comment-marker detector on Python source."""
    try:
        return python_stubs(source) + python_comment_markers(source)
    except (SyntaxError, ValueError, TokenError) as exc:
        # Unparseable code is itself a sign of unfinished work, so report, don't crash.
        return [f"unparseable Python: {exc}"]


# Strategy table keyed by file suffix; anything unlisted gets the plain-text scan.
_DETECTORS: dict[str, Detector] = {
    ".py": _scan_python,
    ".pyi": _scan_python,
    ".md": markdown_markers,
    ".markdown": markdown_markers,
}


class AntiSlopRule:
    """Fails when any declared file contains unfinished-work signals."""

    def __init__(self, repo: SpecRepositoryPort) -> None:
        """Create the rule.

        Args:
            repo: Reads the contents of declared files.
        """
        self._repo = repo

    @property
    def rule_id(self) -> str:
        """Identifier shown in reports."""
        return "anti-slop"

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Scan every declared file and collect findings prefixed with its path."""
        findings = [f for path in ctx.loaded.spec.touches for f in self._scan(path)]
        if findings:
            return RuleResult(
                rule_id=self.rule_id,
                status=RuleStatus.FAIL,
                message=f"{len(findings)} unfinished-work signal(s) found.",
                findings=tuple(findings),
            )
        return RuleResult(rule_id=self.rule_id, status=RuleStatus.PASS, message="No slop detected.")

    def _scan(self, path: str) -> list[str]:
        """Scan one file; a declared file that cannot be read cannot be verified, so it fails."""
        source = self._repo.read_file(path)
        if source is None:
            return [f"{path}: cannot be read (deleted, binary, not UTF-8 or outside the project)"]
        detector = _DETECTORS.get(PurePosixPath(path).suffix, text_markers)
        return [f"{path}: {finding}" for finding in detector(source)]
