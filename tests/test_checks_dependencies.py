"""Tests for the dependency and secret checks in :mod:`reposarthi.checks`."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from reposarthi.models import Finding

AuditProject = Callable[[Path], list[Finding]]

PINNED_REQUIREMENTS = """\
# pinned dependencies
requests==2.31.0
flask>=3.0
click<=8.1
rich~=13.7

# tooling
-r requirements-dev.txt
-e .
"""

UNPINNED_REQUIREMENTS = """\
requests
flask
click
rich
urllib3
numpy
pandas
"""


def write(path: Path, name: str, text: str = "x\n") -> Path:
    target = path / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


def select(findings: list[Finding], check_id: str) -> list[Finding]:
    return [finding for finding in findings if finding.check_id == check_id]


def test_pinned_requirements_do_not_trigger(
    audit: AuditProject, clean_project: Path
) -> None:
    write(clean_project, "requirements.txt", PINNED_REQUIREMENTS)
    assert select(audit(clean_project), "deps-unpinned") == []


def test_missing_requirements_file_does_not_trigger(
    audit: AuditProject, clean_project: Path
) -> None:
    assert select(audit(clean_project), "deps-unpinned") == []


def test_unpinned_requirements_trigger_with_count_and_samples(
    audit: AuditProject, clean_project: Path
) -> None:
    write(clean_project, "requirements.txt", UNPINNED_REQUIREMENTS)

    findings = select(audit(clean_project), "deps-unpinned")

    assert len(findings) == 1
    assert findings[0].severity == "major"
    assert findings[0].category == "Dependencies"
    assert findings[0].path == "requirements.txt"
    assert "7 requirement(s)" in findings[0].evidence
    for line in ("requests", "flask", "click", "rich", "urllib3"):
        assert line in findings[0].evidence
    assert "numpy" not in findings[0].evidence
    assert "pandas" not in findings[0].evidence
    assert findings[0].suggestion


def test_nested_requirements_file_is_detected(
    audit: AuditProject, clean_project: Path
) -> None:
    write(clean_project, "services/api/requirements.txt", UNPINNED_REQUIREMENTS)
    findings = select(audit(clean_project), "deps-unpinned")
    assert len(findings) == 1
    assert findings[0].path == "services/api/requirements.txt"


SECRET_VALUE = "s3cr3t" + "-value-1234"
AWS_KEY = "AKIA" + "IOSFODNN7EXAMPLE"


def test_secret_pattern_reports_file_without_value(
    audit: AuditProject, clean_project: Path
) -> None:
    secret = SECRET_VALUE
    write(clean_project, "config.py", 'api_key = "' + secret + '"\n')

    findings = select(audit(clean_project), "secret-pattern")

    assert len(findings) == 1
    finding = findings[0]
    assert finding.severity == "critical"
    assert finding.category == "Security"
    assert finding.path == "config.py"
    assert "hardcoded credential" in finding.evidence
    assert "config.py" in finding.evidence
    assert secret not in finding.evidence
    assert secret not in finding.title
    assert secret not in finding.suggestion


def test_secret_pattern_reports_one_finding_per_file(
    audit: AuditProject, clean_project: Path
) -> None:
    write(clean_project, "a/one.py", 'password = "' + SECRET_VALUE + '"\n')
    write(clean_project, "b/two.py", AWS_KEY + "\n")
    write(clean_project, "c/three.py", "print('clean')\n")

    findings = select(audit(clean_project), "secret-pattern")

    assert [finding.path for finding in findings] == ["a/one.py", "b/two.py"]


def test_secret_pattern_ignores_short_values(
    audit: AuditProject, clean_project: Path
) -> None:
    write(clean_project, "config.py", 'password = "' + "short" + '"\n')
    assert select(audit(clean_project), "secret-pattern") == []
