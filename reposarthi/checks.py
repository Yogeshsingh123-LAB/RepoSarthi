"""The RepoSarthi check catalogue: rules for production readiness.

The registry itself lives in :mod:`reposarthi.check_registry` and is re-exported
here so callers only need ``reposarthi.checks``.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from reposarthi.check_registry import (
    Evidence,
    RegisteredCheck,
    check,
    registered_checks,
    run_all_checks,
)
from reposarthi.models import RepoSnapshot
from reposarthi.nested import find_nested_duplicates
from reposarthi.secrets import scan_tree

__all__ = ["RegisteredCheck", "check", "registered_checks", "run_all_checks"]

README_MIN_LINES = 20
MAX_ROOT_MARKDOWN = 8
MIN_TEST_RATIO = 0.10
MAX_LISTED_PATHS = 5
SCRATCH_DIR_NAMES: frozenset[str] = frozenset({"scratch", "tmp", "temp"})
DATABASE_SUFFIXES: tuple[str, ...] = (".db", ".sqlite", ".sqlite3")
_VERSION_SPECIFIERS: tuple[str, ...] = ("==", ">=", "<=", "~=")


def _format_paths(paths: Sequence[str]) -> str:
    listed = ", ".join(paths[:MAX_LISTED_PATHS])
    remaining = len(paths) - MAX_LISTED_PATHS
    return f"{listed} (+{remaining} more)" if remaining > 0 else listed


@check(
    "readme-missing", "Docs", "critical", "No README at repository root",
    "Add a README describing the project, its installation, and its usage.",
)
def _readme_missing(snapshot: RepoSnapshot) -> list[Evidence]:
    if snapshot.has_readme:
        return []
    return [("No README file was found at the project root.", None)]


@check(
    "readme-thin", "Docs", "minor", "README is very short",
    "Document purpose, installation, usage, and configuration in the README.",
)
def _readme_thin(snapshot: RepoSnapshot) -> list[Evidence]:
    readme = _root_readme(snapshot.root)
    if readme is None:
        return []
    try:
        lines = len(readme.read_text(encoding="utf-8", errors="replace").splitlines())
    except OSError:
        return []
    if lines >= README_MIN_LINES:
        return []
    text = f"{readme.name} has {lines} line(s); at least {README_MIN_LINES} are expected."
    return [(text, readme.name)]


@check(
    "license-missing", "Docs", "major", "No license file",
    "Add an OSI-approved license so others can legally use the project.",
)
def _license_missing(snapshot: RepoSnapshot) -> list[Evidence]:
    if snapshot.has_license:
        return []
    return [("No LICENSE, LICENCE, or COPYING file was found at the project root.", None)]


@check(
    "gitignore-missing", "Hygiene", "minor", "No .gitignore",
    "Add a .gitignore covering virtual environments, caches, builds, and secrets.",
)
def _gitignore_missing(snapshot: RepoSnapshot) -> list[Evidence]:
    if snapshot.has_gitignore:
        return []
    return [("No .gitignore file was found at the project root.", None)]


@check(
    "committed-db", "Hygiene", "critical", "Database file committed to the repository",
    "Remove database files from version control, ignore them, and ship migrations.",
)
def _committed_db(snapshot: RepoSnapshot) -> list[Evidence]:
    databases = [
        path.as_posix() for path in snapshot.all_files
        if path.suffix.lower() in DATABASE_SUFFIXES
    ]
    if not databases:
        return []
    text = f"{len(databases)} database file(s) found: {_format_paths(databases)}"
    return [(text, databases[0])]


@check(
    "committed-env", "Security", "critical", "Environment file committed to the repository",
    "Delete it, rotate exposed credentials, and commit a .env.example instead.",
)
def _committed_env(snapshot: RepoSnapshot) -> list[Evidence]:
    env_files = [
        path.as_posix() for path in snapshot.all_files if path.name.lower() == ".env"
    ]
    if not env_files:
        return []
    return [(f".env file(s) present: {_format_paths(env_files)}", env_files[0])]


@check(
    "scratch-committed", "Hygiene", "minor", "Scratch directory committed",
    "Remove scratch files from the repository and ignore them in .gitignore.",
)
def _scratch_committed(snapshot: RepoSnapshot) -> list[Evidence]:
    scratch = sorted({
        path.parts[0] for path in snapshot.all_files
        if len(path.parts) > 1 and path.parts[0].lower() in SCRATCH_DIR_NAMES
    })
    if not scratch:
        return []
    text = f"Top-level scratch directory(ies): {_format_paths(scratch)}"
    return [(text, scratch[0])]


@check(
    "nested-duplicate", "Hygiene", "major", "Project appears to be copied inside itself",
    "Remove the duplicated copy; it inflates the repository and confuses tooling.",
)
def _nested_duplicate(snapshot: RepoSnapshot) -> list[Evidence]:
    duplicates = [
        path.as_posix()
        for path in find_nested_duplicates(snapshot.root.name, snapshot.all_files)
    ]
    if not duplicates:
        return []
    text = (
        "Directory that duplicates the project (same name, or mirrors its layout "
        "with its own README and manifest): "
        f"{_format_paths(duplicates)}"
    )
    return [(text, duplicates[0])]


@check(
    "root-clutter", "Hygiene", "minor", "Too many Markdown files at the repository root",
    "Move supporting documents into a docs/ directory and keep the root focused.",
)
def _root_clutter(snapshot: RepoSnapshot) -> list[Evidence]:
    markdown = [
        path.as_posix() for path in snapshot.all_files
        if len(path.parts) == 1 and path.suffix.lower() == ".md"
    ]
    if len(markdown) <= MAX_ROOT_MARKDOWN:
        return []
    text = (
        f"{len(markdown)} .md files at the root (limit {MAX_ROOT_MARKDOWN}): "
        f"{_format_paths(markdown)}"
    )
    return [(text, None)]


@check(
    "tests-missing", "Tests", "critical", "No automated tests found",
    "Add automated tests for the core behaviour, starting with critical paths.",
)
def _tests_missing(snapshot: RepoSnapshot) -> list[Evidence]:
    if snapshot.test_files:
        return []
    text = (
        "No test files matched tests/, test/, test_*.py, *_test.py, *.test.ts, "
        "*.spec.ts, or *_test.go."
    )
    return [(text, None)]


@check(
    "tests-thin", "Tests", "major", "Test coverage is thin compared with the codebase",
    "Add tests so that test files approach the number of source files.",
)
def _tests_thin(snapshot: RepoSnapshot) -> list[Evidence]:
    if not snapshot.test_files or not snapshot.source_files:
        return []
    ratio = len(snapshot.test_files) / len(snapshot.source_files)
    if ratio >= MIN_TEST_RATIO:
        return []
    text = (
        f"{len(snapshot.test_files)} test file(s) for {len(snapshot.source_files)} "
        f"source file(s): ratio {ratio:.2f} is below {MIN_TEST_RATIO:.2f}."
    )
    return [(text, None)]


@check(
    "ci-missing", "CICD", "major", "No continuous integration configuration",
    "Add a CI pipeline that installs dependencies and runs the tests on every push.",
)
def _ci_missing(snapshot: RepoSnapshot) -> list[Evidence]:
    if snapshot.has_ci:
        return []
    return [("No .github/workflows/*.yml|yaml, .gitlab-ci.yml, or root ci.yml found.", None)]


@check(
    "docker-missing", "CICD", "minor", "No Dockerfile or docker-compose file",
    "Add a Dockerfile or docker-compose.yml for reproducible deployment.",
)
def _docker_missing(snapshot: RepoSnapshot) -> list[Evidence]:
    if snapshot.has_docker:
        return []
    return [("Neither a Dockerfile nor a docker-compose.yml exists at the root.", None)]


@check(
    "deps-unpinned", "Dependencies", "major", "Unpinned dependencies in requirements.txt",
    "Pin versions with == (or constrain them with >=, <=, ~=) for reproducible builds.",
)
def _deps_unpinned(snapshot: RepoSnapshot) -> list[Evidence]:
    manifest = snapshot.manifests.get("requirements.txt")
    if manifest is None:
        return []
    try:
        text = (snapshot.root / manifest).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    unpinned = [line for line in text.splitlines() if _is_unpinned(line)]
    if not unpinned:
        return []
    detail = "; ".join(unpinned[:MAX_LISTED_PATHS])
    return [(f"{len(unpinned)} requirement(s) without a version specifier: {detail}",
             manifest.as_posix())]


@check(
    "secret-pattern", "Security", "critical", "Possible credential committed",
    "Remove the secret from history, rotate it, and load it from the environment.",
)
def _secret_pattern(snapshot: RepoSnapshot) -> list[Evidence]:
    tests = set(snapshot.test_files)
    return [
        (f"{', '.join(kinds)} pattern matched in {relative.as_posix()} (value withheld).",
         relative.as_posix())
        for relative, kinds in scan_tree(snapshot.root, snapshot.all_files)
        # A loose "password = '...'" in a test file is usually fixture data; it is
        # reported (more cheaply) by secret-pattern-test instead.
        if not (relative in tests and _only_loose_credentials(kinds))
    ]


@check(
    "secret-pattern-test", "Security", "minor",
    "Credential-shaped strings in test files",
    "Use obviously fake values (for example 'not-a-real-password') in tests and load "
    "anything real from the environment.",
)
def _secret_pattern_test(snapshot: RepoSnapshot) -> list[Evidence]:
    hits = [
        relative.as_posix()
        for relative, kinds in scan_tree(snapshot.root, snapshot.test_files)
        if _only_loose_credentials(kinds)
    ]
    if not hits:
        return []
    text = (
        f"{len(hits)} test file(s) contain credential-shaped strings "
        f"(values withheld): {_format_paths(hits)}"
    )
    return [(text, hits[0])]


def _root_readme(root: Path) -> Path | None:
    try:
        entries = sorted(root.iterdir(), key=lambda entry: entry.name.lower())
    except OSError:
        return None
    for entry in entries:
        name = entry.name.lower()
        if entry.is_file() and (name == "readme" or name.startswith("readme.")):
            return entry
    return None


def _only_loose_credentials(kinds: Sequence[str]) -> bool:
    """True when the only pattern hit is the ambiguous ``password = "..."`` kind.

    AWS key IDs and private key blocks stay serious even inside test files.
    """
    return set(kinds) == {"hardcoded credential"}


def _is_unpinned(line: str) -> bool:
    entry = line.strip()
    if not entry or entry.startswith("#") or entry.startswith("-"):
        return False
    return not any(specifier in entry for specifier in _VERSION_SPECIFIERS)
