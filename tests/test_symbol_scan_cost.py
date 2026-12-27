"""Symbol scanning cost: every pattern stays linear on input built to make it backtrack."""

import time

import pytest

from specguard.services.symbols import symbol_tokens

HOSTILE = [
    ("a.go", "func (\n" * 70_000),
    ("a.rs", "pub(\n" * 70_000 + 'pub extern "\n' * 70_000),
    ("a.ts", "const x = (" + ")):" * 150_000 + "\n" + "export " * 100_000),
    ("b.ts", "const x: " + "a" * 500_000 + "\n" + "const y: (" * 60_000),
    ("a.kt", "fun <\n" * 70_000 + "fun " + "a." * 200_000 + "\n" + "@A(" * 100_000),
    ("b.kt", "fun " + "a<" * 200_000 + "\nfun a<" + "b," * 200_000 + "\n" + "fun " * 100_000),
    (
        "c.kt",
        "fun " + "a<b>." * 100_000 + "\nfun <" + "> a<" * 100_000 + "\nfun a<" + "<b>" * 100_000,
    ),
    ("a.swift", "@objc(\n" * 70_000 + " " * 500_000 + "x"),
    ("a.rb", "def " + "A::" * 200_000 + "\n" + "private " * 100_000 + "\ndef " + "a." * 200_000),
    ("a.cs", "record " * 100_000 + "\n" + "public " * 100_000 + "record"),
]


@pytest.mark.parametrize(("path", "source"), HOSTILE)
def test_symbol_scan_is_linear_on_hostile_input(path: str, source: str) -> None:
    """Unclosed brackets, endless modifiers, receivers and huge lines scan in linear time."""
    started = time.perf_counter()
    symbol_tokens(path, source + "\n")
    assert time.perf_counter() - started < 1.0
