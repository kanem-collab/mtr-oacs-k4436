#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
MAX=10
for ((i=1; i<=MAX; i++)); do
  echo "=== pass $i ==="
  python3 render_appendix_item_subitem.py
  python3 validate_appendix_b.py
  if python3 audit_ml_coverage.py; then
    echo "Done: ML appendix complete after $i pass(es)."
    exit 0
  fi
done
echo "Stopped after $MAX passes; audit_ml_coverage still failing."
exit 1