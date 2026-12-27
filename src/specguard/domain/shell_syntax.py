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
    masked: list[str] = []
    quote = ""
    for char in command:
        if quote:
            quote = "" if char == quote else quote
            masked.append("Q")
        elif char in "\"'":
            quote = char
            masked.append("Q")
        else:
            masked.append(char)
    return "".join(masked)


# A shell acts on these wherever they stand in a word. The last two start a command
# substitution: the program would be handed that text, never the output it stands for.
_ANYWHERE = (";", "|", "&", "`", "$(")


def _is_shell_syntax(word: str, *, first: bool) -> bool:
    """Tell whether an unquoted word holds an operator, a redirection or a `NAME=value` prefix.

    `;`, `|` and `&` count anywhere in the word, because a shell splits commands there with
    or without spaces: `echo ok;pytest -q` would run only `echo`. So do a backtick and `$(`.
    A redirection counts at the start of the word only, which leaves `pkg>=1` an ordinary
    argument.
    """
    name, assigns, _ = word.partition("=")
    return (
        any(operator in word for operator in _ANYWHERE)
        # `>`, `>>`, `<`, `2>out`: an optional descriptor, then an angle bracket.
        or word.lstrip("0123456789")[:1] in {"<", ">"}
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
