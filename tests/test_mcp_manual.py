"""The MCP server's texts: an agent learns the workflow from them and from nothing else."""

import pytest

from specguard.domain.logged_text import MAX_ASSUMPTION_CHARS
from tests.mcp_helpers import ToolDoc, read_manual

TRIAGE_ANSWERS = (("1", "touches"), ("2", "intent"), ("3", "check_cmd"))


@pytest.fixture(scope="module")
def tools() -> dict[str, ToolDoc]:
    """Provide the tools exactly as a real client lists them."""
    return read_manual().tools


def test_every_tool_and_every_parameter_is_described(tools: dict[str, ToolDoc]) -> None:
    """No agent has to guess what a tool or one of its arguments is for."""
    described = [(doc.description, *doc.parameters.values()) for doc in tools.values()]
    assert [name for name, texts in zip(tools, described, strict=True) if not all(texts)] == []
    assert sum(len(doc.parameters) for doc in tools.values()) == 7


def test_init_spec_requires_everything_the_user_decided(tools: dict[str, ToolDoc]) -> None:
    """Scope, behaviour and proof have no defaults; only the title does, and there is no base."""
    init_spec = tools["init_spec"]
    assert init_spec.required == {"spec_id", "touches", "intent", "check_cmd"}
    assert set(init_spec.parameters) == init_spec.required | {"title"}


@pytest.mark.parametrize(("answer", "parameter"), TRIAGE_ANSWERS)
def test_each_triage_answer_has_a_destination(
    tools: dict[str, ToolDoc], answer: str, parameter: str
) -> None:
    """The tool says where each answer goes, and so does the parameter that receives it."""
    init_spec = tools["init_spec"]
    assert f"answer {answer} goes to `{parameter}`" in init_spec.description.lower()
    assert init_spec.parameters[parameter].startswith(f"Triage answer {answer}:")


def test_touches_says_which_files_to_declare(tools: dict[str, ToolDoc]) -> None:
    """A new file is declared by naming it; a declared file left unchanged fails a gate."""
    touches = tools["init_spec"].parameters["touches"]
    assert "modify or create, tests included" in touches
    assert "relative to the project root" in touches
    assert "does not exist yet may be listed" in touches
    assert "touched-files gate fails for a declared file left unchanged" in touches


def test_check_cmd_says_it_is_not_a_shell_line(tools: dict[str, ToolDoc]) -> None:
    """The command the user chose runs as one process, so shell syntax would be arguments."""
    check_cmd = tools["init_spec"].parameters["check_cmd"]
    assert "without a shell" in check_cmd
    assert "no `&&`, pipes, redirects or `VAR=x` prefixes" in check_cmd


def test_agents_are_told_who_approves(tools: dict[str, ToolDoc]) -> None:
    """A proposal is unapproved until the user approves, and the agent never does that itself."""
    for text in (tools["init_spec"].description, read_manual().instructions):
        assert "unapproved until the user" in text
        assert "Never run `specguard approve` yourself" in text


def test_log_assumption_says_when_it_can_be_used(tools: dict[str, ToolDoc]) -> None:
    """It needs an active spec; earlier guesses go into the message to the user instead."""
    for tool in ("log_assumption", "frame_task"):
        assert "your message to the user" in tools[tool].description
    log = tools["log_assumption"].description
    assert ("only after init_spec" in log, "an unapproved spec will do" in log) == (True, True)
    assert "From init_spec on, call log_assumption" in read_manual().instructions


def test_log_assumption_says_how_long_a_guess_may_be(tools: dict[str, ToolDoc]) -> None:
    """The agent learns the limit from the parameter, not from a refusal."""
    limit = f"At most {MAX_ASSUMPTION_CHARS} characters."
    assert tools["log_assumption"].parameters["text"].endswith(limit)


def test_agents_are_told_where_to_read_what_they_logged(tools: dict[str, ToolDoc]) -> None:
    """The answers list the guesses, so no agent has to open the log file to find them."""
    assert "no need to read the log file" in tools["get_active_spec"].description
    assert "`logged_for_spec`, how many guesses this spec has now" in (
        tools["log_assumption"].description
    )
    verify = tools["verify_implementation"].description
    assert "`assumptions` lists the guesses logged against this spec; no gate reads them" in verify


def test_log_assumption_says_whose_problem_a_corrupt_log_is(tools: dict[str, ToolDoc]) -> None:
    """The refusal is relayed, not retried: only a person should repair the log."""
    assert "relay it, and neither retry nor edit the log yourself" in (
        tools["log_assumption"].description
    )


def test_verify_implementation_says_what_to_relay(tools: dict[str, ToolDoc]) -> None:
    """The scorecard has every gate, and warnings are the user's to judge."""
    verify = tools["verify_implementation"].description
    assert "one entry per gate" in verify
    assert "`warnings` counts the gates that warned" in verify
    assert "Relay every warning" in verify


def test_instructions_order_the_workflow() -> None:
    """Each task starts with frame_task, then init_spec, and never reuses a finished spec."""
    instructions = read_manual().instructions
    steps = (
        "frame_task",
        "init_spec",
        "get_active_spec",
        "log_assumption",
        "verify_implementation",
    )
    positions = [instructions.index(step) for step in steps]
    assert positions == sorted(positions)
    assert "Start every task with frame_task" in instructions
    assert "Never reuse a finished spec for new work" in instructions
