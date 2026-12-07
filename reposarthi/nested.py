"""Detection of a project that has been copied inside itself (pure, no I/O)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

__all__ = ["MIN_SHARED_ENTRIES", "find_nested_duplicates"]

#: A folder needs at least this many entries in common with the root to count as a copy.
MIN_SHARED_ENTRIES = 3

#: ...and at least this share of the folder's own entries must also exist at the root.
MIN_SHARED_RATIO = 0.5

PROJECT_MARKERS: frozenset[str] = frozenset(
    {
        "requirements.txt",
        "pyproject.toml",
        "setup.py",
        "package.json",
        "go.mod",
        "cargo.toml",
        "pom.xml",
    }
)


def find_nested_duplicates(root_name: str, files: Sequence[Path]) -> list[Path]:
    """Return directories that look like a copy of the project inside itself.

    Two independent signals, either of which flags a directory:

    * **Same name** - the directory is named like the project folder and holds a
      README or manifest (a classic ``proj/proj/`` copy).
    * **Mirrored layout** - a *top-level* directory holds a README, has a manifest
      within two levels, and shares at least :data:`MIN_SHARED_ENTRIES` entries
      (and at least half of its own entries) with the project root. Sibling
      packages of a monorepo (``frontend/``, ``backend/``) do not mirror the
      root, so they are not flagged, while a renamed copy such as ``myapp-copy/``
      is, even when its manifests live in subfolders.
    """
    found: set[Path] = set()
    found.update(_same_name(root_name.lower(), files))
    found.update(_mirrored(files))
    return sorted(found, key=lambda path: path.as_posix())


def _is_marker(name: str) -> bool:
    lowered = name.lower()
    return lowered.startswith("readme") or lowered in PROJECT_MARKERS


def _same_name(project_name: str, files: Sequence[Path]) -> set[Path]:
    if not project_name:
        return set()
    return {
        Path(*path.parts[:-1])
        for path in files
        if len(path.parts) >= 2
        and path.parts[-2].lower() == project_name
        and _is_marker(path.parts[-1])
    }


def _mirrored(files: Sequence[Path]) -> set[Path]:
    root_entries = {path.parts[0].lower() for path in files}
    by_directory: dict[str, list[Path]] = {}
    for path in files:
        if len(path.parts) > 1:
            by_directory.setdefault(path.parts[0], []).append(path)

    mirrored: set[Path] = set()
    for directory, members in by_directory.items():
        direct = {member.parts[1] for member in members if len(member.parts) >= 2}
        if not _has_readme_and_manifest(members):
            continue
        shared = {entry for entry in direct if entry.lower() in root_entries}
        if len(shared) >= MIN_SHARED_ENTRIES and len(shared) / len(direct) >= MIN_SHARED_RATIO:
            mirrored.add(Path(directory))
    return mirrored


def _has_readme_and_manifest(members: Sequence[Path]) -> bool:
    """A README directly in the folder, and a manifest at most two levels below it.

    Real projects often keep manifests in subfolders (``backend/requirements.txt``,
    ``frontend/package.json``), so requiring one directly inside the folder would
    miss exactly the monorepo-shaped copies this signal exists to catch.
    """
    has_readme = any(
        len(member.parts) == 2 and member.parts[-1].lower().startswith("readme")
        for member in members
    )
    has_manifest = any(
        len(member.parts) in (2, 3) and member.parts[-1].lower() in PROJECT_MARKERS
        for member in members
    )
    return has_readme and has_manifest
