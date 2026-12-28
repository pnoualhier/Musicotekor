#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [ -x "$ROOT_DIR/.venv/bin/pytest" ]; then
  PYTEST="$ROOT_DIR/.venv/bin/pytest"
else
  PYTEST="$(command -v pytest)"
fi

exec "$PYTEST" -v tests/
