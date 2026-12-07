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

## Step 3 — checks

- **Module split.** `checks.py` holds all 15 rules; the registry machinery
  (`check` decorator, `RegisteredCheck`, `registered_checks`, `run_all_checks`)
  lives in `check_registry.py` and is re-exported from `checks.py`, keeping both
  files well under 300 lines. Callers only need `repodoctor.checks`.
- **Decorator shape.** Each rule body returns `(evidence, path)` pairs and the
  decorator binds the fixed metadata (check id, category, severity, title,
  suggestion). The registered functions still take a `RepoSnapshot` and return
  `list[Finding]`, as required.
- **Failure isolation.** `run_all_checks` catches `Exception` per check and
  emits an `info` finding (title "Check failed to run: <id>", evidence limited
  to `type: message`, truncated to 200 chars). Other checks always run.
- **Determinism.** Findings follow registry declaration order; per-check lists
  are sorted by path, so two runs over the same tree are identical. This is
  covered by tests.
- **Secrets stay out of the report.** `secret-pattern` findings name only the
  pattern type and file path; matched values are never stored in the `Finding`.
  Files of 1 MiB or larger and files with NUL bytes in the first 8 KiB are
  skipped.
- **Own fixtures assemble fake secrets at runtime.** Test files build
  credential-shaped strings by concatenation so this repository does not commit
  literal credential patterns; dogfooding then reports only real findings.
- **requirements.txt scope.** The shallowest `requirements.txt` is audited.
  Lines that are blank, start with `#`, or start with `-` (options, `-r`, `-e`)
  are skipped; any other line lacking `==`, `>=`, `<=`, or `~=` counts as
  unpinned. The finding reports the total and the first five offending lines.
- **Docker rule** uses the snapshot's `has_docker` flag, so `Containerfile` and
  `compose.yaml` also satisfy it (slightly broader than the stated rule).
- **`nested-duplicate` needs the real project name.** Remote clones are now
  cloned into `<tempdir>/<repository-name>` (name derived from the URL), so
  `root.name` is meaningful for clones too, not a random temp name.
- **Root-level rules** (`root-clutter`) count only files directly in the project
  root; nested Markdown does not count. README line count is computed on the
  `readme`-prefixed file at the root.

## Step 4 — scoring

- **Category scores are floats rounded to two decimals.** The spec's percentages
  do not always land on integers (a Docs minor costs `15 × 0.08 = 1.2`), so
  per-category points keep fractional values, rounded to 2 dp to avoid float
  noise leaking into reports.
- **Total near half points rounds up.** The total is
  `floor(sum + 0.5)` clamped to 0-100, then converted to `int`. Half-up was
  chosen over Python's banker's rounding so a score reads the way a human
  expects, and so grade boundaries (85/70/55/40) are stable.
- **The grade comes from the rounded integer total**, not the raw float sum,
  which keeps the displayed score and the displayed grade consistent.
- **Deductions stack and are floored per category**, never below zero. A
  category can therefore be exhausted without affecting other categories.
- **Unknown categories are ignored.** Findings in categories outside the weight
  table (for example internal diagnostics) deduct nothing but are still kept in
  the findings list for reporting.
- **`info` findings cost nothing** (including the `info` finding emitted when a
  check crashes), so a broken check cannot silently lower the score.
- **Purity.** `score` accepts any iterable of findings, performs no I/O, and
  returns a frozen `ScoreResult`; repeated calls with equal findings are equal
  by value.

## Step 5 — report

- **Markdown is ASCII-only.** The title uses `# RepoDoctor Report - <name>` with
  a plain hyphen (matching the spec text) because Windows consoles default to
  cp1252 and an em dash renders as mojibake when redirected. Report files are
  written as UTF-8 regardless.
- **Finding line shape.** `- **[severity] title** - evidence (path) ->
  Suggestion: ...`. The parenthesised path is omitted when a finding has no
  path, so the line always parses the same way. No trailing period is added.
- **Grouping and ordering.** Findings are grouped by category in scoring-weight
  order (Tests, Security, Docs, CICD, Hygiene, Dependencies); categories with no
  findings are skipped; unknown categories such as `Internal` are appended
  alphabetically so nothing is dropped. Within a group, findings sort
  critical → major → minor → info, then by category weight, check id, path, and
  title, which makes output byte-stable.
- **Top fixes tie-break.** `Top fixes` takes the five best findings by severity;
  equal severities are ordered by category weight (so a Security critical is
  listed before a Docs critical). With no findings the section says
  "No fixes required."
- **Static-only detection.** A finding counts as LLM-assisted when its category
  is `LLM` (case-insensitive) or its check id starts with `llm.`. With none
  present, the footer carries the "Static-only mode" note and JSON sets
  `static_only: true`; the future `llm` module must use that convention.
- **JSON timestamp.** `render_json` accepts an optional keyword-only
  `generated_at` for deterministic tests; production calls default to the
  current UTC time. Timestamps are formatted `YYYY-MM-DDTHH:MM:SSZ`, and a naive
  datetime is treated as UTC. Keys are sorted and the output is UTF-8, so the
  same inputs plus the same timestamp produce identical bytes.
- **Badge colours** are exposed as `badge_color(total)` and tested at every
  boundary (85/70/55/40).




