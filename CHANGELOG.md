# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project adheres to
[Semantic Versioning](https://semver.org/).

## [0.3.0] - 2026-10-29

### Added
- Cold-start framing: `specguard frame "<rough idea>"` and the `frame_task` MCP tool
  turn a one-line idea into a `TaskFrame`. A frame holds keywords, a kebab-case slug,
  up to 5 candidate files and a 3-question `[a]/[b]/[c]` triage covering scope,
  failure invariant and verification gate. It also carries an instruction telling
  agents to stop and ask before coding. Candidates are ranked deterministically by
  keyword hits in paths (x3) and symbol definitions (x2). There is no LLM.
- `init_spec` MCP tool, so agents can lock triage answers into an active spec.
- `init --intent` (and `SpecDraft.intent`) records the chosen invariant instead of a
  placeholder; the title now defaults to the spec id in the service layer.
- `RepoScannerPort` with `GitRepoScanner`: tracked plus untracked, non-ignored files
  from `git ls-files`, with a deterministic, capped directory walk outside git.

### Security
- Human approval of contracts. `init`, `use` and the new `specguard approve` (CLI, human)
  record the SHA-256 of the spec text in `.specguard/approved`. The new `spec-integrity`
  gate fails in implementation mode when the spec is not the approved text, whether it
  was proposed by an agent or edited after approval. Invariant commands of an
  unapproved spec are never executed. MCP `init_spec` only proposes, so an MCP client
  can no longer run arbitrary commands.
- MCP `verify_implementation` no longer accepts a `mode`, so agents cannot switch off
  the locked-test gate.
- Duplicate YAML keys are rejected, so a second block can't silently override the
  contract a reviewer read.
- Commands run with stdin closed. Under `specguard-mcp`, stdin is the JSON-RPC stream.
- Executables resolve only from absolute `PATH` entries. On Windows,
  `shutil.which` searched the working directory, so a planted `git.bat` could run.
- Edits hidden from `git diff` via `--skip-worktree` / `--assume-unchanged` are detected
  by content hash, so locked tests can't be weakened invisibly.
- Untrusted text is stripped of terminal control characters before display.
- GitHub Actions are pinned to commit SHAs.

### Fixed
- A rejected spec (invalid or over 50 lines) no longer replaces the active one. The
  pointer is written atomically as a canonical root-relative path.
- `init` round-trips every valid slug (`on`, `null` and `1234` used to load as
  bool/null/int) and any Unicode, including emoji and YAML-unsafe characters.
- Monorepo subdirectory roots: changed paths are root-relative.
- `anti-slop` fails on declared files it cannot read instead of passing silently, and
  tolerates UTF-8 byte-order marks.
- `tests-added` no longer counts `__init__.py`, `conftest.py`, fixtures or blank files.
- `frame` is linear on hostile input (a 500 KB file took 22.7 s; now 0.017 s), caps
  keywords at 12, and no longer drops files that sort after the first 5,000. Instead it
  reads at most 5,000 code files, strongest path matches first.

- Commands write output to temporary files and are waited on directly. A grandchild
  holding a stream can no longer turn a successful exit into a timeout, and the whole
  process tree is killed on timeout and cleaned up after exit. Captured output is capped
  at the last 1 MB.
- `anti-slop`: abstract, `@overload` and `Protocol` / `Protocol[T]` methods may raise
  `NotImplementedError`; stubs nested inside interfaces are still flagged; `.pyi` files
  are only scanned for markers; Markdown fences close only on a matching fence, and an
  unclosed fence no longer hides the rest of the file.
- Invariant commands split identically on every OS, keeping backslashes, so Windows
  paths work.
- A corrupt `assumptions.jsonl` line is a clean error naming the line.
- `__version__` no longer crashes when running from an uninstalled source tree.

### Performance
- Keyword matching uses a prefix index (O(tokens + keywords) per file), top-k uses a
  heap, sources are size-checked before reading, and directory containment is resolved
  once per directory. `frame` over a real 10,986-file tree went from 4.77 s to 2.48 s.

### Changed
- Releases are private by default: a version tag builds, verifies and attaches the
  sdist and wheel to a GitHub Release. Publishing to PyPI only happens when the
  repository variable `PUBLISH_TO_PYPI` is `true`.
- README rewritten: install, workflow, agent setup, spec/policy/gate/CLI reference.
- `specguard assumptions --all` lists every spec's assumptions.
- Internal cleanups: one verdict helper for all rules, one git invocation module, one
  slug pattern, a read-only `SourceReaderPort`, and `RepoScannerPort.list_files`.
- Every `CLAUDE.md` law is now enforced by tested AST detectors: layer direction, a pure
  domain, `Any` in any form, placeholders, dict returns, long `if/elif` chains and runtime
  patching in tests.

## [0.2.0] - 2026-10-29

### Added
- `init --base REF`: the starting commit is resolved to a full sha and pinned as
  `base_ref`, so work an agent commits stays visible to every gate.
- Optional per-spec `policy` block: `require_tests`, `max_changed_files`,
  `max_diff_lines`, `locked_patterns`. `init` writes the defaults.
- `tests-added` gate: passes when a test file gained lines; warns otherwise, or
  fails when `policy.require_tests` is set.
- `diff-budget` gate: fails when changed files or added + deleted lines exceed the
  policy limits (untracked files are measured from disk).
- Cross-platform CI (Ubuntu, Windows, macOS × Python 3.12, 3.13) and a PyPI
  release workflow using trusted publishing.
- Docstrings on every module, class and function, enforced by ruff pydocstyle and
  an architecture test.
- Dogfood specs under `specs/`: specguard verifies its own changes.

### Changed
- `locked-tests` reads its patterns from the spec's policy (empty list opts out).
- Change detection uses NUL-delimited `git diff --numstat --no-renames`, so paths
  with tabs, newlines or quotes are handled and renames show as delete + add.
- Assumption use cases moved from `SpecService` to `AssumptionService`.

### Fixed
- `anti-slop` no longer flags marker words quoted in Markdown inline code spans or
  fenced code blocks, so docs can describe the gate without failing it.
- Subprocess output is decoded as UTF-8 instead of the locale codec, which
  garbled non-ASCII paths on Windows.
- `init` in a repository without commits now fails with guidance before writing
  anything (previously the error only surfaced at `check`).

## [0.1.0] - 2026-10-29

### Added
- Atomic `.spec.yaml` / `.spec.toml` contracts capped at 50 lines.
- Gates: `line-limit`, `touched-files`, `anti-slop`, `locked-tests`, `invariants`.
- Typer + Rich CLI (`init`, `use`, `show`, `check`, `assumptions`) and a FastMCP
  server (`get_active_spec`, `log_assumption`, `verify_implementation`).

[0.3.0]: https://github.com/JCMazza/specguard/releases/tag/v0.3.0
[0.2.0]: https://github.com/JCMazza/specguard/compare/5d880bc...8325c02
[0.1.0]: https://github.com/JCMazza/specguard/tree/5d880bc
