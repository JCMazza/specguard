"""The spec size budget: lines and characters, at creation, on activation and in the gate."""

from pathlib import Path

import pytest

from specguard.domain.conventions import MAX_SPEC_CHARS
from specguard.domain.exceptions import SpecValidationError
from specguard.domain.results import RuleStatus
from specguard.infrastructure.fs_repository import FsSpecRepository
from specguard.rules.line_limit_rule import LineLimitRule
from specguard.services.spec_service import SpecService
from tests.builders import SPEC_PATH, YAML_BASE, make_ctx, make_draft
from tests.fake_runners import HEAD_SHA, FakeChangeSet
from tests.fake_state import FakeApprovalStore
from tests.fakes import FakeRepository

PATHS = ", ".join(["a.py"] * 800)
FLOW = f"{{id: big, title: t, intent: i, base_ref: {HEAD_SHA}, touches: [{PATHS}]}}\n"


def test_budget_is_fifty_lines_of_eighty_characters() -> None:
    """The character bound follows from the line bound, so the two cannot drift apart."""
    assert MAX_SPEC_CHARS == 4000


@pytest.mark.parametrize(("chars", "status"), [(4000, RuleStatus.PASS), (4001, RuleStatus.FAIL)])
def test_line_limit_bounds_characters_too(chars: int, status: RuleStatus) -> None:
    """Exactly 4000 characters passes; one more fails, whatever the line count."""
    result = LineLimitRule().evaluate(make_ctx(line_count=12, char_count=chars))
    assert result.status is status


def test_one_enormous_line_cannot_defeat_the_cap() -> None:
    """A one-line spec over the character bound fails with both counts and both limits."""
    result = LineLimitRule().evaluate(make_ctx(line_count=1, char_count=12_000))
    assert result.message == (
        "Spec is 1 lines (limit 50) and 12000 characters (limit 4000); split it."
    )
    assert result.findings == (SPEC_PATH,)


def test_line_limit_reports_both_measures_and_honours_custom_bounds() -> None:
    """The PASS message shows what was measured; injected bounds replace the defaults."""
    ctx = make_ctx(line_count=10, char_count=400)
    assert LineLimitRule().evaluate(ctx).message == "Spec is 10/50 lines and 400/4000 characters."
    assert LineLimitRule(max_chars=399).evaluate(ctx).status is RuleStatus.FAIL


def test_init_refuses_an_essay_before_writing() -> None:
    """An intent that pushes the spec past the character bound never reaches disk."""
    repo, store = FakeRepository(), FakeApprovalStore()
    draft = make_draft("essay", intent="word " * 900)
    with pytest.raises(SpecValidationError, match=r"limit is 50 lines and 4000 characters\. Split"):
        SpecService(repo, store, FakeChangeSet()).init_spec(draft)
    assert (repo.files, store.active) == ({}, None)


def test_use_refuses_a_flow_style_spec_on_one_line() -> None:
    """A hand-written one-line spec over the bound is not activated."""
    repo, store = FakeRepository(files={"specs/big.spec.yaml": FLOW}), FakeApprovalStore()
    service = SpecService(repo, store, FakeChangeSet())
    with pytest.raises(SpecValidationError, match=f"is 1 lines and {len(FLOW)} characters"):
        service.activate("specs/big.spec.yaml", keep_approval=True)
    assert store.active is None


def test_repository_counts_characters_of_the_raw_text(tmp_path: Path) -> None:
    """The count is of decoded text, so a BOM and CRLF line ends do not change it."""
    text = "id: demo\ntitle: Tïtle\nintent: I\ntouches: [a.py]\n" + YAML_BASE
    (tmp_path / "plain.spec.yaml").write_bytes(text.encode("utf-8"))
    crlf = b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode("utf-8")
    (tmp_path / "crlf.spec.yaml").write_bytes(crlf)
    repo = FsSpecRepository(tmp_path)
    assert repo.load_spec("plain.spec.yaml").char_count == len(text)
    assert repo.load_spec("crlf.spec.yaml").char_count == len(text)
