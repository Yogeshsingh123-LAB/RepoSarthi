"""Tests for :mod:`reposarthi.models`."""

from __future__ import annotations

from pathlib import Path

import pytest

from reposarthi.models import (
    SEVERITIES,
    Finding,
    RepoSnapshot,
    Severity,
    empty_git_stats,
)


def make_snapshot(**overrides: object) -> RepoSnapshot:
    """Build a fully populated snapshot, overriding individual fields."""
    values: dict[str, object] = {
        "root": Path("/repo"),
        "total_files": 2,
        "languages": {"Python": 2},
        "manifests": {"pyproject.toml": Path("pyproject.toml")},
        "has_readme": True,
        "has_license": True,
        "has_ci": False,
        "has_docker": False,
        "has_gitignore": True,
        "test_files": [Path("tests/test_a.py")],
        "source_files": [Path("a.py")],
        "all_files": [Path("a.py"), Path("tests/test_a.py")],
        "git_stats": {"commits": 3, "contributors": 1, "last_commit_date": "2024-01-01T00:00:00+00:00"},
    }
    values.update(overrides)
    return RepoSnapshot(**values)  # type: ignore[arg-type]


def test_severities_are_ordered_most_to_least_severe() -> None:
    assert SEVERITIES == ("critical", "major", "minor", "info")


@pytest.mark.parametrize("severity", SEVERITIES)
def test_finding_accepts_each_supported_severity(severity: Severity) -> None:
    finding = Finding(
        category="docs",
        check_id="docs.readme",
        severity=severity,
        title="Missing README",
        evidence="No README file found",
        path=None,
        suggestion="Add a README",
    )
    assert finding.severity == severity
    assert finding.path is None
    assert finding.suggestion == "Add a README"


def test_finding_rejects_unknown_severity() -> None:
    with pytest.raises(ValueError, match="invalid severity"):
        Finding(
            category="docs",
            check_id="docs.readme",
            severity="blocker",  # type: ignore[arg-type]
            title="t",
            evidence="e",
            path=None,
            suggestion="s",
        )


def test_finding_equality_is_value_based() -> None:
    def build() -> Finding:
        return Finding(
            category="security",
            check_id="security.env",
            severity="critical",
            title="Committed .env",
            evidence=".env present",
            path=".env",
            suggestion="Remove it",
        )

    assert build() == build()
    assert build() != Finding(
        category="security",
        check_id="security.env",
        severity="major",
        title="Committed .env",
        evidence=".env present",
        path=".env",
        suggestion="Remove it",
    )


def test_empty_git_stats_has_null_values() -> None:
    stats = empty_git_stats()
    assert stats == {"commits": None, "contributors": None, "last_commit_date": None}
    assert set(empty_git_stats()) == {"commits", "contributors", "last_commit_date"}


def test_snapshot_temp_dir_defaults_to_none() -> None:
    assert make_snapshot().temp_dir is None


def test_snapshot_keeps_fields_verbatim() -> None:
    snapshot = make_snapshot(temp_dir=Path("/tmp/clone"))
    assert snapshot.root == Path("/repo")
    assert snapshot.total_files == 2
    assert snapshot.languages == {"Python": 2}
    assert snapshot.manifests == {"pyproject.toml": Path("pyproject.toml")}
    assert snapshot.has_ci is False
    assert snapshot.has_license is True
    assert snapshot.test_files == [Path("tests/test_a.py")]
    assert snapshot.source_files == [Path("a.py")]
    assert snapshot.all_files == [Path("a.py"), Path("tests/test_a.py")]
    assert snapshot.git_stats["commits"] == 3
    assert snapshot.temp_dir == Path("/tmp/clone")


def test_snapshot_equality_compares_contents() -> None:
    assert make_snapshot() == make_snapshot()
    assert make_snapshot(has_ci=True) != make_snapshot()
