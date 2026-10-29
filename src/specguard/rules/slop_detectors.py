"""Pure detectors for unfinished Python and plain text: marker comments and stub bodies."""

import ast
import io
import re
import tokenize

MARKER = re.compile(r"\b(TODO|FIXME|XXX|HACK)\b")
# Abstract and overload signatures legitimately have placeholder bodies.
_EXEMPT_DECORATORS = frozenset({"abstractmethod", "overload"})


def _name(expr: ast.expr) -> str:
    """Return the trailing name of a Name/Attribute/Call/Subscript expression ('' otherwise)."""
    if isinstance(expr, ast.Call):
        return _name(expr.func)
    if isinstance(expr, ast.Subscript):  # Protocol[T]
        return _name(expr.value)
    if isinstance(expr, ast.Attribute):
        return expr.attr
    return expr.id if isinstance(expr, ast.Name) else ""


def _is_constant(stmt: ast.stmt, kind: type) -> bool:
    """Return True if stmt is a bare expression statement holding a constant of kind."""
    return (
        isinstance(stmt, ast.Expr)
        and isinstance(stmt.value, ast.Constant)
        and isinstance(stmt.value.value, kind)
    )


def _is_stub(body: list[ast.stmt]) -> bool:
    """Return True if a body is only a docstring and/or `pass` / `...` statements."""
    code = body[1:] if body and _is_constant(body[0], str) else body
    return all(isinstance(s, ast.Pass) or _is_constant(s, type(Ellipsis)) for s in code)


class _StubVisitor(ast.NodeVisitor):
    """Collects stub bodies and NotImplementedError raises outside interface declarations.

    A scope stack records, for each enclosing class, whether it is a Protocol and, for
    each enclosing function, whether it is an interface method (abstract, overload, or
    declared directly in a Protocol). Only interface methods themselves are exempt;
    functions nested inside them are checked like any other code.
    """

    def __init__(self) -> None:
        """Start with no findings and an empty scope stack."""
        self.findings: list[str] = []
        self._scopes: list[tuple[str, bool]] = []

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """Track whether this class declares a Protocol, then visit its body."""
        is_protocol = any(_name(base) == "Protocol" for base in node.bases)
        self._enter(("class", is_protocol), node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        """Check a synchronous function."""
        self._check(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        """Check an asynchronous function."""
        self._check(node)

    def visit_Raise(self, node: ast.Raise) -> None:
        """Flag `raise NotImplementedError` unless it is an interface method's body."""
        raises = node.exc is not None and _name(node.exc) == "NotImplementedError"
        if raises and not self._in_interface_method():
            self.findings.append(f"line {node.lineno}: raises NotImplementedError")

    def _check(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        """Flag a stub body unless the function is an interface method."""
        decorated = bool({_name(d) for d in node.decorator_list} & _EXEMPT_DECORATORS)
        interface = decorated or self._scopes[-1:] == [("class", True)]
        if not interface and _is_stub(node.body):
            self.findings.append(f"line {node.lineno}: stub body in {node.name}()")
        self._enter(("function", interface), node)

    def _enter(self, scope: tuple[str, bool], node: ast.AST) -> None:
        """Visit node's children inside scope."""
        self._scopes.append(scope)
        self.generic_visit(node)
        self._scopes.pop()

    def _in_interface_method(self) -> bool:
        """Return True if the innermost enclosing function is an interface method."""
        functions = [exempt for kind, exempt in self._scopes if kind == "function"]
        return bool(functions) and functions[-1]


def python_comment_markers(source: str) -> list[str]:
    """Return TODO-style markers found in Python comments (string literals are ignored)."""
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    return [
        f"line {tok.start[0]}: {tok.string.strip()}"
        for tok in tokens
        if tok.type == tokenize.COMMENT and MARKER.search(tok.string)
    ]


def text_markers(source: str) -> list[str]:
    """Return TODO-style markers found anywhere in non-Python text."""
    lines = enumerate(source.splitlines(), start=1)
    return [f"line {n}: {line.strip()}" for n, line in lines if MARKER.search(line)]


def python_stubs(source: str) -> list[str]:
    """Return stubbed functions and NotImplementedError raises in Python source."""
    visitor = _StubVisitor()
    visitor.visit(ast.parse(source))
    return visitor.findings
