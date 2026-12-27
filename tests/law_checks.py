"""Detectors for the dependency laws: layer direction and a pure domain."""

import ast
from pathlib import Path

# Import roots the pure domain may use: itself, its model library, and standard-library
# modules that do no I/O. Anything else has to be argued onto this list. pydantic_core is
# the model library's own core: a validator's custom error comes from nowhere else.
_ALLOWED_IN_DOMAIN = (
    "specguard pydantic pydantic_core typing abc enum datetime collections shlex posixpath fnmatch"
)
DOMAIN_ALLOWED = frozenset(_ALLOWED_IN_DOMAIN.split())
# Names an allowed module exports that still depend on the host: both apply os.path.normcase,
# so they ignore case on Windows only.
HOST_DEPENDENT = frozenset({"fnmatch.fnmatch", "fnmatch.filter"})
LAYERS = frozenset({"domain", "rules", "services", "infrastructure", "adapters"})
# What a constrained layer may import from the package root itself: the version, a string.
ROOT_NAMES = frozenset({"__version__"})
# All of specguard that each layer may import. Adapters as a whole may import every layer
# (wiring.py is the composition root), but the entry adapters only translate a command line
# or an MCP call into a service call, so they reach rules and infrastructure through it.
LAYER_DEPENDENCIES = {
    "domain": frozenset({"domain"}),
    "rules": frozenset({"domain", "rules"}),
    "services": frozenset({"domain", "services"}),
    "infrastructure": frozenset({"domain", "infrastructure"}),
    "entry-adapters": frozenset({"domain", "services", "adapters"}),
}


def _from_import(node: ast.ImportFrom) -> list[str]:
    """Return the modules a from-import reaches, relative ones keeping their leading dots.

    `from specguard import x` and `from .. import x` name only a package, so the layer is
    among the imported names.
    """
    module = "." * node.level + (node.module or "")
    if node.module is None:
        return [module + alias.name for alias in node.names]
    if module == "specguard":
        return [f"specguard.{alias.name}" for alias in node.names]
    return [module]


def imported_modules(tree: ast.AST) -> list[str]:
    """Return every imported module name."""
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names += _from_import(node)
    return names


def _dotted_names(tree: ast.AST) -> set[str]:
    """Return `module.name` for every from-import and every `name.attribute` expression."""
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            found |= {f"{node.module}.{alias.name}" for alias in node.names}
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            found.add(f"{node.value.id}.{node.attr}")
    return found


def _open_calls(tree: ast.AST) -> list[int]:
    """Return the line of every call to the open() builtin."""
    calls = (node for node in ast.walk(tree) if isinstance(node, ast.Call))
    return [c.lineno for c in calls if isinstance(c.func, ast.Name) and c.func.id == "open"]


def domain_violations(tree: ast.AST) -> list[str]:
    """Find what the pure domain must not use.

    That is an import outside DOMAIN_ALLOWED, a HOST_DEPENDENT name, or a call to open().
    """
    modules = [m for m in imported_modules(tree) if m.split(".")[0] not in DOMAIN_ALLOWED]
    names = sorted(HOST_DEPENDENT & _dotted_names(tree))
    return [
        *(f"import {module}: not in DOMAIN_ALLOWED" for module in modules),
        *(f"{name}: depends on the host OS" for name in names),
        *(f"line {line}: open()" for line in _open_calls(tree)),
    ]


def _crosses(module: str, allowed: frozenset[str]) -> bool:
    """Return True for a relative import, or for anything in specguard that is not allowed."""
    parts = module.split(".")
    inside = parts[0] == "specguard" and len(parts) > 1
    return parts[0] == "" or (inside and parts[1] not in allowed | ROOT_NAMES)


def layer_violations(layer: str, tree: ast.AST) -> list[str]:
    """Find the imports that reach outside what layer may depend on.

    The table is an allowlist, so a specguard module that is no layer at all counts too.
    A relative import always counts: the layer it reaches cannot be read from the
    statement, so constrained layers spell their imports in full.
    """
    allowed = LAYER_DEPENDENCIES.get(layer)
    if allowed is None:
        return []
    return [module for module in imported_modules(tree) if _crosses(module, allowed)]


def unplaced_modules(package: Path) -> list[str]:
    """Return the names on which a package directory and the layer table disagree.

    Every module and every directory can be imported, a directory even without an
    `__init__.py` (as a namespace package), so each needs a place in the table.
    """
    modules = {path.stem for path in package.glob("*.py")} - {"__init__"}
    directories = {path.name for path in package.iterdir() if path.is_dir()} - {"__pycache__"}
    return sorted((modules | directories) ^ LAYERS)
