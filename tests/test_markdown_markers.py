"""Markdown marker detection: prose counts, quoted code in spans and fences does not."""

from specguard.rules.markdown_markers import markdown_markers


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
    assert markdown_markers("1. Step:\n\n    ```\n    XXX\n") == ["line 4: XXX"]


def test_markdown_fence_closes_only_on_matching_fence() -> None:
    """A fence closes on the same character, at least as long, with nothing after it."""
    source = "````\n```\nTODO inside\n````\n~~~\n```\n~~~\n```python\nFIXME code\n```\n"
    assert markdown_markers(source) == []
    assert markdown_markers("```\nx\n```python\nTODO\n```\nHACK\n") == ["line 6: HACK"]


def test_fences_nested_in_lists_and_block_quotes_are_quotations() -> None:
    """A fence indented under a list item or prefixed with '>' still quotes its content."""
    source = (
        "1. Create the config:\n\n"
        "    ```yaml\n    api_key: XXX\n    ```\n"
        "- With a tab:\n\n"
        "\t~~~\n\tHACK\n\t~~~\n"
        "> ```\n> TODO quoted\n> ```\n"
        "> > ```\n> > FIXME quoted twice\n> > ```\n"
        "FIXME: after the blocks\n"
    )
    assert markdown_markers(source) == ["line 17: FIXME: after the blocks"]


def test_code_spans_of_any_backtick_length_are_quotations() -> None:
    """A span opens and closes with equally long backtick runs and may hold shorter ones."""
    assert markdown_markers("Reports ``TODO`` markers and ``a ` HACK`` spans.\n") == []
    assert markdown_markers("Type ``` FIXME ``` inline.\n") == []
    assert markdown_markers("An open `` run, then XXX here.\n") == [
        "line 1: An open `` run, then XXX here."
    ]


def test_paragraph_opening_with_an_inline_span_is_not_a_fence() -> None:
    """A line that starts with a ```quoted``` word is prose, so it hides nothing after it."""
    source = "```TODO``` is how the word is quoted.\nTODO: write this section\n```\ncode\n```\n"
    assert markdown_markers(source) == ["line 2: TODO: write this section"]
