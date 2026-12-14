#!/usr/bin/env bash
# Print a fixed status object. CI fixture, no side effects.
#
# Env:      none
# Requires: bash
# Status:   ok
set -euo pipefail

if [[ "${1:-}" == "--help" ]]; then
  echo "Usage: echo-status.sh"
  echo "Prints {\"status\":\"ok\"} on stdout."
  exit 0
fi

printf '{"status":"ok"}\n'
