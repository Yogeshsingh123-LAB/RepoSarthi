"""Smoke tests for the RepoDoctor CLI."""

from __future__ import annotations

from typer.testing import CliRunner

import repodoctor
from repodoctor.cli import app

runner = CliRunner()


def test_version_defined() -> None:
    assert repodoctor.__version__ == "0.1.0"


def test_audit_prints_stub_message() -> None:
    result = runner.invoke(app, ["audit"])
    assert result.exit_code == 0
    assert "not implemented yet" in result.output