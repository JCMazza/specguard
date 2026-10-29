# specguard

An agent-agnostic **Spec-Driven Development referee**. It works with Claude Code, Cursor, Codex, OpenCode, or any MCP client.

- **Atomic contracts**: each `.spec.yaml` / `.spec.toml` is capped at 50 lines.
- **Anti-slop gates**: untouched declared files, `TODO`/`FIXME`/stub bodies/`NotImplementedError`, tampered `*.locked.test.*` files, and failing invariant commands.
- **Two front doors**: a `typer` + `rich` CLI for humans and a `fastmcp` server for agents.

## Quick start

```bash
uv sync
git add -A && git commit -m baseline   # the base ref (HEAD by default) must resolve to a commit
uv run specguard init login-rate-limit -t src/auth/login.py --check-cmd "pytest -q tests/test_login.py"
uv run specguard check                  # exit 0 pass, 1 verification failed, 2 usage/spec error
uv run specguard check --json           # machine-readable report
uv run specguard assumptions --add "Rate limit is per IP, not per account."
uv run specguard use specs/other.spec.toml && uv run specguard show
```

Spec schema:

```yaml
id: login-rate-limit            # slug
title: "Rate-limit login"
intent: "Lock out an IP after 5 failed logins within 60s."
touches: ["src/auth/login.py"]  # every file must be modified
invariants:
  - id: unit
    description: "Login tests pass"
    command: "pytest -q tests/test_login.py"   # run without a shell, with a timeout
base_ref: "HEAD"                # diff base; set to a branch/sha if the agent commits its work
```

## MCP server

Tools: `get_active_spec`, `log_assumption`, `verify_implementation`.

```json
{ "mcpServers": { "specguard": {
    "command": "uv", "args": ["run", "--project", "/path/to/specguard", "specguard-mcp"],
    "env": { "SPECGUARD_ROOT": "/path/to/your/project", "SPECGUARD_LOG_LEVEL": "info" } } } }
```

Logs go to stderr only, so stdout stays clean for the stdio protocol.

## Architecture

Hexagonal layout: `domain` (frozen Pydantic models, `Protocol` ports) ← `rules` (one Strategy per gate) and `services` (constructor DI) ← `infrastructure` (filesystem, git, subprocess) and `adapters` (CLI, MCP, Rich, composition root in `wiring.py`). `CLAUDE.md` defines the laws, and `tests/test_architecture.py` enforces them.

```bash
uv run ruff check . && uv run pyright && uv run pytest   # pytest enforces 100% branch coverage
```
