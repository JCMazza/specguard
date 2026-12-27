"""The digest of a project path whose bytes are not read: a link, a directory, a shut file."""

import hashlib
from collections.abc import Callable
from pathlib import Path

# Digest of a path that is taken to exist and whose bytes are not read: a directory (git
# lists a submodule as one path), a path the OS will not open or look up, or one anchored
# outside the project, which is not even looked up.
UNREAD = hashlib.sha256(b"specguard: exists, not read").hexdigest()


def stand_in_digest(path: Path, read_link: Callable[[Path], Path] = Path.readlink) -> str | None:
    """Digest a path whose content was not read; None only when nothing is at the path.

    A link is digested by its own text, so pointing it elsewhere shows as a change.

    Args:
        path: The path as the project lists it, links not followed.
        read_link: Returns where a link points, or raises the OSError that says why not.
    """
    try:
        target = read_link(path)
    except (FileNotFoundError, NotADirectoryError, ValueError):
        # ValueError is Python's answer to a NUL, which no path on any OS can hold.
        return None
    except OSError:
        # Not a link, or a path the OS refuses to look up. Both count as existing: a
        # snapshot must not lose a file because its directory was shut.
        return UNREAD
    return hashlib.sha256(b"symlink:" + bytes(target)).hexdigest()
