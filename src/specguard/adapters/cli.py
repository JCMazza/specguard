"""Thin Typer CLI: parse arguments, call services, hand models to formatters."""

import functools
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from specguard.adapters import formatters
from specguard.adapters.logging_setup import configure_logging
from specguard.adapters.wiring import Services, build_services
from specguard.domain.exceptions import SpecGuardError
from specguard.domain.models import Mode

EXIT_FAILED = 1
EXIT_ERROR = 2

app = typer.Typer(
    name="specguard",
    help="Spec-Driven Development referee: atomic specs and anti-slop verification gates.",
    no_args_is_help=True,
    add_completion=False,
)


@dataclass(frozen=True)
class CliOptions:
    root: Path = Path()


def _services(ctx: typer.Context) -> Services:
    return build_services(ctx.ensure_object(CliOptions).root)


def _guarded[**P](command: Callable[P, None]) -> Callable[P, None]:
    @functools.wraps(command)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> None:
        try:
            command(*args, **kwargs)
        except SpecGuardError as exc:
            formatters.render_error(Console(stderr=True), exc)
            raise typer.Exit(EXIT_ERROR) from exc

    return wrapper


RootOpt = Annotated[
    Path, typer.Option("--root", "-C", help="Project root.", exists=True, file_okay=False)
]
VerboseOpt = Annotated[bool, typer.Option("--verbose", "-v", help="Debug logging to stderr.")]


@app.callback()
def main(ctx: typer.Context, root: RootOpt = Path(), verbose: VerboseOpt = False) -> None:
    """Referee coding agents against atomic spec contracts."""
    configure_logging(logging.DEBUG if verbose else logging.WARNING, rich=True)
    ctx.obj = CliOptions(root=root)


@app.command()
@_guarded
def init(
    ctx: typer.Context,
    spec_id: Annotated[str, typer.Argument(help="Slug id, e.g. login-rate-limit.")],
    touch: Annotated[list[str], typer.Option("--touch", "-t", help="File the change must modify.")],
    title: Annotated[str | None, typer.Option(help="Human title (defaults to the id).")] = None,
    check_cmd: Annotated[str, typer.Option(help="Invariant command.")] = "pytest -q",
) -> None:
    """Create an atomic spec (<= 50 lines) and make it the active contract."""
    loaded = _services(ctx).spec.init_spec(spec_id, title or spec_id, touch, check_cmd)
    formatters.render_spec(Console(), loaded)


@app.command()
@_guarded
def use(ctx: typer.Context, spec_path: Annotated[str, typer.Argument()]) -> None:
    """Activate an existing .spec.yaml / .spec.toml file."""
    formatters.render_spec(Console(), _services(ctx).spec.activate(spec_path))


@app.command()
@_guarded
def show(ctx: typer.Context) -> None:
    """Show the active spec contract."""
    formatters.render_spec(Console(), _services(ctx).spec.active_spec())


@app.command()
@_guarded
def check(
    ctx: typer.Context,
    mode: Annotated[Mode, typer.Option("--mode", "-m")] = Mode.IMPLEMENTATION,
    as_json: Annotated[bool, typer.Option("--json", help="Emit the report as JSON.")] = False,
) -> None:
    """Run every verification gate. Exit 1 on failure, 2 on usage errors."""
    report = _services(ctx).verifier.verify(mode)
    formatters.render_report(Console(), report, as_json=as_json)
    if not report.passed:
        raise typer.Exit(EXIT_FAILED)


@app.command()
@_guarded
def assumptions(
    ctx: typer.Context,
    add: Annotated[str | None, typer.Option("--add", "-a", help="Log a new assumption.")] = None,
) -> None:
    """List assumptions for the active spec, or log one with --add."""
    service = _services(ctx).spec
    if add is not None:
        service.log_assumption(add)
    formatters.render_assumptions(Console(), service.active_assumptions())
