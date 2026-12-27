"""Declared files that changed without a change to their code."""

from dataclasses import dataclass


@dataclass(frozen=True)
class SlightChanges:
    """Findings, each a path and what changed in it, by what the change is worth.

    Attributes:
        layout: Files that are as good as untouched.
        cosmetic: Files changed only in ways that are seldom, but can be, the whole task.
    """

    layout: tuple[str, ...] = ()
    cosmetic: tuple[str, ...] = ()
