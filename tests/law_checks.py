"""AST detectors for the dependency laws: layer direction, pure domain, no `Any`."""

import ast

_BANNED_IN_DOMAIN = "typer fastmcp subprocess rich os pathlib io socket shutil tempfile"
DOMAIN_BANNED = frozenset(_BANNED_IN_DOMAIN.split())
# Which specguard layers each layer may import (adapters, the composition edge, may import all).
LAYER_DEPENDENCIES = {
    "domain": frozenset({"domain"}),
    "rules": frozenset({"domain", "rules"}),
    "services": frozenset({"domain", "services"}),
    "infrastructure": frozenset({"domain", "infrastructure"}),
}


def imported_modules(tree: ast.AST) -> list[str]:
    """Return every imported module name, as written."""
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    return names


def _annotations(tree: ast.AST) -> list[ast.expr]:
    """Return every parameter, return and variable annotation."""
    found: list[ast.expr] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.arg) and node.annotation is not None:
            found.append(node.annotation)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.returns:
            found.append(node.returns)
        elif isinstance(node, ast.AnnAssign):
            found.append(node.annotation)
    return found


def _names_any(node: ast.AST) -> bool:
    """Return True if node is `Any`, `x.Any`, or imports `Any` (aliased or not)."""
    if isinstance(node, ast.Name):
        return node.id == "Any"
    if isinstance(node, ast.Attribute):
        return node.attr == "Any"
    return isinstance(node, ast.ImportFrom) and any(a.name == "Any" for a in node.names)


def _forward_refs(node: ast.expr) -> list[str]:
    """Return string forward references in type positions only.

    `Annotated[T, *metadata]` contributes only T (metadata such as help texts is not a
    type), `Literal[...]` holds values not types, and call arguments are never types.
    """
    if isinstance(node, ast.Constant):
        return [node.value] if isinstance(node.value, str) else []
    if isinstance(node, ast.BinOp):  # X | Y
        return _forward_refs(node.left) + _forward_refs(node.right)
    if not isinstance(node, ast.Subscript) or _type_name(node.value) == "Literal":
        return []
    args = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
    args = args[:1] if _type_name(node.value) == "Annotated" else args
    return [ref for arg in args for ref in _forward_refs(arg)]


def _type_name(node: ast.expr) -> str:
    """Return a Name's id or an Attribute's attr ('' for anything else)."""
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else ""


def _mentions_any(reference: str) -> bool:
    """Return True if a forward-reference string parses and refers to Any."""
    try:
        return bool(any_usages(ast.parse(reference, mode="eval")))
    except SyntaxError:
        return False


def any_usages(tree: ast.AST) -> list[str]:
    """Find `Any` in code, in imports, and inside string (forward-reference) annotations."""
    found = [f"line {getattr(n, 'lineno', 0)}: Any" for n in ast.walk(tree) if _names_any(n)]
    refs = (ref for annotation in _annotations(tree) for ref in _forward_refs(annotation))
    return found + [f"string annotation {ref!r}" for ref in refs if _mentions_any(ref)]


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


def layer_violations(layer: str, tree: ast.AST) -> list[str]:
    """Find specguard imports that point against the dependency direction for layer."""
    allowed = LAYER_DEPENDENCIES.get(layer)
    if allowed is None:
        return []
    parts = (module.split(".") for module in imported_modules(tree))
    return [
        ".".join(p) for p in parts if p[0] == "specguard" and len(p) > 1 and p[1] not in allowed
    ]
