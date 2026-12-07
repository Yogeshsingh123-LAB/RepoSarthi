"""Tests for file planning and synthesis in ``repodoctor.agents``."""

from __future__ import annotations

from pathlib import Path

import pytest

from repodoctor.agents import MAX_LLM_FINDINGS, plan_files, synthesise
from repodoctor.collector import collect
from repodoctor.models import Finding, RepoSnapshot, Severity


def write(root: Path, name: str, text: str) -> None:
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def finding(
    title: str, path: str | None = "a.py", severity: Severity = "minor", check_id: str = "x"
) -> Finding:
    return Finding("Security", check_id, severity, title, "e", path, "s")


@pytest.fixture
def snapshot(clean_project: Path) -> RepoSnapshot:
    return collect(str(clean_project))


# --- plan_files ------------------------------------------------------------


def test_plan_skips_tests_lockfiles_and_oversized(tmp_path: Path) -> None:
    root = tmp_path / "proj"
    write(root, "src/real.py", "x = 1\n")
    write(root, "tests/test_real.py", "def test(): pass\n")
    write(root, "package-lock.json", "{}\n")
    write(root, "poetry.lock", "x\n")
    write(root, "src/huge.py", "x = 1\n" * 2001)
    write(root, "src/limit.py", "x = 1\n" * 2000)

    planned = [p.as_posix() for p in plan_files(collect(str(root)))]

    assert "src/real.py" in planned
    assert "src/limit.py" in planned
    assert "src/huge.py" not in planned
    assert not any("test_real" in name for name in planned)
    assert not any(name.endswith(("package-lock.json", "poetry.lock")) for name in planned)


def test_plan_orders_manifests_then_entry_points_then_largest(tmp_path: Path) -> None:
    root = tmp_path / "proj"
    write(root, "pyproject.toml", "[project]\n")
    write(root, "main.py", "print(1)\n")
    write(root, "pkg/small.py", "a = 1\n")
    write(root, "pkg/big.py", "b = 2\n" * 50)
    write(root, "pkg/medium.py", "c = 3\n" * 10)

    planned = [p.as_posix() for p in plan_files(collect(str(root)))]

    assert planned == ["pyproject.toml", "main.py", "pkg/big.py", "pkg/medium.py", "pkg/small.py"]


def test_plan_stops_when_budget_is_filled(tmp_path: Path) -> None:
    root = tmp_path / "proj"
    write(root, "a.py", "a" * 100 + "\n")
    write(root, "b.py", "b" * 100 + "\n")
    write(root, "c.py", "c" * 100 + "\n")
    snap = collect(str(root))

    assert len(plan_files(snap, budget_chars=250)) == 2
    assert plan_files(snap, budget_chars=50) == []
    assert plan_files(snap, budget_chars=0) == []
    assert len(plan_files(snap, budget_chars=10_000)) == 3


def test_plan_skips_a_big_file_but_still_fits_smaller_ones(tmp_path: Path) -> None:
    root = tmp_path / "proj"
    write(root, "big.py", "x" * 500 + "\n")
    write(root, "small.py", "y" * 50 + "\n")

    planned = plan_files(collect(str(root)), budget_chars=200)

    assert [p.as_posix() for p in planned] == ["small.py"]


def test_plan_is_deterministic(snapshot: RepoSnapshot) -> None:
    assert plan_files(snapshot) == plan_files(snapshot)


# --- synthesise ------------------------------------------------------------


def test_synthesise_concatenates_static_first() -> None:
    static = [finding("A", "a.py", check_id="env")]
    extra = [finding("B", "b.py", check_id="llm-security-b")]
    assert synthesise(static, extra) == static + extra


def test_synthesise_drops_llm_duplicates_by_path_and_title() -> None:
    static = [finding("Committed .env", ".env")]
    llm_items = [
        finding("committed  .ENV", ".env", check_id="llm-security-env"),
        finding("Committed .env", "other/.env", check_id="llm-security-other"),
        finding("Committed .env", None, check_id="llm-security-none"),
    ]

    result = synthesise(static, llm_items)

    assert [f.check_id for f in result] == ["x", "llm-security-other", "llm-security-none"]


def test_synthesise_removes_duplicates_within_llm_findings() -> None:
    first = finding("Same", "a.py", check_id="llm-security-1")
    second = finding("same", "a.py", check_id="llm-security-2")
    assert synthesise([], [first, second]) == [first]


def test_synthesise_caps_llm_findings_keeping_most_severe() -> None:
    minors = [finding(f"minor {n}", f"f{n}.py", "minor", f"llm-tests-m{n}") for n in range(40)]
    criticals = [finding(f"crit {n}", f"c{n}.py", "critical", f"llm-tests-c{n}") for n in range(5)]
    static = [finding("static", "s.py")]

    result = synthesise(static, minors + criticals)

    assert len(result) == 1 + MAX_LLM_FINDINGS
    assert result[0] == static[0]
    assert [f.severity for f in result[1:6]] == ["critical"] * 5
    llm_only = result[1:]
    assert sum(f.severity == "minor" for f in llm_only) == MAX_LLM_FINDINGS - 5


def test_synthesise_never_alters_static_findings() -> None:
    static = [finding(f"s{n}", f"s{n}.py") for n in range(50)]
    assert synthesise(static, []) == static
