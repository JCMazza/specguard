"""Pure detectors for unfinished Python and plain text: stubs, markers and placeholder idioms."""

import ast
import io
import re
import tokenize
from collections.abc import Iterator

from specguard.rules.stub_visitor import StubVisitor

MARKER = re.compile(r"\b(TODO|FIXME|XXX|HACK)\b")
# Docstrings mention the marker words in prose, so only the marker's own syntax counts
# there: the word followed by a colon or by an owner in brackets.
_DOCSTRING_MARKER = re.compile(MARKER.pattern + r"\s*[:(]")
_DOCUMENTED = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
# A string literal whose whole text says the code is missing.
_MISSING = (
    r"""["'`](?i:todo|not (?:yet )?implemented(?: yet)?|unimplemented|implement me)[.!]*["'`]"""
)
# The line scan for every file that is neither Python nor Markdown: a line matching any
# row is unfinished work. Beyond the marker words, a row must be an idiom that cannot be
# finished code, so identifiers, asserted strings, real messages and prose stay clean.
LINE_SIGNALS: tuple[re.Pattern[str], ...] = (
    MARKER,
    re.compile(r"\b(?:todo|unimplemented)!\("),  # Rust macros
    re.compile(rf"\bpanic\(\s*{_MISSING}"),  # Go
    re.compile(rf"\bthrow\s+(?:new\s+)?Error\(\s*{_MISSING}"),  # JavaScript and TypeScript
    re.compile(r"(?<!\S)@todo(?=\s|$)"),  # JSDoc, PHPDoc and Doxygen tag
)


def python_stubs(source: str) -> list[str]:
    """Return stubbed functions and NotImplementedError raises in Python source."""
    visitor = StubVisitor()
    visitor.visit(ast.parse(source))
    return visitor.findings


def python_comment_markers(source: str) -> list[str]:
    """Return TODO-style markers found in Python comments (string literals are ignored)."""
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    return [
        f"line {tok.start[0]}: {tok.string.strip()}"
        for tok in tokens
        if tok.type == tokenize.COMMENT and MARKER.search(tok.string)
    ]


def _docstring_lines(tree: ast.Module) -> Iterator[tuple[int, str]]:
    """Yield (line number, text) for each line of every module, class and function docstring."""
    for node in ast.walk(tree):
        if isinstance(node, _DOCUMENTED):
            text = ast.get_docstring(node, clean=False)
            if text is not None:
                yield from enumerate(text.splitlines(), start=node.body[0].lineno)


def python_docstring_markers(source: str) -> list[str]:
    """Return docstring lines where a marker word is followed by ':' or '('."""
    lines = sorted(_docstring_lines(ast.parse(source)))
    return [f"line {n}: {line.strip()}" for n, line in lines if _DOCSTRING_MARKER.search(line)]


def python_markers(source: str) -> list[str]:
    """Return marker comments, then docstring markers, found in Python source."""
    return python_comment_markers(source) + python_docstring_markers(source)


def text_markers(source: str) -> list[str]:
    """Return the lines of non-Python text that carry a marker word or a placeholder idiom."""
    lines = enumerate(source.splitlines(), start=1)
    return [
        f"line {n}: {line.strip()}"
        for n, line in lines
        if any(signal.search(line) for signal in LINE_SIGNALS)
    ]
