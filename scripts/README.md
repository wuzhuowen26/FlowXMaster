# Scripts

This directory contains thin helper scripts for FlowXMaster repository hygiene and early-stage runtime checks. These scripts are intentionally conservative and do not replace the existing agent or tools implementation.

## `scripts/check_env.py`

Checks required environment variables without printing real values.

Example commands:

```bash
python scripts/check_env.py --mode agent
python scripts/check_env.py --mode tools
python scripts/check_env.py --mode all
```

The script reads variables from the current shell environment. If a root `.env` file exists, it will try to load it. If `python-dotenv` is not installed, it falls back to a small built-in parser.

Output only reports status such as `OK`, `MISSING`, or `SET_BUT_EMPTY`. Secret-like variables are marked as `MASKED` when set.

If no `.env` file or shell environment variables are configured yet, `MISSING` is the expected result.

## `scripts/smoke_imports.py`

Runs minimal import and syntax checks.

It does not:

- call real Meshy APIs;
- run OpenFOAM;
- run ParaView;
- connect to a real MCP server;
- create external tasks.

The script imports:

- `FlowXMaster_tools/config.py`
- `FlowXMaster_tools/src/server.py`

For `FlowXMaster_agents/agent.py`, the script only performs a syntax / `py_compile` check. It does not directly import `agent.py` because that module currently has known import-time side effects, including runtime log creation and non-natural process exit behavior in some environments.

## `scripts/run_tools_server.sh`

Thin wrapper for the Tools / MCP server side.

It:

1. switches to the repository root;
2. sources `.env` if present without printing values;
3. runs `python scripts/check_env.py --mode tools`;
4. calls the existing `FlowXMaster_tools/chatcfd.sh` entry point if present;
5. falls back to `python FlowXMaster_tools/mcp_server.py` if the shell entry point is missing.

It does not rewrite MCP server startup logic.

## `scripts/run_agent.sh`

Thin wrapper for starting the Agent side with Google ADK Web.

It:

1. switches to the repository root;
2. sources `.env` if present without printing values;
3. checks whether `CORE_MCP_SERVER_URL` is set;
4. checks whether the `adk` command is available;
5. starts `adk web`.

The script does not validate the remote MCP service, call a real LLM, or run CFD tools by itself.