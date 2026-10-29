"""specguard: an agent-agnostic Spec-Driven Development referee."""

from importlib.metadata import version

# Single source of truth is pyproject.toml; read it from the installed metadata.
__version__ = version("specguard")
