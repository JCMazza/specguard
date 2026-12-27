"""The lines of the assumption log: one JSON record each, and what to say about a bad one."""

from pydantic import ValidationError

from specguard.domain.conventions import ASSUMPTION_LOG
from specguard.domain.exceptions import SpecValidationError
from specguard.domain.models import Assumption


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


def parse_records(content: bytes) -> tuple[Assumption, ...]:
    """Return the record on every line of content that is not blank.

    Only LF ends a record. JSON leaves U+2028, U+2029 and U+0085 unescaped inside a text,
    and str.splitlines would cut the record at each of them. The lines stay bytes, so
    one that is not UTF-8 is reported as a corrupt line like any other.

    Raises:
        SpecValidationError: A line is corrupt (e.g. merge-conflict markers).
    """
    lines = enumerate(content.split(b"\n"), start=1)
    return tuple(_parse(number, line) for number, line in lines if line.strip())
