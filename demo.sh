#!/usr/bin/env bash
# Audit the intentionally bad sample repository and print the report.
#
# Usage: ./demo.sh [python-interpreter]     (default: $PYTHON, then "python")
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"
PYTHON_BIN="${1:-${PYTHON:-python}}"

echo "RepoSarthi demo: auditing examples/bad-repo (static-only, no API key needed)"
echo
"$PYTHON_BIN" -m reposarthi audit examples/bad-repo --no-llm