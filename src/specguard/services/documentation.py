"""Documentation files for an idea about documentation, which rarely names a page.

"Document the retry settings" shares no word with `docs/configuration.md`. No other word
gets this treatment: `frame` compares spellings and knows no synonyms.
"""

from specguard.domain.file_kinds import is_documentation
from specguard.services.keywords import split_identifier
from specguard.services.matching import KeywordIndex

# Names of a documentation folder; an idea that uses one of them means any of them.
_FOLDER_WORDS = frozenset({"doc", "docs", "document", "documentation"})
_TOPIC_WORDS = _FOLDER_WORDS | {"readme", "guide"}


def path_hits(path: str, index: KeywordIndex) -> frozenset[str]:
    """Return the keywords found in path; for a page in `docs/`, `document` is one."""
    tokens = split_identifier(path)
    if is_documentation(path) and not _FOLDER_WORDS.isdisjoint(tokens):
        tokens += _FOLDER_WORDS
    return index.hits(tokens)


def topic_hits(path: str, index: KeywordIndex) -> frozenset[str]:
    """Return the keywords any documentation file answers, less those its own path has.

    So `README.md` still comes before every other page for an idea that says "readme".
    """
    if not is_documentation(path):
        return frozenset()
    return index.hits(_TOPIC_WORDS) - path_hits(path, index)
