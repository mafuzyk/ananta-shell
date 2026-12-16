"""Integrity format shared by the local installer and the in-session UI selector."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys


def _digest(value: str) -> str:
    if not re.fullmatch("[0-9a-f]{64}", value):
        raise ValueError("Use o SHA-256 completo, em minúsculas.")
    return value


def _plain(path: Path) -> None:
    if path.absolute() != path.resolve():
        raise ValueError(f"Caminho indireto: {path}")


def _manifest(root: Path, *, normalize=False) -> bytes:
    """Rebuild the legacy format from disk. Never open paths supplied by SHA256SUMS."""
    files, pending = [], [root]
    while pending:
        item = pending.pop()
        info = item.lstat()
        directory = stat.S_ISDIR(info.st_mode)
        if directory:
            entries = list(item.iterdir())
            if not entries:  # The legacy file list can't pin empty directories.
                raise ValueError(f"Diretório vazio: {item}")
            pending.extend(entries)
        elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError(f"Item inesperado na distribuição: {item}")
        elif item != root / "SHA256SUMS":
            files.append(item)
        mode = 0o755 if directory or item == root / "bin/jay" else 0o644
        if normalize:
            item.chmod(mode)
        elif stat.S_IMODE(info.st_mode) != mode:
            raise ValueError(f"Permissões inesperadas: {item}")
    for name in ("BUILD", "bin/jay", "laboratorio/session.py", "laboratorio/shell.qml"):
        if root / name not in files:
            raise ValueError(f"Falta {name} na distribuição.")
    lines = []
    for item in sorted(files):
        name = str(item.relative_to(root))
        if any(c in name for c in "\r\n\\"):
            raise ValueError(f"Nome incompatível com o manifesto: {name!r}")
        with item.open("rb") as handle:
            lines.append(hashlib.file_digest(handle, "sha256").hexdigest() + "  " + name + "\n")
    return "".join(lines).encode()


def verify(bundle: Path, expected: str | None = None) -> str:
    _plain(bundle)
    data = _manifest(bundle)
    digest = hashlib.sha256(data).hexdigest()
    if (bundle / "SHA256SUMS").read_bytes() != data or (
            expected is not None and digest != _digest(expected)):
        raise ValueError(f"A distribuição não corresponde ao SHA-256 esperado: {bundle}")
    return digest


# This is deliberately an allowlist. The IPC owner, lock, boot, helpers,
# profile/persistence, native bindings and all future files stay on the login release.
HOT_VIEWS = frozenset({
    "QuickControls.qml", "SystemControls.qml", "BarSettings.qml", "DesktopBar.qml",
    "SystemBar.qml", "Dashboard.qml", "WallpaperPicker.qml", "ClassicLauncher.qml",
    "RadialMenu.qml", "SpaceLauncher.qml", "ExitIcon.qml", "Translations.js",
})


def files(root):
    rows = (root / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    return {path: sha for sha, path in (line.split("  ", 1) for line in rows)}


def select_ui(pinned: Path, requested: str) -> dict:
    """Return a verified immutable URL. Never resolve a file through a live alias."""
    releases = pinned.parent
    if (releases.name != "releases" or not re.fullmatch("[a-f0-9]{16}", pinned.name)
            or pinned.name != (origin := verify(pinned))[:16]):
        raise ValueError("not-installed")
    if requested == "current":
        target = os.readlink(releases.parent / "current")
        if not re.fullmatch("releases/[a-f0-9]{16}", target):
            raise ValueError("invalid-target")
        candidate = releases.parent / target
    else:
        # Only the previous, already verified, complete digest is retained by QML.
        candidate = releases / _digest(requested)[:16]
    digest = verify(candidate, None if requested == "current" else requested)
    if candidate.name != digest[:16]:
        raise ValueError("wrong-id")
    source = candidate / "laboratorio/DesktopRuntime.qml"
    if not source.is_file():
        raise ValueError("missing-ui")
    a, b = files(pinned), files(candidate)
    for name in a.keys() | b.keys():
        if a.get(name) == b.get(name):
            continue
        relative = Path(name)
        if (relative.parent != Path("laboratorio") or relative.name not in HOT_VIEWS
                or name not in a or name not in b):
            raise ValueError("login-required")
    return {"sha":digest, "origin":origin, "url":source.as_uri()}


if __name__ == "__main__":
    try:
        if len(sys.argv)!=2 or os.environ.get("JAY_SHELL_SESSION")!="1":
            raise ValueError("not-in-session")
        print(json.dumps(select_ui(Path(__file__).resolve().parents[1], sys.argv[1])))
    except (OSError, ValueError) as error:
        reason = "login-required" if str(error)=="login-required" else "not-verified"
        print(json.dumps({"error":reason}))
        sys.exit(1)
