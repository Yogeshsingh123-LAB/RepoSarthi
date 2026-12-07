# RepoDoctor

Audit a GitHub repository or local project folder for production readiness and get a scored report.

**Status:** in development

## Install

```bash
pip install -e ".[dev]"
```

Requires Python 3.11+.

## Usage

```bash
repodoctor audit <source> [--format md|json] [--out PATH] [--no-llm] [--min-grade A-F]
```

`<source>` is a GitHub URL (`https://...`, `git@...`) or a local folder. Remote
repositories are cloned shallowly into a temporary directory that is deleted
afterwards; local folders are read in place and never modified.

| Option | Meaning |
| --- | --- |
| `--format md\|json` | Report format (default `md`). |
| `--out PATH` | Write the report to a file instead of stdout. |
| `--no-llm` | Force static-only mode. |
| `--min-grade A-F` | Exit with code 1 when the grade is below this letter. |

The report goes to stdout; a one-line progress summary goes to stderr.

Exit codes: `0` success, `1` the `--min-grade` gate failed, `2` bad input
(missing folder, failed clone, invalid option).

### Use it as a CI gate

```bash
repodoctor audit . --no-llm --min-grade C
```

## Scoring

Six categories are scored out of 100: Tests 25, Security 25, Docs 15, CICD 15,
Hygiene 10, Dependencies 10. Each starts at full weight; a critical finding
costs 40% of its category, major 20%, minor 8%. Grades: A >= 85, B >= 70,
C >= 55, D >= 40, otherwise F. The score is computed from static findings only,
so the same repository always gets the same score.

## Optional LLM review

With an OpenAI-compatible endpoint configured, RepoDoctor also asks a model for
Security, Tests, and Architecture observations. They are advisory and never
change the score. Without a key the tool runs fully in static-only mode and the
report says so.

```bash
export REPODOCTOR_API_KEY=...                         # required to enable
export REPODOCTOR_BASE_URL=https://api.openai.com/v1  # default
export REPODOCTOR_MODEL=gpt-4o-mini                   # default
# Ollama: REPODOCTOR_BASE_URL=http://localhost:11434/v1
```

Credential-shaped strings are redacted from file contents before anything is
sent to the model.

## License

MIT
