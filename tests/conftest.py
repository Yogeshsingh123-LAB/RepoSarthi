"""Shared pytest fixtures for the RepoDoctor test suite."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

GIT_AVAILABLE = shutil.which("git") is not None

CommitFile = Callable[..., None]


def run_git(cwd: Path, *args: str) -> None:
    """Run a git command in ``cwd`` and fail loudly on error."""
    subprocess.run(
        ["git", "-C", str(cwd), *args],
        check=True,
        capture_output=True,
        text=True,
    )


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    """An initialized git repository with no commits."""
    if not GIT_AVAILABLE:
        pytest.skip("git executable missing")
    repo = tmp_path / "repo"
    repo.mkdir()
    run_git(repo, "init", "-q", "-b", "main")
    run_git(repo, "config", "user.name", "Alice")
    run_git(repo, "config", "user.email", "alice@example.com")
    return repo


@pytest.fixture
def commit(git_repo: Path) -> CommitFile:
    """Commit a new file into ``git_repo`` as a named author."""

    def _commit(
        filename: str,
        content: str = "",
        author: str = "Alice",
        email: str = "alice@example.com",
    ) -> None:
        path = git_repo / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content or f"{filename}\n", encoding="utf-8")
        run_git(git_repo, "add", filename)
        run_git(
            git_repo,
            "-c",
            f"user.name={author}",
            "-c",
            f"user.email={email}",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-q",
            "-m",
            f"add {filename}",
        )

    return _commit
