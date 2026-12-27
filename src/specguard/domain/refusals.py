"""What a refused document is told: each field with the message its validator wrote."""

from pydantic import ValidationError

# Pydantic puts this ahead of the text of every ValueError that a validator raises.
_RAISED = "Value error, "


def problems(exc: ValidationError) -> tuple[str, ...]:
    """Return "field.path: message" for each problem in exc, in the order it reports them.

    A problem with the document as a whole has no field and is its message alone.
    """
    return tuple(
        ": ".join(filter(None, (".".join(map(str, e["loc"])), e["msg"].removeprefix(_RAISED))))
        for e in exc.errors()
    )
