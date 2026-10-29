"""Spec lifecycle: initialise, activate, inspect, and log agent assumptions."""

import logging
from collections.abc import Callable, Sequence
from datetime import UTC, datetime

from pydantic import ValidationError

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.models import (
    MAX_SPEC_LINES,
    Assumption,
    AtomicSpec,
    Invariant,
    LoadedSpec,
)
from specguard.domain.ports import SpecRepositoryPort
from specguard.services.spec_template import render_spec_yaml

logger = logging.getLogger(__name__)

Clock = Callable[[], datetime]
DEFAULT_INTENT = "Describe the single observable behaviour this change delivers."


def _utc_now() -> datetime:
    return datetime.now(UTC)


class SpecService:
    """Use cases around atomic spec contracts. All I/O goes through the repository port."""

    def __init__(
        self,
        repo: SpecRepositoryPort,
        clock: Clock = _utc_now,
        max_lines: int = MAX_SPEC_LINES,
    ) -> None:
        self._repo = repo
        self._clock = clock
        self._max_lines = max_lines

    def init_spec(
        self, spec_id: str, title: str, touches: Sequence[str], check_cmd: str
    ) -> LoadedSpec:
        spec = self._build(spec_id, title, touches, check_cmd)
        content = render_spec_yaml(spec, self._max_lines)
        self._check_budget(len(content.splitlines()), spec_id)
        path = self._repo.save_spec(spec.id, content)
        return self.activate(path)

    def activate(self, spec_path: str) -> LoadedSpec:
        self._repo.set_active(spec_path)
        loaded = self._repo.load_active()
        self._check_budget(loaded.line_count, loaded.path)
        logger.info("Activated spec %s (%d lines)", loaded.spec.id, loaded.line_count)
        return loaded

    def active_spec(self) -> LoadedSpec:
        return self._repo.load_active()

    def log_assumption(self, text: str) -> Assumption:
        cleaned = text.strip()
        if not cleaned:
            msg = "Assumption text must not be empty."
            raise SpecValidationError(msg)
        spec_id = self._repo.load_active().spec.id
        assumption = Assumption(spec_id=spec_id, text=cleaned, logged_at=self._clock())
        self._repo.append_assumption(assumption)
        return assumption

    def active_assumptions(self) -> tuple[Assumption, ...]:
        return self.assumptions(self._repo.load_active().spec.id)

    def assumptions(self, spec_id: str | None = None) -> tuple[Assumption, ...]:
        logged = self._repo.list_assumptions()
        return tuple(a for a in logged if spec_id is None or a.spec_id == spec_id)

    def _build(
        self, spec_id: str, title: str, touches: Sequence[str], check_cmd: str
    ) -> AtomicSpec:
        try:
            invariant = Invariant(id="checks-pass", description="Checks pass.", command=check_cmd)
            return AtomicSpec(
                id=spec_id,
                title=title,
                intent=DEFAULT_INTENT,
                touches=tuple(touches),
                invariants=(invariant,),
            )
        except ValidationError as exc:
            first = exc.errors()[0]
            field = ".".join(map(str, first["loc"]))
            msg = f"Invalid spec '{spec_id}': {field}: {first['msg']}"
            raise SpecValidationError(msg) from exc

    def _check_budget(self, line_count: int, label: str) -> None:
        if line_count > self._max_lines:
            msg = f"Spec '{label}' is {line_count} lines; the limit is {self._max_lines}."
            raise SpecValidationError(msg)
