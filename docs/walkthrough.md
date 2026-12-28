# Walkthrough

One small task from idea to commit, then a second one with a locked acceptance test. The
output is from a Python project with a `src/shop` package, run in an 80-column terminal.

- [Frame the idea](#frame-the-idea)
- [Write the contract](#write-the-contract)
- [Approve it](#approve-it)
- [Implement and check](#implement-and-check)
- [Commit and close](#commit-and-close)
- [Lock an acceptance test](#lock-an-acceptance-test)

## Frame the idea

`frame` takes keywords from a sentence, ranks the files that match them and prints three
questions: which files, what must be true when the work is done, and which command proves
it.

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
│ Answer in shorthand, e.g. '1a 2b 3a'. Where no option fits, answer in words: │
│                                                                              │
│ 1. Scope & owning seam: Which files will the change modify or create? They   │
│ become `touches`, and one that stays unchanged fails the check.              │
│    [a] Only the top match: src/shop/coupons.py                               │
│    [b] src/shop/coupons.py plus its test file tests/test_coupons.py          │
│    [c] Other files, from this list or not: I will name them                  │
│                                                                              │
│ 2. Wanted behaviour: What must be true when "expired coupons should be       │
│ rejected at checkout" is done? Give one example, and say what happens at the │
│ edges.                                                                       │
│    [a] I will state it in my own words, with one example                     │
│    [b] Propose one sentence with an example, and I will correct it           │
│    [c] Propose it, and refuse any invalid input with a clear error that      │
│ changes nothing                                                              │
│                                                                              │
│ 3. Verification gate: Which deterministic command will prove that behaviour? │
│    [a] A focused test: pytest -q tests/test_coupons.py                       │
│    [b] The full suite: pytest -q                                             │
│    [c] Another deterministic command: I will name it                         │
│                                                                              │
│ Then lock it: specguard init expired-coupons-rejected-checkout -t <file> ... │
│ --intent "<what must be true>" --check-cmd "<command>"                       │
╰──────────────────────────────────────────────────────────────────────────────╯
```

The ranking is a keyword match on paths and declared names ([how it works](framing.md)),
so treat the list as a suggestion. Here the answer to question 1 is `1b`, the coupon
module and its test file. Question 2 is answered in words, with the sentence that becomes
`--intent` below. Question 3 is `3c`, since this project runs its tests with
`uv run pytest -q`. You can skip `frame` and go straight to `init`.

## Write the contract

`init` writes `specs/<id>.spec.yaml`, pins the current commit as the base of the diff and
makes the spec active. It does not approve it. It refuses to start while files have
uncommitted changes, because they would be counted as this spec's work.

```console
$ specguard init expired-coupons-rejected-checkout \
    -t src/shop/coupons.py -t tests/test_coupons.py \
    --title "Reject expired coupons" \
    --intent "apply_coupon raises CouponExpired when the coupon expired before today, and the total is left unchanged." \
    --check-cmd "uv run pytest -q"
╭────────────────── spec: expired-coupons-rejected-checkout ───────────────────╮
│ Title: Reject expired coupons                                                │
│ File: specs/expired-coupons-rejected-checkout.spec.yaml (18 lines)           │
│ Base: 4df2067a5812107df3e591192b63d82200973583 (current HEAD)                │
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
│   strict_scope: false  (undeclared changes warn, test configuration fails)   │
│   max_changed_files: null  (no limit on changed files)                       │
│   max_diff_lines: null  (no limit on changed lines)                          │
│   locked_patterns: ["*.locked.test.*", "*_locked_test.go"]                   │
│ Locked files (0): no file matches locked_patterns                            │
╰──────────────────────────────────────────────────────────────────────────────╯
No assumptions logged.
Review it, then run `specguard approve`.
```

Without `--check-cmd`, `init` takes the test command of the declared files' language
(`pytest -q`, `npm test`, `go test ./...` or `cargo test`) and says so. When none or several
apply, it asks you to name one.

The file starts with one command and the default policy. Edit it now if you want more
commands, a limit on the size of the change, a strict scope or locked tests;
[the reference](reference.md#the-spec-file) lists the fields. An edit made after you have
approved voids the approval.

## Approve it

`approve` prints the same panel, with the approval line reading
`Approval: waiting for your answer`, and then asks:

```console
$ specguard approve
No assumptions logged.
Approve this contract, including its commands? [y/N]: y
Approved specs/expired-coupons-rejected-checkout.spec.yaml (1417078c3f7c). Tell the agent it is approved. When it reports done, run `specguard check`.
```

This is the only command that records an approval, and it needs an interactive terminal.
From a pipe or an agent's shell it prints the panel, refuses and exits 2:

```text
error: Approval needs an interactive terminal, and this command has none. A person runs `specguard approve` directly in a terminal; an agent asks the user to do so.
```

Until the spec is approved `check` fails, and the spec's commands are not run.

## Implement and check

You or the agent write the code. A guess that the contract does not settle goes into the
log:

```bash
specguard assumptions --add "A coupon is still valid on its expiry date; it is rejected from the next day."
```

`check` can be run at any time. The README shows it on a half-finished change. When the
work is there but a test fails, the `invariants` gate quotes the output that names the
failure, up to 15 lines of it. With everything done:

```console
$ specguard check
    specguard scorecard: expired-coupons-rejected-checkout (implementation)
┏━━━━━━━━━━━━━━━━┳━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Rule           ┃ Status ┃ Details                                            ┃
┡━━━━━━━━━━━━━━━━╇━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ line-limit     │ PASS   │ Spec is 18/50 lines and 717/4000 characters.       │
│ spec-integrity │ PASS   │ Spec matches the version a human approved.         │
│ touched-files  │ PASS   │ All 2 declared files modified.                     │
│ diff-budget    │ PASS   │ No budget declared (2 file(s), 29 line(s)).        │
│ tests-added    │ PASS   │ 1 test file(s) gained lines.                       │
│                │        │ - tests/test_coupons.py                            │
│ anti-slop      │ PASS   │ No slop detected in 2 declared file(s), the only   │
│                │        │ ones read: looked for marker words such as TODO,   │
│                │        │ stub bodies in Python.                             │
│ locked-tests   │ PASS   │ No file matches locked_patterns; nothing is        │
│                │        │ locked.                                            │
│ invariants     │ PASS   │ All 1 invariant(s) hold.                           │
│                │        │ - checks-pass: exit 0 (uv run pytest -q)           │
└────────────────┴────────┴────────────────────────────────────────────────────┘
Assumptions logged (1):
  - A coupon is still valid on its expiry date; it is rejected from the next
    day.
VERDICT: PASS - all 8 gates passed
No gate judges whether the change does what the intent says: review the diff.
```

The verdict is the line that starts with `VERDICT:`, and the exit code follows it. The
line after a PASS says what is left to you.

| Verdict | Exit code |
|---|---|
| `PASS - all 8 gates passed` | 0 |
| `PASS with N warning(s) - no gate failed; review them` | 0 |
| `FAIL - N gate(s) failed` | 1 |
| `FAIL - N warning(s), which --strict does not allow: GATE, ...` | 1, only with `--strict` |

## Commit and close

Commit the spec and `.specguard/assumptions.jsonl` together with the work.

```console
$ git add -A && git commit -q -m "Reject expired coupons"
$ specguard done
Closed expired-coupons-rejected-checkout.
```

## Lock an acceptance test

Tests that the agent writes are as good as the agent. A locked file is one that the agent
may run but not change: write the test yourself, approve, and only then let the agent
implement.

1. Create the spec with `specguard init`, as above, and declare the test you are about to
   write with `-t` as well: `-t src/shop/shipping.py -t tests/test_shipping_locked.py`.
   Left out, it is an undeclared change, which warns or, with `strict_scope: true`, fails.
2. Write the acceptance test, and name a pattern for it in the spec's `locked_patterns`.
   Use a file name your test runner collects. pytest collects
   `tests/test_shipping_locked.py` and ignores `shipping.locked.test.py`, so a pytest
   project needs `locked_patterns: ["test_*_locked.py"]`. `node --test` runs
   `shipping.locked.test.js` and `go test` runs `shipping_locked_test.go`; the default
   patterns match both.
3. Run `specguard approve`. The end of the panel names the files this approval locks:

```console
$ specguard approve
│ Touches:                                                                     │
│   - src/shop/shipping.py                                                     │
│   - tests/test_shipping_locked.py                                            │
│ Invariants (each command runs without a shell):                              │
│   - checks-pass: `uv run pytest -q` exits 0                                  │
│     runs: uv run pytest -q                                                   │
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
Approved specs/free-shipping-threshold.spec.yaml (017cc08faa68). Tell the agent it is approved. When it reports done, run `specguard check`.
```

4. Let the agent implement. `check` compares the locked files, byte for byte, with what
   you approved, once before it runs the spec's commands and once after. When the locked
   test was edited, the row reads:

```text
│ locked-tests   │ FAIL   │ Locked tests differ from the approved snapshot.    │
│                │        │ Revert the change, or the user reviews it and runs │
│                │        │ `specguard approve` again.                         │
│                │        │ - modified: tests/test_shipping_locked.py          │
```

Each `approve` pins the files as they are at that moment. If they differ from your last
approval, the panel says so before it asks. Read that part before you answer:

```text
│ Locked files (1): tests/test_shipping_locked.py                              │
│ Changed since your last approval:                                            │
│   - modified: tests/test_shipping_locked.py                                  │
╰──────────────────────────────────────────────────────────────────────────────╯
No assumptions logged.
Approve this contract, including its commands? [y/N]: n
Not approved. Nothing was recorded.
```

A locked test can stay untouched and still be switched off from another file, for example
by a `tests/conftest.py` that tells pytest to skip it. `touched-files` fails an undeclared
change to such a file, whatever the policy says;
[the reference](reference.md#the-gates-in-detail) lists the names it knows. The spec above
goes further: `strict_scope: true` fails every other undeclared change, and because
`conftest.py` is locked too, `locked-tests` reports
`added after approval: tests/conftest.py`.

Withdrawing an approval does not hide a change to a locked file. If the spec is activated
without a terminal, or deleted and created again under the same id, the approval stops
counting, but `check` and the next `approve` still name each locked file that differs from
what you last approved.

Things to know:

- Locks belong to the active spec. A file that one spec locked is not protected under a
  later one unless that spec's `locked_patterns` match it too.
- gitignored files are never locked. Ignore caches such as `__pycache__/`; otherwise a
  directory pattern like `tests/acceptance/*` reports each new cache file as added.
- `check --mode authoring` skips the comparison, for the time you are still writing the
  test. It is a CLI option; the MCP tools have no such mode.
