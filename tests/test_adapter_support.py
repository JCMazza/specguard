"""Formatters, logging setup and wiring: edge cases not reached via the CLI."""

import logging
from datetime import UTC, datetime
from pathlib import Path

import pytest
from rich.console import Console
from rich.logging import RichHandler

from specguard.adapters.formatters import render_assumptions, render_error, render_report
from specguard.adapters.logging_setup import PACKAGE_LOGGER, configure_logging, level_from_name
from specguard.adapters.wiring import ROOT_ENV, build_services, project_root, state_dir
from specguard.domain.models import Assumption, Mode
from specguard.domain.report import VerificationReport
from specguard.domain.results import RuleResult, RuleStatus
from tests.builders import TOML_BASE


def _capture() -> Console:
    """Return a wide recording console so output can be asserted as plain text."""
    return Console(record=True, width=200)


def test_report_renders_every_status_and_escapes_markup() -> None:
    """All statuses render, and markup-like text in messages/findings stays literal."""
    results = tuple(
        RuleResult(rule_id=s.value, status=s, message=f"[bold]{s}[/]", findings=("[red]x[/red]",))
        for s in RuleStatus
    )
    console = _capture()
    report = VerificationReport(spec_id="d", mode=Mode.AUTHORING, results=results)
    render_report(console, report, as_json=False)
    text = console.export_text()
    assert all(label in text for label in ("PASS", "WARN", "FAIL", "VERDICT: FAIL"))
    assert "[bold]pass[/]" in text
    assert "- [red]x[/red]" in text


def test_assumptions_table_and_error_line() -> None:
    """Timestamps render to the second; assumption and error text stay literal."""
    console = _capture()
    stamp = datetime(2026, 1, 2, 3, 4, 5, 999, tzinfo=UTC)
    render_assumptions(console, [Assumption(spec_id="d", text="[x] literal", logged_at=stamp)])
    render_error(console, ValueError("[oops]"))
    text = console.export_text()
    assert "2026-01-02T03:04:05+00:00" in text
    assert "[x] literal" in text
    assert "error: [oops]" in text


@pytest.mark.parametrize(
    ("name", "level"),
    [
        ("debug", logging.DEBUG),
        (" WARNING ", logging.WARNING),
        ("bogus", logging.INFO),
        (None, logging.INFO),
    ],
)
def test_level_from_name(name: str | None, level: int) -> None:
    """Level names are case- and space-insensitive; unknown or missing fall back to INFO."""
    assert level_from_name(name) == level


@pytest.mark.parametrize("rich", [True, False])
def test_configure_logging_is_idempotent(rich: bool) -> None:
    """Reconfiguring replaces the handler instead of stacking duplicates."""
    configure_logging(logging.INFO, rich=rich)
    configure_logging(logging.ERROR, rich=rich)
    logger = logging.getLogger(PACKAGE_LOGGER)
    assert len(logger.handlers) == 1
    assert isinstance(logger.handlers[0], RichHandler) is rich
    assert logger.level == logging.ERROR


def test_project_root_prefers_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """$SPECGUARD_ROOT wins when set; an empty value falls back to the working directory."""
    monkeypatch.setenv(ROOT_ENV, str(tmp_path))
    assert project_root() == tmp_path
    monkeypatch.setenv(ROOT_ENV, "")
    assert project_root() == Path.cwd()


def test_state_dir_prefers_env(user_state_dir: Path) -> None:
    """$SPECGUARD_STATE_DIR names the per-user state directory outright."""
    assert state_dir() == user_state_dir


def test_services_share_one_record_however_the_root_is_spelled(
    tmp_path: Path, user_state_dir: Path
) -> None:
    """The record is keyed by the resolved root, so an indirect path finds the same state."""
    spec = 'id = "x"\ntitle = "T"\nintent = "I"\ntouches = ["a"]\n' + TOML_BASE
    (tmp_path / "x.spec.toml").write_text(spec, encoding="utf-8")
    direct = build_services(tmp_path)
    direct.approval.approve(
        direct.approval.review(direct.spec.activate("x.spec.toml", keep_approval=True))
    )
    indirect = build_services(tmp_path / "sub" / "..")
    assert indirect.approval.review(indirect.spec.active_spec()).approved
    assert len(list((user_state_dir / "projects").iterdir())) == 1


def test_build_services_wires_all_rules_in_report_order(tmp_path: Path) -> None:
    """The composition root installs every gate; the commands run first and are reported last."""
    services = build_services(tmp_path, invariant_timeout_s=1)
    gates = services.verifier._gates  # pyright: ignore[reportPrivateUsage]
    assert [gate.rule_id for gate in (*gates.judges, gates.commands)] == [
        "line-limit",
        "spec-integrity",
        "touched-files",
        "diff-budget",
        "tests-added",
        "anti-slop",
        "locked-tests",
        "invariants",
    ]
