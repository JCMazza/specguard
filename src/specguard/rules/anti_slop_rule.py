"""Scans touched files for lazy implementations: markers, stubs, NotImplementedError."""

from collections.abc import Callable
from pathlib import PurePosixPath
from tokenize import TokenError

from specguard.domain.ports import SourceReaderPort
from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.rules.markdown_markers import markdown_markers
from specguard.rules.slop_detectors import python_comment_markers, python_stubs, text_markers

Detector = Callable[[str], list[str]]


def _guarded(detector: Detector) -> Detector:
    """Report unparseable code as a finding instead of crashing (it is unfinished work too)."""

    def scan(source: str) -> list[str]:
        """Run detector, converting parse errors into a single finding."""
        try:
            return detector(source)
        except (SyntaxError, ValueError, TokenError) as exc:
            return [f"unparseable Python: {exc}"]

    return scan


def _python_findings(source: str) -> list[str]:
    """Stub bodies and NotImplementedError raises, then marker comments."""
    return python_stubs(source) + python_comment_markers(source)


# Strategy table keyed by file suffix; anything unlisted gets the plain-text scan.
# .pyi files are declarations only, so placeholder bodies are expected there.
_DETECTORS: dict[str, Detector] = {
    ".py": _guarded(_python_findings),
    ".pyi": _guarded(python_comment_markers),
    ".md": markdown_markers,
    ".markdown": markdown_markers,
}


class AntiSlopRule:
    """Fails when any declared file contains unfinished-work signals."""

    def __init__(self, reader: SourceReaderPort) -> None:
        """Create the rule.

        Args:
            reader: Reads the contents of declared files.
        """
        self._reader = reader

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
        source = self._reader.read_file(path)
        if source is None:
            return [f"{path}: cannot be read (deleted, binary, not UTF-8 or outside the project)"]
        detector = _DETECTORS.get(PurePosixPath(path).suffix, text_markers)
        return [f"{path}: {finding}" for finding in detector(source)]
