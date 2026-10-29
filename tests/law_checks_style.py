"""AST detectors for the code-shape laws: placeholders, dict returns, elif chains, patching."""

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


def _type_name(annotation: ast.expr) -> str:
    """Return the outer type name of an annotation (`dict[str, int]` -> 'dict')."""
    base = annotation.value if isinstance(annotation, ast.Subscript) else annotation
    if isinstance(base, ast.Name):
        return base.id
    return base.attr if isinstance(base, ast.Attribute) else ""


def dict_return_violations(tree: ast.AST) -> list[str]:
    """Find functions annotated to return a dict (frozen models are required instead)."""
    return [
        f"line {node.lineno}: {node.name}() returns a dict"
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and node.returns is not None
        and _type_name(node.returns) in {"dict", "Dict"}
    ]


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


def patch_violations(tree: ast.AST) -> list[str]:
    """Find runtime patching (`x.setattr(...)` / `x.delattr(...)`), which fakes replace."""
    return [
        f"line {node.lineno}: .{node.func.attr}()"
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in {"setattr", "delattr"}
    ]
