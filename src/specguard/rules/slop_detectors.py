"""Pure detectors for unfinished code: marker comments and stub function bodies."""

import ast
import io
import re
import tokenize

_MARKER = re.compile(r"\b(TODO|FIXME|XXX|HACK)\b")
_INLINE_CODE = re.compile(r"`[^`\n]*`")
_FENCES = ("```", "~~~")
# Abstract and overload signatures legitimately have placeholder bodies.
_EXEMPT_DECORATORS = frozenset({"abstractmethod", "overload"})


def _name(expr: ast.expr) -> str:
    """Return the trailing name of a Name, Attribute or Call expression ('' otherwise)."""
    if isinstance(expr, ast.Call):
        return _name(expr.func)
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
    """Collects stubbed functions and NotImplementedError raises."""

    def __init__(self) -> None:
        """Start with no findings."""
        self.findings: list[str] = []

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """Descend into classes, except Protocols whose methods are signatures only."""
        if not any(_name(base) == "Protocol" for base in node.bases):
            self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        """Check a synchronous function."""
        self._check(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        """Check an asynchronous function."""
        self._check(node)

    def visit_Raise(self, node: ast.Raise) -> None:
        """Flag `raise NotImplementedError` (bare re-raise has no exc and is ignored)."""
        if node.exc is not None and _name(node.exc) == "NotImplementedError":
            self.findings.append(f"line {node.lineno}: raises NotImplementedError")

    def _check(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        """Flag a stub body unless exempt, then keep visiting nested definitions."""
        decorators = {_name(d) for d in node.decorator_list}
        if not decorators & _EXEMPT_DECORATORS and _is_stub(node.body):
            self.findings.append(f"line {node.lineno}: stub body in {node.name}()")
        self.generic_visit(node)


def python_comment_markers(source: str) -> list[str]:
    """Return TODO-style markers found in Python comments (string literals are ignored)."""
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


def markdown_markers(source: str) -> list[str]:
    """Return TODO-style markers in Markdown prose.

    Inline code spans and fenced code blocks quote text rather than defer work, so
    documentation can describe the markers without tripping the gate.
    """
    findings: list[str] = []
    in_fence = False
    for number, line in enumerate(source.splitlines(), start=1):
        if line.lstrip().startswith(_FENCES):
            in_fence = not in_fence
        elif not in_fence and _MARKER.search(_INLINE_CODE.sub("", line)):
            findings.append(f"line {number}: {line.strip()}")
    return findings


def python_stubs(source: str) -> list[str]:
    """Return stubbed functions and NotImplementedError raises in Python source."""
    visitor = _StubVisitor()
    visitor.visit(ast.parse(source))
    return visitor.findings
