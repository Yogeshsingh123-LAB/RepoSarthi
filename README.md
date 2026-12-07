# RepoSarthi

Audit a GitHub repository or local project folder for production readiness and
get a scored report.

![score](https://img.shields.io/badge/reposarthi-100%2F100-brightgreen)

RepoSarthi runs a set of deterministic static checks (documentation, tests,
CI/CD, hygiene, dependencies, committed secrets), turns the findings into a
0-100 score with a letter grade, and prints a Markdown or JSON report. It can
also ask an LLM for extra Security, Tests, and Architecture observations, but
that part is optional and never changes the score.

- **Deterministic** - the same repository always gets the same findings and score.
- **Read-only** - the audited project is never modified. GitHub URLs are cloned
  into a temporary directory that is deleted afterwards.
- **Works offline** - with no API key it runs in static-only mode and the report
  says so.
- **CI-friendly** - `--min-grade` turns the grade into an exit code.

**Status:** in development (v0.1.0)

## Install

```bash
pip install reposarthi
```

Requires Python 3.11+ and `git` on your `PATH` (only needed for GitHub URLs and
git statistics).

To work from a checkout instead:

```bash
git clone <this repository>
cd reposarthi
pip install -e ".[dev]"
```

## Usage

```bash
# A GitHub repository (shallow clone into a temp directory, cleaned up afterwards)
reposarthi audit https://github.com/owner/repo

# A local project folder (read in place, never written to)
reposarthi audit ./path/to/project

# JSON to a file, static checks only
reposarthi audit ./path/to/project --format json --out report.json --no-llm

# Use it as a CI gate: exit code 1 if the grade is below C
reposarthi audit . --no-llm --min-grade C
```

| Option | Meaning |
| --- | --- |
| `--format md\|json` | Report format (default `md`). |
| `--out PATH` | Write the report to a file instead of stdout. Refused if the path is inside the audited project. |
| `--no-llm` | Force static-only mode, even if an API key is set. |
| `--min-grade A-F` | Exit with code 1 when the grade is below this letter. |
| `--exclude PATH`, `-x PATH` | Leave a path or glob out of the audit (repeatable), e.g. `-x examples -x "*.log"`. |
| `--version` | Print the version. |

The report goes to stdout and a one-line progress summary goes to stderr, so
`reposarthi audit . > report.md` stays clean.

| Exit code | Meaning |
| --- | --- |
| `0` | Audit completed (and the `--min-grade` gate, if any, passed). |
| `1` | The grade is below `--min-grade`. The report is still printed. |
| `2` | Bad input: missing folder, failed clone, invalid option, forbidden `--out`. |

### Try the demo

`examples/bad-repo/` is an intentionally bad project: no README, a committed
(fake) `.env`, a committed SQLite database, and no tests.

```bash
./demo.sh        # or: make demo
```

## Example report

RepoSarthi audits itself in CI. This is the real output of
`reposarthi audit . --no-llm --exclude examples` on a clean checkout of this
repository:

```markdown
# RepoSarthi Report - reposarthi

**Score: 100/100 (Grade A)**

## Categories

| Category | Score | Max |
| --- | --- | --- |
| Tests | 25 | 25 |
| Security | 25 | 25 |
| Docs | 15 | 15 |
| CICD | 15 | 15 |
| Hygiene | 10 | 10 |
| Dependencies | 10 | 10 |
```

Without `--exclude examples` the same audit scores 86/100: it finds the fake
`.env` and the `.db` file inside `examples/bad-repo/`, which are committed on
purpose so the demo has something to catch.

## Scoring methodology

The score is out of 100, split across six categories:

| Category | Weight | What it covers |
| --- | --- | --- |
| Tests | 25 | Test files exist; test-to-source ratio is at least 0.10. |
| Security | 25 | No committed `.env`; no credential-shaped strings in text files. |
| Docs | 15 | README present and at least 20 lines; a license file. |
| CICD | 15 | CI configuration present; a Dockerfile or docker-compose file. |
| Hygiene | 10 | `.gitignore`; no committed databases, scratch folders, nested copies, or root clutter. |
| Dependencies | 10 | `requirements.txt` pins versions. |

Each category starts at its full weight. Every finding deducts a share of that
category's weight, and a category never drops below 0:

| Severity | Deduction |
| --- | --- |
| critical | 40% of the category weight |
| major | 20% |
| minor | 8% |
| info | 0% |

For example, one critical finding in Tests costs 10 of its 25 points. The total
is the sum of the category scores, rounded half-up to an integer, and the grade
follows from it:

| Grade | Total |
| --- | --- |
| A | 85 or more |
| B | 70 to 84 |
| C | 55 to 69 |
| D | 40 to 54 |
| F | below 40 |

Only static findings are scored. LLM findings are listed in the report as
advisory notes and have no effect on the score or grade. Findings in categories
that are not in the table above are reported but not scored.

## Optional LLM review

RepoSarthi talks to any OpenAI-compatible chat API using only the Python
standard library. Configure it with environment variables:

| Variable | Default | Meaning |
| --- | --- | --- |
| `REPOSARTHI_API_KEY` | none (LLM review is off) | API key. Must be non-empty to enable LLM review. |
| `REPOSARTHI_BASE_URL` | `https://api.openai.com/v1` | Base URL of the API. |
| `REPOSARTHI_MODEL` | `gpt-4o-mini` | Model name. |

Provider settings:

| Provider | `REPOSARTHI_BASE_URL` | `REPOSARTHI_API_KEY` | Example `REPOSARTHI_MODEL` |
| --- | --- | --- | --- |
| OpenAI (default) | `https://api.openai.com/v1` | your OpenAI key | `gpt-4o-mini` |
| Groq | `https://api.groq.com/openai/v1` | your Groq key | `llama-3.3-70b-versatile` |
| Gemini | `https://generativelanguage.googleapis.com/v1beta/openai` | your Gemini API key | `gemini-2.0-flash` |
| Ollama (local) | `http://localhost:11434/v1` | any non-empty value (Ollama ignores it) | a model you have pulled, e.g. `llama3.2` |
| Arena | the OpenAI-compatible base URL from your Arena account | your Arena key | a model listed by Arena |

Model names change often; check your provider for current ones. Groq and
Ollama base URLs follow their OpenAI-compatibility docs. The Gemini URL and the
Arena row were not re-checked against the providers when this README was
written, so confirm them with the provider's documentation if a request fails.

```bash
export REPOSARTHI_API_KEY=...
export REPOSARTHI_BASE_URL=https://api.groq.com/openai/v1
export REPOSARTHI_MODEL=llama-3.3-70b-versatile
reposarthi audit https://github.com/owner/repo
```

What gets sent: up to about 60,000 characters of source files and manifests
(entry points and manifests first, then the largest source files; tests and
lockfiles are skipped). Credential-shaped strings are replaced with
`[REDACTED ...]` before anything leaves your machine. If the endpoint is
unreachable or returns an error, the audit still completes in static-only mode.

## Development

```bash
make test     # run the test suite
make build    # build the sdist and wheel into dist/
make demo     # audit examples/bad-repo and print the report
```

## Continuous integration

`.github/workflows/ci.yml` runs on every push and pull request: the test suite on
Linux and Windows (Python 3.11 and 3.12), a package build with `twine check`, and
a self-audit that fails the build if RepoSarthi's own grade drops below B.

A `Dockerfile` is included for running the tool without installing Python:

```bash
docker build -t reposarthi .
docker run --rm -v "$PWD:/project:ro" reposarthi audit /project --no-llm
```

## Roadmap

- **v0.2** - `--fix`: open pull requests that apply safe fixes (add a
  `.gitignore`, a license, a CI workflow skeleton).
- **v0.2** - More languages: language-specific checks beyond the Python-centric
  dependency rule (`package.json`, `go.mod`, `Cargo.toml`, `pom.xml`).
- Later - SARIF output for code-scanning dashboards, and configurable rules and
  weights.

## License

MIT. See [LICENSE](LICENSE).
