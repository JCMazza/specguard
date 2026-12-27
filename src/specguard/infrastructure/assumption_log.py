"""Append-only JSON Lines log of agent assumptions."""

import logging
from pathlib import Path

from specguard.domain.conventions import ASSUMPTION_LOG, STATE_DIR
from specguard.domain.exceptions import SpecValidationError
from specguard.domain.models import Assumption
from specguard.infrastructure.assumption_records import parse_records
from specguard.infrastructure.project_files import ProjectFiles

logger = logging.getLogger(__name__)


def _content(path: Path) -> bytes:
    """Return the log's bytes, or none when the log does not exist yet.

    Raises:
        SpecValidationError: Something is there that cannot be read as a file.
    """
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return b""
    except OSError as exc:
        msg = (
            f"{ASSUMPTION_LOG} cannot be read ({type(exc).__name__}). "
            "Make it a regular file that you may read, or remove it."
        )
        raise SpecValidationError(msg) from exc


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
            SpecValidationError: A line already in the log is corrupt, the log cannot
                be read, or the log or its directory is a symbolic link.
        """
        path = self._path()
        content = _content(path)
        parse_records(content)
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
            SpecValidationError: A line is corrupt (e.g. merge-conflict markers), the log
                cannot be read, or the log or its directory is a symbolic link.
        """
        return parse_records(_content(self._path()))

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
