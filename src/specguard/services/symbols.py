"""Finds the names a source file declares, with one pattern table per language family."""

import posixpath
import re
from types import MappingProxyType

from specguard.services.keywords import split_identifier

_ID = "[A-Za-z_][A-Za-z0-9_]*"
_NAME = f"({_ID})"
_ACCESS = "public|private|protected|internal"
# An attribute on the declaration's own line, such as Swift's `@objc` or `@available(...)`.
_ATTRIBUTE = r"@[A-Za-z_][A-Za-z0-9_.]*(?:\([^)\n]*\))?"
# A type-argument list on one line, nested up to three deep: `<String, List<Pair<K, V>>>`.
# Each character has one reading, so a line of unclosed brackets is given up in one pass.
_ARGS = r"<(?:[^<>\n]|<(?:[^<>\n]|<[^<>\n]*>)*>)*>"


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
    rf"(?:function\b|\(|{_ID}[ \t]*=>)",
    re.MULTILINE,
)
_PYTHON = _declaration("async", "def|class")
_ECMASCRIPT = _declaration(
    "export|default|declare|abstract|async|const",
    r"function\*?|class|interface|enum|type|namespace",
    # An anonymous `export default class extends Base` declares no name.
    before_name=r"(?:\*[ \t]*)?(?!(?:extends|implements)\b)",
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
    # `class var shared` is a type property; `class` is a modifier there, not a keyword.
    before_name=r"(?!(?:var|subscript)\b)",
)
_KOTLIN_MODIFIERS = (
    f"{_ACCESS}|open|abstract|final|override|suspend|inline|operator|infix|data|sealed|enum"
    f"|annotation|inner|value|companion|expect|actual|{_ATTRIBUTE}"
)
# `fun interface Callback` declares Callback, so `fun` is a modifier before a type.
_KOTLIN_TYPE = _declaration(f"{_KOTLIN_MODIFIERS}|fun", "class|interface|object|typealias")
# Before a Kotlin function's name come its type parameters and its receiver type, and
# after it comes "(". Requiring that keeps a receiver this table cannot read, such as
# one holding a function type, from being taken for the name.
_KOTLIN_FUN = _declaration(
    _KOTLIN_MODIFIERS,
    "fun",
    before_name=rf"(?:{_ARGS}[ \t]*)?(?:{_ID}(?:{_ARGS})?\??\.)*(?={_ID}[ \t]*\()",
)
# A Ruby name may be qualified (`class Admin::Users`, `def self.find`, `def Money.parse`).
# What follows the last qualifier is the name, or nothing this table reads (`def self.[]`).
_RUBY = _declaration(
    "private|protected|public|private_class_method",
    "def|class|module",
    before_name=rf"(?:{_ID}(?:::|\.))*(?!{_ID}(?:::|\.))",
)
# Shared by Java, C#, PHP, C and C++. Finds their types and PHP functions; methods in
# these languages carry no keyword to anchor on. `enum` and `record` are modifiers too:
# `enum class Kind` and `record struct Point` declare Kind and Point.
_C_FAMILY = _declaration(
    f"{_ACCESS}|static|final|abstract|sealed|partial|readonly|enum|typedef|record",
    "class|interface|struct|enum|trait|record|function",
)
_FAMILIES: tuple[tuple[str, tuple[re.Pattern[str], ...]], ...] = (
    (".py .pyi", (_PYTHON,)),
    (".js .jsx .mjs .cjs .ts .tsx .mts .cts", (_ECMASCRIPT, _JS_EXPORT, _JS_FUNCTION)),
    (".go", (_GO,)),
    (".rs", (_RUST,)),
    (".swift", (_SWIFT,)),
    (".kt", (_KOTLIN_TYPE, _KOTLIN_FUN)),
    (".rb", (_RUBY,)),
    (".java .cs .php .c .h .cc .hh .cpp .hpp .cxx", (_C_FAMILY,)),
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
