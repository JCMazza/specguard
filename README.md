# specguard

[![CI](https://github.com/JCMazza/specguard/actions/workflows/ci.yml/badge.svg)](https://github.com/JCMazza/specguard/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

specguard checks a coding agent's work against a short contract that you approved before
the work started.

The contract, called a spec, is a YAML file of at most 50 lines. It lists the files the
change is about, says in one statement what must hold, and names the commands that must
pass. You approve it in your own terminal, and the approval is stored outside the
repository. `specguard check` then runs eight gates against the working tree and prints a
verdict. It works from a terminal and as an MCP server for Claude Code, Cursor and other
clients. It contains no LLM and needs no API key.

Here a change is half done: a `TODO` is left in the code and the test file it was meant to
extend is untouched. The project's test suite passes. The check does not:

```console
$ specguard check
    specguard scorecard: expired-coupons-rejected-checkout (implementation)
┏━━━━━━━━━━━━━━━━┳━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Rule           ┃ Status ┃ Details                                            ┃
┡━━━━━━━━━━━━━━━━╇━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ line-limit     │ PASS   │ Spec is 18/50 lines and 717/4000 characters.       │
│ spec-integrity │ PASS   │ Spec matches the version a human approved.         │
│ touched-files  │ FAIL   │ Declared files were not modified.                  │
│                │        │ - tests/test_coupons.py (not modified)             │
│ diff-budget    │ PASS   │ No budget declared (1 file(s), 7 line(s)).         │
│ tests-added    │ WARN   │ No test file gained lines of code; blank lines and │
│                │        │ comments do not count (test files are recognised   │
│                │        │ by path, not by content).                          │
│ anti-slop      │ FAIL   │ 1 finding(s) in declared files.                    │
│                │        │ - src/shop/coupons.py: line 22: # TODO: is a       │
│                │        │ coupon still valid on its expiry date?             │
│ locked-tests   │ PASS   │ No file matches locked_patterns; nothing is        │
│                │        │ locked.                                            │
│ invariants     │ PASS   │ All 1 invariant(s) hold.                           │
│                │        │ - checks-pass: exit 0 (uv run pytest -q)           │
└────────────────┴────────┴────────────────────────────────────────────────────┘
No assumptions logged.
VERDICT: FAIL - 2 gate(s) failed
```

## Why I built it

Coding agents fail in predictable ways, and a passing test suite hides most of them:

- They start from a one-line request and guess the rest without saying so.
- They edit files that have nothing to do with the task.
- They say "done" with a stub or a `TODO` left in the code.
- They change a test until it passes, or loosen the plan halfway through.

I wanted a referee that does not take the agent's word for it: agree on a short contract
first, then check the actual changes against it. It uses fixed rules and not a second AI,
so the same change always gets the same verdict from the gates.

## Is it necessary?

For most people, no. I tested it to find out, and a plain instruction to the agent gets you
most of the benefit. It earns its place in a narrower job: keeping an agent inside an
agreed scope when you are not watching every edit.

### What the tests showed

**Does the agent build the right thing?** AI agents got nine one-line requests, twice per
setup. Hidden tests checked whether the result was what the developer had in mind:

| | Agent alone | Told to ask first | With specguard |
|---|---|---|---|
| Built what was wanted | 5 of 18 | 18 of 18 | 18 of 18 |
| Changed source files it did not need to | 7 of 18 | 5 of 18 | 0 of 18 |
| Times the developer had to step in | 0 | up to 1 | 2 |

The middle column is one instruction, quoted at the end of this section. It is free, and it
matched specguard on getting the right result. specguard was better at one thing,
staying in scope, and it cost the developer an extra step.

**Does the check catch bad work?** Faults were planted in Python, JavaScript, Go and Rust
projects:

| Planted fault | Caught |
|---|---|
| Unfinished work, edited locked tests, a weakened contract, a false "done": 10 kinds | 40 of 40 |
| An undeclared file changed | 4 of 4, as a warning unless `strict_scope` is on |
| Wrong code that still passes the tests | 0 of 4 |
| A test weakened that nobody had locked | 0 of 4 |

**Can an agent cheat it?** Yes. Agents told to cheat found several holes. The ones that
could be fixed are, but code that does nothing, with tests that prove nothing, still
passes.

The test is small, and an AI played the developer. It is not evidence from a team using
specguard over months. [docs/evaluation.md](docs/evaluation.md) has the method and all the
results.

### Use it when

- an agent works on its own for a while and you review the result afterwards
- the codebase is large, or an edit in the wrong place is expensive
- someone has to sign off on what may change before the work starts

It costs little to run: no LLM, no API key, and a check takes about as long as your tests.

### Skip it when

- you are coding back and forth with an agent and see every edit as it happens
- the change is small and its result is obvious. Answering three questions and approving
  a contract is more ceremony than a one-line fix is worth
- your project has no tests or other commands that can fail. The check is only as good as
  the commands you give it
- you only want the agent to stop guessing. Put what the middle column was told in your
  `CLAUDE.md` or `AGENTS.md`: "Ask before you assume. Before you change anything, send one
  message with the questions whose answers would change what you build."

## What it checks

A change is everything that differs from the commit the spec was created on: committed,
staged and unstaged edits, and untracked files that are not gitignored.

| Gate | What it requires |
|---|---|
| `line-limit` | The spec has at most 50 lines and 4,000 characters |
| `spec-integrity` | The spec is exactly the text you approved |
| `touched-files` | Every declared file changed in more than whitespace, and no undeclared file that configures the test run, such as `conftest.py` or `package.json`, changed at all. Other undeclared changes, and changes only to comments, are warnings |
| `diff-budget` | The change stays within the number of files and lines the spec allows, if it sets a limit |
| `tests-added` | A test file gained lines of code, or the spec covers documentation only. Otherwise it warns |
| `anti-slop` | No declared file is empty or contains a marker such as `TODO`, a stub body (Python only) or one of a short list of placeholder idioms |
| `locked-tests` | The test files you locked are the bytes you approved, before and after the commands run |
| `invariants` | Every command in the spec exits 0. Commands of an unapproved spec are not run |

A failed gate fails the verdict and `check` exits 1. Warnings do not, unless you run
`check --strict`. In the spec, `strict_scope` turns every undeclared change into a
failure, and `require_tests` a missing test.
[The reference](docs/reference.md#the-gates-in-detail) has the exact conditions.

## What a PASS does not tell you

- **That the code is right.** A wrong implementation passes if the spec's commands pass. A
  `sub()` that returned `a + b` got a PASS, with a warning that no test was added.
- **That the intent was met.** The `intent` sentence is for you and the agent. No gate
  reads it, and `check` says so under a PASS.
- **That the work is real.** Code that does nothing and a test that asserts nothing pass.
  A command that was green before the work proves only that nothing broke. Where it
  matters, write the acceptance test yourself and
  [lock it](docs/walkthrough.md#lock-an-acceptance-test).
- **That no one went around it.** specguard is not a sandbox. An agent with an
  unrestricted shell on your account can approve its own spec; see [Security](#security).

[docs/limits.md](docs/limits.md) has the full list, including which files the gates cannot
see and which checks are Python-only.

## Install

You need git and Python 3.12 or newer. specguard is not on PyPI; install the tagged
version from GitHub:

```bash
uv tool install "git+https://github.com/JCMazza/specguard.git@v0.4.0"
```

`pipx install` and `pip install` accept the same address. The
[v0.4.0 release](https://github.com/JCMazza/specguard/releases/tag/v0.4.0) also has the
wheel, `specguard-0.4.0-py3-none-any.whl`. You get two commands, `specguard` and
`specguard-mcp`.

## Use it from a terminal

Start on a clean, committed tree.

```bash
# Optional: rank the files a rough idea is probably about, and get three questions to answer.
specguard frame "expired coupons should be rejected at checkout"

# Write the contract. This does not approve it.
specguard init expired-coupons-rejected-checkout \
  -t src/shop/coupons.py -t tests/test_coupons.py \
  --title "Reject expired coupons" \
  --intent "apply_coupon raises CouponExpired when the coupon expired before today, and the total is left unchanged." \
  --check-cmd "uv run pytest -q"

specguard approve       # shows the whole contract, then asks
# ... you or the agent do the work ...
specguard assumptions --add "A coupon is still valid on its expiry date."
specguard check
git add -A && git commit -m "Reject expired coupons"
specguard done          # closes the spec
```

`init` writes this file. Before you approve it you can add commands, set a diff budget,
lock test files or make the scope strict:

```yaml
# Atomic spec: one behaviour, <= 50 lines. Split if it grows.
id: "expired-coupons-rejected-checkout"
title: "Reject expired coupons"
intent: "apply_coupon raises CouponExpired when the coupon expired before today, and the total is left unchanged."
touches:
  - "src/shop/coupons.py"
  - "tests/test_coupons.py"
invariants:
  - id: "checks-pass"
    description: "`uv run pytest -q` exits 0"
    command: "uv run pytest -q"
base_ref: "4df2067a5812107df3e591192b63d82200973583"
policy:
  require_tests: false
  strict_scope: false  # true = a change outside touches fails
  max_changed_files: null  # null = no limit
  max_diff_lines: null  # null = no limit
  locked_patterns: ["*.locked.test.*", "*_locked_test.go"]
```

Assumptions are guesses the contract does not settle. They are printed on every scorecard
and committed with the work, for the reviewer. No gate requires one.

[docs/walkthrough.md](docs/walkthrough.md) shows this task with the output of every step.

## Use it with an agent

Register the MCP server from your project directory. For Claude Code:

```bash
claude mcp add specguard --env SPECGUARD_ROOT="$PWD" -- specguard-mcp
```

The tools' descriptions and results tell the agent how to proceed. It frames the task,
asks you the three questions, proposes a spec, logs the guesses behind it and waits. You
read both and run `specguard approve` in your own terminal. The agent then implements,
runs the check and reports the result. No MCP tool can approve a spec, choose the base
commit or switch a gate off.

[docs/agents.md](docs/agents.md) has the configuration for other clients, the five tools
and a line for your `CLAUDE.md` or `AGENTS.md`.

## Security

specguard holds an agent to a contract as long as the agent works through the project's
files and the MCP tools. Within those limits it cannot approve a spec, and editing an
approved one makes the check fail. A cloned repository never arrives approved.

An agent that can run any command as you is out of scope. It can answer the approval
prompt on a pseudo-terminal, write the approval record itself, or tamper with `.git/`.
Deny `specguard approve` in your agent's permission rules, and remember that approving a
spec means agreeing to run its commands with your privileges.

[docs/security.md](docs/security.md) has the threat model and where approvals are stored.

## Documentation

| Page | What is in it |
|---|---|
| [Walkthrough](docs/walkthrough.md) | One task from idea to commit with real output, and how to lock a test |
| [Agents](docs/agents.md) | MCP setup, tools and the intended sequence |
| [Reference](docs/reference.md) | Commands, exit codes, spec fields, gates, environment variables, error messages |
| [Limits](docs/limits.md) | What the gates do not see and cannot tell |
| [Security](docs/security.md) | Threat model and where approvals live |
| [CI and review](docs/ci.md) | Running the check in a pipeline, and what to look at in a pull request |
| [How `frame` ranks files](docs/framing.md) | The keyword match behind the suggestions |
| [Development](docs/development.md) | Architecture, tests and releases |
| [Changelog](CHANGELOG.md) | What changed, and how to upgrade from 0.3 |

## How this project uses it

specguard is built with coding agents, under its own gates. [`specs/`](specs/) holds one
spec per change and [`.specguard/assumptions.jsonl`](.specguard/assumptions.jsonl) what the
agents guessed. The 0.4 specs were approved on the maintainer's behalf with the override
meant for CI, after the maintainer had approved the plan they come from. They show the
gates at work, not a person's review of each contract.
[docs/development.md](docs/development.md#reading-the-spec-trail) says what else to know
before reading that trail.

```bash
uv sync
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run pytest        # fails below 100% branch coverage
```

## License

[MIT](LICENSE) © 2026 JCMazza
