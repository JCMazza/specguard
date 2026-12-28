# Security model

specguard holds an agent to a contract as long as the agent works through the project's
files and the MCP tools. It is not a sandbox.

## Who is trusted with what

**You, at a terminal, are trusted.** Only `specguard approve` records an approval. It shows
the whole contract first: every file, each command as the argument list that will run,
each policy value (with a note where a value switches a gate off), the locked files and
what changed in them since your last approval. `init` and `use` never approve.

**An agent working through the project's files and the MCP tools** can read the contract,
propose one, log assumptions and run the check. No MCP tool approves, and
`specguard approve` without an interactive terminal is refused. If the agent edits the
spec, the approval is void: the check fails and the commands are not run. Over MCP it
cannot choose the base commit or the check mode.

**Repository content is untrusted data.**

- Nothing in a repository carries an approval, so a clone cannot arrive approved.
- Specs are parsed as plain data. YAML tags that change a value, merge keys and duplicate
  keys are rejected.
- specguard reads and writes project files only inside the project root.
- specguard asks git what changed without running the programs that the repository's own
  git configuration names: filters, external diff and textconv commands, hooks and
  fsmonitor.
- Commands run without a shell and with standard input closed. A bare program name is
  resolved from absolute `PATH` entries, never from the working directory.
- Text from files and agents is displayed without terminal control characters, and the
  review panel spells out invisible Unicode characters, for example as `<U+202E>`.

## Out of scope: an unrestricted shell

An agent that can run any command as you can run `specguard approve` on a pseudo-terminal,
set the override variable described below, or write the approval record directly. The
terminal check on `approve` prevents an approval by accident or by habit. It does not stop
a process that sets out to get one.

The same holds for `.git/`. The tricks specguard knows for hiding a change there are
reported or have no effect: entries in `.git/info/exclude`, `skip-worktree` and
`assume-unchanged` flags, replace refs, filters and hooks. That list is not a proof.
Whoever can write in `.git/` can, for one, forge the file times and sizes that git
compares first. A filter that is defined, used by `git status` and removed again does that
for an edit that keeps the file's length. If you need a guarantee against that, run the
agent where it cannot reach your state directory or `.git/`.

The code an agent writes also runs as you, as soon as the check command runs it. A locked
test that is swapped during the run and put back is reported, but code in the same process
can still patch the test runner in memory. Read the tests in the diff.

With an ordinary setup you can:

- deny `specguard approve` in the agent's permission rules (in Claude Code, a
  `Bash(specguard approve:*)` entry under `permissions.deny`);
- keep `SPECGUARD_ALLOW_HEADLESS_APPROVAL` out of every environment an agent runs in;
- read a spec's commands before you approve. They are code from the repository, run with
  your privileges and your environment.

## Where approvals live

The active-spec pointer and the approvals are one JSON file per project, in a per-user
state directory:

| Platform | State directory |
|---|---|
| any, when `SPECGUARD_STATE_DIR` is set | that directory |
| Linux and other Unix | `$XDG_STATE_HOME/specguard` when that is an absolute path, else `~/.local/state/specguard` |
| macOS | `~/Library/Application Support/specguard` |
| Windows | `%LOCALAPPDATA%\specguard` |

The state directory must be an absolute path outside the project. A relative one, or one
inside the project root, is refused before anything is read. The CLI you approve with and
the MCP server must use the same one.

Approvals are per user and per checkout path. A fresh clone, a second worktree, a moved
project and another machine each start with no active spec and no approval. Run
`specguard use specs/<id>.spec.yaml` and then `specguard approve` there, once.

## The override for CI

`SPECGUARD_ALLOW_HEADLESS_APPROVAL=1` lets `approve` run without a terminal. It exists for
[CI](ci.md), where the pipeline stands for a decision a person already made. Do not set it
in a shell profile.
