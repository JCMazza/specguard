# specguard

[![CI](https://github.com/JCMazza/specguard/actions/workflows/ci.yml/badge.svg)](https://github.com/JCMazza/specguard/actions/workflows/ci.yml)

An agent-agnostic **Spec-Driven Development referee** for Claude Code, Cursor, Codex,
OpenCode, or any MCP client.

- **Atomic contracts**: each `.spec.yaml` / `.spec.toml` is capped at 50 lines.
- **Anti-slop gates**: untouched declared files, unfinished-work markers (`TODO`,
  `FIXME`, `XXX`, `HACK`), stub bodies, `NotImplementedError`, tampered locked
  tests, missing tests, oversized diffs, and failing invariant commands.
- **Cold-start framing**: turns a one-line brain dump into grounded candidate files
  and a 3-question triage, so nobody codes from a vague prompt.
- **Two front doors**: a `typer` + `rich` CLI for humans and a `fastmcp` server
  for agents.

specguard is fully deterministic: no LLM, no API keys. It gathers evidence and
enforces contracts; the human (or the host agent) supplies the judgement.

## The workflow: frame → init → log assumptions → check

```bash
uv tool install specguard              # or: uvx specguard --help
git add -A && git commit -m baseline   # specguard diffs against a real commit

# 1. Frame: ground the rough idea in the codebase and get 3 questions to answer.
specguard frame "fix race condition when user interrupts voice stream during cart update"

# 2. Init: lock your shorthand answers (e.g. "1a 2b 3a") into an atomic spec.
specguard init race-condition-user-interrupts-voice -t src/voice/stream.py \
  --intent "Concurrent cart updates apply in a consistent order" \
  --check-cmd "pytest -q tests/test_race_condition_user_interrupts_voice.py"

# 3. Log every assumption made while implementing.
specguard assumptions --add "Interrupts arrive on the event loop thread."

# 4. Check: exit 0 pass, 1 verification failed, 2 usage/spec error.
specguard check                        # or: specguard check --json
```

`frame` ranks up to 5 files by keyword hits in their paths (x3) and in the names of
the functions, classes and types they define (x2), ignoring stopwords and spec
files. Its triage always covers (1) the scope and owning seam, (2) the failure
invariant and (3) the verification command. `init` pins the current commit (or
`--base REF`) as `base_ref`, so the agent can commit its work and the gates still
see every change. `specguard use <file>` and `specguard show` switch between and
display existing specs.

## Spec format

```yaml
id: login-rate-limit                  # slug
title: "Rate-limit login"
intent: "Lock out an IP after 5 failed logins within 60s."
touches: ["src/auth/login.py", "tests/test_login.py"]   # every file must change
invariants:
  - id: unit
    description: "Login tests pass"
    command: "pytest -q tests/test_login.py"   # no shell, with a timeout
base_ref: "3f9c2e1..."                # written by init
policy:                               # optional; lenient defaults shown
  require_tests: false                # true = fail (not warn) without new tests
  max_changed_files: null             # null = no limit
  max_diff_lines: null
  locked_patterns: ["*.locked.test.*"]
```

## Gates

| Gate | Fails when |
|---|---|
| `line-limit` | the spec file exceeds 50 lines |
| `touched-files` | a declared file was not modified (warns on undeclared changes) |
| `diff-budget` | changed files or lines exceed the policy limits |
| `tests-added` | no test file gained lines and `require_tests` is set (otherwise warns) |
| `anti-slop` | a declared file has `TODO`-style markers, stub bodies or `NotImplementedError` (Markdown: prose only, code spans and fences are quotes) |
| `locked-tests` | a file matching `locked_patterns` changed in implementation mode |
| `invariants` | an invariant command exits non-zero or times out |

## MCP server

| Tool | Purpose |
|---|---|
| `frame_task(rough_idea)` | Ground a vague request: slug, candidate files, 3-question triage, and an instruction to STOP and ask the user before coding |
| `init_spec(spec_id, touches, check_cmd, title, intent, base)` | Lock the user's shorthand answers (e.g. `1a 2b 3a`) into an active spec |
| `get_active_spec()` | Read the contract before coding |
| `log_assumption(text)` | Record every guess |
| `verify_implementation(mode)` | Run all gates before declaring the task done |

An agent in Claude Code, Cursor or OpenCode can therefore go full-cycle:
`frame_task` → ask the user → `init_spec` → write code → `verify_implementation`.

```json
{ "mcpServers": { "specguard": {
    "command": "uvx", "args": ["--from", "specguard", "specguard-mcp"],
    "env": { "SPECGUARD_ROOT": "/path/to/your/project", "SPECGUARD_LOG_LEVEL": "info" } } } }
```

Logs go to stderr only, so stdout stays clean for the stdio protocol.

## Architecture

The layout is hexagonal:

- `domain`: frozen Pydantic models and `Protocol` ports.
- `rules`: one Strategy per gate.
- `services`: use cases, with dependencies injected through constructors.
- `infrastructure`: filesystem, git and subprocess adapters.
- `adapters`: CLI, MCP and Rich output, plus the composition root in `wiring.py`.

`CLAUDE.md` defines the laws, and `tests/test_architecture.py` enforces them: file and function size limits, layer boundaries, no stubs, no `Any`, no mocks, and a docstring on everything.

## Development

```bash
uv sync
uv run ruff check . && uv run ruff format --check . && uv run pyright && uv run pytest
```

`pytest` fails below 100% branch coverage. specguard verifies its own changes: see
`specs/` and `.specguard/assumptions.jsonl`.

## Releasing

1. One-time: on PyPI, add a *trusted publisher* for this repository with workflow
   `release.yml` and environment `pypi`, and create the `pypi` environment under
   GitHub → Settings → Environments.
2. Bump `version` in `pyproject.toml`, update `CHANGELOG.md`, merge to `main`.
3. `git tag v0.2.0 && git push origin v0.2.0`. The workflow checks that the tag
   matches the version, runs the full quality gate, builds and publishes.

## License

MIT © 2026 JCMazza
