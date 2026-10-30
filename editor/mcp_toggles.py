"""editor/mcp_toggles.py - which MCP servers a project's spawned agents get.

State model (parallel to orchestrators.py):
  • Per project: `<projectRoot>/.mcp-disabled.json` = {"disabled": [key, ...]}.
    Missing file = every server on.
  • Workspace default: the same file at the workspace root (the landing-page
    toggles). No project reads it at run time; it is COPIED into a project at
    creation (seed_project), unless the new-project form sent its own pick.

A key is the server part of its tool names (`mcp__<key>__*`): a Woven server's
id from mcp-config.json (`chrome`, `claude_preview`), or the CLI's name for a
server from the user's own Claude setup (`claude_ai_Figma` for the claude.ai
Figma connector, see account_servers).

At spawn a switched-off Woven server is left out of the `--mcp-config` file.
The CLI loads the account servers itself, so those are denied instead
(`--disallowedTools=mcp__<key>`): their tools leave the model's context and
the CLI's context report, but the server still connects and its short server
instructions stay in the prompt.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from typing import Optional

_DISABLED_FILE = ".mcp-disabled.json"
_KEY_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")


def tool_key(name: str) -> str:
    """The CLI's name for a server inside its tool names: every character
    outside [A-Za-z0-9_-] becomes `_` ("claude.ai Figma" -> "claude_ai_Figma")."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(name or ""))


def _clean(ids) -> list:
    out, seen = [], set()
    for s in ids or []:
        if isinstance(s, str) and _KEY_OK.match(s) and s not in seen:
            seen.add(s)
            out.append(s)
    return out


def _path(root: Optional[str]) -> Optional[str]:
    return os.path.join(root, _DISABLED_FILE) if root else None


def load_disabled(root: Optional[str]) -> list:
    """Keys switched off for this project (or workspace default). Missing or
    unreadable file = none."""
    p = _path(root)
    if not p or not os.path.isfile(p):
        return []
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    return _clean(data.get("disabled")) if isinstance(data, dict) else []


def save_disabled(root: str, ids) -> list:
    if not root:
        raise ValueError("root required to save MCP toggles")
    cleaned = sorted(_clean(ids))
    p = _path(root)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"disabled": cleaned}, f, indent=2)
    os.replace(tmp, p)
    return cleaned


def set_enabled(root: str, key: str, enabled: bool) -> list:
    if not _KEY_OK.match(str(key or "")):
        raise ValueError("invalid server id")
    cur = set(load_disabled(root))
    if enabled:
        cur.discard(key)
    else:
        cur.add(key)
    return save_disabled(root, cur)


def seed_project(project_root: str, default_root: Optional[str], picked, known) -> list:
    """Write a NEW project's MCP toggles. `picked` is the new-project form's
    pick: "all", a list of keys to keep on (every other key in `known` goes
    off), or None to copy the workspace default."""
    if picked == "all":
        disabled = []
    elif isinstance(picked, (list, tuple, set)):
        keep = {str(x) for x in picked}
        disabled = [k for k in known if k not in keep]
    else:
        disabled = load_disabled(default_root)
    return save_disabled(project_root, disabled)


def _claude_config_path() -> str:
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~")
    return os.path.join(base, ".claude.json")


def account_servers() -> list:
    """MCP servers a spawned `claude` loads from the user's own setup, not
    from Woven: the claude.ai connectors the account has connected and the
    user-scope servers in ~/.claude.json. Names only - never a command,
    env or URL. Rows: {id: tool key, label, source: "claude.ai" | "user"}."""
    try:
        if os.path.getsize(_claude_config_path()) > 64 * 1024 * 1024:
            return []
        with open(_claude_config_path(), "r", encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        return []
    if not isinstance(cfg, dict):
        return []
    rows, seen = [], set()
    for name in cfg.get("claudeAiMcpEverConnected") or []:
        if not isinstance(name, str) or not name.strip():
            continue
        key = tool_key(name)
        if _KEY_OK.match(key) and key not in seen:
            seen.add(key)
            label = name[len("claude.ai "):] if name.startswith("claude.ai ") else name
            rows.append({"id": key, "label": label, "source": "claude.ai"})
    user = cfg.get("mcpServers")
    for name in (user.keys() if isinstance(user, dict) else []):
        key = tool_key(name)
        if _KEY_OK.match(key) and key not in seen:
            seen.add(key)
            rows.append({"id": key, "label": str(name), "source": "user"})
    return rows


def deny_rules(project_root: Optional[str]) -> list:
    """`mcp__<key>` deny rules for every server the project switched off.
    Woven's own are dropped from the config as well; their rule only matters
    when the filtered config could not be written."""
    return ["mcp__" + k for k in load_disabled(project_root)]


def write_config(servers: dict, cache_dir: str) -> Optional[str]:
    """A `--mcp-config` file carrying exactly `servers`, named by its content
    so concurrent spawns from projects with different toggles never share
    one. Machine-local (it may hold env values), under cache_dir. Returns
    its path, or None when it could not be written."""
    body = json.dumps({"mcpServers": servers}, indent=2, sort_keys=True)
    path = os.path.join(cache_dir, hashlib.sha1(body.encode("utf-8")).hexdigest()[:16] + ".json")
    if os.path.isfile(path):
        return path
    try:
        os.makedirs(cache_dir, mode=0o700, exist_ok=True)
        tmp = "%s.%d.tmp" % (path, os.getpid())
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(body)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
        return path
    except OSError:
        return None
