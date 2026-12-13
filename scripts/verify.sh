#!/usr/bin/env bash
# Run local verification checks for EvalForge.
# Requires uv (backend) and npm (frontend) on the host.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "==> Backend: sync, lint, format, tests"
(
  cd "$ROOT/backend"
  uv sync
  uv run ruff check .
  uv run ruff format --check .
  uv run pytest
)

echo "==> Frontend: lint, build"
(
  cd "$ROOT/frontend"
  npm ci
  npm run lint
  npm run build
)

echo "All checks passed."
