"""In-memory fakes for the repository port, locked files and rules. No unittest.mock."""

import hashlib
from collections.abc import Sequence
from pathlib import Path

from specguard.domain.exceptions import SpecNotFoundError, SpecValidationError
from specguard.domain.models import Assumption, LoadedSpec, LockedFile
from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.infrastructure.spec_parser import parse_spec

LOG_ERROR = ".specguard/assumptions.jsonl line 2 is corrupt (not valid JSON). Fix it."


class FakeRepository:
    """Dict-backed SpecRepositoryPort; `files` doubles as both specs and project files."""

    def __init__(
        self, files: dict[str, str] | None = None, preloaded: LoadedSpec | None = None
    ) -> None:
        """Start with optional project files and an optional spec served as it is."""
        self.root = "/project"
        self.files: dict[str, str] = dict(files or {})
        self.preloaded = preloaded
        self.logged: list[Assumption] = []

    def load_spec(self, spec_path: str) -> LoadedSpec:
        """Return the preloaded spec for its own path, else parse a stored file."""
        if self.preloaded is not None and spec_path == self.preloaded.path:
            return self.preloaded
        if spec_path not in self.files:
            raise SpecNotFoundError(spec_path)
        text = self.files[spec_path]
        spec = parse_spec(text, Path(spec_path).suffix, spec_path)
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        lines = len(text.splitlines())
        return LoadedSpec(spec=spec, path=spec_path, line_count=lines, fingerprint=digest)

    def save_spec(self, spec_id: str, content: str) -> str:
        """Store content under specs/<id>.spec.yaml, refusing to overwrite."""
        path = f"specs/{spec_id}.spec.yaml"
        if path in self.files:
            raise SpecValidationError(f"{path} exists")
        self.files[path] = content
        return path

    def discard_spec(self, spec_path: str) -> None:
        """Forget a stored spec."""
        self.files.pop(spec_path, None)

    def read_file(self, rel_path: str) -> str | None:
        """Return a stored file or None."""
        return self.files.get(rel_path)

    def read_source(self, rel_path: str, max_bytes: int) -> str | None:
        """Return a stored file of at most max_bytes (UTF-8), or None."""
        text = self.files.get(rel_path)
        return text if text is not None and len(text.encode()) <= max_bytes else None

    def append_assumption(self, assumption: Assumption) -> None:
        """Record an assumption in memory."""
        self.logged.append(assumption)

    def list_assumptions(self) -> tuple[Assumption, ...]:
        """Return recorded assumptions in order."""
        return tuple(self.logged)


class UnreadableLogRepository(FakeRepository):
    """A repository whose assumption log cannot be read, as with a merge-conflict marker in it."""

    def list_assumptions(self) -> tuple[Assumption, ...]:
        """Refuse with LOG_ERROR, as the real log does for a corrupt line."""
        raise SpecValidationError(LOG_ERROR)


class FakeLockedFiles:
    """LockedFilesPort that returns a fixed snapshot and records the patterns it was asked for."""

    def __init__(self, files: Sequence[LockedFile] = ()) -> None:
        """Configure the snapshot every call returns (default: no locked file)."""
        self.files = tuple(files)
        self.asked: list[tuple[str, ...]] = []

    def snapshot(self, patterns: Sequence[str]) -> tuple[LockedFile, ...]:
        """Record patterns and return the configured snapshot."""
        self.asked.append(tuple(patterns))
        return self.files


class StaticRule:
    """A rule that returns a fixed status and records the contexts it saw."""

    def __init__(self, rule_id: str, status: RuleStatus = RuleStatus.PASS) -> None:
        """Configure the id and the status every evaluation returns."""
        self._rule_id = rule_id
        self._status = status
        self.seen: list[VerificationContext] = []

    @property
    def rule_id(self) -> str:
        """Identifier shown in reports."""
        return self._rule_id

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Record ctx and return the configured status."""
        self.seen.append(ctx)
        return RuleResult(rule_id=self._rule_id, status=self._status, message="static")


class ExplodingRule(StaticRule):
    """A rule whose evaluation raises, to prove the verifier fails closed."""

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Always raise."""
        raise RuntimeError("boom")
