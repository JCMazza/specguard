"""Renders a starter atomic spec as YAML."""

import json
import re

from specguard.domain.models import AtomicSpec

# Characters YAML cannot carry literally in a quoted scalar: DEL and C1 controls are
# rejected as non-printable, NEL/LS/PS are folded as line breaks, and lone surrogates
# or non-characters cannot be encoded. JSON leaves them raw, so escape them as \uXXXX.
_YAML_UNSAFE = re.compile(r"[\x7f-\x9f\u2028\u2029\ud800-\udfff\ufffe\uffff]")


def _escape(match: re.Match[str]) -> str:
    """Return the YAML backslash-u escape (four hex digits) for one unsafe character."""
    return f"\\u{ord(match.group()):04x}"


def _q(value: str | bool | int | list[str] | None) -> str:
    """Render a YAML scalar via JSON, which is valid YAML.

    Quoting keeps slugs like 'on', 'null' or '0755' as strings; ensure_ascii=False
    writes emoji as-is instead of surrogate pairs; unsafe characters are escaped.
    """
    return _YAML_UNSAFE.sub(_escape, json.dumps(value, ensure_ascii=False))


def _fits_block(lines: list[str]) -> bool:
    """Return True when a literal block scalar carries these lines back unchanged.

    A block needs several lines, starts at its first character, and ends at its last, so
    text with blank or space-led edges stays quoted; so does anything unprintable (tabs,
    carriage returns, NBSP), which a reader could not tell apart in a block.
    """
    edges_hold = lines[0][:1].strip() != "" and lines[-1].strip() != ""
    return len(lines) > 1 and edges_hold and all(line.isprintable() for line in lines)


def _intent_lines(intent: str) -> list[str]:
    """Render the intent: one real line per line when it has several, else one quoted line.

    A block scalar keeps a long intent readable and editable, and makes the line budget
    count what a reviewer has to read.
    """
    lines = intent.split("\n")
    if not _fits_block(lines):
        return [f"intent: {_q(intent)}"]
    # A blank line carries no indentation, so the file has no trailing whitespace of ours.
    return ["intent: |-", *(f"  {line}" if line else "" for line in lines)]


def _invariant_lines(spec: AtomicSpec) -> list[str]:
    """Render the invariants as three-line YAML list items, or as an explicit empty list."""
    if not spec.invariants:
        # A bare `invariants:` key is YAML null, which the spec model rejects.
        return ["invariants: []"]
    return [
        "invariants:",
        *(
            line
            for inv in spec.invariants
            for line in (
                f"  - id: {_q(inv.id)}",
                f"    description: {_q(inv.description)}",
                f"    command: {_q(inv.command)}",
            )
        ),
    ]


def _policy_lines(spec: AtomicSpec) -> list[str]:
    """Render the policy block with its current values so authors can discover it."""
    policy = spec.policy
    return [
        "policy:",
        f"  require_tests: {_q(policy.require_tests)}",
        f"  strict_scope: {_q(policy.strict_scope)}  # true = a change outside touches fails",
        f"  max_changed_files: {_q(policy.max_changed_files)}  # null = no limit",
        f"  max_diff_lines: {_q(policy.max_diff_lines)}  # null = no limit",
        f"  locked_patterns: {_q(list(policy.locked_patterns))}",
    ]


def render_spec_yaml(spec: AtomicSpec, max_lines: int) -> str:
    """Return YAML text for spec, headed by a reminder of the line budget.

    Scalars are JSON-quoted: JSON strings are valid YAML, so titles containing
    ':' or quotes cannot break the document. A multi-line intent is the exception: it
    is written as a block scalar, which needs no quoting.

    Args:
        spec: The validated spec to render.
        max_lines: Budget quoted in the header comment.
    """
    lines = [
        f"# Atomic spec: one behaviour, <= {max_lines} lines. Split if it grows.",
        f"id: {_q(spec.id)}",
        f"title: {_q(spec.title)}",
        *_intent_lines(spec.intent),
        "touches:",
        *(f"  - {_q(path)}" for path in spec.touches),
        *_invariant_lines(spec),
        f"base_ref: {_q(spec.base_ref)}",
        *_policy_lines(spec),
    ]
    return "\n".join(lines) + "\n"
