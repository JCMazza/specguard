"""Domain-specific exceptions.

Adapters catch SpecGuardError and translate it into user-facing output; anything
else is a bug and is allowed to surface with a traceback.
"""


class SpecGuardError(Exception):
    """Base class for every expected specguard failure."""


class SpecNotFoundError(SpecGuardError):
    """A referenced spec file does not exist."""


class SpecValidationError(SpecGuardError):
    """A spec failed schema or contract validation."""


class DirtyTreeError(SpecValidationError):
    """A new spec was refused because of uncommitted changes."""


class NoActiveSpecError(SpecGuardError):
    """No spec has been marked active in this project."""


class CommandExecutionError(SpecGuardError):
    """An external command (e.g. git) could not produce the data we need."""


class StateError(SpecGuardError):
    """The per-user state (active spec, approvals) could not be read or written."""
