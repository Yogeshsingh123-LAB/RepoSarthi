# RepoDoctor — Project Decisions

## Project name
RepoDoctor

## Purpose
RepoDoctor is a Python CLI tool that audits a GitHub repository or local project folder for production readiness and produces a scored report.

## Project rules
- Target Python 3.11 or newer and use type hints everywhere.
- Every function must work; do not include placeholder or TODO code.
- Keep modules small and single-purpose; no file may exceed 300 lines.
- Ship pytest tests for every module in `tests/`, mirroring the module names.
- Ensure deterministic behavior: the same input repository always yields the same static findings and score.
- Never modify the audited repository. Clone remote repositories into a temporary directory and clean it up afterward.
- LLM features must degrade gracefully. Without an API key, run fully in static-only mode and state that in the report.
- Ask the user nothing; make reasonable decisions, record them in this file, and continue.

## Step 2 — models and collector

- **`gitinfo.py` split.** Git calls (remote detection, `git clone --depth 50`,
  read-only history stats) live in a separate `repodoctor/gitinfo.py` module so
  neither it nor `collector.py` approaches the 300-line limit. `collector.py`
  re-exports `is_remote_source` and wraps `GitError` into `CollectionError`.
- **Clone lifetime.** `collect(source)` keeps the temp clone alive (the returned
  snapshot's `temp_dir`) because later checks must read files from it.
  `collect_scoped(source)` is the context manager that removes it afterwards;
  the CLI uses `collect_scoped`, so clones are always cleaned up. `RepoSnapshot`
  gained an optional `temp_dir` field for this.
- **Clone cleanup on Windows.** `git` writes read-only pack files, so deletion
  clears the read-only bit via a `shutil.rmtree` error handler.
- **Remote detection.** `http://`, `https://`, `git@`, `ssh://`, `git://` and
  `file://` are treated as remotes (`file://` makes cloning testable offline).
  Anything else is a local path.
- **Relative paths.** `manifests` values and the `all_files`/`source_files`/
  `test_files` entries are paths relative to `snapshot.root` (join with `root`
  to read them). This keeps snapshots serializable and deterministic.
- **`source_files` exclude `test_files`**, so the two lists are disjoint and a
  later test-ratio check cannot double-count test code.
- **Root-level flags.** `has_readme`, `has_license`, `has_gitignore` and
  `has_docker` inspect the repository root only; a nested `docs/README.md` or
  `deploy/Dockerfile` does not count. CI detection follows the spec
  (`.github/workflows/*.yml|yaml`, `.gitlab-ci.yml`, root `ci.yml`) plus root
  `ci.yaml`.
- **Manifest precedence.** If a manifest name appears more than once, the
  shallowest copy wins (walk order visits parents first, then sorted names).
- **Git stats scope.** Stats are reported only when `root` is itself the git
  top level. Auditing a subfolder of a bigger repository reports all-`None`
  stats instead of incorrectly attributing the parent repository's history.
  A repository with no commits also reports all-`None` values, and any git
  failure (missing binary, timeout, non-zero exit) degrades to `None`
  per field. Git is always invoked without a shell with
  `GIT_TERMINAL_PROMPT=0`/`GIT_OPTIONAL_LOCKS=0`, so nothing is written or
  prompted.
- **Tests.** `tests/test_models.py`, `tests/test_collector.py` and
  `tests/test_gitinfo.py` mirror the modules; git-dependent fixtures live in
  `tests/conftest.py` and skip automatically when `git` is unavailable. Test
  trees are built in `tmp_path`, and one test asserts the audited folder is
  byte-for-byte untouched (sizes + mtimes) after collection.

