# Contributing

FlowXMaster is currently a research prototype / experimental project. Contributions should be small, explicit, and careful around the CFD execution chain.

## Before Opening a Pull Request

- Do not include API keys, tokens, account names, passwords, private service URLs, or local machine paths.
- Do not commit runtime artifacts such as logs, cache directories, generated meshes, generated images, or temporary OpenFOAM outputs.
- If your change touches core tools, clearly state whether it affects the Meshy, OpenFOAM, or ParaView workflow.
- Prefer small pull requests with one focused purpose.
- Keep `FlowXMaster_agents/` and `FlowXMaster_tools/` as separate components unless a migration plan explicitly says otherwise.

## Tests

Minimal tests will be added in a later phase. Until then, contributors should at least perform a secret scan and basic import or syntax checks that do not call real external APIs.

## Documentation

When adding new setup steps or environment variables, update the root README or the relevant subdirectory README and avoid including real credentials or private deployment details.
