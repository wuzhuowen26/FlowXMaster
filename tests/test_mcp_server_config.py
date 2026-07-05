from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def _cleanup_runtime_artifacts() -> None:
    for pycache in REPO_ROOT.rglob("__pycache__"):
        shutil.rmtree(pycache, ignore_errors=True)


def _import_server(module_name: str):
    path = REPO_ROOT / "FlowXMaster_tools" / "src" / "server.py"
    spec = importlib.util.spec_from_file_location(module_name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_mcp_server_module_imports_with_env_overrides(monkeypatch):
    monkeypatch.setenv("MCP_HOST", "127.0.0.1")
    monkeypatch.setenv("MCP_PORT", "50123")

    try:
        module = _import_server("flowxmaster_tools_server_config_test")
        assert hasattr(module, "mcp")
    finally:
        _cleanup_runtime_artifacts()
