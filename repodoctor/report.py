"""Markdown and JSON report rendering (all pure string construction)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import datetime, timezone

from repodoctor import __version__
from repodoctor.models import Finding, RepoSnapshot
from repodoctor.scoring import CATEGORY_WEIGHTS, ScoreResult

__all__ = [
    "STATIC_ONLY_NOTE",
    "badge_color",
    "render_json",
    "render_markdown",
]

#: Findings in this category (or with an ``llm.`` check id) count as LLM-assisted.
LLM_CATEGORY = "LLM"

#: Number of items shown in the "Top fixes" section.
TOP_FIX_LIMIT = 5

STATIC_ONLY_NOTE = (
    "_Static-only mode: no LLM analysis was performed, so this report contains "
    "deterministic static findings only._"
)

_SEVERITY_ORDER: dict[str, int] = {
    "critical": 0,
    "major": 1,
    "minor": 2,
    "info": 3,
}

_CATEGORY_ORDER: dict[str, int] = {
    category: index for index, category in enumerate(CATEGORY_WEIGHTS)
}


def badge_color(total: int) -> str:
    """Return the shields.io colour for a 0-100 score."""
    if total >= 85:
        return "brightgreen"
    if total >= 70:
        return "green"
    if total >= 55:
        return "yellow"
    if total >= 40:
        return "orange"
    return "red"


def render_markdown(
    snapshot: RepoSnapshot, findings: Sequence[Finding], score: ScoreResult
) -> str:
    """Render the human-readable Markdown report."""
    lines: list[str] = [
        f"# RepoDoctor Report - {_repo_name(snapshot)}",
        "",
        f"**Score: {score.total}/100 (Grade {score.grade})**",
        "",
        _badge(score.total),
        "",
        "## Categories",
        "",
        "| Category | Score | Max |",
        "| --- | --- | --- |",
    ]
    for category, maximum in CATEGORY_WEIGHTS.items():
        points = score.category_scores.get(category, 0.0)
        lines.append(f"| {category} | {_number(points)} | {maximum} |")

    lines.extend(["", "## Findings", ""])
    grouped = _group_findings(findings)
    if grouped:
        for category, items in grouped.items():
            lines.extend([f"### {category}", ""])
            lines.extend(_finding_line(item) for item in items)
            lines.append("")
    else:
        lines.extend(["_No findings._", ""])

    lines.extend(["## Top fixes", ""])
    top_fixes = _top_fixes(findings, TOP_FIX_LIMIT)
    if top_fixes:
        lines.extend(
            f"{number}. **{item.title}** - {item.suggestion}"
            for number, item in enumerate(top_fixes, start=1)
        )
    else:
        lines.append("_No fixes required._")

    lines.extend(["", "---", ""])
    if not _has_llm_findings(findings):
        lines.append(STATIC_ONLY_NOTE)
    return "\n".join(lines).rstrip() + "\n"


def render_json(
    snapshot: RepoSnapshot,
    findings: Sequence[Finding],
    score: ScoreResult,
    *,
    generated_at: datetime | None = None,
) -> str:
    """Render the machine-readable report; ``generated_at`` is for tests."""
    timestamp = _utc_timestamp(generated_at)
    payload = {
        "tool": {"name": "RepoDoctor", "version": __version__},
        "timestamp": timestamp,
        "static_only": not _has_llm_findings(findings),
        "repository": {
            "name": _repo_name(snapshot),
            "root": snapshot.root.as_posix(),
            "total_files": snapshot.total_files,
            "languages": dict(sorted(snapshot.languages.items())),
            "manifests": {
                name: path.as_posix()
                for name, path in sorted(snapshot.manifests.items())
            },
            "has_readme": snapshot.has_readme,
            "has_license": snapshot.has_license,
            "has_ci": snapshot.has_ci,
            "has_docker": snapshot.has_docker,
            "has_gitignore": snapshot.has_gitignore,
            "test_file_count": len(snapshot.test_files),
            "source_file_count": len(snapshot.source_files),
            "git": dict(snapshot.git_stats),
        },
        "score": {
            "total": score.total,
            "grade": score.grade,
            "categories": [
                {
                    "name": category,
                    "score": score.category_scores.get(category, 0.0),
                    "max": maximum,
                }
                for category, maximum in CATEGORY_WEIGHTS.items()
            ],
        },
        "findings": [
            {
                "category": item.category,
                "check_id": item.check_id,
                "severity": item.severity,
                "title": item.title,
                "evidence": item.evidence,
                "path": item.path,
                "suggestion": item.suggestion,
            }
            for item in findings
        ],
    }
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _repo_name(snapshot: RepoSnapshot) -> str:
    return snapshot.root.name or "repository"


def _badge(total: int) -> str:
    return (
        f"![score](https://img.shields.io/badge/repodoctor-"
        f"{total}%2F100-{badge_color(total)})"
    )


def _number(value: float) -> str:
    return f"{value:g}"


def _finding_line(item: Finding) -> str:
    location = f" ({item.path})" if item.path else ""
    return (
        f"- **[{item.severity}] {item.title}** - {item.evidence}{location}"
        f" -> Suggestion: {item.suggestion}"
    )


def _sort_key(item: Finding) -> tuple[int, int, str, str, str]:
    return (
        _SEVERITY_ORDER.get(item.severity, len(_SEVERITY_ORDER)),
        _CATEGORY_ORDER.get(item.category, len(_CATEGORY_ORDER)),
        item.check_id,
        item.path or "",
        item.title,
    )


def _group_findings(findings: Sequence[Finding]) -> dict[str, list[Finding]]:
    remaining: dict[str, list[Finding]] = {}
    for item in findings:
        remaining.setdefault(item.category, []).append(item)

    grouped: dict[str, list[Finding]] = {}
    for category in CATEGORY_WEIGHTS:
        if category in remaining:
            grouped[category] = sorted(remaining.pop(category), key=_sort_key)
    for category in sorted(remaining):
        grouped[category] = sorted(remaining[category], key=_sort_key)
    return grouped


def _top_fixes(findings: Sequence[Finding], limit: int) -> list[Finding]:
    return sorted(findings, key=_sort_key)[:limit]


def _has_llm_findings(findings: Sequence[Finding]) -> bool:
    return any(
        item.category.upper() == LLM_CATEGORY or item.check_id.startswith("llm.")
        for item in findings
    )


def _utc_timestamp(value: datetime | None) -> str:
    moment = value or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
