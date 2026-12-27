"""AST detectors for the code-shape laws: placeholders, elif chains, runtime patching."""

import ast

MAX_ELIFS = 2


def placeholder_violations(tree: ast.AST) -> list[str]:
    """Find `pass` statements and bare `...` expressions anywhere."""
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Pass):
            found.append(f"line {node.lineno}: pass")
        elif (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and node.value.value is Ellipsis
        ):
            found.append(f"line {node.lineno}: ...")
    return found


def _elif_depth(node: ast.If) -> int:
    """Count the elif branches chained below an if statement."""
    depth, current = 0, node
    while len(current.orelse) == 1 and isinstance(current.orelse[0], ast.If):
        depth, current = depth + 1, current.orelse[0]
    return depth


def elif_chain_violations(tree: ast.AST) -> list[str]:
    """Find if/elif chains with more than MAX_ELIFS elif branches (use a strategy table)."""
    return [
        f"line {node.lineno}: {_elif_depth(node)} elif branches"
        for node in ast.walk(tree)
        if isinstance(node, ast.If) and _elif_depth(node) > MAX_ELIFS
    ]


def _imported_names(tree: ast.AST) -> set[str]:
    """Return the local names that import statements bind."""
    imports = [n for n in ast.walk(tree) if isinstance(n, ast.Import | ast.ImportFrom)]
    return {(a.asname or a.name).split(".")[0] for node in imports for a in node.names}


def _owner(target: ast.Attribute | ast.Subscript) -> str:
    """Return the name an attribute or item chain hangs from (`a.b[0].c` -> 'a')."""
    node: ast.expr = target
    while isinstance(node, ast.Attribute | ast.Subscript):
        node = node.value
    return node.id if isinstance(node, ast.Name) else ""


def _patch(node: ast.AST, imported: set[str]) -> str:
    """Describe the runtime patch node performs ('' if it performs none)."""
    match node:
        case ast.Call(func=ast.Attribute(attr="setattr" | "delattr" as name)):
            return f".{name}()"
        case ast.Call(func=ast.Name(id="setattr" | "delattr" as name)):
            return f"{name}()"
        case (
            ast.Attribute(ctx=ast.Store() | ast.Del()) | ast.Subscript(ctx=ast.Store() | ast.Del())
        ):
            owner = _owner(node)
            return f"changes imported `{owner}`" if owner in imported else ""
        case _:
            return ""


def patch_violations(tree: ast.AST) -> list[str]:
    """Find runtime patching, which in-memory fakes replace.

    That is `x.setattr(...)` / `x.delattr(...)` (monkeypatch), the setattr() and delattr()
    builtins, and assigning to or deleting an attribute or item of an imported name.
    """
    imported = _imported_names(tree)
    found = [(node, _patch(node, imported)) for node in ast.walk(tree)]
    return [f"line {getattr(node, 'lineno', 0)}: {patch}" for node, patch in found if patch]
