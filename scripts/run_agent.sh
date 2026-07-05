#!/usr/bin/env bash
set -euo pipefail

# Thin wrapper for starting the FlowXMaster Agent with Google ADK Web.
# This script loads local environment variables and starts `adk web`.
# It does not validate the remote MCP service, call an LLM, or run CFD tools.

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [[ -f ".env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source ".env"
  set +a
fi

if ! command -v adk >/dev/null 2>&1; then
  echo "ERROR: adk command not found. Activate your Agent environment and install google-adk."
  echo "Hint: pip install -r FlowXMaster_agents/requirements.txt"
  exit 1
fi

if [[ -z "${CORE_MCP_SERVER_URL:-}" ]]; then
  echo "WARNING: CORE_MCP_SERVER_URL is not set. The Agent may not be able to reach FlowXMaster_tools."
else
  echo "CORE_MCP_SERVER_URL is configured."
fi

if [[ ! -f "FlowXMaster_agents/agent.py" ]]; then
  echo "ERROR: FlowXMaster_agents/agent.py not found. Run this script from the repository checkout."
  exit 1
fi

echo "Starting FlowXMaster Agent with ADK Web..."
exec adk web