"""In-memory fakes and builders for every port. No unittest.mock anywhere."""

from collections.abc import Sequence
from pathlib import Path

from specguard.domain.exceptions import NoActiveSpecError, SpecNotFoundError, SpecValidationError
from specguard.domain.models import (
    Assumption,
    CommandResult,
    LoadedSpec,
    RuleResult,
    RuleStatus,
    VerificationContext,
)
from specguard.infrastructure.spec_parser import parse_spec
from tests.builders import SPEC_PATH, make_ctx, make_loaded, make_spec

__all__ = [
    "SPEC_PATH",
    "ExplodingRule",
    "FakeChangeSet",
    "FakeCommandRunner",
    "FakeRepository",
    "StaticRule",
    "make_ctx",
    "make_loaded",
    "make_spec",
]


class FakeRepository:
    """Dict-backed SpecRepositoryPort."""

    def __init__(
        self, active: LoadedSpec | None = None, files: dict[str, str] | None = None
    ) -> None:
        self.active = active
        self.files: dict[str, str] = dict(files or {})
        self.logged: list[Assumption] = []

    def load_active(self) -> LoadedSpec:
        if self.active is None:
            raise NoActiveSpecError("no active spec")
        return self.active

    def save_spec(self, spec_id: str, content: str) -> str:
        path = f"specs/{spec_id}.spec.yaml"
        if path in self.files:
            raise SpecValidationError(f"{path} exists")
        self.files[path] = content
        return path

    def set_active(self, spec_path: str) -> None:
        if spec_path not in self.files:
            raise SpecNotFoundError(spec_path)
        text = self.files[spec_path]
        spec = parse_spec(text, Path(spec_path).suffix, spec_path)
        self.active = LoadedSpec(spec=spec, path=spec_path, line_count=len(text.splitlines()))

    def read_file(self, rel_path: str) -> str | None:
        return self.files.get(rel_path)

    def append_assumption(self, assumption: Assumption) -> None:
        self.logged.append(assumption)

    def list_assumptions(self) -> tuple[Assumption, ...]:
        return tuple(self.logged)


class FakeCommandRunner:
    """Returns scripted results keyed by argv and records every call."""

    def __init__(self, results: dict[tuple[str, ...], CommandResult] | None = None) -> None:
        self.results: dict[tuple[str, ...], CommandResult] = dict(results or {})
        self.calls: list[tuple[tuple[str, ...], float]] = []

    def run(self, argv: Sequence[str], timeout_s: float) -> CommandResult:
        self.calls.append((tuple(argv), timeout_s))
        return self.results.get(tuple(argv), CommandResult(exit_code=0))


class FakeChangeSet:
    """Returns a fixed change set and records requested base refs."""

    def __init__(self, files: Sequence[str] = ()) -> None:
        self.files = tuple(files)
        self.refs: list[str] = []

    def changed_files(self, base_ref: str) -> tuple[str, ...]:
        self.refs.append(base_ref)
        return self.files


class StaticRule:
    """A rule that returns a fixed status and records the contexts it saw."""

    def __init__(self, rule_id: str, status: RuleStatus = RuleStatus.PASS) -> None:
        self._rule_id = rule_id
        self._status = status
        self.seen: list[VerificationContext] = []

    @property
    def rule_id(self) -> str:
        return self._rule_id

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        self.seen.append(ctx)
        return RuleResult(rule_id=self._rule_id, status=self._status, message="static")


class ExplodingRule(StaticRule):
    """A rule whose evaluation raises, to prove the verifier fails closed."""

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        raise RuntimeError("boom")
