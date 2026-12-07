# RepoSarthi - Production-Readiness Auditor for Any Repository

> **Point it at a GitHub URL or a local folder. Get a scored, evidence-backed report in one command.**

[![CI](https://github.com/Yogeshsingh123-LAB/RepoSarthi/actions/workflows/ci.yml/badge.svg)](https://github.com/Yogeshsingh123-LAB/RepoSarthi/actions/workflows/ci.yml)
![score](https://img.shields.io/badge/reposarthi-100%2F100-brightgreen)
![python](https://img.shields.io/badge/python-3.11%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)

RepoSarthi (Hindi *sarthi*: a guide or charioteer) runs deterministic static checks
over documentation, tests, security, CI/CD, hygiene, and dependencies, turns the
findings into a **0-100 score with a letter grade**, and prints a Markdown or JSON
report. An optional LLM pass adds Security, Tests, and Architecture observations,
but it is advisory and **never changes the score**.

> **Honest scope:** RepoSarthi is an early (v0.1.0) heuristic tool, not a
> replacement for a code review, a SAST scanner, or a dedicated secret scanner.
> Capabilities marked *Limited* or *Not yet* below are exactly that.

| Capability | Status | Notes |
| :--- | :--- | :--- |
| 16 static checks across 6 scored categories | Built | See [docs/CHECKS.md](docs/CHECKS.md) |
| Deterministic score and grade (A-F) | Built | Same repo, same findings, same score |
| Markdown and JSON reports | Built | Stable key order; ASCII-safe Markdown |
| GitHub URL audits (shallow clone, auto-cleanup) | Built | Needs `git` on `PATH` |
| Local folder audits (read-only) | Built | The audited tree is never written to |
| CI gate (`--min-grade`) | Built | Exit code 1 below the minimum grade |
| `--exclude` paths and globs | Built | Excluded files never reach any check |
| Optional LLM review (OpenAI-compatible) | Built | Static-only without an API key; says so in the report |
| Secret redaction before any LLM call | Built | Credential-shaped strings replaced with `[REDACTED ...]` |
| Nested-copy detection | Limited | Heuristic; misses heavily edited copies |
| Test detection | Limited | Fixed filename and folder patterns |
| Dependency pinning check | Limited | `requirements.txt` only |
| Secret scan | Limited | 3 pattern types; not a replacement for a real scanner |
| Non-Python dependency checks, more CI systems | Not yet | Planned for v0.2 |
| `--fix` pull requests | Not yet | Planned for v0.2 |
| Published on PyPI | Not yet | Install from source for now (see below) |

---

## Contents

1. [Quick start](#1-quick-start)
2. [What it checks](#2-what-it-checks)
3. [Example output](#3-example-output)
4. [Scoring methodology](#4-scoring-methodology)
5. [Usage reference](#5-usage-reference)
6. [Optional LLM review](#6-optional-llm-review)
7. [Architecture](#7-architecture)
8. [Repository structure](#8-repository-structure)
9. [Development and CI](#9-development-and-ci)
10. [Limitations](#10-limitations)
11. [Roadmap](#11-roadmap)
12. [Documentation index](#12-documentation-index)

---

## 1. Quick start

RepoSarthi is **not on PyPI yet**, so install from source (Python 3.11+, and `git`
if you want to audit GitHub URLs):

```bash
git clone https://github.com/Yogeshsingh123-LAB/RepoSarthi.git
cd RepoSarthi
pip install -e ".[dev]"
```

Audit something:

```bash
# A GitHub repository (shallow clone into a temp directory, deleted afterwards)
reposarthi audit https://github.com/owner/repo

# A local project folder (read in place, never written to)
reposarthi audit ./path/to/project

# Try the bundled, intentionally bad demo project
./demo.sh        # or: make demo
```

Use it as a CI gate:

```bash
reposarthi audit . --no-llm --min-grade C     # exit 1 if the grade is below C
```

Once the package is published, `pip install reposarthi` will work; until then use
the source install above.

---

## 2. What it checks

16 deterministic checks in 6 scored categories. Full rules, edge cases, and how to
add a check are in [docs/CHECKS.md](docs/CHECKS.md).

| Category | Weight | Checks |
| :--- | :-: | :--- |
| **Tests** | 25 | `tests-missing` (critical), `tests-thin` (major) |
| **Security** | 25 | `committed-env` (critical), `secret-pattern` (critical), `secret-pattern-test` (minor) |
| **Docs** | 15 | `readme-missing` (critical), `readme-thin` (minor), `license-missing` (major) |
| **CICD** | 15 | `ci-missing` (major), `docker-missing` (minor) |
| **Hygiene** | 10 | `committed-db` (critical), `nested-duplicate` (major), `gitignore-missing`, `scratch-committed`, `root-clutter` (minor) |
| **Dependencies** | 10 | `deps-unpinned` (major) |

The collector also records languages, manifests, test and source file lists, and
(when auditing a git repository) commit count, contributor count, and last commit date.

---

## 3. Example output

The bundled `examples/bad-repo/` has no README, a committed fake `.env`, a committed
SQLite file, and no tests. `./demo.sh` prints:

```markdown
# RepoSarthi Report - bad-repo

**Score: 62/100 (Grade C)**

| Category | Score | Max |
| --- | --- | --- |
| Tests | 15 | 25 |
| Security | 15 | 25 |
| Docs | 6 | 15 |
| CICD | 10.8 | 15 |
| Hygiene | 5.2 | 10 |
| Dependencies | 10 | 10 |

## Findings

### Tests
- **[critical] No automated tests found** - No test files matched tests/, test/, ... -> Suggestion: Add automated tests ...

### Security
- **[critical] Environment file committed to the repository** - .env file(s) present: .env -> Suggestion: Delete it, rotate exposed credentials, ...

## Top fixes
1. **No automated tests found** - Add automated tests for the core behaviour, ...
2. **Environment file committed to the repository** - Delete it, rotate exposed credentials, ...
```

RepoSarthi audits itself in CI. The real result of
`reposarthi audit . --no-llm --exclude examples` on this repository is **100/100
(Grade A)**. Without `--exclude examples` it scores 86/100, because it then
finds the deliberate fake `.env` and `.db` inside the demo project.

### A real-world check: the nested-copy heuristic

`gig-Credit-Bridge-AA` (a separate project) contains the whole application twice:
once at the root and again under `credbridge/`. The first version of the
`nested-duplicate` check only looked for a copy with the *same name* as the repo,
so it missed this one: the audit before and after the first heuristic change was
identical (65/100). Running it on the real repository showed why: the copy keeps
its manifests in subfolders (`credbridge/backend/requirements.txt`), not directly
inside `credbridge/`. After fixing that, the check reports the copy and the score
drops to 63/100. Monorepos with sibling packages (`frontend/` and `backend/`) are not
flagged; this was confirmed on this repository, on VidyutFlow, and on the other
repositories in the table below.

### Tested on real projects

The same static-only command (`reposarthi audit <repo> --no-llm`) was run on five
public repositories from the same author at version 0.1.0 (16 checks), so the scores
are directly comparable. This is a snapshot of a small, informal sample, not a benchmark.

| Repository | Score | Grade | Findings | Top issue |
| :--- | :-: | :-: | :-: | :--- |
| RepoSarthi (this repo, no `--exclude`) | 86 | A | 2 | The deliberate fake `.env` and `.db` in `examples/bad-repo/` (100 with `--exclude examples`) |
| Watershed-Insight | 97 | A | 1 | No CI configuration |
| BidZee | 76 | B | 5 | `secret-pattern` in 2 non-test files, plus a committed `scratch/` folder |
| VidyutFlow | 71 | B | 9 | `secret-pattern` in 6 files (mostly demo and translation data), no CI workflow in `.github/workflows/` |
| CredBridge | 63 | C | 7 | A duplicate copy of the project (`credbridge/`), committed `.db` files, and a password-style string |

Reading the table honestly:

- The scores rank repositories by *detectable hygiene*, not quality. A project with
  excellent code and no CI workflow still loses CICD points.
- Several `secret-pattern` hits in these repositories are demo or fixture data. The
  scanner cannot tell a demo password from a real one, so every hit is a prompt to
  look, not a confirmed leak.
- Before the test-file rule below, BidZee scored 73 and VidyutFlow reported 22 findings
  (20 of them critical `secret-pattern` hits), most from test files.

#### Why test files are scored differently

A loose `password = "..."` string is far more often fixture data in a test file than
a real secret, and a project with many test credentials would otherwise zero out the
whole Security category. Since this was found by running the tool on real repositories,
the rule is: in a test file, a hit that is *only* the loose assignment is reported once
as a single minor `secret-pattern-test` finding. An AWS key ID or a private key block is
still critical anywhere. The trade-off, stated plainly: a real password committed in a
test file now costs a minor finding instead of a critical one. Details are in
[docs/CHECKS.md](docs/CHECKS.md).

A short summary goes to **stderr** so stdout stays a clean report:

```text
bad-repo: 8 static finding(s), 0 LLM finding(s) | score 62/100 (Grade C) | static-only (--no-llm)
```

---

## 4. Scoring methodology

The score is out of 100. Each category starts at its full weight; every finding
deducts a share of that category's weight, and a category never drops below 0.

| Severity | Deduction |
| :--- | :--- |
| critical | 40% of the category weight |
| major | 20% |
| minor | 8% |
| info | 0% |

Example: one critical finding in Tests costs 10 of its 25 points. The total is the
sum of the category scores, rounded half-up to an integer.

| Grade | Total |
| :-: | :-- |
| A | 85 or more |
| B | 70 to 84 |
| C | 55 to 69 |
| D | 40 to 54 |
| F | below 40 |

Only static findings are scored. LLM findings are shown in the report as advisory
notes and have no effect on the score or grade, which keeps scores reproducible.
Findings in categories outside the table are reported but not scored.

---

## 5. Usage reference

```bash
reposarthi audit <source> [--format md|json] [--out PATH] [--no-llm]
                          [--min-grade A-F] [--exclude PATH]...
reposarthi --version
```

| Option | Meaning |
| :--- | :--- |
| `<source>` | GitHub URL (`https://...`, `git@...`) or a local folder. |
| `--format md\|json` | Report format (default `md`). |
| `--out PATH` | Write the report to a file instead of stdout. Refused if the path is inside the audited project. |
| `--no-llm` | Force static-only mode, even if an API key is set. |
| `--min-grade A-F` | Exit with code 1 when the grade is below this letter. |
| `--exclude PATH`, `-x PATH` | Leave a path or glob out of the audit (repeatable), e.g. `-x examples -x "*.log"`. |

| Exit code | Meaning |
| :-: | :--- |
| `0` | The audit completed (and the `--min-grade` gate, if any, passed). |
| `1` | The grade is below `--min-grade`. The report is still printed. |
| `2` | Bad input: missing folder, failed clone, invalid option, forbidden `--out`. |

`--exclude` removes files during the tree walk, so they reach no check (including
the secret scan). Root-level checks (README, LICENSE, `.gitignore`, Docker, CI)
always look at the real project root, so excluding a folder cannot hide a missing README.

---

## 6. Optional LLM review

RepoSarthi talks to any OpenAI-compatible chat API using only the Python standard
library. Configure it with environment variables:

| Variable | Default | Meaning |
| :--- | :--- | :--- |
| `REPOSARTHI_API_KEY` | none (LLM review is off) | API key. Must be non-empty to enable LLM review. |
| `REPOSARTHI_BASE_URL` | `https://api.openai.com/v1` | Base URL of the API. |
| `REPOSARTHI_MODEL` | `gpt-4o-mini` | Model name. |

| Provider | `REPOSARTHI_BASE_URL` | `REPOSARTHI_API_KEY` | Example `REPOSARTHI_MODEL` |
| :--- | :--- | :--- | :--- |
| OpenAI (default) | `https://api.openai.com/v1` | your OpenAI key | `gpt-4o-mini` |
| Groq | `https://api.groq.com/openai/v1` | your Groq key | `llama-3.3-70b-versatile` |
| Gemini | `https://generativelanguage.googleapis.com/v1beta/openai` | your Gemini API key | `gemini-2.0-flash` |
| Ollama (local) | `http://localhost:11434/v1` | any non-empty value (Ollama ignores it) | a model you have pulled, e.g. `llama3.2` |
| Arena | the OpenAI-compatible base URL from your Arena account | your Arena key | a model listed by Arena |

Groq and Ollama base URLs were checked against their documentation. The Gemini URL
and the Arena row could **not** be re-verified when this README was written, so
confirm them with the provider if a request fails. Model names change often.

```bash
export REPOSARTHI_API_KEY=...
export REPOSARTHI_BASE_URL=https://api.groq.com/openai/v1
export REPOSARTHI_MODEL=llama-3.3-70b-versatile
reposarthi audit https://github.com/owner/repo
```

What gets sent: up to about 60,000 characters of source files and manifests
(manifests and entry points first, then the largest source files; tests and
lockfiles are skipped). Credential-shaped strings are replaced with
`[REDACTED ...]` before anything leaves your machine. If the endpoint is
unreachable or returns an error, the audit still completes in static-only mode.

---

## 7. Architecture

```mermaid
flowchart LR
    SRC["GitHub URL or local folder"] --> COL["collector.py"]
    COL -->|"URL: shallow clone to temp dir, removed afterwards"| GIT["gitinfo.py"]
    COL --> SNAP["RepoSnapshot"]
    SNAP --> CHK["16 static checks"]
    CHK --> SCORE["scoring.py<br/>score + grade"]
    SNAP -. "API key set and no --no-llm" .-> AGT["3 LLM reviewers"]
    AGT -. "advisory findings" .-> REP
    CHK --> REP["report.py<br/>Markdown or JSON"]
    SCORE --> REP
    REP --> OUT["stdout or --out file"]
```

Design rules: deterministic output, read-only on the audited repository, LLM
output advisory only, secrets redacted before any model call, and no module over
300 lines. Details are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## 8. Repository structure

```text
RepoSarthi
├── reposarthi/               # The package
│   ├── cli.py                # Typer CLI: audit command, exit codes, stderr summary
│   ├── collector.py          # Folder/clone -> RepoSnapshot (read-only)
│   ├── gitinfo.py            # git clone --depth 50 and read-only history stats
│   ├── excludes.py           # --exclude path/glob matching
│   ├── models.py             # Finding, RepoSnapshot, severities
│   ├── check_registry.py     # @check decorator, registry, failure isolation
│   ├── checks.py             # The 16 rules
│   ├── nested.py             # nested-duplicate heuristic
│   ├── secrets.py            # secret-pattern scan and redact()
│   ├── scoring.py            # weights, deductions, grade
│   ├── report.py             # Markdown and JSON renderers
│   ├── llm.py                # stdlib OpenAI-compatible chat client
│   ├── agents.py             # file planning, 3 reviewers, synthesise()
│   └── agent_parse.py        # defensive parsing of model replies
├── tests/                    # pytest suite mirroring the module names
├── examples/bad-repo/        # Intentionally bad demo project (fake .env, .db)
├── docs/                     # ARCHITECTURE.md, CHECKS.md
├── .github/workflows/ci.yml  # tests (Linux + Windows), build, self-audit gate
├── Dockerfile                # Run the CLI without installing Python
├── demo.sh, Makefile         # demo / test / build shortcuts
├── DECISIONS.md              # Design decisions and trade-offs, step by step
├── CHANGELOG.md, CONTRIBUTING.md, SECURITY.md
└── pyproject.toml            # hatchling build, console script "reposarthi"
```

---

## 9. Development and CI

```bash
pip install -e ".[dev]"
make test     # python -m pytest
make build    # python -m build  (sdist + wheel in dist/)
make demo     # audit examples/bad-repo and print the report
```

The suite has 300+ tests: unit tests per module, CLI integration tests with
fixture repositories built in `tmp_path`, a fake HTTP transport plus a real local
server for the LLM client, and tests that guard the project's own rules.

`.github/workflows/ci.yml` runs on every push and pull request:

- **test** - the suite on Linux and Windows, Python 3.11 and 3.12
- **build** - `python -m build` and `twine check`
- **dogfood** - RepoSarthi audits itself and fails the build below grade B
- **docker** - builds the image, checks `--version`, audits a mounted folder, and
  confirms the `--min-grade` gate exits with code 1 inside the container

Run the CLI without installing Python:

```bash
docker build -t reposarthi .
docker run --rm -v "$PWD:/project:ro" reposarthi audit /project --no-llm
```

Contributions are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md).

---

## 10. Limitations

- Heuristic checks produce false positives and false negatives. Treat the report as
  a prompt for review, not a verdict.
- `tests-missing` only recognises fixed file and folder patterns. A project with
  tests laid out differently will be flagged.
- Dependency checking covers `requirements.txt` only.
- CI detection recognises GitHub Actions, GitLab CI, and a root `ci.yml`.
- The secret scan looks for three pattern types in files under 1 MiB. It is not a
  substitute for a real secret scanner, and a leaked secret should be rotated even
  if RepoSarthi did not find it.
- Credential-shaped strings in test files are reported as one minor finding, so a real
  password committed in a test file is easy to under-weight. Check that finding too.
- Cloning a very large repository can exceed the built-in 300 second timeout and fail with exit code 2. Clone it yourself with `git clone --depth 50` and audit the folder.
- LLM review is advisory, depends on the model you configure, and can be wrong.
- Not yet published to PyPI, and no prebuilt image is published (build it locally
  with the command above).

---

## 11. Roadmap

- **v0.2** - `--fix`: open pull requests that apply safe fixes (add a `.gitignore`,
  a license, a CI workflow skeleton).
- **v0.2** - More languages: dependency checks beyond `requirements.txt`
  (`package.json`, `go.mod`, `Cargo.toml`, `pom.xml`) and more test layouts.
- **v0.2** - More CI systems (CircleCI, Jenkins, Azure Pipelines).
- Later - SARIF output for code-scanning dashboards, configurable rules and weights,
  and publishing to PyPI.

---

## 12. Documentation index

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) - pipeline, modules, design rules, LLM flow
- [docs/CHECKS.md](docs/CHECKS.md) - every check, its edge cases, and how to add one
- [DECISIONS.md](DECISIONS.md) - the decision log kept while building the tool
- [CHANGELOG.md](CHANGELOG.md) - release notes
- [CONTRIBUTING.md](CONTRIBUTING.md) - dev setup and pull-request checklist
- [SECURITY.md](SECURITY.md) - how to report a vulnerability, and what the tool does with your data

## License

MIT. See [LICENSE](LICENSE).
