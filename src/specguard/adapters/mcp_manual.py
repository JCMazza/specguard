"""The texts an agent reads over MCP: the server's instructions and every parameter's meaning.

Tool descriptions are the docstrings in mcp_server.py. An agent sees nothing of specguard
but these texts and the tool results, so each one states a rule the code enforces.
"""

from typing import Annotated

from pydantic import Field

from specguard.domain.logged_text import MAX_ASSUMPTION_CHARS

INSTRUCTIONS = (
    "specguard checks one task at a time against a contract the user approved. "
    "Start every task with frame_task and follow its agent_instruction, then propose the "
    "user's answers with init_spec. Never reuse a finished spec for new work. "
    "A proposal is unapproved until the user runs `specguard approve` in their own "
    "terminal. Never run `specguard approve` yourself, and write no code until "
    "get_active_spec reports the spec as approved. From init_spec on, call log_assumption "
    "for every guess you make: the user is shown those made before the approval when they "
    "approve, the others with the verdict. Before you say the task is done, call "
    "verify_implementation and relay every warning and failure to the user."
)

RoughIdea = Annotated[
    str,
    Field(description="The user's request in their own words, e.g. 'fix the cart update race'."),
]
SpecId = Annotated[
    str,
    Field(
        description=(
            "Id for this task's spec: lowercase letters, digits, '-' and '_'. frame_task "
            "suggests one as `slug`. The contract is written to specs/<spec_id>.spec.yaml; "
            "an existing file is never overwritten, so each task needs a new id."
        )
    ),
]
Touches = Annotated[
    list[str],
    Field(
        description=(
            "Triage answer 1: every file the change will modify or create, tests included, "
            "as paths relative to the project root. A file that does not exist yet may be "
            "listed: that is how a new file is declared. List only files that will really "
            "change: the touched-files gate fails for a declared file left unchanged, and for "
            "an undeclared change to what the check command reads, such as pytest.ini, "
            "conftest.py, package.json or Cargo.toml."
        )
    ),
]
Intent = Annotated[
    str,
    Field(
        description=(
            "Triage answer 2: what must be true when the change is done, as behaviour the user "
            "can check, with one example and what happens at the edges. Put each rule on a line "
            "of its own when there are several."
        )
    ),
]
CheckCmd = Annotated[
    str,
    Field(
        description=(
            "Triage answer 3: the command the user chose to prove the change, e.g. "
            "`pytest -q tests/test_cart.py`. It is one command, run from the project root "
            "without a shell: no `&&`, pipes, redirects or `VAR=x` prefixes. One that needs "
            'them is refused unless written as `sh -c "..."` or `env VAR=x ...`.'
        )
    ),
]
Title = Annotated[
    str | None, Field(description="Short human title for the review; defaults to spec_id.")
]
AssumptionText = Annotated[
    str,
    Field(
        description=(
            "One guess, stated so the user can confirm or correct it, e.g. "
            f"'Timestamps are stored in UTC'. At most {MAX_ASSUMPTION_CHARS} characters."
        )
    ),
]
