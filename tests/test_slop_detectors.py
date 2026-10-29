"""Edge cases for the pure stub and marker detectors."""

import pytest

from specguard.rules.markdown_markers import markdown_markers
from specguard.rules.slop_detectors import python_comment_markers, python_stubs, text_markers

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
}


@pytest.mark.parametrize("source", STUBS.values(), ids=STUBS.keys())
def test_detects_stub_bodies(source: str) -> None:
    """Every placeholder-only body shape is reported exactly once."""
    findings = python_stubs(source)
    assert len(findings) == 1
    assert "stub body" in findings[0]


@pytest.mark.parametrize(
    "source",
    ["raise NotImplementedError\n", "raise NotImplementedError('soon')\n"],
)
def test_detects_not_implemented(source: str) -> None:
    """NotImplementedError is flagged whether raised as a class or an instance."""
    assert python_stubs(source) == ["line 1: raises NotImplementedError"]


EXEMPT = {
    "protocol": "class P(Protocol):\n    def m(self) -> int: ...\n",
    "typing_protocol": "class P(typing.Protocol):\n    def m(self): ...\n",
    "abstract": "class A:\n    @abstractmethod\n    def m(self): ...\n",
    "abc_abstract": "class A:\n    @abc.abstractmethod\n    def m(self):\n        pass\n",
    "overload": "@overload\ndef f(x: int) -> int: ...\n",
    "real_body": 'def f():\n    """Doc."""\n    return 1\n',
    "bare_reraise": "try:\n    x = 1\nexcept ValueError:\n    raise\n",
    "other_error": "raise ValueError('x')\n",
    "pass_outside_function": "for _ in range(3):\n    pass\n",
    "generic_protocol": "class P(Protocol[T]):\n    def m(self) -> T: ...\n",
    "abstract_raises": (
        "class A:\n    @abstractmethod\n    def m(self):\n        raise NotImplementedError\n"
    ),
    "protocol_raises": "class P(Protocol):\n    def m(self):\n        raise NotImplementedError\n",
}


@pytest.mark.parametrize("source", EXEMPT.values(), ids=EXEMPT.keys())
def test_does_not_flag_legitimate_code(source: str) -> None:
    """Protocols, abstract/overload signatures and non-function `pass` are not slop."""
    assert python_stubs(source) == []


def test_comment_markers_ignore_strings_and_substrings() -> None:
    """Markers count only in comments and only as whole words."""
    source = 'MSG = "TODO in a string"\n# TODOS is not a marker\nx = 1  # FIXME: real\n'
    assert python_comment_markers(source) == ["line 3: # FIXME: real"]


@pytest.mark.parametrize("marker", ["TODO", "FIXME", "XXX", "HACK"])
def test_text_markers_cover_all_marker_words(marker: str) -> None:
    """Every marker word is detected in plain text, with the line trimmed."""
    assert text_markers(f"ok\n  {marker}: later  \n") == [f"line 2: {marker}: later"]


def test_text_markers_empty_input() -> None:
    """Empty files produce no findings."""
    assert text_markers("") == []


def test_markdown_ignores_code_spans_and_fences() -> None:
    """Quoted markers in `code` or fenced blocks are documentation; prose markers are not."""
    source = (
        "Flags `TODO` and `FIXME` markers.\n"
        "```python\n"
        "# TODO inside a fence\n"
        "```\n"
        "~~~\n"
        "HACK in a tilde fence\n"
        "~~~\n"
        "TODO: write the install section\n"
        "Mixed `ok` then XXX here\n"
    )
    assert markdown_markers(source) == [
        "line 8: TODO: write the install section",
        "line 9: Mixed `ok` then XXX here",
    ]


def test_markdown_unclosed_fence_does_not_hide_the_rest() -> None:
    """An unclosed fence is a typo, so the text after it is still scanned."""
    assert markdown_markers("```\nTODO later\n") == ["line 2: TODO later"]


def test_markdown_fence_closes_only_on_matching_fence() -> None:
    """A fence closes on the same character, at least as long, with nothing after it."""
    source = "````\n```\nTODO inside\n````\n~~~\n```\n~~~\n```python\nFIXME code\n```\n"
    assert markdown_markers(source) == []
    assert markdown_markers("```\nx\n```python\nTODO\n```\nHACK\n") == ["line 6: HACK"]
