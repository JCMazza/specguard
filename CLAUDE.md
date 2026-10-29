# Architectural & Anti-Slop Laws (STRICT ENFORCEMENT)

1. **No God Files:** Maximum 120 lines of code per `.py` file. Maximum 25 lines per function/method. If a file grows larger, split it immediately by responsibility.
2. **Hexagonal Architecture (Ports & Adapters):**
   - `domain/` MUST NOT import `typer`, `fastmcp`, `subprocess`, `rich`, or `os`.
   - `adapters/cli.py` and `adapters/mcp_server.py` MUST NOT contain business logic, regexes, or file parsing—they only call `services/`.
3. **Design Patterns:**
   - Use `typing.Protocol` for all boundaries (Repositories, Verification Rules, Runners).
   - Use the **Strategy Pattern** for spec verification rules (`RuleProtocol`). Never use long `if/elif` chains to run checks.
   - Use **Constructor Dependency Injection** in all services so every class can be unit-tested with in-memory fakes without `unittest.mock.patch` spaghetti.
4. **Zero Slop & Strict Typing:**
   - Python 3.12+ strict typing (`pyright` / `mypy --strict`). `Any` is BANNED. Untyped `dict` returns are BANNED—always return frozen `Pydantic` models or `@dataclass(frozen=True)`.
   - Never leave `TODO`, `FIXME`, `pass`, or `...` in implementation files.
