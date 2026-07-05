# FlowXMaster

FlowXMaster is a two-part CFD agent system that connects a Google ADK Agent with an MCP-based OpenFOAM / ParaView tools server.

It is a research prototype / experimental project for exploring AI-assisted computational fluid dynamics workflows from image-based geometry generation to OpenFOAM simulation and ParaView visualization.

## Architecture

FlowXMaster is intentionally split into two deployable components:

- `FlowXMaster_agents/`: Google ADK Agent side. It receives user tasks, calls the configured LLM, and orchestrates remote tools.
- `FlowXMaster_tools/`: MCP Tools server side. It exposes tools for Meshy reconstruction, geometry processing, OpenFOAM case setup, mesh generation, simulation execution, and ParaView visualization.

The Agent connects to the Tools MCP SSE endpoint through `CORE_MCP_SERVER_URL`.

```text
User -> FlowXMaster_agents -> CORE_MCP_SERVER_URL -> FlowXMaster_tools -> Meshy / OpenFOAM / ParaView
```

## Usage Modes

### Use the Hosted Demo MCP Service

If you do not want to deploy `FlowXMaster_tools` yourself, configure the Agent side with the public hosted demo MCP endpoint:

```bash
CORE_MCP_SERVER_URL=https://chatcfd-v1-uuid1752456028.appspace.bohrium.com/sse?token=56bf2bd7c8414df7837258f1273e91a1
```

This is a public hosted demo MCP endpoint provided for trial use. In this mode, your local machine does not need OpenFOAM, ParaView / `pvpython`, OSMesa, or MPI. Those system-level dependencies are provided by the hosted Tools environment.

The hosted service may be subject to availability or resource limits. Advanced users can still self-host `FlowXMaster_tools`.

Users can also try the deployed online app:

```text
https://www.bohrium.com/apps/designagent0812
```

### Self-Host Tools MCP Server

If you run your own Tools server, prepare:

- OpenFOAM;
- ParaView / `pvpython` with offscreen rendering support;
- MPI / `mpirun`;
- the `FlowXMaster_tools` Python environment;
- required API keys and runtime environment variables.

See [FlowXMaster_tools/README.md](FlowXMaster_tools/README.md) for the Tools-side setup and runtime details.

## Agent Setup

Agent dependencies and setup are documented in [FlowXMaster_agents/README.md](FlowXMaster_agents/README.md).

From the repository root, start the Agent Web UI with:

```bash
bash scripts/run_agent.sh
```

The Agent connects to the Tools service through `CORE_MCP_SERVER_URL`.

## Tools Setup

Tools dependencies, system runtime requirements, and MCP server startup are documented in [FlowXMaster_tools/README.md](FlowXMaster_tools/README.md).

From the repository root, start the Tools MCP server with:

```bash
bash scripts/run_tools_server.sh
```

A typical MCP SSE endpoint is:

```text
http://<tools-host>:50001/sse
```

## Environment Variables

Copy the example environment file and fill values locally:

```bash
cp .env.example .env
```

Do not commit `.env`. Real API keys, tokens, Bohrium credentials, private URLs, and local machine paths must be provided privately through `.env`, platform secrets, or deployment-specific configuration.

## Example Prompts

```text
Use the image at https://example.com/sample-vehicle-image.png to create a 3D model, prepare an OpenFOAM case for external airflow, run a basic steady CFD simulation, and return the mesh and final visualization images.
```

```text
I have uploaded a side-view image of a simple vehicle. Generate a CFD-ready 3D model, create a mesh, configure an OpenFOAM case for air flowing from front to back, and summarize the resulting drag-related outputs.
```

```text
Use three non-private reference images of the same object from front, side, and rear views. Reconstruct the geometry, prepare a refined mesh, run a simple external flow simulation, and visualize the pressure field and streamlines.
```

## Development Checks

Run lightweight local checks with:

```bash
python scripts/smoke_imports.py
pytest -p no:cacheprovider tests
```

The default GitHub Actions CI uses the same lightweight style. It does not call real Meshy APIs, start ADK Web, start the MCP server, run OpenFOAM, render with ParaView, or execute a full CFD workflow.

## Notes

- Docker support may be added later; this repository does not currently provide a Dockerfile or docker-compose file.
- OpenFOAM, ParaView / `pvpython`, OSMesa, and MPI are system-level dependencies for self-hosted Tools deployments and are not installed by pip.
- Keep `FlowXMaster_agents/` and `FlowXMaster_tools/` as separate components unless a future migration plan explicitly changes the architecture.

## Contributing and Security

- See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidelines.
- See [SECURITY.md](SECURITY.md) for credential handling and security reporting notes.

## License

MIT License. See [LICENSE](LICENSE).
