"""Scans touched files for lazy implementations: markers, stubs, NotImplementedError."""

from collections.abc import Callable

from specguard.domain.models import RuleResult, RuleStatus, VerificationContext
from specguard.domain.ports import SpecRepositoryPort
from specguard.rules.slop_detectors import python_comment_markers, python_stubs, text_markers

Detector = Callable[[str], list[str]]


def _scan_python(source: str) -> list[str]:
    try:
        return python_comment_markers(source) + python_stubs(source)
    except (SyntaxError, ValueError) as exc:
        return [f"unparseable Python: {exc}"]


_DETECTORS: dict[str, Detector] = {".py": _scan_python, ".pyi": _scan_python}


class AntiSlopRule:
    """Fails when any declared file contains unfinished-work signals."""

    def __init__(self, repo: SpecRepositoryPort) -> None:
        self._repo = repo

    @property
    def rule_id(self) -> str:
        return "anti-slop"

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        findings = [f for path in ctx.loaded.spec.touches for f in self._scan(path)]
        if findings:
            return RuleResult(
                rule_id=self.rule_id,
                status=RuleStatus.FAIL,
                message=f"{len(findings)} unfinished-work signal(s) found.",
                findings=tuple(findings),
            )
        return RuleResult(
            rule_id=self.rule_id, status=RuleStatus.PASS, message="No slop detected."
        )

    def _scan(self, path: str) -> list[str]:
        source = self._repo.read_file(path)
        if source is None:
            return []
        suffix = path[path.rfind(".") :] if "." in path else ""
        detector = _DETECTORS.get(suffix, text_markers)
        return [f"{path}: {finding}" for finding in detector(source)]
