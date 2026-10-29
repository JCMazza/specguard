"""Domain-specific exceptions. Adapters translate these into user-facing output."""


class SpecGuardError(Exception):
    """Base class for every expected specguard failure."""


class SpecNotFoundError(SpecGuardError):
    """A referenced spec file does not exist."""


class SpecValidationError(SpecGuardError):
    """A spec failed schema or contract validation."""


class NoActiveSpecError(SpecGuardError):
    """No spec has been marked active in this project."""


class CommandExecutionError(SpecGuardError):
    """An external command could not be executed at all."""
