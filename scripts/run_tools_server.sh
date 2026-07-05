#!/usr/bin/env bash
set -euo pipefail

# Thin wrapper for starting the existing FlowXMaster tools MCP server.
# This script does not reimplement the server. It validates environment
# variables, then delegates to the current tools-side entry point.

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [[ -f ".env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source ".env"
  set +a
fi

python scripts/check_env.py --mode tools

if [[ -f "FlowXMaster_tools/chatcfd.sh" ]]; then
  exec bash "FlowXMaster_tools/chatcfd.sh"
fi

exec python "FlowXMaster_tools/mcp_server.py"
