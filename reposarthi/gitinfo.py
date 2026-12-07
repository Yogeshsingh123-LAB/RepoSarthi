"""Read-only git helpers: remote detection, shallow cloning, history stats."""

from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Sequence
from pathlib import Path

from reposarthi.models import GitStats, empty_git_stats

__all__ = [
    "CLONE_DEPTH",
    "GitError",
    "clone",
    "git_stats",
    "is_remote_source",
    "repository_name",
]

_REMOTE_PREFIXES: tuple[str, ...] = (
    "http://",
    "https://",
    "git@",
    "ssh://",
    "git://",
    "file://",
)

#: History depth requested when cloning a remote repository.
CLONE_DEPTH = 50
GIT_TIMEOUT_SECONDS = 30
CLONE_TIMEOUT_SECONDS = 300


class GitError(RuntimeError):
    """Raised when git cannot run or a git command fails."""


def is_remote_source(source: str) -> bool:
    """Return ``True`` when ``source`` names a remote git repository."""
    return source.strip().lower().startswith(_REMOTE_PREFIXES)


def repository_name(url: str) -> str:
    """Derive a filesystem-safe repository name from a clone URL."""
    candidate = url.strip().rstrip("/")
    if candidate.endswith(".git"):
        candidate = candidate[:-4]
    candidate = re.split(r"[/:]", candidate)[-1]
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", candidate).strip("._-")
    return safe or "repo"


def clone(url: str, destination: Path) -> None:
    """Shallow-clone ``url`` into the empty directory ``destination``."""
    result = _run_process(
        ["git", "clone", "--depth", str(CLONE_DEPTH), url, str(destination)],
        timeout=CLONE_TIMEOUT_SECONDS,
    )
    if result is None:
        raise GitError(f"failed to run git clone for {url}")
    if result.returncode != 0:
        detail = (result.stderr or "").strip().splitlines()
        reason = detail[-1] if detail else "unknown error"
        raise GitError(f"git clone failed for {url}: {reason}")


def git_stats(root: Path) -> GitStats:
    """Read commit history, degrading every unknown value to ``None``."""
    stats = empty_git_stats()
    if not _is_repo_root(root):
        return stats

    commits = _run_git(root, ("rev-list", "--count", "HEAD"))
    if commits is None:
        return stats
    try:
        stats["commits"] = int(commits.strip())
    except ValueError:
        return stats

    authors = _run_git(root, ("log", "--format=%aN"))
    if authors is not None:
        unique = {line.strip() for line in authors.splitlines() if line.strip()}
        stats["contributors"] = len(unique) if unique else None

    timestamp = _run_git(root, ("log", "-1", "--format=%aI"))
    if timestamp is not None:
        value = timestamp.strip()
        stats["last_commit_date"] = value or None

    return stats


def _is_repo_root(root: Path) -> bool:
    """Only treat ``root`` itself as a repository, not an enclosing one."""
    toplevel = _run_git(root, ("rev-parse", "--show-toplevel"))
    if toplevel is None:
        return False
    try:
        return Path(toplevel.strip()).resolve() == root.resolve()
    except (OSError, ValueError):
        return False


def _run_git(root: Path, args: Sequence[str]) -> str | None:
    """Run a read-only git command; return stdout or ``None`` on any failure."""
    result = _run_process(["git", "-C", str(root), *args], timeout=GIT_TIMEOUT_SECONDS)
    return None if result is None else result.stdout


def _run_process(
    args: Sequence[str], timeout: int
) -> subprocess.CompletedProcess[str] | None:
    """Run a git command without a shell, disabling prompts and optional locks."""
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_OPTIONAL_LOCKS"] = "0"
    try:
        return subprocess.run(
            list(args),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=timeout,
            env=env,
        )
    except (OSError, subprocess.SubprocessError):
        return None
