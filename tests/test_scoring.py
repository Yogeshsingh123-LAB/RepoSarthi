"""Tests for :mod:`reposarthi.scoring`."""

from __future__ import annotations

import pytest

from reposarthi.models import Finding, Severity
from reposarthi.scoring import (
    CATEGORY_WEIGHTS,
    DEDUCTION_FRACTIONS,
    ScoreResult,
    grade_for,
    score,
)


def finding(category: str, severity: Severity = "critical") -> Finding:
    """Build a finding whose only scoring-relevant fields are set."""
    return Finding(
        category=category,
        check_id=f"{category.lower()}-rule",
        severity=severity,
        title="Example",
        evidence="Example evidence",
        path=None,
        suggestion="Example suggestion",
    )


def test_category_weights_sum_to_one_hundred() -> None:
    assert CATEGORY_WEIGHTS == {
        "Tests": 25,
        "Security": 25,
        "Docs": 15,
        "CICD": 15,
        "Hygiene": 10,
        "Dependencies": 10,
    }
    assert sum(CATEGORY_WEIGHTS.values()) == 100


def test_deduction_fractions_match_the_spec() -> None:
    assert DEDUCTION_FRACTIONS == {
        "critical": 0.40,
        "major": 0.20,
        "minor": 0.08,
        "info": 0.00,
    }


def test_empty_findings_score_one_hundred_and_grade_a() -> None:
    result = score([])

    assert isinstance(result, ScoreResult)
    assert result.category_scores == {
        "Tests": 25.0,
        "Security": 25.0,
        "Docs": 15.0,
        "CICD": 15.0,
        "Hygiene": 10.0,
        "Dependencies": 10.0,
    }
    assert result.total == 100
    assert result.grade == "A"


def test_critical_in_tests_loses_ten_points() -> None:
    result = score([finding("Tests", "critical")])

    assert result.category_scores["Tests"] == 15.0
    assert result.total == 90
    assert result.grade == "A"


@pytest.mark.parametrize(
    ("severity", "expected_tests"),
    [
        ("critical", 15.0),
        ("major", 20.0),
        ("minor", 23.0),
        ("info", 25.0),
    ],
)
def test_deduction_depends_on_severity(
    severity: Severity, expected_tests: float
) -> None:
    result = score([finding("Tests", severity)])
    assert result.category_scores["Tests"] == expected_tests


def test_minor_deduction_is_a_fraction_of_the_category() -> None:
    result = score([finding("Docs", "minor")])

    assert result.category_scores["Docs"] == 13.8
    assert result.total == 99


def test_deductions_stack_within_a_category() -> None:
    result = score([finding("Tests", "critical"), finding("Tests", "major")])

    assert result.category_scores["Tests"] == 10.0
    assert result.total == 85
    assert result.grade == "A"


def test_category_score_never_goes_below_zero() -> None:
    findings = [finding("Tests", "critical") for _ in range(4)]

    result = score(findings)

    assert result.category_scores["Tests"] == 0.0
    assert result.total == 75
    assert result.grade == "B"


def test_many_findings_cannot_drive_total_below_zero() -> None:
    findings = [
        finding(category, "critical")
        for _ in range(20)
        for category in CATEGORY_WEIGHTS
    ]

    result = score(findings)

    assert all(points == 0.0 for points in result.category_scores.values())
    assert result.total == 0
    assert result.grade == "F"


def test_unknown_categories_are_ignored() -> None:
    result = score([finding("Internal", "critical"), finding("Structure", "major")])

    assert result.category_scores == {
        category: float(weight) for category, weight in CATEGORY_WEIGHTS.items()
    }
    assert result.total == 100
    assert result.grade == "A"


def test_info_findings_do_not_change_the_score() -> None:
    baseline = score([finding("Tests", "info"), finding("Docs", "info")])
    assert baseline.total == 100
    assert baseline.grade == "A"


def test_findings_in_several_categories_are_summed() -> None:
    findings = [
        finding("Tests", "critical"),
        finding("Security", "critical"),
        finding("Docs", "critical"),
        finding("CICD", "critical"),
        finding("Hygiene", "critical"),
        finding("Dependencies", "critical"),
    ]

    result = score(findings)

    assert result.category_scores == {
        "Tests": 15.0,
        "Security": 15.0,
        "Docs": 9.0,
        "CICD": 9.0,
        "Hygiene": 6.0,
        "Dependencies": 6.0,
    }
    assert result.total == 60
    assert result.grade == "C"


@pytest.mark.parametrize(
    ("total", "grade"),
    [
        (100, "A"),
        (85, "A"),
        (84, "B"),
        (70, "B"),
        (69, "C"),
        (55, "C"),
        (54, "D"),
        (40, "D"),
        (39, "F"),
        (0, "F"),
    ],
)
def test_grade_boundaries(total: int, grade: str) -> None:
    assert grade_for(total) == grade


def test_total_of_85_is_grade_a_via_findings() -> None:
    result = score([finding("Security", "critical"), finding("Tests", "major")])
    assert result.total == 85
    assert result.grade == "A"


def test_total_of_84_is_grade_b_via_findings() -> None:
    result = score(
        [
            finding("Security", "critical"),
            finding("Tests", "major"),
            finding("Hygiene", "minor"),
        ]
    )
    assert result.total == 84
    assert result.grade == "B"


def test_total_of_70_is_grade_b_via_findings() -> None:
    result = score(
        [
            finding("Tests", "critical"),
            finding("Tests", "major"),
            finding("Security", "critical"),
            finding("Security", "major"),
        ]
    )
    assert result.total == 70
    assert result.grade == "B"


def test_total_of_69_is_grade_c_via_findings() -> None:
    result = score(
        [
            finding("Tests", "critical"),
            finding("Tests", "major"),
            finding("Security", "critical"),
            finding("Security", "major"),
            finding("Hygiene", "minor"),
        ]
    )
    assert result.total == 69
    assert result.grade == "C"


def test_score_is_deterministic_and_total_is_an_int() -> None:
    findings = [finding("Docs", "minor"), finding("Security", "critical")]

    first = score(findings)
    second = score(iter(findings))

    assert first == second
    assert isinstance(first.total, int)
    assert 0 <= first.total <= 100
    assert 0.0 <= first.category_scores["Docs"] <= CATEGORY_WEIGHTS["Docs"]
