#!/usr/bin/env bash
# Portable daily refresh wrapper for the historical-index-api repo.
# Suitable for `cron`, systemd timers, or any other scheduler.
#
# Recommended crontab entry (6 AM Eastern, Mon-Sat):
#   0 6 * * 1-6 TZ=America/New_York /path/to/historical-index-api/automation/cron-example.sh

set -euo pipefail

# Resolve repo root from this script's location so the wrapper is path-agnostic.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

cd "$REPO_ROOT/ingest"

# Use the project venv if present, otherwise fall back to system python3.
if [ -x "$REPO_ROOT/.venv/bin/python3" ]; then
  PYTHON="$REPO_ROOT/.venv/bin/python3"
else
  PYTHON="$(command -v python3)"
fi

echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) historical-index-api refresh ==="
"$PYTHON" update_indices.py
echo "=== done ==="
