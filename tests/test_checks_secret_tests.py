"""Tests for how ``secret-pattern`` treats credential-shaped strings in test files."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from reposarthi.collector import collect
from reposarthi.models import Finding
from reposarthi.scoring import score

AuditProject = Callable[[Path], list[Finding]]

# Assembled at runtime so this repository never commits credential-shaped text itself.
LOOSE = 'password = "' + "fixture-value-123" + '"\n'
AWS_KEY = "AKIA" + "IOSFODNN7EXAMPLE" + "\n"
PRIVATE_KEY = "-----BEGIN " + "RSA PRIVATE KEY-----\n"


def write(root: Path, name: str, text: str) -> None:
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def pick(findings: list[Finding], check_id: str) -> list[Finding]:
    return [item for item in findings if item.check_id == check_id]


def test_loose_credential_in_a_test_file_is_one_minor_finding(
    audit: AuditProject, clean_project: Path
) -> None:
    write(clean_project, "tests/test_login.py", LOOSE)
    write(clean_project, "tests/test_other.py", LOOSE)
    write(clean_project, "tests/test_third.py", LOOSE)

    findings = audit(clean_project)

    assert pick(findings, "secret-pattern") == []
    aggregated = pick(findings, "secret-pattern-test")
    assert len(aggregated) == 1
    assert aggregated[0].severity == "minor"
    assert aggregated[0].category == "Security"
    assert "3 test file(s)" in aggregated[0].evidence
    assert "tests/test_login.py" in aggregated[0].evidence
    assert "fixture-value-123" not in aggregated[0].evidence
    assert aggregated[0].path == "tests/test_login.py"


def test_the_same_string_outside_tests_is_still_critical(
    audit: AuditProject, clean_project: Path
) -> None:
    write(clean_project, "config.py", LOOSE)

    findings = audit(clean_project)

    critical = pick(findings, "secret-pattern")
    assert [item.path for item in critical] == ["config.py"]
    assert critical[0].severity == "critical"
    assert pick(findings, "secret-pattern-test") == []


def test_aws_key_in_a_test_file_stays_critical(
    audit: AuditProject, clean_project: Path
) -> None:
    write(clean_project, "tests/test_keys.py", AWS_KEY)

    findings = audit(clean_project)

    assert [item.path for item in pick(findings, "secret-pattern")] == ["tests/test_keys.py"]
    assert pick(findings, "secret-pattern-test") == []


def test_private_key_in_a_test_file_stays_critical(
    audit: AuditProject, clean_project: Path
) -> None:
    write(clean_project, "tests/test_keys.py", PRIVATE_KEY)
    assert len(pick(audit(clean_project), "secret-pattern")) == 1


def test_test_file_with_loose_and_aws_hits_is_critical_only(
    audit: AuditProject, clean_project: Path
) -> None:
    write(clean_project, "tests/test_mixed.py", LOOSE + AWS_KEY)

    findings = audit(clean_project)

    assert len(pick(findings, "secret-pattern")) == 1
    assert pick(findings, "secret-pattern-test") == []


def test_many_test_hits_cost_one_minor_not_many(
    audit: AuditProject, clean_project: Path
) -> None:
    for number in range(20):
        write(clean_project, f"tests/test_case_{number}.py", LOOSE)

    result = score(audit(clean_project))

    assert result.category_scores["Security"] == 23.0  # one minor: 25 - 8% of 25
    assert "(+15 more)" in pick(audit(clean_project), "secret-pattern-test")[0].evidence


def test_a_clean_test_suite_adds_nothing(audit: AuditProject, clean_project: Path) -> None:
    assert pick(audit(clean_project), "secret-pattern-test") == []


def test_other_test_file_naming_patterns_are_recognised(
    audit: AuditProject, clean_project: Path
) -> None:
    write(clean_project, "web/login.spec.ts", LOOSE)
    write(clean_project, "api/auth_test.go", LOOSE)

    findings = audit(clean_project)

    assert pick(findings, "secret-pattern") == []
    assert "2 test file(s)" in pick(findings, "secret-pattern-test")[0].evidence


def test_classification_matches_the_collectors_test_file_list(clean_project: Path) -> None:
    write(clean_project, "tests/test_a.py", LOOSE)
    write(clean_project, "src/prod.py", LOOSE)

    snapshot = collect(str(clean_project))

    assert Path("tests/test_a.py") in snapshot.test_files
    assert Path("src/prod.py") not in snapshot.test_files
