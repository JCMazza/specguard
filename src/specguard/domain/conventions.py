"""Project layout conventions shared by every layer: where specguard keeps state, what is code.

Pure string handling (posixpath), so the domain stays free of filesystem access.
"""

import posixpath
from fnmatch import fnmatchcase

# Spec ids and frame slugs: lowercase words joined by '-' or '_', safe as file names.
SLUG_PATTERN = r"^[a-z0-9][a-z0-9_-]*$"
STATE_DIR = ".specguard"
# The one file specguard writes inside a project. Approvals and the active-spec pointer
# are kept per user, outside it.
ASSUMPTION_LOG = f"{STATE_DIR}/assumptions.jsonl"
SPEC_DIR = "specs"
CONTRACT_PATTERNS = ("*.spec.yaml", "*.spec.yml", "*.spec.toml")
MAX_SPEC_LINES = 50
# Fifty lines of eighty characters: a spec cannot hide an essay on one long line.
MAX_SPEC_CHARS = MAX_SPEC_LINES * 80
_CODE_SUFFIX_TEXT = (
    ".py .pyi .js .jsx .mjs .cjs .ts .tsx .mts .cts .go .rs .java .kt .rb .cs .swift .php "
    ".c .h .cc .hh .cpp .hpp .cxx"
)
CODE_SUFFIXES = frozenset(_CODE_SUFFIX_TEXT.split())


def is_code(path: str) -> bool:
    """Return True if path has a source-code suffix."""
    return posixpath.splitext(path)[1].lower() in CODE_SUFFIXES


def is_contract(path: str) -> bool:
    """Return True for spec contract files (x.spec.yaml / .yml / .toml), in any letter case.

    The spec loader accepts these suffixes in any case. fnmatch would fold case on
    Windows only, so the name is lowered here and compared exactly on every OS.
    """
    name = posixpath.basename(path).lower()
    return any(fnmatchcase(name, pattern) for pattern in CONTRACT_PATTERNS)


def is_filed_contract(path: str, beside: str = SPEC_DIR) -> bool:
    """Return True for a spec contract file that lies where specs are kept.

    That is SPEC_DIR with every folder below it, where `init` writes, and the folder
    `beside`, which holds the spec in force when `use` activated it from elsewhere.
    Anywhere else the name proves nothing: a data file called x.spec.yaml among the
    sources is work like any other file.

    Args:
        path: A file as git reports it.
        beside: Folder of the spec being created or checked, '' for the project root.
    """
    folder = posixpath.dirname(path)
    return is_contract(path) and (folder == beside or f"{folder}/".startswith(f"{SPEC_DIR}/"))


def is_state(path: str) -> bool:
    """Return True for files inside specguard's own state directory.

    The directory is reserved: nothing in it is offered or accepted as a file to work on.
    Of its files only ASSUMPTION_LOG is bookkeeping to init and check; every other one
    counts as work, whatever its name.
    """
    return path.startswith(f"{STATE_DIR}/")
