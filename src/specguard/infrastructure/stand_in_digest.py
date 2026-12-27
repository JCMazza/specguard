"""The digest of a project path whose bytes are not read: a link, a directory, a shut file."""

import hashlib
from pathlib import Path

# Digest of a path that is taken to exist and whose bytes are not read: a directory (git
# lists a submodule as one path), a file the OS will not open, or a path anchored outside
# the project, which is not even looked up.
UNREAD = hashlib.sha256(b"specguard: exists, not read").hexdigest()


def stand_in_digest(path: Path) -> str | None:
    """Digest a path whose content was not read; None only when nothing is at the path.

    A link is digested by its own text, so pointing it elsewhere shows as a change.
    """
    if path.is_symlink():
        return hashlib.sha256(b"symlink:" + bytes(path.readlink())).hexdigest()
    return UNREAD if path.exists(follow_symlinks=False) else None
