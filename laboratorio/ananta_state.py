#!/usr/bin/env python3
"""Shared state, cache, migration, and locking helpers for Ananta Shell."""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import shutil
import tempfile
import threading

DAILY_DIR = "ananta/daily"
EDITOR_DIR = "ananta/editor"
LEGACY_DIR = "jay-preview"
PREVIEW_CACHE_DIR = "ananta/preview"
SHELL_ENTRIES = ("shell.json", "perfis", "profile-assets", "profile-undo.json")


class StateLockError(RuntimeError):
    """Expected state lock failure."""


class StateLockBusy(StateLockError):
    """Another writer owns the profile lock."""


_writer = threading.local()


def _env_source(env: dict[str, str] | None = None):
    return os.environ if env is None else env


def state_home(env: dict[str, str] | None = None) -> Path:
    source = _env_source(env)
    raw = source.get("XDG_STATE_HOME") or ""
    if raw:
        return Path(raw).expanduser()
    home_dir = source.get("HOME") or ""
    if home_dir:
        return Path(home_dir) / ".local" / "state"
    return Path.home() / ".local" / "state"


def cache_home(env: dict[str, str] | None = None) -> Path:
    source = _env_source(env)
    home = source.get("XDG_CACHE_HOME") or ""
    if home and os.path.isabs(home):
        return Path(home)
    home_dir = source.get("HOME") or ""
    if home_dir:
        return Path(home_dir) / ".cache"
    try:
        return Path.home() / ".cache"
    except RuntimeError:
        return Path(tempfile.gettempdir()) / ".cache"


def is_daily_hyprland(env: dict[str, str] | None = None) -> bool:
    return is_daily_desktop(env) and _env_source(env).get('ANANTA_SESSION_BACKEND') == 'hyprland'


def is_daily_desktop(env: dict[str, str] | None = None) -> bool:
    source = _env_source(env)
    return (
        source.get("ANANTA_DAILY") == "1"
        and source.get("ANANTA_SESSION_BACKEND") in ('hyprland', 'niri', 'mangowc', 'labwc')
        and source.get("ANANTA_SESSION_ROLE") == "attached"
        and "MAFU_NESTED" not in source
    )


def state_dir(env: dict[str, str] | None = None) -> Path:
    base = state_home(env)
    if is_daily_desktop(env):
        return base / DAILY_DIR
    return base / EDITOR_DIR


def legacy_state_dir(env: dict[str, str] | None = None) -> Path:
    return state_home(env) / LEGACY_DIR


def preview_cache_dir(env: dict[str, str] | None = None) -> Path:
    return cache_home(env) / PREVIEW_CACHE_DIR


def _has_symlink_descendant(root: Path) -> bool:
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    if entry.is_symlink():
                        return True
                    if entry.is_dir(follow_symlinks=False):
                        stack.append(Path(entry.path))
        except OSError:
            return True
    return False


def _tighten_tree_permissions(root: Path) -> None:
    try:
        os.chmod(root, 0o700)
    except OSError:
        pass
    for dirpath, dirnames, filenames in os.walk(root, topdown=False, followlinks=False):
        for name in filenames:
            try:
                os.chmod(Path(dirpath) / name, 0o600)
            except OSError:
                pass
        for name in dirnames:
            try:
                os.chmod(Path(dirpath) / name, 0o700)
            except OSError:
                pass


def migrate_legacy_state(env: dict[str, str] | None = None) -> bool:
    if is_daily_desktop(env):
        return False
    legacy = legacy_state_dir(env)
    target = state_dir(env)
    try:
        if legacy.is_symlink() or not legacy.is_dir():
            return False
        if target.is_symlink() or target.parent.is_symlink():
            return False
        legacy_shell = legacy / "shell.json"
        if legacy_shell.is_symlink() or not legacy_shell.is_file():
            return False
        if (target / "shell.json").exists() or (target / "shell.json").is_symlink():
            return False
    except OSError:
        return False

    try:
        target.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(target, 0o700)
    except OSError:
        return False

    copied_any = False
    for name in SHELL_ENTRIES:
        src = legacy / name
        dst = target / name
        try:
            if src.is_symlink() or not src.exists():
                continue
            if dst.exists() or dst.is_symlink():
                continue
            if src.is_file():
                shutil.copy2(src, dst)
                os.chmod(dst, 0o600)
                copied_any = True
            elif src.is_dir():
                if _has_symlink_descendant(src):
                    continue
                shutil.copytree(src, dst, symlinks=False)
                _tighten_tree_permissions(dst)
                copied_any = True
        except OSError:
            continue
    return copied_any


@contextmanager
def profile_lock(directory: Path | None = None, env: dict[str, str] | None = None):
    target_dir = Path(directory) if directory is not None else state_dir(env)
    owner = (os.getpid(), target_dir)
    if getattr(_writer, "owner", None) == owner:
        yield
        return
    try:
        target_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    except OSError as exc:
        raise StateLockError("não consegui bloquear as operações de perfis") from exc
    previous = getattr(_writer, "owner", None)
    try:
        fd = os.open(target_dir / "profile.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    except OSError as exc:
        raise StateLockError("não consegui bloquear as operações de perfis") from exc
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise StateLockBusy("outra operação de perfis está em andamento; tente novamente") from exc
        except OSError as exc:
            raise StateLockError("não consegui bloquear as operações de perfis") from exc
        _writer.owner = owner
        yield
    finally:
        _writer.owner = previous
        os.close(fd)
