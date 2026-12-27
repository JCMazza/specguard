"""Scans the files a spec declares for unfinished work: markers, placeholders and stubs."""

import posixpath

from specguard.domain.ports import SourceReaderPort
from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.rules.file_detectors import findings_in
from specguard.rules.limits import MAX_READ_BYTES
from specguard.rules.paths import normalize
from specguard.rules.result import result

# Marker files that are empty by convention; any other empty declared file holds no work.
EMPTY_BY_CONVENTION = frozenset({"__init__.py", "py.typed", ".gitkeep"})
_EMPTY = "is empty; write its content or remove it from touches"
_UNREADABLE = (
    f"cannot be read (binary, not UTF-8, over {MAX_READ_BYTES // 1_000_000} MB"
    " or a link out of the project)"
)
_LOOKED_FOR = "marker words and placeholder idioms in any text, stub bodies in Python only"


class AntiSlopRule:
    """Fails when a declared file holds unfinished work, is empty or cannot be verified."""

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
        """Scan each declared file once and collect findings prefixed with its path."""
        declared = dict.fromkeys(normalize(path) for path in ctx.loaded.spec.touches)
        scans = {path: self._scan(path) for path in declared}
        findings = [f"{path}: {item}" for path, found in scans.items() for item in found or ()]
        if findings:
            message = f"{len(findings)} finding(s) in declared files."
            return result(self.rule_id, RuleStatus.FAIL, message, findings)
        read = sum(found is not None for found in scans.values())
        message = f"No slop detected in {read} file(s): {_LOOKED_FOR}."
        return result(self.rule_id, RuleStatus.PASS, message)

    def _scan(self, path: str) -> list[str] | None:
        """Return the findings for one declared file, or None when there is no file to judge.

        A declared path with no file behind it was not created yet or was deleted by the
        change; touched-files says which. A file that is there but cannot be read cannot
        be verified, so it fails here.
        """
        source = self._reader.read_source(path, MAX_READ_BYTES)
        if source is None:
            return [_UNREADABLE] if self._reader.is_file(path) else None
        if not source.strip():
            return [] if posixpath.basename(path) in EMPTY_BY_CONVENTION else [_EMPTY]
        return findings_in(path, source)
