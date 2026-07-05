#!/usr/bin/env python3
"""Check FlowXMaster environment variables without printing secret values."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Iterable


REPO_ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = REPO_ROOT / ".env"

SECRET_NAMES = {
    "DEEPSEEK_API_KEY",
    "MESHY_API_KEY",
    "GLM_API_KEY",
    "BOHRIUM_ACCESS_KEY",
    "BOHRIUM_APP_KEY",
    "BOHRIUM_USERNAME",
    "BOHRIUM_PASSWORD",
}

AGENT_REQUIRED = [
    "CORE_MCP_SERVER_URL",
    "DEEPSEEK_API_KEY",
    "BOHRIUM_ACCESS_KEY",
    "BOHRIUM_APP_KEY",
    "BOHRIUM_PROJECT_ID",
]

TOOLS_REQUIRED = [
    "MESHY_API_KEY",
    "GLM_API_KEY",
    "MCP_HOST",
    "MCP_PORT",
    "OPENFOAM_DIR",
    "OPENFOAM_NPROCS",
    "OPENFOAM_SOLVER",
    "FLOWXMASTER_WORKDIR",
]


def _parse_dotenv_line(line: str) -> tuple[str, str] | None:
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or "=" not in stripped:
        return None
    key, value = stripped.split("=", 1)
    key = key.strip()
    value = value.strip().strip('"').strip("'")
    if not key:
        return None
    return key, value


def load_env_file() -> None:
    """Load .env if present, preferring python-dotenv but not requiring it."""
    if not ENV_FILE.exists():
        return

    try:
        from dotenv import load_dotenv  # type: ignore
    except ImportError:
        print("INFO python-dotenv is not installed; using a minimal .env parser.")
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            parsed = _parse_dotenv_line(line)
            if parsed is None:
                continue
            key, value = parsed
            os.environ.setdefault(key, value)
        return

    load_dotenv(ENV_FILE, override=False)


def status_for(name: str) -> tuple[str, bool]:
    if name not in os.environ:
        return "MISSING", False
    if os.environ.get(name, "") == "":
        return "SET_BUT_EMPTY", False
    return "OK", True


def print_status(name: str, required: bool = True) -> bool:
    status, is_ok = status_for(name)
    suffix = " MASKED" if is_ok and name in SECRET_NAMES else ""
    marker = "required" if required else "optional"
    print(f"{name}: {status}{suffix} ({marker})")
    return is_ok


def check_paraview() -> bool:
    dir_status, dir_ok = status_for("PARAVIEW_DIR")
    root_status, root_ok = status_for("PARAVIEW_ROOT")

    print(f"PARAVIEW_DIR: {dir_status} (required alternative)")
    print(f"PARAVIEW_ROOT: {root_status} (required alternative)")

    if dir_ok or root_ok:
        print("PARAVIEW_PATH: OK")
        return True
    print("PARAVIEW_PATH: MISSING")
    return False


def check_mode(names: Iterable[str], include_paraview: bool = False) -> bool:
    ok = True
    for name in names:
        ok = print_status(name) and ok

    if include_paraview:
        ok = check_paraview() and ok

    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description="Check FlowXMaster environment variables.")
    parser.add_argument("--mode", choices=["agent", "tools", "all"], required=True)
    args = parser.parse_args()

    load_env_file()

    print(f"Mode: {args.mode}")
    if args.mode == "agent":
        ok = check_mode(AGENT_REQUIRED)
    elif args.mode == "tools":
        ok = check_mode(TOOLS_REQUIRED, include_paraview=True)
    else:
        ok = check_mode(AGENT_REQUIRED)
        ok = check_mode(TOOLS_REQUIRED, include_paraview=True) and ok

    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
