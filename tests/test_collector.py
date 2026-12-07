"""Tests for :mod:`reposarthi.collector`."""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from pathlib import Path

import pytest

from reposarthi.collector import CollectionError, collect, collect_scoped

CommitFile = Callable[..., None]


def write(root: Path, relative: str, text: str = "") -> Path:
    """Create ``relative`` under ``root`` with parent folders and return it."""
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


def snapshot_tree(root: Path) -> dict[str, tuple[int, int]]:
    """Map every file to (size, mtime_ns) so mutations can be detected."""
    return {
        path.relative_to(root).as_posix(): (path.stat().st_size, path.stat().st_mtime_ns)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


@pytest.mark.parametrize(
    "source",
    ["", "   "],
)
def test_collect_rejects_blank_source(source: str) -> None:
    with pytest.raises(CollectionError, match="empty"):
        collect(source)


def test_collect_rejects_missing_local_folder(tmp_path: Path) -> None:
    with pytest.raises(CollectionError, match="not found"):
        collect(str(tmp_path / "absent"))


def test_collect_counts_files_and_detects_languages(tmp_path: Path) -> None:
    write(tmp_path, "main.py")
    write(tmp_path, "pkg/util.py")
    write(tmp_path, "web/app.ts")
    write(tmp_path, "web/comp.tsx")
    write(tmp_path, "cmd/main.go")
    write(tmp_path, "README.md")
    write(tmp_path, "requirements.txt")

    snapshot = collect(str(tmp_path))

    assert snapshot.root == tmp_path.resolve()
    assert snapshot.total_files == 7
    assert snapshot.languages == {"Go": 1, "Python": 2, "TypeScript": 2}
    assert snapshot.temp_dir is None


def test_collect_detects_all_manifest_kinds(tmp_path: Path) -> None:
    for name in (
        "requirements.txt",
        "pyproject.toml",
        "setup.py",
        "package.json",
        "go.mod",
        "Cargo.toml",
        "pom.xml",
    ):
        write(tmp_path, name)

    snapshot = collect(str(tmp_path))

    assert snapshot.manifests == {
        "requirements.txt": Path("requirements.txt"),
        "pyproject.toml": Path("pyproject.toml"),
        "setup.py": Path("setup.py"),
        "package.json": Path("package.json"),
        "go.mod": Path("go.mod"),
        "Cargo.toml": Path("Cargo.toml"),
        "pom.xml": Path("pom.xml"),
    }


def test_manifests_prefer_shallowest_copy(tmp_path: Path) -> None:
    write(tmp_path, "package.json", "{}")
    write(tmp_path, "sub/package.json", "{}")
    write(tmp_path, "sub/deeper/go.mod", "module x")

    snapshot = collect(str(tmp_path))

    assert snapshot.manifests["package.json"] == Path("package.json")
    assert snapshot.manifests["go.mod"] == Path("sub/deeper/go.mod")


def test_collect_detects_test_files_and_excludes_them_from_sources(tmp_path: Path) -> None:
    write(tmp_path, "tests/test_alpha.py")
    write(tmp_path, "test_root.py")
    write(tmp_path, "pkg/foo_test.py")
    write(tmp_path, "pkg/tests/helper.py")
    write(tmp_path, "web/a.test.ts")
    write(tmp_path, "web/b.spec.ts")
    write(tmp_path, "go/x_test.go")
    write(tmp_path, "pkg/real.py")
    write(tmp_path, "testdata/sample.py")

    snapshot = collect(str(tmp_path))
    tests = {path.as_posix() for path in snapshot.test_files}
    sources = {path.as_posix() for path in snapshot.source_files}

    assert tests == {
        "tests/test_alpha.py",
        "test_root.py",
        "pkg/foo_test.py",
        "pkg/tests/helper.py",
        "web/a.test.ts",
        "web/b.spec.ts",
        "go/x_test.go",
    }
    assert sources == {"pkg/real.py", "testdata/sample.py"}
    assert tests.isdisjoint(sources)


def test_collect_skips_noise_directories(tmp_path: Path) -> None:
    for folder in (".git", "node_modules", "__pycache__", ".venv", "dist", "build"):
        write(tmp_path, f"{folder}/noise.py")
    write(tmp_path, "keep.py")

    snapshot = collect(str(tmp_path))

    assert snapshot.all_files == [Path("keep.py")]
    assert snapshot.total_files == 1
    assert snapshot.languages == {"Python": 1}


def test_all_files_are_relative_and_sorted(tmp_path: Path) -> None:
    for name in ("z.py", "a/b.ts", "m.md", "b.py"):
        write(tmp_path, name)

    snapshot = collect(str(tmp_path))

    assert all(not path.is_absolute() for path in snapshot.all_files)
    assert snapshot.all_files == [
        Path("a/b.ts"),
        Path("b.py"),
        Path("m.md"),
        Path("z.py"),
    ]
    assert snapshot.total_files == len(snapshot.all_files)


@pytest.mark.parametrize("readme", ["README.md", "readme.rst", "ReadMe.txt", "README"])
def test_detects_readme_variants(tmp_path: Path, readme: str) -> None:
    write(tmp_path, readme)
    assert collect(str(tmp_path)).has_readme is True


def test_ignores_nested_readme(tmp_path: Path) -> None:
    write(tmp_path, "docs/README.md")
    assert collect(str(tmp_path)).has_readme is False


@pytest.mark.parametrize("name", ["LICENSE", "LICENSE.md", "license.txt", "COPYING"])
def test_detects_license_variants(tmp_path: Path, name: str) -> None:
    write(tmp_path, name)
    assert collect(str(tmp_path)).has_license is True


def test_detects_gitignore(tmp_path: Path) -> None:
    write(tmp_path, ".gitignore")
    snapshot = collect(str(tmp_path))
    assert snapshot.has_gitignore is True
    assert snapshot.manifests == {}


@pytest.mark.parametrize(
    "name",
    ["Dockerfile", "Dockerfile.dev", "docker-compose.yml", "compose.yaml", "Containerfile"],
)
def test_detects_docker_variants(tmp_path: Path, name: str) -> None:
    write(tmp_path, name)
    assert collect(str(tmp_path)).has_docker is True


def test_ignores_nested_dockerfile(tmp_path: Path) -> None:
    write(tmp_path, "deploy/Dockerfile")
    assert collect(str(tmp_path)).has_docker is False


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        ([".github/workflows/ci.yml"], True),
        ([".github/workflows/build.yaml"], True),
        ([".github/workflows/notes.txt"], False),
        ([".github/workflows/nested/ci.yml"], False),
        ([".gitlab-ci.yml"], True),
        (["ci.yml"], True),
        (["ci.yaml"], True),
        (["Jenkinsfile"], False),
        ([], False),
    ],
)
def test_detects_ci(tmp_path: Path, files: list[str], expected: bool) -> None:
    for name in files:
        write(tmp_path, name)
    assert collect(str(tmp_path)).has_ci is expected


def test_git_stats_are_none_without_git_repo(tmp_path: Path) -> None:
    write(tmp_path, "main.py")
    snapshot = collect(str(tmp_path))
    assert snapshot.git_stats == {
        "commits": None,
        "contributors": None,
        "last_commit_date": None,
    }


def test_collect_never_writes_to_the_audited_folder(tmp_path: Path) -> None:
    write(tmp_path, "app.py", "print('hi')\n")
    write(tmp_path, "README.md", "# demo\n")
    before = snapshot_tree(tmp_path)

    first = collect(str(tmp_path))
    second = collect(str(tmp_path))

    assert snapshot_tree(tmp_path) == before
    assert first == second


def test_collect_scoped_clones_remote_and_cleans_up(
    git_repo: Path, commit: CommitFile
) -> None:
    commit("main.py")

    with collect_scoped(git_repo.as_uri()) as snapshot:
        clone_dir = snapshot.temp_dir
        assert clone_dir is not None
        assert clone_dir.exists()
        # Resolve both sides: Windows CI reports TEMP as an 8.3 short path (RUNNER~1).
        assert clone_dir.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
        assert snapshot.root == clone_dir / "repo"
        assert snapshot.all_files == [Path("main.py")]
        assert snapshot.git_stats["commits"] == 1
        assert snapshot.git_stats["contributors"] == 1

    assert not clone_dir.exists()


def test_clone_failure_raises_collection_error(tmp_path: Path) -> None:
    with pytest.raises(CollectionError, match="git clone failed"):
        collect((tmp_path / "missing-origin").as_uri())


def test_exclude_removes_paths_from_every_view(tmp_path: Path) -> None:
    write(tmp_path, "app.py")
    write(tmp_path, "examples/demo/.env", "TOKEN=x\n")
    write(tmp_path, "examples/demo/data.db")
    write(tmp_path, "examples/demo/main.py")
    write(tmp_path, "notes.log")

    snapshot = collect(str(tmp_path), exclude=["examples", "*.log"])

    assert snapshot.all_files == [Path("app.py")]
    assert snapshot.total_files == 1
    assert snapshot.languages == {"Python": 1}
    assert snapshot.source_files == [Path("app.py")]


def test_exclude_does_not_hide_root_level_flags(tmp_path: Path) -> None:
    write(tmp_path, "README.md")
    write(tmp_path, "LICENSE")

    snapshot = collect(str(tmp_path), exclude=["docs"])

    assert snapshot.has_readme is True
    assert snapshot.has_license is True


def test_exclude_defaults_to_nothing(tmp_path: Path) -> None:
    write(tmp_path, "examples/a.py")
    assert collect(str(tmp_path)).all_files == [Path("examples/a.py")]
