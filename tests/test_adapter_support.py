"""Formatters, logging setup and wiring: edge cases not reached via the CLI."""

import logging
from datetime import UTC, datetime
from pathlib import Path

import pytest
from rich.console import Console
from rich.logging import RichHandler

from specguard.adapters.formatters import render_assumptions, render_error, render_report
from specguard.adapters.logging_setup import PACKAGE_LOGGER, configure_logging, level_from_name
from specguard.adapters.wiring import ROOT_ENV, build_services, project_root
from specguard.domain.models import Assumption, Mode, RuleResult, RuleStatus, VerificationReport


def _capture() -> Console:
    return Console(record=True, width=200)


def test_report_renders_every_status_and_escapes_markup() -> None:
    results = tuple(
        RuleResult(rule_id=s.value, status=s, message=f"[bold]{s}[/]", findings=("[red]x[/red]",))
        for s in RuleStatus
    )
    console = _capture()
    render_report(
        console,
        VerificationReport(spec_id="d", mode=Mode.AUTHORING, results=results),
        as_json=False,
    )
    text = console.export_text()
    assert all(label in text for label in ("PASS", "WARN", "FAIL", "VERDICT: FAIL"))
    assert "[bold]pass[/]" in text
    assert "- [red]x[/red]" in text


def test_assumptions_table_and_error_line() -> None:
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
    assert level_from_name(name) == level


@pytest.mark.parametrize("rich", [True, False])
def test_configure_logging_is_idempotent(rich: bool) -> None:
    configure_logging(logging.INFO, rich=rich)
    configure_logging(logging.ERROR, rich=rich)
    logger = logging.getLogger(PACKAGE_LOGGER)
    assert len(logger.handlers) == 1
    assert isinstance(logger.handlers[0], RichHandler) is rich
    assert logger.level == logging.ERROR


def test_project_root_prefers_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv(ROOT_ENV, str(tmp_path))
    assert project_root() == tmp_path
    monkeypatch.setenv(ROOT_ENV, "")
    assert project_root() == Path.cwd()


def test_build_services_wires_all_five_rules(tmp_path: Path) -> None:
    services = build_services(tmp_path, invariant_timeout_s=1)
    rule_ids = [r.rule_id for r in services.verifier._rules]  # pyright: ignore[reportPrivateUsage]
    assert rule_ids == ["line-limit", "touched-files", "anti-slop", "locked-tests", "invariants"]
