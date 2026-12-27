"""Append-only JSON Lines log of agent assumptions."""

import logging
from pathlib import Path

from pydantic import ValidationError

from specguard.domain.conventions import ASSUMPTION_LOG, STATE_DIR
from specguard.domain.exceptions import SpecValidationError
from specguard.domain.models import Assumption
from specguard.infrastructure.project_files import ProjectFiles

logger = logging.getLogger(__name__)


def _reason(error: ValidationError) -> str:
    """Say what is wrong with a line, from the first thing its validation reported."""
    first = error.errors()[0]
    if first["type"] == "json_invalid":
        # Pydantic's own text counts lines and columns within the one line it was given.
        return "not valid JSON"
    return ": ".join([*(str(part) for part in first["loc"]), first["msg"]])


def _parse(number: int, line: bytes) -> Assumption:
    """Parse one JSON line, naming the file, the line and the reason when it is corrupt."""
    try:
        return Assumption.model_validate_json(line)
    except ValidationError as exc:
        msg = (
            f"{ASSUMPTION_LOG} line {number} is corrupt ({_reason(exc)}). "
            "Fix or remove that line; `merge=union` in .gitattributes avoids merge conflicts."
        )
        raise SpecValidationError(msg) from exc


def _records(content: bytes) -> tuple[Assumption, ...]:
    """Return the record on every line of content that is not blank.

    Only LF ends a record. JSON leaves U+2028, U+2029 and U+0085 unescaped inside a text,
    and str.splitlines would cut the record at each of them. The lines stay bytes, so
    one that is not UTF-8 is reported as a corrupt line like any other.

    Raises:
        SpecValidationError: A line is corrupt (e.g. merge-conflict markers).
    """
    lines = enumerate(content.split(b"\n"), start=1)
    return tuple(_parse(number, line) for number, line in lines if line.strip())


def _content(path: Path) -> bytes:
    """Return the log's bytes, or none when the log does not exist yet."""
    return path.read_bytes() if path.is_file() else b""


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
        """Append one assumption as a single JSON line of its own.

        The lines already in the log are validated first, so a corrupt log is reported
        before anything is added to it.

        Raises:
            SpecValidationError: A line already in the log is corrupt, or the log or its
                directory is a symbolic link.
        """
        path = self._path()
        content = _content(path)
        _records(content)
        path.parent.mkdir(parents=True, exist_ok=True)
        # A log saved by hand may lack its final newline; the record must not join that line.
        lead = "" if content.endswith(b"\n") or not content else "\n"
        # LF on every OS: the log is committed, and CRLF from Windows would churn its diffs.
        with path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(f"{lead}{assumption.model_dump_json()}\n")
        logger.info("Logged assumption for spec %s", assumption.spec_id)

    def read_all(self) -> tuple[Assumption, ...]:
        """Return every logged assumption in file order, skipping blank lines.

        Raises:
            SpecValidationError: A line is corrupt (e.g. merge-conflict markers), or the
                log or its directory is a symbolic link.
        """
        return _records(_content(self._path()))

    def _path(self) -> Path:
        """Return the log's location, refusing a log or log directory that is a symbolic link.

        A link that stays inside the project is refused too: an append through it would
        put agent-written text into whatever it points at, such as a git hook.
        """
        for linked in (STATE_DIR, ASSUMPTION_LOG):
            if (self._files.root / linked).is_symlink():
                msg = (
                    f"'{linked}' is a symbolic link; specguard keeps its assumption log "
                    "only in a regular file in a real directory. Remove the link."
                )
                raise SpecValidationError(msg)
        return self._files.resolve(ASSUMPTION_LOG)
