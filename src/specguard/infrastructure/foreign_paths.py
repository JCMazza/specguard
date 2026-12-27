"""Paths that lead out of the project by their text alone, told without a lookup."""

from collections.abc import Iterable
from pathlib import PurePath


def is_foreign(roots: Iterable[PurePath], rel_path: str) -> bool:
    """Return True when rel_path, by its text alone, is anchored outside every root.

    Joining a root with an absolute path, a path on another drive or a UNC path gives
    that path back, no longer under the root. Asking the filesystem about it would
    already be too much: on Windows, looking up a UNC path contacts the host it names.
    A relative path stays under the root it is joined to, wherever its '..' segments
    lead; only the filesystem can tell.

    Args:
        roots: Every spelling of the project root an absolute path may use.
        rel_path: The path as it was written.
    """
    return not any((root / rel_path).is_relative_to(root) for root in roots)
