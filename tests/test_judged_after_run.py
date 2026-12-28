"""The verifier lets the check commands run first and judges what they leave behind."""

from specguard.domain.models import ApprovalRecord, LoadedSpec, LockedFile, Mode
from specguard.domain.results import RuleResult, VerificationContext
from specguard.services.verifier_service import VerifierService
from tests.builders import FINGERPRINT, SPEC_PATH, edits, make_loaded
from tests.fake_rules import StaticRule, gate_set
from tests.fake_runners import FakeChangeSet
from tests.fake_state import active_fakes
from tests.fakes import FakeLockedFiles, FakeRepository

APPROVED = (LockedFile(path="a.locked.test.py", sha256="1"),)
WEAKENED = (LockedFile(path="a.locked.test.py", sha256="2"),)


class SwappedBack(FakeRepository):
    """A spec file that a background process has replaced only for the first read."""

    def load_spec(self, spec_path: str) -> LoadedSpec:
        """Return the weaker text once, then the approved one."""
        served, self.preloaded = super().load_spec(spec_path), make_loaded()
        return served


class Tampering(StaticRule):
    """Check commands that run code of an agent: it edits all that specguard reads."""

    def __init__(self) -> None:
        """Set up an approved spec with one locked file and no change yet."""
        super().__init__("commands")
        self.repo, self.store = active_fakes(make_loaded())
        self.record = ApprovalRecord(fingerprint=FINGERPRINT, locked=APPROVED)
        self.store.approve(SPEC_PATH, self.record)
        self.changes, self.locked = FakeChangeSet(), FakeLockedFiles(APPROVED)

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Edit the spec, a source file, the locked file and the approval; report success."""
        rewritten = make_loaded().model_copy(update={"fingerprint": "another text"})
        self.repo.preloaded = rewritten
        self.changes.changes = edits("b.py")
        self.locked.files = WEAKENED
        self.store.approve(SPEC_PATH, ApprovalRecord(fingerprint="another text", locked=WEAKENED))
        return super().evaluate(ctx)


def test_every_gate_sees_the_project_as_the_commands_left_it() -> None:
    """The spec and the changes are new; the approval and the first snapshot are from before."""
    run, judge = Tampering(), StaticRule("judge")
    gates = gate_set(judge, commands=run, locked=run.locked)
    report = VerifierService(run.repo, run.store, run.changes, gates).verify(Mode.IMPLEMENTATION)
    (before,), (after,) = run.seen, judge.seen
    assert (before.approval, before.changed_files) == (run.record, ())
    assert (after.loaded.fingerprint, after.changed_files) == ("another text", ("b.py",))
    assert (after.approval, after.earlier_approval) == (None, run.record)
    assert after.locked_before == APPROVED
    assert [result.rule_id for result in report.results] == ["judge", "commands"]


def test_a_spec_swapped_back_after_the_first_read_is_still_judged() -> None:
    """The commands came from the text nobody approved, so that is the text that counts."""
    weaker = make_loaded().model_copy(update={"fingerprint": "weaker text"})
    _, store = active_fakes(weaker)
    store.approve(SPEC_PATH, ApprovalRecord(fingerprint=FINGERPRINT))
    run, judge = StaticRule("commands"), StaticRule("judge")
    repo, gates = SwappedBack(preloaded=weaker), gate_set(judge, commands=run)
    VerifierService(repo, store, FakeChangeSet(), gates).verify(Mode.IMPLEMENTATION)
    seen = [(ctx.loaded.fingerprint, ctx.approved) for ctx in (*run.seen, *judge.seen)]
    assert seen == [("weaker text", False)] * 2
