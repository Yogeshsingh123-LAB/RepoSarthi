"""Command-line interface for RepoDoctor."""

from __future__ import annotations

import typer

app = typer.Typer(
    name="repodoctor",
    help="Audit a GitHub repository or local project for production readiness.",
    no_args_is_help=True,
)


@app.callback()
def _root() -> None:
    """RepoDoctor command group."""


@app.command()
def audit() -> None:
    """Audit a repository (stub)."""
    typer.echo("not implemented yet")


def main() -> None:
    """Console-script entry point."""
    app()


if __name__ == "__main__":
    main()