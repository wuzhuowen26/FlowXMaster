from __future__ import annotations

import re
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]

PUBLIC_DEMO_MCP_URL = (
    "https://chatcfd-v1-uuid1752456028.appspace.bohrium.com/"
    "sse?token=56bf2bd7c8414df7837258f1273e91a1"
)

SKIP_DIR_NAMES = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".agent_sessions",
}

SKIP_RELATIVE_PREFIXES = {
    Path("docs/assets"),
    Path("examples/assets"),
}

SKIP_FILE_NAMES = {
    "test_no_secret_patterns.py",
}

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("long_sk_key", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b")),
    ("meshy_key", re.compile(r"\bmsy_[A-Za-z0-9_-]{16,}\b")),
    ("password_assignment", re.compile(r"(?i)\bpassword\s*=\s*[\"']?(?!\s*(?:$|#|\{|\$\{|<|MASKED|TBD|example|your_))[^\s\"'#]{8,}")),
    ("token_assignment", re.compile(r"(?i)\btoken\s*=\s*[\"']?(?!\s*(?:$|#|\{|\$\{|<|MASKED|TBD|example|your_))[^\s\"'#]{8,}")),
    ("secret_assignment", re.compile(r"(?i)\bsecret\s*=\s*[\"']?(?!\s*(?:$|#|\{|\$\{|<|MASKED|TBD|example|your_))[^\s\"'#]{8,}")),
    ("access_key_assignment", re.compile(r"(?i)\baccess_key\s*=\s*[\"']?(?!\s*(?:$|#|\{|\$\{|<|MASKED|TBD|example|your_))[^\s\"'#]{8,}")),
    ("app_key_assignment", re.compile(r"(?i)\bapp_key\s*=\s*[\"']?(?!\s*(?:$|#|\{|\$\{|<|MASKED|TBD|example|your_))[^\s\"'#]{8,}")),
    ("auth_query_url", re.compile(r"https?://[^\s\"']+\?(?:[^\s\"']*(?:token|key|secret|password)=)[^\s\"']+", re.IGNORECASE)),
]


def _is_probably_binary(path: Path) -> bool:
    try:
        chunk = path.read_bytes()[:2048]
    except OSError:
        return True
    return b"\0" in chunk


def _should_skip(path: Path) -> bool:
    relative = path.relative_to(REPO_ROOT)
    if path.name in SKIP_FILE_NAMES:
        return True
    if any(part in SKIP_DIR_NAMES for part in relative.parts):
        return True
    return any(relative == prefix or relative.is_relative_to(prefix) for prefix in SKIP_RELATIVE_PREFIXES)


def _iter_text_files():
    for path in REPO_ROOT.rglob("*"):
        if not path.is_file() or _should_skip(path) or _is_probably_binary(path):
            continue
        yield path


def _is_allowed_public_demo_match(risk_name: str, match: re.Match[str], text: str) -> bool:
    if risk_name == "auth_query_url":
        return match.group(0) == PUBLIC_DEMO_MCP_URL

    if risk_name != "token_assignment":
        return False

    line_start = text.rfind("\n", 0, match.start()) + 1
    line_end = text.find("\n", match.end())
    if line_end == -1:
        line_end = len(text)
    line = text[line_start:line_end]
    return PUBLIC_DEMO_MCP_URL in line


def test_no_obvious_secret_patterns_in_text_files():
    findings: list[str] = []

    for path in _iter_text_files():
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue

        relative = path.relative_to(REPO_ROOT).as_posix()
        for risk_name, pattern in PATTERNS:
            risky_matches = [
                match
                for match in pattern.finditer(text)
                if not _is_allowed_public_demo_match(risk_name, match, text)
            ]
            if risky_matches:
                findings.append(f"{relative}: {risk_name}")

    assert not findings, "Potential secret patterns found:\n" + "\n".join(findings)

