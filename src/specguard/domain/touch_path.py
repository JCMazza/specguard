"""Declared file paths: the one spelling of a `touches` entry that every gate compares.

Pure string handling (posixpath), so the domain stays free of filesystem access.
"""

import posixpath
from collections.abc import Callable
from typing import Annotated

from pydantic import AfterValidator
from pydantic_core import PydanticCustomError

from specguard.domain.conventions import STATE_DIR

NOT_A_FILE_PATH = (
    "{entry} is not a project-relative file path: {reason}. Declare each file relative to "
    "the project root, like src/app.py."
)
# Why an entry is refused; the first reason that applies is reported. Each test is given
# the entry with '/' separators and no edge spaces, then the same text normalised.
_REFUSALS: tuple[tuple[str, Callable[[str, str], bool]], ...] = (
    # No file system stores a NUL in a name, so such an entry could never be satisfied.
    ("it contains a NUL character", lambda text, _: "\0" in text),
    ("it names no file", lambda _, path: path == "."),
    ("it spans several lines", lambda text, _: len(text.splitlines()) > 1),
    # A colon in second place is a Windows drive, in `C:\x` and in the drive-relative `C:x`;
    # a leading slash covers every UNC form too.
    ("it is absolute", lambda text, _: text.startswith("/") or text[1:2] == ":"),
    ("it leaves the project", lambda _, path: f"{path}/".startswith("../")),
    ("it names a directory", lambda text, _: text.endswith("/")),
    (
        f"it is inside {STATE_DIR}/, which holds specguard's own files",
        lambda _, path: f"{path}/".startswith(f"{STATE_DIR}/"),
    ),
)


def _project_relative(value: str) -> str:
    r"""Return value in the spelling git uses for a file: posix, relative to the project root.

    Backslashes become slashes, '.' and inner '..' segments collapse and edge spaces are
    dropped, so 'src\app.py', './src/app.py' and 'lib/../src/app.py' are all stored as
    'src/app.py'. Git reports changed files in exactly this form, which lets the gates
    compare a declared path with a changed one character for character.

    Raises:
        PydanticCustomError: The entry cannot name a file inside the project; the message
            quotes it and gives the reason.
    """
    text = value.strip().replace("\\", "/")
    path = posixpath.normpath(text)
    for reason, applies in _REFUSALS:
        if applies(text, path):
            raise PydanticCustomError(
                "touch_path", NOT_A_FILE_PATH, {"entry": repr(value), "reason": reason}
            )
    return path


TouchPath = Annotated[str, AfterValidator(_project_relative)]
