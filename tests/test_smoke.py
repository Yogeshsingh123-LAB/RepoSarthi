"""Smoke tests for the RepoSarthi CLI."""

from __future__ import annotations

from typer.testing import CliRunner

import reposarthi
from reposarthi.cli import app

runner = CliRunner()


def test_version_defined() -> None:
    assert reposarthi.__version__ == "0.1.0"


def test_version_flag_prints_the_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.output.strip() == "reposarthi 0.1.0"


def test_help_lists_the_audit_command() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "audit" in result.output


def test_audit_requires_a_source() -> None:
    result = runner.invoke(app, ["audit"])
    assert result.exit_code == 2
