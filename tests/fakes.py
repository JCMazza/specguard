"""In-memory fakes for the repository port and for verification rules. No unittest.mock."""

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
        """Start with an optional active spec and optional project files."""
        self.active = active
        self.files: dict[str, str] = dict(files or {})
        self.logged: list[Assumption] = []

    def load_active(self) -> LoadedSpec:
        """Return the active spec or raise like the real repository."""
        if self.active is None:
            raise NoActiveSpecError("no active spec")
        return self.active

    def save_spec(self, spec_id: str, content: str) -> str:
        """Store content under specs/<id>.spec.yaml, refusing to overwrite."""
        path = f"specs/{spec_id}.spec.yaml"
        if path in self.files:
            raise SpecValidationError(f"{path} exists")
        self.files[path] = content
        return path

    def set_active(self, spec_path: str) -> None:
        """Parse the stored file with the real parser and make it active."""
        if spec_path not in self.files:
            raise SpecNotFoundError(spec_path)
        text = self.files[spec_path]
        spec = parse_spec(text, Path(spec_path).suffix, spec_path)
        self.active = LoadedSpec(spec=spec, path=spec_path, line_count=len(text.splitlines()))

    def read_file(self, rel_path: str) -> str | None:
        """Return a stored file or None."""
        return self.files.get(rel_path)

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
