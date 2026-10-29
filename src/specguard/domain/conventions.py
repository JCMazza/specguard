"""Project layout conventions shared by every layer: where specguard keeps state, what is code."""

from fnmatch import fnmatch
from pathlib import PurePosixPath

# Spec ids and frame slugs: lowercase words joined by '-' or '_', safe as file names.
SLUG_PATTERN = r"^[a-z0-9][a-z0-9_-]*$"
STATE_DIR = ".specguard"
SPEC_DIR = "specs"
CONTRACT_PATTERNS = ("*.spec.yaml", "*.spec.yml", "*.spec.toml")
_CODE_SUFFIX_TEXT = (
    ".py .pyi .js .jsx .ts .tsx .go .rs .java .kt .rb .cs .swift .php .c .h .cpp .hpp"
)
CODE_SUFFIXES = frozenset(_CODE_SUFFIX_TEXT.split())


def is_code(path: str) -> bool:
    """Return True if path has a source-code suffix."""
    return PurePosixPath(path).suffix.lower() in CODE_SUFFIXES


def is_contract(path: str) -> bool:
    """Return True for spec contract files (x.spec.yaml / .yml / .toml)."""
    name = PurePosixPath(path).name
    return any(fnmatch(name, pattern) for pattern in CONTRACT_PATTERNS)


def is_state(path: str) -> bool:
    """Return True for files inside specguard's own state directory."""
    return path.startswith(f"{STATE_DIR}/")
