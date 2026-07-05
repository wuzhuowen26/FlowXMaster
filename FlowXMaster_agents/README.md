# FlowXMaster Agents

`FlowXMaster_agents/` is the Google ADK Agent side of FlowXMaster. It receives user tasks, calls the configured LLM, connects to the FlowXMaster Tools MCP SSE service, dispatches remote CFD tools, and returns generated model, mesh, simulation, and visualization results when available.

## Overview

The Agent side is responsible for:

- receiving user input from the ADK interface;
- calling the configured LLM through the current model settings;
- connecting to the FlowXMaster Tools MCP SSE service;
- orchestrating remote CFD workflow tools;
- returning clear links or descriptions for generated models, meshes, simulation logs, and visualization images.

## Relationship with FlowXMaster_tools

FlowXMaster uses a two-side architecture:

- `FlowXMaster_agents/`: Google ADK Agent side.
- `FlowXMaster_tools/`: remote MCP tools server side.

The Agent side does not directly run OpenFOAM, ParaView, or MPI. Those runtime dependencies are provided by the Tools side.

The Agent connects to the Tools MCP SSE endpoint through `CORE_MCP_SERVER_URL`.

If you use a hosted remote MCP service, your local Agent environment does not need OpenFOAM, ParaView, OSMesa, or MPI.

## Python Environment

Recommended local setup:

```bash
python -m venv adk-env
source adk-env/bin/activate
pip install --upgrade pip
pip install -r FlowXMaster_agents/requirements.txt
```

The default Agent requirements use the PyPI package name `bohr-agent-sdk`.

If your deployment requires the GitHub version of `bohr-agent-sdk`, install it manually instead of adding both variants to the requirements file:

```bash
pip install git+https://github.com/lhhhappy/bohr-agent-sdk.git
```

Do not install Tools-side heavy dependencies such as OpenFOAM, ParaView, `rembg`, `pyvista`, or `vtk` into the Agent environment unless your own deployment specifically needs them for another reason.

## Environment Variables

Common Agent-side variables include:

- `CORE_MCP_SERVER_URL`: MCP SSE endpoint for the Tools service.
- `DEEPSEEK_API_KEY`: LLM API key used by the current Agent configuration.
- `DEEPSEEK_API_BASE_URL`: LLM API base URL.
- `HTTP_PLUGIN_TYPE`: platform storage/execution plugin type, commonly `bohrium`.
- `BOHRIUM_USERNAME`: Bohrium username, if required by your runtime.
- `BOHRIUM_PASSWORD`: Bohrium password, if required by your runtime.
- `BOHRIUM_PROJECT_ID`: Bohrium project identifier.
- `BOHRIUM_ACCESS_KEY`: Bohrium access key used by the current `agent.py` configuration.
- `BOHRIUM_APP_KEY`: Bohrium app key used by the current `agent.py` configuration.
- `EVENT_VALUE`: optional photon billing event value.
- `SKU_ID`: optional photon billing SKU identifier.

Real keys, account names, passwords, and tokens should only be stored in a private `.env` file or platform secret manager.

`.env.example` may be committed. `.env` must not be committed.

## MCP Service Options

### Option A: Use the Public Hosted MCP Demo

Set the Agent-side MCP URL to the public hosted demo endpoint:

```bash
export CORE_MCP_SERVER_URL="https://chatcfd-v1-uuid1752456028.appspace.bohrium.com/sse?token=56bf2bd7c8414df7837258f1273e91a1"
```

This endpoint is intended as a public demo endpoint. With this option, the Agent connects to the hosted FlowXMaster Tools service, so you do not need to self-host OpenFOAM, ParaView, OSMesa, or MPI.

Then start the Agent with:

```bash
bash scripts/run_agent.sh
```

or:

```bash
adk web
```

Users can also try the deployed online app:

```text
https://www.bohrium.com/apps/designagent0812
```

### Option B: Self-Host FlowXMaster_tools

Start your own FlowXMaster Tools MCP server first, then point the Agent to that endpoint:

```bash
CORE_MCP_SERVER_URL=http://<tools-host>:50001/sse
```

For a local Tools server, this may be:

```bash
CORE_MCP_SERVER_URL=http://localhost:50001/sse
```

## Start Agent Web UI

From the repository root:

```bash
source adk-env/bin/activate
bash scripts/run_agent.sh
```

The wrapper loads `.env` if present, checks for `CORE_MCP_SERVER_URL`, checks that the `adk` command is available, and then starts:

```bash
adk web
```

ADK Web starts a local browser-based UI for chatting with the Agent. The startup command itself does not run a CFD workflow; real tool calls happen only after user interaction and successful MCP/LLM configuration.
## Main Files

- `agent.py`: defines the FlowXMaster ADK Agent and `create_agent()` logic.
- `config.json`: Agent / ADK configuration metadata.
- `requirements.txt`: Agent-side Python dependencies.
- `__init__.py`: Python package marker.
- `flowmaster.sh`: legacy or deployment-specific helper script. It is not the recommended general entry point.
- `scripts/run_agent.sh`: recommended wrapper script from the repository root.
- `adk web`: underlying ADK command used to launch the Agent Web UI.

Recommended startup from the repository root:

```bash
bash scripts/run_agent.sh
```

Or manually:

```bash
source adk-env/bin/activate
adk web
```
