# Architecture

RepoSarthi is a small pipeline: **collect, check, score, review (optional),
render**. Each stage lives in its own module, and no module is longer than 300
lines.

```mermaid
flowchart LR
    SRC["GitHub URL or local folder"] --> COL["collector.py<br/>walk tree, detect languages,<br/>manifests, tests, CI, Docker"]
    COL -->|"URL: shallow clone to a temp dir<br/>(removed afterwards)"| GIT["gitinfo.py<br/>git clone --depth 50<br/>read-only history stats"]
    COL --> SNAP["RepoSnapshot<br/>(models.py)"]
    SNAP --> CHK["checks.py + check_registry.py<br/>16 static checks"]
    CHK --> STATIC["Static findings"]
    STATIC --> SCORE["scoring.py<br/>weights, deductions, grade"]
    SNAP -. "only if an API key is set<br/>and --no-llm is absent" .-> AGT["agents.py + llm.py<br/>3 LLM reviewers"]
    AGT -. "advisory findings" .-> SYN["synthesise()<br/>dedupe, cap at 30"]
    STATIC --> SYN
    SCORE --> REP["report.py<br/>Markdown or JSON"]
    SYN --> REP
    REP --> OUT["stdout or --out file<br/>+ one-line summary on stderr"]
```

The dashed path is optional. The score is computed from the static findings
only, before the LLM findings are merged in.

## Modules

| Module | Responsibility |
| --- | --- |
| `cli.py` | Typer app: `audit` command, options, exit codes, the stderr summary. |
| `collector.py` | Reads a folder (or a fresh clone) into a `RepoSnapshot`. Never writes to the audited tree. |
| `gitinfo.py` | `git clone --depth 50` and read-only history stats (commits, contributors, last commit). Degrades to `None` when git is missing. |
| `excludes.py` | Path and glob matching for `--exclude`. Pure string logic. |
| `models.py` | `Finding`, `RepoSnapshot`, severities, and the LLM-finding marker. |
| `check_registry.py` | The `@check` decorator, the registry, and `run_all_checks` (isolates a failing check). |
| `checks.py` | The 16 rules. |
| `nested.py` | The `nested-duplicate` heuristic. Pure, no I/O. |
| `secrets.py` | Secret-pattern scanning and `redact()` (used before any text leaves the machine). |
| `scoring.py` | Category weights, severity deductions, total, and grade. Pure, no I/O. |
| `report.py` | Markdown and JSON renderers. |
| `llm.py` | OpenAI-compatible chat client using only `urllib`. |
| `agents.py` | File planning, the three reviewers, `synthesise`, and `run_agents`. |
| `agent_parse.py` | Defensive parsing of model replies into findings. |

## Design rules

1. **Deterministic.** Walks are sorted, findings are ordered by registry order and
   path, and JSON keys are sorted. The same input gives the same static findings
   and score.
2. **Read-only.** The audited repository is never modified. Remote repositories
   are cloned into a temporary directory that is removed when the run ends, even
   if rendering fails. `--out` is refused when it points inside the audited tree.
3. **Graceful LLM degradation.** With no API key (or with `--no-llm`) the tool runs
   fully in static-only mode and the report says so. A failing reviewer is skipped;
   it never fails the audit.
4. **LLM output is advisory.** It never changes the score or grade. A model cannot
   impersonate a static check: its finding ids are always rebuilt as
   `llm-<reviewer>-<slug>`, and any path it invents is dropped.
5. **Secrets stay local.** Credential-shaped strings are replaced with
   `[REDACTED ...]` before file contents are placed in a prompt, and findings name
   only the pattern type.
6. **Small modules.** No file over 300 lines; every module has tests that mirror
   its name in `tests/`.

## The snapshot

`collector.collect()` produces one immutable-by-convention `RepoSnapshot`:

| Field | Meaning |
| --- | --- |
| `root` | Absolute path of the project (or of the clone). |
| `total_files`, `all_files` | Every non-skipped, non-excluded file, as sorted relative paths. |
| `languages` | File counts by language, from extensions. |
| `manifests` | Manifest name to its shallowest relative path. |
| `source_files`, `test_files` | Disjoint lists of relative paths. |
| `has_readme`, `has_license`, `has_ci`, `has_docker`, `has_gitignore` | Root-level flags. They always look at the real root, so `--exclude` cannot hide a missing README. |
| `git_stats` | `commits`, `contributors`, `last_commit_date`; all `None` when not a git repository root. |
| `temp_dir` | The clone directory to delete, or `None` for local audits. |

## LLM review

Only when `REPOSARTHI_API_KEY` is set and `--no-llm` is not passed:

1. `plan_files` picks up to about 60,000 characters of files: manifests first,
   then entry points, then the largest source files. Tests, lockfiles, unreadable
   files, and files over 2,000 lines are skipped.
2. Each reviewer (Security, Tests, Architecture) sends **one** prompt containing
   the redacted file contents and requires a JSON array back.
3. Replies are parsed defensively: Markdown fences are stripped, and any parse
   failure yields no findings.
4. `synthesise` appends the LLM findings to the static ones, drops any whose
   `(path, title)` duplicates a static finding, and keeps at most 30 (most severe first).

The client in `llm.py` works with any OpenAI-compatible endpoint purely through
environment variables; see the README for provider settings.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | The audit completed and any `--min-grade` gate passed. |
| 1 | The grade is below `--min-grade` (the report is still printed). |
| 2 | Bad input: missing folder, failed clone, invalid option, forbidden `--out`. |
