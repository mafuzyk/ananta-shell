"""One snapshot of Jay's normal workspaces for a visible Ananta launcher."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


def _rect(node):
    value = node.get("position")
    if not isinstance(value, dict):
        return None
    parts = tuple(value.get(k) for k in ("x1", "y1", "width", "height"))
    if (all(type(v) is int and abs(v) <= 1_000_000 for v in parts)
            and parts[2] > 0 and parts[3] > 0):
        return parts
    return None


def _text(value, limit):
    if isinstance(value, str) and len(value) <= limit and not re.search(r"[\x00-\x1f\x7f]", value):
        return value
    return ""


def _children(node):
    items = node.get("children")
    return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []


def windows(root, output):
    """Clip to the work area and retain only geometry and window matching fields."""
    if not isinstance(root, dict) or root.get("type") != "display":
        return []
    screen = next((n for n in _children(root)
                   if n.get("type") == "output" and n.get("output") == output), None)
    if not screen:
        return []
    result = []
    for space in _children(screen):
        if space.get("type") != "workspace" or space.get("workspace_type", "normal") != "normal":
            continue
        name = _text(space.get("workspace"), 128)
        box = _rect(space) or _rect(screen)
        if not name or not box:
            continue
        x, y, width, height = box
        stack = _children(space)[::-1]
        while stack and len(result) < 160:
            node = stack.pop()
            kind = node.get("type")
            if kind in ("float", "container"):
                stack.extend(reversed(_children(node)))
                continue
            if kind not in ("xdg-toplevel", "x-window") or node.get("workspace", name) != name:
                continue
            rect = _rect(node)
            if not rect:
                continue
            left, top, w, h = rect
            right, bottom = min(width, left - x + w), min(height, top - y + h)
            left, top = max(0, left - x), max(0, top - y)
            if right <= left or bottom <= top:
                continue
            result.append({
                "space": name, "app": _text(node.get("app_id") or node.get("x_class"), 256),
                "title": _text(node.get("title"), 1024), "visible": node.get("visible") is True,
                "x": left / width, "y": top / height, "w": (right - left) / width, "h": (bottom - top) / height,
            })
    # In tabbed layouts put the visible tile on top of its hidden siblings.
    return sorted(result, key=lambda item: item["visible"])


def snapshot(output, env):
    if env.get("JAY_SHELL_SESSION") != "1" or not re.fullmatch(r"[A-Za-z0-9_:.~-]{1,128}", output):
        return []
    runtime = Path(env.get("XDG_RUNTIME_DIR", ""))
    if (not runtime.is_absolute() or runtime.is_symlink() or not runtime.is_dir()
            or runtime.stat().st_uid != os.getuid()):
        return []
    # The tagged Wayland client socket has a different name from Jay's CLI
    # endpoint. Only select a unique local compositor in this runtime.
    sockets = [s for s in runtime.glob("wayland-*.jay") if re.fullmatch(r"wayland-\d+\.jay", s.name)
               and not s.is_symlink() and s.is_socket() and s.stat().st_uid == os.getuid()]
    if len(sockets) != 1:
        return []
    command = env.get("ANANTA_PREVIEW_JAY") or env.get("MAFU_JAY") or "jay"
    jay = shutil.which(command, path=env.get("PATH", os.defpath))
    if not jay:
        return []
    child = {"WAYLAND_DISPLAY": sockets[0].stem, "XDG_RUNTIME_DIR": str(runtime), "LC_ALL": "C.UTF-8"}
    process = subprocess.run([jay, "--json", "tree", "query", "-r", "root"],
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             env=child, timeout=1.8, check=True)
    if len(process.stdout) > 8 * 1024 * 1024:
        return []
    return windows(json.loads(process.stdout), output)


if __name__ == "__main__":
    try:
        data = snapshot(sys.argv[1], os.environ) if len(sys.argv) == 2 else []
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
        data = []
    print(json.dumps(data, allow_nan=False, separators=(",", ":")))
