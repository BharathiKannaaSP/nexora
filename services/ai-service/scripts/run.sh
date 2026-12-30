#!/bin/sh
# Runs a command in the service's Python environment (uv manages Python 3.12
# and the dependencies). Without uv, prints how to get it instead of failing
# the whole `pnpm dev`.
if ! command -v uv >/dev/null 2>&1; then
  echo "ai-service: uv is not installed, skipping. Install it with: brew install uv"
  exit 0
fi
exec uv run "$@"
