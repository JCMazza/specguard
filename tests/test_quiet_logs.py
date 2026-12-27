"""What the services log at each level: a line by default, the detail only for debugging."""

import logging

import pytest

from specguard.adapters.logging_setup import PACKAGE_LOGGER
from specguard.domain.models import Mode
from specguard.services.framing_service import FramingService
from specguard.services.verifier_service import VerifierService
from tests.builders import make_loaded
from tests.fake_rules import ExplodingRule, gate_set
from tests.fake_runners import FakeChangeSet, FakeRepoScanner
from tests.fake_state import active_fakes
from tests.fakes import FakeRepository

IDEA = "rotate the signing key\nfor tenant acme-corp"


def _crash() -> None:
    """Verify an active spec with one gate that raises RuntimeError('boom')."""
    repo, store = active_fakes(make_loaded())
    VerifierService(repo, store, FakeChangeSet(()), gate_set(ExplodingRule("explodes"))).verify(
        Mode.IMPLEMENTATION
    )


def _frame() -> None:
    """Frame IDEA against a project with one file."""
    files = {"src/keys.py": "def rotate(): ...\n"}
    FramingService(FakeRepoScanner(tuple(files)), FakeRepository(files=files)).frame(IDEA)


def test_a_crashing_gate_logs_one_line_and_no_traceback(caplog: pytest.LogCaptureFixture) -> None:
    """At the CLI's default level the log names the gate and the error, as the scorecard does."""
    caplog.set_level(logging.WARNING, logger=PACKAGE_LOGGER)
    _crash()
    (record,) = caplog.records
    assert (record.levelno, record.exc_info) == (logging.ERROR, None)
    assert record.getMessage() == "Rule explodes crashed (RuntimeError: boom); failing closed"


def test_the_traceback_of_a_crashing_gate_is_a_debug_record(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """-v and SPECGUARD_LOG_LEVEL=DEBUG still show where the gate broke."""
    caplog.set_level(logging.DEBUG, logger=PACKAGE_LOGGER)
    _crash()
    traced = [record for record in caplog.records if record.exc_info]
    assert [record.levelno for record in traced] == [logging.DEBUG]
    assert "RuntimeError: boom" in caplog.text
    assert "Traceback" in caplog.text


def test_the_idea_is_not_in_the_log_at_the_servers_default_level(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The MCP server logs at INFO into a file its host keeps: the length is enough there."""
    caplog.set_level(logging.INFO, logger=PACKAGE_LOGGER)
    _frame()
    assert [record.getMessage() for record in caplog.records] == [
        "Framed 43-char idea -> rotate-signing-key-tenant-acme (1 candidates)"
    ]


def test_at_debug_level_the_idea_is_logged_on_one_line(caplog: pytest.LogCaptureFixture) -> None:
    """Its line break is escaped, so a multi-line prompt cannot pass for separate records."""
    caplog.set_level(logging.DEBUG, logger=PACKAGE_LOGGER)
    _frame()
    assert "Idea framed: 'rotate the signing key\\nfor tenant acme-corp'" in [
        record.getMessage() for record in caplog.records
    ]
