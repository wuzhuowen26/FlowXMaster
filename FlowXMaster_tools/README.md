# FlowXMaster Tools

FlowXMaster Tools is the remote MCP tools server side of FlowXMaster. It exposes CFD workflow capabilities to the Agent side through an MCP SSE endpoint.

This folder is intended to run as a separate service from `FlowXMaster_agents/`. It can be hosted remotely, or deployed by users who prepare the required Python and system runtime environment.

## 1. Overview

`FlowXMaster_tools/` provides tools for the CFD workflow, including:

- image or image URL to 3D model generation;
- STL / geometry processing;
- OpenFOAM case generation;
- mesh generation and refinement;
- OpenFOAM simulation execution;
- ParaView / `pvpython` offscreen visualization;
- returning generated files, logs, and visualization results to the Agent side.

The tools are exposed as MCP tools by the server entry point in this folder.

## 2. Architecture Role

FlowXMaster uses a two-side architecture:

- `FlowXMaster_agents/`: Google ADK Agent side. It receives user tasks, plans the workflow, and calls remote tools.
- `FlowXMaster_tools/`: MCP tools server side. It wraps Meshy, OpenFOAM, ParaView, and helper utilities.

The Agent side connects to the Tools side through `CORE_MCP_SERVER_URL`, which should point to the Tools MCP SSE endpoint.

A typical Tools endpoint looks like:

```text
http://<tools-host>:50001/sse
```

For local testing, it may look like:

```text
http://localhost:50001/sse
```

## 3. Usage Modes

### Option A: Use a Hosted Remote MCP Service

If you do not want to run the Tools server locally, you can configure the Agent side to use a hosted FlowXMaster Tools MCP SSE URL:

```bash
CORE_MCP_SERVER_URL=<hosted-flowxmaster-tools-sse-url>
```

A public hosted MCP demo endpoint is available:

```text
https://chatcfd-v1-uuid1752456028.appspace.bohrium.com/sse?token=56bf2bd7c8414df7837258f1273e91a1
```

Notes:

- Users who only want to try FlowXMaster can use this endpoint from the Agent side.
- Users who want full control can still self-host `FlowXMaster_tools`.
- Self-hosting requires OpenFOAM, ParaView / `pvpython`, OSMesa, and MPI.
- Configure this URL in the Agent-side environment.
- If the hosted service requires authentication or allowlist access, contact the maintainer.
- When using a remote MCP service, your local machine does not need OpenFOAM, ParaView, OSMesa, or MPI.
- Those system dependencies are provided by the remote Tools service environment.

Do not paste private hosted URLs, tokens, or credentials into README files, issues, examples, or source code.

### Option B: Run Your Own Tools MCP Server

If you deploy your own Tools server, the host or container must provide the full runtime environment:

- Python dependencies for the Tools service;
- OpenFOAM for case generation, meshing, and solver execution;
- ParaView / `pvpython` with offscreen rendering support;
- OSMesa / Mesa software rendering support for headless rendering;
- MPI / `mpirun` for parallel OpenFOAM simulation when configured;
- environment variables for Meshy, GLM, Bohrium/DP, and runtime paths.

## 4. System-Level Runtime Dependencies

These are not pip dependencies and are not installed by `FlowXMaster_tools/requirements.txt`.

### OpenFOAM

The current reference runtime uses OpenFOAM 2406:

```bash
source /usr/lib/openfoam/openfoam2406/etc/bashrc
export OPENFOAM_PATH=/usr/lib/openfoam/openfoam2406
```

The tools may call OpenFOAM commands such as:

- `blockMesh`
- `snappyHexMesh`
- `checkMesh`
- `decomposePar`
- `reconstructPar`
- `simpleFoam`
- `pimpleFoam`

### ParaView / OSMesa

The current reference runtime uses a ParaView 5.13.3 OSMesa MPI Linux build with Python 3.10 bindings:

```bash
export PARAVIEW_ROOT=/opt/software/ParaView-5.13.3-osmesa-MPI-Linux-Python3.10-x86_64
export PATH="$PARAVIEW_ROOT/bin:$PATH"
export LD_LIBRARY_PATH="$PARAVIEW_ROOT/lib:$PARAVIEW_ROOT/lib/mesa:$LD_LIBRARY_PATH"
export PYTHONPATH="$PARAVIEW_ROOT/lib/python3.10/site-packages:$PYTHONPATH"
export OSMESA_LIBRARY="$PARAVIEW_ROOT/lib/mesa/libOSMesa.so"
export PARAVIEW_USE_OSMESA=1
export PARAVIEW_USE_OFFSCREEN_RENDERING=1
export LIBGL_ALWAYS_SOFTWARE=1
export MESA_GL_VERSION_OVERRIDE=3.3
export MESA_GLSL_VERSION_OVERRIDE=330
export DISPLAY=:99
```

`pvpython` and `paraview.simple` are provided by the ParaView runtime, not by pip.

### MPI / OpenMPI

For root or container-based MPI execution, these variables may be needed:

```bash
export OMPI_ALLOW_RUN_AS_ROOT=1
export OMPI_ALLOW_RUN_AS_ROOT_CONFIRM=1
```

Only set these when your container or server runtime requires them. MPI / `mpirun` itself must be provided by the system image or host.

## 5. Python Environment

There are two Python dependency files for the Tools side:

- `FlowXMaster_tools/requirements.txt`: compact direct Python dependencies for the Tools MCP server.
- `FlowXMaster_tools/environment-runtime.yml`: a fuller conda runtime reference curated from the online `OA` runtime environment.

`environment-runtime.yml` is not used by default CI and is not guaranteed to reproduce the runtime on every platform without manual validation.

OpenFOAM, ParaView, OSMesa, and MPI remain system-level dependencies even when using the conda reference file.

## 6. Environment Variables

From the repository root, copy the example environment file for local configuration:

```bash
cp .env.example .env
```

Fill only the values needed for your deployment. Important variables include:

- `MESHY_API_KEY`
- `GLM_API_KEY`
- `DEEPSEEK_API_KEY`, if the Agent side needs it
- `BOHRIUM_USERNAME`
- `BOHRIUM_PASSWORD`
- `BOHRIUM_PROJECT_ID`
- `CORE_MCP_SERVER_URL`, when the Agent connects to a remote Tools service
- `MCP_HOST`
- `MCP_PORT`
- `OPENFOAM_PATH` / `OPENFOAM_DIR`
- `PARAVIEW_ROOT` / `PARAVIEW_DIR`
- `FLOWXMASTER_WORKDIR`

Security notes:

- `.env.example` is safe to commit because it contains placeholders only.
- `.env` must not be committed.
- Do not write real API keys, account names, passwords, private URLs, or tokens into README files, examples, logs, or source code.

## 7. Start the MCP Server

The recommended wrapper from the repository root is:

```bash
bash scripts/run_tools_server.sh
```

The wrapper loads `.env` if present, runs the Tools environment check, and delegates to the existing Tools entry point.

The direct Python entry point is:

```bash
python FlowXMaster_tools/mcp_server.py
```

Depending on host and port settings, the MCP SSE endpoint is typically:

```text
http://localhost:50001/sse
```

or:

```text
http://<tools-host>:50001/sse
```

The Agent side should use this URL through `CORE_MCP_SERVER_URL`.

## 8. Main Files

- `mcp_server.py`: Tools MCP server entry point. It imports and registers tool implementations, then runs the MCP SSE server.
- `src/server.py`: FastMCP instance definition and host/port configuration.
- `tools/`: MCP tool implementations for model generation, mesh processing, OpenFOAM case management, simulation, and visualization orchestration.
- `pv_scripts/`: ParaView / `pvpython` scripts for offscreen visualization.
- `requirements.txt`: direct Python dependencies for the Tools runtime.
- `environment-runtime.yml`: fuller conda runtime reference environment for manual validation.
- `setup_paraview_complete.sh`: ParaView / OSMesa environment setup helper.
- `README.md`: this guide.

## 9. Notes and Limitations

- This folder does not install OpenFOAM, ParaView, OSMesa, or MPI by itself.
- Docker support may be added later; no Dockerfile or docker-compose file is finalized here yet.
- Default CI only runs lightweight import and pytest checks.
- Full CFD workflow execution requires external APIs, OpenFOAM, ParaView, MPI, and runtime credentials.
- Do not run real Meshy/OpenFOAM/ParaView workflows unless the required services, credentials, and system runtime are configured.
