"""Rows of a panel line: the first at the margin, the rest narrower, nothing lost or orphaned."""

import pytest

from specguard.adapters.hanging_rows import hanging_rows

PROSE = "Intent: one two three four five six"
PATH = "packages/" + "x" * 30


def test_a_line_that_fits_is_one_row_with_its_own_spacing() -> None:
    """Indentation and inner spacing are the line's own; an empty line is one empty row."""
    assert hanging_rows("  - a.py  (two  spaces)", 40, 8) == ["  - a.py  (two  spaces)"]
    assert hanging_rows("", 40, 8) == [""]


def test_words_wrap_and_every_later_row_is_narrower_by_the_hang() -> None:
    """The first row may use the whole width; the others leave room for their indent."""
    assert hanging_rows(PROSE, 16, 8) == ["Intent: one two", "three", "four", "five six"]


def test_a_value_starts_beside_its_bullet_and_is_cut_where_the_row_ends() -> None:
    """A path too long for any row is not sent to a row of its own, leaving a bare bullet."""
    assert hanging_rows(f"  - {PATH}", 24, 8) == [f"  - {PATH[:20]}", PATH[20:36], PATH[36:]]


def test_the_first_word_of_a_value_never_leaves_its_label() -> None:
    """Once a value has begun, a word that fits the next row moves there whole; before, never."""
    assert hanging_rows("Title: aa bbbbbbbbbb", 14, 4) == ["Title: aa", "bbbbbbbbbb"]
    assert hanging_rows("Title: bbbbbbbbbb", 14, 4) == ["Title: bbbbbbb", "bbb"]


def test_a_word_too_long_for_a_row_fills_the_row_it_is_on() -> None:
    """Inside a value a long word continues the row it meets instead of starting a new one."""
    rows = hanging_rows("Intent: see " + "u" * 20, 16, 8)
    assert rows == ["Intent: see uuuu", "uuuuuuuu", "uuuuuuuu"]


def test_width_is_counted_in_terminal_cells() -> None:
    """A wide character takes two cells, so fewer of them fit on a row."""
    assert hanging_rows("- 日本語日本語", 8, 2) == ["- 日本語", "日本語"]
    assert hanging_rows("日本", 1, 0) == ["日", "本"]


@pytest.mark.parametrize("width", range(1, 45))
def test_no_row_is_too_wide_and_no_character_is_lost(width: int) -> None:
    """At any width the rows fit their share and spell the line, spaces at breaks aside."""
    line = f"{PROSE} {PATH} seven eight  - nine"
    first, *rest = hanging_rows(line, width, 8)
    assert len(first) <= width
    assert all(0 < len(row) <= max(width - 8, 1) for row in rest)
    assert "".join([first, *rest]).replace(" ", "") == line.replace(" ", "")
