"""Renders a starter atomic spec as YAML."""

import json

from specguard.domain.models import AtomicSpec


def _invariant_lines(spec: AtomicSpec) -> list[str]:
    """Render each invariant as a three-line YAML list item."""
    return [
        line
        for inv in spec.invariants
        for line in (
            f"  - id: {json.dumps(inv.id)}",
            f"    description: {json.dumps(inv.description)}",
            f"    command: {json.dumps(inv.command)}",
        )
    ]


def _policy_lines(spec: AtomicSpec) -> list[str]:
    """Render the policy block with its current values so authors can discover it."""
    policy = spec.policy
    return [
        "policy:",
        f"  require_tests: {json.dumps(policy.require_tests)}",
        f"  max_changed_files: {json.dumps(policy.max_changed_files)}  # null = no limit",
        f"  max_diff_lines: {json.dumps(policy.max_diff_lines)}  # null = no limit",
        f"  locked_patterns: {json.dumps(list(policy.locked_patterns))}",
    ]


def render_spec_yaml(spec: AtomicSpec, max_lines: int) -> str:
    """Return YAML text for spec, headed by a reminder of the line budget.

    Scalars are JSON-quoted: JSON strings are valid YAML, so titles containing
    ':' or quotes cannot break the document.

    Args:
        spec: The validated spec to render.
        max_lines: Budget quoted in the header comment.
    """
    lines = [
        f"# Atomic spec: one behaviour, <= {max_lines} lines. Split if it grows.",
        f"id: {spec.id}",
        f"title: {json.dumps(spec.title)}",
        f"intent: {json.dumps(spec.intent)}",
        "touches:",
        *(f"  - {json.dumps(path)}" for path in spec.touches),
        "invariants:",
        *_invariant_lines(spec),
        f"base_ref: {json.dumps(spec.base_ref)}",
        *_policy_lines(spec),
    ]
    return "\n".join(lines) + "\n"
