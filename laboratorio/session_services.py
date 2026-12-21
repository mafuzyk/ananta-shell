"""Fail-safe bootstrap for daily desktop session services.

Only invoked from the user's own Hyprland session. Every step is optional:
a missing tool, portal or bus must never stop Ananta from starting.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import subprocess

import ananta_state
import binaries
import daily_install

SYSTEM_PORTAL_DIRS = (
    Path("/usr/share/xdg-desktop-portal"),
    Path("/usr/local/share/xdg-desktop-portal"),
)
KWALLET_INIT_PATHS = (
    "/usr/lib/kf6/pam_kwallet_init",
    "/usr/lib/pam_kwallet_init",
    "/usr/libexec/kf6/pam_kwallet_init",
    "/usr/libexec/pam_kwallet_init",
    "/usr/lib/x86_64-linux-gnu/libexec/pam_kwallet_init",
)
POLKIT_AGENT_PATHS = (
    "/usr/lib/polkit-kde-authentication-agent-1",
    "/usr/lib/kf6/polkit-kde-authentication-agent-1",
    "/usr/libexec/kf6/polkit-kde-authentication-agent-1",
    "/usr/lib/x86_64-linux-gnu/libexec/polkit-kde-authentication-agent-1",
    "/usr/lib/hyprpolkitagent",
    "/usr/libexec/hyprpolkitagent",
)
POLKIT_AGENT_COMMS = frozenset({
    "polkit-kde-auth",
    "hyprpolkitagent",
    "polkit-gnome-au",
    "lxqt-policykit-",
    "mate-polkit",
    "xfce-polkit",
})
_SYNC_VARS = (
    "XDG_DATA_DIRS",
    "WAYLAND_DISPLAY",
    "HYPRLAND_INSTANCE_SIGNATURE",
    "XDG_CURRENT_DESKTOP",
    "XDG_SESSION_TYPE",
    "QT_QPA_PLATFORMTHEME",
    "KDE_SESSION_VERSION",
    "XDG_MENU_PREFIX",
    "QT_QPA_PLATFORM",
    "PAM_KWALLET5_LOGIN",
)
_PORTAL_CONF = b"[preferred]\ndefault=hyprland;gtk\n"
_WLR_PORTAL = (b"[preferred]\ndefault=gtk\norg.freedesktop.impl.portal.ScreenCast=wlr\n"
               b"org.freedesktop.impl.portal.Screenshot=wlr\norg.freedesktop.impl.portal.Inhibit=none\n")
_PORTALS = {
    "hyprland": ("hyprland", _PORTAL_CONF),
    "niri": ("niri", b"[preferred]\ndefault=gnome;gtk;\norg.freedesktop.impl.portal.Access=gtk;\n"
             b"org.freedesktop.impl.portal.Notification=gtk;\n"),
    "mangowc": ("mango", _WLR_PORTAL),
    "labwc": ("labwc", _WLR_PORTAL),
}
_ERRORS = (OSError, ValueError, subprocess.SubprocessError, daily_install.Conflict)


def _trusted_system_exec(path_str: str, *, trusted_uid: int = 0) -> str:
    if not isinstance(path_str, str) or not path_str or "\0" in path_str:
        return ""
    candidate = Path(path_str)
    if not candidate.is_absolute():
        return ""
    try:
        if candidate.resolve(strict=True) != candidate:
            return ""
        info = candidate.lstat()
    except OSError:
        return ""
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != trusted_uid
        or (info.st_mode & 0o022)
        or not os.access(candidate, os.X_OK)
    ):
        return ""
    return str(candidate)


def has_session_bus(env) -> bool:
    if env.get("DBUS_SESSION_BUS_ADDRESS"):
        return True
    runtime = env.get("XDG_RUNTIME_DIR")
    if runtime:
        try:
            return os.path.exists(os.path.join(runtime, "bus"))
        except (OSError, ValueError):
            return False
    return False


def session_services_pref_path(env) -> Path | None:
    if not env.get("HOME"):
        return None
    return ananta_state.state_home(env) / "ananta" / "session-services.json"


def session_services_enabled(env) -> bool:
    path = session_services_pref_path(env)
    if path is None:
        return True
    try:
        if not os.path.lexists(path):
            return True
        info = path.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or stat.S_ISLNK(info.st_mode)
            or info.st_uid != os.getuid()
            or (info.st_mode & 0o022)
            or info.st_size > 4096
        ):
            return True
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            if not os.path.samestat(info, os.fstat(fd)):
                return True
            raw = os.read(fd, 4097)
        finally:
            os.close(fd)
        if len(raw) > 4096:
            return True
        data = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError):
        return True
    if not isinstance(data, dict):
        return True
    return bool(data.get("enabled", True))


def set_session_services_enabled(env, enabled: bool) -> Path:
    path = session_services_pref_path(env)
    daily_install.require(path is not None, "Diretório pessoal ausente.")
    folder = path.parent
    if not os.path.lexists(folder):
        missing = []
        current = folder
        while not os.path.lexists(current):
            missing.append(current)
            if current.parent == current:
                break
            current = current.parent
        for item in reversed(missing):
            item.mkdir(mode=0o700)
    daily_install.checked_folder(folder)
    if os.path.lexists(path):
        daily_install.require(not os.path.islink(path), "O arquivo de serviços de sessão é indireto.")
    payload = (json.dumps({"enabled": bool(enabled)}, indent=2) + "\n").encode("utf-8")

    def unchanged():
        if os.path.lexists(path):
            daily_install.require(
                not os.path.islink(path), "O arquivo de serviços de sessão é indireto."
            )

    daily_install.atomic(path, payload, 0o600, unchanged)
    return path


def ensure_portal_config(env, *, system_dirs=SYSTEM_PORTAL_DIRS) -> Path | None:
    backend = env.get("ANANTA_SESSION_BACKEND", "hyprland")
    if backend not in _PORTALS:
        return None
    desktop, payload = _PORTALS[backend]
    filename = desktop + "-portals.conf"
    for folder in system_dirs:
        try:
            if (Path(folder) / filename).exists():
                return None
        except OSError:
            continue
    home_raw = env.get("HOME")
    if not home_raw:
        return None
    home = Path(home_raw)
    if not home.is_dir():
        return None
    root = daily_install._config_root(env)
    parent = root / "xdg-desktop-portal"
    target = parent / filename
    if os.path.lexists(target):
        return None
    if not os.path.lexists(parent):
        parent.mkdir(mode=0o700)
    daily_install.checked_folder(parent)

    def unchanged():
        daily_install.require(
            not os.path.lexists(target),
            "O arquivo de portais mudou durante a preparação.",
        )

    daily_install.atomic(target, payload, 0o644, unchanged)
    return target


def ensure_user_dirs(env) -> bool:
    home_raw = env.get("HOME")
    if not home_raw:
        return False
    home = Path(home_raw)
    if not home.is_dir():
        return False
    config = Path(env.get("XDG_CONFIG_HOME") or home / ".config")
    if os.path.exists(config / "user-dirs.dirs"):
        return False
    exe = binaries.resolve("xdg-user-dirs-update")
    if not exe:
        return False
    try:
        result = subprocess.run(
            [exe],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=4,
            env=env,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def sync_session_env(env) -> bool:
    exe = binaries.resolve("dbus-update-activation-environment")
    if not exe:
        return False
    names = [name for name in _SYNC_VARS if name in env]
    backend = env.get('ANANTA_SESSION_BACKEND')
    if backend in ('niri', 'mangowc', 'labwc'):
        names.extend(name for name in ('DISPLAY', 'NIRI_SOCKET' if backend == 'niri' else
                     'MANGO_INSTANCE_SIGNATURE' if backend == 'mangowc' else 'LABWC_PID') if name in env)
    if not names:
        return False
    try:
        result = subprocess.run(
            [exe, "--systemd", *names],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=3,
            env=env,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def _start_systemd_unit(env, unit: str) -> bool:
    exe = binaries.resolve("systemctl")
    if not exe:
        return False
    try:
        probe = subprocess.run(
            [exe, "--user", "cat", unit],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=2,
            env=env,
        )
        if probe.returncode != 0:
            return False
        result = subprocess.run(
            [exe, "--user", "start", "--no-block", unit],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=3,
            env=env,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def _polkit_running(env, *, proc_root: Path = Path("/proc")) -> bool:
    exe = binaries.resolve("systemctl")
    if exe:
        for unit in ("plasma-polkit-agent.service", "hyprpolkitagent.service"):
            try:
                result = subprocess.run(
                    [exe, "--user", "is-active", "--quiet", unit],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=2,
                    env=env,
                )
            except (OSError, subprocess.SubprocessError):
                continue
            if result.returncode == 0:
                return True
    uid = os.getuid()
    try:
        entries = list(Path(proc_root).iterdir())
    except OSError:
        return False
    for entry in entries:
        if not entry.name.isdigit():
            continue
        try:
            if entry.lstat().st_uid != uid:
                continue
            comm = (entry / "comm").read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            continue
        if comm in POLKIT_AGENT_COMMS:
            return True
    return False


def start_kwallet(env, *, init_paths=KWALLET_INIT_PATHS, trusted_uid=0) -> str:
    if _start_systemd_unit(env, "plasma-kwallet-pam.service"):
        return "systemd:plasma-kwallet-pam.service"
    if env.get("PAM_KWALLET5_LOGIN"):
        for raw in init_paths:
            exe = _trusted_system_exec(raw, trusted_uid=trusted_uid)
            if not exe:
                continue
            try:
                subprocess.Popen(
                    [exe],
                    start_new_session=True,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    env=env,
                )
            except OSError:
                continue
            return exe
    return ""


def start_polkit_agent(
    env, *, agent_paths=POLKIT_AGENT_PATHS, proc_root=Path("/proc"), trusted_uid=0
) -> str:
    if _polkit_running(env, proc_root=proc_root):
        return "already-running"
    for unit in ("plasma-polkit-agent.service", "hyprpolkitagent.service"):
        if _start_systemd_unit(env, unit):
            return "systemd:" + unit
    for raw in agent_paths:
        exe = _trusted_system_exec(raw, trusted_uid=trusted_uid)
        if not exe:
            continue
        try:
            subprocess.Popen(
                [exe],
                start_new_session=True,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=env,
            )
        except OSError:
            continue
        return exe
    return ""


def bootstrap_desktop_services(env) -> dict[str, str]:
    if any(env.get(key) for key in ("ANANTA_GUEST", "MAFU_NESTED", "WAYLAND_SOCKET")):
        return {}
    if not has_session_bus(env):
        return {}
    summary = {"session_env": "", "portal": "", "user_dirs": "", "kwallet": "", "polkit": ""}
    try:
        services_enabled = session_services_enabled(env)
    except _ERRORS:
        services_enabled = True
    try:
        summary["session_env"] = str(sync_session_env(env))
    except _ERRORS:
        pass
    try:
        if services_enabled:
            portal = ensure_portal_config(env)
            summary["portal"] = str(portal) if portal else ""
    except _ERRORS:
        pass
    try:
        summary["user_dirs"] = str(ensure_user_dirs(env))
    except _ERRORS:
        pass
    if services_enabled:
        try:
            summary["kwallet"] = start_kwallet(env)
        except _ERRORS:
            pass
        try:
            summary["polkit"] = start_polkit_agent(env)
        except _ERRORS:
            pass
    return summary
