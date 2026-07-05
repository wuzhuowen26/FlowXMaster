# Tests

The current test suite contains lightweight smoke tests for repository hygiene and basic import safety.

These tests do not:

- call real Meshy APIs;
- run OpenFOAM;
- run ParaView;
- connect to a real MCP service;
- create external tasks;
- require real API keys.

Run the tests with:

```bash
pytest tests
```

For a fresh local environment, install the lightweight CI dependencies first:

```bash
pip install -r requirements-ci.txt
```

In CI, prefer disabling pytest's cache provider to avoid cache-write warnings in restricted environments:

```bash
pytest -p no:cacheprovider tests
```

If `pytest` is not installed, install it first:

```bash
pip install pytest
```

Future real CFD integration tests should live in a separate integration test area and be skipped by default unless explicitly enabled.