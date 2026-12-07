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
