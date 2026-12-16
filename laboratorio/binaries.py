"""Central trusted executable resolver for distro-agnostic system binaries.

Resolves executables strictly from immutable, root-owned system directories
(never from arbitrary caller PATH) and verifies that each resolved realpath is
an executable regular file owned by uid 0 and not group/world-writable.
"""
from __future__ import annotations

import os
from pathlib import Path
import stat
import sys
from typing import Iterable

DEFAULT_ROOTS: tuple[str, ...] = (
    "/usr/bin",
    "/bin",
    "/usr/local/bin",
    "/run/current-system/sw/bin",
    "/run/wrappers/bin",
    "/run/current-system/profile/bin",
)

ENV_BINARIES: tuple[tuple[str, str], ...] = (
    ("ANANTA_QS", "qs"),
    ("ANANTA_GRIM", "grim"),
    ("ANANTA_WL_COPY", "wl-copy"),
    ("ANANTA_RECORDER", "wf-recorder"),
    ("ANANTA_FFMPEG", "ffmpeg"),
    ("ANANTA_FFPROBE", "ffprobe"),
    ("ANANTA_BUSCTL", "busctl"),
    ("ANANTA_SYSTEMCTL", "systemctl"),
    ("ANANTA_LOGINCTL", "loginctl"),
    ("ANANTA_HYPRLOCK", "hyprlock"),
    ("ANANTA_SYSTEMD_RUN", "systemd-run"),
    ("ANANTA_DDCUTIL", "ddcutil"),
    ("ANANTA_TIMEDATECTL", "timedatectl"),
    ("ANANTA_PW_PLAY", "pw-play"),
    ("ANANTA_QRENCODE", "qrencode"),
    ("ANANTA_CURL", "curl"),
)


def _valid_name(name: object) -> bool:
    return (
        isinstance(name, str)
        and bool(name)
        and name not in (".", "..")
        and "/" not in name
        and "\0" not in name
    )


def _trusted_dir(root: Path, trusted_uid: int) -> bool:
    if not root.is_absolute():
        return False
    try:
        info = root.stat()
    except OSError:
        return False
    return (
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == trusted_uid
        and not (info.st_mode & 0o022)
    )


def _trusted_file(target: Path, trusted_uid: int) -> bool:
    try:
        info = target.lstat()
    except OSError:
        return False
    return (
        stat.S_ISREG(info.st_mode)
        and info.st_uid == trusted_uid
        and not (info.st_mode & 0o022)
        and os.access(target, os.X_OK)
    )


def _iter_trusted_roots(roots: Iterable[str | Path], trusted_uid: int):
    seen: set[str] = set()
    for raw in roots:
        root = Path(raw)
        key = str(root)
        if key in seen:
            continue
        if _trusted_dir(root, trusted_uid):
            seen.add(key)
            yield root


def resolve(
    name: str,
    roots: Iterable[str | Path] = DEFAULT_ROOTS,
    *,
    trusted_uid: int = 0,
) -> str | None:
    """Resolve a bare executable name from trusted roots only."""
    if not _valid_name(name):
        return None
    for root in _iter_trusted_roots(roots, trusted_uid):
        candidate = root / name
        try:
            real = candidate.resolve(strict=True)
        except OSError:
            continue
        if _trusted_file(real, trusted_uid):
            return str(real)
    return None


def resolve_jay() -> str | None:
    """Also accept the Jay binary pinned by the dedicated Ananta login."""
    return resolve("jay", (*DEFAULT_ROOTS, "/usr/local/lib/ananta-jay/current/bin"))


def trusted_path(
    roots: Iterable[str | Path] = DEFAULT_ROOTS,
    *,
    trusted_uid: int = 0,
) -> str:
    """Build a safe PATH string containing only existing trusted root dirs."""
    valid = [str(root) for root in _iter_trusted_roots(roots, trusted_uid)]
    return os.pathsep.join(valid)


def is_trusted(
    path: str | Path,
    expected_name: str | None = None,
    roots: Iterable[str | Path] = DEFAULT_ROOTS,
    *,
    trusted_uid: int = 0,
) -> bool:
    """Verify that path resolves to a trusted executable reachable via roots."""
    if not path:
        return False
    if isinstance(path, str) and "\0" in path:
        return False
    candidate = Path(path)
    if not candidate.is_absolute():
        return False
    try:
        real = candidate.resolve(strict=True)
    except OSError:
        return False
    if not _trusted_file(real, trusted_uid):
        return False

    trusted_roots = list(_iter_trusted_roots(roots, trusted_uid))
    if not trusted_roots:
        return False

    if expected_name is not None:
        if not _valid_name(expected_name):
            return False
        for root in trusted_roots:
            entry = root / expected_name
            try:
                if entry.resolve(strict=True) == real:
                    return True
            except OSError:
                continue
        return False

    # Direct entry inside a trusted root (covers symlinks into /nix/store or /gnu/store).
    if candidate.parent in trusted_roots:
        return True
    resolved_roots = set()
    for root in trusted_roots:
        try:
            resolved_roots.add(root.resolve(strict=True))
        except OSError:
            continue
    if real.parent in resolved_roots:
        return True
    # Realpath itself (e.g. /nix/store/.../bin/foo) linked from a trusted root.
    for root in trusted_roots:
        entry = root / real.name
        try:
            if entry.resolve(strict=True) == real:
                return True
        except OSError:
            continue
    return False


def resolve_python(
    roots: Iterable[str | Path] = DEFAULT_ROOTS,
    *,
    trusted_uid: int = 0,
) -> str | None:
    """Resolve a trusted Python 3 interpreter, preferring sys.executable when trusted."""
    if sys.executable:
        candidate = Path(sys.executable)
        if candidate.is_absolute():
            try:
                real = candidate.resolve(strict=True)
            except OSError:
                real = None
            if real is not None and (
                is_trusted(candidate, roots=roots, trusted_uid=trusted_uid)
                or (
                    _trusted_file(real, trusted_uid)
                    and real.parts[:3] in (("/", "nix", "store"), ("/", "gnu", "store"))
                )
            ):
                return str(real)
    return resolve("python3", roots=roots, trusted_uid=trusted_uid)


def resolve_env_map(
    roots: Iterable[str | Path] = DEFAULT_ROOTS,
    *,
    trusted_uid: int = 0,
) -> dict[str, str]:
    """Return resolved ANANTA_* executable environment variables."""
    result: dict[str, str] = {}
    py_resolved = resolve_python(roots=roots, trusted_uid=trusted_uid)
    if py_resolved:
        result["ANANTA_PYTHON"] = py_resolved
    for env_key, program in ENV_BINARIES:
        found = resolve(program, roots=roots, trusted_uid=trusted_uid)
        if found:
            result[env_key] = found
    return result
