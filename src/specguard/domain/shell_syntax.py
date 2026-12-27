"""Shell syntax in a command that no shell will read.

Invariant commands are split into arguments and executed directly. An operator such as
`&&` would reach the program as a literal argument: `echo ok && pytest -q` runs only
`echo`, which exits 0 whatever the tests would have said.
"""


def _mask_quoted(command: str) -> str:
    """Overwrite every quoted span, quotes included, with filler of the same length.

    Invariant commands keep backslashes literal, so a quote always runs to the next identical
    quote. What stays unmasked is the text a shell would read as syntax.
    """
    masked, quote = "", ""
    for char in command:
        if quote:
            masked, quote = masked + "Q", "" if char == quote else quote
        elif char in "\"'":
            masked, quote = masked + "Q", char
        else:
            masked += char
    return masked


def _is_shell_syntax(word: str, *, first: bool) -> bool:
    """Tell whether an unquoted word is an operator, a redirection or a `NAME=value` prefix.

    `&&` and `||` count anywhere in a word, because no argument holds them unquoted. `;` counts
    only at the end and `|`, `&` only alone: `a.jar;b.jar` and `?a=1&b=2` are ordinary arguments.
    """
    name, assigns, _ = word.partition("=")
    return (
        word in {"|", "&"}
        or "&&" in word
        or "||" in word
        or word.endswith(";")
        # `>`, `>>`, `<`, `2>&1`, `&>`: an optional descriptor, then an angle bracket.
        or word.lstrip("0123456789&")[:1] in {"<", ">"}
        or (first and bool(assigns) and name.isidentifier())
    )


def find_shell_syntax(command: str) -> str | None:
    """Return the first word, as written, that only a shell would act on (None if there is none)."""
    masked, end = _mask_quoted(command), 0
    for index, word in enumerate(masked.split()):
        start = masked.index(word, end)
        end = start + len(word)
        if _is_shell_syntax(word, first=index == 0):
            return command[start:end]
    return None
