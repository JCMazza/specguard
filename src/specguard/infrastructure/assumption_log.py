"""Append-only JSON Lines log of agent assumptions."""

import logging
from pathlib import Path

from specguard.domain.models import Assumption

logger = logging.getLogger(__name__)


class AssumptionLog:
    """Stores one Assumption per line so concurrent appends never rewrite history."""

    def __init__(self, path: Path) -> None:
        """Create the log.

        Args:
            path: The .jsonl file; it and its directory are created on first append.
        """
        self._path = path

    def append(self, assumption: Assumption) -> None:
        """Append one assumption as a single JSON line."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(assumption.model_dump_json() + "\n")
        logger.info("Logged assumption for spec %s", assumption.spec_id)

    def read_all(self) -> tuple[Assumption, ...]:
        """Return every logged assumption in order, skipping blank lines."""
        if not self._path.is_file():
            return ()
        lines = self._path.read_text(encoding="utf-8").splitlines()
        return tuple(Assumption.model_validate_json(line) for line in lines if line.strip())
