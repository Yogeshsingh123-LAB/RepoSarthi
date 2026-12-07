"""Integration tests for :mod:`reposarthi.cli` using typer's CliRunner."""

from __future__ import annotations

import json
import tempfile
from collections.abc import Callable
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reposarthi import llm
from reposarthi.cli import app

runner = CliRunner()


def write(root: Path, name: str, data: str | bytes = "x\n") -> None:
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, bytes):
        target.write_bytes(data)
    else:
        target.write_text(data, encoding="utf-8")


@pytest.fixture(autouse=True)
def no_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("REPOSARTHI_API_KEY", "REPOSARTHI_BASE_URL", "REPOSARTHI_MODEL"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def bad_repo(tmp_path: Path) -> Path:
    """Committed .db file, no README, no tests (and no license/CI/Docker/.gitignore)."""
    root = tmp_path / "shop"
    write(root, "app.py", "print('shop')\n")
    write(root, "lib.py", "VALUE = 1\n")
    write(root, "data/app.db", b"\x00\x01\x02\x03")
    return root


def audit(*args: str) -> tuple[int, str, str]:
    result = runner.invoke(app, ["audit", *args])
    return result.exit_code, result.stdout, result.stderr


def test_markdown_report_has_expected_findings_and_deductions(bad_repo: Path) -> None:
    code, out, _err = audit(str(bad_repo), "--no-llm")

    assert code == 0
    assert out.startswith("# RepoSarthi Report - shop\n")
    # Deductions: Tests -10 (critical), Docs -6 -3 (critical + major),
    # CICD -3 -1.2 (major + minor), Hygiene -4 -0.8 (critical + minor).
    assert "**Score: 72/100 (Grade B)**" in out
    assert "![score](https://img.shields.io/badge/reposarthi-72%2F100-green)" in out
    assert "| Tests | 15 | 25 |" in out
    assert "| Security | 25 | 25 |" in out
    assert "| Docs | 6 | 15 |" in out
    assert "| CICD | 10.8 | 15 |" in out
    assert "| Hygiene | 5.2 | 10 |" in out
    assert "| Dependencies | 10 | 10 |" in out
    assert "- **[critical] Database file committed to the repository**" in out
    assert "data/app.db" in out
    assert "- **[critical] No README at repository root**" in out
    assert "- **[critical] No automated tests found**" in out
    assert "Static-only mode" in out


def test_json_report_matches_the_markdown_numbers(bad_repo: Path) -> None:
    code, out, _err = audit(str(bad_repo), "--no-llm", "--format", "json")
    payload = json.loads(out)

    assert code == 0
    assert payload["score"]["total"] == 72
    assert payload["score"]["grade"] == "B"
    assert payload["static_only"] is True
    ids = {item["check_id"] for item in payload["findings"]}
    assert {"committed-db", "readme-missing", "tests-missing"} <= ids
    categories = {c["name"]: c["score"] for c in payload["score"]["categories"]}
    assert categories["Hygiene"] == 5.2
    assert payload["repository"]["name"] == "shop"


def test_report_is_deterministic_across_runs(bad_repo: Path) -> None:
    first = audit(str(bad_repo), "--no-llm")[1]
    second = audit(str(bad_repo), "--no-llm")[1]
    assert first == second


def test_progress_summary_goes_to_stderr_only(bad_repo: Path) -> None:
    _code, out, err = audit(str(bad_repo), "--no-llm")

    assert "score 72/100 (Grade B)" in err
    assert "static-only (--no-llm)" in err
    assert "7 static finding(s)" in err
    assert "score 72/100" not in out
    assert out.count("\n") > 10


def test_out_writes_a_file_and_keeps_stdout_empty(bad_repo: Path, tmp_path: Path) -> None:
    target = tmp_path / "reports" / "nested" / "report.md"

    code, out, _err = audit(str(bad_repo), "--no-llm", "--out", str(target))

    assert code == 0
    assert out == ""
    text = target.read_text(encoding="utf-8")
    assert text.startswith("# RepoSarthi Report - shop")
    assert "Database file committed to the repository" in text


def test_out_inside_the_audited_project_is_refused(bad_repo: Path) -> None:
    before = sorted(p.name for p in bad_repo.rglob("*"))

    code, out, err = audit(str(bad_repo), "--no-llm", "--out", str(bad_repo / "report.md"))

    assert code == 2
    assert out == ""
    assert "must not be inside the audited project" in err
    assert sorted(p.name for p in bad_repo.rglob("*")) == before
    assert not (bad_repo / "report.md").exists()


def test_the_audited_project_is_never_modified(bad_repo: Path) -> None:
    def tree() -> dict[str, tuple[int, int]]:
        return {
            p.relative_to(bad_repo).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns)
            for p in bad_repo.rglob("*")
            if p.is_file()
        }

    before = tree()
    audit(str(bad_repo), "--no-llm", "--format", "json")
    assert tree() == before


@pytest.mark.parametrize(
    ("min_grade", "expected"),
    [("A", 1), ("B", 0), ("b", 0), ("C", 0), ("F", 0)],
)
def test_min_grade_gate_on_a_grade_b_repo(
    bad_repo: Path, min_grade: str, expected: int
) -> None:
    code, out, err = audit(str(bad_repo), "--no-llm", "--min-grade", min_grade)

    assert code == expected
    assert out.startswith("# RepoSarthi Report")  # the report is still printed
    if expected:
        assert "Gate failed: grade B is below the minimum A" in err


def test_invalid_min_grade_is_a_usage_error(bad_repo: Path) -> None:
    code, _out, err = audit(str(bad_repo), "--no-llm", "--min-grade", "Z")
    assert code == 2
    assert "A, B, C, D, F" in err


def test_invalid_format_is_a_usage_error(bad_repo: Path) -> None:
    assert audit(str(bad_repo), "--format", "xml")[0] == 2


def test_nonexistent_path_exits_2_with_a_clear_message(tmp_path: Path) -> None:
    code, out, err = audit(str(tmp_path / "missing"))

    assert code == 2
    assert out == ""
    assert "Error:" in err
    assert "not found" in err


def test_failed_clone_exits_2_with_a_clear_message(tmp_path: Path) -> None:
    code, out, err = audit((tmp_path / "no-origin").as_uri(), "--no-llm")

    assert code == 2
    assert out == ""
    assert "git clone failed" in err


def test_remote_audit_clones_scores_and_cleans_up(
    git_repo: Path, commit: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    commit("main.py", "print('hi')\n")
    clones: list[Path] = []
    real_mkdtemp = tempfile.mkdtemp

    def tracking_mkdtemp(prefix: str | None = None) -> str:
        path = real_mkdtemp(prefix=prefix)
        clones.append(Path(path))
        return path

    monkeypatch.setattr(tempfile, "mkdtemp", tracking_mkdtemp)

    code, out, _err = audit(git_repo.as_uri(), "--no-llm")

    assert code == 0
    assert out.startswith("# RepoSarthi Report - repo")
    assert len(clones) == 1
    assert not clones[0].exists()


def test_missing_key_is_reported_as_static_only_without_flag(bad_repo: Path) -> None:
    code, out, err = audit(str(bad_repo))

    assert code == 0
    assert "static-only (REPOSARTHI_API_KEY not set)" in err
    assert "Static-only mode" in out


def test_llm_findings_are_added_but_never_change_the_score(
    bad_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reply = json.dumps(
        [
            {
                "check_id": "llm-security-weak-hash",
                "severity": "critical",
                "title": "Weak hash",
                "evidence": "md5 is used",
                "path": "app.py",
                "suggestion": "Use bcrypt.",
            }
        ]
    )
    completion = json.dumps({"choices": [{"message": {"content": reply}}]})
    monkeypatch.setenv("REPOSARTHI_API_KEY", "key")
    monkeypatch.setattr(llm, "_post", lambda *_a: (200, completion))

    code, out, err = audit(str(bad_repo))

    assert code == 0
    assert "LLM review enabled" in err
    assert "- **[critical] Weak hash**" in out
    assert "Static-only mode" not in out
    assert "**Score: 72/100 (Grade B)**" in out  # identical to the static-only score


def test_no_llm_flag_never_calls_the_network(
    bad_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[object] = []
    monkeypatch.setenv("REPOSARTHI_API_KEY", "key")
    monkeypatch.setattr(llm, "_post", lambda *a: calls.append(a) or (200, "{}"))

    code, _out, err = audit(str(bad_repo), "--no-llm")

    assert code == 0
    assert calls == []
    assert "static-only (--no-llm)" in err


def test_exclude_option_removes_demo_fixtures_from_the_audit(bad_repo: Path) -> None:
    write(bad_repo, "examples/leaky/.env", "TOKEN=fake\n")
    _code, plain, _err = audit(str(bad_repo), "--no-llm", "--format", "json")
    _code, excluded, err = audit(
        str(bad_repo), "--no-llm", "--format", "json", "-x", "examples"
    )

    assert "examples/leaky/.env" in plain
    assert "examples/leaky/.env" not in excluded
    assert "excluded: examples" in err


def test_exclude_option_is_repeatable_and_changes_the_score(bad_repo: Path) -> None:
    code, out, _err = audit(
        str(bad_repo), "--no-llm", "--format", "json", "--exclude", "data", "--exclude", "app.py"
    )
    payload = json.loads(out)

    assert code == 0
    ids = {item["check_id"] for item in payload["findings"]}
    assert "committed-db" not in ids
    assert payload["repository"]["total_files"] == 1  # only lib.py remains
