"""Tests for the bundled ``examples/bad-repo`` demo project and ``demo.sh``."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from repodoctor.cli import app

REPO_ROOT = Path(__file__).resolve().parent.parent
BAD_REPO = REPO_ROOT / "examples" / "bad-repo"

runner = CliRunner()

pytestmark = pytest.mark.skipif(
    not BAD_REPO.is_dir(), reason="examples/ is not part of this checkout"
)


@pytest.fixture(autouse=True)
def no_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("REPODOCTOR_API_KEY", raising=False)


def test_bad_repo_has_exactly_the_documented_flaws() -> None:
    names = {p.relative_to(BAD_REPO).as_posix() for p in BAD_REPO.rglob("*") if p.is_file()}

    assert names == {".env", "app.py", "data/app.db"}
    assert not any(name.lower().startswith("readme") for name in names)
    assert not any("test" in name.lower() for name in names)


def test_bad_repo_env_contains_only_fake_values() -> None:
    text = (BAD_REPO / ".env").read_text(encoding="utf-8")
    assert "fake" in text.lower()


def test_bad_repo_report_is_stable_and_matches_the_documented_score() -> None:
    first = runner.invoke(app, ["audit", str(BAD_REPO), "--no-llm"])
    second = runner.invoke(app, ["audit", str(BAD_REPO), "--no-llm"])

    assert first.exit_code == 0
    assert first.stdout == second.stdout
    out = first.stdout
    assert "**Score: 62/100 (Grade C)**" in out
    assert "| Tests | 15 | 25 |" in out
    assert "| Security | 15 | 25 |" in out
    assert "| Docs | 6 | 15 |" in out
    assert "| Hygiene | 5.2 | 10 |" in out
    assert "- **[critical] Environment file committed to the repository**" in out
    assert "- **[critical] Database file committed to the repository**" in out
    assert "- **[critical] No README at repository root**" in out
    assert "- **[critical] No automated tests found**" in out


def test_bad_repo_trips_a_ci_gate() -> None:
    result = runner.invoke(app, ["audit", str(BAD_REPO), "--no-llm", "--min-grade", "B"])
    assert result.exit_code == 1


def test_auditing_the_example_does_not_modify_it() -> None:
    def tree() -> dict[str, tuple[int, int]]:
        return {
            p.relative_to(BAD_REPO).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns)
            for p in BAD_REPO.rglob("*")
            if p.is_file()
        }

    before = tree()
    runner.invoke(app, ["audit", str(BAD_REPO), "--no-llm"])
    assert tree() == before


def test_python_dash_m_entry_point_works() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "repodoctor", "--version"],
        capture_output=True,
        text=True,
        check=True,
        cwd=REPO_ROOT,
    )
    assert result.stdout.strip() == "repodoctor 0.1.0"


def test_demo_script_is_lf_and_has_a_shebang() -> None:
    data = (REPO_ROOT / "demo.sh").read_bytes()
    assert data.startswith(b"#!/usr/bin/env bash\n")
    assert b"\r" not in data


def _bash_that_runs_this_python() -> tuple[str, str] | None:
    """Find a bash able to execute the interpreter running the tests.

    On Windows the first ``bash`` on PATH is often the WSL launcher, which cannot
    run a Windows ``python.exe``; Git Bash can. Returns ``(bash, python)`` using
    forward slashes, or ``None`` when no candidate works.
    """
    python = Path(sys.executable).as_posix()
    candidates = [
        r"C:\Program Files\Git\bin\bash.exe",
        r"C:\Program Files\Git\usr\bin\bash.exe",
        shutil.which("bash"),
    ]
    for bash in candidates:
        if not bash or not Path(bash).exists():
            continue
        probe = subprocess.run(
            [bash, "-c", f'"{python}" --version'],
            capture_output=True,
            text=True,
            check=False,
        )
        if probe.returncode == 0:
            return bash, python
    return None


def test_demo_script_prints_the_report() -> None:
    found = _bash_that_runs_this_python()
    if found is None:
        pytest.skip("no bash that can run this Python interpreter")
    bash, python = found

    result = subprocess.run(
        [bash, "demo.sh", python],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=REPO_ROOT,
        env={**os.environ, "REPODOCTOR_API_KEY": ""},
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "# RepoDoctor Report - bad-repo" in result.stdout
    assert "**Score: 62/100 (Grade C)**" in result.stdout
    assert "Static-only mode" in result.stdout


def test_makefile_declares_the_three_targets() -> None:
    text = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    for target in ("test:", "build:", "demo:"):
        assert f"\n{target}\n" in text
    assert ".PHONY: test build demo" in text
    assert "\t$(PYTHON) -m pytest" in text
    assert "\t$(PYTHON) -m build" in text
