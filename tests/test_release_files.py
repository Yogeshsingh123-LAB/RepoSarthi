"""Guards for the release files: packaging metadata, CI workflow, and Dockerfile."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent

pytestmark = pytest.mark.skipif(
    not (REPO_ROOT / "pyproject.toml").is_file(), reason="not running from a checkout"
)


@pytest.fixture(scope="module")
def pyproject() -> dict:
    return tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_package_is_named_reposarthi(pyproject: dict) -> None:
    assert pyproject["project"]["name"] == "reposarthi"
    assert pyproject["project"]["scripts"] == {"reposarthi": "reposarthi.cli:main"}
    assert (REPO_ROOT / "reposarthi" / "__init__.py").is_file()
    assert not (REPO_ROOT / "repodoctor").exists()


def test_old_product_name_is_gone_from_tracked_text() -> None:
    offenders: list[str] = []
    suffixes = {".py", ".md", ".toml", ".sh", ".yml", ".yaml", ".env"}
    skip = {".git", ".venv", "dist", "__pycache__", ".pytest_cache", "deskmate-lite"}
    for path in REPO_ROOT.rglob("*"):
        if not path.is_file() or skip & set(path.relative_to(REPO_ROOT).parts):
            continue
        if path.suffix not in suffixes and path.name not in {"Makefile", "Dockerfile"}:
            continue
        if path.name == "test_release_files.py":
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if path.name == "DECISIONS.md":
            # The rename notes legitimately name the old product, but only there.
            text = text.split("## Step 9", 1)[0]
        if "repodoctor" in text.lower():
            offenders.append(path.relative_to(REPO_ROOT).as_posix())
    assert offenders == []


def test_dev_extras_include_everything_the_makefile_needs(pyproject: dict) -> None:
    dev = " ".join(pyproject["project"]["optional-dependencies"]["dev"])
    assert "pytest" in dev
    assert "build" in dev  # `make build` runs `python -m build`


def test_project_urls_point_at_the_github_repository(pyproject: dict) -> None:
    urls = pyproject["project"]["urls"]
    assert urls["Source"] == "https://github.com/Yogeshsingh123-LAB/RepoSarthi"


def test_ci_workflow_runs_tests_and_dogfoods_the_tool() -> None:
    text = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "python -m pytest" in text
    assert "reposarthi audit . --no-llm --exclude examples --min-grade B" in text
    assert "python -m build" in text
    assert "docker build -t reposarthi ." in text  # the Dockerfile is exercised in CI


def test_dockerfile_installs_and_exposes_the_cli() -> None:
    text = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "pip install" in text
    assert 'ENTRYPOINT ["reposarthi"]' in text
    assert "git" in text  # needed to audit GitHub URLs


def test_the_project_passes_its_own_ci_gate() -> None:
    from typer.testing import CliRunner

    from reposarthi.cli import app

    result = CliRunner().invoke(
        app, ["audit", str(REPO_ROOT), "--no-llm", "--exclude", "examples", "--min-grade", "B", "-x", "deskmate-lite", "-x", "main.py", "-x", "tasks.py", "-x", "test_tasks.py"]
    )
    assert result.exit_code == 0, result.stderr
