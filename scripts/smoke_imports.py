#!/usr/bin/env python3
"""Minimal smoke checks that avoid real Meshy/OpenFOAM/ParaView work."""

from __future__ import annotations

import importlib.util
import os
import shutil
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def report(name: str, ok: bool, detail: str = "") -> bool:
    status = "PASS" if ok else "FAIL"
    message = f"{status} {name}"
    if detail:
        message += f" - {detail}"
    print(message)
    return ok


def import_from_path(module_name: str, path: Path) -> None:
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load module spec for {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)


def check_import(module_name: str, relative_path: str) -> bool:
    path = REPO_ROOT / relative_path
    try:
        import_from_path(module_name, path)
        return report(relative_path, True, "import completed")
    except Exception as exc:  # noqa: BLE001 - smoke script should summarize all failures
        return report(relative_path, False, f"{type(exc).__name__}: {exc}")


def cleanup_import_artifacts() -> None:
    root_log = REPO_ROOT / "dpdispatcher.log"
    if root_log.exists():
        root_log.unlink()

    agent_sessions = REPO_ROOT / "FlowXMaster_agents" / ".agent_sessions"
    if agent_sessions.exists() and agent_sessions.is_dir():
        shutil.rmtree(agent_sessions, ignore_errors=True)

    logs_dir = REPO_ROOT / "FlowXMaster_tools" / "logs"
    if logs_dir.exists() and logs_dir.is_dir():
        try:
            if not any(logs_dir.iterdir()):
                logs_dir.rmdir()
        except OSError:
            pass

    for pycache in REPO_ROOT.rglob("__pycache__"):
        shutil.rmtree(pycache, ignore_errors=True)


def main() -> int:
    os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

    checks = [
        check_import("flowxmaster_tools_config_smoke", "FlowXMaster_tools/config.py"),
        check_import("flowxmaster_tools_server_smoke", "FlowXMaster_tools/src/server.py"),
        check_import("flowxmaster_agent_smoke", "FlowXMaster_agents/agent.py"),
    ]

    cleanup_import_artifacts()
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
