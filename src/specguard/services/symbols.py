"""Finds the names a source file declares, with one pattern table per language family."""

import posixpath
import re
from types import MappingProxyType

from specguard.services.keywords import split_identifier

_NAME = r"([A-Za-z_][A-Za-z0-9_]*)"
_ACCESS = "public|private|protected|internal"
# An attribute on the declaration's own line, such as Swift's `@objc` or `@available(...)`.
_ATTRIBUTE = r"@[A-Za-z_][A-Za-z0-9_.]*(?:\([^)\n]*\))?"


def _declaration(modifiers: str, keywords: str, before_name: str = "") -> re.Pattern[str]:
    r"""Compile `<modifier>* <keyword> <name>` anchored at the start of a line.

    Every repeated part excludes "\n", so a hostile file (thousands of unclosed `func (`
    lines) costs one pass per line instead of a scan to the end of the file from each.

    Args:
        modifiers: Alternation of words that may precede the keyword, in any number.
        keywords: Alternation of the words that introduce a declaration.
        before_name: What may stand between keyword and name, e.g. a Go method's receiver.
    """
    prefix = rf"(?:(?:{modifiers})[ \t]+)*" if modifiers else ""
    pattern = rf"^[ \t]*{prefix}(?:{keywords})[ \t]+{before_name}{_NAME}"
    return re.compile(pattern, re.MULTILINE)


# `const enum Mode` declares Mode, which the declaration pattern below finds.
_JS_BINDING = rf"(?:const|let|var)[ \t]+(?!enum[ \t]){_NAME}"
# An exported binding is module API whatever it holds; a local one is a symbol only when
# bound to a function. A value opening with "(" is taken for an arrow function, because
# looking for its "=>" would mean scanning a parameter list of unbounded length.
_JS_EXPORT = re.compile(rf"^[ \t]*export[ \t]+(?:declare[ \t]+)?{_JS_BINDING}", re.MULTILINE)
_JS_FUNCTION = re.compile(
    rf"^[ \t]*{_JS_BINDING}[ \t]*(?::[^=\n]*)?=[ \t]*(?:async[ \t]+)?"
    r"(?:function\b|\(|[A-Za-z_][A-Za-z0-9_]*[ \t]*=>)",
    re.MULTILINE,
)
_PYTHON = _declaration("async", "def|class")
_ECMASCRIPT = _declaration(
    "export|default|declare|abstract|async|const",
    r"function\*?|class|interface|enum|type|namespace",
    before_name=r"(?:\*[ \t]*)?",
)
_GO = _declaration("", "func|type", before_name=r"(?:\([^)\n]*\)[ \t]*)?")
_RUST = _declaration(
    r'pub(?:\([^)\n]*\))?|async|unsafe|const|extern(?:[ \t]+"[^"\n]*")?',
    "fn|struct|enum|trait|type",
)
_SWIFT = _declaration(
    f"{_ACCESS}|fileprivate|open|static|class|final|override|mutating|required|convenience"
    f"|indirect|{_ATTRIBUTE}",
    "func|class|struct|enum|protocol|extension|actor|typealias",
)
# Before a Kotlin function's name come its type parameters and its receiver type.
_KOTLIN = _declaration(
    f"{_ACCESS}|open|abstract|final|override|suspend|inline|operator|infix|data|sealed|enum"
    f"|annotation|inner|value|companion|expect|actual|{_ATTRIBUTE}",
    "fun|class|interface|object|typealias",
    before_name=r"(?:<[^>\n]*>[ \t]*)?(?:[A-Za-z_][A-Za-z0-9_<>?,]*\.)*",
)
_RUBY = _declaration(
    "private|protected|public|private_class_method",
    "def|class|module",
    before_name=r"(?:self\.|(?:[A-Za-z_][A-Za-z0-9_]*::)*)",
)
# Shared by Java, C#, PHP, C and C++. Finds their types and PHP functions; methods in
# these languages carry no keyword to anchor on.
_C_FAMILY = _declaration(
    f"{_ACCESS}|static|final|abstract|sealed|partial|readonly|enum|typedef",
    "class|interface|struct|enum|trait|record|function",
)
_FAMILIES: tuple[tuple[str, tuple[re.Pattern[str], ...]], ...] = (
    (".py .pyi", (_PYTHON,)),
    (".js .jsx .ts .tsx", (_ECMASCRIPT, _JS_EXPORT, _JS_FUNCTION)),
    (".go", (_GO,)),
    (".rs", (_RUST,)),
    (".swift", (_SWIFT,)),
    (".kt", (_KOTLIN,)),
    (".rb", (_RUBY,)),
    (".java .cs .php .c .h .cpp .hpp", (_C_FAMILY,)),
)
_PATTERNS = MappingProxyType(
    {suffix: patterns for suffixes, patterns in _FAMILIES for suffix in suffixes.split()}
)
# `test_login`, `testLogin`, `TestLogin`; not `TestsAddedRule` or `testimonial_list`.
_TEST_NAME = re.compile(r"_*[Tt]est(?=[A-Z0-9_]|$)")


def symbol_tokens(path: str, source: str) -> set[str]:
    """Return the words of the names source declares, read in the language of path's suffix.

    Test functions and classes are left out: their long, descriptive names would let a
    test file outrank the module that owns the behaviour.
    """
    patterns = _PATTERNS.get(posixpath.splitext(path)[1].lower(), ())
    names = (name for pattern in patterns for name in pattern.findall(source))
    return {
        token for name in names if not _TEST_NAME.match(name) for token in split_identifier(name)
    }
