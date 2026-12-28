# Using specguard with an agent

`specguard-mcp` is an MCP server that talks over stdio. It serves five tools and tells the
agent in their descriptions when to call each one.

## Setup

Register the server with the project root in `SPECGUARD_ROOT`. In Claude Code, from the
project directory:

```bash
claude mcp add specguard --env SPECGUARD_ROOT="$PWD" -- specguard-mcp
```

In Cursor (`.cursor/mcp.json`) and most other clients:

```json
{
  "mcpServers": {
    "specguard": {
      "command": "specguard-mcp",
      "env": { "SPECGUARD_ROOT": "/absolute/path/to/your/project" }
    }
  }
}
```

The server runs your check commands with the `PATH` the client started it with, which
often has no virtual environment on it. Prefer a command that finds its own environment,
such as `uv run pytest -q` or `npm test`.

A line in your `CLAUDE.md` or `AGENTS.md` only has to make the agent use the tools:

```markdown
For any change that is not a trivial edit, use the specguard MCP tools: start with
`frame_task`, follow each result's instructions, and do not say a task is done before
`verify_implementation` has passed. Never run `specguard approve`.
```

It also helps to deny `specguard approve` in the agent's permission rules. In Claude Code
that is a `Bash(specguard approve:*)` entry under `permissions.deny`.

## The sequence

1. The agent calls `frame_task` and shows you the candidate files and the three questions,
   with a proposed sentence for the second. The result tells it to stop and wait for your
   answers.
2. It calls `init_spec`: your answer 1 becomes `touches`, answer 2 `intent`, answer 3
   `check_cmd`. The result has `approved: false`. The agent then calls `log_assumption`
   for each guess behind the proposal.
3. You run `specguard approve` in your own terminal. It shows the spec and those guesses,
   and asks.
4. `get_active_spec` now reports `approved: true`. The agent implements, and logs each
   further guess.
5. It calls `verify_implementation` and relays every warning and failure to you.

specguard cannot make an agent follow this sequence. What it can do is refuse a PASS: a
spec you have not approved fails the check, and its commands are not run.

## The tools

| Tool | Parameters | Returns |
|---|---|---|
| `frame_task` | `rough_idea` | `raw_idea`, `slug`, `keywords`, `candidates`, `unlisted_matches`, `triage_template`, `agent_instruction` |
| `init_spec` | `spec_id`, `touches`, `intent`, `check_cmd`; optional `title` | the spec status, below |
| `get_active_spec` | none | the spec status |
| `log_assumption` | `text` | `assumption` (`spec_id`, `text`, `logged_at`) and `logged_for_spec`, the spec's count |
| `verify_implementation` | none | `spec_id`, `mode`, `results`, `assumptions`, `assumption_log_error`, `strict`, `failed_by`, `passed`, `warnings`, `not_judged` |

The spec status has seven fields: `spec` (the parsed contract), `path`, `line_count`,
`approved`, `next_step`, `assumptions` and `assumption_log_error`. `next_step` is the one
instruction the agent should follow. For a proposal it reads as below; when the project
root is a sub-directory of its repository, it also names the directory to run the command
in.

> Not approved: call log_assumption for every guess in the proposal, which the user is shown
> on approving. Then ask the user to review specs/empty-carts-charged-shipping.spec.yaml and
> run `specguard approve` in their own terminal (never run it yourself), and write no code
> until get_active_spec reports approved. To change the proposal, edit
> specs/empty-carts-charged-shipping.spec.yaml, then ask the user to approve again.

and once you have approved:

> Approved: implement exactly this contract, call log_assumption for every guess you make,
> then call verify_implementation and relay every warning and failure to the user.

`verify_implementation` returns the same object as [`check --json`](reference.md#output).
It has no strict option, so a warning leaves `passed` true and is counted in `warnings`.
On a pass, `not_judged` holds the sentence that no gate judges whether the change does
what the intent says, for the agent to pass on.

## What the tools leave out

- No tool approves a spec, and no result contains the fingerprint an approval records.
- `init_spec` always pins the current commit and refuses a tree with uncommitted changes.
  The CLI's `--base` and `--allow-dirty` have no counterpart.
- `verify_implementation` always runs every gate in implementation mode.
- `log_assumption` needs an active spec. A guess made before `init_spec` belongs in the
  agent's message to you.

A refusal, such as no active spec or uncommitted changes, reaches the agent as a one-line
tool error.
