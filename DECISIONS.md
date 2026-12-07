# RepoSarthi — Project Decisions

## Project name
RepoSarthi

## Purpose
RepoSarthi is a Python CLI tool that audits a GitHub repository or local project folder for production readiness and produces a scored report.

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
  read-only history stats) live in a separate `reposarthi/gitinfo.py` module so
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
  files well under 300 lines. Callers only need `reposarthi.checks`.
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

- **Markdown is ASCII-only.** The title uses `# RepoSarthi Report - <name>` with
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

## Step 6 — LLM client and agents

- **LLM marker changed to `llm-` check ids.** The spec's check ids are
  `llm-<reviewer>-<slug>`, so `models.is_llm_finding()` (prefix `llm-`) is now
  the single definition of "LLM-derived". It replaces the step-5 guess
  (category `LLM` / prefix `llm.`) in `report.py`, which drives the static-only
  footer and JSON `static_only` flag. Reviewers use the *normal* categories
  (Security, Tests, Architecture), as specified.
- **Single network seam.** `llm._post(url, headers, data) -> (status, body)` is
  the only function that touches the network; tests monkeypatch it. A separate
  group of tests also drives the real `urllib` path against a throwaway local
  HTTP server (the same shape as Ollama at `http://localhost:11434/v1`), so the
  transport is exercised for real, not only mocked.
- **`LLMUnavailable` covers more than the spec lists.** Besides a missing key,
  network errors and non-200 statuses, it is also raised for a malformed
  completion body and for a non-http(s) base URL (which also prevents
  `urllib` from opening `file://` URLs). Error messages never include the key.
- **`is_configured()`** lets callers skip LLM work without exceptions. Config is
  read from the environment at call time, never cached.
- **Secrets never leave the machine.** Before file contents go into a prompt,
  `secrets.redact()` replaces anything matching the three secret patterns with
  `[REDACTED <kind>]`. File contents are also framed as untrusted data in the
  system prompt to blunt prompt injection from audited repositories.
- **Parsing is defensive and bounded.** `agent_parse.py` accepts a fenced
  block, a bare array, an array embedded in prose, or `{"findings": [...]}`;
  anything else returns `[]`. Unknown severities become `info`; items without a
  title are dropped; text fields are whitespace-collapsed and truncated; and a
  `path` the model invents (not among the files we sent) is set to `None`.
  The check id is always rebuilt as `llm-<reviewer>-<slug>` so a model cannot
  impersonate a static check id.
- **Planner details.** `plan_files` considers source files and manifests only
  (never tests or lockfiles), orders manifests, then entry points
  (`main.py`, `app.py`, `cli.py`, `index.js`, `main.go`, ...), then the rest by
  size descending with path as tie-break (deterministic). "Over 2000 lines"
  means more than 2000. A file too big for the *remaining* budget is skipped and
  smaller ones still fit, so the budget is used as fully as possible; the total
  never exceeds `budget_chars`.
- **`synthesise` ordering.** Static findings come first and are never changed.
  LLM duplicates match on `(path, title)` after case/whitespace normalisation,
  also against each other. The cap of 30 keeps the most severe LLM findings
  (stable within a severity).
- **`run_agents` degradation.** Returns `[]` without any network call when no
  key is configured; a failure in one reviewer (network, HTTP, bad body) skips
  only that reviewer. It does not raise.
- **Scoring is unchanged by LLM output.** `scoring.score` still applies to any
  finding in a weighted category, so the CLI must score the **static** findings
  only to keep the score deterministic (LLM findings are advisory and shown
  separately). `Architecture` is not a weighted category, so it never affects
  the score regardless.
- **Test split.** `tests/test_agents.py` covers reviewers and `run_agents`;
  `tests/test_agents_plan.py` covers `plan_files` and `synthesise`, keeping both
  under the 300-line limit.

## Step 7 — CLI

- **Exit codes.** `0` success; `1` only for the `--min-grade` gate; `2` for bad
  input (missing folder, failed clone, unwritable or forbidden `--out`, invalid
  `--format`/`--min-grade`). Typer's own usage errors also exit 2, so scripts
  can treat "2" uniformly as "could not run the audit".
- **Report still printed when the gate fails.** The gate only changes the exit
  code, so CI logs keep the full report. On exit 2 nothing is written to stdout.
- **Score comes from static findings only; LLM findings are appended.**
  `score(static)` is computed before `synthesise`, so the same repository always
  gets the same score whether or not an LLM is configured. The Markdown/JSON
  show the synthesised list (static first, then LLM findings).
- **LLM mode is decided in one place** (`_llm_stage`): `--no-llm` wins even when
  a key is set (no network call is made); no key means static-only; otherwise
  the reviewers run. The stderr summary states which mode was used. A reviewer
  failure never fails the audit.
- **`--min-grade` is case-insensitive** (`b` == `B`) and validated to A-F.
  "Below" means later in `A B C D F`; the gate passes when the grade equals the
  minimum.
- **`--out` safety.** The report is never written inside the audited project:
  a path equal to or under the audited root is refused (exit 2) before any file
  is created, upholding "the tool NEVER modifies the audited repo". Parent
  directories of an allowed target are created. Files are written as UTF-8 with
  `\n` newlines on every platform.
- **Progress summary** is one rich line on stderr
  (`<repo>: N static finding(s), M LLM finding(s) | score X/100 (Grade G) |
  <mode>`), printed after the report so stdout stays clean and pipe-friendly.
  Rich markup in repo names and error text is escaped.
- **Temp clones are always removed**, including when rendering or `--out` fails,
  because the whole run lives inside `collect_scoped`.
- **Stdout encoding.** If stdout cannot encode a character (legacy Windows
  code pages), unencodable characters are replaced rather than crashing.
- **Known cosmetic quirk.** On Windows, piping `reposarthi --help` into a
  command that closes the pipe early (e.g. `Select-Object -First N`) makes rich
  raise on the broken pipe while printing the help panel. Normal runs, file
  redirection, and the audit report path are unaffected, so this was left alone.
- **Tests (CLI).** `tests/test_cli.py` is the integration suite (typer `CliRunner`,
  fixtures built in `tmp_path`, fake HTTP transport for the LLM path);
  `tests/test_smoke.py` now checks help output and the missing-argument error.





## Step 8 — release prep

- **Version stays 0.1.0** (single source: `reposarthi/__init__.py`, read by
  hatchling). Nothing was bumped. A `--version` flag and `python -m reposarthi`
  (`__main__.py`) were added so the installed wheel can be smoke-tested.
- **`pip install reposarthi` is not yet live.** The name was free on PyPI when
  checked (HTTP 404 on the JSON API) but nothing has been published; the README
  documents the install command as the intended path and also gives the
  editable-install route. Publishing is left to the owner.
- **Packaging.** `python -m build` produces the sdist and a pure-Python wheel;
  `twine check` passes on both. The sdist uses an explicit allow-list
  (`reposarthi/`, `tests/`, `examples/`, `demo.sh`, `Makefile`, docs, license,
  `pyproject.toml`) because this working folder also holds unrelated sibling
  files (`deskmate-lite/`, `main.py`, `tasks.py`, `test_tasks.py`) that the
  default hatchling sdist had swept in. The wheel contains only the package and
  was installed into a fresh venv and run from there.
- **No repository URL in the metadata.** None was provided, so none was
  invented; add `[project.urls]` once the GitHub repository exists.
- **Demo project.** `examples/bad-repo/` has exactly four flaws by design: no
  README, a committed `.env` with obviously fake values, a committed real
  (8 KiB) SQLite file, and no tests. The root `.gitignore` ignores `.env`
  everywhere except that one path (`!examples/bad-repo/.env`); `.gitattributes`
  marks the database as binary.
- **Demo output is pinned by tests.** `tests/test_examples.py` asserts the
  demo's exact score (62/100, grade C), its four critical findings, that it
  trips a `--min-grade B` gate, that auditing it changes nothing on disk, and
  that `demo.sh` runs end to end.
- **`demo.sh` / `Makefile`.** `demo.sh` takes an optional interpreter argument
  (default `$PYTHON`, then `python`) and forces LF endings via
  `.gitattributes` so it runs under `core.autocrlf=true`. The Makefile has the
  requested `test`, `build`, `demo` targets, all overridable with
  `make PYTHON=...`. On this Windows machine there is no GNU `make`; targets
  were exercised with MinGW's `mingw32-make` and Git Bash.
- **The demo test picks a working bash.** On Windows the first `bash` on PATH is
  the WSL launcher, which cannot execute a Windows `python.exe`, so the test
  probes Git Bash first and skips (rather than fails) if no bash can run the
  interpreter.
- **README example is real.** The category table comes from running the tool on
  a clean `git checkout-index` export of the committed files (not the working
  folder, which also holds the unrelated `deskmate-lite/` project). The deductions
  it shows are explained in the README: the demo project's deliberate flaws plus
  the missing CI/Docker files.
- **Provider table honesty.** Groq (`https://api.groq.com/openai/v1`) and Ollama
  (`http://localhost:11434/v1`) base URLs were checked against their docs. The
  Gemini and Arena rows could not be verified (docs redirected to a login page;
  web search was unavailable), and the README says so instead of presenting
  them as confirmed.
## Step 9 — rename to RepoSarthi and review fixes

- **Rename.** The product, package, CLI and environment variables are now
  **RepoSarthi** / `reposarthi` / `REPOSARTHI_API_KEY`, `REPOSARTHI_BASE_URL`,
  `REPOSARTHI_MODEL`, matching the GitHub repository
  (`Yogeshsingh123-LAB/RepoSarthi`). The pass was one scripted find/replace
  over tracked text files (`RepoDoctor`/`repodoctor`/`REPODOCTOR`) plus
  `git mv repodoctor reposarthi`, so history is preserved. A test
  (`tests/test_release_files.py`) fails if the old name reappears anywhere in
  tracked text.
- **Earlier entries were rewritten by that replace.** The step 1-8 notes above
  now say "RepoSarthi"/`reposarthi` even though they were written when the
  tool was called RepoDoctor. The decisions themselves are unchanged. Commits
  `step 1` to `step 8` in git history still show the old name in their diffs.
- **Breaking change for existing installs.** Anyone who set `REPODOCTOR_*`
  variables must rename them; there is deliberately no fallback to the old
  names, because the old name belongs to another project.
- **PyPI name.** `reposarthi` returned 404 on the PyPI JSON API when checked, so
  it appears to be free. Nothing is published yet. `pyproject.toml` now has
  `[project.urls]` pointing at the GitHub repository.
- **`make build` fixed.** The `dev` extra now includes `build` and `twine`
  (previously only `pytest`), so `pip install -e ".[dev]"` followed by
  `make build` works from a clean environment.
- **CI.** `.github/workflows/ci.yml` runs the tests on Linux and Windows
  (Python 3.11 and 3.12), builds the sdist and wheel with `twine check`, and
  runs a dogfood job: `reposarthi audit . --no-llm --exclude examples
  --min-grade B`. This workflow has **not been executed on GitHub yet**; the
  same commands were run locally against a clean export of the committed files.
- **Dockerfile.** Added (python:3.12-slim, installs git for URL audits, entrypoint
  `reposarthi`). **Docker is not installed on this machine, so the image was
  never built or run**; it is intentionally minimal and should be verified with
  `docker build` before relying on it. It also satisfies the tool's own
  "Dockerfile present" check.
- **`--exclude` / `-x` (repeatable).** Paths or globs are removed during the
  tree walk (`reposarthi/excludes.py`), so excluded files reach no check,
  including the secret scan. A pattern matches the path itself, anything beneath
  it, or a glob against the path or any ancestor directory (`*` also matches
  `/`). Root-level flags (README, LICENSE, `.gitignore`, Docker, CI) are still
  read from the real root, so `--exclude` cannot hide a missing README. The
  stderr summary lists active exclusions so a score is never silently narrowed.
  Determinism is preserved: the same arguments give the same score.
- **Self-audit numbers.** With `--exclude examples` the project scores
  100/100 (A); without it, 86/100 because of the deliberate fake `.env` and
  `.db` in `examples/bad-repo/`. The README states both.
- **`nested-duplicate` upgraded** (`reposarthi/nested.py`, also unblocks
  `checks.py` which dropped to 267 lines). It keeps the original same-name
  signal and adds a "mirrored layout" signal: a top-level directory that has
  both a README and a manifest and shares at least 3 entries (and at least half
  of its own entries) with the project root. That catches a copy under a
  different name (the CredBridge case from the review) while leaving monorepo
  siblings such as `frontend/` + `backend/` alone, which share nothing with the
  root. Limits: a renamed copy that was heavily edited, or one with fewer than
  three shared top-level entries, is still missed. This is a heuristic, not
  proof.
- **Not done.** Per the review, no live scan of CredBridge or other third-party
  repos was run here. The `main.py`/`tasks.py`/`deskmate-lite` files in the
  working folder remain untracked and unrelated.
## Step 10 — CI fix and repository documentation

- **Windows CI failure, root cause.** The first GitHub run passed on Linux, build
  and the dogfood job but failed both Windows test jobs. The cause was a test, not
  the tool: `test_collect_scoped_clones_remote_and_cleans_up` compared the clone
  directory with `tempfile.gettempdir().resolve()`, and GitHub's Windows runners
  report `TEMP` as an 8.3 short path (`C:\Users\RUNNER~1\...`). The log itself
  needs admin rights to download, so the diagnosis came from the job annotations
  plus reproducing the same condition locally (setting `TEMP` to a short path
  made the same test fail), then resolving both sides of the comparison. The fix
  was verified locally under a short `TEMP`; it is confirmed on GitHub only if the
  next CI run is green.
- **Documentation is modelled on the owner's other repositories** (CredBridge and
  VidyutFlow READMEs, read from GitHub): a one-line pitch, a status table with an
  honest "Built / Limited / Not yet" column, a contents list, a Mermaid
  architecture diagram, a repository-structure tree, quick start, a documentation
  index, and an explicit limitations section. Their emoji headings and
  hackathon-specific sections were deliberately not copied: this is a developer
  tool, and the README stays ASCII-friendly like the report output.
- **Honesty over polish.** The README says the package is not on PyPI, that the
  Dockerfile is not built in CI, that Gemini/Arena settings are unverified, and
  that several checks are heuristics. A test fails if the README claims otherwise.
  The README badge shows the real self-audit score (100/100 with `examples`
  excluded).
- **New files.** `docs/ARCHITECTURE.md`, `docs/CHECKS.md`, `CHANGELOG.md`,
  `CONTRIBUTING.md`, `SECURITY.md`, issue templates (bug, feature), and a pull
  request template. `SECURITY.md` documents what data leaves the machine in LLM
  mode and says plainly that pattern-based redaction is not a guarantee. It asks for
  private vulnerability reporting via GitHub; that feature must be enabled in the
  repository settings, which this session cannot do.
- **CI badge** in the README points at `ci.yml` on `main`.
- **Docs cannot drift (`tests/test_docs.py`).** Tests assert that every registered
  check appears in `docs/CHECKS.md` with its real category and severity, that the
  documented severities match what the checks emit through the real pipeline,
  that every relative link in the docs resolves, that all CLI options and env vars
  are documented, that every module has a mirrored test file, and that no Python
  file exceeds 300 lines.
- **Not done on purpose.** No repository topics, description edits, releases, or
  GitHub settings were changed: those are account-level actions that were not
  requested. Suggested topics: `python`, `cli`, `code-quality`, `repository-audit`,
  `production-readiness`, `devops`.
## Step 11 — Docker verified in CI

- **A `docker` CI job** now builds the image, runs `--version`, audits a mounted
  `examples/bad-repo` (asserting the exact `62/100 (Grade C)` score appears), and
  asserts the `--min-grade B` gate exits with code 1 inside the container. Run #3
  on `405e7f4` passed all seven jobs, including `docker`, so the Dockerfile is
  verified on GitHub's Linux runners. It has still not been built on this machine
  (Docker is not installed here).
- The README, CHANGELOG, and the earlier Step 9 note previously said the image was
  unverified. The README and CHANGELOG were updated; the Step 9 entry above is
  left as written because it was true when written. `tests/test_docs.py` now
  fails if the docs claim the image is not built in CI.
- Still true: no image is published to a registry, and the package is not on PyPI.
## Step 12 — real-world test of `nested-duplicate`

- **Method.** Audited `Yogeshsingh123-LAB/gig-Credit-Bridge-AA` (read-only shallow
  clone, no code from it executed) with the code from commit `238eb14` (same-name
  signal only) and with the step-9 heuristic. Reports for the two were identical
  apart from the product name: 65/100 (C), 6 findings, no `nested-duplicate`.
- **Why the step-9 heuristic missed.** The real copy, `credbridge/`, has its README
  directly inside but keeps its manifests one level down (`backend/requirements.txt`,
  `frontend/package.json`, `intelligence/requirements.txt`). The mirrored-layout
  signal required a manifest directly inside the folder. The step-9 synthetic tests
  put the manifest at the top of the copy, so they passed while the real repo did
  not. Lesson recorded: synthetic fixtures must be modelled on real repositories.
- **Fix.** A manifest within two levels of the folder now counts (README still has
  to be directly inside). `credbridge/` shares 8 of its 11 entries with the root
  (backend, database, docs, frontend, .gitignore, docker-compose.yml, README.md,
  run.bat), well over the thresholds. Result: 7 findings, 63/100 (C), with the
  `nested-duplicate` major finding pointing at `credbridge`.
- **False-positive checks.** No `nested-duplicate` finding on RepoSarthi's own tree
  or on VidyutFlow (a monorepo). New regression tests cover the exact CredBridge
  shape, the same repo without the copy, a manifest nested too deep, and an
  unrelated tool folder with a nested manifest.
- **Other findings on CredBridge are unreviewed.** The audit also reports two
  `secret-pattern` criticals (one file exists twice, at the root and in the copy),
  committed `.db` files, no license, no CI, and thin tests (22 test files for 294
  source files). The secret-pattern hits were not inspected and may be false
  positives (for example a demo credential constant); do not treat them as
  confirmed leaks without looking.
- **Housekeeping.** A stale `rd-clone-diag` temp folder from an earlier diagnostic
  session was left in the system temp directory; it is unrelated to the tool's own
  `*-clone-*` cleanup, which was verified to leave nothing behind for these runs.
## Step 13 — five-repo comparison and the test-file secret rule

- **The run.** RepoSarthi (`e7c436a`) was run static-only on five public repos of the
  same author, then re-run after the change below. Nothing in any target repo was
  modified. Secret hits were inspected by line number with every value masked; actual
  values were never read into this log or the README.
- **What the first run showed.** VidyutFlow had 20 `secret-pattern` criticals and BidZee
  6; both scored Security 0/25. Almost all were `password = "..."` strings in test
  or demo files. Three or more criticals zero the Security category, so a project
  with many test credentials looked as insecure as one with real leaks. The scanner
  could not tell them apart and neither can the score.
- **The rule (new check `secret-pattern-test`, minor, Security).** In a test file
  (the collector's own test-file definition), a hit that is *only* the loose
  `api_key` / `secret` / `password` assignment becomes one aggregated minor finding
  (count plus first five paths) instead of one critical per file. AWS key IDs and
  private key blocks stay critical everywhere, including test files; a test file with
  both a loose hit and a key is critical only. Everything outside test files is
  unchanged. Check count: 15 to 16 (README, docs, CHANGELOG, and the guard tests
  were updated together).
- **The trade-off, accepted knowingly.** A real password committed to a test file now
  costs 8% of Security instead of 40%. That is deliberate: fixtures dominate that
  case. It is documented in `docs/CHECKS.md` and as a README limitation.
- **Effect on the five repos.** RepoSarthi 86 A (unchanged), Watershed-Insight 97 A
  (unchanged), CredBridge 63 C (unchanged: its hits are in a non-test file),
  BidZee 73 to 76 (Security 0 to 3; 6 criticals became 2 criticals plus 1 minor),
  VidyutFlow 71 to 71 (findings 22 to 9; Security still 0 because 6 non-test files
  still hit). The rule changed the noise much more than the scores.
- **Scores are comparable, not verdicts.** Scores rank detectable hygiene. They say
  nothing about code quality, and several remaining `secret-pattern` hits are demo
  data. The README states both points next to the comparison table.
- **Publishing choice.** The README table names the repositories (they are public and
  the author's own) and lists no file paths, line numbers, or values. Per-line
  results stayed in the session report only.
- **Known limitation found during the run: clone timeout.** The built-in clone uses a
  300 s timeout. Watershed-Insight (about 72 MB) failed to clone through the tool
  (`failed to run git clone`, exit 2) while a manual `git clone --depth 50` of the same
  repo succeeded in 457 s; VidyutFlow (about 34 MB) took 245 s manually and failed
  through the tool on a second attempt after succeeding earlier. A timeout is the likely
  cause but the tool does not say so, and it was not confirmed. Those two results come
  from auditing a local clone instead, which exercises the same collector. Possible
  follow-ups (not done): a longer or configurable timeout, a clearer error message, and a
  `--clone-timeout` option.
- **Process note.** A first attempt to fetch file contents over `raw.githubusercontent.com`
  hung for over 16 minutes with no output; it was cancelled and replaced by a blobless
  sparse checkout of only the flagged files.