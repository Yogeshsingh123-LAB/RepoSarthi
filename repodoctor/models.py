"""Data models shared across RepoDoctor modules."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

__all__ = [
    "LLM_CHECK_PREFIX",
    "SEVERITIES",
    "Finding",
    "GitStats",
    "RepoSnapshot",
    "Severity",
    "empty_git_stats",
    "is_llm_finding",
]

#: Ordered from most to least severe so reports can sort deterministically.
Severity = Literal["critical", "major", "minor", "info"]

SEVERITIES: tuple[Severity, ...] = ("critical", "major", "minor", "info")

#: Every LLM-produced finding has a check id starting with this prefix.
LLM_CHECK_PREFIX = "llm-"

#: ``{"commits": ..., "contributors": ..., "last_commit_date": ...}``.
#: Every value is ``None`` when git data could not be read.
GitStats = dict[str, int | str | None]


def empty_git_stats() -> GitStats:
    """Return git statistics whose every value is unknown (``None``)."""
    return {"commits": None, "contributors": None, "last_commit_date": None}


@dataclass(slots=True)
class Finding:
    """A single issue (or observation) produced by a check."""

    category: str
    check_id: str
    severity: Severity
    title: str
    evidence: str
    path: str | None
    suggestion: str

    def __post_init__(self) -> None:
        """Reject severities outside the supported set."""
        if self.severity not in SEVERITIES:
            raise ValueError(
                f"invalid severity {self.severity!r}; expected one of {SEVERITIES}"
            )


def is_llm_finding(finding: Finding) -> bool:
    """Return ``True`` for findings produced by an LLM reviewer."""
    return finding.check_id.startswith(LLM_CHECK_PREFIX)


@dataclass(slots=True)
class RepoSnapshot:
    """Immutable-by-convention facts collected about one repository."""

    root: Path
    total_files: int
    languages: dict[str, int]
    manifests: dict[str, Path]
    has_readme: bool
    has_license: bool
    has_ci: bool
    has_docker: bool
    has_gitignore: bool
    test_files: list[Path]
    source_files: list[Path]
    all_files: list[Path]
    git_stats: GitStats
    #: Temporary clone directory that the owner may remove; ``None`` for local
    #: audits, because local projects are read in place and never written to.
    temp_dir: Path | None = None
