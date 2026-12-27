"""Detector choice by file suffix, and the guard that turns parser failures into findings."""

import sys

from specguard.rules.file_detectors import findings_in

RUNTIME = f"Python {sys.version_info.major}.{sys.version_info.minor}"
STUB = "def main():\n    pass\n"


def test_python_and_markdown_suffixes_match_in_any_case() -> None:
    """Build.PY gets the AST check and README.MD the code-span exemption, like their lower case."""
    assert findings_in("scripts/Build.PY", STUB) == ["line 1: stub body in main()"]
    assert findings_in("README.MD", "Catches `TODO` markers.\n") == []
    assert findings_in("docs/Guide.Markdown", "HACK\n") == ["line 1: HACK"]


def test_stub_files_and_other_text_get_their_own_scan() -> None:
    """.pyi bodies are declarations; an unknown suffix, or none, gets the line scan."""
    assert findings_in("src/app.pyi", "def f() -> int: ...  # FIXME\n") == ["line 1: # FIXME"]
    assert findings_in("pkg.v2/Makefile", "all:\n\t# XXX\n") == ["line 2: # XXX"]
    assert findings_in("src/line.rs", STUB) == []


def test_source_the_interpreter_cannot_parse_names_the_interpreter() -> None:
    """The file may be valid for a newer Python, so the finding says which version read it."""
    for path, source in (("a.py", "def broken(:\n"), ("a.py", "x = 1\0\n"), ("a.pyi", 'x = """\n')):
        (finding,) = findings_in(path, source)
        assert finding.startswith(f"not parseable by {RUNTIME}, which runs specguard: ")


def test_deep_nesting_is_one_finding_not_a_crash() -> None:
    """An expression deeper than the recursion limit is reported for its own file only."""
    chain = "x = " + "+".join(["1"] * 5000) + "\n"
    assert findings_in("generated.py", chain) == [f"too deeply nested for {RUNTIME} to analyse"]
