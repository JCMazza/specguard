"""Symbol detection: one pattern table per language family, reading the declared name."""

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
export default class extends Component {}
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
class var shared: Session { Session() }
"""
KOTLIN = """
private suspend fun fetchTotals(): Totals {}
fun <T> List<T>.secondOrNull(): T? = null
fun <T> Map<String, T>.firstKey(): String = ""
fun <T : Comparable<T>> List<Pair<String, T>>.top(): T = first()
fun Pair<Int, Int>.sum() = first + second
fun Cart.totalPrice(): Int = 0
fun Map<String, (Int) -> Unit>.dispatch() {}
fun interface Callback {
enum class Mode { A }
companion object {
"""
RUBY = """
def self.flush_cart
private def secret_key
  def valid?
class Admin::UsersController < Base
module Billing
def Money.parse(text)
def self.[](key)
"""
OTHER = """
public final class CartService {
abstract public function handle(): void;
typedef struct Node {
enum class Kind {
public record class Item(int Id);
public readonly record struct Point(int X, int Y);
public record Order(int Id);
    public void save() {}
"""
DECLARATIONS = [
    ("a.py", PYTHON, "flush cart voice stream on interrupt"),
    ("a.tsx", TYPESCRIPT, TS_WORDS),
    ("a.go", GO, "reset session map cart"),
    ("a.rs", RUST, "apply update max len ffi entry"),
    ("a.swift", SWIFT, "load cart shared session view did checkout model storing"),
    ("a.kt", KOTLIN, "fetch totals second or null first key top sum total price callback mode"),
    ("a.rb", RUBY, "flush cart secret key valid users controller billing parse"),
    ("A.PHP", OTHER, "cart service handle node kind item point order"),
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
