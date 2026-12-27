"""Loads YAML for spec files as plain data.

A spec is approved by a human who read its text, so the loader refuses the parts of YAML
that make the parsed value differ from what is on the page.
"""

from abc import abstractmethod
from collections.abc import Iterator
from typing import Protocol

import yaml

_CORE = "tag:yaml.org,2002:"
# The types JSON has. Anything else is built into something the text does not show: an
# unquoted date becomes a date object and a `<<` merge key copies another mapping in.
_PLAIN = ("str", "int", "float", "bool", "null", "seq", "map")
_PLAIN_TAGS = frozenset(_CORE + name for name in _PLAIN)


class _TagResolver(Protocol):
    """The part of PyYAML's resolver used here; its stubs leave the method untyped."""

    @abstractmethod
    def resolve(self, kind: type[yaml.Node], value: str, implicit: tuple[bool, bool]) -> str:
        """Return the tag of a node of this kind and value; implicit is (plain, quoted)."""


_RESOLVER: _TagResolver = yaml.resolver.Resolver()


def _error(problem: str, node: yaml.Node) -> yaml.YAMLError:
    """Build a one-line error that ends with the line node starts on."""
    return yaml.YAMLError(f"{problem} (line {node.start_mark.line + 1})")


def _nodes(root: yaml.Node | None) -> Iterator[yaml.Node]:
    """Yield every node once in document order, mapping keys included (none for an empty file).

    The walk is iterative and tracks visited nodes, so recursive aliases (&a [*a]) terminate.
    """
    pending, seen = [] if root is None else [root], set[int]()
    while pending:
        node = pending.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        yield node
        if isinstance(node, yaml.MappingNode):
            pending += [child for pair in reversed(node.value) for child in reversed(pair)]
        elif isinstance(node, yaml.SequenceNode):
            pending += reversed(node.value)


def _reject_duplicate_keys(node: yaml.Node) -> None:
    """Fail on a repeated mapping key, which YAML would otherwise resolve as 'last one wins'.

    A second `invariants:` block could silently replace the one a reviewer read.
    """
    if not isinstance(node, yaml.MappingNode):
        return
    seen = set[str]()
    for key, _ in node.value:
        name = str(key.value)
        if name in seen:
            raise _error(f"duplicate key {name!r}", key)
        seen.add(name)


def _implied_tag(node: yaml.Node) -> str:
    """Return the tag YAML infers for node from its text alone, as if it carried no tag."""
    if isinstance(node, yaml.ScalarNode):
        plain = node.style is None
        return _RESOLVER.resolve(yaml.ScalarNode, node.value, (plain, not plain))
    return _CORE + ("seq" if isinstance(node, yaml.SequenceNode) else "map")


def _reject_tags(node: yaml.Node) -> None:
    """Fail on a tag that changes its value: `!!binary` decodes base64, `!!null 200` is null."""
    if node.tag != _implied_tag(node):
        tag = node.tag.replace(_CORE, "!!")
        raise _error(f"the tag {tag} changes what this value is; remove it", node)


def _reject_other_types(node: yaml.Node) -> None:
    """Fail on a key or value that YAML reads as a type outside the plain ones."""
    if node.tag not in _PLAIN_TAGS:
        tag = node.tag.replace(_CORE, "!!")
        problem = f"{node.value!r} is read as {tag}, which a spec cannot hold; quote it"
        raise _error(problem, node)


# Every check sees every node; a further restriction is one entry here.
_CHECKS = (_reject_duplicate_keys, _reject_tags, _reject_other_types)


def _compose(text: str) -> yaml.Node | None:
    """Parse text into its node graph, the form that still shows tags and repeated keys."""
    loader = yaml.SafeLoader(text)
    try:
        return loader.get_single_node()
    finally:
        loader.dispose()


def load_yaml(text: str) -> object:
    """Decode one YAML document safely (no arbitrary object construction) into plain data.

    Raises:
        yaml.YAMLError: Syntax error, duplicate key, tag, or a type outside the plain ones.
    """
    for node in _nodes(_compose(text)):
        for check in _CHECKS:
            check(node)
    loaded: object = yaml.safe_load(text)
    return loaded
