"""Native autostart and keybindings for Niri, MangoWC and labwc.

Mango reads ~/.config/mango; the other backends use XDG_CONFIG_HOME. Existing user
configuration is kept byte-for-byte outside an explicit managed block, backups
are written before user files are changed, and dry-run never creates files.
"""
from __future__ import annotations

from collections.abc import Mapping
import json
import os
from pathlib import Path
import re
import shlex
import stat
import tempfile
import xml.etree.ElementTree as ET
from xml.sax.saxutils import quoteattr

try:
    from .compositor_motion import PRESET_IDS, mango_motion, niri_motion
except ImportError:
    from compositor_motion import PRESET_IDS, mango_motion, niri_motion

COMPOSITORS = ("niri", "mangowc", "labwc")
ACTIONS = ("menu", "controls", "notices", "settings", "power-menu")
BACKUP_SUFFIX = ".ananta-backup"
LIMIT = 1024 * 1024
_MOTION_PRESET_UNSET = object()

NIRI_SYSTEM_PATHS = (
    "/etc/niri/config.kdl",
    "/usr/share/niri/config.kdl",
    "/usr/local/share/niri/config.kdl",
)
MANGO_SYSTEM_PATHS = (
    "/etc/mango/config.conf",
    "/usr/share/mango/config.conf",
)
MANGO_TOML_SYSTEM_PATHS = (
    "/etc/mango/config.toml",
    "/usr/share/mango/config.toml",
)

# Same presets as daily_install.KEYBOARD_PRESETS: (layout, model, variant).
KEYBOARD_PRESETS = {
    "br": ("br", "pc105", "abnt2"),
    "br-abnt2": ("br", "pc105", "abnt2"),
    "abnt2": ("br", "pc105", "abnt2"),
    "us": ("us", "", ""),
    "us-intl": ("us", "", "intl"),
    "pt": ("pt", "", ""),
    "es": ("es", "", ""),
    "de": ("de", "", ""),
    "fr": ("fr", "", ""),
    "gb": ("gb", "", ""),
    "it": ("it", "", ""),
    "latam": ("latam", "", ""),
}

# Markers are line comments in each compositor's native syntax.
NIRI_START = "// >>> ananta-niri >>>"
NIRI_END = "// <<< ananta-niri <<<"
NIRI_KEYS_START = "// >>> ananta-niri:keys >>>"
NIRI_KEYS_END = "// <<< ananta-niri:keys <<<"
NIRI_SECTION_START = "// >>> ananta-niri:section >>>"
NIRI_SECTION_END = "// <<< ananta-niri:section <<<"
NIRI_MOTION_START = "// >>> ananta-niri:motion >>>"
NIRI_MOTION_END = "// <<< ananta-niri:motion <<<"
NIRI_KEYBOARD_START = "// >>> ananta-niri:keyboard >>>"
NIRI_KEYBOARD_END = "// <<< ananta-niri:keyboard <<<"
NIRI_ENV_START = "// >>> ananta-niri:env >>>"
NIRI_ENV_END = "// <<< ananta-niri:env <<<"
NIRI_BLOCKS = (
    (NIRI_START, NIRI_END),
    (NIRI_KEYS_START, NIRI_KEYS_END),
    (NIRI_SECTION_START, NIRI_SECTION_END),
    (NIRI_MOTION_START, NIRI_MOTION_END),
    (NIRI_KEYBOARD_START, NIRI_KEYBOARD_END),
    (NIRI_ENV_START, NIRI_ENV_END),
)

MANGO_START = "# >>> ananta-mangowc >>>"
MANGO_END = "# <<< ananta-mangowc <<<"
MANGO_ENV_START = "# >>> ananta-mangowc:env >>>"
MANGO_ENV_END = "# <<< ananta-mangowc:env <<<"
MANGO_BLOCKS = ((MANGO_START, MANGO_END), (MANGO_ENV_START, MANGO_ENV_END))

LABWC_START = "<!-- >>> ananta-labwc >>> -->"
LABWC_END = "<!-- <<< ananta-labwc <<< -->"
LABWC_AUTOSTART_START = "# >>> ananta-labwc >>>"
LABWC_AUTOSTART_END = "# <<< ananta-labwc <<<"
LABWC_KEYBOARD_START = "# >>> ananta-labwc:keyboard >>>"
LABWC_KEYBOARD_END = "# <<< ananta-labwc:keyboard <<<"
LABWC_THEME_START = "# >>> ananta-labwc:theme >>>"
LABWC_THEME_END = "# <<< ananta-labwc:theme <<<"
LABWC_BLOCKS = ((LABWC_START, LABWC_END),)
LABWC_AUTOSTART_BLOCKS = ((LABWC_AUTOSTART_START, LABWC_AUTOSTART_END),)
LABWC_KEYBOARD_BLOCKS = ((LABWC_KEYBOARD_START, LABWC_KEYBOARD_END),)
LABWC_THEME_BLOCKS = ((LABWC_THEME_START, LABWC_THEME_END),)

_THEME_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_THEME_ENV_VALUE_RE = re.compile(r"^[A-Za-z0-9_;:-]+$")


def _detect_theme_env() -> dict[str, str]:
    try:
        import sys
        here = str(Path(__file__).resolve().parent)
        if here not in sys.path:
            sys.path.insert(0, here)
        import kde_theme_sync
        detected = kde_theme_sync.detect_theme_env()
    except Exception:
        return {}
    if not isinstance(detected, dict):
        return {}
    clean: dict[str, str] = {}
    for key, value in detected.items():
        if (isinstance(key, str) and isinstance(value, str)
                and _THEME_ENV_KEY_RE.fullmatch(key)
                and _THEME_ENV_VALUE_RE.fullmatch(value)):
            clean[key] = value
    return clean

NIRI_BASE = """// Base do Niri criada pela Ananta (terminal e sair).
// Configuração e atalhos do usuário são preservados.
binds {
    Mod+T { spawn "foot"; }
    Mod+Q { close-window; }
    Mod+Left { focus-column-left; }
    Mod+Right { focus-column-right; }
    Mod+Up { focus-window-up; }
    Mod+Down { focus-window-down; }
    Mod+Page_Up { focus-workspace-up; }
    Mod+Page_Down { focus-workspace-down; }
    Mod+Shift+Page_Up { move-column-to-workspace-up; }
    Mod+Shift+Page_Down { move-column-to-workspace-down; }
    Mod+F { maximize-column; }
    Mod+O { toggle-overview; }
    Mod+Shift+E { quit; }
}
"""

MANGO_BASE = """# Base do MangoWC criada pela Ananta (terminal e sair).
# Configuração e atalhos do usuário são preservados.
bind=Alt,Return,spawn,foot
bind=SUPER,m,quit
"""

MANGO_TOML_BASE = """# Base do MangoWC criada pela Ananta (terminal e sair).
# Configuração e atalhos do usuário são preservados.

[bind.default]
"Alt+Return" = "spawn,foot"
"SUPER+m" = "quit"
"""

LABWC_BASE = """<?xml version="1.0"?>
<labwc_config>
  <keyboard>
    <default />
    <keybind key="W-Return">
      <action name="Execute" command="lab-sensible-terminal" />
    </keybind>
    <keybind key="W-Escape">
      <action name="Exit" />
    </keybind>
  </keyboard>
</labwc_config>
"""

# Shortcut layout follows Ananta's Hyprland defaults where possible. If the
# user already owns a combination, the next free candidate is used instead.
CANDIDATES = {
    "niri": {
        "menu": ("Mod+Space", "Mod+D", "Mod+Alt+Space", "Mod+Ctrl+Space", "Mod+Shift+Space"),
        "controls": ("Mod+A", "Mod+Alt+A", "Mod+Ctrl+A", "Mod+Shift+A"),
        "notices": ("Mod+N", "Mod+Alt+N", "Mod+Ctrl+N", "Mod+Shift+N"),
        "settings": ("Mod+I", "Mod+Alt+I", "Mod+Ctrl+I", "Mod+Shift+I"),
        "power-menu": ("Mod+Shift+E", "Mod+Alt+P", "Mod+Ctrl+P", "Mod+Shift+P", "Mod+Alt+E"),
    },
    "mangowc": {
        "menu": ("SUPER+space", "SUPER+d", "SUPER+Alt+space", "SUPER+Ctrl+space", "SUPER+Shift+space"),
        "controls": ("SUPER+a", "SUPER+Alt+a", "SUPER+Ctrl+a", "SUPER+Shift+a"),
        "notices": ("SUPER+n", "SUPER+Alt+n", "SUPER+Ctrl+n", "SUPER+Shift+n"),
        "settings": ("SUPER+i", "SUPER+Alt+i", "SUPER+Ctrl+i", "SUPER+Shift+i"),
        "power-menu": ("SUPER+Shift+e", "SUPER+Alt+p", "SUPER+Ctrl+p", "SUPER+Shift+p", "SUPER+Alt+e"),
    },
    "labwc": {
        "menu": ("W-space", "W-S-space", "W-C-space", "W-A-space"),
        "controls": ("W-a", "W-S-a", "W-C-a", "W-A-a"),
        "notices": ("W-n", "W-S-n", "W-C-n", "W-A-n"),
        "settings": ("W-i", "W-S-i", "W-C-i", "W-A-i"),
        "power-menu": ("W-S-e", "W-A-p", "W-C-p", "W-S-p", "W-A-e"),
    },
}

LABWC_DEFAULT_KEYS = (
    "A-Tab", "A-S-Tab", "W-Return", "A-F4", "W-a", "W-d",
    "W-Left", "W-Right", "W-Up", "W-Down", "A-Space",
    "XF86AudioLowerVolume", "XF86AudioRaiseVolume", "XF86AudioMute",
    "XF86MonBrightnessUp", "XF86MonBrightnessDown",
)

# Compatibility aliases for existing callers; the shared module owns the data.
NIRI_MOTION = niri_motion("ananta")
MANGO_MOTION = mango_motion("ananta")
_MOTION_FIELDS = frozenset(key for preset in PRESET_IDS for key in mango_motion(preset))


class ConfigError(ValueError):
    """Unsafe, ambiguous or incompatible user configuration."""


def _checked_dir(path: Path) -> None:
    try:
        info = path.lstat()
    except OSError as error:
        raise ConfigError(f"Diretório ausente: {path}") from error
    if (not stat.S_ISDIR(info.st_mode) or path.is_symlink()
            or path.resolve() != path or info.st_uid != os.getuid()
            or info.st_mode & 0o022):
        raise ConfigError(f"Diretório inseguro ou indireto: {path}")


def _check_existing_parents(path: Path) -> list[Path]:
    missing: list[Path] = []
    current = path.parent
    while not os.path.lexists(current):
        missing.append(current)
        if current.parent == current:
            break
        current = current.parent
    _checked_dir(current)
    return missing


def _ensure_parent(path: Path, dry_run: bool) -> None:
    missing = _check_existing_parents(path)
    if dry_run:
        return
    for directory in reversed(missing):
        directory.mkdir(mode=0o700)
        _checked_dir(directory)


def _read_regular(path: Path) -> tuple[bytes | None, str | None, int | None]:
    _check_existing_parents(path)
    if not os.path.lexists(path):
        return None, None, None
    try:
        info = path.lstat()
    except OSError as error:
        raise ConfigError(f"Arquivo inacessível: {path}") from error
    if (not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode)
            or path.resolve() != path or info.st_uid != os.getuid()
            or info.st_mode & 0o022 or info.st_nlink != 1
            or info.st_size > LIMIT):
        raise ConfigError(f"Arquivo indireto ou inseguro: {path}")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as error:
        raise ConfigError(f"Não foi possível ler {path}") from error
    try:
        if not os.path.samestat(info, os.fstat(fd)):
            raise ConfigError(f"Arquivo alterado durante a leitura: {path}")
        raw = b""
        while len(raw) <= LIMIT:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            raw += chunk
    except OSError as error:
        raise ConfigError(f"Não foi possível ler {path}") from error
    finally:
        os.close(fd)
    if len(raw) > LIMIT or b"\0" in raw:
        raise ConfigError(f"Arquivo inválido: {path}")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ConfigError(f"Arquivo não está em UTF-8: {path}") from error
    return raw, text, stat.S_IMODE(info.st_mode)


def _fsync_dir(directory: Path) -> None:
    try:
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        return
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_atomic(path: Path, data: bytes, mode: int, expected: bytes | None) -> None:
    _ensure_parent(path, False)
    _checked_dir(path.parent)
    if expected is None:
        if os.path.lexists(path):
            raise ConfigError(f"O arquivo apareceu durante a preparação: {path}")
    else:
        current, _text, _mode = _read_regular(path)
        if current != expected:
            raise ConfigError(f"O arquivo mudou durante a preparação: {path}")
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".ananta-portable-")
    tmp = Path(temporary)
    try:
        with os.fdopen(fd, "wb") as out:
            os.fchmod(out.fileno(), mode)
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        current, _text, _mode = _read_regular(path)
        if expected is None:
            if os.path.lexists(path):
                raise ConfigError(f"O arquivo apareceu durante a preparação: {path}")
        elif current != expected:
            raise ConfigError(f"O arquivo mudou durante a preparação: {path}")
        os.replace(tmp, path)
        _fsync_dir(path.parent)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def _remove_target(path: Path, expected: bytes) -> None:
    current, _text, _mode = _read_regular(path)
    if current != expected:
        raise ConfigError(f"O arquivo mudou durante a preparação: {path}")
    path.unlink()
    _fsync_dir(path.parent)


def _backup_path(path: Path) -> Path:
    return path.with_name(path.name + BACKUP_SUFFIX)


def _validate_backup(path: Path) -> Path:
    backup = _backup_path(path)
    _check_existing_parents(backup)
    if os.path.lexists(backup):
        info = backup.lstat()
        if (not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode)
                or backup.resolve() != backup or info.st_uid != os.getuid()
                or info.st_mode & 0o022 or info.st_nlink != 1
                or info.st_size > LIMIT):
            raise ConfigError(f"Backup inseguro ou indireto: {backup}")
    return backup


def _backup_text(path: Path) -> str | None:
    backup = _backup_path(path)
    if not os.path.lexists(backup):
        return None
    try:
        raw, text, _mode = _read_regular(backup)
    except ConfigError:
        return None
    return text if raw is not None else None


def _disable_result(path: Path, stripped: str) -> str | None:
    """Prefer the byte-exact pre-Ananta file when only our edits remain."""
    backup = _backup_text(path)
    if stripped.strip():
        if backup is not None and stripped != backup:
            if (stripped.rstrip("\n") == backup.rstrip("\n")
                    and abs(stripped.count("\n") - backup.count("\n")) <= 1):
                return backup
        return stripped
    if backup == "":
        return ""
    if backup is not None and stripped == backup:
        return backup
    return None


def _commit_text(path: Path, old_raw: bytes | None, old_text: str | None,
                 old_mode: int | None, new_text: str | None, default_mode: int,
                 *, dry_run: bool, backup: bool) -> bool:
    new_raw = None if new_text is None else new_text.encode("utf-8")
    if old_text is None and new_text is None:
        return False
    if old_raw == new_raw:
        return False
    backup_path = _validate_backup(path) if (backup and old_raw is not None) else None
    if dry_run:
        return True
    if backup_path is not None and not os.path.lexists(backup_path):
        _write_atomic(backup_path, old_raw, 0o600, None)
    if new_raw is None:
        if old_raw is not None:
            _remove_target(path, old_raw)
    elif old_raw is None:
        _write_atomic(path, new_raw, default_mode, None)
    else:
        _write_atomic(path, new_raw, old_mode if old_mode is not None else default_mode, old_raw)
    return True


def _remove_blocks(text: str, pairs: tuple[tuple[str, str], ...]) -> tuple[str, bool]:
    starts = {start: index for index, (start, _end) in enumerate(pairs)}
    ends = {end: index for index, (_start, end) in enumerate(pairs)}
    lines = text.splitlines(keepends=True)
    out: list[str] = []
    open_block: int | None = None
    found = False
    for line in lines:
        marker = line.strip()
        if marker in starts:
            if open_block is not None:
                raise ConfigError("Bloco gerenciado aninhado ou incompleto.")
            open_block = starts[marker]
            continue
        if marker in ends:
            if open_block != ends[marker]:
                raise ConfigError("Marcador final sem início correspondente.")
            found = True
            open_block = None
            continue
        if open_block is None:
            out.append(line)
    if open_block is not None:
        raise ConfigError("Bloco gerenciado sem marcador final.")
    return "".join(out), found


def _append_managed(text: str, lines: list[str]) -> str:
    if text:
        # One separating newline is enough; removal keeps the user's bytes.
        if not text.endswith("\n"):
            text += "\n"
    return text + "\n".join(lines) + "\n"


def _insert_lines_before_close(text: str, close_pos: int, lines: list[str],
                               step: str = "    ") -> str:
    line_start = text.rfind("\n", 0, close_pos) + 1
    before = text[line_start:close_pos]
    if before.strip() == "":
        indent = before
        child = indent + step
        addition = "".join(child + line + "\n" for line in lines)
        return text[:line_start] + addition + text[line_start:]
    indent = before[:len(before) - len(before.lstrip())]
    child = indent + step
    addition = "\n" + "".join(child + line + "\n" for line in lines) + indent
    return text[:close_pos] + addition + text[close_pos:]


def _read_system_template(paths) -> str | None:
    for raw_path in paths:
        if not raw_path:
            continue
        path = Path(raw_path)
        try:
            if not path.is_absolute() or not os.path.lexists(path):
                continue
            info = path.lstat()
            if (not stat.S_ISREG(info.st_mode) or path.is_symlink()
                    or path.resolve() != path
                    or info.st_uid not in (0, os.getuid())
                    or info.st_mode & 0o022 or info.st_size > LIMIT):
                continue
            raw = path.read_bytes()
        except OSError:
            continue
        if len(raw) > LIMIT or b"\0" in raw:
            continue
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
    return None


def _launcher(home: Path, compositor: str) -> Path:
    path = home / ".local" / "bin" / f"ananta-{compositor}"
    value = str(path)
    if any(ord(char) < 32 or char == "\x7f" for char in value):
        raise ConfigError("O diretório pessoal contém caracteres de controle.")
    return path


def _keyboard_preset(value) -> tuple[str, str, str] | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ConfigError("Layout de teclado inválido.")
    key = value.strip().lower()
    if key not in KEYBOARD_PRESETS:
        raise ConfigError("Layout de teclado desconhecido.")
    return KEYBOARD_PRESETS[key]


def _kdl_string(value: str) -> str:
    out = ['"']
    for char in value:
        if char == "\\":
            out.append("\\\\")
        elif char == '"':
            out.append('\\"')
        elif char == "\n":
            out.append("\\n")
        elif char == "\r":
            out.append("\\r")
        elif char == "\t":
            out.append("\\t")
        elif ord(char) < 32 or ord(char) == 0x7F:
            out.append(f"\\u{{{ord(char):x}}}")
        else:
            out.append(char)
    out.append('"')
    return "".join(out)


class _Tok:
    __slots__ = ("kind", "value", "start", "end")

    def __init__(self, kind: str, value: str, start: int, end: int):
        self.kind = kind
        self.value = value
        self.start = start
        self.end = end


def _kdl_skip_string(text: str, start: int) -> int:
    index = start + 1
    while index < len(text):
        char = text[index]
        if char == "\\":
            index += 2
            continue
        if char == '"':
            return index + 1
        if char == "\n":
            raise ConfigError("String KDL incompleta.")
        index += 1
    raise ConfigError("String KDL incompleta.")


def _kdl_skip_block(text: str, start: int) -> int:
    depth = 0
    index = start
    while index < len(text):
        if text.startswith("//", index):
            end = text.find("\n", index)
            index = len(text) if end < 0 else end + 1
            continue
        if text.startswith("/*", index):
            end = text.find("*/", index + 2)
            if end < 0:
                raise ConfigError("Comentário KDL incompleto.")
            index = end + 2
            continue
        if text.startswith("/-", index):
            index += 2
            continue
        char = text[index]
        if char == '"':
            index = _kdl_skip_string(text, index)
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index + 1
        index += 1
    raise ConfigError("Bloco KDL incompleto.")


def _kdl_tokens(text: str) -> list[_Tok]:
    tokens: list[_Tok] = []
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char in " \t\r\n":
            index += 1
            continue
        if text.startswith("//", index):
            end = text.find("\n", index)
            index = length if end < 0 else end + 1
            continue
        if text.startswith("/*", index):
            end = text.find("*/", index + 2)
            if end < 0:
                raise ConfigError("Comentário KDL incompleto.")
            index = end + 2
            continue
        if text.startswith("/-", index):
            index += 2
            while index < length and text[index] in " \t\r\n":
                index += 1
            if index < length and text[index] == "{":
                index = _kdl_skip_block(text, index)
                continue
            start = index
            while index < length and text[index] not in " \t\r\n{};=":
                if text[index] == '"':
                    index = _kdl_skip_string(text, index)
                    break
                index += 1
            if index == start and index < length:
                index += 1
            look = index
            while look < length and text[look] in " \t\r\n":
                look += 1
            if look < length and text[look] == "{":
                index = _kdl_skip_block(text, look)
            continue
        if char == "r":
            match = re.match(r'r(#*)"', text[index:])
            if match:
                hashes = match.group(1)
                content_start = index + match.end()
                terminator = '"' + hashes
                end = text.find(terminator, content_start)
                if end < 0:
                    raise ConfigError("String crua KDL incompleta.")
                tokens.append(_Tok("string", text[content_start:end], index, end + len(terminator)))
                index = end + len(terminator)
                continue
        if char == '"':
            end = _kdl_skip_string(text, index)
            tokens.append(_Tok("string", text[index + 1:end - 1], index, end))
            index = end
            continue
        if char in "{};=":
            tokens.append(_Tok(char, char, index, index + 1))
            index += 1
            continue
        start = index
        while index < length and text[index] not in " \t\r\n{};=":
            if (text.startswith("//", index) or text.startswith("/*", index)
                    or text.startswith("/-", index) or text[index] == '"'):
                break
            index += 1
        if index == start:
            tokens.append(_Tok("other", char, index, index + 1))
            index += 1
        else:
            tokens.append(_Tok("ident", text[start:index], start, index))
    return tokens


def _niri_binds_spans(tokens: list[_Tok]):
    spans = []
    depth = 0
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token.kind == "{":
            depth += 1
            index += 1
            continue
        if token.kind == "}":
            depth -= 1
            if depth < 0:
                raise ConfigError("Chaves KDL desbalanceadas.")
            index += 1
            continue
        if depth == 0 and token.kind == "ident" and token.value == "binds":
            look = index + 1
            while look < len(tokens) and tokens[look].kind not in ("{", ";", "}"):
                look += 1
            if look < len(tokens) and tokens[look].kind == "{":
                inner_depth = 1
                end = look + 1
                while end < len(tokens) and inner_depth:
                    if tokens[end].kind == "{":
                        inner_depth += 1
                    elif tokens[end].kind == "}":
                        inner_depth -= 1
                    end += 1
                if inner_depth:
                    raise ConfigError("Seção binds do Niri incompleta.")
                spans.append((look, end - 1, tokens[look], tokens[end - 1]))
                index = end
                continue
        index += 1
    if depth:
        raise ConfigError("Chaves KDL desbalanceadas.")
    return spans


def _niri_match_brace(tokens: list[_Tok], open_index: int, end: int) -> int:
    depth = 1
    index = open_index + 1
    while index < end:
        if tokens[index].kind == "{":
            depth += 1
        elif tokens[index].kind == "}":
            depth -= 1
            if depth == 0:
                return index
        index += 1
    raise ConfigError("Bloco KDL incompleto.")


def _niri_find_nodes(tokens: list[_Tok], start: int, end: int, name: str):
    found = []
    depth = 0
    index = start
    while index < end:
        token = tokens[index]
        if token.kind == "{":
            depth += 1
            index += 1
            continue
        if token.kind == "}":
            if depth == 0:
                raise ConfigError("Chaves KDL desbalanceadas.")
            depth -= 1
            index += 1
            continue
        if depth == 0 and token.kind == "ident" and token.value == name:
            look = index + 1
            while look < end and tokens[look].kind not in ("{", ";", "}"):
                look += 1
            if look < end and tokens[look].kind == "{":
                close = _niri_match_brace(tokens, look, end)
                found.append((index, look, close))
                index = close + 1
                continue
        index += 1
    return found


def _niri_direct_names(tokens: list[_Tok], start: int, end: int) -> set[str]:
    names = set()
    depth = 0
    for token in tokens[start:end]:
        if token.kind == "{":
            depth += 1
        elif token.kind == "}":
            depth -= 1
        elif depth == 0 and token.kind in ("ident", "string"):
            names.add(token.value)
    return names


def _niri_insert_motion(text: str, motion: tuple | None = NIRI_MOTION) -> str:
    if motion is None:
        return text
    tokens = _kdl_tokens(text)
    spans = _niri_find_nodes(tokens, 0, len(tokens), "animations")
    if len(spans) > 1:
        raise ConfigError("Mais de uma seção animations no Niri; configuração ambígua.")
    entries = []
    for name, body in motion:
        lines = [f"{name} {{"]
        lines.extend(f"    {line}" for line in body)
        lines.append("}")
        entries.append((name, lines))
    if spans:
        _start, open_index, close_index = spans[0]
        existing = _niri_direct_names(tokens, open_index + 1, close_index)
        if "off" in existing:
            return text
        missing = [lines for name, lines in entries if name not in existing]
        if not missing:
            return text
        body_lines = [NIRI_MOTION_START]
        for lines in missing:
            body_lines.extend(lines)
        body_lines.append(NIRI_MOTION_END)
        return _insert_lines_before_close(text, tokens[close_index].start, body_lines, "    ")
    lines = [NIRI_MOTION_START, "animations {"]
    for _name, entry in entries:
        lines.extend("    " + line for line in entry)
    lines.extend(["}", NIRI_MOTION_END])
    return _append_managed(text, lines)


def _niri_xkb_lines(preset: tuple[str, str, str], existing: set[str] | None = None) -> list[str]:
    layout, model, variant = preset
    existing = existing or set()
    lines = []
    if "layout" not in existing:
        lines.append(f'layout "{layout}"')
    if variant and "variant" not in existing:
        lines.append(f'variant "{variant}"')
    if model and "model" not in existing:
        lines.append(f'model "{model}"')
    return lines


def _niri_insert_keyboard(text: str, preset: tuple[str, str, str] | None) -> str:
    if preset is None:
        return text
    tokens = _kdl_tokens(text)
    inputs = _niri_find_nodes(tokens, 0, len(tokens), "input")
    if len(inputs) > 1:
        raise ConfigError("Mais de uma seção input no Niri; configuração ambígua.")
    if not inputs:
        layout, model, variant = preset
        lines = [NIRI_KEYBOARD_START, "input {", "    keyboard {", "        xkb {"]
        if layout:
            lines.append(f'            layout "{layout}"')
        if variant:
            lines.append(f'            variant "{variant}"')
        if model:
            lines.append(f'            model "{model}"')
        lines.extend(["        }", "    }", "}", NIRI_KEYBOARD_END])
        return _append_managed(text, lines)
    _start, open_index, close_index = inputs[0]
    keyboards = _niri_find_nodes(tokens, open_index + 1, close_index, "keyboard")
    if len(keyboards) > 1:
        raise ConfigError("Mais de uma seção keyboard no input do Niri.")
    if not keyboards:
        layout, model, variant = preset
        lines = [
            NIRI_KEYBOARD_START,
            "keyboard {",
            "    xkb {",
        ]
        if layout:
            lines.append(f'        layout "{layout}"')
        if variant:
            lines.append(f'        variant "{variant}"')
        if model:
            lines.append(f'        model "{model}"')
        lines.extend(["    }", "}", NIRI_KEYBOARD_END])
        return _insert_lines_before_close(text, tokens[close_index].start, lines, "    ")
    _kstart, kopen, kclose = keyboards[0]
    xkbs = _niri_find_nodes(tokens, kopen + 1, kclose, "xkb")
    if len(xkbs) > 1:
        raise ConfigError("Mais de uma seção xkb no teclado do Niri.")
    if not xkbs:
        layout, model, variant = preset
        lines = [NIRI_KEYBOARD_START, "xkb {"]
        if layout:
            lines.append(f'    layout "{layout}"')
        if variant:
            lines.append(f'    variant "{variant}"')
        if model:
            lines.append(f'    model "{model}"')
        lines.extend(["}", NIRI_KEYBOARD_END])
        return _insert_lines_before_close(text, tokens[kclose].start, lines, "    ")
    _xstart, xopen, xclose = xkbs[0]
    existing = _niri_direct_names(tokens, xopen + 1, xclose)
    if "layout" in existing:
        return text
    additions = _niri_xkb_lines(preset, existing)
    if not additions:
        return text
    lines = [NIRI_KEYBOARD_START] + additions + [NIRI_KEYBOARD_END]
    return _insert_lines_before_close(text, tokens[xclose].start, lines, "    ")


def _niri_existing_env_keys(text: str, tokens: list[_Tok]) -> set[str]:
    keys: set[str] = set()
    for _start, open_index, close_index in _niri_find_nodes(
            tokens, 0, len(tokens), "environment"):
        body = text[tokens[open_index].end:tokens[close_index].start]
        for part in re.split(r"[;\n]", body):
            match = re.match(r'\s*([A-Za-z_][A-Za-z0-9_]*)\s+"', part)
            if match:
                keys.add(match.group(1))
    return keys


def _niri_insert_env(text: str, theme_env: dict[str, str]) -> str:
    if not theme_env:
        return text
    tokens = _kdl_tokens(text)
    nodes = _niri_find_nodes(tokens, 0, len(tokens), "environment")
    if len(nodes) > 1:
        raise ConfigError("Mais de uma seção environment no Niri; configuração ambígua.")
    existing = _niri_existing_env_keys(text, tokens)
    missing = [(key, value) for key, value in theme_env.items() if key not in existing]
    if not missing:
        return text
    if nodes:
        _start, _open_index, close_index = nodes[0]
        lines = [NIRI_ENV_START]
        lines.extend(f'{key} "{value}"' for key, value in missing)
        lines.append(NIRI_ENV_END)
        return _insert_lines_before_close(text, tokens[close_index].start, lines, "    ")
    lines = [NIRI_ENV_START, "environment {"]
    lines.extend(f'    {key} "{value}"' for key, value in missing)
    lines.extend(["}", NIRI_ENV_END])
    return _append_managed(text, lines)


def _norm_mods(parts, aliases):
    mods = set()
    for part in parts:
        value = part.strip().lower()
        if not value:
            continue
        value = aliases.get(value, value)
        if value:
            mods.add(value)
    return frozenset(mods)


_NIRI_ALIASES = {
    "mod": "super", "super": "super", "logo": "super", "win": "super", "mod4": "super",
    "ctrl": "ctrl", "control": "ctrl", "alt": "alt", "mod1": "alt", "shift": "shift",
}
_MANGO_ALIASES = {
    "super": "super", "mod4": "super", "win": "super", "logo": "super",
    "ctrl": "ctrl", "control": "ctrl", "alt": "alt", "mod1": "alt",
    "shift": "shift", "none": "",
}
_LABWC_ALIASES = {
    "w": "super", "super": "super", "mod4": "super",
    "s": "shift", "shift": "shift", "c": "ctrl", "control": "ctrl",
    "a": "alt", "mod1": "alt", "h": "hyper", "m": "meta",
}


def _niri_norm(combo: str):
    parts = combo.split("+")
    key = parts[-1].strip().lower()
    return _norm_mods(parts[:-1], _NIRI_ALIASES), key


def _mango_norm(mods: str, key: str):
    split = re.split(r"[+,]", mods)
    return _norm_mods(split, _MANGO_ALIASES), key.strip().lower()


def _labwc_norm(combo: str):
    parts = combo.split("-")
    key = parts[-1].strip().lower()
    return _norm_mods(parts[:-1], _LABWC_ALIASES), key


def _combo_norm(compositor: str, combo: str):
    if compositor == "niri":
        return _niri_norm(combo)
    if compositor == "mangowc":
        mods, key = combo.rsplit("+", 1) if "+" in combo else ("", combo)
        return _mango_norm(mods, key)
    return _labwc_norm(combo)


def _niri_reserved_keys(text: str) -> set:
    tokens = _kdl_tokens(text)
    spans = _niri_binds_spans(tokens)
    reserved = set()
    for open_index, close_index, _open, _close in spans:
        index = open_index + 1
        while index < close_index:
            token = tokens[index]
            if token.kind == ";":
                index += 1
                continue
            if token.kind in ("ident", "string"):
                combo = token.value
                look = index + 1
                while look < close_index and tokens[look].kind not in ("{", ";", "}"):
                    look += 1
                if look < close_index and tokens[look].kind == "{":
                    reserved.add(_niri_norm(combo))
                    depth = 1
                    look += 1
                    while look < close_index and depth:
                        if tokens[look].kind == "{":
                            depth += 1
                        elif tokens[look].kind == "}":
                            depth -= 1
                        look += 1
                    index = look
                    continue
                index = look + 1 if look < close_index else close_index
                continue
            index += 1
    return reserved


def _niri_has_startup(text: str, launcher: Path) -> bool:
    tokens = _kdl_tokens(text)
    wanted = str(launcher)
    for index, token in enumerate(tokens):
        if token.kind != "ident" or token.value != "spawn-at-startup":
            continue
        args = []
        look = index + 1
        while look < len(tokens) and tokens[look].kind not in (";", "{", "}"):
            if tokens[look].kind == "string":
                args.append(tokens[look].value)
            look += 1
        if len(args) >= 2 and args[0] == wanted and args[1] == "start":
            return True
    return False


def _niri_actions(text: str) -> set[str]:
    return {token.value for token in _kdl_tokens(text) if token.kind == "ident"}


def _niri_insert_keys(text: str, lines: list[str], *, managed: bool) -> str:
    tokens = _kdl_tokens(text)
    spans = _niri_binds_spans(tokens)
    if len(spans) > 1:
        raise ConfigError("Mais de uma seção binds no Niri; configuração ambígua.")
    entries = list(lines)
    if spans:
        if managed:
            entries = [NIRI_KEYS_START] + entries + [NIRI_KEYS_END]
        _open_index, _close_index, _open_tok, close_tok = spans[0]
        return _insert_lines_before_close(text, close_tok.start, entries, "    ")
    body = ["binds {"] + ["    " + line for line in entries] + ["}"]
    if managed:
        # The whole newly created binds section is the managed block, so its
        # inner key markers are not nested inside a second marker pair.
        body = [NIRI_SECTION_START] + body + [NIRI_SECTION_END]
    return _append_managed(text, body)


def _niri_ensure_base(text: str) -> str:
    actions = _niri_actions(text)
    if "quit" in actions and ({"spawn", "spawn-sh"} & actions):
        return text
    reserved = _niri_reserved_keys(text)
    lines = []
    if not ({"spawn", "spawn-sh"} & actions):
        terminal = "Mod+T"
        for candidate in ("Mod+T", "Mod+Return", "Mod+Alt+T", "Mod+Ctrl+T"):
            if _niri_norm(candidate) not in reserved:
                terminal = candidate
                reserved.add(_niri_norm(candidate))
                break
        lines.append(f'{terminal} {{ spawn "foot"; }}')
    if "quit" not in actions:
        quit_key = "Mod+Shift+E"
        for candidate in ("Mod+Shift+E", "Ctrl+Alt+Delete", "Mod+Alt+E"):
            if _niri_norm(candidate) not in reserved:
                quit_key = candidate
                reserved.add(_niri_norm(candidate))
                break
        lines.append(f"{quit_key} {{ quit; }}")
    return _niri_insert_keys(text, lines, managed=False)


def _choose_keys(compositor: str, reserved: set) -> dict[str, str]:
    chosen: dict[str, str] = {}
    for action in ACTIONS:
        for candidate in CANDIDATES[compositor][action]:
            token = _combo_norm(compositor, candidate)
            if token not in reserved:
                chosen[action] = candidate
                reserved.add(token)
                break
        else:
            raise ConfigError(f"Sem atalho livre para {action} em {compositor}.")
    return chosen


def _keep_editor_values(backend, path, old, generated, *, reset_keyboard=False,
                        reset_motion=False, preserve_motion=False):
    """Repair regenerates managed blocks, including shortcuts edited in Settings."""
    if not old or old == generated:
        return generated
    has_previous = os.path.lexists(path.with_name(path.name + '.ananta-previous'))
    if not has_previous and not preserve_motion:
        return generated
    from adapters.wayland.settings import provider
    editor = provider(backend)
    context = dict(filename=path.name, outputs=[])
    current = {f['key']:f['value'] for f in editor.fields(generated, **context)}
    edits = {f['key']:f['value'] for f in editor.fields(old, **context)
             if f['key'] in current and current[f['key']] != f['value']
             and not (reset_keyboard and f['key'] in (
                 'xkb_rules_layout', 'xkb_rules_variant', 'xkb_rules_model'))
             and not (reset_motion and _is_motion_field(f['key']))
             and (has_previous or preserve_motion and _is_motion_field(f['key']))}
    if edits.get('ananta_motion_preset') == 'Personalizado':
        edits.pop('ananta_motion_preset')
    return editor.render(generated, edits, **context) if edits else generated


def _is_motion_field(key):
    return (key == 'ananta_motion_preset' or key.startswith('animation') or
            key in _MOTION_FIELDS)


def _active_motion_preset(backend, path, text):
    if not text:
        return None
    from adapters.wayland.settings import provider
    editor = provider(backend)
    context = dict(filename=path.name, outputs=[])
    field = next((item for item in editor.fields(text, **context)
                  if item['key'] == 'ananta_motion_preset'), None)
    if field is None:
        return None
    return editor.MOTION_PRESET_BY_LABEL.get(field['value'])


def _has_managed_motion(backend, text):
    if not text:
        return False
    if backend == 'niri':
        return NIRI_MOTION_START in text and NIRI_MOTION_END in text
    block = text.partition(MANGO_START)[2].partition(MANGO_END)[0]
    return bool(re.search(r'(?m)^\s*(?:animations|animation_[a-z0-9_]+)\s*=', block))


def _configure_niri(config_root: Path, home: Path, enable: bool, dry_run: bool,
                    keyboard: tuple[str, str, str] | None,
                    motion_preset) -> list[Path]:
    theme_env = _detect_theme_env() if enable else {}
    path = config_root / "niri" / "config.kdl"
    old_raw, old_text, old_mode = _read_regular(path)
    if not enable:
        if old_text is None:
            return []
        stripped, found = _remove_blocks(old_text, NIRI_BLOCKS)
        if not found:
            return []
        new_text = _disable_result(path, stripped)
        changed = _commit_text(path, old_raw, old_text, old_mode, new_text,
                               0o644, dry_run=dry_run, backup=False)
        return [path] if changed else []
    implicit_motion = motion_preset is _MOTION_PRESET_UNSET
    preserve_motion = implicit_motion and _has_managed_motion('niri', old_text)
    if implicit_motion:
        motion_preset = _active_motion_preset('niri', path, old_text) or 'ananta'
    reset_motion = not implicit_motion
    stripped = ""
    if old_text is not None and old_text.strip():
        stripped, _found = _remove_blocks(old_text, NIRI_BLOCKS)
        if keyboard is None:
            block = old_text.partition(NIRI_KEYBOARD_START)[2].partition(NIRI_KEYBOARD_END)[0]
            match = re.search(r'^\s*// ananta-keyboard: ([a-z0-9-]+)$', block, re.M)
            if match:
                keyboard = KEYBOARD_PRESETS.get(match[1])
    if stripped.strip():
        base = stripped
    else:
        system = _read_system_template(NIRI_SYSTEM_PATHS)
        base = _niri_ensure_base(system if system and system.strip() else NIRI_BASE)
    launcher = _launcher(home, "niri")
    motion = (niri_motion(motion_preset)
              if motion_preset is not None and motion_preset != "custom" else None)
    new_text = _niri_insert_motion(base, motion)
    new_text = _niri_insert_keyboard(new_text, keyboard)
    new_text = _niri_insert_env(new_text, theme_env)
    if keyboard and NIRI_KEYBOARD_START in new_text:
        preset = next(key for key, value in KEYBOARD_PRESETS.items() if value == keyboard)
        new_text = new_text.replace(NIRI_KEYBOARD_START, NIRI_KEYBOARD_START + f'\n// ananta-keyboard: {preset}', 1)
    reserved = _niri_reserved_keys(new_text)
    chosen = _choose_keys("niri", reserved)
    quote = _kdl_string(str(launcher))
    key_lines = [
        f'{chosen[action]} {{ spawn {quote} "action" {_kdl_string(action)}; }}'
        for action in ACTIONS
    ]
    new_text = _niri_insert_keys(new_text, key_lines, managed=True)
    if not _niri_has_startup(new_text, launcher):
        new_text = _append_managed(new_text, [
            NIRI_START,
            f'spawn-at-startup {quote} "start"',
            NIRI_END,
        ])
    new_text = _keep_editor_values(
        'niri', path, old_text, new_text, reset_motion=reset_motion,
        preserve_motion=preserve_motion)
    tokens = _kdl_tokens(new_text)
    _niri_binds_spans(tokens)
    changed = _commit_text(path, old_raw, old_text, old_mode, new_text,
                           0o644, dry_run=dry_run, backup=True)
    return [path] if changed else []


def _strip_mango_comment(line: str) -> str:
    result = []
    quote = ""
    index = 0
    while index < len(line):
        char = line[index]
        if quote:
            result.append(char)
            if char == "\\" and index + 1 < len(line):
                result.append(line[index + 1])
                index += 2
                continue
            if char == quote:
                quote = ""
        else:
            if char in "\"'":
                quote = char
                result.append(char)
            elif char == "#":
                break
            else:
                result.append(char)
        index += 1
    return "".join(result)


def _mango_reserved_keys(text: str) -> set:
    reserved = set()
    bind_re = re.compile(r"^(bind(?:c|l|r|p|n|s|sym)*)\s*=\s*(.*)$", re.I)
    for line in text.splitlines():
        stripped = _strip_mango_comment(line).strip()
        if not stripped:
            continue
        match = bind_re.match(stripped)
        if not match:
            continue
        fields = match.group(2).split(",")
        if len(fields) >= 2:
            reserved.add(_mango_norm(fields[0], fields[1]))
    return reserved


def _mango_actions(text: str) -> set[str]:
    actions = set()
    bind_re = re.compile(r"^bind(?:c|l|r|p|n|s|sym)*\s*=\s*(.*)$", re.I)
    for line in text.splitlines():
        stripped = _strip_mango_comment(line).strip()
        match = bind_re.match(stripped)
        if not match:
            continue
        fields = match.group(1).split(",")
        if len(fields) >= 3:
            actions.add(fields[2].strip().lower())
    return actions


def _mango_has_startup(text: str, launcher: Path) -> bool:
    wanted = str(launcher)
    for line in text.splitlines():
        stripped = _strip_mango_comment(line).strip()
        if not stripped:
            continue
        match = re.match(r"^(exec_once|exec|exec-once)\s*=\s*(.*)$", stripped)
        if not match:
            continue
        try:
            parts = shlex.split(match.group(2))
        except ValueError:
            parts = match.group(2).split()
        if len(parts) >= 2 and parts[0] == wanted and parts[1] == "start":
            return True
    return False


def _mango_ensure_base(text: str) -> str:
    actions = _mango_actions(text)
    if "quit" in actions and ({"spawn", "spawn_shell"} & actions):
        return text
    reserved = _mango_reserved_keys(text)
    lines = []
    if not ({"spawn", "spawn_shell"} & actions):
        terminal = ("Alt", "Return")
        for candidate in (("Alt", "Return"), ("SUPER+Alt", "Return"), ("SUPER+Ctrl", "Return")):
            if _mango_norm(candidate[0], candidate[1]) not in reserved:
                terminal = candidate
                reserved.add(_mango_norm(*candidate))
                break
        lines.append(f"bind={terminal[0]},{terminal[1]},spawn,foot")
    if "quit" not in actions:
        exit_key = ("SUPER", "m")
        for candidate in (("SUPER", "m"), ("SUPER+Shift", "q"), ("SUPER+Alt", "q")):
            if _mango_norm(candidate[0], candidate[1]) not in reserved:
                exit_key = candidate
                reserved.add(_mango_norm(*candidate))
                break
        lines.append(f"bind={exit_key[0]},{exit_key[1]},quit")
    if not lines:
        return text
    extra = "\n".join(lines) + "\n"
    if text and not text.endswith("\n"):
        text += "\n"
    return text + extra


def _mango_bind_parts(combo: str) -> tuple[str, str]:
    if "+" in combo:
        mods, key = combo.rsplit("+", 1)
    else:
        mods, key = "", combo
    rendered = "+".join(part.strip().upper() for part in mods.split("+") if part.strip())
    return rendered, key.strip()


def _mango_conf_keys(text: str) -> tuple[set[str], dict[str, str]]:
    keys = set()
    values = {}
    for line in text.splitlines():
        stripped = _strip_mango_comment(line).strip()
        if not stripped or "=" not in stripped:
            continue
        name, value = stripped.split("=", 1)
        name = name.strip().lower()
        if not re.fullmatch(r"[a-z0-9_.-]+", name):
            continue
        keys.add(name)
        values[name] = value.strip()
    return keys, values


def _mango_scalar(value) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return ",".join(_mango_scalar(item) for item in value)
    raise ConfigError("Valor de movimento inválido.")


def _toml_literal(value) -> str:
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return "[" + ", ".join(_toml_literal(item) for item in value) + "]"
    raise ConfigError("Valor TOML inválido.")


def _mango_motion_values(existing_keys: set[str], existing_values: dict[str, str],
                         motion: Mapping | None = MANGO_MOTION):
    if "animations" in existing_keys:
        value = existing_values.get("animations", "").strip().strip('"\'')
        if value.lower() in ("0", "false"):
            return {}
    if motion is None:
        return {}
    return {key: value for key, value in motion.items()
            if key not in existing_keys}


def _mango_keyboard_values(preset: tuple[str, str, str] | None,
                           existing_keys: set[str]) -> dict[str, str]:
    if preset is None or "xkb_rules_layout" in existing_keys:
        return {}
    layout, model, variant = preset
    values = {"xkb_rules_layout": layout}
    if variant and "xkb_rules_variant" not in existing_keys:
        values["xkb_rules_variant"] = variant
    if model and "xkb_rules_model" not in existing_keys:
        values["xkb_rules_model"] = model
    return values


def _find_unquoted(text: str, wanted: str) -> int:
    quote = ""
    index = 0
    while index < len(text):
        char = text[index]
        if quote:
            if quote == '"' and char == "\\":
                index += 2
                continue
            if char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
        elif char == wanted:
            return index
        index += 1
    return -1


def _toml_unquote(token: str) -> str:
    token = token.strip()
    if len(token) >= 2 and token[0] == token[-1] and token[0] in "\"'":
        if token[0] == '"':
            try:
                value = json.loads(token)
                if isinstance(value, str):
                    return value
            except ValueError:
                pass
        return token[1:-1]
    return token


def _mango_toml_entries(text: str):
    entries = []
    section = None
    for raw in text.splitlines():
        line = _strip_mango_comment(raw).strip()
        if not line:
            continue
        if line.startswith("[[") and line.endswith("]]"):
            section = "[[" + line[2:-2].strip().lower() + "]]"
            continue
        match = re.fullmatch(r"\[([^\[\]]+)\]", line)
        if match:
            section = match.group(1).strip().lower()
            continue
        equals = _find_unquoted(line, "=")
        if equals < 0:
            continue
        key = _toml_unquote(line[:equals])
        value = line[equals + 1:].strip()
        entries.append((section, key, value))
    return entries


def _mango_toml_quoted_strings(value: str) -> list[str]:
    strings = []
    pattern = re.compile(r'"((?:\\.|[^"\\])*)"')
    for match in pattern.finditer(value):
        raw = '"' + match.group(1) + '"'
        try:
            decoded = json.loads(raw)
        except ValueError:
            decoded = match.group(1)
        if isinstance(decoded, str):
            strings.append(decoded)
    return strings


def _mango_toml_has_startup(entries, launcher: Path) -> bool:
    wanted = str(launcher)
    for section, key, value in entries:
        if section not in (None, "global") or key.lower() != "exec_once":
            continue
        for candidate in _mango_toml_quoted_strings(value):
            try:
                parts = shlex.split(candidate)
            except ValueError:
                parts = candidate.split()
            if len(parts) >= 2 and parts[0] == wanted and parts[1] == "start":
                return True
    return False


def _mango_toml_reserved(entries) -> set:
    reserved = set()
    for section, key, _value in entries:
        if not section or not section.startswith(("bind.", "keybind.")):
            continue
        combo = key.strip()
        if "+" in combo:
            mods, last = combo.rsplit("+", 1)
        else:
            mods, last = "", combo
        reserved.add(_mango_norm(mods, last))
    return reserved


def _mango_toml_global(entries) -> tuple[set[str], dict[str, str], set[str]]:
    keys = set()
    values = {}
    actions = set()
    for section, key, value in entries:
        if section and section.startswith(("bind.", "keybind.")):
            command = value.strip().strip('"\'')
            if command:
                actions.add(command.split(",", 1)[0].strip().lower())
            continue
        if section not in (None, "global"):
            continue
        keys.add(key.lower())
        values[key.lower()] = value.strip()
    return keys, values, actions


def _mango_toml_ensure_base(text: str) -> str:
    entries = _mango_toml_entries(text)
    _keys, _values, actions = _mango_toml_global(entries)
    if "quit" in actions and ({"spawn", "spawn_shell"} & actions):
        return text
    reserved = _mango_toml_reserved(entries)
    lines = []
    if not ({"spawn", "spawn_shell"} & actions):
        combo = "Alt+Return"
        for candidate in ("Alt+Return", "SUPER+Alt+Return", "SUPER+Ctrl+Return"):
            if _combo_norm("mangowc", candidate) not in reserved:
                combo = candidate
                reserved.add(_combo_norm("mangowc", combo))
                break
        lines.append(f"{json.dumps(combo)} = {json.dumps('spawn,foot')}")
    if "quit" not in actions:
        combo = "SUPER+m"
        for candidate in ("SUPER+m", "SUPER+Shift+q", "SUPER+Alt+q"):
            if _combo_norm("mangowc", candidate) not in reserved:
                combo = candidate
                reserved.add(_combo_norm("mangowc", combo))
                break
        lines.append(f"{json.dumps(combo)} = {json.dumps('quit')}")
    if not lines:
        return text
    prefix = "" if not text or text.endswith("\n") else "\n"
    return text + prefix + "\n[bind.default]\n" + "\n".join(lines) + "\n"


def _mango_conf_env_keys(text: str) -> set[str]:
    keys: set[str] = set()
    for raw_line in text.splitlines():
        line = _strip_mango_comment(raw_line)
        match = re.match(r"^\s*env\s*=\s*([A-Za-z_][A-Za-z0-9_]*)\s*,", line)
        if match:
            keys.add(match.group(1))
    return keys


def _mango_toml_env_keys(text: str) -> set[str]:
    return {key for section, key, _value in _mango_toml_entries(text)
            if section == "env"}


def _mango_toml_env_header_index(lines: list[str]) -> int | None:
    for index, line in enumerate(lines):
        clean = _strip_mango_comment(line).strip()
        match = re.fullmatch(r"\[([^\[\]]+)\]", clean)
        if match and match.group(1).strip().lower() == "env":
            return index
    return None


def _mango_toml_insert_env(text: str, items: list[tuple[str, str]]) -> str:
    lines = text.splitlines(keepends=True)
    header = _mango_toml_env_header_index(lines)
    if header is None:
        return text
    end = len(lines)
    for index in range(header + 1, len(lines)):
        clean = _strip_mango_comment(lines[index]).strip()
        if re.fullmatch(r"\[\[?[^\[\]]+\]\]?", clean):
            end = index
            break
    block = [MANGO_ENV_START + "\n"]
    block.extend(f"{key} = {_toml_literal(value)}\n" for key, value in items)
    block.append(MANGO_ENV_END + "\n")
    prefix = lines[:end]
    if prefix and not prefix[-1].endswith("\n"):
        prefix[-1] += "\n"
    return "".join(prefix + block + lines[end:])


def _configure_mangowc(config_root: Path, home: Path, enable: bool, dry_run: bool,
                         keyboard: tuple[str, str, str] | None,
                         motion_preset) -> list[Path]:
    theme_env = _detect_theme_env() if enable else {}
    reset_keyboard = keyboard is not None
    conf_path = config_root / "mango" / "config.conf"
    toml_path = config_root / "mango" / "config.toml"
    conf_raw, conf_text, conf_mode = _read_regular(conf_path)
    if conf_text is not None:
        path, old_raw, old_text, old_mode, is_toml = (
            conf_path, conf_raw, conf_text, conf_mode, False)
    else:
        toml_raw, toml_text, toml_mode = _read_regular(toml_path)
        if toml_text is not None:
            path, old_raw, old_text, old_mode, is_toml = (
                toml_path, toml_raw, toml_text, toml_mode, True)
        else:
            path, old_raw, old_text, old_mode, is_toml = (
                conf_path, None, None, None, False)
    if not enable:
        if old_text is None:
            return []
        stripped, found = _remove_blocks(old_text, MANGO_BLOCKS)
        if not found:
            return []
        new_text = _disable_result(path, stripped)
        changed = _commit_text(path, old_raw, old_text, old_mode, new_text,
                               0o644, dry_run=dry_run, backup=False)
        return [path] if changed else []
    implicit_motion = motion_preset is _MOTION_PRESET_UNSET
    preserve_motion = implicit_motion and _has_managed_motion('mangowc', old_text)
    if implicit_motion:
        motion_preset = _active_motion_preset('mangowc', path, old_text) or 'ananta'
    reset_motion = not implicit_motion
    stripped = ""
    if old_text is not None and old_text.strip():
        stripped, _found = _remove_blocks(old_text, MANGO_BLOCKS)
        if keyboard is None and _found:
            block = old_text.partition(MANGO_START)[2].partition(MANGO_END)[0]
            match = re.search(r'^# ananta-keyboard: ([a-z0-9-]+)$', block, re.M)
            if match:
                keyboard = KEYBOARD_PRESETS.get(match[1])
    if stripped.strip():
        base = stripped
    else:
        system_paths = MANGO_TOML_SYSTEM_PATHS if is_toml else MANGO_SYSTEM_PATHS
        system = _read_system_template(system_paths)
        fallback = MANGO_TOML_BASE if is_toml else MANGO_BASE
        candidate = system if system and system.strip() else fallback
        base = _mango_toml_ensure_base(candidate) if is_toml else _mango_ensure_base(candidate)
    launcher = _launcher(home, "mangowc")
    theme_items: list[tuple[str, str]] = []
    if theme_env:
        existing_env = (_mango_toml_env_keys(base) if is_toml
                        else _mango_conf_env_keys(base))
        theme_items = [(key, value) for key, value in theme_env.items()
                       if key not in existing_env]
    toml_env_in_place = False
    if is_toml and theme_items:
        if _mango_toml_env_header_index(base.splitlines(keepends=True)) is not None:
            base = _mango_toml_insert_env(base, theme_items)
            toml_env_in_place = True
    if is_toml:
        entries = _mango_toml_entries(base)
        reserved = _mango_toml_reserved(entries)
        existing_keys, existing_values, _actions = _mango_toml_global(entries)
        need_startup = not _mango_toml_has_startup(entries, launcher)
    else:
        reserved = _mango_reserved_keys(base)
        existing_keys, existing_values = _mango_conf_keys(base)
        need_startup = not _mango_has_startup(base, launcher)
    chosen = _choose_keys("mangowc", reserved)
    motion_values = (mango_motion(motion_preset)
                     if motion_preset is not None and motion_preset != "custom" else None)
    motion = _mango_motion_values(existing_keys, existing_values, motion_values)
    keyboard_values = _mango_keyboard_values(keyboard, existing_keys)
    global_lines = []
    if need_startup:
        startup = shlex.join([str(launcher), "start"])
        global_lines.append(
            f"exec_once = {_toml_literal(startup)}" if is_toml
            else f"exec_once={startup}")
    for key, value in keyboard_values.items():
        global_lines.append(
            f"{key} = {_toml_literal(value)}" if is_toml
            else f"{key}={value}")
    for key, value in motion.items():
        global_lines.append(
            f"{key} = {_toml_literal(value)}" if is_toml
            else f"{key}={_mango_scalar(value)}")
    bind_lines = []
    for action in ACTIONS:
        mods, key = _mango_bind_parts(chosen[action])
        command = shlex.join([str(launcher), "action", action])
        if is_toml:
            combo = f"{mods}+{key}" if mods else key
            bind_lines.append(
                f"{json.dumps(combo)} = {_toml_literal('spawn,' + command)}")
        else:
            bind_lines.append(f"bind={mods},{key},spawn,{command}")
    lines = [MANGO_START]
    if keyboard_values:
        preset = next(key for key, value in KEYBOARD_PRESETS.items() if value == keyboard)
        lines.append(f"# ananta-keyboard: {preset}")
    if is_toml:
        if global_lines:
            lines.append("[global]")
            lines.extend(global_lines)
            lines.append("")
        if theme_items and not toml_env_in_place:
            lines.append("[env]")
            lines.extend(f"{key} = {_toml_literal(value)}" for key, value in theme_items)
            lines.append("")
        lines.append("[bind.default]")
        lines.extend(bind_lines)
    else:
        lines.extend(global_lines)
        if theme_items:
            lines.extend(f"env={key},{value}" for key, value in theme_items)
        lines.append("key_mode=default")
        lines.extend(bind_lines)
    lines.append(MANGO_END)
    if not is_toml and any(len(line) > 500 for line in lines):
        raise ConfigError("Caminho longo demais para a configuração do MangoWC.")
    new_text = _append_managed(base, lines)
    new_text = _keep_editor_values(
        'mangowc', path, old_text, new_text, reset_keyboard=reset_keyboard,
        reset_motion=reset_motion, preserve_motion=preserve_motion)
    changed = _commit_text(path, old_raw, old_text, old_mode, new_text,
                           0o644, dry_run=dry_run, backup=True)
    return [path] if changed else []


def _mask_xml(text: str) -> str:
    def blank(match):
        return " " * len(match.group(0))
    masked = re.sub(r"<!--.*?-->", blank, text, flags=re.S)
    masked = re.sub(r"<!\[CDATA\[.*?\]\]>", blank, masked, flags=re.S)
    return masked


def _xml_parse(text: str) -> ET.Element:
    try:
        root = ET.fromstring(text)
    except ET.ParseError as error:
        raise ConfigError(f"XML inválido na configuração do labwc: {error}") from error
    if root.tag.split("}")[-1] != "labwc_config":
        raise ConfigError("A configuração do labwc precisa usar <labwc_config>.")
    return root


def _labwc_reserved_keys(text: str) -> set:
    tree = _xml_parse(text)
    reserved = set()
    for element in tree.iter():
        tag = element.tag.split("}")[-1]
        if tag == "keybind" and "key" in element.attrib:
            reserved.add(_labwc_norm(element.attrib["key"]))
    if re.search(r"<default\b", _mask_xml(text)):
        reserved.update(_labwc_norm(key) for key in LABWC_DEFAULT_KEYS)
    return reserved


def _labwc_action_value(action: ET.Element, name: str) -> str:
    if name in action.attrib:
        return action.attrib[name]
    for child in action:
        if child.tag.split("}")[-1] == name and child.text:
            return child.text.strip()
    return ""


def _labwc_actions_text(text: str) -> tuple[bool, bool]:
    tree = _xml_parse(text)
    has_exit = False
    has_terminal = False
    terminal_words = ("terminal", "foot", "kitty", "alacritty", "wezterm",
                      "konsole", "xterm", "gnome-terminal", "xfce4-terminal")
    for element in tree.iter():
        if element.tag.split("}")[-1] != "action":
            continue
        name = _labwc_action_value(element, "name").lower()
        if name == "exit":
            has_exit = True
        elif name == "execute":
            command = _labwc_action_value(element, "command").lower()
            if not command:
                command = _labwc_action_value(element, "execute").lower()
            if any(word in command for word in terminal_words):
                has_terminal = True
    return has_terminal, has_exit


def _labwc_insert_keyboard_block(text: str, lines: list[str], *,
                                 markers: tuple[str, str] | None = None) -> str:
    masked = _mask_xml(text)
    keyboard_open = re.compile(r"<keyboard\b[^>]*>", re.I)
    matches = list(keyboard_open.finditer(masked))
    if len(matches) > 1:
        raise ConfigError("Mais de uma seção <keyboard> no rc.xml.")
    inner_lines = list(lines)
    if markers is not None:
        inner_lines = [markers[0]] + inner_lines + [markers[1]]
    if matches:
        match = matches[0]
        original_open = text[match.start():match.end()]
        if original_open.rstrip().endswith("/>"):
            opening = re.sub(r"\s*/>$", ">", original_open)
            line_start = text.rfind("\n", 0, match.start()) + 1
            prefix = text[line_start:match.start()]
            indent = prefix if prefix.strip() == "" else ""
            child = indent + "  "
            replacement = (opening + "\n"
                           + "".join(child + line + "\n" for line in inner_lines)
                           + indent + "</keyboard>")
            result = text[:match.start()] + replacement + text[match.end():]
            _xml_parse(result)
            return result
        close = re.search(r"</keyboard\s*>", masked[match.end():], re.I)
        if not close:
            raise ConfigError("Seção <keyboard> do labwc sem fechamento.")
        close_pos = match.end() + close.start()
        result = _insert_lines_before_close(text, close_pos, inner_lines, "  ")
        _xml_parse(result)
        return result
    root_close = re.search(r"</labwc_config\s*>", masked, re.I)
    if root_close:
        if markers is not None:
            snippet = [markers[0], "<keyboard>"]
            snippet.extend("  " + line for line in lines)
            snippet.extend(["</keyboard>", markers[1]])
        else:
            snippet = ["<keyboard>"] + ["  " + line for line in lines] + ["</keyboard>"]
        result = _insert_lines_before_close(text, root_close.start(), snippet, "  ")
        _xml_parse(result)
        return result
    root_self = re.search(r"<labwc_config\b[^>]*/>", masked, re.I)
    if root_self:
        original = text[root_self.start():root_self.end()]
        opening = re.sub(r"\s*/>$", ">", original)
        if markers is not None:
            snippet = [markers[0], "  <keyboard>"]
            snippet.extend("    " + line for line in lines)
            snippet.extend(["  </keyboard>", markers[1]])
        else:
            snippet = ["  <keyboard>"] + ["    " + line for line in lines] + ["  </keyboard>"]
        replacement = opening + "\n" + "\n".join(snippet) + "\n</labwc_config>"
        result = text[:root_self.start()] + replacement + text[root_self.end():]
        _xml_parse(result)
        return result
    raise ConfigError("Elemento raiz do labwc não encontrado.")


def _labwc_ensure_base(text: str) -> str:
    has_terminal, has_exit = _labwc_actions_text(text)
    if has_terminal and has_exit:
        return text
    reserved = _labwc_reserved_keys(text)
    lines = []
    if not has_terminal:
        key = "W-Return"
        for candidate in ("W-Return", "W-t", "W-S-Return", "W-C-Return"):
            if _labwc_norm(candidate) not in reserved:
                key = candidate
                reserved.add(_labwc_norm(candidate))
                break
        lines.extend([
            f'<keybind key={quoteattr(key)}>',
            '  <action name="Execute" command="lab-sensible-terminal" />',
            "</keybind>",
        ])
    if not has_exit:
        key = "W-Escape"
        for candidate in ("W-Escape", "W-S-q", "W-C-q", "W-S-Escape"):
            if _labwc_norm(candidate) not in reserved:
                key = candidate
                reserved.add(_labwc_norm(candidate))
                break
        lines.extend([
            f'<keybind key={quoteattr(key)}>',
            '  <action name="Exit" />',
            "</keybind>",
        ])
    return _labwc_insert_keyboard_block(text, lines)


def _labwc_system_paths(env: Mapping[str, str]) -> tuple[str, ...]:
    raw = env.get("XDG_CONFIG_DIRS") or "/etc/xdg"
    paths = []
    for directory in str(raw).split(":"):
        if not directory or not os.path.isabs(directory):
            continue
        paths.append(str(Path(directory) / "labwc" / "rc.xml"))
    return tuple(paths)


def _labwc_has_startup(text: str, launcher: Path) -> bool:
    wanted = str(launcher)
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if wanted in stripped and re.search(r"\bstart\b", stripped):
            return True
    return False


def _managed_block_payload_lines(text: str, start: str, end: str) -> list[str]:
    lines = text.splitlines()
    payload: list[str] = []
    inside = False
    for line in lines:
        marker = line.strip()
        if marker == start:
            if inside:
                raise ConfigError("Bloco gerenciado aninhado ou incompleto.")
            inside = True
            payload = []
            continue
        if marker == end:
            if not inside:
                raise ConfigError("Marcador final sem início correspondente.")
            return payload
        if inside:
            payload.append(line)
    if inside:
        raise ConfigError("Bloco gerenciado sem marcador final.")
    return []


def _labwc_env_keys(text: str) -> set[str]:
    keys = set()
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = re.match(r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=", stripped)
        if match:
            keys.add(match.group(1))
    return keys


def _configure_labwc(env: Mapping[str, str], config_root: Path, home: Path,
                     launcher: Path, enable: bool, dry_run: bool,
                     keyboard: tuple[str, str, str] | None) -> list[Path]:
    theme_env = _detect_theme_env() if enable else {}
    rc_path = config_root / "labwc" / "rc.xml"
    auto_path = config_root / "labwc" / "autostart"
    env_path = config_root / "labwc" / "environment"
    rc_raw, rc_text, rc_mode = _read_regular(rc_path)
    auto_raw, auto_text, auto_mode = _read_regular(auto_path)
    env_raw = env_text = env_mode = None
    if not enable or keyboard is not None or theme_env:
        env_raw, env_text, env_mode = _read_regular(env_path)
    changed_paths: list[Path] = []

    if not enable:
        if rc_text is not None:
            stripped, found = _remove_blocks(rc_text, LABWC_BLOCKS)
            if found:
                new_rc = _disable_result(rc_path, stripped)
                if new_rc is not None and new_rc.strip():
                    _xml_parse(new_rc)
                changed = _commit_text(rc_path, rc_raw, rc_text, rc_mode, new_rc,
                                       0o644, dry_run=dry_run, backup=False)
                if changed:
                    changed_paths.append(rc_path)
        if auto_text is not None:
            stripped, found = _remove_blocks(auto_text, LABWC_AUTOSTART_BLOCKS)
            if found:
                new_auto = _disable_result(auto_path, stripped)
                changed = _commit_text(auto_path, auto_raw, auto_text, auto_mode, new_auto,
                                       0o755, dry_run=dry_run, backup=False)
                if changed:
                    changed_paths.append(auto_path)
        if env_text is not None:
            stripped, found = _remove_blocks(
                env_text, LABWC_KEYBOARD_BLOCKS + LABWC_THEME_BLOCKS)
            if found:
                new_env = _disable_result(env_path, stripped)
                changed = _commit_text(env_path, env_raw, env_text, env_mode, new_env,
                                       0o644, dry_run=dry_run, backup=False)
                if changed:
                    changed_paths.append(env_path)
        return changed_paths

    # Compute both files before writing either one.
    stripped_rc = ""
    if rc_text is not None and rc_text.strip():
        stripped_rc, _found = _remove_blocks(rc_text, LABWC_BLOCKS)
    if stripped_rc.strip():
        rc_base = stripped_rc
    else:
        system = _read_system_template(_labwc_system_paths(env))
        rc_base = _labwc_ensure_base(system if system and system.strip() else LABWC_BASE)
    rc_reserved = _labwc_reserved_keys(rc_base)
    chosen = _choose_keys("labwc", rc_reserved)
    rc_lines = []
    for action in ACTIONS:
        command = shlex.join([str(launcher), "action", action])
        rc_lines.extend([
            f"<keybind key={quoteattr(chosen[action])}>",
            f'  <action name="Execute" command={quoteattr(command)} />',
            "</keybind>",
        ])
    new_rc_text = _labwc_insert_keyboard_block(
        rc_base, rc_lines, markers=(LABWC_START, LABWC_END))
    new_rc_text = _keep_editor_values('labwc', rc_path, rc_text, new_rc_text)

    stripped_auto = ""
    if auto_text is not None and auto_text.strip():
        stripped_auto, _found = _remove_blocks(auto_text, LABWC_AUTOSTART_BLOCKS)
    auto_base = stripped_auto
    if _labwc_has_startup(auto_base, launcher):
        new_auto_text = auto_base if auto_base.strip() else (None if auto_text is None else auto_base)
        if auto_text is None:
            new_auto_text = None
    else:
        auto_block = [LABWC_AUTOSTART_START]
        auto_block.append(f"{shlex.quote(str(launcher))} start &")
        auto_block.append(LABWC_AUTOSTART_END)
        new_auto_text = _append_managed(auto_base, auto_block)

    rc_changed = _commit_text(rc_path, rc_raw, rc_text, rc_mode, new_rc_text,
                              0o644, dry_run=dry_run, backup=True)
    if rc_changed:
        changed_paths.append(rc_path)
    auto_changed = _commit_text(auto_path, auto_raw, auto_text, auto_mode, new_auto_text,
                                0o755, dry_run=dry_run, backup=True)
    if auto_changed:
        changed_paths.append(auto_path)
    if keyboard is not None or theme_env:
        preserved_keyboard_lines: list[str] = []
        if keyboard is None and env_text is not None:
            preserved_keyboard_lines = _managed_block_payload_lines(
                env_text, LABWC_KEYBOARD_START, LABWC_KEYBOARD_END)
        stripped_env = ""
        if env_text is not None and env_text.strip():
            stripped_env, _found = _remove_blocks(
                env_text, LABWC_KEYBOARD_BLOCKS + LABWC_THEME_BLOCKS)
        env_base = stripped_env
        existing_env_keys = _labwc_env_keys(env_base)
        keyboard_env_lines: list[str] = []
        if keyboard is not None:
            layout, model, variant = keyboard
            if "XKB_DEFAULT_LAYOUT" not in existing_env_keys:
                keyboard_env_lines.append(f"XKB_DEFAULT_LAYOUT={layout}")
                if variant and "XKB_DEFAULT_VARIANT" not in existing_env_keys:
                    keyboard_env_lines.append(f"XKB_DEFAULT_VARIANT={variant}")
                if model and "XKB_DEFAULT_MODEL" not in existing_env_keys:
                    keyboard_env_lines.append(f"XKB_DEFAULT_MODEL={model}")
        else:
            keyboard_env_lines = preserved_keyboard_lines
        keyboard_keys = {line.split("=", 1)[0] for line in keyboard_env_lines
                         if "=" in line}
        skip_theme_keys = existing_env_keys | keyboard_keys
        theme_env_lines = [
            f"{key}={value}" for key, value in theme_env.items()
            if key not in skip_theme_keys
        ]
        new_env_text = env_base
        if keyboard_env_lines:
            new_env_text = _append_managed(
                new_env_text,
                [LABWC_KEYBOARD_START] + keyboard_env_lines + [LABWC_KEYBOARD_END])
        if theme_env_lines:
            new_env_text = _append_managed(
                new_env_text,
                [LABWC_THEME_START] + theme_env_lines + [LABWC_THEME_END])
        if not keyboard_env_lines and not theme_env_lines:
            new_env_text = env_base if env_base.strip() else None
        env_changed = _commit_text(env_path, env_raw, env_text, env_mode, new_env_text,
                                   0o644, dry_run=dry_run, backup=True)
        if env_changed:
            changed_paths.append(env_path)
    return changed_paths


def _validate_motion_preset(preset: object) -> None:
    if preset is _MOTION_PRESET_UNSET:
        return
    if preset is None or (isinstance(preset, str) and preset == "custom"):
        return
    if not isinstance(preset, str) or preset not in PRESET_IDS:
        raise ConfigError("Perfil de movimento inválido.")


def configure(env: Mapping[str, str], compositor: str, *,
              enable: bool = True, dry_run: bool = False,
              keyboard: str | None = None,
              motion_preset=_MOTION_PRESET_UNSET) -> list[str]:
    """Install or remove Ananta autostart/shortcuts for a compositor.

    Returns the configuration file paths that were (or, with dry_run, would
    be) modified. Backups are not included in the result. `keyboard` accepts
    the installer presets (br, us, pt and their aliases) or None. `motion_preset`
    accepts a native preset, `custom`, or None. If omitted, an existing native
    preset is kept; new configurations use Ananta.
    """
    if compositor not in COMPOSITORS:
        raise ValueError(f"Compositor inválido: {compositor!r}")
    _validate_motion_preset(motion_preset)
    if not isinstance(enable, bool) or not isinstance(dry_run, bool):
        raise TypeError("enable e dry_run precisam ser booleanos.")
    if not isinstance(env, Mapping):
        raise TypeError("env precisa ser um mapeamento.")
    preset = _keyboard_preset(keyboard)
    home_raw = env.get("HOME")
    if not isinstance(home_raw, str) or not home_raw or not os.path.isabs(home_raw):
        raise ConfigError("HOME precisa ser um caminho absoluto.")
    home = Path(home_raw)
    _checked_dir(home)
    raw_config = env.get("XDG_CONFIG_HOME")
    if isinstance(raw_config, str) and os.path.isabs(raw_config):
        config_root = Path(raw_config)
    else:
        config_root = home / ".config"
    if os.path.lexists(config_root):
        _checked_dir(config_root)
    launcher = _launcher(home, compositor)
    if compositor == "niri":
        changed = _configure_niri(config_root, home, enable, dry_run, preset,
                                  motion_preset)
    elif compositor == "mangowc":
        changed = _configure_mangowc(home / '.config', home, enable, dry_run, preset,
                                     motion_preset)
    else:
        # labwc has no native window animation settings; shell motion handles it.
        changed = _configure_labwc(env, config_root, home, launcher, enable, dry_run, preset)
    return [str(path) for path in changed]
