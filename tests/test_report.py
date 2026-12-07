"""Tests for :mod:`reposarthi.report`."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

import reposarthi
from reposarthi.collector import collect
from reposarthi.models import Finding, RepoSnapshot, Severity
from reposarthi.report import (
    STATIC_ONLY_NOTE,
    badge_color,
    render_json,
    render_markdown,
)
from reposarthi.scoring import score


def make_finding(
    category: str,
    check_id: str,
    severity: Severity,
    title: str,
    evidence: str,
    path: str | None,
    suggestion: str,
) -> Finding:
    return Finding(
        category=category,
        check_id=check_id,
        severity=severity,
        title=title,
        evidence=evidence,
        path=path,
        suggestion=suggestion,
    )


def sample_findings() -> list[Finding]:
    return [
        make_finding(
            "Docs", "docs.readme", "critical", "No README",
            "No README file found", "README.md", "Add a README.",
        ),
        make_finding(
            "Docs", "docs.extra", "info", "Docs diagnostic",
            "Extra docs considered", None, "Consider docs.",
        ),
        make_finding(
            "Tests", "tests.missing", "major", "No tests",
            "No tests found", None, "Add tests.",
        ),
        make_finding(
            "Security", "security.env", "critical", "Committed .env",
            ".env present", ".env", "Remove it.",
        ),
        make_finding(
            "Hygiene", "hygiene.minor", "minor", "Minor thing",
            "Small issue", None, "Fix it.",
        ),
        make_finding(
            "Internal", "internal.debug", "info", "Diagnostic",
            "Some info", None, "Ignore.",
        ),
    ]


@pytest.fixture
def snapshot(clean_project: Path) -> RepoSnapshot:
    return collect(str(clean_project))


def test_title_names_the_repository(snapshot: RepoSnapshot) -> None:
    markdown = render_markdown(snapshot, [], score([]))
    assert markdown.startswith("# RepoSarthi Report - demo\n")


def test_score_line_and_badge(snapshot: RepoSnapshot) -> None:
    markdown = render_markdown(snapshot, [], score([]))
    assert "**Score: 100/100 (Grade A)**" in markdown
    assert (
        "![score](https://img.shields.io/badge/reposarthi-100%2F100-brightgreen)"
        in markdown
    )


def test_category_table_lists_every_category(snapshot: RepoSnapshot) -> None:
    findings = sample_findings()
    markdown = render_markdown(snapshot, findings, score(findings))

    assert "| Category | Score | Max |" in markdown
    assert "| --- | --- | --- |" in markdown
    assert "| Tests | 20 | 25 |" in markdown
    assert "| Docs | 9 | 15 |" in markdown
    assert "| Hygiene | 9.2 | 10 |" in markdown
    assert "| Dependencies | 10 | 10 |" in markdown


def test_finding_line_format_is_stable(snapshot: RepoSnapshot) -> None:
    findings = sample_findings()
    markdown = render_markdown(snapshot, findings, score(findings))
    assert (
        "- **[critical] No README** - No README file found (README.md)"
        " -> Suggestion: Add a README."
    ) in markdown


def test_finding_line_omits_missing_path(snapshot: RepoSnapshot) -> None:
    findings = [make_finding("Docs", "docs.x", "minor", "Short", "Evidence", None, "Do it.")]
    markdown = render_markdown(snapshot, findings, score(findings))
    assert "- **[minor] Short** - Evidence -> Suggestion: Do it." in markdown


def test_categories_are_grouped_in_weight_order(snapshot: RepoSnapshot) -> None:
    findings = sample_findings()
    markdown = render_markdown(snapshot, findings, score(findings))

    tests_at = markdown.index("### Tests")
    security_at = markdown.index("### Security")
    docs_at = markdown.index("### Docs")
    hygiene_at = markdown.index("### Hygiene")
    internal_at = markdown.index("### Internal")

    assert tests_at < security_at < docs_at < hygiene_at < internal_at


def test_findings_sort_by_severity_inside_a_category(snapshot: RepoSnapshot) -> None:
    findings = sample_findings()
    markdown = render_markdown(snapshot, findings, score(findings))
    docs_section = markdown.split("### Docs", 1)[1].split("###", 1)[0]

    assert docs_section.index("[critical]") < docs_section.index("[info]")


def test_unknown_categories_are_still_reported(snapshot: RepoSnapshot) -> None:
    findings = [make_finding("Internal", "internal.x", "info", "Note", "E", None, "S")]
    markdown = render_markdown(snapshot, findings, score(findings))
    assert "### Internal" in markdown
    assert "[info] Note" in markdown


def test_top_fixes_lists_at_most_five_numbered_actions(snapshot: RepoSnapshot) -> None:
    findings = sample_findings()
    markdown = render_markdown(snapshot, findings, score(findings))
    top_section = markdown.split("## Top fixes", 1)[1]

    # Ties are broken by category weight (Security 25 before Docs 15).
    assert "1. **Committed .env** - Remove it." in top_section
    assert "2. **No README** - Add a README." in top_section
    assert "5. " in top_section
    assert "6. " not in top_section
    assert "Diagnostic" not in top_section


def test_empty_findings_render_placeholders(snapshot: RepoSnapshot) -> None:
    markdown = render_markdown(snapshot, [], score([]))
    assert "_No findings._" in markdown
    assert "_No fixes required._" in markdown
    assert "### " not in markdown


def test_static_only_note_present_without_llm_findings(snapshot: RepoSnapshot) -> None:
    findings = sample_findings()
    markdown = render_markdown(snapshot, findings, score(findings))
    assert markdown.rstrip().endswith(STATIC_ONLY_NOTE)
    assert "Static-only mode" in markdown


def test_static_only_note_absent_with_llm_findings(snapshot: RepoSnapshot) -> None:
    findings = sample_findings() + [
        make_finding("Architecture", "llm-architecture-x", "minor", "LLM note", "E", None, "S")
    ]
    markdown = render_markdown(snapshot, findings, score(findings))
    assert STATIC_ONLY_NOTE not in markdown
    assert "### Architecture" in markdown
    payload = json.loads(render_json(snapshot, findings, score(findings)))
    assert payload["static_only"] is False


@pytest.mark.parametrize(
    ("total", "color"),
    [
        (100, "brightgreen"),
        (85, "brightgreen"),
        (84, "green"),
        (70, "green"),
        (69, "yellow"),
        (55, "yellow"),
        (54, "orange"),
        (40, "orange"),
        (39, "red"),
        (0, "red"),
    ],
)
def test_badge_color_boundaries(total: int, color: str) -> None:
    assert badge_color(total) == color


def test_json_parses_and_contains_expected_sections(snapshot: RepoSnapshot) -> None:
    findings = sample_findings()
    payload = json.loads(
        render_json(
            snapshot,
            findings,
            score(findings),
            generated_at=datetime(2024, 5, 1, 12, 30, tzinfo=timezone.utc),
        )
    )

    assert payload["tool"] == {"name": "RepoSarthi", "version": reposarthi.__version__}
    assert payload["timestamp"] == "2024-05-01T12:30:00Z"
    assert payload["static_only"] is True

    repository = payload["repository"]
    assert repository["name"] == "demo"
    assert repository["total_files"] == 8
    assert repository["languages"] == {"Python": 3}
    assert repository["manifests"] == {}
    assert repository["has_readme"] is True
    assert repository["test_file_count"] == 1
    assert repository["source_file_count"] == 2
    assert repository["git"] == {
        "commits": None,
        "contributors": None,
        "last_commit_date": None,
    }

    assert payload["score"]["total"] == 78
    assert payload["score"]["grade"] == "B"
    assert [entry["name"] for entry in payload["score"]["categories"]] == [
        "Tests",
        "Security",
        "Docs",
        "CICD",
        "Hygiene",
        "Dependencies",
    ]
    assert payload["score"]["categories"][0] == {"name": "Tests", "score": 20.0, "max": 25}


def test_json_serializes_findings_as_objects(snapshot: RepoSnapshot) -> None:
    findings = sample_findings()
    payload = json.loads(render_json(snapshot, findings, score(findings)))

    assert len(payload["findings"]) == len(findings)
    assert payload["findings"][0] == {
        "category": "Docs",
        "check_id": "docs.readme",
        "severity": "critical",
        "title": "No README",
        "evidence": "No README file found",
        "path": "README.md",
        "suggestion": "Add a README.",
    }
    assert payload["findings"][1]["path"] is None


def test_json_serializes_manifests_as_strings(
    snapshot: RepoSnapshot, clean_project: Path
) -> None:
    (clean_project / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    refreshed = collect(str(clean_project))

    payload = json.loads(render_json(refreshed, [], score([])))

    assert payload["repository"]["manifests"] == {"pyproject.toml": "pyproject.toml"}


def test_json_timestamp_is_utc_and_naive_input_is_treated_as_utc(
    snapshot: RepoSnapshot,
) -> None:
    payload = json.loads(
        render_json(snapshot, [], score([]), generated_at=datetime(2024, 1, 1))
    )
    assert payload["timestamp"] == "2024-01-01T00:00:00Z"


def test_json_is_deterministic_for_a_fixed_timestamp(snapshot: RepoSnapshot) -> None:
    findings = sample_findings()
    moment = datetime(2024, 3, 4, 5, 6, 7, tzinfo=timezone.utc)
    first = render_json(snapshot, findings, score(findings), generated_at=moment)
    second = render_json(snapshot, findings, score(findings), generated_at=moment)
    assert first == second
