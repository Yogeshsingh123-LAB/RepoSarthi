# Security policy

## Reporting a vulnerability

Please report security problems **privately**, not in a public issue. Use GitHub's
private vulnerability reporting for this repository (Security tab, "Report a
vulnerability"). Include the version (`reposarthi --version`), what you did, and
what you expected.

This is a small personal project, so there is no guaranteed response time, but
reports are read and taken seriously.

## What RepoSarthi does with your data

- **Local folders** are read in place and never written to.
- **GitHub URLs** are cloned shallowly (`git clone --depth 50`, no shell) into a
  temporary directory that is deleted when the run ends.
- `--out` is refused when it points inside the audited project.
- **Static mode** (no API key, or `--no-llm`) makes no network requests other than
  the `git clone` for a URL.
- **LLM mode** sends up to about 60,000 characters of source files and manifests to
  the endpoint you configure in `REPOSARTHI_BASE_URL`. Credential-shaped strings
  (AWS access key IDs, private key blocks, and hardcoded `api_key` / `secret` /
  `password` assignments) are replaced with `[REDACTED ...]` first. That redaction
  is pattern-based and is **not** a guarantee: do not enable LLM mode on code
  whose contents you may not send to a third party.
- Findings from the secret scan name the pattern type and file path only; the
  matched value is never printed or stored.
- The API key is read from the environment on each call, is never written to disk
  by RepoSarthi, and is not included in error messages.

## Scope

Auditing an untrusted repository clones and reads it; it does not execute any code
from it. Reports are plain Markdown or JSON; file names and finding text from the
audited repository are included verbatim, so treat the report as untrusted input if
you render it somewhere that interprets Markdown or HTML.