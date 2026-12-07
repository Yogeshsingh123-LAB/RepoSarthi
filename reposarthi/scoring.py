"""Deterministic weighted scoring of audit findings (pure, no I/O)."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from reposarthi.models import Finding

__all__ = [
    "CATEGORY_WEIGHTS",
    "DEDUCTION_FRACTIONS",
    "ScoreResult",
    "grade_for",
    "score",
]

#: How many of the 100 available points each category is worth.
CATEGORY_WEIGHTS: dict[str, int] = {
    "Tests": 25,
    "Security": 25,
    "Docs": 15,
    "CICD": 15,
    "Hygiene": 10,
    "Dependencies": 10,
}

#: Fraction of a category's weight removed by one finding of each severity.
DEDUCTION_FRACTIONS: dict[str, float] = {
    "critical": 0.40,
    "major": 0.20,
    "minor": 0.08,
    "info": 0.00,
}

Grade = Literal["A", "B", "C", "D", "F"]


@dataclass(frozen=True, slots=True)
class ScoreResult:
    """Per-category points, the rounded total, and the letter grade."""

    category_scores: dict[str, float]
    total: int
    grade: Grade


def grade_for(total: int) -> Grade:
    """Map a 0-100 total onto its letter grade."""
    if total >= 85:
        return "A"
    if total >= 70:
        return "B"
    if total >= 55:
        return "C"
    if total >= 40:
        return "D"
    return "F"


def score(findings: Iterable[Finding]) -> ScoreResult:
    """Deduct points for every finding and return the weighted result.

    Categories missing from :data:`CATEGORY_WEIGHTS` (for example internal
    diagnostics) are ignored here; reporting still lists them.
    """
    deductions: dict[str, float] = {category: 0.0 for category in CATEGORY_WEIGHTS}
    for finding in findings:
        weight = CATEGORY_WEIGHTS.get(finding.category)
        if weight is None:
            continue
        fraction = DEDUCTION_FRACTIONS.get(finding.severity, 0.0)
        deductions[finding.category] += weight * fraction

    category_scores = {
        category: round(max(0.0, weight - deductions[category]), 2)
        for category, weight in CATEGORY_WEIGHTS.items()
    }
    raw_total = sum(category_scores.values())
    total = min(100, max(0, math.floor(raw_total + 0.5)))
    return ScoreResult(
        category_scores=category_scores, total=total, grade=grade_for(total)
    )
