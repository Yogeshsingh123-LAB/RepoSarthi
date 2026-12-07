# Check catalogue

RepoSarthi ships 16 deterministic static checks. Every check has a stable id, a
category, a fixed severity, and a fixed suggestion. The same repository always
produces the same findings.

All paths in this document are relative to the audited project root. Files and
folders passed to `--exclude` are removed before any check runs. The folders
`.git`, `node_modules`, `__pycache__`, `.venv`, `dist`, and `build` are always
skipped.

## Summary

| Check id | Category | Severity | Fires when |
| --- | --- | --- | --- |
| `readme-missing` | Docs | critical | No README file at the project root. |
| `readme-thin` | Docs | minor | A root README exists but has fewer than 20 lines. |
| `license-missing` | Docs | major | No `LICENSE`, `LICENCE`, or `COPYING` file at the root. |
| `gitignore-missing` | Hygiene | minor | No `.gitignore` at the root. |
| `committed-db` | Hygiene | critical | Any `*.db`, `*.sqlite`, or `*.sqlite3` file in the tree. |
| `committed-env` | Security | critical | A file named `.env` exists (`.env.example` is fine). |
| `scratch-committed` | Hygiene | minor | A top-level `scratch/`, `tmp/`, or `temp/` directory. |
| `nested-duplicate` | Hygiene | major | A directory looks like a copy of the project inside itself. |
| `root-clutter` | Hygiene | minor | More than 8 `*.md` files at the root. |
| `tests-missing` | Tests | critical | No test files at all. |
| `tests-thin` | Tests | major | Tests exist but the test-to-source file ratio is below 0.10. |
| `ci-missing` | CICD | major | No CI configuration found. |
| `docker-missing` | CICD | minor | No Dockerfile and no docker-compose file at the root. |
| `deps-unpinned` | Dependencies | major | `requirements.txt` has lines without a version specifier. |
| `secret-pattern` | Security | critical | A non-test file contains a credential-shaped string (or any file holds an AWS key or private key). |
| `secret-pattern-test` | Security | minor | Test files contain loose `password = "..."`-style strings (one finding, however many files). |

## Details and edge cases

### Docs

- **`readme-missing`** - A root file named `README` or `README.*` (any case).
  A README in a subfolder does not count.
- **`readme-thin`** - Counts lines of the root README. Exactly 20 lines is not thin.
- **`license-missing`** - Accepts `LICENSE`, `LICENCE`, `COPYING` (and `.txt`,
  `.md` style variants of the first two), `UNLICENSE`.

### Hygiene

- **`committed-db`** - One finding listing the count and the first five paths.
- **`scratch-committed`** - Only *top-level* directories count; `src/tmp/` does not.
- **`root-clutter`** - Counts Markdown files directly at the root, not nested ones.
  The limit is 8, so exactly 8 is allowed.
- **`nested-duplicate`** - Two independent signals (see below).

#### How `nested-duplicate` decides

1. **Same name.** A directory named like the project folder (case-insensitive)
   that holds a README or a manifest, e.g. `shop/shop/README.md`.
2. **Mirrored layout.** A *top-level* directory that has its own README, has a
   manifest within two levels (for example `backend/requirements.txt` or
   `frontend/package.json`), and shares at least 3 entries (and at least half of its
   own entries) with the project root. This catches a copy under a different name,
   such as `credbridge/` inside `gig-Credit-Bridge-AA/`, while leaving monorepo
   siblings such as `frontend/` and `backend/` alone, because they do not mirror
   the root.

Limits: a heavily edited copy, or one sharing fewer than three top-level entries
with the root, is not detected. It is a heuristic, not a proof.

Manifests recognised: `requirements.txt`, `pyproject.toml`, `setup.py`,
`package.json`, `go.mod`, `Cargo.toml`, `pom.xml`.

### Security

- **`committed-env`** - Matches the file name `.env` exactly (any directory
  depth). `.env.example`, `.env.sample`, and similar names are not flagged.
- **`secret-pattern`** - Scans text files smaller than 1 MiB (files with NUL
  bytes in the first 8 KiB are treated as binary and skipped) for three pattern
  types:
  - AWS access key IDs
  - private key blocks (RSA, EC, OpenSSH, or generic)
  - hardcoded `api_key` / `secret` / `password` assignments with a quoted value
    of 8 or more characters (case-insensitive)

  One finding per file. The finding names the **pattern type and file only**; the
  matched value is never printed, logged, or stored.

#### Test files are scored differently

A loose `password = "..."` string is far more often fixture data in a test file than
a real secret, and one project with hundreds of test credentials would otherwise
zero out the whole Security category. So:

- In a **test file** (same definition as the Tests check below), a hit that is *only*
  the loose `api_key` / `secret` / `password` assignment is reported once, as a
  single **minor** `secret-pattern-test` finding listing the count and the first
  five paths. It costs 8% of Security however many files are involved.
- An **AWS access key ID** or a **private key block** is still a **critical**
  `secret-pattern` finding even inside a test file, and so is a test file that
  contains one of those *and* a loose assignment.
- Everything outside test files is unchanged.

The trade-off: a real password committed in a test file is now a minor finding.
Treat `secret-pattern-test` as a prompt to look, and prefer obviously fake values.

This is a light scan, not a replacement for a dedicated secret scanner. It will
miss other token formats and can produce false positives (for example a constant
whose *name* looks like a credential assignment).

### Tests

- **Test files** are any file under a directory named `tests` or `test`, or named
  `test_*.py`, `*_test.py`, `*.test.ts`, `*.spec.ts`, or `*_test.go`.
- **Source files** are files with a recognised extension (`.py`, `.js`, `.ts`,
  `.tsx`, `.java`, `.go`, `.rs`, `.c`, `.cpp`, `.php`, `.rb`) that are not test files.
- **`tests-missing`** fires on zero test files, regardless of language. If your
  project uses a test layout outside the patterns above, this check can be a
  false positive.
- **`tests-thin`** only fires when both test files and source files exist.

### CICD

- **`ci-missing`** - Accepts `.github/workflows/*.yml|yaml`, a root
  `.gitlab-ci.yml`, or a root `ci.yml` / `ci.yaml`. Other CI systems (Jenkins,
  CircleCI, Azure Pipelines) are not detected yet.
- **`docker-missing`** - Accepts `Dockerfile`, `Dockerfile.*`, `Containerfile`,
  `docker-compose.yml|yaml`, or `compose.yml|yaml` at the root.

### Dependencies

- **`deps-unpinned`** - Reads the shallowest `requirements.txt`. Blank lines,
  comments, and option lines (starting with `-`, such as `-r` and `-e`) are
  skipped. Any other line without `==`, `>=`, `<=`, or `~=` counts as unpinned.
  The finding reports the total and the first five offending lines.
  Other ecosystems (`package.json`, `go.mod`, ...) are not analysed yet.

## Check failures

If a check itself raises an unexpected error, the run does not abort. It emits an
`info` finding titled "Check failed to run: <check id>" and continues. Info
findings never reduce the score, so a broken check cannot silently lower a grade.

## Adding a check

Checks register themselves with the `@check(...)` decorator in
`reposarthi/checks.py`:

```python
@check(
    "my-rule", "Hygiene", "minor", "Short title",
    "What the user should do about it.",
)
def _my_rule(snapshot: RepoSnapshot) -> list[Evidence]:
    if everything_is_fine(snapshot):
        return []
    return [("What was observed.", "optional/path")]
```

Add tests for both the triggering and the non-triggering case, and add the rule
to the table above (a test checks that this document lists every registered check).
