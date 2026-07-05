from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def _cleanup_runtime_artifacts() -> None:
    for relative in [
        "FlowXMaster_tools/logs",
        "FlowXMaster_agents/.agent_sessions",
        "dpdispatcher.log",
    ]:
        path = REPO_ROOT / relative
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        elif path.exists():
            path.unlink()

    for pycache in REPO_ROOT.rglob("__pycache__"):
        shutil.rmtree(pycache, ignore_errors=True)


def _import_from_path(module_name: str, relative_path: str):
    path = REPO_ROOT / relative_path
    spec = importlib.util.spec_from_file_location(module_name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_tools_config_imports_without_external_tasks():
    try:
        module = _import_from_path("flowxmaster_tools_config_test", "FlowXMaster_tools/config.py")
        assert hasattr(module, "GLM_API_KEY")
        assert hasattr(module, "Meshy_API_KEY")
    finally:
        _cleanup_runtime_artifacts()


def test_tools_server_imports_without_running_server():
    try:
        module = _import_from_path("flowxmaster_tools_server_test", "FlowXMaster_tools/src/server.py")
        assert hasattr(module, "mcp")
    finally:
        _cleanup_runtime_artifacts()


def test_agent_imports_without_runtime_artifacts():
    try:
        module = _import_from_path("flowxmaster_agent_import_test", "FlowXMaster_agents/agent.py")
        assert hasattr(module, "create_agent")
        assert not (REPO_ROOT / "dpdispatcher.log").exists()
        assert not (REPO_ROOT / "FlowXMaster_agents" / ".agent_sessions").exists()
        assert not list(REPO_ROOT.glob("*.log"))
    finally:
        _cleanup_runtime_artifacts()
