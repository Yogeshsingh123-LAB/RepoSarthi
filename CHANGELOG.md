# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.1.0] - Unreleased

First version. Not published to PyPI yet.

### Added

- `reposarthi audit <source>` for GitHub URLs and local folders, with `--format md|json`,
  `--out`, `--no-llm`, `--min-grade A-F`, `--exclude`/`-x`, and `--version`.
- 16 deterministic static checks across Docs, Hygiene, Security, Tests, CICD, and
  Dependencies, including a light secret-pattern scan and a nested-copy heuristic.
- Deterministic scoring: category weights (Tests 25, Security 25, Docs 15, CICD 15,
  Hygiene 10, Dependencies 10), severity deductions, and A-F grades.
- Markdown and JSON reports; a one-line summary on stderr; exit codes 0, 1, and 2.
- Optional LLM review (Security, Tests, Architecture) over any OpenAI-compatible
  API using only the standard library, with secret redaction and defensive parsing.
  Advisory only: it never changes the score.
- Read-only guarantee for the audited repository; temporary clones are always removed.
- GitHub Actions workflow (tests on Linux and Windows, build, self-audit gate),
  a Dockerfile (built and exercised in CI), a demo script, and a Makefile.

### Changed

- Credential-shaped strings in test files are now one aggregated minor finding
  (`secret-pattern-test`) instead of a critical per file, unless the file also holds an
  AWS key ID or private key. Found by running the tool on real repositories, where
  test fixtures zeroed the Security score.

### Fixed

- `nested-duplicate` now detects a renamed project copy whose manifests live in
  subfolders (found by auditing a real repository, where the first version missed it).

### Known limitations

- Heuristic checks; see [docs/CHECKS.md](docs/CHECKS.md).
- Dependency checking covers `requirements.txt` only.
- Cloning very large repositories can exceed the built-in 300 s timeout; clone manually and audit the folder.
- No prebuilt Docker image is published; build it locally from the `Dockerfile`.