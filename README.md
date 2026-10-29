# specguard

[![CI](https://github.com/JCMazza/specguard/actions/workflows/ci.yml/badge.svg)](https://github.com/JCMazza/specguard/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

**Specs your coding agent can't fake.**

specguard is a deterministic referee for Spec-Driven Development. It works with Claude Code,
Cursor, Codex, OpenCode or any MCP client, and with humans at a terminal. It turns vague
requests into small, explicit contracts, then checks that the code actually delivered them.

It contains no LLM and needs no API keys. specguard gathers evidence and enforces rules;
the human (or the host agent) supplies the judgement.

---

## Why

Coding agents fail in predictable ways:

| Failure | What specguard does |
|---|---|
| Starting from a one-line brain dump, reading the wrong files, guessing silently | **`frame`** grounds the idea in your codebase and forces a 3-question triage before any spec is written |
| Specs that bloat into vague essays | **Atomic specs**, hard-capped at 50 lines, one behaviour each |
| "Done!" with untouched files, stubs and `TODO`s | **Verification gates** that read the actual diff and source |
| Tests quietly edited until they pass | **Locked tests** that cannot change during implementation |
| Contracts quietly weakened mid-task | **Human approval**: agents can propose a spec, only a human can approve it, and any later edit voids the approval |
| Unstated guesses baked into the code | An **assumption log** the agent must write to |

## How it works

```text
  "fix race condition when user          specguard frame
   interrupts voice stream"      ───▶    keywords · top-5 candidate files · 3 questions
                                                           │
                                         you answer  "1a 2b 3a"
                                                           │
                                         specguard init    ▼
                                         specs/<id>.spec.yaml  (≤ 50 lines, pinned base commit,
                                                                approved by you)
                                                           │
                                         agent codes, logs assumptions
                                                           │
                                         specguard check   ▼
                                         8 gates ──▶ PASS (exit 0) / FAIL (exit 1)
```

## Install

specguard needs **Python 3.12+** and **git**. The repository is private for now, so install
from GitHub (with your usual git credentials) or from a release wheel:

```bash
# Latest release, straight from the repository
uv tool install "git+ssh://git@github.com/JCMazza/specguard.git@v0.3.0"

# Or download the wheel from the GitHub Release page and install it
uv tool install ./specguard-0.3.0-py3-none-any.whl
```

Either way you get two commands: `specguard` (CLI) and `specguard-mcp` (MCP server).
`pipx install` accepts the same sources.

## Quick start: frame → init → log assumptions → check

specguard compares your working tree with a real commit, so start from a committed repo:

```bash
git add -A && git commit -m baseline
```

**1. Frame the rough idea.** specguard extracts keywords, ranks the files that most
plausibly own the change, and prints three questions (output abridged):

```console
$ specguard frame "anti-slop should flag stub bodies in JavaScript arrow functions"
Slug: anti-slop-flag-stub-bodies
Keywords: anti, slop, flag, stub, bodies, java, script, arrow, functions

 # │ File                                  │ Score │ Matched terms
 1 │ src/specguard/rules/anti_slop_rule.py │ 10    │ anti, slop
 2 │ tests/test_slop_detectors.py          │ 9     │ slop, flag, stub, bodies
 ...

Answer in shorthand, e.g. '1a 2b 3a':

1. Scope & owning seam: Which files should be locked into `touches`?
   [a] Only the top match: src/specguard/rules/anti_slop_rule.py
   [b] All 5 candidates: ...
   [c] A different seam: I will name the files

2. Edge case / failure invariant: When the unhappy path of 'anti slop flag stub bodies' triggers, what must hold?
   [a] Fail fast: reject with a clear error and leave state unchanged
   [b] Serialize: queue or lock so concurrent operations apply in a consistent order
   [c] Recover: retry or roll back to the last consistent state, then report

3. Verification gate: Which deterministic command will prove the invariant?
   [a] A new focused test: pytest -q tests/test_anti_slop_flag_stub_bodies.py
   [b] The full suite: pytest -q
   [c] Another deterministic command: I will name it
```

**2. Lock the answers into a spec.** `init` writes `specs/<id>.spec.yaml`, pins the current
commit as the diff base, makes the spec active and records your approval of its exact text:

```bash
specguard init anti-slop-flag-stub-bodies \
  -t src/specguard/rules/slop_detectors.py -t tests/test_slop_detectors.py \
  --intent "Arrow functions with empty bodies are reported as stubs" \
  --check-cmd "pytest -q tests/test_slop_detectors.py"
```

**3. Log every assumption** made while implementing:

```bash
specguard assumptions --add 'Only "=> {}" counts as empty; "=> undefined" is real code.'
```

**4. Check the work.** Every gate runs against the diff since the pinned commit, including
work the agent has already committed. Example scorecard from a small project:

```console
$ specguard check
┏━━━━━━━━━━━━━━━━┳━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Rule           ┃ Status ┃ Details                                     ┃
┡━━━━━━━━━━━━━━━━╇━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ line-limit     │ PASS   │ Spec is 17/50 lines.                        │
│ spec-integrity │ PASS   │ Spec matches the version a human approved.  │
│ touched-files  │ PASS   │ All 2 declared files modified.              │
│ diff-budget    │ PASS   │ No budget declared (2 file(s), 11 line(s)). │
│ tests-added    │ PASS   │ 1 test file(s) added or extended.           │
│                │        │ - tests/test_calc.py                        │
│ anti-slop      │ PASS   │ No slop detected.                           │
│ locked-tests   │ PASS   │ No locked tests modified.                   │
│ invariants     │ PASS   │ All 1 invariant(s) hold.                    │
└────────────────┴────────┴─────────────────────────────────────────────┘
VERDICT: PASS - implementation satisfies the contract
```

## Using specguard from an agent (MCP)

`specguard-mcp` serves five tools over stdio:

| Tool | Purpose |
|---|---|
| `frame_task(rough_idea)` | Ground a vague request: slug, candidate files, 3-question triage, and an instruction to **stop and ask the user** before coding |
| `init_spec(spec_id, touches, check_cmd="pytest -q", title=None, intent=None, base="HEAD")` | **Propose** a spec from the user's answers. It is active but unapproved: verification fails and its commands never run until a human runs `specguard approve` |
| `get_active_spec()` | Read the contract before coding |
| `log_assumption(text)` | Record a guess against the active spec |
| `verify_implementation()` | Run every gate (always in implementation mode) and return the scorecard |

**Claude Code** (run in your project directory):

```bash
claude mcp add specguard -e SPECGUARD_ROOT="$PWD" -- specguard-mcp
```

**Cursor** (`.cursor/mcp.json`), and most other clients, use the same shape:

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

| Variable | Default | Meaning |
|---|---|---|
| `SPECGUARD_ROOT` | the server's working directory | Project the tools operate on |
| `SPECGUARD_LOG_LEVEL` | `INFO` | Log level (logs go to stderr; stdout stays clean for the protocol) |

To make agents use it consistently, add something like this to your `CLAUDE.md` / `AGENTS.md`:

```markdown
For any request that is not already a precise spec: call `frame_task`, present the
candidate files and the three questions to the user, and wait for their answer (e.g.
"1a 2b 3a"). Then call `init_spec` with those choices and ask the user to review the spec
and run `specguard approve`. Read `get_active_spec` before coding, call `log_assumption`
for every guess, and run `verify_implementation` before saying you are done. A FAIL
verdict means the task is not done.
```

## The spec

Specs are YAML (`.spec.yaml` / `.spec.yml`) or TOML (`.spec.toml`). Unknown keys are
rejected, and a spec longer than 50 lines will not activate.

```yaml
# Atomic spec: one behaviour, <= 50 lines. Split if it grows.
id: login-rate-limit                       # slug: lowercase letters, digits, - and _
title: "Rate-limit login"
intent: "Lock out an IP after 5 failed logins within 60s."
touches:                                   # every file here must be modified
  - "src/auth/login.py"
  - "tests/test_login.py"
invariants:                                # commands that must exit 0
  - id: "unit"
    description: "Login tests pass"
    command: "pytest -q tests/test_login.py"
base_ref: "3f9c2e1d..."                    # written by init: the commit work started from
policy:                                    # optional; these are the defaults
  require_tests: false
  max_changed_files: null                  # null = no limit
  max_diff_lines: null                     # null = no limit
  locked_patterns: ["*.locked.test.*"]
```

Invariant commands run **without a shell**, in the project root:

- Arguments are split with shell-style quoting, and backslashes are kept literally, so
  `python scripts\check.py "C:\my dir"` works the same on every OS.
- stdin is closed, each command has a 300-second timeout, and on timeout the whole
  process tree is killed. Background processes a command leaves behind are cleaned up.
- Output goes to temporary files, so a child that keeps a stream open cannot fake a
  timeout. Only the last 1 MB of stdout and stderr is kept.

### Policy

| Field | Default | Effect |
|---|---|---|
| `require_tests` | `false` | `true` turns a missing test change from WARN into FAIL |
| `max_changed_files` | `null` | Fail when more files changed (≥ 1 when set) |
| `max_diff_lines` | `null` | Fail when added + deleted lines exceed this (≥ 1 when set) |
| `locked_patterns` | `["*.locked.test.*"]` | File-name patterns of locked acceptance tests; `[]` disables the gate |

## The gates

Each gate returns PASS, WARN or FAIL. Only FAIL fails the verdict.

| Gate | FAIL when | WARN when |
|---|---|---|
| `line-limit` | the spec file is over 50 lines | |
| `spec-integrity` | the spec is not the exact text a human approved (proposed by an agent, or edited since) | same condition in authoring mode |
| `touched-files` | a file in `touches` was not modified | files outside `touches` changed (scope creep) |
| `diff-budget` | changed files or lines exceed the policy limits | |
| `tests-added` | no test file gained lines and `require_tests` is true | no test file gained lines |
| `anti-slop` | a declared file contains `TODO` / `FIXME` / `XXX` / `HACK` markers, stub bodies (`pass`, `...`, docstring-only) or `raise NotImplementedError` | |
| `locked-tests` | a locked test changed in implementation mode | |
| `invariants` | an invariant command exits non-zero or times out, or the spec is not approved (its commands are then never run) | the spec declares no invariants |

Notes:
- **Changes** are everything since `base_ref`: committed, staged, unstaged and untracked
  files (gitignored files excluded). Renames count as a delete plus an add. Edits hidden
  from `git diff` with `--skip-worktree` or `--assume-unchanged` are still detected by
  comparing content hashes, so a locked test can't be weakened that way.
- The spec file itself and `.specguard/` state never count as scope creep or diff size.
- `anti-slop` parses Python with `ast`. Interface methods (abstract, `@overload`, or
  declared in a `Protocol` / `Protocol[T]`) may have placeholder bodies and raise
  `NotImplementedError`; code nested inside them is still checked. `.pyi` stub files are
  only scanned for markers. Other files get a line scan. In Markdown, markers inside
  inline code or closed fenced blocks are quotations; an unclosed fence does not hide the
  rest of the file. A declared file that cannot be read (deleted, binary, not UTF-8)
  fails the gate, because it cannot be verified.
- `tests-added` counts test-named files (`test_*.py`, `*.test.ts`, ...) and source files in
  `tests/`-style folders that gained lines; `__init__.py`, `conftest.py`, fixtures and
  blank new files do not count.
- The project root may be a subdirectory of a repository (monorepos): paths are relative
  to it and changes elsewhere in the repository are ignored.
- A gate that crashes is reported as FAIL with the error; specguard fails closed.

### Locked tests

Write acceptance tests as `*.locked.test.*` files (for example `login.locked.test.py`) and
commit them while authoring. During implementation (the default `check` mode), any change
to them fails the check. Use `specguard check --mode authoring` while you are still writing
them.

## How framing ranks files

`frame` is deterministic and fast:

1. **Keywords**: the idea is split into words (including `camelCase` and `snake_case`).
   Words shorter than 3 characters, numbers, and stopwords such as *fix*, *bug*, *when*,
   *the* and *handle* are dropped.
   At most 12 keywords are kept, which bounds the matching cost for very long prompts.
2. **Candidates**: every file from `git ls-files` (tracked and untracked, gitignored files
   excluded; outside git, a directory walk capped at 5,000 files that skips hidden,
   `node_modules`, `venv`, `build`-style folders) is scored:
   - **+3** per keyword found in the file's path,
   - **+2** per keyword found in the names of symbols it defines: lines that start with
     `def`, `class`, `function`, `func`, `fn`, `interface`, `struct`, `enum`, `trait` or
     `type` (optionally after `export`, `default`, `pub` or `async`). That covers Python,
     JS/TS, Go, Rust, Ruby and Swift; declarations behind modifiers such as `public` (Java,
     C#, Kotlin) score by path only.

   Words match when equal or when they share a prefix of at least 4 letters
   (*interrupt* ↔ *interrupts*). Spec files and `.specguard/` are never candidates.
   Every path is scored; on very large repositories, symbol scanning reads at most 5,000
   code files, strongest path matches first.
3. **Triage**: the three questions always cover the scope and owning seam, the failure
   invariant, and the verification command. With no matching files, question 1 asks where
   the change should live.

## CLI reference

```text
specguard [-C ROOT] [-v] COMMAND
```

| Command | What it does | Options |
|---|---|---|
| `frame IDEA` | Ground a rough idea and print the triage | `--top N` (1-20, default 5), `--json` |
| `init ID` | Create a spec, pin the base commit, activate it | `-t/--touch FILE` (repeatable, required), `--title`, `--intent`, `--check-cmd` (default `pytest -q`), `--base REF` (default `HEAD`) |
| `use PATH` | Activate and approve an existing spec file | |
| `show` | Print the active spec and whether it is approved | |
| `approve` | Show the active spec, then approve its exact text (commands included) | `-y/--yes` skips the confirmation |
| `check` | Run every gate | `-m/--mode authoring\|implementation` (default `implementation`), `--json` |
| `assumptions` | List assumptions for the active spec | `-a/--add TEXT` to log one first, `--all` for every spec |

Global options: `-C/--root DIR` sets the project root (default `.`), and `-v/--verbose`
writes debug logs to stderr.

**Exit codes:** `0` passed, `1` verification failed, `2` usage or spec error (printed as a
one-line `error:` message).

**Files specguard writes:**

| File | What it is | Commit it? |
|---|---|---|
| `specs/<id>.spec.yaml` | the contract | yes |
| `.specguard/approved` | SHA-256 of the spec text a human approved | yes: approvals then show up in review |
| `.specguard/assumptions.jsonl` | the assumption history | yes |
| `.specguard/active` | the active-spec pointer | no, add it to `.gitignore` |

## Security model

specguard is a referee, not a sandbox. It is designed around three kinds of actor:

- **You, at the CLI**, are trusted. `init`, `use` and `approve` record your approval of a
  spec's exact text.
- **An agent over MCP** can read contracts, propose new ones (`init_spec`), log
  assumptions and run verification. It cannot approve a spec, cannot pick the
  authoring mode, and cannot get a command executed that you have not approved: an
  unapproved spec fails `spec-integrity` and its invariant commands are never run.
  Editing the spec after approval voids the approval.
- **Repository content** (including a spec file you didn't write) is untrusted data:
  specs are parsed with `yaml.safe_load` / `tomllib`, duplicate YAML keys are rejected,
  file access is confined to the project root (symlinks included), and commands run
  without a shell, with stdin closed, a timeout that kills the whole process tree, and
  executables resolved only from absolute `PATH` entries (never the working directory).
  Text from files and agents is stripped of terminal control characters before display.

What it cannot do: an agent that also has a shell or unrestricted file access can edit
anything specguard can, including `.specguard/approved`. Committing that file makes such
edits visible in code review; use your agent's permission system to restrict it further.

## Architecture

specguard follows a hexagonal (ports and adapters) design:

```text
src/specguard/
├── domain/          frozen Pydantic models, Protocol ports, exceptions (no I/O)
├── rules/           one Strategy class per gate (VerificationRulePort)
├── services/        use cases with constructor-injected ports (spec, assumptions,
│                    verification, framing)
├── infrastructure/  filesystem repository, git change set, repo scanner, subprocess runner
└── adapters/        Typer CLI, FastMCP server, Rich formatters, composition root (wiring.py)
```

The rules in [`CLAUDE.md`](CLAUDE.md) are enforced by
[`tests/test_architecture.py`](tests/test_architecture.py), not by convention:

- at most 120 lines per file, 25 lines per function and 80 lines per rule;
- dependencies point inward: `domain` imports only `domain`; `rules`, `services` and
  `infrastructure` never import each other's layers or `adapters`;
- the domain is pure: no frameworks, `os`, `pathlib`, `io`, sockets or `open()`;
- no parsing in the entry adapters;
- no `Any` in any form (including `typing.Any`, aliases and string annotations), no
  `pass` / `...`, no stubs or `TODO`s, no functions returning `dict`, no `if/elif` chains
  longer than two `elif`s;
- no mocks and no runtime patching in tests;
- a docstring on every module, class and function.

Each of these detectors is itself tested against good and bad code snippets
([`tests/test_law_checks.py`](tests/test_law_checks.py)).

## Development

```bash
uv sync
uv run ruff check . && uv run ruff format --check .
uv run pyright                      # strict mode
uv run pytest                       # fails below 100% branch coverage
```

CI runs all of this on Ubuntu, Windows and macOS with Python 3.12 and 3.13.

specguard is built with specguard. Since the middle of v0.2, every feature has started as a
spec in [`specs/`](specs/), been implemented against it, and passed `specguard check`
before being committed. The assumptions made along the way are in
[`.specguard/assumptions.jsonl`](.specguard/assumptions.jsonl).

## Releasing

1. Bump `version` in `pyproject.toml` (then `uv lock`) and update `CHANGELOG.md`.
2. Merge to `main`, then tag: `git tag v0.3.0 && git push origin v0.3.0`.
3. The release workflow checks that the tag matches the version, runs the full quality
   gate, builds the sdist and wheel, and attaches them to a GitHub Release.

Publishing to PyPI is **off** by default, so nothing becomes public by accident. To enable it:

1. On PyPI, add a trusted publisher for this repository, with workflow `release.yml` and
   environment `pypi`.
2. In GitHub, set the repository variable `PUBLISH_TO_PYPI` to `true` (Settings → Secrets
   and variables → Actions → Variables).

The next version tag will then also publish to PyPI.

## Limitations

- `frame` matches English words. Non-ASCII words are ignored, and a product name written
  as one word is split (*JavaScript* → *java*, *script*).
- Question 2's three answer options are generic; tailor them in your reply when needed.
- `anti-slop` scans the files declared in `touches`, not every changed file.
- Edits found only through skip-worktree / assume-unchanged count as changed files but
  add no lines to `diff-budget`.
- A background process that detaches into its own session immediately after starting
  can escape cleanup; everything else a command spawns is killed with it.
- specguard needs a git repository with at least one commit; `init` says so if not.

## License

[MIT](LICENSE) © 2026 JCMazza
