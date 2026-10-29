"""Renders a starter atomic spec as YAML. JSON-quoted scalars are valid YAML."""

import json

from specguard.domain.models import AtomicSpec


def render_spec_yaml(spec: AtomicSpec, max_lines: int) -> str:
    """Return YAML text for spec, headed by a reminder of the line budget."""
    lines = [
        f"# Atomic spec: one behaviour, <= {max_lines} lines. Split if it grows.",
        f"id: {spec.id}",
        f"title: {json.dumps(spec.title)}",
        f"intent: {json.dumps(spec.intent)}",
        "touches:",
        *(f"  - {json.dumps(path)}" for path in spec.touches),
        "invariants:",
    ]
    for inv in spec.invariants:
        lines += [
            f"  - id: {json.dumps(inv.id)}",
            f"    description: {json.dumps(inv.description)}",
            f"    command: {json.dumps(inv.command)}",
        ]
    lines.append(f"base_ref: {json.dumps(spec.base_ref)}")
    return "\n".join(lines) + "\n"
