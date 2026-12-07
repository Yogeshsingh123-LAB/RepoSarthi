"""Shared pytest fixtures for the RepoDoctor test suite."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from repodoctor.checks import run_all_checks
from repodoctor.collector import collect
from repodoctor.models import Finding

GIT_AVAILABLE = shutil.which("git") is not None

CommitFile = Callable[..., None]
AuditProject = Callable[[Path], list[Finding]]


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


@pytest.fixture
def clean_project(tmp_path: Path) -> Path:
    """A small tree that triggers no check at all."""
    root = tmp_path / "demo"
    (root / "tests").mkdir(parents=True)
    (root / ".github" / "workflows").mkdir(parents=True)
    readme_lines = "\n".join(f"Line {number} of the readme." for number in range(25))
    (root / "README.md").write_text(f"{readme_lines}\n", encoding="utf-8")
    (root / "LICENSE").write_text("MIT License\n", encoding="utf-8")
    (root / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
    (root / "Dockerfile").write_text("FROM python:3.12\n", encoding="utf-8")
    (root / ".github" / "workflows" / "ci.yml").write_text(
        "on: push\n", encoding="utf-8"
    )
    (root / "app.py").write_text("print('hi')\n", encoding="utf-8")
    (root / "lib.py").write_text("VALUE = 1\n", encoding="utf-8")
    (root / "tests" / "test_app.py").write_text(
        "def test_ok() -> None:\n    assert True\n", encoding="utf-8"
    )
    return root


@pytest.fixture
def audit() -> AuditProject:
    """Collect a local tree and run every check against it."""

    def _audit(root: Path) -> list[Finding]:
        return run_all_checks(collect(str(root)))

    return _audit
