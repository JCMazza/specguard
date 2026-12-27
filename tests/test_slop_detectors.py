"""Edge cases for the pure Python detectors: stub bodies, comment and docstring markers."""

import pytest

from specguard.rules.slop_detectors import (
    python_comment_markers,
    python_docstring_markers,
    python_markers,
    python_stubs,
)

STUBS = {
    "pass": "def f():\n    pass\n",
    "ellipsis": "def f(): ...\n",
    "docstring_only": 'def f():\n    """Doc."""\n',
    "docstring_then_pass": 'def f():\n    """Doc."""\n    pass\n',
    "async": "async def f():\n    ...\n",
    "method": "class C:\n    def m(self):\n        pass\n",
    "nested": "def outer():\n    def inner():\n        pass\n    return inner\n",
    "nested_in_interface": (
        "class P(Protocol):\n    def m(self) -> int:\n        def helper():\n            pass\n"
        "        return 1\n"
    ),
    "bare_return": "def f():\n    return\n",
    "docstring_then_return_none": 'def charge(card, amount):\n    """Doc."""\n    return None\n',
    "return_none_declared_none": "def f() -> None:\n    return None\n",
    "abstract_on_plain_class": "class A:\n    @abstractmethod\n    def m(self): ...\n",
    "abstract_at_module_level": "@abc.abstractmethod\ndef f():\n    pass\n",
    "abstract_inside_a_function": (
        "class A(ABC):\n    def m(self):\n        @abstractmethod\n        def inner(): ...\n"
        "        return inner\n"
    ),
}


@pytest.mark.parametrize("source", STUBS.values(), ids=STUBS.keys())
def test_detects_stub_bodies(source: str) -> None:
    """Every placeholder-only body shape is reported exactly once."""
    findings = python_stubs(source)
    assert len(findings) == 1
    assert "stub body" in findings[0]


@pytest.mark.parametrize(
    "source",
    [
        "raise NotImplementedError\n",
        "raise NotImplementedError('soon')\n",
        "class A:\n    @abstractmethod\n    def m(self):\n        raise NotImplementedError\n",
    ],
)
def test_detects_not_implemented(source: str) -> None:
    """NotImplementedError is flagged as a class or an instance, also in a class with no base."""
    assert python_stubs(source) == [f"line {len(source.splitlines())}: raises NotImplementedError"]


EXEMPT = {
    "protocol": "class P(Protocol):\n    def m(self) -> int: ...\n",
    "typing_protocol": "class P(typing.Protocol):\n    def m(self): ...\n",
    "abstract": "class A(ABC):\n    @abstractmethod\n    def m(self): ...\n",
    "abc_abstract": "class A(abc.ABC):\n    @abc.abstractmethod\n    def m(self):\n        pass\n",
    "abstract_in_subclass": "class Polygon(Shape):\n    @abstractmethod\n    def area(self): ...\n",
    "abstract_by_metaclass": (
        "class A(metaclass=ABCMeta):\n    @abstractmethod\n    def m(self):\n        return None\n"
    ),
    "overload": "@overload\ndef f(x: int) -> int: ...\n",
    "real_body": 'def f():\n    """Doc."""\n    return 1\n',
    "return_zero": "def f():\n    return 0\n",
    "none_is_a_declared_answer": "def parent(self) -> Node | None:\n    return None\n",
    "bare_reraise": "try:\n    x = 1\nexcept ValueError:\n    raise\n",
    "other_error": "raise ValueError('x')\n",
    "pass_outside_function": "for _ in range(3):\n    pass\n",
    "generic_protocol": "class P(Protocol[T]):\n    def m(self) -> T: ...\n",
    "abstract_raises": (
        "class A(ABC):\n    @abstractmethod\n    def m(self):\n        raise NotImplementedError\n"
    ),
    "protocol_raises": "class P(Protocol):\n    def m(self):\n        raise NotImplementedError\n",
}


@pytest.mark.parametrize("source", EXEMPT.values(), ids=EXEMPT.keys())
def test_does_not_flag_legitimate_code(source: str) -> None:
    """Protocols, abstract/overload signatures, real answers and non-function `pass` pass."""
    assert python_stubs(source) == []


def test_comment_markers_ignore_strings_and_substrings() -> None:
    """Markers count only in comments and only as whole words."""
    source = 'MSG = "TODO in a string"\n# TODOS is not a marker\nx = 1  # FIXME: real\n'
    assert python_comment_markers(source) == ["line 3: # FIXME: real"]


DOCUMENTED = (
    '"""Reports TODO-style markers; a TODO item in prose is not one."""\n'
    "def charge():\n"
    '    """Charge the card.\n\n    TODO: call the payment gateway.\n    """\n'
    "    return True  # XXX\n"
    "class Cart:\n"
    '    """FIXME(sam) split this class."""\n'
    '    NOTE = "HACK: a plain string is not a docstring"\n'
    "    def total(self): return 1\n"
)


def test_docstring_markers_need_marker_syntax() -> None:
    """In a docstring a marker word counts when a colon or an owner in brackets follows it."""
    assert python_docstring_markers(DOCUMENTED) == [
        "line 5: TODO: call the payment gateway.",
        "line 9: FIXME(sam) split this class.",
    ]


def test_python_markers_cover_comments_then_docstrings() -> None:
    """The Python marker scan reports comment markers first, then docstring markers."""
    assert [finding.split(":")[0] for finding in python_markers(DOCUMENTED)] == [
        "line 7",
        "line 5",
        "line 9",
    ]
