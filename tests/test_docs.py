"""Guards that keep the documentation in step with the code."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

import reposarthi
from reposarthi.checks import registered_checks
from reposarthi.scoring import CATEGORY_WEIGHTS

REPO_ROOT = Path(__file__).resolve().parent.parent
DOCS = REPO_ROOT / "docs"

pytestmark = pytest.mark.skipif(
    not (DOCS / "CHECKS.md").is_file(), reason="docs/ is not part of this checkout"
)

DOC_FILES = [
    "README.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "CHANGELOG.md",
    "docs/ARCHITECTURE.md",
    "docs/CHECKS.md",
]

_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
_ROW = re.compile(r"^\| `([a-z-]+)` \| (\w+) \| (\w+) \|", re.MULTILINE)


def _read(name: str) -> str:
    return (REPO_ROOT / name).read_text(encoding="utf-8")


def test_checks_doc_lists_every_registered_check_with_its_real_metadata() -> None:
    documented = {check_id: (cat, sev) for check_id, cat, sev in _ROW.findall(_read("docs/CHECKS.md"))}

    from reposarthi.models import RepoSnapshot  # noqa: F401  (import keeps the registry loaded)

    registered = {entry.check_id: entry for entry in registered_checks()}
    assert set(documented) == set(registered)
    for check_id, entry in registered.items():
        assert documented[check_id][0] == entry.category, check_id


def test_documented_severities_match_what_the_checks_emit(clean_project: Path) -> None:
    # Break the clean project one rule at a time through the real pipeline.
    from reposarthi.checks import run_all_checks
    from reposarthi.collector import collect

    (clean_project / "README.md").unlink()
    (clean_project / "LICENSE").unlink()
    (clean_project / ".gitignore").unlink()
    (clean_project / "Dockerfile").unlink()
    (clean_project / "tmp").mkdir()
    (clean_project / "tmp" / "x.txt").write_text("x", encoding="utf-8")
    (clean_project / ".env").write_text("A=1\n", encoding="utf-8")
    (clean_project / "data.db").write_bytes(b"\x00")

    findings = {f.check_id: f.severity for f in run_all_checks(collect(str(clean_project)))}
    documented = {cid: sev for cid, _cat, sev in _ROW.findall(_read("docs/CHECKS.md"))}

    assert findings  # sanity: something fired
    for check_id, severity in findings.items():
        assert documented[check_id] == severity, check_id


def test_checks_doc_count_matches_the_registry() -> None:
    assert len(registered_checks()) == 16
    assert "16 deterministic static checks" in _read("docs/CHECKS.md")
    assert "16 deterministic checks" in _read("README.md")


@pytest.mark.parametrize("name", DOC_FILES)
def test_relative_links_resolve(name: str) -> None:
    base = (REPO_ROOT / name).parent
    missing: list[str] = []
    for target in _LINK.findall(_read(name)):
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        path = target.split("#", 1)[0]
        if path and not (base / path).exists():
            missing.append(target)
    assert missing == []


def test_readme_documents_every_category_weight() -> None:
    readme = _read("README.md")
    for category, weight in CATEGORY_WEIGHTS.items():
        assert re.search(rf"\*\*{category}\*\* \| {weight} \|", readme), category


def test_readme_documents_every_cli_option_and_env_var() -> None:
    readme = _read("README.md")
    for option in ("--format", "--out", "--no-llm", "--min-grade", "--exclude", "--version"):
        assert option in readme
    for variable in ("REPOSARTHI_API_KEY", "REPOSARTHI_BASE_URL", "REPOSARTHI_MODEL"):
        assert variable in readme


def test_readme_does_not_claim_the_package_is_published() -> None:
    readme = _read("README.md")
    assert "not on PyPI yet" in readme
    assert "Published on PyPI | Not yet" in readme


def test_docs_match_the_ci_docker_job() -> None:
    workflow = _read(".github/workflows/ci.yml")
    readme = _read("README.md")
    assert "docker build -t reposarthi ." in workflow
    assert "not been built in CI" not in readme
    assert "- **docker** -" in readme
    assert "not built in CI" not in _read("CHANGELOG.md")


def test_changelog_and_package_version_agree() -> None:
    pyproject = tomllib.loads(_read("pyproject.toml"))
    assert pyproject["project"]["dynamic"] == ["version"]
    assert reposarthi.__version__ == "0.1.0"
    assert f"## [{reposarthi.__version__}]" in _read("CHANGELOG.md")


def test_every_module_has_a_matching_test_file() -> None:
    package = REPO_ROOT / "reposarthi"
    missing = [
        module.name
        for module in sorted(package.glob("*.py"))
        if module.name not in {"__init__.py", "__main__.py"}
        and not (REPO_ROOT / "tests" / f"test_{module.stem}.py").exists()
    ]
    assert missing == []


def test_no_python_file_exceeds_the_300_line_limit() -> None:
    too_long = [
        f"{path.relative_to(REPO_ROOT).as_posix()} ({len(path.read_text(encoding='utf-8').splitlines())})"
        for folder in ("reposarthi", "tests")
        for path in sorted((REPO_ROOT / folder).glob("*.py"))
        if len(path.read_text(encoding="utf-8").splitlines()) > 300
    ]
    assert too_long == []


def test_github_templates_exist() -> None:
    for name in (
        ".github/ISSUE_TEMPLATE/bug_report.md",
        ".github/ISSUE_TEMPLATE/feature_request.md",
        ".github/pull_request_template.md",
    ):
        assert (REPO_ROOT / name).is_file(), name


def test_readme_comparison_and_test_file_rule_are_documented() -> None:
    readme = _read("README.md")
    assert "### Tested on real projects" in readme
    assert "secret-pattern-test" in readme
    assert "secret-pattern-test" in _read("docs/CHECKS.md")
    for repo in ("Watershed-Insight", "BidZee", "VidyutFlow", "CredBridge"):
        assert repo in readme
    # The published table must not carry file paths, line numbers, or secret values.
    table = readme.split("### Tested on real projects", 1)[1].split("#### Why test files", 1)[0]
    assert "AdminLendersPage" not in table
    assert ".tsx" not in table and "run.bat" not in table
