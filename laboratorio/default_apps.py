"""Read and update per-user XDG default applications via trusted tools only."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import binaries

DESKTOP_RE = re.compile(r"^[A-Za-z0-9._:@-]{1,160}\.desktop$")
MIME_TYPES = {
    "browser": ("x-scheme-handler/http", "x-scheme-handler/https", "text/html"),
    "files": ("inode/directory",),
    "editor": ("text/plain",),
    "images": ("image/png", "image/jpeg", "image/webp"),
    "media": ("audio/mpeg", "audio/flac", "audio/ogg"),
}
INVALID = "Pedido inválido para aplicativos padrões."
UNAVAILABLE = "xdg-mime não está disponível nesta sessão."
FAILED = "Não foi possível atualizar o aplicativo padrão no sistema."


def _env() -> dict[str, str]:
    env = {
        "PATH": binaries.trusted_path(),
        "LC_ALL": "C",
    }
    for key in ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_DATA_DIRS", "XDG_RUNTIME_DIR"):
        if key in os.environ:
            env[key] = os.environ[key]
    return env


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=4,
        shell=False,
        env=_env(),
    )


def _valid_desktop(value: object) -> bool:
    return (
        isinstance(value, str)
        and DESKTOP_RE.fullmatch(value) is not None
        and ".." not in value
    )


def _read_defaults(xdg_mime: str | None, xdg_settings: str | None) -> dict[str, str]:
    result: dict[str, str] = {}
    for category, mimes in MIME_TYPES.items():
        value = ""
        if category == "browser" and xdg_settings:
            try:
                proc = _run([xdg_settings, "get", "default-web-browser"])
                cand = proc.stdout.strip()
                if proc.returncode == 0 and _valid_desktop(cand):
                    value = cand
            except (OSError, subprocess.TimeoutExpired):
                pass
        if not value and xdg_mime:
            try:
                proc = _run([xdg_mime, "query", "default", mimes[0]])
                cand = proc.stdout.strip()
                if proc.returncode == 0 and _valid_desktop(cand):
                    value = cand
            except (OSError, subprocess.TimeoutExpired):
                pass
        if value:
            result[category] = value
    return result


def handle(payload: object) -> dict:
    if not isinstance(payload, dict):
        return {"ok": False, "error": INVALID}
    op = payload.get("op")
    xdg_mime = binaries.resolve("xdg-mime")
    xdg_settings = binaries.resolve("xdg-settings")
    if op == "read":
        return {
            "ok": True,
            "available": bool(xdg_mime or xdg_settings),
            "xdg": _read_defaults(xdg_mime, xdg_settings),
        }
    if op == "set":
        category = payload.get("category")
        desktop = payload.get("desktop")
        if category not in MIME_TYPES or not _valid_desktop(desktop):
            return {"ok": False, "error": INVALID}
        if not xdg_mime and not (category == "browser" and xdg_settings):
            return {"ok": False, "error": UNAVAILABLE}
        errors = False
        if category == "browser" and xdg_settings:
            try:
                if _run([xdg_settings, "set", "default-web-browser", desktop]).returncode != 0:
                    errors = True
            except (OSError, subprocess.TimeoutExpired):
                errors = True
        if xdg_mime:
            for mime in MIME_TYPES[category]:
                try:
                    if _run([xdg_mime, "default", desktop, mime]).returncode != 0:
                        errors = True
                except (OSError, subprocess.TimeoutExpired):
                    errors = True
        current = _read_defaults(xdg_mime, xdg_settings)
        if errors or current.get(category) != desktop:
            return {"ok": False, "error": FAILED, "xdg": current}
        return {"ok": True, "available": True, "xdg": current}
    return {"ok": False, "error": INVALID}


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1 or len(args[0]) > 4096:
        response = {"ok": False, "error": INVALID}
    else:
        try:
            response = handle(json.loads(args[0]))
        except ValueError:
            response = {"ok": False, "error": INVALID}
    print(json.dumps(response, ensure_ascii=False, separators=(",", ":")), flush=True)
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
