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
    f"cannot be read (deleted, binary, not UTF-8 or over {MAX_READ_BYTES // 1_000_000} MB)"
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
        changed = {normalize(path) for path in ctx.changed_files}
        scans = {path: self._scan(path, changed=path in changed) for path in declared}
        findings = [f"{path}: {item}" for path, found in scans.items() for item in found or ()]
        if findings:
            message = f"{len(findings)} finding(s) in declared files."
            return result(self.rule_id, RuleStatus.FAIL, message, findings)
        read = sum(found is not None for found in scans.values())
        message = f"No slop detected in {read} file(s): {_LOOKED_FOR}."
        return result(self.rule_id, RuleStatus.PASS, message)

    def _scan(self, path: str, *, changed: bool) -> list[str] | None:
        """Return the findings for one declared file, or None when it is not this gate's to judge.

        A file that cannot be read and is not part of the change (not created yet, say)
        is already failed by touched-files. One that changed and still cannot be read
        cannot be verified, so it fails here.
        """
        source = self._reader.read_source(path, MAX_READ_BYTES)
        if source is None:
            return [_UNREADABLE] if changed else None
        if not source.strip():
            return [] if posixpath.basename(path) in EMPTY_BY_CONVENTION else [_EMPTY]
        return findings_in(path, source)
