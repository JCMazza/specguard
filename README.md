# specguard

[![CI](https://github.com/JCMazza/specguard/actions/workflows/ci.yml/badge.svg)](https://github.com/JCMazza/specguard/actions/workflows/ci.yml)

An agent-agnostic **Spec-Driven Development referee** for Claude Code, Cursor, Codex,
OpenCode, or any MCP client.

- **Atomic contracts**: each `.spec.yaml` / `.spec.toml` is capped at 50 lines.
- **Anti-slop gates**: untouched declared files, unfinished-work markers (`TODO`,
  `FIXME`, `XXX`, `HACK`), stub bodies, `NotImplementedError`, tampered locked
  tests, missing tests, oversized diffs, and failing invariant commands.
- **Two front doors**: a `typer` + `rich` CLI for humans and a `fastmcp` server
  for agents.

## Quick start

```bash
uv tool install specguard        # or: uvx specguard --help
git add -A && git commit -m baseline   # specguard diffs against a real commit
specguard init login-rate-limit -t src/auth/login.py --check-cmd "pytest -q tests/test_login.py"
specguard check                   # exit 0 pass, 1 verification failed, 2 usage/spec error
specguard check --json            # machine-readable report
specguard assumptions --add "Rate limit is per IP, not per account."
specguard use specs/other.spec.toml && specguard show
```

`init` pins the current commit (or `--base REF`) as `base_ref`, so the agent can
commit its work and the gates still see every change.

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

Tools: `get_active_spec`, `log_assumption`, `verify_implementation`.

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
