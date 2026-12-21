#!/usr/bin/env python3
"""Launch freedesktop .desktop entries without a shell or toolkit parser.

The Quickshell DesktopEntry parser used by the shell splits POSIX single-quoted
`sh -c` expressions and drops field codes such as `%k`.  This helper is a
small, stdlib-only launcher: it reads the desktop entry, parses `Exec=`
following the XDG rules (including POSIX single quotes and XDG double quotes),
expands field codes, optionally wraps a terminal and starts the child detached.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

THEME_ENV_KEYS = (
    "QT_QPA_PLATFORMTHEME",
    "KDE_SESSION_VERSION",
    "XDG_MENU_PREFIX",
    "QT_QPA_PLATFORM",
)
TERMINALS = (
    "koral",
    "foot",
    "kitty",
    "alacritty",
    "ghostty",
    "wezterm",
    "konsole",
    "xdg-terminal-exec",
    "xterm",
)

# Keep the fallback constants in sync with kde_theme_sync.  This module runs
# under `python3 -ISB` when called from Quickshell, so the fallback must not
# depend on sys.path containing the script directory.
QT6_PLATFORMTHEME_DIRS = (
    "/usr/lib/qt6/plugins/platformthemes",
    "/usr/lib64/qt6/plugins/platformthemes",
    "/usr/lib/x86_64-linux-gnu/qt6/plugins/platformthemes",
    "/usr/lib/aarch64-linux-gnu/qt6/plugins/platformthemes",
    "/run/current-system/sw/lib/qt-6/plugins/platformthemes",
)
XDG_MENU_PATHS = (
    "/etc/xdg/menus/plasma-applications.menu",
    "/usr/share/xdg/menus/plasma-applications.menu",
)
_EMPTY_CODES = frozenset("fFuUdDnNvm")
_FIELD_CODES = _EMPTY_CODES | frozenset("kci")


class DesktopEntry(dict):
    """Mapping with case-insensitive lookups for the five desktop keys."""

    @staticmethod
    def _key(key: object) -> object:
        return key.lower() if isinstance(key, str) else key

    def __getitem__(self, key):
        return super().__getitem__(self._key(key))

    def get(self, key, default=None):
        return super().get(self._key(key), default)

    def __contains__(self, key):
        return super().__contains__(self._key(key))


def _unescape_desktop_value(value: str) -> str:
    out: list[str] = []
    i = 0
    n = len(value)
    while i < n:
        ch = value[i]
        if ch != "\\":
            out.append(ch)
            i += 1
            continue
        if i + 1 >= n:
            out.append("\\")
            break
        nxt = value[i + 1]
        if nxt == "s":
            out.append(" ")
        elif nxt == "n":
            out.append("\n")
        elif nxt == "t":
            out.append("\t")
        elif nxt == "r":
            out.append("\r")
        elif nxt == "\\":
            out.append("\\")
        else:
            # Preserve unknown escapes such as \" for the Exec parser.
            out.append("\\")
            out.append(nxt)
        i += 2
    return "".join(out)


def read_desktop_entry(path) -> DesktopEntry:
    raw = Path(path).read_text(encoding="utf-8", errors="replace")
    in_entry = False
    values: dict[str, str] = {}
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            in_entry = stripped == "[Desktop Entry]"
            continue
        if not in_entry or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key in ("Exec", "Path", "Terminal", "Name", "Icon"):
            values[key] = _unescape_desktop_value(value)
    return DesktopEntry({
        "exec": values.get("Exec", ""),
        "path": values.get("Path", ""),
        "terminal": values.get("Terminal", "").strip().lower() in ("true", "1"),
        "name": values.get("Name", ""),
        "icon": values.get("Icon", ""),
    })


def _split_exec_words(exec_string: str) -> list[str]:
    if not isinstance(exec_string, str):
        raise ValueError("Exec must be a string")
    if "\x00" in exec_string:
        raise ValueError("Exec contains NUL")
    tokens: list[str] = []
    current: list[str] = []
    started = False
    quote = ""
    i = 0
    n = len(exec_string)

    def flush() -> None:
        nonlocal current, started
        if started:
            tokens.append("".join(current))
            current = []
            started = False

    while i < n:
        ch = exec_string[i]
        if not quote:
            if ch.isspace():
                flush()
                i += 1
                continue
            if ch == "'":
                quote = "'"
                started = True
                i += 1
                continue
            if ch == '"':
                quote = '"'
                started = True
                i += 1
                continue
            if ch == "\\":
                if i + 1 >= n:
                    raise ValueError("unclosed escape in Exec")
                started = True
                current.append(exec_string[i + 1])
                i += 2
                continue
            started = True
            current.append(ch)
            i += 1
            continue
        if quote == "'":
            if ch == "'":
                quote = ""
                i += 1
                continue
            current.append(ch)
            i += 1
            continue
        # Double-quoted XDG argument.
        if ch == '"':
            quote = ""
            i += 1
            continue
        if ch == "\\":
            if i + 1 >= n:
                raise ValueError("unclosed quote in Exec")
            nxt = exec_string[i + 1]
            if nxt in '"`$\\':
                current.append(nxt)
            elif nxt == "\n":
                pass
            else:
                current.append("\\")
                current.append(nxt)
            i += 2
            continue
        current.append(ch)
        i += 1
    if quote:
        raise ValueError("unclosed quote in Exec")
    flush()
    return tokens


def _expand_token(token: str, desktop_path: str, name: str, icon: str) -> list[str]:
    if len(token) == 2 and token[0] == "%" and token[1] in _FIELD_CODES:
        code = token[1]
        if code == "k":
            return [desktop_path] if desktop_path else []
        if code == "c":
            return [name] if name else []
        if code == "i":
            return ["--icon", icon] if icon else []
        return []
    out: list[str] = []
    i = 0
    n = len(token)
    while i < n:
        ch = token[i]
        if ch != "%":
            out.append(ch)
            i += 1
            continue
        if i + 1 >= n:
            out.append("%")
            i += 1
            continue
        nxt = token[i + 1]
        if nxt == "%":
            out.append("%")
            i += 2
            continue
        if nxt in _EMPTY_CODES:
            i += 2
            continue
        if nxt == "k":
            out.append(desktop_path)
            i += 2
            continue
        if nxt == "c":
            out.append(name)
            i += 2
            continue
        if nxt == "i":
            out.append(icon)
            i += 2
            continue
        # Unknown or incomplete field code: keep it literally.  This keeps
        # shell snippets such as `printf %s` intact.
        out.append("%")
        out.append(nxt)
        i += 2
    return ["".join(out)]


def parse_exec(exec_string: str, *, desktop_path: str = "", name: str = "",
               icon: str = "") -> list[str]:
    if not isinstance(exec_string, str):
        raise ValueError("Exec must be a string")
    if "\x00" in exec_string or "\x00" in desktop_path or "\x00" in name or "\x00" in icon:
        raise ValueError("NUL byte in Exec")
    words = _split_exec_words(exec_string)
    argv: list[str] = []
    for word in words:
        argv.extend(_expand_token(word, desktop_path, name, icon))
    if not argv:
        raise ValueError("empty Exec command")
    if any("\x00" in item for item in argv):
        raise ValueError("NUL byte in command")
    return argv


def _application_dirs(env) -> list[str]:
    env = os.environ if env is None else env
    data_home = env.get("XDG_DATA_HOME") or ""
    if not data_home or not os.path.isabs(data_home):
        home = env.get("HOME") or os.path.expanduser("~")
        data_home = os.path.join(home, ".local/share")
    dirs = [os.path.join(data_home, "applications")]
    raw_dirs = env.get("XDG_DATA_DIRS") or ""
    roots = [item for item in raw_dirs.split(":") if item and os.path.isabs(item)]
    if not roots:
        roots = ["/usr/local/share", "/usr/share"]
    if not env.get('MAFU_NESTED') and not env.get('ANANTA_GUEST'):
        for export in (os.path.join(data_home, 'flatpak/exports/share'), '/var/lib/flatpak/exports/share'):
            if export not in roots and os.path.isdir(export):
                roots.append(export)
    dirs.extend(os.path.join(root, "applications") for root in roots)
    return dirs


def _validate_desktop_id(desktop_id) -> str:
    if not isinstance(desktop_id, str) or not desktop_id:
        raise ValueError("invalid desktop id")
    if "\x00" in desktop_id:
        raise ValueError("invalid desktop id")
    if desktop_id.startswith("/") or ".." in desktop_id:
        raise ValueError("invalid desktop id")
    parts = desktop_id.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError("invalid desktop id")
    stem = desktop_id[:-8] if desktop_id.endswith(".desktop") else desktop_id
    if not stem or stem.endswith("/"):
        raise ValueError("invalid desktop id")
    return desktop_id


def _slash_variants(stem: str) -> list[str]:
    hyphens = stem.count("-")
    if hyphens == 0:
        return [stem + ".desktop"]
    if hyphens > 8:
        return [stem + ".desktop", stem.replace("-", "/") + ".desktop"]
    variants: list[str] = []

    def walk(prefix: str, index: int) -> None:
        pos = stem.find("-", index)
        if pos < 0:
            variants.append(prefix + stem[index:] + ".desktop")
            return
        walk(prefix + stem[index:pos + 1], pos + 1)
        walk(prefix + stem[index:pos] + "/", pos + 1)

    walk("", 0)
    return variants


def _is_trusted_symlink_target(candidate: Path, root: Path, resolved: Path) -> bool:
    if not candidate.is_symlink() or resolved.suffix != '.desktop':
        return False
    owners = {candidate.lstat().st_uid, resolved.lstat().st_uid}
    if root.parts[-3:] == ('exports', 'share', 'applications'):
        return (owners <= {0, os.getuid()} and resolved.is_relative_to(root.parents[2] / 'app')
                and resolved.parts[-4:-1] == ('export', 'share', 'applications'))
    return (owners == {0} and str(root).startswith(('/usr/', '/run/current-system/', '/etc/profiles/', '/var/lib/snapd/'))
            and str(resolved).startswith(('/usr/', '/nix/store/', '/snap/', '/var/lib/flatpak/')))


def _safe_file(root: str, relative: str) -> str | None:
    if not relative or "\x00" in relative or relative.startswith("/"):
        return None
    if any(part in ("", ".", "..") for part in relative.split("/")):
        return None
    root_path = Path(root)
    candidate = root_path / relative
    try:
        resolved_root = root_path.resolve(strict=True)
        resolved = candidate.resolve(strict=True)
        if not resolved.is_file() or not (resolved.is_relative_to(resolved_root) or
                _is_trusted_symlink_target(candidate, resolved_root, resolved)):
            return None
    except (OSError, RuntimeError):
        return None
    return str(candidate)


def _recursive_find(root: str, target_stem: str) -> str | None:
    base = Path(root)
    if not base.is_dir():
        return None
    for directory, subdirs, files in os.walk(base, followlinks=False):
        subdirs[:] = [name for name in subdirs if not (Path(directory) / name).is_symlink()]
        for filename in files:
            if not filename.endswith(".desktop"):
                continue
            path = Path(directory) / filename
            try:
                relative = path.relative_to(base).as_posix()
            except ValueError:
                continue
            flattened = relative[:-8].replace("/", "-")
            if flattened != target_stem:
                continue
            found = _safe_file(root, relative)
            if found:
                return found
    return None


def find_desktop_file(desktop_id: str, env=None) -> str | None:
    desktop_id = _validate_desktop_id(desktop_id)
    stem = desktop_id[:-8] if desktop_id.endswith(".desktop") else desktop_id
    variants = _slash_variants(stem)
    for root in _application_dirs(env):
        if not os.path.isdir(root):
            continue
        for relative in variants:
            found = _safe_file(root, relative)
            if found:
                return found
        found = _recursive_find(root, stem)
        if found:
            return found
    return None


def _find_executable(command: str, env) -> str | None:
    if not command:
        return None
    if os.path.isabs(command) or "/" in command:
        if os.path.isfile(command) and os.access(command, os.X_OK):
            return command
        return None
    path = env.get("PATH")
    if path is None:
        path = os.defpath
    return shutil.which(command, path=path)


def wrap_terminal(argv: list[str], *, terminal_cmd: str = "", env=None) -> list[str]:
    source = os.environ if env is None else env
    prefix: list[str] | None = None
    if isinstance(terminal_cmd, str) and terminal_cmd.strip():
        candidate = terminal_cmd.strip()
        direct = _find_executable(candidate, source)
        if direct:
            prefix = [direct]
        else:
            try:
                parts = shlex.split(candidate)
            except ValueError:
                parts = []
            if parts:
                found = _find_executable(parts[0], source)
                if found:
                    prefix = [found, *parts[1:]]
    if prefix is None:
        for name in TERMINALS:
            found = _find_executable(name, source)
            if found:
                prefix = [found]
                break
    if prefix is None:
        return list(argv)
    if os.path.basename(prefix[0]) == "wezterm":
        return [*prefix, "start", "--", *argv]
    return [*prefix, "-e", *argv]


def _fallback_theme_env() -> dict[str, str]:
    found: dict[str, str] = {}
    kde = any(os.path.isfile(os.path.join(directory, "KDEPlasmaPlatformTheme6.so"))
              for directory in QT6_PLATFORMTHEME_DIRS)
    qt6ct = any(os.path.isfile(os.path.join(directory, "libqt6ct.so"))
                for directory in QT6_PLATFORMTHEME_DIRS)
    if kde:
        found["QT_QPA_PLATFORMTHEME"] = "kde"
        found["KDE_SESSION_VERSION"] = "6"
    elif qt6ct:
        found["QT_QPA_PLATFORMTHEME"] = "qt6ct"
    if any(os.path.exists(path) for path in XDG_MENU_PATHS):
        found["XDG_MENU_PREFIX"] = "plasma-"
    if found:
        found["QT_QPA_PLATFORM"] = "wayland;xcb"
    return found


def _detect_theme_env() -> dict[str, str]:
    here = os.path.dirname(os.path.abspath(__file__))
    inserted = False
    if here and here not in sys.path:
        sys.path.insert(0, here)
        inserted = True
    try:
        try:
            import kde_theme_sync
            detect = getattr(kde_theme_sync, "detect_theme_env", None)
        except Exception:
            detect = None
        if callable(detect):
            try:
                result = detect()
                if isinstance(result, dict):
                    return {str(key): str(value) for key, value in result.items()}
            except Exception:
                pass
    finally:
        if inserted:
            try:
                sys.path.remove(here)
            except ValueError:
                pass
    return _fallback_theme_env()


def launch_env(env) -> dict[str, str]:
    source = dict(os.environ if env is None else env)
    if source.get("MAFU_NESTED") or source.get("ANANTA_GUEST"):
        return source
    detected = _detect_theme_env()
    for key in THEME_ENV_KEYS:
        if key in detected and key not in source and detected[key]:
            source[key] = detected[key]
    return source


def _valid_cwd(raw, env) -> str | None:
    if isinstance(raw, str) and raw and os.path.isabs(raw):
        try:
            if os.path.isdir(raw):
                return raw
        except OSError:
            pass
    home = env.get("HOME") or ""
    if home and os.path.isabs(home):
        try:
            if os.path.isdir(home):
                return home
        except OSError:
            pass
    return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Launch a freedesktop .desktop entry safely.")
    parser.add_argument("--id", dest="desktop_id", default="")
    parser.add_argument("--exec", dest="exec_string", default=None)
    parser.add_argument("--workdir", default=None)
    parser.add_argument("--name", default=None)
    parser.add_argument("--icon", default=None)
    parser.add_argument("--terminal", action="store_true")
    parser.add_argument("--terminal-cmd", default="")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    env = dict(os.environ)
    try:
        found = ""
        entry = DesktopEntry()
        if args.desktop_id:
            found = find_desktop_file(args.desktop_id, env) or ""
            if not found and args.exec_string is None:
                print(f"desktop entry not found: {args.desktop_id}", file=sys.stderr)
                return 1
            if found:
                entry = read_desktop_entry(found)
        exec_string = args.exec_string if args.exec_string is not None else entry.get("exec", "")
        if not exec_string:
            print("missing Exec", file=sys.stderr)
            return 2
        name = args.name if args.name is not None else entry.get("name", "")
        icon = args.icon if args.icon is not None else entry.get("icon", "")
        workdir = args.workdir if args.workdir is not None else entry.get("path", "")
        terminal = bool(args.terminal or entry.get("terminal", False))
        command = parse_exec(exec_string, desktop_path=found, name=name, icon=icon)
        if terminal:
            command = wrap_terminal(command, terminal_cmd=args.terminal_cmd, env=env)
        cwd = _valid_cwd(workdir, env)
        child_env = launch_env(env)
        added = {key: value for key, value in child_env.items()
                 if key not in env or env.get(key) != value}
        if args.dry_run:
            print(json.dumps({"argv": command, "cwd": cwd, "env_added": added},
                             ensure_ascii=False))
            return 0
        subprocess.Popen(
            command,
            cwd=cwd,
            env=child_env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            close_fds=True,
        )
        return 0
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
