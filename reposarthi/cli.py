"""Command-line interface for RepoSarthi."""

from __future__ import annotations

import sys
from enum import StrEnum
from pathlib import Path
from typing import Annotated, NoReturn

import typer
from rich.console import Console
from rich.markup import escape

from reposarthi import __version__, llm
from reposarthi.agents import run_agents, synthesise
from reposarthi.checks import run_all_checks
from reposarthi.collector import CollectionError, collect_scoped
from reposarthi.excludes import normalize_patterns
from reposarthi.models import Finding, RepoSnapshot
from reposarthi.report import render_json, render_markdown
from reposarthi.scoring import ScoreResult, score

__all__ = ["GRADE_ORDER", "OutputFormat", "app", "main"]

#: Best to worst; a grade is "below" another when it sits later in this string.
GRADE_ORDER = "ABCDF"

EXIT_GATE_FAILED = 1
EXIT_USAGE_OR_INPUT = 2

app = typer.Typer(
    name="reposarthi",
    help="Audit a GitHub repository or local project for production readiness.",
    no_args_is_help=True,
)


class OutputFormat(StrEnum):
    """Supported report formats."""

    md = "md"
    json = "json"


def _show_version(value: bool) -> None:
    """Print the version and exit when ``--version`` is given."""
    if value:
        typer.echo(f"reposarthi {__version__}")
        raise typer.Exit()


@app.callback()
def _root(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_show_version,
            is_eager=True,
            help="Show the version and exit.",
        ),
    ] = False,
) -> None:
    """RepoSarthi command group."""


def _validate_grade(value: str | None) -> str | None:
    """Normalise ``--min-grade`` to an upper-case letter A-F."""
    if value is None:
        return None
    grade = value.strip().upper()
    if len(grade) != 1 or grade not in GRADE_ORDER:
        raise typer.BadParameter("must be one of A, B, C, D, F")
    return grade


@app.command()
def audit(
    source: Annotated[
        str, typer.Argument(help="GitHub repository URL or local project folder.")
    ],
    output_format: Annotated[
        OutputFormat,
        typer.Option("--format", case_sensitive=False, help="Report format: md or json."),
    ] = OutputFormat.md,
    out: Annotated[
        Path | None,
        typer.Option("--out", help="Write the report to this file instead of stdout."),
    ] = None,
    no_llm: Annotated[
        bool, typer.Option("--no-llm", help="Force static-only mode (no LLM calls).")
    ] = False,
    min_grade: Annotated[
        str | None,
        typer.Option(
            "--min-grade",
            callback=_validate_grade,
            help="Exit with code 1 when the grade is below this letter (A-F).",
        ),
    ] = None,
    exclude: Annotated[
        list[str] | None,
        typer.Option(
            "--exclude",
            "-x",
            help="Leave a path or glob out of the audit (repeatable), e.g. -x examples.",
        ),
    ] = None,
) -> None:
    """Audit SOURCE and print a scored production-readiness report."""
    console = Console(stderr=True)
    try:
        with collect_scoped(source, exclude or ()) as snapshot:
            static = run_all_checks(snapshot)
            extra, mode = _llm_stage(snapshot, no_llm)
            result = score(static)  # static findings only: the score stays deterministic
            findings = synthesise(static, extra)
            report = _render(output_format, snapshot, findings, result)
            _deliver(report, out, snapshot, console)
            name = snapshot.root.name
    except CollectionError as exc:
        _fail(console, str(exc))

    skipped = f" | excluded: {', '.join(normalize_patterns(exclude))}" if exclude else ""
    console.print(
        f"{escape(name)}: {len(static)} static finding(s), {len(extra)} LLM "
        f"finding(s) | score {result.total}/100 (Grade {result.grade}) | {mode}"
        f"{escape(skipped)}",
        soft_wrap=True,
        highlight=False,
    )
    if min_grade is not None and GRADE_ORDER.index(result.grade) > GRADE_ORDER.index(
        min_grade
    ):
        console.print(
            f"Gate failed: grade {result.grade} is below the minimum {min_grade}.",
            soft_wrap=True,
            highlight=False,
        )
        raise typer.Exit(EXIT_GATE_FAILED)


def _llm_stage(snapshot: RepoSnapshot, no_llm: bool) -> tuple[list[Finding], str]:
    """Run the optional LLM reviewers and describe the mode for the summary."""
    if no_llm:
        return [], "static-only (--no-llm)"
    if not llm.is_configured():
        return [], "static-only (REPOSARTHI_API_KEY not set)"
    found = run_agents(snapshot)
    return found, "LLM review enabled"


def _render(
    output_format: OutputFormat,
    snapshot: RepoSnapshot,
    findings: list[Finding],
    result: ScoreResult,
) -> str:
    if output_format is OutputFormat.json:
        return render_json(snapshot, findings, result)
    return render_markdown(snapshot, findings, result)


def _deliver(
    report: str, out: Path | None, snapshot: RepoSnapshot, console: Console
) -> None:
    """Print the report to stdout, or write it to ``out`` outside the audited tree."""
    if out is None:
        _write_stdout(report)
        return
    target = out.expanduser().resolve()
    root = snapshot.root.resolve()
    if target == root or root in target.parents:
        _fail(console, f"--out must not be inside the audited project: {target}")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(report)
    except OSError as exc:
        _fail(console, f"could not write report to {target}: {exc.strerror or exc}")


def _write_stdout(text: str) -> None:
    """Echo ``text`` without a trailing newline, surviving narrow encodings."""
    try:
        typer.echo(text, nl=False)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
        typer.echo(text.encode(encoding, errors="replace").decode(encoding), nl=False)


def _fail(console: Console, message: str) -> NoReturn:
    console.print(f"[red]Error:[/red] {escape(message)}", soft_wrap=True, highlight=False)
    raise typer.Exit(EXIT_USAGE_OR_INPUT)


def main() -> None:
    """Console-script entry point."""
    app()


if __name__ == "__main__":
    main()
