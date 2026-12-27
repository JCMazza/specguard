"""What node and cargo print when a check fails, shortened from real runs."""

# The passing tests that follow or precede a failure in TAP.
OK = "".join(f"# Subtest: ok {n}\nok {n} - ok {n}\n" for n in range(2, 14))
# node 22, shortened: `node --test` writes TAP when its output is no terminal.
TAP = f"""\
TAP version 13
# Subtest: adds tags
not ok 1 - adds tags
  ---
  duration_ms: 1.832706
  type: 'test'
  location: '/app/test/a.test.js:2:1'
  failureType: 'testCodeFailure'
  error: |-
    Expected values to be strictly deep-equal:
    + actual - expected

      {{
        list: [
          1,
          2,
          3,
          4,
    +     5
    -     6
        ],
        n: 1
      }}

  code: 'ERR_ASSERTION'
  ...
{OK}1..13
# tests 13
# suites 0
# pass 12
# fail 1
# cancelled 0
# skipped 0
# todo 0
# duration_ms 47.431046
"""
# node 23 and later write this format instead.
SPEC = """\
\u2716 failing tests:

test at test/a.test.js:2:1
\u2716 adds tags (1.842729ms)
  AssertionError [ERR_ASSERTION]: Expected values to be strictly deep-equal:
  + actual - expected

    {
  +   n: 1
  -   n: 2
    }

      at TestContext.<anonymous> (/app/test/a.test.js:2:30)
      at Test.start (node:internal/test_runner/test:944:17) {
    generatedMessage: true,
    code: 'ERR_ASSERTION',
    actual: { n: 1 },
    expected: { n: 2 },
    operator: 'deepStrictEqual',
    diff: 'simple'
  }
"""
CARGO = """\
   Compiling confkit v0.1.0 (/app)
error[E0004]: non-exhaustive patterns: `Line::Comment` not covered
  --> src/parser.rs:42:15
   |
42 |         match line {
   |               ^^^^ pattern `Line::Comment` not covered
   |
note: `Line<'_>` defined here
  --> src/line.rs:11:10
   |
11 | pub enum Line<'a> {
   |          ^^^^
...
14 |     Comment,
   |     ------- not covered
   = note: the matched value is of type `Line<'_>`
help: ensure that all possible cases are being handled
   |
46 ~         Line::Comment => todo!(),
   |

For more information about this error, try `rustc --explain E0004`.
error: could not compile `confkit` (lib test) due to 1 previous error
"""
