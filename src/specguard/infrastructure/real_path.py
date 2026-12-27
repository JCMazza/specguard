"""Where a path really leads, once every symbolic link on the way is followed."""

import os
from pathlib import Path


def real_path(path: Path) -> Path:
    """Follow symbolic links as Path.resolve() does, on every Python version alike.

    On Python 3.12 resolve() raises RuntimeError for a link that leads back to itself.
    realpath returns such a link as it is, and reading through it then fails like any
    other unreadable file.
    """
    return Path(os.path.realpath(path))
