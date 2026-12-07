"""Tests for :mod:`repodoctor.check_registry`."""

from __future__ import annotations

from pathlib import Path

import pytest

import repodoctor.check_registry as registry
from repodoctor.check_registry import (
    RegisteredCheck,
    check,
    registered_checks,
    run_all_checks,
)
from repodoctor.models import Finding, RepoSnapshot, empty_git_stats


def snapshot_stub() -> RepoSnapshot:
    return RepoSnapshot(
        root=Path("/repo"),
        total_files=0,
        languages={},
        manifests={},
        has_readme=False,
        has_license=False,
        has_ci=False,
        has_docker=False,
        has_gitignore=False,
        test_files=[],
        source_files=[],
        all_files=[],
        git_stats=empty_git_stats(),
    )


@pytest.fixture
def isolated(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run each test against an empty registry."""
    monkeypatch.setattr(registry, "_REGISTRY", [])


@pytest.mark.usefixtures("isolated")
def test_check_binds_identity_to_each_finding() -> None:
    @check("demo-rule", "Hygiene", "major", "Demo title", "Do the thing.")
    def _demo(_snapshot: RepoSnapshot) -> list[tuple[str, str | None]]:
        return [("first evidence", "a.py"), ("second evidence", None)]

    findings = run_all_checks(snapshot_stub())

    assert [(f.evidence, f.path) for f in findings] == [
        ("first evidence", "a.py"),
        ("second evidence", None),
    ]
    for finding in findings:
        assert finding.check_id == "demo-rule"
        assert finding.category == "Hygiene"
        assert finding.severity == "major"
        assert finding.title == "Demo title"
        assert finding.suggestion == "Do the thing."


@pytest.mark.usefixtures("isolated")
def test_check_decorator_returns_body_untouched() -> None:
    def body(_snapshot: RepoSnapshot) -> list[tuple[str, str | None]]:
        return []

    decorated = check("demo-rule", "Docs", "info", "Title", "Advice")(body)

    assert decorated is body


@pytest.mark.usefixtures("isolated")
def test_registered_checks_preserve_declaration_order() -> None:
    @check("second", "Docs", "minor", "Second", "")
    def _second(_snapshot: RepoSnapshot) -> list[tuple[str, str | None]]:
        return []

    @check("first", "Docs", "minor", "First", "")
    def _first(_snapshot: RepoSnapshot) -> list[tuple[str, str | None]]:
        return []

    assert [entry.check_id for entry in registered_checks()] == ["second", "first"]


def test_broken_check_becomes_info_finding() -> None:
    def boom(_snapshot: RepoSnapshot) -> list[Finding]:
        raise RuntimeError("kaboom")

    def healthy(_snapshot: RepoSnapshot) -> list[Finding]:
        return [
            Finding("Docs", "healthy", "minor", "Fine", "ok", None, "none")
        ]

    broken = RegisteredCheck("broken", "Tests", "always fails", boom)
    good = RegisteredCheck("healthy", "Docs", "works", healthy)
    original = registered_checks()

    registry._REGISTRY[:] = [broken, good]
    try:
        findings = run_all_checks(snapshot_stub())
    finally:
        registry._REGISTRY[:] = original

    assert [finding.check_id for finding in findings] == ["broken", "healthy"]
    failure = findings[0]
    assert failure.severity == "info"
    assert failure.category == "Tests"
    assert failure.title == "Check failed to run: broken"
    assert "RuntimeError: kaboom" in failure.evidence
    assert failure.path is None
    assert failure.suggestion


def test_catalogue_registers_every_rule_once() -> None:
    check_ids = [entry.check_id for entry in registered_checks()]
    assert len(check_ids) == len(set(check_ids))
    assert len(check_ids) == 15
