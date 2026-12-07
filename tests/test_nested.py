"""Tests for :mod:`reposarthi.nested`."""

from __future__ import annotations

from pathlib import Path

from reposarthi.nested import find_nested_duplicates


def paths(*names: str) -> list[Path]:
    return [Path(name) for name in names]


ROOT_FILES = [
    "README.md",
    "requirements.txt",
    "main.py",
    "src/app.py",
    "docs/guide.md",
]


def test_same_name_copy_with_readme_is_flagged() -> None:
    files = paths(*ROOT_FILES, "shop/README.md", "shop/app.py")
    assert find_nested_duplicates("shop", files) == [Path("shop")]


def test_same_name_copy_with_manifest_is_flagged_case_insensitively() -> None:
    files = paths(*ROOT_FILES, "Shop/pyproject.toml")
    assert find_nested_duplicates("shop", files) == [Path("Shop")]


def test_same_name_directory_without_markers_is_ignored() -> None:
    files = paths(*ROOT_FILES, "shop/notes.txt")
    assert find_nested_duplicates("shop", files) == []


def test_renamed_copy_with_mirrored_layout_is_flagged() -> None:
    # The CredBridge case: the inner copy has a different name than the repo folder.
    files = paths(
        *ROOT_FILES,
        "credbridge/README.md",
        "credbridge/requirements.txt",
        "credbridge/main.py",
        "credbridge/src/app.py",
    )
    assert find_nested_duplicates("gig-credit-bridge-aa", files) == [Path("credbridge")]


def test_monorepo_sibling_packages_are_not_flagged() -> None:
    files = paths(
        "README.md",
        "frontend/README.md",
        "frontend/package.json",
        "frontend/src/index.js",
        "backend/README.md",
        "backend/pyproject.toml",
        "backend/app/main.py",
    )
    assert find_nested_duplicates("platform", files) == []


def test_mirrored_layout_needs_both_readme_and_manifest() -> None:
    files = paths(
        *ROOT_FILES,
        "copy/README.md",
        "copy/main.py",
        "copy/src/app.py",
        "copy/docs/guide.md",
    )
    assert find_nested_duplicates("other", files) == []


def test_mirrored_layout_needs_enough_shared_entries() -> None:
    # Only two entries (README + manifest) are shared with the root: below the threshold.
    files = paths(*ROOT_FILES, "copy/README.md", "copy/requirements.txt", "copy/extra.txt")
    assert find_nested_duplicates("other", files) == []


def test_results_are_sorted_and_deterministic() -> None:
    files = paths(*ROOT_FILES, "zeta/README.md", "zeta/pyproject.toml", "alpha/README.md", "alpha/setup.py")
    first = find_nested_duplicates("zeta", files)
    assert first == find_nested_duplicates("zeta", list(reversed(files)))
    assert first == sorted(first, key=lambda p: p.as_posix())


def test_empty_inputs() -> None:
    assert find_nested_duplicates("", []) == []
    assert find_nested_duplicates("x", paths("a.py")) == []
