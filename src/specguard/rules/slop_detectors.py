"""Pure detectors for unfinished code: marker comments and stub function bodies."""

import ast
import io
import re
import tokenize

_MARKER = re.compile(r"\b(TODO|FIXME|XXX|HACK)\b")
_EXEMPT_DECORATORS = frozenset({"abstractmethod", "overload"})


def _name(expr: ast.expr) -> str:
    if isinstance(expr, ast.Call):
        return _name(expr.func)
    if isinstance(expr, ast.Attribute):
        return expr.attr
    return expr.id if isinstance(expr, ast.Name) else ""


def _is_constant(stmt: ast.stmt, kind: type) -> bool:
    return (
        isinstance(stmt, ast.Expr)
        and isinstance(stmt.value, ast.Constant)
        and isinstance(stmt.value.value, kind)
    )


def _is_stub(body: list[ast.stmt]) -> bool:
    code = body[1:] if body and _is_constant(body[0], str) else body
    return all(isinstance(s, ast.Pass) or _is_constant(s, type(Ellipsis)) for s in code)


class _StubVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.findings: list[str] = []

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        if not any(_name(base) == "Protocol" for base in node.bases):
            self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._check(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._check(node)

    def visit_Raise(self, node: ast.Raise) -> None:
        if node.exc is not None and _name(node.exc) == "NotImplementedError":
            self.findings.append(f"line {node.lineno}: raises NotImplementedError")

    def _check(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        decorators = {_name(d) for d in node.decorator_list}
        if not decorators & _EXEMPT_DECORATORS and _is_stub(node.body):
            self.findings.append(f"line {node.lineno}: stub body in {node.name}()")
        self.generic_visit(node)


def python_comment_markers(source: str) -> list[str]:
    """Return TODO-style markers found in Python comments."""
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    return [
        f"line {tok.start[0]}: {tok.string.strip()}"
        for tok in tokens
        if tok.type == tokenize.COMMENT and _MARKER.search(tok.string)
    ]


def text_markers(source: str) -> list[str]:
    """Return TODO-style markers found anywhere in non-Python text."""
    lines = enumerate(source.splitlines(), start=1)
    return [f"line {n}: {line.strip()}" for n, line in lines if _MARKER.search(line)]


def python_stubs(source: str) -> list[str]:
    """Return stubbed functions and NotImplementedError raises in Python source."""
    visitor = _StubVisitor()
    visitor.visit(ast.parse(source))
    return visitor.findings
