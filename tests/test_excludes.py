"""Tests for :mod:`reposarthi.excludes`."""

from __future__ import annotations

import pytest

from reposarthi.excludes import is_excluded, normalize_patterns


def test_normalize_cleans_deduplicates_and_sorts() -> None:
    assert normalize_patterns(["./examples/", "examples", " docs\\old ", "", "  ", "./a"]) == (
        "a",
        "docs/old",
        "examples",
    )


def test_normalize_accepts_any_iterable() -> None:
    assert normalize_patterns(iter(["x"])) == ("x",)
    assert normalize_patterns([]) == ()


@pytest.mark.parametrize(
    ("relative", "patterns", "expected"),
    [
        ("examples", ["examples"], True),
        ("examples/bad-repo/.env", ["examples"], True),
        ("examples2/a.py", ["examples"], False),
        ("src/examples/a.py", ["examples"], False),
        ("src/examples/a.py", ["*/examples"], True),
        ("src/examples/a.py", ["*/examples/*"], True),
        ("a/b/c.log", ["*.log"], True),
        ("a/b/c.txt", ["*.log"], False),
        ("data/app.db", ["data/app.db"], True),
        ("data/app.db", ["data/other.db"], False),
        ("anything", [], False),
        ("README.md", ["readme.md"], False),
        ("a/b/c.py", ["a/*"], True),
        ("a", ["a/*"], False),
    ],
)
def test_is_excluded(relative: str, patterns: list[str], expected: bool) -> None:
    assert is_excluded(relative, patterns) is expected
