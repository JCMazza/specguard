"""AST visitor that collects stub bodies and NotImplementedError raises in Python source."""

import ast
from typing import Literal

_Function = ast.FunctionDef | ast.AsyncFunctionDef
# What encloses a node. A class is a protocol, derived (it has a base or a metaclass) or
# plain; a function is an interface method or ordinary code.
_Scope = Literal["protocol", "derived", "plain", "interface", "code"]


def _name(expr: ast.expr) -> str:
    """Return the trailing name of a Name/Attribute/Call/Subscript expression ('' otherwise)."""
    if isinstance(expr, ast.Call):
        return _name(expr.func)
    if isinstance(expr, ast.Subscript):  # Protocol[T]
        return _name(expr.value)
    if isinstance(expr, ast.Attribute):
        return expr.attr
    return expr.id if isinstance(expr, ast.Name) else ""


def _is_constant(node: ast.AST | None, kind: type) -> bool:
    """Return True if node is a constant of kind, bare or as an expression statement."""
    value = node.value if isinstance(node, ast.Expr) else node
    return isinstance(value, ast.Constant) and isinstance(value.value, kind)


def _returns_nothing(stmt: ast.stmt, declares_value: bool) -> bool:
    """Return True for a bare `return`, or `return None` where no other value is declared."""
    if not isinstance(stmt, ast.Return):
        return False
    return stmt.value is None or (not declares_value and _is_constant(stmt.value, type(None)))


def _is_stub(node: _Function) -> bool:
    """Return True if the body is only a docstring, `pass`, `...` or a return of nothing.

    `return None` is a real answer where the signature declares another return type
    (`-> Node | None`), so there it is not a placeholder.
    """
    code = node.body[1:] if _is_constant(node.body[0], str) else node.body
    declares_value = node.returns is not None and not _is_constant(node.returns, type(None))
    return all(
        isinstance(stmt, ast.Pass)
        or _is_constant(stmt, type(Ellipsis))
        or _returns_nothing(stmt, declares_value)
        for stmt in code
    )


def _class_scope(node: ast.ClassDef) -> _Scope:
    """Classify a class by which of its methods may legitimately have no body."""
    if any(_name(base) == "Protocol" for base in node.bases):
        return "protocol"
    # A class can be abstract only through a base or a metaclass. The base may be defined
    # in another file, so any base counts.
    return "derived" if node.bases or node.keywords else "plain"


class StubVisitor(ast.NodeVisitor):
    """Collects stub bodies and NotImplementedError raises outside interface declarations.

    A scope stack records the kind of each enclosing class and whether each enclosing
    function is an interface method: one declared directly in a Protocol, an @overload
    signature, or an @abstractmethod of a class that can be abstract. Only interface
    methods themselves are exempt; functions nested inside them are checked like any
    other code.
    """

    def __init__(self) -> None:
        """Start with no findings and an empty scope stack."""
        self.findings: list[str] = []
        self._scopes: list[_Scope] = []

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """Record what kind of class this is, then visit its body."""
        self._enter(_class_scope(node), node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        """Check a synchronous function."""
        self._check(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        """Check an asynchronous function."""
        self._check(node)

    def visit_Raise(self, node: ast.Raise) -> None:
        """Flag `raise NotImplementedError` unless it is an interface method's body."""
        raises = node.exc is not None and _name(node.exc) == "NotImplementedError"
        functions = [scope for scope in self._scopes if scope in {"interface", "code"}]
        if raises and functions[-1:] != ["interface"]:
            self.findings.append(f"line {node.lineno}: raises NotImplementedError")

    def _check(self, node: _Function) -> None:
        """Flag a stub body unless the function is an interface method."""
        interface = self._is_interface(node)
        if not interface and _is_stub(node):
            self.findings.append(f"line {node.lineno}: stub body in {node.name}()")
        self._enter("interface" if interface else "code", node)

    def _is_interface(self, node: _Function) -> bool:
        """Return True for a Protocol method, an overload, or a class's abstract method."""
        decorators = {_name(decorator) for decorator in node.decorator_list}
        owner = self._scopes[-1] if self._scopes else "code"
        abstract = owner == "derived" and "abstractmethod" in decorators
        return owner == "protocol" or abstract or "overload" in decorators

    def _enter(self, scope: _Scope, node: ast.AST) -> None:
        """Visit node's children inside scope."""
        self._scopes.append(scope)
        self.generic_visit(node)
        self._scopes.pop()
