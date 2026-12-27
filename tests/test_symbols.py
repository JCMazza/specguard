"""Symbol detection: one pattern table per language family, linear on hostile input."""

import time

import pytest

from specguard.domain.conventions import CODE_SUFFIXES
from specguard.services.symbols import symbol_tokens

PYTHON = """
async def flush_cart(): ...
class VoiceStream:
    def on_interrupt(self): ...
flush_everything()
"""
TYPESCRIPT = """
export default function onInterrupt() {}
export abstract class BaseRepo {}
async function* rows() {}
export const enum Mode {}
    interface CartState {}
export type OrderId = string
export const useTotals = (): Totals => {
export const Button: React.FC<Props> = ({ label }) => {
const double = x => x * 2
const retry = async function () {}
const plain = 3
  type = "button";
"""
TS_WORDS = "on interrupt base repo rows mode cart state order id use totals button double retry"
GO = """
func (s *Server) ResetSession() {}
func Map[T any](xs []T) {}
type Cart struct {
x := func(a int) {}
"""
RUST = """
pub(crate) fn apply_update() {}
pub const fn max_len() -> usize {}
pub unsafe extern "C" fn ffi_entry() {}
const LIMIT: u32 = 1;
"""
SWIFT = """
private func loadCart() {}
class func sharedSession() -> Session {}
@objc override static func viewDidLoad() {}
final class CheckoutModel {}
public protocol Storing {}
"""
KOTLIN = """
private suspend fun fetchTotals(): Totals {}
fun <T> List<T>.secondOrNull(): T? = null
fun Cart.totalPrice(): Int = 0
enum class Mode { A }
companion object {
"""
RUBY = """
def self.flush_cart
private def secret_key
  def valid?
class Admin::UsersController < Base
module Billing
"""
OTHER = """
public final class CartService {
abstract public function handle(): void;
typedef struct Node {
enum class Kind {
    public void save() {}
"""
DECLARATIONS = [
    ("a.py", PYTHON, "flush cart voice stream on interrupt"),
    ("a.tsx", TYPESCRIPT, TS_WORDS),
    ("a.go", GO, "reset session map cart"),
    ("a.rs", RUST, "apply update max len ffi entry"),
    ("a.swift", SWIFT, "load cart shared session view did checkout model storing"),
    ("a.kt", KOTLIN, "fetch totals second or null total price mode"),
    ("a.rb", RUBY, "flush cart secret key valid users controller billing"),
    ("A.PHP", OTHER, "cart service handle node kind"),
]
HOSTILE = [
    ("a.go", "func (\n" * 70_000),
    ("a.rs", "pub(\n" * 70_000 + 'pub extern "\n' * 70_000),
    ("a.ts", "const x = (" + ")):" * 150_000 + "\n" + "export " * 100_000),
    ("b.ts", "const x: " + "a" * 500_000 + "\n" + "const y: (" * 60_000),
    ("a.kt", "fun <\n" * 70_000 + "fun " + "a." * 200_000 + "\n" + "@A(" * 100_000),
    ("a.swift", "@objc(\n" * 70_000 + " " * 500_000 + "x"),
    ("a.rb", "def " + "A::" * 200_000 + "\n" + "private " * 100_000),
]


@pytest.mark.parametrize(("path", "source", "words"), DECLARATIONS)
def test_declarations_are_found_per_language_family(path: str, source: str, words: str) -> None:
    """Each family's declaration forms yield the words of the declared names, and no others."""
    assert symbol_tokens(path, source) == set(words.split())


def test_every_code_suffix_has_a_pattern_and_other_files_have_none() -> None:
    """Whatever is read as code is scanned; prose with code-like lines is not."""
    source = "class Foo\nfunc Foo()\nfn Foo()\ndef Foo\nfun Foo()\nfunction Foo()\n"
    assert all(symbol_tokens(f"a{suffix}", source) == {"foo"} for suffix in CODE_SUFFIXES)
    assert symbol_tokens("notes.md", source) == set()


def test_test_functions_and_classes_do_not_count() -> None:
    """A test's name describes behaviour, not a seam; production names that start alike count."""
    tests = "def test_kills_the_tree(): ...\nclass TestTree: ...\ndef _test_helper(): ...\n"
    assert symbol_tokens("test_tree.py", tests + "def a_fixture(): ...\n") == {"a", "fixture"}
    kept = "class TestsAddedRule: ...\ndef testimonial_list(): ...\n"
    assert symbol_tokens("a.py", kept) == {"tests", "added", "rule", "testimonial", "list"}
    assert symbol_tokens("a.go", "func TestKill(t *testing.T) {}\nfunc Kill() {}\n") == {"kill"}
    assert symbol_tokens("a.swift", "func testAdds() {}\nfunc add() {}\n") == {"add"}


@pytest.mark.parametrize(("path", "source"), HOSTILE)
def test_symbol_scan_is_linear_on_hostile_input(path: str, source: str) -> None:
    """Unclosed brackets, endless modifiers and huge lines scan in linear time."""
    started = time.perf_counter()
    symbol_tokens(path, source + "\n")
    assert time.perf_counter() - started < 1.0
