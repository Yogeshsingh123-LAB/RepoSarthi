"""Tests for :mod:`reposarthi.checks` (registry, docs, hygiene, tests, CI)."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from reposarthi.checks import registered_checks
from reposarthi.models import Finding

AuditProject = Callable[[Path], list[Finding]]

EXPECTED_CHECK_IDS = {
    "readme-missing",
    "readme-thin",
    "license-missing",
    "gitignore-missing",
    "committed-db",
    "committed-env",
    "scratch-committed",
    "nested-duplicate",
    "root-clutter",
    "tests-missing",
    "tests-thin",
    "ci-missing",
    "docker-missing",
    "deps-unpinned",
    "secret-pattern",
    "secret-pattern-test",
}


def write(path: Path, name: str, text: str = "x\n") -> Path:
    target = path / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


def ids(findings: list[Finding]) -> set[str]:
    return {finding.check_id for finding in findings}


def _severity(findings: list[Finding], check_id: str) -> str:
    matches = [finding for finding in findings if finding.check_id == check_id]
    assert matches, f"expected {check_id} to fire"
    return matches[0].severity


def test_registry_contains_every_documented_check() -> None:
    registered = {entry.check_id for entry in registered_checks()}
    assert registered == EXPECTED_CHECK_IDS


def test_clean_project_produces_no_findings(audit: AuditProject, clean_project: Path) -> None:
    assert audit(clean_project) == []


def test_clean_project_findings_are_deterministic(
    audit: AuditProject, clean_project: Path
) -> None:
    first = audit(clean_project)
    second = audit(clean_project)
    assert first == second


def test_readme_missing_triggers(audit: AuditProject, clean_project: Path) -> None:
    (clean_project / "README.md").unlink()
    findings = audit(clean_project)
    assert "readme-missing" in ids(findings)
    assert "readme-thin" not in ids(findings)
    assert _severity(findings, "readme-missing") == "critical"


def test_readme_thin_triggers_below_twenty_lines(
    audit: AuditProject, clean_project: Path
) -> None:
    write(clean_project, "README.md", "one\ntwo\nthree\n")
    findings = audit(clean_project)
    assert "readme-thin" in ids(findings)
    assert "readme-missing" not in ids(findings)
    assert _severity(findings, "readme-thin") == "minor"


def test_readme_exactly_twenty_lines_is_not_thin(
    audit: AuditProject, clean_project: Path
) -> None:
    write(clean_project, "README.md", "\n".join(str(n) for n in range(20)) + "\n")
    assert "readme-thin" not in ids(audit(clean_project))


def test_license_missing_triggers(audit: AuditProject, clean_project: Path) -> None:
    (clean_project / "LICENSE").unlink()
    findings = audit(clean_project)
    assert _severity(findings, "license-missing") == "major"


def test_gitignore_missing_triggers(audit: AuditProject, clean_project: Path) -> None:
    (clean_project / ".gitignore").unlink()
    findings = audit(clean_project)
    assert _severity(findings, "gitignore-missing") == "minor"


def test_committed_db_triggers_for_each_database_kind(
    audit: AuditProject, clean_project: Path
) -> None:
    write(clean_project, "data/app.db")
    write(clean_project, "data/session.sqlite")
    write(clean_project, "data/cache.sqlite3")

    findings = [f for f in audit(clean_project) if f.check_id == "committed-db"]

    assert len(findings) == 1
    assert findings[0].severity == "critical"
    assert findings[0].path == "data/app.db"
    assert "3 database file(s)" in findings[0].evidence


def test_committed_db_ignores_non_database_files(
    audit: AuditProject, clean_project: Path
) -> None:
    write(clean_project, "db.py")
    write(clean_project, "notes.db.txt")
    assert "committed-db" not in ids(audit(clean_project))


def test_committed_env_triggers(audit: AuditProject, clean_project: Path) -> None:
    write(clean_project, ".env", "TOKEN=abc\n")
    findings = [f for f in audit(clean_project) if f.check_id == "committed-env"]
    assert len(findings) == 1
    assert findings[0].severity == "critical"
    assert findings[0].path == ".env"


def test_env_example_is_allowed(
    audit: AuditProject, clean_project: Path
) -> None:
    write(clean_project, ".env.example", "TOKEN=changeme\n")
    assert "committed-env" not in ids(audit(clean_project))


def test_scratch_directory_triggers(audit: AuditProject, clean_project: Path) -> None:
    write(clean_project, "tmp/notes.txt")
    findings = [f for f in audit(clean_project) if f.check_id == "scratch-committed"]
    assert len(findings) == 1
    assert findings[0].severity == "minor"
    assert findings[0].path == "tmp"


def test_nested_scratch_directory_is_ignored(
    audit: AuditProject, clean_project: Path
) -> None:
    write(clean_project, "src/tmp/notes.txt")
    assert "scratch-committed" not in ids(audit(clean_project))


def test_nested_duplicate_triggers(audit: AuditProject, clean_project: Path) -> None:
    write(clean_project, "demo/README.md", "# inner copy\n")
    findings = [f for f in audit(clean_project) if f.check_id == "nested-duplicate"]
    assert len(findings) == 1
    assert findings[0].severity == "major"
    assert findings[0].path == "demo"


def test_nested_lookalike_directory_is_ignored(
    audit: AuditProject, clean_project: Path
) -> None:
    write(clean_project, "other/README.md", "# unrelated\n")
    assert "nested-duplicate" not in ids(audit(clean_project))


def test_root_clutter_triggers_above_eight_markdown_files(
    audit: AuditProject, clean_project: Path
) -> None:
    for number in range(8):
        write(clean_project, f"doc{number}.md")
    findings = [f for f in audit(clean_project) if f.check_id == "root-clutter"]
    assert len(findings) == 1
    assert findings[0].severity == "minor"
    assert "9 .md files" in findings[0].evidence


def test_root_clutter_at_limit_does_not_trigger(
    audit: AuditProject, clean_project: Path
) -> None:
    for number in range(7):
        write(clean_project, f"doc{number}.md")
    assert "root-clutter" not in ids(audit(clean_project))


def test_tests_missing_triggers(audit: AuditProject, clean_project: Path) -> None:
    (clean_project / "tests" / "test_app.py").unlink()
    findings = audit(clean_project)
    assert _severity(findings, "tests-missing") == "critical"
    assert "tests-thin" not in ids(findings)


def test_tests_thin_triggers_below_ratio(audit: AuditProject, clean_project: Path) -> None:
    for number in range(20):
        write(clean_project, f"module{number}.py")
    findings = [f for f in audit(clean_project) if f.check_id == "tests-thin"]
    assert len(findings) == 1
    assert findings[0].severity == "major"
    assert "0.05" in findings[0].evidence


def test_tests_ratio_at_threshold_does_not_trigger(
    audit: AuditProject, clean_project: Path
) -> None:
    for number in range(8):
        write(clean_project, f"module{number}.py")
    assert "tests-thin" not in ids(audit(clean_project))


def test_ci_missing_triggers(audit: AuditProject, clean_project: Path) -> None:
    shutil.rmtree(clean_project / ".github")
    findings = audit(clean_project)
    assert _severity(findings, "ci-missing") == "major"


def test_docker_missing_triggers(audit: AuditProject, clean_project: Path) -> None:
    (clean_project / "Dockerfile").unlink()
    findings = audit(clean_project)
    assert _severity(findings, "docker-missing") == "minor"


def test_nested_duplicate_check_catches_a_renamed_copy(
    audit: AuditProject, clean_project: Path
) -> None:
    # CredBridge shape: the inner copy's folder name differs from the repo folder name.
    write(clean_project, "requirements.txt", "requests==2.31.0\n")
    write(clean_project, "main.py")
    write(clean_project, "src/app.py")
    for name in ("README.md", "requirements.txt", "main.py", "src/app.py"):
        write(clean_project, f"credbridge/{name}", "x\n")

    findings = [f for f in audit(clean_project) if f.check_id == "nested-duplicate"]

    assert len(findings) == 1
    assert findings[0].severity == "major"
    assert findings[0].path == "credbridge"
