"""In-memory fakes for the repository port and for verification rules. No unittest.mock."""

import hashlib
from pathlib import Path

from specguard.domain.exceptions import NoActiveSpecError, SpecNotFoundError, SpecValidationError
from specguard.domain.models import Assumption, LoadedSpec
from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.infrastructure.spec_parser import parse_spec


class FakeRepository:
    """Dict-backed SpecRepositoryPort; `files` doubles as both specs and project files."""

    def __init__(
        self, active: LoadedSpec | None = None, files: dict[str, str] | None = None
    ) -> None:
        """Start with an optional pre-loaded active spec and optional project files."""
        self.active = active
        self.active_path: str | None = None
        self.files: dict[str, str] = dict(files or {})
        self.logged: list[Assumption] = []
        self.approval: str | None = None

    def load_active(self) -> LoadedSpec:
        """Return the preset spec, or load the pointed-to file, or raise like the real repo."""
        if self.active is not None:
            return self.active
        if self.active_path is None:
            raise NoActiveSpecError("no active spec")
        return self.load_spec(self.active_path)

    def load_spec(self, spec_path: str) -> LoadedSpec:
        """Parse a stored file with the real parser."""
        if spec_path not in self.files:
            raise SpecNotFoundError(spec_path)
        text = self.files[spec_path]
        spec = parse_spec(text, Path(spec_path).suffix, spec_path)
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        lines, chars = len(text.splitlines()), len(text)
        return LoadedSpec(
            spec=spec, path=spec_path, line_count=lines, char_count=chars, fingerprint=digest
        )

    def save_spec(self, spec_id: str, content: str) -> str:
        """Store content under specs/<id>.spec.yaml, refusing to overwrite."""
        path = f"specs/{spec_id}.spec.yaml"
        if path in self.files:
            raise SpecValidationError(f"{path} exists")
        self.files[path] = content
        return path

    def set_active(self, spec_path: str) -> None:
        """Move the pointer only, like the real repository; loading validates later."""
        if spec_path not in self.files:
            raise SpecNotFoundError(spec_path)
        self.active, self.active_path = None, spec_path

    def approve(self, fingerprint: str) -> None:
        """Remember the approved fingerprint."""
        self.approval = fingerprint

    def approved_fingerprint(self) -> str | None:
        """Return the remembered fingerprint."""
        return self.approval

    def read_file(self, rel_path: str) -> str | None:
        """Return a stored file or None."""
        return self.files.get(rel_path)

    def read_source(self, rel_path: str, max_bytes: int) -> str | None:
        """Return a stored file of at most max_bytes (UTF-8), or None."""
        text = self.files.get(rel_path)
        return text if text is not None and len(text.encode()) <= max_bytes else None

    def is_file(self, rel_path: str) -> bool:
        """Return True for a stored file, whatever its size."""
        return rel_path in self.files

    def append_assumption(self, assumption: Assumption) -> None:
        """Record an assumption in memory."""
        self.logged.append(assumption)

    def list_assumptions(self) -> tuple[Assumption, ...]:
        """Return recorded assumptions in order."""
        return tuple(self.logged)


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
