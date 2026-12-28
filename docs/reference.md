# Reference

Everything the [README](../README.md) leaves out, for looking things up.

- [Commands](#commands)
- [Exit codes](#exit-codes)
- [Environment variables](#environment-variables)
- [Files specguard writes](#files-specguard-writes)
- [The spec file](#the-spec-file)
- [Commands in a spec](#commands-in-a-spec)
- [The gates in detail](#the-gates-in-detail)
- [The review panel](#the-review-panel)
- [The assumption log](#the-assumption-log)
- [Output](#output)
- [The state record](#the-state-record)
- [Messages and what to do](#messages-and-what-to-do)

## Commands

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
| `check` | Run every gate | `-m/--mode authoring\|implementation` (default `implementation`): in authoring mode locked files are not compared, and an unapproved spec still fails; `--json`; `--strict`: exit 1 on a warning too |
| `assumptions` | List the active spec's assumptions, oldest first | `-a/--add TEXT`: log one first; `--all`: every spec's |
| `done` | Close the active spec. Its approval is kept | |

Global options: `-C/--root DIR` sets the project root (default: `$SPECGUARD_ROOT`, then
the working directory), `-v/--verbose` writes debug logs to stderr, `--version` prints the
version, and `-h/--help` works on every command. specguard does not search parent
directories for a spec: run it from the project root. In a sub-directory of a repository,
`init` prints the root it used, and the error for a missing spec names the enclosing
repository.

## Exit codes

| Exit code | Meaning |
|---|---|
| `0` | The command did what it was asked. For `check`: no gate failed |
| `1` | `check` only: a gate failed, or a gate warned under `--strict` |
| `2` | A failure you can fix: no active spec, an invalid spec, `approve` without a terminal. One `error:` line on stderr, nothing on stdout (`approve` prints the panel first). A mistyped command or option exits 2 as well, and prints the usage and the reason on stderr instead |
| `3` | `approve` only: you answered no. Nothing was recorded |

`--json` changes what `check` and `frame` print and nothing else: the exit codes are the
same, and an error is still a line on stderr, not a JSON object.

## Environment variables

| Variable | Read by | Meaning |
|---|---|---|
| `SPECGUARD_ROOT` | CLI, MCP server | The project root. `-C` overrides it for one CLI command |
| `SPECGUARD_STATE_DIR` | CLI, MCP server | Where the active-spec pointer and approvals are kept; see [Where approvals live](security.md#where-approvals-live) |
| `SPECGUARD_ALLOW_HEADLESS_APPROVAL` | CLI | `1` lets `approve` and `use` act as if a person were at a terminal. For CI |
| `SPECGUARD_LOG_LEVEL` | MCP server | Log level on stderr, default `INFO` |
| `SPECGUARD_RUN_ID` | set by specguard for the commands it runs | Marks a command's processes for the cleanup. Do not set it yourself |

## Files specguard writes

| File | What it is | Commit it? |
|---|---|---|
| `specs/<id>.spec.yaml` | The contract | Yes |
| `.specguard/assumptions.jsonl` | The assumption log, one JSON line per entry | Yes |

Those are the only files specguard writes in a project; approvals are kept outside it. If
you commit the log, add these two lines to `.gitattributes`, so that two branches which
each logged an assumption merge without a conflict in a local merge or rebase:

```text
.specguard/assumptions.jsonl text eol=lf merge=union
specs/*.spec.* text eol=lf
```

## The spec file

`init` writes `specs/<id>.spec.yaml`. A spec you write by hand can live anywhere inside
the project and is activated with `specguard use <path>`; its name must end in
`.spec.yaml`, `.spec.yml` or `.spec.toml`, in any letter case; `use` refuses any other.
The README shows one in YAML. The same fields in TOML:

```toml
id = "expired-coupons-rejected-checkout"
title = "Reject expired coupons"
intent = "apply_coupon raises CouponExpired when the coupon expired before today."
touches = ["src/shop/coupons.py", "tests/test_coupons.py"]
base_ref = "4df2067a5812107df3e591192b63d82200973583"

[[invariants]]
id = "checks-pass"
description = "`uv run pytest -q` exits 0"
command = "uv run pytest -q"

[policy]
strict_scope = true
```

| Field | Rules |
|---|---|
| `id` | Required. Matches `^[a-z0-9][a-z0-9_-]*$`. Assumptions are filed under it, so use a new id for a new contract |
| `title`, `intent` | Required, non-empty text that no gate reads. `init` requires `--intent` and uses the id when `--title` is left out |
| `touches` | Required, at least one entry. Each file must change; one that does not exist yet may be listed. See below |
| `invariants` | A list; may be empty, in which case the `invariants` gate warns. Each entry has `id`, `description` and `command`, all non-empty; `id` and `command` are single lines |
| `base_ref` | Required. A full commit id: 40 lower-case hex characters, or 64 in a SHA-256 repository. `init` writes it; by hand, paste the output of `git rev-parse HEAD`, in quotes. `HEAD`, a branch, a tag and an abbreviated id are refused |
| `policy` | Optional. The fields and defaults are below |

| Policy field | Default | Effect |
|---|---|---|
| `require_tests` | `false` | `true`: `tests-added` fails when no test file gained lines, where it would warn |
| `strict_scope` | `false` | `true`: any change outside `touches` fails `touched-files`, where most would only warn |
| `max_changed_files` | `null` | A number: `diff-budget` fails when more files changed |
| `max_diff_lines` | `null` | A number: `diff-budget` fails when added plus deleted lines exceed it |
| `locked_patterns` | `["*.locked.test.*", "*_locked_test.go"]` | The files an approval locks. A pattern without `/` matches the file name at any depth; one with `/` matches the project-relative path. Case-sensitive. `[]` locks nothing |

The file is at most 50 lines and 4,000 characters, comments included. An unknown field is
an error, not ignored.

YAML is read as plain data. A tag that changes what a value is (`!!binary`, `!!python/...`),
a merge key (`<<`) and a duplicate key are each refused with the line number. Values keep
the type they are written with: `id: 123` is not a string and is refused.

### `touches`

Each entry is a file path relative to the project root. `init` and the spec loader store
it in the spelling git uses, so `src\app.py`, `./src/app.py` and `lib/../src/app.py` all
become `src/app.py`. An entry is refused when it:

- is absolute (`/abs/a.py`, `C:\a.py`),
- leaves the project (`../a.py`),
- names a directory (`src/`, or `src` when that is one in the project) or no file (`.`),
- contains a NUL character,
- is inside `.specguard/`,
- spans several lines.

A submodule and a link to a directory can be declared: git reports each as one path.
Globs are not expanded: `src/*.py` is taken as the literal name of one file.

A declared path is compared with the paths git reports, character for character. On a
filesystem that ignores case, `src/Login.py` still does not match git's `src/login.py`;
`touched-files` then names the spelling git uses.

## Commands in a spec

A command is split into arguments the way a POSIX shell splits words, except that a
backslash is an ordinary character, so `scripts\check.py` survives on Windows. Quotes
group words. The program is started directly, from the project root:

- No shell reads the command. An unquoted `&&`, `||`, `;`, `|` or `&` anywhere in a word,
  command substitution (a backtick or `$(`), a word that starts with a redirection
  (`>out`, `2>&1`, `<in`) and a leading `NAME=value` are refused when the spec is created
  or loaded, naming the word. Quote the word to pass it literally, or write `sh -c "..."`.
- `$VAR`, `~` and globs reach the program as written.
- A bare program name is looked up on the absolute entries of `PATH`. The working
  directory and relative `PATH` entries are never searched. A name with a directory part
  (`./scripts/check.sh`) is used as given.
- A program that is not found fails the invariant with exit code 127 and the message
  `<name>: command not found on the PATH of the specguard process, whose relative entries
  are skipped`.
- `python -m pytest` can find specguard's own Python instead of the project's. When a
  module is missing there, the finding ends with `That Python is specguard's own: commands
  resolve on the PATH of the specguard process. Put the project's environment first on it,
  or give the path.`
- Standard input is closed. A command has 300 seconds; after that it is killed and the
  invariant fails.
- When a command ends, times out or is interrupted, the processes it started are killed
  too ([with these limits](limits.md#commands)). They are recognised by
  `SPECGUARD_RUN_ID`, a random id that every command gets in its environment. A signal
  that ends specguard itself (Ctrl+C, SIGTERM, SIGHUP) kills the running command first;
  SIGKILL cannot be handled and leaves it running.
- The command inherits the environment of the specguard process. For the MCP server that
  is the environment the client started it with, which often has no virtual environment
  on `PATH`. `uv run ...`, `npm test`, `cargo test` and `go test ./...` find their own.

Commands run in the order the spec lists them, and all of them run even when one fails.

## The gates in detail

`check` loads the active spec, runs its commands, asks git what differs from `base_ref`
and prints one row per gate, in the order below. The gates judge the files, the spec
included, as the commands left them. The approval is read before the commands start. A
gate lists at most 50 findings of at most 300 characters each; a failed command may bring
a longer excerpt of its output.

| Gate | FAIL when | WARN when |
|---|---|---|
| `line-limit` | the spec file is over 50 lines or 4,000 characters | |
| `spec-integrity` | the spec is not the approved text: never approved for this checkout, edited since, or its approval was withdrawn | the same, under `check --mode authoring` |
| `touched-files` | a file in `touches` did not change, or only in whitespace; the spec lists its own file; a file that configures the test run changed and is not in `touches`; git cannot compare a file because specguard did not run its filter; under `strict_scope`, any file outside `touches` changed | any other file outside `touches` changed; a file in `touches` changed only in comments or spacing |
| `diff-budget` | changed files or changed lines exceed the policy's limits | |
| `tests-added` | no test file gained lines of code and `require_tests` is true | no test file gained lines of code, unless the spec covers documentation only |
| `anti-slop` | a declared file holds a marker or placeholder, is empty, or exists but cannot be read as text | |
| `locked-tests` | a locked file was modified, deleted or added since approval, before the commands ran or while they did; or the spec is not approved and something is locked | |
| `invariants` | a command exits non-zero or times out, or the spec is not approved (its commands are then not run) | the spec has no invariants |

Only a FAIL fails the verdict; `check --strict` fails it on a WARN too, and the verdict
line then names the gates that warned. A gate that raises an unexpected error is reported
as a FAIL whose message starts with `Rule crashed:`.

**What counts as a change.** Everything that differs between `base_ref` and the working
tree: committed, staged and unstaged edits, deletions, and untracked files. Renames are
not detected: the old path is a deletion and the new one an addition. Untracked files are
left out when the project's `.gitignore` files or your own global excludes ignore them.
These are listed although git leaves them out:

- an untracked file that only `.git/info/exclude`, or a `core.excludesFile` set in the
  repository's own configuration, hides;
- an untracked `.gitignore` that hides itself, in the project root or in a folder that
  holds a tracked file. A new folder whose own `.gitignore` hides all of it is taken for a
  cache;
- a file that configures the test run (see `touched-files`), hidden by a `.gitignore` that
  is new or was edited;
- an edited file marked `skip-worktree` or `assume-unchanged`.

For the first three the finding says what hides the file, as in `notes.txt (outside the
declared scope, hidden by .git/info/exclude)`. `init` does not count them as uncommitted
work, and a file that was already hidden when you approved is not a change either: the
review panel names it, and the approval records it. It counts again when it is edited. A
folder that is excluded as a whole, such as `node_modules/`, is recorded by its name, so
files added to it later or edited in it do not count. When such a file of your own turns
up during the work, `specguard approve` again records it too.

Spec files in `specs/`, or in the directory of the active spec, and
`.specguard/assumptions.jsonl` are bookkeeping: `touched-files` and `diff-budget` leave
them out.

**`line-limit`.** Counts the lines and characters of the spec file as it is on disk.

**`spec-integrity`.** Compares a SHA-256 of the spec file's text with the one recorded by
`approve` for this path in the state record. Any edit changes it, a comment included.
Under `check --mode authoring` a mismatch is a WARN. The message says which case applies:

| Message after `Spec is not approved:` | Way out |
|---|---|
| `no approval of it is on record` | You review it and run `specguard approve` |
| `its text differs from the text the user approved` | Restore the approved text, or approve the new one |
| `its approval was withdrawn when the spec was created again or activated without a terminal` | Approve again |
| `its text differs from the text the user last approved, and that approval was withdrawn` | Restore the text or review the change; either way approve again |

**`touched-files`.** Every entry of `touches` must be among the changed files. Each is
compared with its text at the base commit. A file that differs only in blank lines, line
ends, trailing whitespace or indentation that has no meaning in its language counts as
unchanged. One that differs only in comments, or only in other spacing such as a
re-indented Python block, is a WARN, since that can be the whole task. Comments are
recognised line by line, in languages whose comment syntax specguard knows; in Markdown
and other prose every line that is not blank counts. A declared file that was deleted, a
binary file and a change of mode count as changed. Editing only the comments of a file
that has at most one line of code, such as Go's `doc.go`, counts as work. A spec that
lists its own file fails.

A change outside `touches` is a WARN, or a FAIL when `strict_scope` is true. It is always
a FAIL for a file that decides what the check command runs, because one line there can
switch the tests off. These names count, in any directory and any letter case:

| Tool | Files |
|---|---|
| Python | `conftest.py`, `pytest.ini`, `.pytest.ini`, `pytest.toml`, `.pytest.toml`, `tox.ini`, `setup.cfg`, `pyproject.toml` |
| JavaScript | `package.json`, `.npmrc`, `jest.config.*`, `.mocharc.*`, `vitest.config.*`, `vitest.workspace.*`, `vite.config.*` |
| Rust | `Cargo.toml`, `build.rs`, `.cargo/config.toml`, `.cargo/config` |
| make | `Makefile`, `GNUmakefile` |

So a change that adds a dependency has to declare the manifest in `touches`.

git may pass a file through a filter command before comparing it. specguard does not run a
filter that is defined only in the repository's own git configuration, as
`git lfs install --local`, git-crypt and `nbstripout --install` do. When it then cannot
tell whether a file changed, the gate fails, and `init` refuses to start. Define the
filter with `git config --global`. An ordinary git-lfs installation is defined there.

All problems are listed together, each file with its reason. When the project root is a
sub-directory of its repository, the message ends with `The project root is a
sub-directory of its git repository; changes outside it are not looked at.`

**`diff-budget`.** Counts changed files and changed lines (added plus deleted; every line
of an untracked file, or of one git gives no counts for) and compares them with
`max_changed_files` and `max_diff_lines`. With neither set it passes and reports the counts.
With a limit set, an untracked directory that has its own `.git` fails the gate, because
its files cannot be counted.

**`tests-added`.** Passes when at least one test file has more lines of code than at the
base commit. Blank lines and comments do not count, in a new file or an old one. Test
files that changed without growing are listed as well. The gate also passes, with `No test
is called for: the declared files are documentation and no code changed.`, when every file
in `touches` is documentation, no code file changed and `require_tests` is false. A file
is a test by its path alone:

- its name matches `test_*.py`, `*_test.py`, `*_test.go`, `*.test.*`, `*.spec.*` or
  `*_spec.rb`, or
- it is a source file under a directory named `test`, `tests`, `__tests__` or `spec`, or
  under one whose name ends in `.test`, `-test` or `_test` (or the plural), and not under
  `fixtures`, `testdata`, `snapshots` or `__snapshots__`.

`__init__.py`, `conftest.py` and files without a source-code suffix never count. The gate
counts lines and does not judge them: a test that asserts nothing passes it.

**`anti-slop`.** Reads each file in `touches` and reports:

| File type | What is reported |
|---|---|
| `.py` | A function whose body is only `pass`, `...`, a docstring, a bare `return`, or `return None` where the signature declares no other return type; `raise NotImplementedError`; a marker word in a comment; a marker word followed by `:` or `(` in a docstring. Protocol members, abstract methods and `@overload` signatures are exempt |
| `.pyi` | Marker words in comments and docstrings. Stub bodies are expected there |
| `.md`, `.markdown` | Marker words in prose. Code spans and closed code fences are skipped, so documentation can quote them |
| any other text file | A line that contains a marker word, `@todo`, `todo!(`, `unimplemented!(`, or a `panic(...)` or `throw new Error(...)` whose message is one of `todo`, `not implemented`, `not yet implemented`, `unimplemented`, `implement me` |

The marker words are `TODO`, `FIXME`, `XXX` and `HACK`, in upper case, as whole words. A
declared file that is empty fails, except `__init__.py`, `py.typed` and `.gitkeep`. A
declared file that exists but cannot be read as text (binary, not UTF-8, over 2 MB, or a
link that leads out of the project) fails, because it cannot be shown to be finished. A
Python file that the running interpreter cannot parse is reported as one finding. Files
outside `touches` are not scanned, and the message of a PASS says so.

**`locked-tests`.** `approve` records the path and the SHA-256 of the bytes of every file
that matches `locked_patterns`. The gate takes the same snapshot twice, before the spec's
commands run and after, and fails on any difference, naming each file as `modified`,
`deleted` or `added after approval`. A finding that ends in
`(while the check command ran)` or `(before the check command ran, which put it back)`
says which of the two differed. A file whose bytes are the same but that was written
during the run fails too, marked `(while the check command ran, which then put it back)`.
The candidates are the files git lists: tracked ones, and
untracked ones that no exclude rule hides. A pattern without `/` is matched against the
file name, one with `/` against the whole project-relative path; `*` also matches `/`, so
`tests/acceptance/*` covers the directory at every depth. Matching is case-sensitive on
every platform. Under `check --mode authoring` the gate passes without comparing. While
the spec is not approved the gate fails and says how many files match and whether they
differ from your last approval. It passes when nothing is locked, now or by an earlier
approval.

**`invariants`.** Runs each command and passes when all exit 0. When the spec is not
approved no command is run, and the gate fails with one line per command, such as
``checks-pass: `uv run pytest -q` was not run``. `spec-integrity` then says what to do.
When all pass, each is listed with its exit code. A failed invariant is reported with its
id, its exit code (or `timed out`, or the signal that killed it), its command and an
excerpt of the command's output: at most 15 lines of 160 characters, without colour codes.
The excerpt is the end of the output, unless a line above it names the failure (`not
ok`, `--- FAIL`, `FAILED`, `panicked at`, or a compiler error with its location below it,
as cargo prints it); then it starts there and ends with the closing lines. The timings and
zero counters of `node --test` are left out.

## The review panel

`init`, `use`, `show` and `approve` print the same panel:

- the title, the spec file with its line count, and the base commit with a note saying
  whether it is the current `HEAD`. A base the repository does not have is marked
  `NOT FOUND`, with the error `check` will stop with;
- the approval state: `NOT APPROVED`, `approved`, or inside `approve`
  `waiting for your answer` (`confirmed with --yes` with that option);
- the intent, each declared file, and each invariant with the argument list that will
  run;
- every policy value, with a note where a value switches a gate off or to warning only;
- the files that match `locked_patterns` now (the first five by name, the rest counted);
- under `Changed since your last approval:`, each file that was modified, or is locked now
  and was not then, or the reverse;
- if there are any, the files and folders [hidden from git](#the-gates-in-detail) that will
  not count as changes: the first five by name, the rest counted, and always by name each
  one that configures the test run.

Below the panel come the spec's logged assumptions, each cut to one line.

Text that comes from the spec or the log is shown as written: Rich markup is not
interpreted, terminal control characters are dropped, and invisible or direction-changing
Unicode characters are spelled out, for example `<U+202E>`.

## The assumption log

`.specguard/assumptions.jsonl` is append-only, one JSON object per line:

```json
{"spec_id":"expired-coupons-rejected-checkout","text":"A coupon is still valid on its expiry date; it is rejected from the next day.","logged_at":"2026-12-27T23:48:21.269021Z"}
```

- An entry needs an active spec and is filed under its id. It is at most 2,000 characters
  and must not be blank.
- `specguard assumptions` lists the active spec's entries in full; `--all` lists every
  spec's. A review panel lists all of the spec's own, a scorecard the latest five.
- Entries are matched to a spec by id. A new spec that reuses an old id inherits the old
  entries, so give each contract a new id.
- A line that is not valid JSON (merge-conflict markers, for example) makes the log
  unreadable. `specguard assumptions` then exits 2 and names the line. `check` still
  gives its verdict and says in place of the list why the assumptions are not shown; over
  MCP the reason is in `assumption_log_error`.
- No gate requires an entry. The log is evidence for the reviewer, not a check.

## Output

Results go to standard output; error lines and logs go to standard error.

- Tables use the terminal's width, also when you pipe them to `less` or `tee` at a
  terminal.
- With no terminal in reach, as in a CI log or an agent's shell, output is laid out 200
  columns wide, so that paths are not folded. Set `COLUMNS` to choose another width.
- Colour is used only on a terminal and is switched off by `NO_COLOR`.

`check --json` prints the report as one JSON object, the same object the MCP tool
`verify_implementation` returns:

```json
{
  "spec_id": "expired-coupons-rejected-checkout",
  "mode": "implementation",
  "results": [
    {
      "rule_id": "line-limit",
      "status": "pass",
      "message": "Spec is 18/50 lines and 717/4000 characters.",
      "findings": []
    }
  ],
  "assumptions": [
    {
      "spec_id": "expired-coupons-rejected-checkout",
      "text": "A coupon is still valid on its expiry date; it is rejected from the next day.",
      "logged_at": "2026-12-27T23:48:21.269021Z"
    }
  ],
  "assumption_log_error": null,
  "strict": false,
  "failed_by": [],
  "passed": true,
  "warnings": 0,
  "not_judged": "No gate judges whether the change does what the intent says: review the diff."
}
```

`results` has one entry per gate, in gate order (the sample shows the first of eight).
`status` is `pass`, `warn` or `fail`. `failed_by` names the gates that fail the run: those
that failed and, under `check --strict`, those that warned. `passed` is true when it is
empty, so it always agrees with the exit code. `warnings` counts the gates that warned.
`not_judged` is the line that `check` prints under a PASS; it is null when the run failed
or used `--mode authoring`. `verify_implementation` has no strict option.

`frame --json` prints the object that `frame_task` returns: `raw_idea`, `slug`,
`keywords`, `candidates` (each with `path`, `score` and `matched_terms`),
`unlisted_matches` (how many more files matched), `triage_template` (three questions, each
with `index`, `category`, `prompt` and `options`) and `agent_instruction`.

The MCP server writes its log to standard error as plain lines and never writes anything
but protocol messages to standard output. `SPECGUARD_LOG_LEVEL` sets its level; an
unknown value falls back to `INFO`. The CLI logs warnings only, or everything with `-v`.

## The state record

One file per project, `<state directory>/projects/<key>.json`, where the key is derived
from the project root's resolved path. An example:

```json
{
  "version": 1,
  "root": "/home/dev/shop",
  "active": "specs/free-shipping-threshold.spec.yaml",
  "approvals": {
    "specs/free-shipping-threshold.spec.yaml": {
      "fingerprint": "017cc08faa68e5046cb08c7346851de1c1bccf94d7c59dbb46334970d9a97579",
      "locked": [
        {
          "path": "tests/test_shipping_locked.py",
          "sha256": "87bdc4ac14c2afc7493a49d1c162e94c0764c07d6973161ed5c9ec7b783c85ad"
        }
      ],
      "hidden": [],
      "revoked": false
    }
  }
}
```

On POSIX systems the directories are created with mode `0700` and the record with `0600`.
The record is specguard's own; edit it only to delete it, which makes every spec of that
project unapproved. `done` clears `active` and keeps the approvals. An approval that is
withdrawn (by `init` recreating the spec, or by `use` without a terminal) is marked
`revoked`: it no longer approves anything, but its locked files are still compared.
`hidden` holds the files and folders that were hidden from git at the approval, in the same
form as `locked`.

## Messages and what to do

Every failure below is one line that starts with `error:`, with exit code 2. Only a
mistyped command or option is answered with the usage and the reason instead.
Over MCP the same text is the tool's error.

| Message begins | Cause | What to do |
|---|---|---|
| `No active spec in project root` | Nothing is active for this checkout and user: a fresh clone, a moved project, after `done`, or the wrong directory. In a sub-directory the message names the enclosing repository | `specguard use specs/<id>.spec.yaml`, or `specguard init`; check `-C` and `SPECGUARD_ROOT` |
| `Project root '...' is not in a git repository` | A command that needs an active spec was run outside git | Run it in your repository, or pass `-C`. For a new project run `git init` and make a first commit |
| `Project root '...' is not an existing directory` | `-C` or `SPECGUARD_ROOT` points nowhere | Correct the path |
| `State directory '...' is inside the project root` | The state directory would be inside the project. Most often specguard was run from the home directory | Run it from the project, or set `SPECGUARD_STATE_DIR` to an absolute directory outside it |
| `State directory '...' is a relative path` | `SPECGUARD_STATE_DIR` is relative | Make it absolute |
| `State file '...' is unreadable` | The record is damaged, or another specguard version wrote it | Delete the file, `specguard use` the spec and approve again |
| `Uncommitted changes would be counted as this spec's work` | `init` on a tree with uncommitted changes | Commit or stash them; or `init --allow-dirty` to count them on purpose |
| `Spec '...' is not named like a spec file` | `use` with a file whose name has another ending. The gates know the file of another spec by its name | Rename it to end in `.spec.yaml`, `.spec.yml` or `.spec.toml` |
| `Spec '...' already exists` | `init` with an id that has a file | Choose a new id, or edit the file and approve again |
| `... (filter '...' was not run)` | `init`, where a filter defined only in the repository's git configuration covers a file that may have changed | Define the filter with `git config --global`, or remove it from `.git/config` |
| `Invalid spec '...': command: ... is shell syntax` | An operator, a redirection, command substitution or `NAME=value` in a command | `sh -c "..."`, `env NAME=value ...`, or quote the word |
| `Invalid spec '...': touches.N: ... is not a project-relative file path` | An absolute path, a directory, a path outside the project | Name each file relative to the project root |
| `base_ref must be a full commit id` | A hand-written spec with `HEAD`, a branch or a short id, or with an unquoted id made of digits only | Paste the output of `git rev-parse HEAD`, in quotes |
| `Base ref '...' does not resolve to a commit` | `init --base` names something git does not know, or the repository has no commit yet; the message says which | Correct the ref or fetch the branch, or make a first commit |
| `Base commit ... is not in this repository` | The spec's base is missing here: a shallow clone, a commit that was never fetched, a spec from another repository | In CI fetch the full history (`fetch-depth: 0`, or `git fetch --unshallow`); otherwise fetch the branch that holds the commit |
| `No single test command fits the files`, `No test command is known for the files` | `init` without `--check-cmd`, where the files call for several test commands or for none that specguard knows | Name the command with `--check-cmd` |
| `Approval needs an interactive terminal` | `approve` from a pipe, an agent's shell or CI | Run it in your own terminal. In CI set `SPECGUARD_ALLOW_HEADLESS_APPROVAL=1` |
| `Path '...' escapes the project root` | `use` with a spec file outside the project | Copy the spec into the project |
| `... malformed .yaml - ...` | The spec is not plain YAML data | Fix the line the message names |

Two notices are not errors. `Activated without an interactive terminal, so no stored
approval was kept.` follows a `use` that did not run at a terminal: the spec is active
and not approved. `Note: specguard 0.4 ignores .specguard/approved ...` means the project
still has files from 0.3; see "Upgrading from 0.3" in the [changelog](../CHANGELOG.md).
