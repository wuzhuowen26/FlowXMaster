from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def _cleanup_runtime_artifacts() -> None:
    logs_dir = REPO_ROOT / "FlowXMaster_tools" / "logs"
    if logs_dir.exists():
        shutil.rmtree(logs_dir, ignore_errors=True)
    for pycache in REPO_ROOT.rglob("__pycache__"):
        shutil.rmtree(pycache, ignore_errors=True)


def _import_config():
    path = REPO_ROOT / "FlowXMaster_tools" / "config.py"
    spec = importlib.util.spec_from_file_location("flowxmaster_tools_config_env_test", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_environment_variables_are_readable(monkeypatch):
    monkeypatch.setenv("CORE_MCP_SERVER_URL", "http://localhost:50001/sse")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-value")
    monkeypatch.setenv("MESHY_API_KEY", "test-value")
    monkeypatch.setenv("GLM_API_KEY", "test-value")
    monkeypatch.setenv("MCP_HOST", "127.0.0.1")
    monkeypatch.setenv("MCP_PORT", "50001")

    import os

    assert os.environ["CORE_MCP_SERVER_URL"]
    assert os.environ["DEEPSEEK_API_KEY"]
    assert os.environ["MESHY_API_KEY"]
    assert os.environ["GLM_API_KEY"]
    assert os.environ["MCP_HOST"]
    assert os.environ["MCP_PORT"]


def test_tools_config_reads_provider_keys_from_environment(monkeypatch):
    monkeypatch.setenv("MESHY_API_KEY", "test-meshy-value")
    monkeypatch.setenv("GLM_API_KEY", "test-glm-value")

    try:
        module = _import_config()
        assert module.Meshy_API_KEY == "test-meshy-value"
        assert module.GLM_API_KEY == "test-glm-value"
    finally:
        _cleanup_runtime_artifacts()


def test_tools_config_allows_missing_provider_keys(monkeypatch):
    monkeypatch.delenv("MESHY_API_KEY", raising=False)
    monkeypatch.delenv("GLM_API_KEY", raising=False)

    try:
        module = _import_config()
        assert module.Meshy_API_KEY == ""
        assert module.GLM_API_KEY == ""
    finally:
        _cleanup_runtime_artifacts()
