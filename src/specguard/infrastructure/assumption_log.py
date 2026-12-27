"""Append-only JSON Lines log of agent assumptions."""

import logging
from pathlib import Path

from pydantic import ValidationError

from specguard.domain.conventions import STATE_DIR
from specguard.domain.exceptions import SpecValidationError
from specguard.domain.models import Assumption
from specguard.infrastructure.project_files import ProjectFiles

logger = logging.getLogger(__name__)

LOG_NAME = "assumptions.jsonl"


class AssumptionLog:
    """Stores one Assumption per line so concurrent appends never rewrite history."""

    def __init__(self, files: ProjectFiles) -> None:
        """Create the log.

        Args:
            files: Confined access to the project; the log and its directory are created
                under it on first append.
        """
        self._files = files

    def append(self, assumption: Assumption) -> None:
        """Append one assumption as a single JSON line.

        Raises:
            SpecValidationError: The log path leaves the project root through a symlink.
        """
        path = self._path()
        path.parent.mkdir(parents=True, exist_ok=True)
        # LF on every OS: the log is committed, and CRLF from Windows would churn its diffs.
        with path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(assumption.model_dump_json() + "\n")
        logger.info("Logged assumption for spec %s", assumption.spec_id)

    def read_all(self) -> tuple[Assumption, ...]:
        """Return every logged assumption in order, skipping blank lines.

        Raises:
            SpecValidationError: A line is corrupt (e.g. merge-conflict markers), or the
                log path leaves the project root through a symlink.
        """
        path = self._path()
        if not path.is_file():
            return ()
        lines = enumerate(path.read_text(encoding="utf-8").splitlines(), start=1)
        return tuple(self._parse(number, line) for number, line in lines if line.strip())

    def _path(self) -> Path:
        """Return the log's location; ProjectFiles refuses one a symlink takes out of the root."""
        return self._files.resolve(f"{STATE_DIR}/{LOG_NAME}")

    def _parse(self, number: int, line: str) -> Assumption:
        """Parse one JSON line, naming the file and line when it is corrupt."""
        try:
            return Assumption.model_validate_json(line)
        except ValidationError as exc:
            msg = (
                f"{LOG_NAME} line {number} is corrupt ({exc.error_count()} error(s)). "
                "Fix or remove that line; `merge=union` in .gitattributes avoids merge conflicts."
            )
            raise SpecValidationError(msg) from exc
