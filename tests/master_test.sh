#!/bin/bash
# v1 entry point, kept for muscle memory. The suite is pytest now.
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
PYTHON="${PYTHON:-python3}"
if [ -x .venv/bin/python ]; then PYTHON=.venv/bin/python; fi
exec "$PYTHON" -m pytest tests/ "$@"
