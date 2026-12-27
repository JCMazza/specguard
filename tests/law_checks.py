"""AST detectors for the dependency laws: layer direction and a pure domain."""

import ast

_BANNED_IN_DOMAIN = "typer fastmcp subprocess rich os pathlib io socket shutil tempfile"
DOMAIN_BANNED = frozenset(_BANNED_IN_DOMAIN.split())
LAYERS = frozenset({"domain", "rules", "services", "infrastructure", "adapters"})
# Which layers each layer may import. Adapters as a whole may import every layer (wiring.py
# is the composition root), but the entry adapters only translate a command line or an MCP
# call into a service call, so they reach rules and infrastructure through it.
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


def domain_violations(tree: ast.AST) -> list[str]:
    """Find I/O or framework imports and open() calls, which the pure domain must not use."""
    found = [m for m in imported_modules(tree) if m.split(".")[0] in DOMAIN_BANNED]
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "open"
        ):
            found.append(f"line {node.lineno}: open()")
    return found


def _crosses(module: str, allowed: frozenset[str]) -> bool:
    """Return True for a relative import, or a specguard layer that is not allowed."""
    parts = module.split(".")
    inside = parts[0] == "specguard" and len(parts) > 1
    return parts[0] == "" or (inside and parts[1] in LAYERS - allowed)


def layer_violations(layer: str, tree: ast.AST) -> list[str]:
    """Find imports that point against the dependency direction for layer.

    A relative import always counts: the layer it reaches cannot be read from the
    statement, so constrained layers spell their imports in full.
    """
    allowed = LAYER_DEPENDENCIES.get(layer)
    if allowed is None:
        return []
    return [module for module in imported_modules(tree) if _crosses(module, allowed)]
