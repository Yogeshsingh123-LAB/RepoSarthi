"""Tests for :mod:`reposarthi.gitinfo`."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from reposarthi.gitinfo import (
    CLONE_DEPTH,
    GitError,
    clone,
    git_stats,
    is_remote_source,
    repository_name,
)

CommitFile = Callable[..., None]

EMPTY_STATS = {"commits": None, "contributors": None, "last_commit_date": None}


@pytest.mark.parametrize(
    "source",
    [
        "https://github.com/owner/repo",
        "http://example.com/repo.git",
        "git@github.com:owner/repo.git",
        "ssh://git@example.com/owner/repo",
        "git://example.com/owner/repo",
        "file:///tmp/repo",
        "  https://example.com/x  ",
    ],
)
def test_is_remote_source_true_for_urls(source: str) -> None:
    assert is_remote_source(source) is True


@pytest.mark.parametrize(
    "source",
    ["", "   ", ".", "./local", "C:\\repos\\demo", "github.com/owner/repo"],
)
def test_is_remote_source_false_for_paths(source: str) -> None:
    assert is_remote_source(source) is False


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://github.com/owner/repo", "repo"),
        ("https://github.com/owner/repo.git", "repo"),
        ("git@github.com:owner/my-repo.git", "my-repo"),
        ("ssh://git@example.com/owner/repo", "repo"),
        ("file:///tmp/some.repo", "some.repo"),
        ("file:///tmp/repo/", "repo"),
        ("https://example.com/owner/a b", "a_b"),
        ("https://example.com/owner/...", "repo"),
    ],
)
def test_repository_name_is_filesystem_safe(url: str, expected: str) -> None:
    assert repository_name(url) == expected


def test_git_stats_are_none_without_a_repository(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text("print(1)\n", encoding="utf-8")
    assert git_stats(tmp_path) == EMPTY_STATS


def test_git_stats_are_none_for_empty_repository(git_repo: Path) -> None:
    assert git_stats(git_repo) == EMPTY_STATS


def test_git_stats_read_commits_and_contributors(
    git_repo: Path, commit: CommitFile
) -> None:
    commit("a.py", author="Alice", email="alice@example.com")
    commit("b.py", author="Bob", email="bob@example.com")

    stats = git_stats(git_repo)

    assert stats["commits"] == 2
    assert stats["contributors"] == 2
    last = stats["last_commit_date"]
    assert isinstance(last, str) and "T" in last


def test_git_stats_only_count_remote_root_not_enclosing_repository(
    git_repo: Path, commit: CommitFile
) -> None:
    commit("a.py")
    sub = git_repo / "pkg"
    sub.mkdir()
    (sub / "b.py").write_text("x\n", encoding="utf-8")

    assert git_stats(sub) == EMPTY_STATS
    assert git_stats(git_repo)["commits"] == 1


def test_git_stats_degrade_when_git_is_unavailable(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", "")
    assert git_stats(git_repo) == EMPTY_STATS


def test_clone_writes_only_into_destination(
    git_repo: Path, commit: CommitFile, tmp_path: Path
) -> None:
    commit("main.py", content="print('hi')\n")
    destination = tmp_path / "clone"
    destination.mkdir()

    clone(git_repo.as_uri(), destination)

    assert (destination / "main.py").is_file()
    assert (destination / ".git").is_dir()
    assert CLONE_DEPTH == 50


def test_clone_failure_raises_git_error(tmp_path: Path) -> None:
    destination = tmp_path / "clone"
    destination.mkdir()
    with pytest.raises(GitError, match="git clone failed"):
        clone((tmp_path / "missing-origin").as_uri(), destination)
