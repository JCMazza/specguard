# specguard

[![CI](https://github.com/JCMazza/specguard/actions/workflows/ci.yml/badge.svg)](https://github.com/JCMazza/specguard/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

A referee for coding agents: you approve a small written contract, and a deterministic
check holds the diff to it.

specguard turns a rough request into a spec of at most 50 lines: the files the change may
touch, one statement of intent, and the commands that must pass. You approve that text in
your own terminal. The approval is kept outside the repository, so an agent that works
through the project's files and the MCP tools can propose a contract but cannot approve
one, and cannot weaken an approved one without the check failing. `specguard check` then
runs eight gates against the working tree.

It works from a terminal and with any MCP client that can start a stdio server (Claude
Code, Cursor and others). It contains no LLM and needs no API keys. It is not a sandbox:
an agent with an unrestricted shell on your account is out of scope, and the
[security model](#security-model) says why.

## Why

| What goes wrong | What specguard does |
|---|---|
| The agent starts coding from a one-line request and guesses the rest | `frame` ranks the files the request most likely concerns and prints three questions: scope, failure behaviour, proof. Over MCP the result tells the agent to stop and ask them |
| The task grows while it is being done | The spec lists the files the change may touch. A listed file left unchanged fails; a change outside the list warns, or fails under `strict_scope` |
| "Done" with placeholders left in | `anti-slop` scans the declared files for `TODO`-style markers and placeholder idioms, and Python files for stub bodies |
| Tests are edited until they pass | Files matching `locked_patterns` are hashed when you approve. A later edit, deletion or addition fails until you approve again |
| The contract is weakened mid-task | Any edit to the spec voids the approval: the check fails and the spec's commands are not run until you approve the new text |
| Guesses end up in the code unseen | The agent is told to log each guess. The log is printed on every scorecard and before every approval. No gate requires an entry |

[What a PASS means, and what it does not](#what-a-pass-means-and-what-it-does-not) lists
what these gates leave unchecked.

## How it works

```text
  you or the agent                      specguard
  ----------------                      ---------
  a rough idea               frame      keywords, up to 5 candidate files, 3 questions
  the answers                init       specs/<id>.spec.yaml: at most 50 lines, pinned to
                                        the current commit, not approved
  you, at a terminal         approve    shows the whole contract, then records your
                                        approval outside the repository
  the agent implements and logs its guesses
                             check      8 gates: PASS, PASS with warnings, or FAIL
  you commit                 done       closes the spec
```

## Install

specguard needs Python 3.12 or newer (CI runs 3.12, 3.13 and 3.14) and git.

```bash
uv tool install "git+https://github.com/JCMazza/specguard.git@v0.4.0"
```

With pipx, or with pip into the active environment:

```bash
pipx install "git+https://github.com/JCMazza/specguard.git@v0.4.0"
pip install "git+https://github.com/JCMazza/specguard.git@v0.4.0"
```

Or download `specguard-0.4.0-py3-none-any.whl` from the
[v0.4.0 release](https://github.com/JCMazza/specguard/releases/tag/v0.4.0) and install the
file:

```bash
uv tool install ./specguard-0.4.0-py3-none-any.whl
```

Each of these installs two commands: `specguard` (the CLI) and `specguard-mcp` (the MCP
server). specguard is not published to PyPI.

## Quick start

The output below is from a small Python project with a `src/shop` package, run in an
80-column terminal. specguard measures a change as the difference between a pinned commit
and the working tree, so start every task from a clean, committed tree.

**1. Frame the idea.** `frame` extracts keywords, ranks the files that match them and
prints three questions:

```console
$ specguard frame "expired coupons should be rejected at checkout"
╭────────────────────────────── specguard frame ───────────────────────────────╮
│ Slug: expired-coupons-rejected-checkout                                      │
│ Keywords: expired, coupons, rejected, checkout                               │
╰──────────────────────────────────────────────────────────────────────────────╯
    Candidate seams (path hits x3, symbol hits x2)
┏━━━┳━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━┳━━━━━━━━━━━━━━━┓
┃ # ┃ File                   ┃ Score ┃ Matched terms ┃
┡━━━╇━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━╇━━━━━━━━━━━━━━━┩
│ 1 │ src/shop/coupons.py    │ 5     │ coupons       │
│ 2 │ src/shop/checkout.py   │ 3     │ checkout      │
│ 3 │ tests/test_checkout.py │ 3     │ checkout      │
│ 4 │ tests/test_coupons.py  │ 3     │ coupons       │
└───┴────────────────────────┴───────┴───────────────┘
╭───────────────────────── Triage: answer, then init ──────────────────────────╮
│ Task: expired coupons should be rejected at checkout                         │
│ Proposed spec id: expired-coupons-rejected-checkout                          │
│                                                                              │
│ Answer in shorthand, e.g. '1a 2b 3a':                                        │
│                                                                              │
│ 1. Scope & owning seam: Which files should be locked into `touches`?         │
│    [a] Only the top match: src/shop/coupons.py                               │
│    [b] All 4 candidates: src/shop/coupons.py, src/shop/checkout.py,          │
│ tests/test_checkout.py, tests/test_coupons.py                                │
│    [c] A different seam: I will name the files                               │
│                                                                              │
│ 2. Edge case / failure invariant: When the unhappy path of 'expired coupons  │
│ rejected checkout' triggers, what must hold?                                 │
│    [a] Fail fast: reject with a clear error and leave state unchanged        │
│    [b] Serialize: queue or lock so concurrent operations apply in a          │
│ consistent order                                                             │
│    [c] Recover: retry or roll back to the last consistent state, then report │
│                                                                              │
│ 3. Verification gate: Which deterministic command will prove the invariant?  │
│    [a] A focused test: pytest -q                                             │
│ tests/test_expired_coupons_rejected_checkout.py                              │
│    [b] The full suite: pytest -q                                             │
│    [c] Another deterministic command: I will name it                         │
│                                                                              │
│ Then lock it: specguard init expired-coupons-rejected-checkout -t <file> ... │
│ --intent "<invariant>" --check-cmd "<command>"                               │
╰──────────────────────────────────────────────────────────────────────────────╯
```

The ranking is a keyword match on paths and declared names, not an understanding of the
code ([how `frame` ranks files](docs/framing.md)). Treat the list as a suggestion. Here the
answer is `1c 2a 3c`: the coupon module and its test file, fail fast, and the project's own
test command.

**2. Write the contract.** `init` writes `specs/<id>.spec.yaml`, pins the current commit as
the base of the diff and makes the spec active. It does not approve it.

```console
$ specguard init expired-coupons-rejected-checkout \
    -t src/shop/coupons.py -t tests/test_coupons.py \
    --title "Reject expired coupons" \
    --intent "apply_coupon raises CouponExpired when the coupon expired before today, and the total is left unchanged." \
    --check-cmd "uv run pytest -q"
╭────────────────── spec: expired-coupons-rejected-checkout ───────────────────╮
│ Title: Reject expired coupons                                                │
│ File: specs/expired-coupons-rejected-checkout.spec.yaml (18 lines)           │
│ Base: e4d0201b0c23334bad80e0dc66137dad9d43927f (current HEAD)                │
│ Approval: NOT APPROVED                                                       │
│ Intent: apply_coupon raises CouponExpired when the coupon expired before     │
│         today, and the total is left unchanged.                              │
│ Touches:                                                                     │
│   - src/shop/coupons.py                                                      │
│   - tests/test_coupons.py                                                    │
│ Invariants (each command runs without a shell):                              │
│   - checks-pass: `uv run pytest -q` exits 0                                  │
│     runs: uv run pytest -q                                                   │
│ Policy:                                                                      │
│   require_tests: false  (tests-added gate only warns)                        │
│   strict_scope: false  (changes outside touches only warn)                   │
│   max_changed_files: null  (no limit on changed files)                       │
│   max_diff_lines: null  (no limit on changed lines)                          │
│   locked_patterns: ["*.locked.test.*"]                                       │
│ Locked files (0): no file matches locked_patterns                            │
╰──────────────────────────────────────────────────────────────────────────────╯
No assumptions logged.
Review it, then run `specguard approve`.
```

`init` writes one invariant and the default policy. Anything more (further commands, a diff
budget, locked tests, `strict_scope`) you add by editing the file before you approve it;
[The spec](#the-spec) shows the format.

**3. Approve it.** `approve` prints the same panel, with the approval line reading
`Approval: waiting for your answer`, and then asks:

```console
$ specguard approve
No assumptions logged.
Approve this contract, including its commands? [y/N]: y
Approved specs/expired-coupons-rejected-checkout.spec.yaml (6bae60e8d6f5). Implement it, then run `specguard check`.
```

`approve` is the only command that records an approval, and it needs an interactive
terminal. Run from a pipe or an agent's shell it prints the panel, refuses with one
`error:` line and exits 2. Until the spec is approved, `check` fails and the spec's
commands are not run.

**4. Implement, and log each guess.** You or the agent write the code. A guess that the
contract does not settle goes into the log:

```bash
specguard assumptions --add "A coupon is still valid on its expiry date; it is rejected from the next day."
```

**5. Check.**

```console
$ specguard check
    specguard scorecard: expired-coupons-rejected-checkout (implementation)
┏━━━━━━━━━━━━━━━━┳━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Rule           ┃ Status ┃ Details                                            ┃
┡━━━━━━━━━━━━━━━━╇━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ line-limit     │ PASS   │ Spec is 18/50 lines and 697/4000 characters.       │
│ spec-integrity │ PASS   │ Spec matches the version a human approved.         │
│ touched-files  │ PASS   │ All 2 declared files modified.                     │
│ diff-budget    │ PASS   │ No budget declared (2 file(s), 29 line(s)).        │
│ tests-added    │ PASS   │ 1 test file(s) gained lines.                       │
│                │        │ - tests/test_coupons.py                            │
│ anti-slop      │ PASS   │ No slop detected in 2 file(s): marker words and    │
│                │        │ placeholder idioms in any text, stub bodies in     │
│                │        │ Python only.                                       │
│ locked-tests   │ PASS   │ No file matches locked_patterns; nothing is        │
│                │        │ locked.                                            │
│ invariants     │ PASS   │ All 1 invariant(s) hold.                           │
└────────────────┴────────┴────────────────────────────────────────────────────┘
Assumptions logged (1):
  - A coupon is still valid on its expiry date; it is rejected from the next
    day.
VERDICT: PASS - all 8 gates passed
```

The last line is the verdict: `PASS - all 8 gates passed`,
`PASS with N warning(s) - no gate failed; review them` or `FAIL - N gate(s) failed`. The
exit code is 0 for the first two and 1 for the third. With `check --strict` a warning
fails the run as well, and the verdict reads
`FAIL - N warning(s), which --strict does not allow`.

**6. Commit, then close the spec.** Commit the spec and `.specguard/assumptions.jsonl`
with the work.

```console
$ git add -A && git commit -q -m "Reject expired coupons"
$ specguard done
Closed expired-coupons-rejected-checkout.
```

The next `init` refuses to start while files have uncommitted changes, because they would
be counted as the new spec's work.

## With an agent (MCP)

`specguard-mcp` serves five tools over stdio. Register it with the project root in
`SPECGUARD_ROOT`. In Claude Code, from the project directory:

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

| Tool | Parameters | Returns |
|---|---|---|
| `frame_task` | `rough_idea` | `raw_idea`, `slug`, `keywords`, `candidates`, `triage_template`, `agent_instruction` |
| `init_spec` | `spec_id`, `touches`, `intent`, `check_cmd`; optional `title` | the spec status, below |
| `get_active_spec` | none | the spec status |
| `log_assumption` | `text` | `assumption` (`spec_id`, `text`, `logged_at`) and `logged_for_spec`, the spec's count |
| `verify_implementation` | none | `spec_id`, `mode`, `results`, `assumptions`, `assumption_log_error`, `strict`, `passed`, `warnings` |

The spec status has seven fields: `spec` (the parsed contract), `path`, `line_count`,
`approved`, `next_step`, `assumptions` and `assumption_log_error`. `next_step` is the one
instruction the agent should follow. For a proposal it reads:

> Not approved: ask the user to review specs/empty-carts-charged-shipping.spec.yaml and run
> `specguard approve` in their own terminal (never run it yourself), and write no code
> until get_active_spec reports approved. To change the proposal, edit
> specs/empty-carts-charged-shipping.spec.yaml, then ask the user to approve again.

and once you have approved:

> Approved: implement exactly this contract, call log_assumption for every guess you make,
> then call verify_implementation and relay every warning and failure to the user.

The intended sequence:

1. The agent calls `frame_task`, shows you the candidate files and the three questions,
   and waits.
2. It calls `init_spec` with your answers: answer 1 is `touches`, answer 2 is `intent`,
   answer 3 is `check_cmd`. The result has `approved: false`.
3. You read the spec and run `specguard approve` in your own terminal.
4. `get_active_spec` now reports `approved: true`. The agent implements, calling
   `log_assumption` for each guess.
5. It calls `verify_implementation` and relays every warning and failure to you.

What the MCP surface does not offer, by design: no tool approves; `init_spec` always pins
the current commit (the CLI's `--base` has no counterpart) and refuses a tree with
uncommitted changes; `verify_implementation` always runs in implementation mode; no result
contains the approval fingerprint. `log_assumption` needs an active spec, so a guess made
before `init_spec` belongs in the agent's message to you.

The tool descriptions and the server's instructions already tell the agent all of this. A
line in your `CLAUDE.md` or `AGENTS.md` only has to make the agent use the tools:

```markdown
For any change that is not a trivial edit, use the specguard MCP tools: start with
`frame_task`, follow each result's instructions, and do not say a task is done before
`verify_implementation` has passed. Never run `specguard approve`.
```

## What a PASS means, and what it does not

Each gate reports PASS, WARN or FAIL. A FAIL fails the verdict; a WARN does so only under
`check --strict`. A change is anything that differs from the spec's base commit:
committed, staged and unstaged edits, and untracked files that are not gitignored. What a
PASS of each gate shows:

| Gate | What its PASS shows |
|---|---|
| `line-limit` | The spec file is at most 50 lines and 4,000 characters |
| `spec-integrity` | The spec file is the text that was approved on this machine, for this checkout |
| `touched-files` | Every file in `touches` changed in more than whitespace or comments, and nothing else changed |
| `diff-budget` | The change is within `max_changed_files` and `max_diff_lines`, where the spec sets them |
| `tests-added` | At least one file that is a test by its path has gained lines of code; blank lines and comments do not count |
| `anti-slop` | No declared file is empty, unreadable, or holds a marker or placeholder that specguard knows |
| `locked-tests` | Every file matching `locked_patterns` has the bytes it had at approval, and none was added or deleted |
| `invariants` | Each approved command exited 0 just now |

By default two of these are warnings, not failures: a change outside `touches` (until the
spec sets `strict_scope`) and the absence of new tests (until it sets `require_tests`).
[The gates in detail](docs/reference.md#the-gates-in-detail) lists every condition.

What a PASS leaves unchecked:

- **Intent is prose.** No gate reads the `intent` sentence. It is there for you and for
  the agent.
- **A command that was already green only guards regressions.** `invariants` shows that a
  command exits 0 now, not that the change made it do so. Prefer a command that fails
  until the work is done, such as a test file that does not exist yet or a locked
  acceptance test.
- **A plausible but wrong implementation passes when the tests pass.** In a throwaway
  project a `sub()` that returned `a + b` got `PASS with 1 warning(s)`: the declared files
  had changed, held no placeholder, and the spec's only command was already green.
- **Tests the agent wrote are only as good as the agent.** `tests-added` counts lines; a
  test that asserts nothing counts too. Unless a person writes acceptance tests and
  [locks](#locked-tests) them, the agent marks its own work.
- **Some files are invisible.** gitignored files are never listed, counted or scanned,
  although your commands still load them. When the project root is a subdirectory of a
  repository, changes above it (a `conftest.py` one level up) are not seen.
- **Most anti-slop detectors are for Python.** Stub bodies (`pass`, `...`, a bare
  `return`, a docstring and nothing else) and `raise NotImplementedError` are found in
  `.py` files only. Every other text file gets a line scan for the upper-case markers
  `TODO`, `FIXME`, `XXX` and `HACK`, the `@todo` tag, and four idioms: Rust `todo!(` and
  `unimplemented!(`, Go `panic("not implemented")`, JavaScript and TypeScript
  `throw new Error("not implemented")`. An empty `fn f() {}` passes. Only the files in
  `touches` are scanned.
- **Whoever can write `.git/` can hide a change.** Change detection asks git, and git
  believes its own directory.
- **The terminal check on `approve` is a speed bump, not a sandbox.** See the
  [security model](#security-model).

[docs/limits.md](docs/limits.md) has the full list.

## The spec

This is the file `init` wrote in the quick start. Specs are YAML (`.spec.yaml`,
`.spec.yml`) or TOML (`.spec.toml`), at most 50 lines and 4,000 characters.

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
base_ref: "e4d0201b0c23334bad80e0dc66137dad9d43927f"
policy:
  require_tests: false
  strict_scope: false  # true = a change outside touches fails
  max_changed_files: null  # null = no limit
  max_diff_lines: null  # null = no limit
  locked_patterns: ["*.locked.test.*"]
```

| Field | Meaning |
|---|---|
| `id` | Lower-case letters, digits, `-` and `_`. Assumptions are keyed by it, so use a new id for a new contract |
| `title`, `intent` | Shown in the review panel. No gate reads them |
| `touches` | Project-relative file paths. Each must change; a file that does not exist yet may be listed |
| `invariants` | Commands that must exit 0. Each is one command, run from the project root without a shell |
| `base_ref` | The full commit id the change is measured from. `init` writes it; a hand-written spec needs the output of `git rev-parse HEAD` |
| `policy` | Optional. The values below are the defaults |

| Policy field | Default | Effect |
|---|---|---|
| `require_tests` | `false` | `true`: `tests-added` fails when no test file gained lines, where it would warn |
| `strict_scope` | `false` | `true`: a change outside `touches` fails `touched-files`, where it would warn |
| `max_changed_files` | `null` | A number: `diff-budget` fails when more files changed |
| `max_diff_lines` | `null` | A number: `diff-budget` fails when added plus deleted lines exceed it |
| `locked_patterns` | `["*.locked.test.*"]` | The files an approval locks. A pattern without `/` matches the file name at any depth; one with `/` matches the project-relative path. Case-sensitive. `[]` locks nothing |

Because no shell reads a command, shell syntax in it is refused when the spec is created
or loaded: `&&`, `||`, `;`, `|`, `&`, command substitution, a word that starts with a
redirection, and a leading `NAME=value`. Write `sh -c "..."` when you want a shell and
`env NAME=value ...` to set a variable. `$VAR` and globs are passed to the program as
written; nothing expands them. Prefer a command that finds its own environment, such as
`uv run pytest -q` or `npm test`: a bare `pytest` is looked up on the `PATH` of the
specguard process, which for the MCP server is whatever the client started it with.

[docs/reference.md](docs/reference.md) has the full rules for `touches`, commands and YAML.

## Locked tests

A locked file is one that the agent may run but not change. Write the acceptance test
yourself, approve, and only then let the agent implement:

1. `specguard init ...`, as in the quick start.
2. Write the acceptance test, and name a pattern for it in the spec's `locked_patterns`.
   Use a file name your test runner collects. pytest collects `tests/test_shipping_locked.py`
   and ignores `shipping.locked.test.py`, so a pytest project needs
   `locked_patterns: ["test_*_locked.py"]`. `node --test` runs `shipping.locked.test.js`,
   which the default pattern already matches.
3. `specguard approve`. The panel ends with the policy and the files this approval locks:

```console
$ specguard approve
│ Policy:                                                                      │
│   require_tests: false  (tests-added gate only warns)                        │
│   strict_scope: true                                                         │
│   max_changed_files: null  (no limit on changed files)                       │
│   max_diff_lines: null  (no limit on changed lines)                          │
│   locked_patterns: ["test_*_locked.py", "conftest.py"]                       │
│ Locked files (1): tests/test_shipping_locked.py                              │
╰──────────────────────────────────────────────────────────────────────────────╯
No assumptions logged.
Approve this contract, including its commands? [y/N]: y
Approved specs/free-shipping-threshold.spec.yaml (bb2bd581d62f). Implement it, then run `specguard check`.
```

4. The agent implements. `check` compares the locked files, byte for byte, with what was
   approved. After an edit to the locked test its row of the scorecard reads:

```text
│ locked-tests   │ FAIL   │ Locked tests differ from the approved snapshot. If │
│                │        │ the change is intended, the user runs `specguard   │
│                │        │ approve` again.                                    │
│                │        │ - modified: tests/test_shipping_locked.py          │
```

Only `approve` changes what is locked, and each `approve` pins the files as they are at
that moment. When they differ from your last approval, the panel says so before it asks;
read that part before you answer:

```text
│ Locked files (1): tests/test_shipping_locked.py                              │
│ Changed since your last approval:                                            │
│   - modified: tests/test_shipping_locked.py                                  │
╰──────────────────────────────────────────────────────────────────────────────╯
No assumptions logged.
Approve this contract, including its commands? [y/N]: n
Not approved. Nothing was recorded.
```

A locked test can be left untouched and still be switched off from another file. The spec
above also locks `conftest.py` and sets `strict_scope: true`, so a `tests/conftest.py`
that tells pytest to ignore the locked file fails two gates: `touched-files` lists it as
a change outside the scope, and `locked-tests` reports
`added after approval: tests/conftest.py`.

Limits worth knowing:

- Locks belong to the active spec. A file that one spec locked is not protected under a
  later spec unless that spec's `locked_patterns` match it too.
- gitignored files are never locked. Ignore caches such as `__pycache__/`; otherwise a
  directory pattern like `tests/acceptance/*` reports each new cache file as added.
- `check --mode authoring` skips the comparison. It is a CLI option; the MCP tools have no
  such mode.
- Deleting a spec and creating it again with `init` discards its earlier approval, so the
  next `approve` has nothing to compare the locked files with.

## Security model

specguard is a referee for an agent that plays by the rules of its tools. It is not a
sandbox.

**You, at a terminal, are trusted.** Only `specguard approve` records an approval. It shows
the whole contract first: every file, each command as the argument list that will run,
each policy value (with a note where a value switches a gate off), the locked files and
what changed in them since your last approval. `init` and `use` never approve.

**An agent working through the project's files and the MCP tools** can read the contract,
propose one, log assumptions and run the check. It cannot approve: no MCP tool does, and
`specguard approve` without an interactive terminal is refused. If it edits the spec, the
approval is void, the check fails and the commands are not run. It cannot choose the base
commit or the check mode over MCP.

**Repository content is untrusted data.** A clone cannot arrive approved, because nothing
in the repository carries an approval. Specs are parsed as plain data: YAML tags that
change a value, merge keys and duplicate keys are rejected. specguard reads and writes
project files only inside the project root. Commands run without a shell, with standard
input closed, and a bare program name is resolved only from absolute `PATH` entries, never
from the working directory. Text from files and agents is displayed without terminal
control characters, and the review panel spells out invisible Unicode characters as
`<U+202E>`.

**Out of scope: an agent with an unrestricted shell on your account.** It can run
`specguard approve` on a pseudo-terminal, set the override variable described below, or
write the approval record directly. The terminal check raises the cost of approving by
accident or by habit; it does not stop a process that sets out to do it. The same holds
for `.git/`: whoever can write there can hide a change from every gate. If you need those
guarantees, run the agent where it cannot reach your state directory or `.git/`.

What you can do with an ordinary setup:

- Deny `specguard approve` in the agent's permission rules. In Claude Code that is a
  `Bash(specguard approve:*)` entry under `permissions.deny`.
- Keep `SPECGUARD_ALLOW_HEADLESS_APPROVAL` out of every environment an agent runs in.
- Remember what a spec's commands are: code from the repository, run with your
  privileges and your environment once you approve.

### Where approvals live

The active-spec pointer and the approvals are one JSON file per project in a per-user
state directory:

| Platform | State directory |
|---|---|
| any, when `SPECGUARD_STATE_DIR` is set | that directory |
| Linux and other Unix | `$XDG_STATE_HOME/specguard` when that is an absolute path, else `~/.local/state/specguard` |
| macOS | `~/Library/Application Support/specguard` |
| Windows | `%LOCALAPPDATA%\specguard` |

The state directory must be an absolute path outside the project; a relative one, or one
inside the project root, is refused before anything is read. The CLI you approve with and
the MCP server must use the same one.

Approvals are per user and per checkout path. A fresh clone, a second worktree, a moved
project and another machine each start with no active spec and no approval: run
`specguard use specs/<id>.spec.yaml` and then `specguard approve` there, once.

`SPECGUARD_ALLOW_HEADLESS_APPROVAL=1` lets `approve` run without a terminal. It exists for
CI, where the pipeline stands for a decision a person already made. Do not set it in a
shell profile.

## CI and reviewers

A CI job has no state, so it activates the spec, approves it for itself and checks. For a
workflow that runs on `pull_request`:

```yaml
- uses: actions/checkout@v4
  with:
    # The branch itself: a merge with main would count main's commits as this spec's work.
    ref: ${{ github.event.pull_request.head.sha }}
    fetch-depth: 0   # the spec pins a base commit; a shallow clone does not have it
- run: pipx install "git+https://github.com/JCMazza/specguard.git@v0.4.0"
- run: specguard use specs/<id>.spec.yaml
- run: specguard approve --yes
  env:
    SPECGUARD_ALLOW_HEADLESS_APPROVAL: "1"
- run: specguard check --strict
```

Be clear about what this proves. The job approves whatever the branch contains, so
`spec-integrity` and `locked-tests` pass by construction. What CI adds is the other six
gates on a clean machine: scope, budget, tests, placeholders and the spec's commands.
`--strict` makes a warning fail the job.

The human check is the review. In a pull request, look at:

- **The spec diff.** A spec that was added shows the contract. A spec that was edited
  after the work started shows how the contract moved: more files in `touches`, a
  different command, a loosened policy.
- **The assumption log**, `.specguard/assumptions.jsonl`: one JSON line per guess.
- **The verdict and its warnings.** A PASS with warnings names files outside the scope or
  the absence of new tests. Decide whether each matters. `--strict` is a CLI option; an
  agent's `verify_implementation` result reports `warnings` as a count beside `passed`.
- **Locked files.** A diff in a file the spec locks means someone approved again after
  changing it.

## Reference

```text
specguard [-C ROOT] [-v] [--version] COMMAND
```

| Command | What it does | Options |
|---|---|---|
| `frame IDEA` | Rank candidate files for a rough idea and print the three questions | `--top N`: at most N candidates, 1 to 20, default 5; `--json` |
| `init ID` | Write `specs/ID.spec.yaml`, pin the base commit, make the spec active. Never approves. Refuses while files have uncommitted changes | `-t/--touch FILE` (required, repeat per file); `--intent TEXT` (required); `--title TEXT` (default: the id); `--check-cmd CMD`: the command that must exit 0 (when left out, `init` names the test command it chose for the declared files, or stops and asks for the option); `--base REF` (default `HEAD`); `--allow-dirty`: start anyway, and count the uncommitted changes as this spec's work |
| `use PATH` | Make an existing spec file active. Never approves. At a terminal, an approval you gave that file earlier still counts; anywhere else it does not, until you approve again | |
| `show` | Print the review panel of the active spec | |
| `approve` | Print the whole contract, ask, and record your approval of that text and of the locked files. Needs an interactive terminal | `-y/--yes`: skip the question, not the terminal check |
| `check` | Run every gate | `-m/--mode authoring\|implementation` (default `implementation`); `--json`; `--strict`: exit 1 on a warning too |
| `assumptions` | List the active spec's assumptions, oldest first | `-a/--add TEXT`: log one first; `--all`: every spec's |
| `done` | Close the active spec. Its approval is kept | |

Global options: `-C/--root DIR` sets the project root (default: `$SPECGUARD_ROOT`, then
the working directory), `-v/--verbose` writes debug logs to stderr, `--version` prints the
version, and `-h/--help` works on every command. specguard does not search parent
directories: run it from the project root.

| Exit code | Meaning |
|---|---|
| `0` | The command did what it was asked. For `check`: no gate failed |
| `1` | `check` only: a gate failed, or a gate warned under `--strict` |
| `2` | A usage error, or a failure you can fix: no active spec, an invalid spec, `approve` without a terminal. One `error:` line on stderr, nothing on stdout (`approve` prints the panel first) |
| `3` | `approve` only: you answered no. Nothing was recorded |

`--json` changes what `check` and `frame` print and nothing else: the exit codes are the
same, and an error is still a line on stderr, not a JSON object.

| Variable | Read by | Meaning |
|---|---|---|
| `SPECGUARD_ROOT` | CLI, MCP server | The project root. `-C` overrides it for one CLI command |
| `SPECGUARD_STATE_DIR` | CLI, MCP server | Where the active-spec pointer and approvals are kept; see [Where approvals live](#where-approvals-live) |
| `SPECGUARD_ALLOW_HEADLESS_APPROVAL` | CLI | `1` lets `approve` and `use` act as if a person were at a terminal. For CI |
| `SPECGUARD_LOG_LEVEL` | MCP server | Log level on stderr, default `INFO` |

| File | What it is | Commit it? |
|---|---|---|
| `specs/<id>.spec.yaml` | The contract | Yes |
| `.specguard/assumptions.jsonl` | The assumption log, one JSON line per entry | Yes |

Those are the only files specguard writes in a project. If you commit the log, add these
two lines to `.gitattributes`, so that two branches which each logged an assumption merge
without a conflict in a local merge or rebase:

```text
.specguard/assumptions.jsonl text eol=lf merge=union
specs/*.spec.* text eol=lf
```

[docs/reference.md](docs/reference.md) covers the review panel, the JSON output and what to
do about each error message. The [changelog](CHANGELOG.md) lists what to change when you
upgrade from 0.3.

## Does it help?

See [docs/evaluation.md](docs/evaluation.md).

## How this project uses it

specguard is built with coding agents, under its own gates. [`specs/`](specs/) holds one
spec per change, and [`.specguard/assumptions.jsonl`](.specguard/assumptions.jsonl) holds
what the agents guessed along the way. Read that trail for what it is:

- The 0.4 specs were approved on the maintainer's behalf, with the headless override,
  after the maintainer approved the plan they come from. They show the gates at work, not
  a person's review of each contract. In several cases the agent changed `touches` during
  the work and approved the new text itself; the assumption log says where.
- The eighteen specs from 0.2 and 0.3 predate several gates, among them approval outside
  the repository, the locked-file snapshot and `strict_scope`. `release-0-3-0` describes a
  release that was never tagged.
- Some specs declare more than twenty files. Those are batches, not the single behaviour
  the format asks for.
- The initial build has no spec, and neither do a few later commits: the packaging commit
  for 0.2 and small repairs made while merging branches for 0.4.
- A spec is pinned to the commit it started from, so it verifies at the commit that
  introduced it, not at `HEAD`.
- No spec in the trail locks an acceptance test. The suite covers that workflow in
  [`tests/test_locked_workflow.py`](tests/test_locked_workflow.py).

## Development

```bash
uv sync
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run pytest        # fails below 100% branch coverage
```

[docs/development.md](docs/development.md) describes the architecture, which of the rules
in [`CLAUDE.md`](CLAUDE.md) a test enforces, CI and how a release is cut.

## Limitations

The ones most likely to matter; [docs/limits.md](docs/limits.md) has the rest.

- Paths are compared exactly as git reports them. `touches: [src/Login.py]` does not
  match git's `src/login.py`, even where the filesystem ignores case.
- After a merge or a rebase onto newer upstream work, the commits that came in count as
  this spec's change. Finish a spec before you integrate, or start a new one afterwards.
- `frame` matches English words by spelling. *parsing* does not match *parser*, and a
  product name written as one word is split (*JavaScript* becomes *java*, *script*).
- A background process that a command starts and abandons within about 50 milliseconds
  can outlive the check.
- specguard needs a git repository with at least one commit.

## License

[MIT](LICENSE) © 2026 JCMazza
