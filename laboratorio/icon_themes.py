#!/usr/bin/env python3
"""Local icon/cursor theme catalog and batch application-icon resolver.

CLI contract (stdlib only, no writes):
    python3 -ISB icon_themes.py

Reads exactly one bounded UTF-8 JSON line from stdin:
    {"action":"list"}
    {"action":"resolve","theme":"Adwaita","names":["firefox",...],"size":48}

Writes exactly one compact ASCII JSON line to stdout:
    {"ok":bool,"reason":str,
     "icons":[{"id":str,"name":str},...],
     "cursors":[{"id":str,"name":str},...],
     "paths":{name:"/absolute/path.png"|"/absolute/path.svg"}}

Integration contract:
- Keys always appear in the order above. `list` fills `icons` and `cursors`
  (sorted by theme id) and returns `paths` as {}. `resolve` returns only the
  requested names that exist as regular .png/.svg files in `paths`; unknown
  names are omitted, `icons` and `cursors` are [] so the reply stays small.
  Exit status is 0 only when ok=true.
- Theme id is the directory name; friendly `name` comes from the cleaned
  `Name=` entry of index.theme (at most 80 characters), falling back to the id.
  `icons` contains non-hidden themes that declare icon directories or have no
  cursors/ entry; `cursors` contains non-hidden themes with at least one valid
  local entry under cursors/ (including aliases that resolve inside the
  authorized roots).
- Root precedence: verified session HOME's .icons and .local/share/icons,
  then trusted XDG_DATA_DIRS icons roots (for example
  /run/current-system/sw/share/icons on NixOS), then
  /usr/local/share/icons and /usr/share/icons. User roots are used only
  when the shared power_actions.py gate accepts a managed Jay or attached
  Hyprland session (no MAFU_NESTED/WAYLAND_SOCKET, never editor/lab, identity
  confirmed). In lab/editor/MAFU_NESTED or any unverified environment only
  system roots are consulted. HOME is the absolute physical (realpath) HOME
  of that verified environment.
- index.theme is parsed as strict INI with [Icon Theme], strict UTF-8 and
  MAX_INDEX_BYTES. Hidden=true themes are omitted from the catalog but remain
  resolvable by id. Directories and ScaledDirectories supply sections with
  Size, Scale, Type (Fixed, Threshold or Scalable), Threshold, MinSize,
  MaxSize and Context. Other subdirectory names/contexts are honored.
- Resolution checks the requested theme first, then Inherits depth-first in
  declared order, ignoring missing parents and cycles, with at most 8 parents
  per theme and 16 themes in the whole chain. hicolor is always appended last
  (once). Within a theme, exact Size wins over Threshold/Scalable, Scale=1
  wins over scaled copies, and PNG is preferred over SVG in the same
  directory. Only .png and .svg files are considered.
- Security: theme ids and icon names must be safe ASCII freedesktop tokens
  (no separators, control characters or `..`). At most 128 names per request,
  identifiers up to 128 characters, size 1..1024 (default 48). Theme
  directories, index.theme, icon files and symlinks are resolved with
  realpath and accepted only if the final target is a regular file/directory
  inside the canonical authorized roots. Escaping/looping symlinks are
  ignored; unsafe request identifiers fail the request.
- Only index.theme and cursors/ directory metadata are read (bounded).
  Images are never opened or decoded; no command, network, installation,
  config or persistent index is used.
- Limits: input bytes 65536; index.theme bytes 65536; 128 names/request;
  size 1..1024; 256 catalog themes; 512 index sections; 256 icon directories
  per theme; 8 inherited parents per theme; 16 themes per inheritance chain;
  256 root entries per root; 256 cursor entries examined per theme. Larger
  declarations are ignored/truncated deterministically where noted.

Reason codes: "" success, "usage" unexpected argv, "bad-request" malformed
input/schema/values, "too-many-names", "invalid-theme", "theme-not-found",
"invalid-name", "error" internal failure.
"""
from __future__ import annotations

from configparser import Error as ConfigError, RawConfigParser
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata
from typing import Mapping, Sequence

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import power_actions  # noqa: E402
import session_identity  # noqa: E402,F401  (exposed for the shared gate/tests)

# System roots are read-only. /usr/local precedes /usr per XDG_DATA_DIRS;
# additional immutable distro data roots (e.g. /run/current-system/sw/share on
# NixOS) are read from XDG_DATA_DIRS when available.
SYSTEM_ICON_ROOTS = (Path("/usr/local/share/icons"), Path("/usr/share/icons"))
HOME_ICON_SUBDIRS = (".icons", ".local/share/icons")
MAX_XDG_DATA_DIRS = 16

MAX_INPUT_BYTES = 65536
MAX_INDEX_BYTES = 65536
MAX_NAMES = 128
MAX_IDENT_CHARS = 128
MIN_ICON_SIZE = 1
MAX_ICON_SIZE = 1024
DEFAULT_ICON_SIZE = 48
MAX_THEMES = 256
MAX_INDEX_SECTIONS = 512
MAX_ICON_DIRS = 256
MAX_INHERITS = 8
MAX_THEME_CHAIN = 16
MAX_ROOT_ENTRIES = 4096
MAX_CURSOR_ENTRIES = 256
MAX_THEME_NAME_CHARS = 80
MAX_PATH_CHARS = 4096
MAX_DIR_DEPTH = 8
MAX_DIR_CHARS = 512
MAX_SIZE_VALUE = 4096
MAX_SCALE_VALUE = 16

RESULT_KEYS = ("ok", "reason", "icons", "cursors", "paths")
IDENT_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._+-]{0,127}")
SEGMENT_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._@+-]{0,63}")
INTEGER_RE = re.compile(r"[0-9]{1,6}")
BLOCKED_HOME_PREFIXES = ("/proc", "/dev", "/sys")
ICON_EXTENSIONS = (".png", ".svg")


# ---------------------------------------------------------------------------
# Result helpers and request validation.
# ---------------------------------------------------------------------------

def _result(*, ok: bool = False, reason: str = "", icons=None,
            cursors=None, paths=None) -> dict:
    return {
        "ok": ok is True and reason == "",
        "reason": reason if type(reason) is str else "error",
        "icons": list(icons) if isinstance(icons, list) else [],
        "cursors": list(cursors) if isinstance(cursors, list) else [],
        "paths": dict(paths) if isinstance(paths, dict) else {},
    }


def _failure(reason: str) -> dict:
    return _result(ok=False, reason=reason)


def _success(*, icons=None, cursors=None, paths=None) -> dict:
    return _result(ok=True, reason="", icons=icons, cursors=cursors,
                   paths=paths)


def _valid_ident(raw: object) -> bool:
    return (type(raw) is str
            and len(raw) <= MAX_IDENT_CHARS
            and ".." not in raw
            and IDENT_RE.fullmatch(raw) is not None)


def _valid_dir_rel(raw: object) -> bool:
    if type(raw) is not str or not raw or len(raw) > MAX_DIR_CHARS:
        return False
    if "\\" in raw or "\x00" in raw or ".." in raw:
        return False
    parts = raw.split("/")
    if not 1 <= len(parts) <= MAX_DIR_DEPTH:
        return False
    return all(SEGMENT_RE.fullmatch(part) is not None for part in parts)


def _decode_request(data) -> tuple[bool, object]:
    if isinstance(data, (bytes, bytearray)):
        if len(data) > MAX_INPUT_BYTES:
            return False, None
        try:
            text = bytes(data).decode("utf-8")
        except UnicodeDecodeError:
            return False, None
    elif type(data) is str:
        try:
            if len(data.encode("utf-8", "surrogatepass")) > MAX_INPUT_BYTES:
                return False, None
        except UnicodeEncodeError:
            return False, None
        text = data
    else:
        return False, None
    if text.endswith("\r\n"):
        body = text[:-2]
    elif text.endswith("\n"):
        body = text[:-1]
    else:
        body = text
    if "\n" in body or "\r" in body or not body.strip():
        return False, None
    try:
        parsed = json.loads(body, parse_constant=_reject_constant)
    except (ValueError, TypeError, RecursionError):
        return False, None
    return True, parsed


def _reject_constant(value: str):
    raise ValueError("invalid json constant")


# ---------------------------------------------------------------------------
# Session gate and authorized roots. Nothing here writes or changes state.
# ---------------------------------------------------------------------------

def _verified_real_session(env) -> bool:
    """Use the exact shared power_actions gate, failing closed on any doubt."""
    try:
        return power_actions._gate(env) is None
    except Exception:
        return False


def _safe_home(env) -> Path | None:
    if not isinstance(env, Mapping):
        return None
    raw = env.get("HOME")
    if type(raw) is not str or not raw.startswith("/") or "\x00" in raw:
        return None
    if len(raw) > MAX_PATH_CHARS:
        return None
    try:
        home = Path(os.path.realpath(raw))
    except (OSError, ValueError, RuntimeError):
        return None
    if not home.is_absolute() or home == Path("/") or len(str(home)) > MAX_PATH_CHARS:
        return None
    text = str(home)
    if any(text == prefix or text.startswith(prefix + "/")
           for prefix in BLOCKED_HOME_PREFIXES):
        return None
    try:
        info = os.stat(home)
    except OSError:
        return None
    if not stat.S_ISDIR(info.st_mode):
        return None
    return home


def _canonical_roots(raw_roots) -> list[Path]:
    roots: list[Path] = []
    seen: set[Path] = set()
    if raw_roots is None:
        return roots
    try:
        items = list(raw_roots)
    except TypeError:
        return roots
    for raw in items:
        try:
            if not isinstance(raw, (str, os.PathLike)):
                continue
            text = os.fspath(raw)
            if not isinstance(text, str) or "\x00" in text or not text.startswith("/"):
                continue
            if len(text) > MAX_PATH_CHARS:
                continue
            resolved = Path(os.path.realpath(text))
            if len(str(resolved)) > MAX_PATH_CHARS or resolved == Path("/"):
                continue
            resolved_text = str(resolved)
            if any(resolved_text == prefix or resolved_text.startswith(prefix + "/")
                   for prefix in BLOCKED_HOME_PREFIXES):
                continue
            info = os.stat(resolved)
            if not stat.S_ISDIR(info.st_mode):
                continue
        except (OSError, ValueError, TypeError, RuntimeError):
            continue
        if resolved not in seen:
            seen.add(resolved)
            roots.append(resolved)
    return roots


def _trusted_system_dir(path: Path) -> bool:
    """Accept only an existing root-owned directory not writable by group/other."""
    try:
        info = os.stat(path)
    except (OSError, ValueError, TypeError):
        return False
    return (
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == 0
        and not (info.st_mode & 0o022)
    )


def _xdg_icon_roots(env) -> list[Path]:
    """Absolute trusted XDG_DATA_DIRS icons roots from the verified caller env."""
    if not isinstance(env, Mapping):
        return []
    raw = env.get("XDG_DATA_DIRS")
    if type(raw) is not str or not raw:
        return []
    roots: list[Path] = []
    for index, part in enumerate(raw.split(":")):
        if index >= MAX_XDG_DATA_DIRS:
            break
        if (not part or "\x00" in part or len(part) > MAX_PATH_CHARS
                or not part.startswith("/")):
            continue
        data_dir = Path(part)
        if not _trusted_system_dir(data_dir):
            continue
        icons_dir = data_dir / "icons"
        if not _trusted_system_dir(icons_dir):
            continue
        roots.append(icons_dir)
    return roots


def available_roots(env: Mapping[str, object] | None = None, *,
                    system_roots: Sequence[os.PathLike | str] | None = None,
                    home_roots: Sequence[os.PathLike | str] | None = None) -> list[Path]:
    """Return canonical roots in lookup precedence order (user first)."""
    source = os.environ if env is None else env
    if system_roots is None:
        systems = list(_xdg_icon_roots(source)) + list(SYSTEM_ICON_ROOTS)
    else:
        systems = system_roots
    users: list = []
    if _verified_real_session(source):
        if home_roots is not None:
            users = list(home_roots) if isinstance(home_roots, (list, tuple)) else []
        else:
            home = _safe_home(source)
            if home is not None:
                users = [home / subdir for subdir in HOME_ICON_SUBDIRS]
    return _canonical_roots(list(users) + list(systems or ()))


# ---------------------------------------------------------------------------
# Strict index.theme parsing.
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class _IconDir:
    rel: str
    size: int
    scale: int
    kind: str
    threshold: int
    min_size: int
    max_size: int


@dataclass(frozen=True, slots=True)
class _Theme:
    id: str
    name: str
    hidden: bool
    inherits: tuple[str, ...]
    dirs: tuple[_IconDir, ...]
    roots: tuple[Path, ...]
    has_cursor_dir: bool
    has_cursors: bool


@dataclass(frozen=True, slots=True)
class _IndexData:
    name: str
    hidden: bool
    inherits: tuple[str, ...]
    dirs: tuple[_IconDir, ...]


def _clean_theme_name(raw: object, fallback: str) -> str:
    if type(raw) is not str:
        return fallback
    kept: list[str] = []
    for char in unicodedata.normalize("NFC", raw):
        if char.isspace():
            kept.append(" ")
        elif unicodedata.category(char) in ("Cc", "Cf", "Cs", "Co", "Cn"):
            continue
        else:
            kept.append(char)
    text = " ".join("".join(kept).split())
    text = text[:MAX_THEME_NAME_CHARS].rstrip()
    return text or fallback


def _parse_int(section, key: str, default: int | None = None) -> int | None:
    raw = section.get(key, fallback=None)
    if raw is None:
        return default
    if type(raw) is not str:
        return None
    token = raw.strip()
    if INTEGER_RE.fullmatch(token) is None:
        return None
    return int(token)


def _parse_icon_dir(parser: RawConfigParser, rel: str) -> _IconDir | None:
    try:
        if not parser.has_section(rel):
            return None
        section = parser[rel]
        size = _parse_int(section, "size")
        if size is None or not 1 <= size <= MAX_SIZE_VALUE:
            return None
        scale = _parse_int(section, "scale", 1)
        if scale is None or not 1 <= scale <= MAX_SCALE_VALUE:
            return None
        raw_type = section.get("type", fallback="threshold")
        if type(raw_type) is not str:
            return None
        kind = raw_type.strip().lower() or "threshold"
        if kind not in ("fixed", "threshold", "scalable"):
            return None
        threshold = _parse_int(section, "threshold", 2)
        if threshold is None or not 0 <= threshold <= MAX_SIZE_VALUE:
            return None
        if kind == "scalable":
            min_size = _parse_int(section, "minsize", size)
            max_size = _parse_int(section, "maxsize", size)
            if (min_size is None or max_size is None
                    or not 1 <= min_size <= MAX_SIZE_VALUE
                    or not 1 <= max_size <= MAX_SIZE_VALUE
                    or min_size > max_size):
                return None
        else:
            min_size = max_size = size
        return _IconDir(rel=rel, size=size, scale=scale, kind=kind,
                        threshold=threshold, min_size=min_size,
                        max_size=max_size)
    except (ConfigError, TypeError, ValueError, KeyError):
        return None


def _parse_index(text: str, theme_id: str) -> _IndexData | None:
    if "\x00" in text:
        return None
    parser = RawConfigParser(interpolation=None, strict=True,
                             allow_no_value=False, delimiters=("=",),
                             comment_prefixes=("#", ";"),
                             inline_comment_prefixes=None)
    parser.optionxform = str.lower
    try:
        parser.read_string(text)
        if not parser.has_section("Icon Theme"):
            return None
        if len(parser.sections()) > MAX_INDEX_SECTIONS:
            return None
        main = parser["Icon Theme"]
        name = _clean_theme_name(main.get("name", fallback=""), theme_id)
        hidden = (main.get("hidden", fallback="").strip().lower() == "true")
        inherited: list[str] = []
        seen_parents: set[str] = set()
        raw_inherits = main.get("inherits", fallback="")
        if type(raw_inherits) is str:
            for token in raw_inherits.split(","):
                parent = token.strip()
                if (parent == theme_id or parent in seen_parents
                        or not _valid_ident(parent)):
                    continue
                seen_parents.add(parent)
                inherited.append(parent)
                if len(inherited) >= MAX_INHERITS:
                    break
        dirs: list[_IconDir] = []
        seen_dirs: set[str] = set()
        for key in ("directories", "scaleddirectories"):
            raw_dirs = main.get(key, fallback="")
            if type(raw_dirs) is not str:
                continue
            for token in raw_dirs.split(","):
                rel = token.strip()
                if rel in seen_dirs or not _valid_dir_rel(rel):
                    continue
                seen_dirs.add(rel)
                parsed = _parse_icon_dir(parser, rel)
                if parsed is not None:
                    dirs.append(parsed)
                if len(dirs) >= MAX_ICON_DIRS:
                    break
            if len(dirs) >= MAX_ICON_DIRS:
                break
        return _IndexData(name=name, hidden=hidden,
                          inherits=tuple(inherited), dirs=tuple(dirs))
    except (ConfigError, UnicodeError, ValueError, TypeError, RecursionError):
        return None


def _resolve_inside(path: Path, roots: Sequence[Path]) -> Path | None:
    """Realpath a candidate without statting the target, then require a root."""
    try:
        resolved = Path(os.path.realpath(os.fspath(path)))
    except (OSError, ValueError, TypeError, RuntimeError):
        return None
    if not resolved.is_absolute() or len(str(resolved)) > MAX_PATH_CHARS:
        return None
    for root in roots:
        try:
            if resolved == root or resolved.is_relative_to(root):
                return resolved
        except (OSError, ValueError):
            continue
    return None


def _read_index_file(theme_id: str, theme_roots: Sequence[Path],
                     valid_roots: Sequence[Path]) -> _IndexData | None:
    for theme_root in theme_roots:
        index_path = theme_root / "index.theme"
        try:
            present = os.path.lexists(index_path)
        except (OSError, ValueError):
            present = False
        if not present:
            continue
        # The first existing index.theme is authoritative. If it is unsafe or
        # malformed, fail closed instead of silently mixing another root.
        resolved = _resolve_inside(index_path, valid_roots)
        if resolved is None:
            return None
        try:
            info = os.stat(resolved)
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_INDEX_BYTES:
                return None
            flags = (os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
                     | getattr(os, "O_CLOEXEC", 0)
                     | getattr(os, "O_NONBLOCK", 0))
            fd = os.open(resolved, flags)
            try:
                checked = os.fstat(fd)
                if not stat.S_ISREG(checked.st_mode) or checked.st_size > MAX_INDEX_BYTES:
                    return None
                chunks: list[bytes] = []
                remaining = MAX_INDEX_BYTES + 1
                while remaining > 0:
                    chunk = os.read(fd, min(8192, remaining))
                    if not chunk:
                        break
                    chunks.append(chunk)
                    remaining -= len(chunk)
                data = b"".join(chunks)
            finally:
                os.close(fd)
        except OSError:
            return None
        if len(data) > MAX_INDEX_BYTES:
            return None
        try:
            text = data.decode("utf-8", "strict")
        except UnicodeDecodeError:
            return None
        if text.startswith("\ufeff"):
            text = text[1:]
        parsed = _parse_index(text, theme_id)
        return parsed
    return None


# ---------------------------------------------------------------------------
# Theme discovery and cursor detection.
# ---------------------------------------------------------------------------

def _collect_theme_dirs(valid_roots: Sequence[Path]) -> dict[str, list[Path]]:
    found: dict[str, list[Path]] = {}
    seen: dict[str, set[Path]] = {}
    for root in valid_roots:
        try:
            names: list[str] = []
            with os.scandir(root) as entries:
                for count, entry in enumerate(entries):
                    if count >= MAX_ROOT_ENTRIES:
                        break
                    names.append(entry.name)
        except OSError:
            continue
        for name in sorted(names):
            if not _valid_ident(name):
                continue
            resolved = _resolve_inside(root / name, valid_roots)
            if resolved is None:
                continue
            try:
                info = os.stat(resolved)
            except OSError:
                continue
            if not stat.S_ISDIR(info.st_mode):
                continue
            bucket = found.setdefault(name, [])
            bucket_seen = seen.setdefault(name, set())
            if resolved not in bucket_seen:
                bucket_seen.add(resolved)
                bucket.append(resolved)
    return found


def _cursor_status(theme_roots: Sequence[Path],
                   valid_roots: Sequence[Path]) -> tuple[bool, bool]:
    """Return (cursors/ entry exists, at least one valid cursor entry)."""
    present = False
    for theme_root in theme_roots:
        cursor_root = theme_root / "cursors"
        resolved = _resolve_inside(cursor_root, valid_roots)
        if resolved is None:
            continue
        try:
            info = os.stat(resolved)
            if not stat.S_ISDIR(info.st_mode):
                continue
            # Only an actual directory inside an authorized root counts as a
            # cursors/ entry; escaping or dangling symlinks do not.
            present = True
            names: list[str] = []
            with os.scandir(resolved) as entries:
                for count, entry in enumerate(entries):
                    if count >= MAX_CURSOR_ENTRIES:
                        break
                    names.append(entry.name)
        except OSError:
            continue
        for name in sorted(names):
            if not _valid_ident(name):
                continue
            entry_path = _resolve_inside(resolved / name, valid_roots)
            if entry_path is None:
                continue
            try:
                entry_info = os.stat(entry_path)
            except OSError:
                continue
            if stat.S_ISREG(entry_info.st_mode):
                return True, True
    return present, False


def _load_themes(valid_roots: Sequence[Path]) -> dict[str, _Theme]:
    theme_dirs = _collect_theme_dirs(valid_roots)
    themes: dict[str, _Theme] = {}
    for theme_id in sorted(theme_dirs):
        if len(themes) >= MAX_THEMES:
            break
        roots_for_theme = tuple(theme_dirs[theme_id])
        parsed = _read_index_file(theme_id, roots_for_theme, valid_roots)
        if parsed is None:
            continue
        has_cursor_dir, has_cursors = _cursor_status(roots_for_theme, valid_roots)
        themes[theme_id] = _Theme(
            id=theme_id,
            name=parsed.name,
            hidden=parsed.hidden,
            inherits=parsed.inherits,
            dirs=parsed.dirs,
            roots=roots_for_theme,
            has_cursor_dir=has_cursor_dir,
            has_cursors=has_cursors,
        )
    return themes


def _catalog_entries(themes: Mapping[str, _Theme]) -> tuple[list[dict], list[dict]]:
    icons: list[dict] = []
    cursors: list[dict] = []
    for theme_id in sorted(themes):
        theme = themes[theme_id]
        if theme.hidden:
            continue
        entry = {"id": theme.id, "name": theme.name}
        # A theme with a cursors/ entry and no icon directories is
        # cursor-only. Index-only/inherit-only themes without cursors/ still
        # belong to icons.
        if theme.dirs or not theme.has_cursor_dir:
            icons.append(dict(entry))
        if theme.has_cursors:
            cursors.append(dict(entry))
    return icons, cursors


# ---------------------------------------------------------------------------
# Resolution.
# ---------------------------------------------------------------------------

def _dir_rank(icon_dir: _IconDir, requested: int):
    if icon_dir.kind == "fixed":
        if icon_dir.size != requested:
            return None
        exact = True
        distance = 0
    elif icon_dir.kind == "threshold":
        distance = abs(icon_dir.size - requested)
        if distance > icon_dir.threshold:
            return None
        exact = distance == 0
    else:  # scalable
        if not icon_dir.min_size <= requested <= icon_dir.max_size:
            return None
        distance = abs(icon_dir.size - requested)
        exact = distance == 0
    type_rank = {"fixed": 0, "threshold": 1, "scalable": 2}[icon_dir.kind]
    scale_rank = (0, 0) if icon_dir.scale == 1 else (1, icon_dir.scale)
    return (0 if exact else 1, scale_rank, type_rank, distance)


def _theme_chain(themes: Mapping[str, _Theme], requested: str) -> list[_Theme]:
    if requested == "hicolor":
        theme = themes.get("hicolor")
        return [theme] if theme is not None else []
    chain: list[_Theme] = []
    visited: set[str] = set()
    hicolor = themes.get("hicolor")
    non_hicolor_limit = MAX_THEME_CHAIN - (1 if hicolor is not None else 0)

    def visit(theme_id: str) -> None:
        if theme_id == "hicolor" or theme_id in visited:
            return
        if len(chain) >= non_hicolor_limit:
            return
        theme = themes.get(theme_id)
        if theme is None:
            return
        visited.add(theme_id)
        chain.append(theme)
        for parent in theme.inherits:
            visit(parent)

    visit(requested)
    if hicolor is not None and len(chain) < MAX_THEME_CHAIN:
        chain.append(hicolor)
    return chain


def _ordered_theme_dirs(theme: _Theme,
                        requested: int) -> list[tuple[_IconDir, tuple[Path, ...]]]:
    ranked = []
    for icon_dir in theme.dirs:
        rank = _dir_rank(icon_dir, requested)
        if rank is not None:
            ranked.append((rank, icon_dir))
    ranked.sort(key=lambda item: item[0])
    return [(icon_dir, theme.roots) for _, icon_dir in ranked]


def _find_icon(theme: _Theme, ordered_dirs, name: str,
               valid_roots: Sequence[Path]) -> str | None:
    for icon_dir, theme_roots in ordered_dirs:
        for theme_root in theme_roots:
            base = theme_root.joinpath(*icon_dir.rel.split("/"))
            for extension in ICON_EXTENSIONS:
                candidate = base / (name + extension)
                try:
                    if not os.path.lexists(candidate):
                        continue
                except (OSError, ValueError):
                    continue
                resolved = _resolve_inside(candidate, valid_roots)
                if resolved is None:
                    continue
                try:
                    info = os.stat(resolved)
                except OSError:
                    continue
                if stat.S_ISREG(info.st_mode):
                    return str(resolved)
    return None


# ---------------------------------------------------------------------------
# Public actions.
# ---------------------------------------------------------------------------

def list_catalog(env: Mapping[str, object] | None = None, *,
                 system_roots: Sequence[os.PathLike | str] | None = None,
                 home_roots: Sequence[os.PathLike | str] | None = None) -> dict:
    roots = available_roots(env, system_roots=system_roots, home_roots=home_roots)
    themes = _load_themes(roots)
    icons, cursors = _catalog_entries(themes)
    return _success(icons=icons, cursors=cursors, paths={})


def resolve_icons(theme: str, names: Sequence[str],
                  size: int = DEFAULT_ICON_SIZE,
                  env: Mapping[str, object] | None = None, *,
                  system_roots: Sequence[os.PathLike | str] | None = None,
                  home_roots: Sequence[os.PathLike | str] | None = None) -> dict:
    if not _valid_ident(theme):
        return _failure("invalid-theme")
    if type(names) not in (list, tuple):
        return _failure("bad-request")
    if len(names) > MAX_NAMES:
        return _failure("too-many-names")
    clean_names: list[str] = []
    seen_names: set[str] = set()
    for name in names:
        if not _valid_ident(name):
            return _failure("invalid-name")
        if name not in seen_names:
            seen_names.add(name)
            clean_names.append(name)
    if type(size) is not int or not MIN_ICON_SIZE <= size <= MAX_ICON_SIZE:
        return _failure("bad-request")
    roots = available_roots(env, system_roots=system_roots, home_roots=home_roots)
    themes = _load_themes(roots)
    if theme not in themes:
        return _failure("theme-not-found")
    chain = [(current, _ordered_theme_dirs(current, size))
             for current in _theme_chain(themes, theme)]
    paths: dict[str, str] = {}
    for name in clean_names:
        for current, ordered_dirs in chain:
            found = _find_icon(current, ordered_dirs, name, roots)
            if found is not None:
                paths[name] = found
                break
    return _success(paths=paths)


def execute(request, env: Mapping[str, object] | None = None, *,
            system_roots: Sequence[os.PathLike | str] | None = None,
            home_roots: Sequence[os.PathLike | str] | None = None) -> dict:
    if type(request) is not dict:
        return _failure("bad-request")
    action = request.get("action")
    if action == "list":
        if set(request) != {"action"}:
            return _failure("bad-request")
        return list_catalog(env, system_roots=system_roots, home_roots=home_roots)
    if action == "resolve":
        if not {"action", "theme", "names"} <= set(request) <= {
                "action", "theme", "names", "size"}:
            return _failure("bad-request")
        theme = request.get("theme")
        names = request.get("names")
        if type(theme) is not str or type(names) is not list:
            return _failure("bad-request")
        size = request.get("size", DEFAULT_ICON_SIZE)
        if type(size) is not int:
            return _failure("bad-request")
        return resolve_icons(theme, names, size, env,
                             system_roots=system_roots, home_roots=home_roots)
    return _failure("bad-request")


def process_line(data, env: Mapping[str, object] | None = None, *,
                 system_roots: Sequence[os.PathLike | str] | None = None,
                 home_roots: Sequence[os.PathLike | str] | None = None) -> dict:
    ok, request = _decode_request(data)
    if not ok:
        return _failure("bad-request")
    return execute(request, env, system_roots=system_roots,
                   home_roots=home_roots)


def _write_result(stream, result: dict) -> bool:
    line = json.dumps(result, ensure_ascii=True, separators=(",", ":")) + "\n"
    try:
        stream.write(line)
        flush = getattr(stream, "flush", None)
        if callable(flush):
            flush()
    except (BrokenPipeError, OSError, ValueError, TypeError):
        return False
    return True


def main(argv: Sequence[str] | None = None, *,
         stdin=None, stdout=None, env: Mapping[str, object] | None = None,
         system_roots: Sequence[os.PathLike | str] | None = None,
         home_roots: Sequence[os.PathLike | str] | None = None) -> int:
    try:
        args = list(sys.argv[1:] if argv is None else argv)
    except (TypeError, ValueError):
        args = None
    if args is None or args:
        result = _failure("usage")
    else:
        try:
            in_stream = stdin if stdin is not None else getattr(sys.stdin, "buffer", sys.stdin)
            data = in_stream.read(MAX_INPUT_BYTES + 1)
            if (isinstance(data, (bytes, bytearray)) and len(data) > MAX_INPUT_BYTES) or (
                    type(data) is str and len(data.encode("utf-8", "surrogatepass")) > MAX_INPUT_BYTES):
                result = _failure("bad-request")
            else:
                source = os.environ if env is None else env
                result = process_line(data, source, system_roots=system_roots,
                                      home_roots=home_roots)
        except Exception:
            result = _failure("error")
    out_stream = sys.stdout if stdout is None else stdout
    if not _write_result(out_stream, result):
        return 1
    return 0 if result.get("ok") is True else 1


if __name__ == "__main__":
    raise SystemExit(main())
