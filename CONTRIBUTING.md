# Contributing

Thanks for helping improve RepoSarthi.

## Setup

```bash
git clone https://github.com/Yogeshsingh123-LAB/RepoSarthi.git
cd RepoSarthi
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
make test
```

Python 3.11 or newer. `git` must be on your `PATH` for the clone and git-statistics
tests (they skip themselves if it is missing).

## Project rules

These are enforced by review and, where possible, by tests:

1. **Type hints everywhere. No placeholder or TODO code** - every function works.
2. **Small, single-purpose modules.** No file over 300 lines.
3. **Every module has tests** in `tests/`, named after the module (`tests/test_<module>.py`).
4. **Deterministic.** The same input repository must give the same static findings
   and score. Sort anything that comes from the filesystem.
5. **Never modify the audited repository.** Clones go to a temp directory that is
   cleaned up.
6. **LLM features degrade gracefully.** With no API key the tool runs fully in
   static-only mode and says so. LLM output must never change the score.
7. **Never print or store a matched secret.** Name the pattern type and the file only.

## Adding a check

See "Adding a check" in [docs/CHECKS.md](docs/CHECKS.md). In short: add the rule with
`@check(...)` in `reposarthi/checks.py`, add tests for the triggering and the
non-triggering case, and add a row to the table in `docs/CHECKS.md`.

## Pull request checklist

- [ ] `make test` passes
- [ ] New or changed behaviour has tests
- [ ] No file over 300 lines
- [ ] `docs/` and `README.md` updated if behaviour changed
- [ ] A note added to `DECISIONS.md` if you made a design decision
- [ ] `reposarthi audit . --no-llm --exclude examples --min-grade B` still passes

## Commit style

Short, imperative subject line (for example `add --exclude option`). One logical
change per commit where practical.