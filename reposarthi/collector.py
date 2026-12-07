"""Collect repository facts without ever modifying the audited project."""

from __future__ import annotations

import os
import shutil
import stat
import tempfile
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

from reposarthi.excludes import is_excluded, normalize_patterns
from reposarthi.gitinfo import (
    GitError,
    clone,
    git_stats,
    is_remote_source,
    repository_name,
)
from reposarthi.models import RepoSnapshot

__all__ = [
    "CollectionError",
    "collect",
    "collect_scoped",
    "is_remote_source",
]

#: Directory names that never contribute audit evidence.
SKIP_DIRS: frozenset[str] = frozenset(
    {".git", "node_modules", "__pycache__", ".venv", "dist", "build"}
)

#: File extension -> language display name.
LANGUAGE_BY_EXTENSION: dict[str, str] = {
    ".py": "Python",
    ".js": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".java": "Java",
    ".go": "Go",
    ".rs": "Rust",
    ".c": "C",
    ".cpp": "C++",
    ".php": "PHP",
    ".rb": "Ruby",
}

#: Dependency manifest file names, in the order they are reported.
MANIFEST_NAMES: tuple[str, ...] = (
    "requirements.txt",
    "pyproject.toml",
    "setup.py",
    "package.json",
    "go.mod",
    "Cargo.toml",
    "pom.xml",
)

_MANIFEST_BY_LOWER: dict[str, str] = {name.lower(): name for name in MANIFEST_NAMES}

_TEST_DIR_NAMES: frozenset[str] = frozenset({"tests", "test"})

_TEST_FILENAME_SUFFIXES: tuple[str, ...] = (
    ".test.ts",
    ".spec.ts",
)

_TEST_FILENAME_PREFIX = "test_"

_TEST_FILENAME_STEMS: tuple[str, ...] = (
    "_test.py",
    "_test.go",
)


class CollectionError(RuntimeError):
    """Raised when the audit target cannot be read or cloned."""


def collect(source: str, exclude: Sequence[str] = ()) -> RepoSnapshot:
    """Collect facts about a remote repository or a local project folder.

    Remote sources are cloned into a fresh temporary directory; local folders
    are read in place and never written to. Callers that clone should prefer
    :func:`collect_scoped`, which removes the temporary directory afterwards.
    ``exclude`` lists project-relative paths or globs to leave out of the audit.
    """
    target = source.strip()
    if not target:
        raise CollectionError("source must not be empty")

    temp_dir: Path | None = None
    if is_remote_source(target):
        temp_dir = Path(tempfile.mkdtemp(prefix="reposarthi-clone-"))
        destination = temp_dir / repository_name(target)
        try:
            clone(target, destination)
        except GitError as exc:
            _remove_tree(temp_dir)
            raise CollectionError(str(exc)) from exc
        root = destination
    else:
        root = Path(target).expanduser()
        if not root.is_dir():
            raise CollectionError(f"local project folder not found: {root}")
        root = root.resolve()

    files = _walk_files(root, normalize_patterns(exclude))
    test_files = [path for path in files if _is_test_file(path)]
    test_file_set = set(test_files)
    source_files = [
        path for path in files if _is_source_file(path) and path not in test_file_set
    ]

    return RepoSnapshot(
        root=root,
        total_files=len(files),
        languages=_detect_languages(files),
        manifests=_detect_manifests(files),
        has_readme=_has_readme(root),
        has_license=_has_license(root),
        has_ci=_has_ci(root),
        has_docker=_has_docker(root),
        has_gitignore=_has_gitignore(root),
        test_files=sorted(test_files, key=_sort_key),
        source_files=sorted(source_files, key=_sort_key),
        all_files=sorted(files, key=_sort_key),
        git_stats=git_stats(root),
        temp_dir=temp_dir,
    )


@contextmanager
def collect_scoped(source: str, exclude: Sequence[str] = ()) -> Iterator[RepoSnapshot]:
    """Collect ``source`` and remove any temporary clone when the block exits."""
    snapshot = collect(source, exclude)
    try:
        yield snapshot
    finally:
        if snapshot.temp_dir is not None:
            _remove_tree(snapshot.temp_dir)


def _sort_key(path: Path) -> str:
    return path.as_posix()


def _remove_tree(path: Path) -> None:
    """Delete ``path``, clearing the read-only bits git sets on pack files."""

    def _on_error(func: object, target: str, _exc: object) -> None:
        try:
            os.chmod(target, stat.S_IWRITE)
            func(target)  # type: ignore[operator]
        except OSError:
            pass

    try:
        shutil.rmtree(path, onerror=_on_error)
    except FileNotFoundError:
        pass


def _walk_files(root: Path, exclude: Sequence[str] = ()) -> list[Path]:
    """Return relative file paths in deterministic, parents-first order.

    Directories and files matching ``exclude`` (see :mod:`reposarthi.excludes`)
    are skipped, so no check ever sees them.
    """
    collected: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        base = Path(dirpath)
        kept: list[str] = []
        for name in sorted(dirnames):
            relative = (base / name).relative_to(root).as_posix()
            if name not in SKIP_DIRS and not is_excluded(relative, exclude):
                kept.append(name)
        dirnames[:] = kept
        for name in sorted(filenames):
            path = (base / name).relative_to(root)
            if not is_excluded(path.as_posix(), exclude):
                collected.append(path)
    return collected


def _detect_languages(files: Sequence[Path]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for path in files:
        language = LANGUAGE_BY_EXTENSION.get(path.suffix.lower())
        if language is not None:
            counts[language] = counts.get(language, 0) + 1
    return dict(sorted(counts.items()))


def _detect_manifests(files: Sequence[Path]) -> dict[str, Path]:
    """Map manifest name -> shallowest path found (walk order is parents first)."""
    found: dict[str, Path] = {}
    for path in files:
        canonical = _MANIFEST_BY_LOWER.get(path.name.lower())
        if canonical is not None and canonical not in found:
            found[canonical] = path
    return found


def _is_source_file(path: Path) -> bool:
    return path.suffix.lower() in LANGUAGE_BY_EXTENSION


def _is_test_file(path: Path) -> bool:
    parts = PurePosixPath(path.as_posix()).parts
    if any(part.lower() in _TEST_DIR_NAMES for part in parts[:-1]):
        return True
    name = parts[-1].lower() if parts else ""
    if name.startswith(_TEST_FILENAME_PREFIX):
        return True
    if name.endswith(_TEST_FILENAME_SUFFIXES):
        return True
    return any(name.endswith(stem) for stem in _TEST_FILENAME_STEMS)


def _root_names(root: Path) -> set[str]:
    try:
        return {entry.name.lower() for entry in root.iterdir()}
    except OSError:
        return set()


def _has_readme(root: Path) -> bool:
    return any(
        name == "readme" or name.startswith("readme.")
        for name in _root_names(root)
    )


def _has_license(root: Path) -> bool:
    names = _root_names(root)
    return any(
        name in {"license", "licence", "copying", "copying.txt", "unlicense"}
        or name.startswith(("license.", "licence."))
        for name in names
    )


def _has_gitignore(root: Path) -> bool:
    return ".gitignore" in _root_names(root)


def _has_docker(root: Path) -> bool:
    names = _root_names(root)
    for name in names:
        if name in {"dockerfile", "containerfile"}:
            return True
        if name.startswith(("dockerfile.", "containerfile.")):
            return True
        if name in {
            "docker-compose.yml",
            "docker-compose.yaml",
            "compose.yml",
            "compose.yaml",
        }:
            return True
    return False


def _has_ci(root: Path) -> bool:
    workflows = root / ".github" / "workflows"
    if workflows.is_dir():
        try:
            for entry in workflows.iterdir():
                if entry.is_file() and entry.suffix.lower() in {".yml", ".yaml"}:
                    return True
        except OSError:
            pass
    names = _root_names(root)
    return ".gitlab-ci.yml" in names or "ci.yml" in names or "ci.yaml" in names
