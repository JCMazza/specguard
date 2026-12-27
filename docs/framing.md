# How `frame` ranks files

`specguard frame "<idea>"` and the MCP tool `frame_task` do the same thing: they turn a
sentence into keywords, score the project's files against them, and print three questions
([sample output](walkthrough.md#frame-the-idea)). There is no model behind it. It is a
keyword match, and this page says exactly which one, so that you can tell when to trust
the list and when to name the files yourself.

## Keywords

The idea is split into words at spaces, punctuation, underscores and camelCase humps.
Then:

- words are lower-cased and accents are folded (`café` becomes `cafe`);
- words shorter than three letters, numbers and about 200 English stopwords are dropped.
  The stopword list includes task words such as *fix*, *add* and *bug*;
- inflected forms of one word (*tests*, *testing*) count as one keyword;
- at most twelve keywords are kept, in the order they appear.

```text
Stop the login page crashing when OAuth tokens expire
  -> stop, login, page, crashing, auth, tokens, expire
```

The split at camelCase humps is why `OAuth` gives `auth` and why a product name written
as one word comes apart: *JavaScript* becomes *java* and *script*. Text in a script
without letter case is ignored, so an idea written in Chinese or Japanese yields only the
Latin words in it.

The slug proposed as the spec id is the first five keywords joined by `-`, within 48
characters. When a spec with that id exists, `-2`, `-3` and so on is appended.

## Matching

A keyword matches a word when the two are equal, or when one is the other plus an
inflectional ending (`s`, `es`, `d`, `ed`, `r`, `er`, `ing`, `ion`, `ly` and their
plurals), optionally with the last letter doubled. A three-letter word matches only its
plural and its doubled forms.

| Keyword | Word in the project | Match |
|---|---|---|
| `coupon` | `coupons` | yes |
| `stream` | `streaming` | yes |
| `flag` | `flagged` | yes |
| `run` | `running` | yes |
| `use` | `user` | no: a three-letter word takes only `s` |
| `repo` | `report` | no: a shared prefix is not enough |
| `parsing` | `parser` | no: neither is the other plus an ending |
| `query` | `queries` | no: the spelling changes |
| `auth` | `authentication` | no |

There are no synonyms and no stemming beyond this. If the code calls it `voucher` and you
write *coupon*, nothing matches.

## What is searched

The files git lists for the project: tracked files, and untracked files that are not
gitignored. Outside a git repository `frame` walks the directory instead, skipping hidden
entries and `node_modules`, `__pycache__`, `venv`, `dist`, `build` and `target`, and
stops at 5,000 files. Spec files and `.specguard/` are never candidates.

Each file is scored on two things:

- **Its path.** The path is split into words like the idea is. Each keyword found in it
  adds 3.
- **The names it declares.** For source files up to 500 kB, specguard reads the
  declarations with one regular expression per language family and splits those names
  into words. Each keyword found there adds 2. A keyword found in both adds 5.

| Files | Names read |
|---|---|
| `.py`, `.pyi` | `def`, `async def`, `class` |
| `.js`, `.jsx`, `.mjs`, `.cjs`, `.ts`, `.tsx`, `.mts`, `.cts` | `function`, `class`, `interface`, `enum`, `type`, `namespace`; exported `const`, `let` and `var` bindings; local bindings whose value is a function |
| `.go` | `func` (methods included) and `type` |
| `.rs` | `fn`, `struct`, `enum`, `trait`, `type` |
| `.swift`, `.kt`, `.rb` | functions and type declarations (Ruby: `def`, `class`, `module`) |
| `.java`, `.cs`, `.php`, `.c`, `.h`, `.cc`, `.hh`, `.cpp`, `.hpp`, `.cxx` | type declarations (`class`, `interface`, `struct`, `enum`, `trait`, `record`) and PHP functions. Methods are not read: they have no keyword to anchor on |

Names of tests (`test_login`, `TestLogin`) are left out, so that a test file with long
descriptive names does not outrank the module it tests. Function bodies, comments,
strings and variables inside functions are not read. In a repository with more than 5,000
source files, only the 5,000 with the best path matches are read; the rest are scored by
path alone.

## The list

Candidates are sorted by score, then by path. Up to `--top` files are shown (5 by
default, 20 at most), and only those that reach half the best score. Every file accepted
into `touches` has to change, so a weak match offered as scope would cost more than an
omitted one.

When nothing matches, the table is replaced by one line and question 1 asks where the
change should live.

## The three questions

1. **Scope.** The top match, all candidates, or files you name. The answer becomes
   `touches`.
2. **Failure behaviour.** Fail fast, serialise, or recover. These are prompts for the
   `intent` sentence; nothing checks which one you chose.
3. **Proof.** The command for the spec's invariant. The suggestions depend on the
   suffix of the top candidate:

| Top candidate | Focused suggestion | Suite suggestion |
|---|---|---|
| `.py`, `.pyi` | `pytest -q tests/test_<slug>.py` | `pytest -q` |
| `.js`, `.jsx`, `.ts`, `.tsx` | none: you name it | `npm test` |
| `.go` | none: you name it | `go test ./...` |
| `.rs` | none: you name it | `cargo test` |
| anything else | none: you name it | none: you name it |

A focused command is offered only where it fails when the test is missing. A filter such
as `go test -run <name>` exits 0 when it matches nothing, so it would pass before the
test exists. The suggestions are bare commands; if your project runs tests through a
wrapper, answer with that (`uv run pytest -q`, `npx vitest run`).

`specguard init` without `--check-cmd` picks from the suite column in the same way, but
looks at every declared file, and stops when they call for more than one command.

## When to ignore the list

- The idea uses words the code does not.
- The behaviour lives in a file whose path and declared names say nothing about it.
- The repository is large and generic words (`user`, `service`, `handler`) match
  everywhere.

In each case answer question 1 with the third option and name the files. The list is
there to save a search, not to decide the scope.
