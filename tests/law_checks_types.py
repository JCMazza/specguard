"""AST detectors for the typing laws: no `Any` and no dict returns, however spelled."""

import ast


def type_name(node: ast.AST) -> str:
    """Return a Name's id or an Attribute's attr ('' for anything else)."""
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else ""


def _type_positions(node: ast.AST) -> list[ast.expr | None]:
    """Return the expressions a type checker reads as types at node."""
    found: list[ast.expr | None]
    match node:
        case ast.arg(annotation=one) | ast.AnnAssign(annotation=one):
            found = [one]
        case ast.FunctionDef(returns=one) | ast.AsyncFunctionDef(returns=one):
            found = [one]
        case ast.TypeAlias(value=one):
            found = [one]
        case ast.ClassDef(bases=bases):
            found = [*bases]
        case ast.Call(func=func, args=[target, *_]) if type_name(func) == "cast":
            found = [target]
        case _:
            found = []
    return found


def _type_args(node: ast.expr) -> list[ast.expr]:
    """Return the parts of a type expression that are types themselves.

    `Annotated[T, *metadata]` contributes only T (metadata such as help texts is not a
    type), `Literal[...]` holds values not types, and call arguments are never types.
    """
    parts: list[ast.expr]
    match node:
        case ast.BinOp(left=left, right=right):  # X | Y
            parts = [left, right]
        case ast.List(elts=items) | ast.Tuple(elts=items):  # Callable[[X], Y], tuple[X, Y]
            parts = items
        case ast.Subscript(value=origin, slice=ast.Tuple(elts=[first, *_])) if (
            type_name(origin) == "Annotated"
        ):
            parts = [first]
        case ast.Subscript(value=origin, slice=inner) if type_name(origin) != "Literal":
            parts = [inner]
        case _:
            parts = []
    return parts


def _forward_refs(node: ast.expr) -> list[str]:
    """Return the string forward references in the type positions of a type expression."""
    if isinstance(node, ast.Constant):
        return [node.value] if isinstance(node.value, str) else []
    return [ref for part in _type_args(node) for ref in _forward_refs(part)]


def _parse(reference: str) -> ast.expr | None:
    """Parse a forward reference, or return None if it is not an expression."""
    try:
        return ast.parse(reference, mode="eval").body
    except SyntaxError:
        return None


def _type_nodes(node: ast.expr) -> list[ast.AST]:
    """Return every node of a type expression, with forward references parsed in place."""
    parsed = [_parse(reference) for reference in _forward_refs(node)]
    return [*ast.walk(node), *(n for body in parsed if body for n in _type_nodes(body))]


def _names_any(node: ast.AST) -> bool:
    """Return True if node is `Any`, `x.Any`, or imports `Any` (aliased or not)."""
    if isinstance(node, ast.ImportFrom):
        return any(alias.name == "Any" for alias in node.names)
    return type_name(node) == "Any"


def any_usages(tree: ast.AST) -> list[str]:
    """Find `Any` in code and imports, and in quoted types wherever a type is expected.

    Types are expected in annotations, `type` statements, class bases and the first
    argument of cast(). An alias written as a plain assignment is not read.
    """
    found = [f"line {getattr(n, 'lineno', 0)}: Any" for n in ast.walk(tree) if _names_any(n)]
    types = [t for node in ast.walk(tree) for t in _type_positions(node) if t is not None]
    quoted = [(ref, _parse(ref)) for position in types for ref in _forward_refs(position)]
    return found + [
        f"quoted type {ref!r}"
        for ref, body in quoted
        if body is not None and any(map(_names_any, _type_nodes(body)))
    ]


def dict_return_violations(tree: ast.AST) -> list[str]:
    """Find functions whose return annotation names dict: bare, nested, optional or quoted."""
    return [
        f"line {node.lineno}: {node.name}() returns a dict"
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and node.returns is not None
        and any(type_name(n) in {"dict", "Dict"} for n in _type_nodes(node.returns))
    ]
