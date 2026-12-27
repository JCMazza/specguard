"""The line scan for text that is neither Python nor Markdown: what counts and what must not."""

import pytest

from specguard.rules.slop_detectors import text_markers


@pytest.mark.parametrize("marker", ["TODO", "FIXME", "XXX", "HACK"])
def test_text_markers_cover_all_marker_words(marker: str) -> None:
    """Every marker word is detected in plain text, with the line trimmed."""
    assert text_markers(f"ok\n  {marker}: later  \n") == [f"line 2: {marker}: later"]


def test_text_markers_empty_input() -> None:
    """Empty files produce no findings."""
    assert text_markers("") == []


UNFINISHED = {
    "rust_todo": "fn handle() { todo!() }",
    "rust_todo_with_reason": 'todo!("parse the header")',
    "rust_unimplemented": 'unimplemented!("not yet")',
    "go_panic": 'panic("not implemented")',
    "go_panic_lowercase_word": 'panic("todo")',
    "go_generated_stub": 'panic("implement me")',
    "gopls_generated_stub": 'panic("unimplemented")',
    "js_throw": 'throw new Error("Not implemented");',
    "js_throw_single_quotes": "throw new Error('not yet implemented.')",
    "ts_throw_template": "throw Error(`NOT IMPLEMENTED YET!`)",
    "doc_tag": "* @todo implement retries",
    "doc_tag_alone": "/** @todo */",
}


@pytest.mark.parametrize("line", UNFINISHED.values(), ids=UNFINISHED.keys())
def test_placeholder_idioms_are_reported(line: str) -> None:
    """A placeholder macro, panic, throw or doc tag is unfinished work in any text file."""
    assert text_markers(f"fn main() {{}}\n    {line}\n") == [f"line 2: {line}"]


FINISHED = {
    "asserted_string": 'expect(render(item)).toBe("not implemented");',
    "asserted_error": 'expect(run).toThrow(new Error("not implemented"));',
    "asserted_macro_name": 'assert!(strip("a // todo").ends_with("a"));',
    "panic_with_a_real_message": 'panic("todo list is empty")',
    "error_with_a_real_message": 'throw new Error("Not implemented in this browser");',
    "returned_error": 'return errors.New("not implemented")',
    "prose": "// Sorting is not implemented for remote lists; the server orders them.",
    "lowercase_prose": "// todo items load lazily, see unimplemented!-free parser below",
    "identifiers": "function render(todo: Todo) { return { todo: todo.title }; }",
    "macro_definition": "macro_rules! todo_list {",
    "scoped_package": 'import { store } from "@todo/core";',
    "mail_address": "Contact help@todo.example for access.",
}


@pytest.mark.parametrize("line", FINISHED.values(), ids=FINISHED.keys())
def test_near_misses_stay_clean(line: str) -> None:
    """Strings a test asserts on, real messages, prose and identifiers are finished code."""
    assert text_markers(f"{line}\n") == []
