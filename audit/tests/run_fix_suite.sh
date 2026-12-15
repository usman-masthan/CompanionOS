#!/bin/bash
# All provider traffic is mocked and databases are disposable.
set -euo pipefail
cd "$(dirname "$0")/../.."
test_python=${LIFEOS_AUDIT_PYTHON:-/workspace/work/lifeos-venv/bin/python}
scratch=$(mktemp -d)
env -i PATH=/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 LIFEOS_INTEGRATION_WORKERS=0 "$test_python" -m pytest -q -p no:cacheprovider --tb=short --basetemp "$scratch/pytest" tests audit/tests
for file in static/*.js; do node --check "$file"; done
env -i PATH=/usr/bin:/bin HOME="$HOME" PYTHONDONTWRITEBYTECODE=1 "$test_python" audit/tests/browser_flows.py
env -i PATH="$PATH" LIFEOS_AUDIT_PYTHON="$test_python" bash audit/tests/postgres_smoke.sh
