"""Opt-in, per-user Hyprland startup. No commands, reloads or system files."""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile


class Conflict(RuntimeError):
    pass


def require(ok, message):
    if not ok:
        raise Conflict(message)


# A single known end4 invocation, including the wallet handoff. Other startup
# layouts are not inferred from a partial match, filename or substring.
PREFIX=b'hl.exec_cmd("timeout 6s /usr/lib/kf6/pam_kwallet_init; '
END=b'exec qs -n -c end4-pC")'
ORIGINAL=PREFIX+END
LOCATION=b'\\"$HOME/.local/share/ananta/hyprland/releases/'
MANAGED=re.compile(re.escape(PREFIX+LOCATION)+rb'([a-f0-9]{64})'+
                   re.escape(b'/ananta-hyprland\\" _login')+rb'( --brilho)?'+re.escape(b" || "+END))
SKIP={"tests","__pycache__",".venv",".git",".lock"}
RELEASE_FILES = ("LICENSE", "TERCEIROS.md", "VERSION", "arte/entardecer.cjs")
LIMIT=1024*1024

SYSTEMD_UNIT_NAME = "ananta-hyprland.service"
SYSTEMD_HEADER = b"# Managed by ananta-hyprland"
HYPRLAND_BLOCK_START = b"# >>> ananta-hyprland >>>"
HYPRLAND_BLOCK_END = b"# <<< ananta-hyprland <<<"
HYPRLAND_NO_TRAIL_MARKER = b"# ananta:trim-leading-newline"

_MOD_ALIASES = {
    "SUPER": "SUPER",
    "MOD4": "SUPER",
    "WIN": "SUPER",
    "LOGO": "SUPER",
    "SHIFT": "SHIFT",
    "CTRL": "CTRL",
    "CONTROL": "CTRL",
    "ALT": "ALT",
    "MOD1": "ALT",
}

STANDARD_KEYBINDS: tuple[tuple[str, str], ...] = (
    ("SUPER, V", "overviewClipboardToggle"),
    ("SUPER, Tab", "overviewWorkspacesToggle"),
    ("SUPER, Period", "overviewEmojiToggle"),
    ("SUPER, I", "settingsToggle"),
    ("SUPER, A", "sidebarLeftToggle"),
    ("SUPER, N", "sidebarRightToggle"),
    ("SUPER SHIFT, E", "sessionToggle"),
    ("SUPER, M", "mediaControlsToggle"),
    ("SUPER SHIFT, S", "regionScreenshot"),
    ("SUPER ALT, R", "regionRecord"),
    ("SUPER, W", "wallpaperSelectorToggle"),
    ("SUPER SHIFT, W", "wallpaperSelectorRandom"),
    ("SUPER ALT, T", "toggleLightDark"),
    ("SUPER ALT, B", "panelFamilyCycle"),
    ("SUPER, L", "lock"),
    ("SUPER, B", "barToggle"),
    ("SUPER, O", "overlayToggle"),
    ("SUPER, Slash", "cheatsheetToggle"),
)

HYPRLAND_TEMPLATE_DIRS = (Path("/usr/share/hypr"), Path("/usr/local/share/hypr"))
_SESSION_IMPORT_VARS = (
    "WAYLAND_DISPLAY HYPRLAND_INSTANCE_SIGNATURE XDG_CURRENT_DESKTOP XDG_SESSION_TYPE "
    "XDG_CONFIG_HOME XDG_STATE_HOME XDG_DATA_HOME XDG_DATA_DIRS XDG_CACHE_HOME "
    "XDG_MENU_PREFIX QT_QPA_PLATFORM "
    "QT_QPA_PLATFORMTHEME KDE_SESSION_VERSION PAM_KWALLET5_LOGIN"
)
_SYSTEMD_START_CMD = (
    f"dbus-update-activation-environment --systemd {_SESSION_IMPORT_VARS} 2>/dev/null || true; "
    f"systemctl --user import-environment {_SESSION_IMPORT_VARS} && "
    f"systemctl --user daemon-reload && systemctl --user start {SYSTEMD_UNIT_NAME}"
)

LAUNCHER_KEYBIND: tuple[str, str] = ("SUPER, Super_L", "launcherToggle")
HYPRLAND_LUA_BLOCK_START = b"-- >>> ananta-hyprland >>>"
HYPRLAND_LUA_BLOCK_END = b"-- <<< ananta-hyprland <<<"
HYPRLAND_LUA_NO_TRAIL_MARKER = b"-- ananta:trim-leading-newline"
LUA_MANAGED_KEYBINDS: tuple[tuple[str, str, str, bool], ...] = (
    ("shell_launcher", "", "Super_L", True),
    ("shell_settings", "SUPER", "I", False),
    ("shell_wallpaper", "SUPER", "W", False),
    ("shell_bar", "SUPER", "B", False),
    ("shell_keys", "SUPER", "slash", False),
)
_LUA_MANAGED_EQUIVALENTS = frozenset({
    "settingsToggle",
    "wallpaperSelectorToggle",
    "barToggle",
    "cheatsheetToggle",
})
_SUPER_L_COMBOS = (((), "super_l"), (("SUPER",), "super_l"))
_SUPER_R_COMBOS = (((), "super_r"), (("SUPER",), "super_r"))
_LAUNCHER_SUPER_ALIASES = (
    ("Super_L", _SUPER_L_COMBOS),
    ("Super_R", _SUPER_R_COMBOS),
)


def _launcher_alias_counts(taken: set[tuple[tuple[str, ...], str]]) -> tuple[int, int]:
    """Count occupied and available Super aliases independently."""
    preserved = 0
    managed = 0
    for _, combos in _LAUNCHER_SUPER_ALIASES:
        if any(combo in taken for combo in combos):
            preserved += 1
        else:
            managed += 1
    return preserved, managed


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


def _clean_theme_env(theme_env: dict[str, str] | None) -> dict[str, str]:
    if not isinstance(theme_env, dict):
        return {}
    clean: dict[str, str] = {}
    for key, value in theme_env.items():
        if (isinstance(key, str) and isinstance(value, str)
                and _THEME_ENV_KEY_RE.fullmatch(key)
                and _THEME_ENV_VALUE_RE.fullmatch(value)):
            clean[key] = value
    return clean


def _extract_existing_env_vars(data: bytes) -> set[str]:
    """Extract env=KEY,... names already defined by the user outside our block."""
    names: set[str] = set()
    text = data.decode("utf-8", errors="replace")
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0]
        match = re.match(r"^\s*env\s*=\s*([A-Za-z_][A-Za-z0-9_]*)\s*,", line)
        if match:
            names.add(match.group(1))
    return names


def _extract_existing_lua_env_vars(data: bytes) -> set[str]:
    """Extract hl.env("KEY", ...) names already defined outside our block."""
    text = _strip_lua_comments(data.decode("utf-8", errors="replace"))
    names: set[str] = set()
    for match in re.finditer(r"\bhl\.env\s*\(\s*(?:\"([A-Za-z_][A-Za-z0-9_]*)\"|'([A-Za-z_][A-Za-z0-9_]*)')", text):
        names.add(match.group(1) or match.group(2))
    return names


def payload(folder):
    """The executable and its exact runtime, without tests or machine state."""
    lab=folder/"laboratorio"
    require(folder.is_absolute() and folder.resolve()==folder and lab.is_dir() and not lab.is_symlink(),
            "Caminho da versão inválido.")
    files=[folder/"ananta-hyprland"]
    for name in RELEASE_FILES:
        src = folder / name
        if os.path.lexists(src):
            require(src.resolve() == src, "Metadados indiretos na versão.")
            files.append(src)
    pending=[lab]
    while pending:
        for src in pending.pop().iterdir():
            if src.name in SKIP or src.suffix==".pyc":
                continue
            require(not src.is_symlink() and not src.name.startswith(".") and
                    not any(c in src.name for c in "\r\n\\"),"Arquivo indireto ou inesperado na versão.")
            if src.is_dir():
                pending.append(src)
            else:
                files.append(src)
    require(all(lab/item in files for item in ("shell.qml","daily_session.py","daily_logind.py",
                                              "daily_install.py","daily_lock.py")),
            "A versão está incompleta.")
    require(os.access(files[0],os.X_OK),"Iniciador ausente ou não executável.")
    for src in sorted(files):
        info=src.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and not info.st_mode & 0o022
                and info.st_size<32*LIMIT,"Item inesperado na versão.")
        yield src.relative_to(folder),src


def version(folder):
    digest=hashlib.sha256()
    for relative,src in payload(folder):
        digest.update(relative.as_posix().encode()+b"\0")
        with src.open("rb") as fd:
            digest.update(hashlib.file_digest(fd,"sha256").digest())
    return digest.hexdigest()


def checked_folder(folder):
    require(folder.is_absolute() and folder.resolve()==folder and folder.is_dir() and
            folder.stat().st_uid==os.getuid() and not folder.stat().st_mode&0o022,
            "Caminho de usuário ausente, indireto ou gravável por terceiros.")


def storage(home):
    checked_folder(home)
    current=home
    for component in (".local","share","ananta","hyprland"):
        current/=component
        current.mkdir(mode=0o700,exist_ok=True)
        checked_folder(current)
    return current


def _clean_stale_stages(releases):
    """Remove leftover temporary staging directories from an interrupted copy."""
    for entry in releases.iterdir():
        if not entry.name.startswith(".stage-"):
            continue
        try:
            info = entry.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid():
            shutil.rmtree(entry)


def stage(source,base,expected):
    require(re.fullmatch("[a-f0-9]{64}",expected) and version(source)==expected,
            "A versão mudou após a entrada. Teste a versão nova antes de fixar.")
    releases=base/"releases"
    releases.mkdir(mode=0o700,exist_ok=True)
    checked_folder(releases)
    _clean_stale_stages(releases)
    target=releases/expected
    if not os.path.lexists(target):
        with tempfile.TemporaryDirectory(dir=releases,prefix=".stage-") as tmp:
            bundle=Path(tmp)/"bundle"
            bundle.mkdir(mode=0o700)
            for relative,src in payload(source):
                dest=bundle/relative
                dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                with dest.open("xb") as out:
                    out.write(src.read_bytes())
                    os.fchmod(out.fileno(),0o700 if relative==Path("ananta-hyprland") else 0o600)
                    out.flush()
                    os.fsync(out.fileno())
            require(version(bundle)==expected,"Os arquivos mudaram durante a cópia.")
            bundle.rename(target)
    checked_folder(target)
    require(version(target)==expected,"A cópia instalada não corresponde à versão testada.")
    return target


def startup(env):
    home=Path(env["HOME"])
    checked_folder(home)
    root=Path(env.get("XDG_CONFIG_HOME") or home/".config")
    path=root/"hypr/hyprland/execs.lua"
    checked_folder(path.parent)
    require(path.resolve()==path and path.is_file(),"A inicialização do end4 não está disponível.")
    info=path.lstat()
    require(info.st_uid==os.getuid() and not info.st_mode&0o022 and info.st_nlink==1 and info.st_size<=LIMIT,
            "A inicialização do end4 é indireta ou insegura.")
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb") as fd:
        require(os.path.samestat(info,os.fstat(fd.fileno())),"O arquivo de entrada mudou.")
        data=fd.read(LIMIT+1)
    require(len(data)<=LIMIT and b"\0" not in data,"Arquivo de entrada inválido.")
    return path,info,data


def locate(data):
    candidates=[line.strip() for line in data.splitlines() if
                line.strip()==ORIGINAL or MANAGED.fullmatch(line.strip())]
    require(len(candidates)==1 and data.count(candidates[0])==1 and
            data.count(LOCATION)==int(candidates[0]!=ORIGINAL) and data.count(END)==1,
            "A entrada do end4 mudou ou está duplicada. O arquivo foi preservado.")
    return candidates[0]


def atomic(path,data,mode,check):
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=".ananta-")
    try:
        with os.fdopen(fd,"wb") as out:
            out.write(data)
            os.fchmod(out.fileno(),mode)
            out.flush()
            os.fsync(out.fileno())
        check()
        os.replace(tmp,path)
        directory=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(tmp).unlink(missing_ok=True)


def replace_line(env,current,old,new):
    path,info,data=current
    if old==new:
        return
    def unchanged():
        other,now,contents=startup(env)
        require(other==path and os.path.samestat(now,info) and now.st_ctime_ns==info.st_ctime_ns
                and contents==data,"O arquivo mudou durante a preparação.")
    atomic(path,data.replace(old,new,1),stat.S_IMODE(info.st_mode),unchanged)


@contextmanager
def _storage_lock(env):
    base=storage(Path(env["HOME"]))
    fd=os.open(base/"startup.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    with os.fdopen(fd,"r+b") as guard:
        require(stat.S_ISREG(os.fstat(fd).st_mode),"Trava inválida.")
        fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield base


@contextmanager
def operation(env):
    with _storage_lock(env) as base:
        current=startup(env)
        yield base,current,locate(current[2])


def legacy_managed(env):
    """Whether execs.lua carries an Ananta managed startup line.

    A readable execs.lua without the Ananta marker is ignored, including
    repeated disable calls and user/end4 variants. A file that still carries
    the marker but no longer matches the managed layout is a real Conflict.
    """
    home=Path(env["HOME"])
    checked_folder(home)
    root=Path(env.get("XDG_CONFIG_HOME") or home/".config")
    path=root/"hypr/hyprland/execs.lua"
    if not os.path.lexists(path):
        return False
    _path,_info,data=startup(env)
    if LOCATION not in data:
        return False
    locate(data)
    return True


def has_end4_startup(env) -> bool:
    """Read-only detection of an end4-pC startup; never creates directories."""
    raw_home = env.get("HOME")
    if not raw_home:
        return False
    home = Path(raw_home)
    if not home.is_dir():
        return False
    root = Path(env.get("XDG_CONFIG_HOME") or home / ".config")
    if not root.is_dir():
        return False
    try:
        if legacy_managed(env):
            return True
    except (Conflict, OSError, ValueError):
        pass
    path = root / "hypr/hyprland/execs.lua"
    if not os.path.lexists(path):
        return False
    try:
        _path, _info, data = startup(env)
    except (Conflict, OSError, ValueError):
        return False
    return b"end4-pC" in data or LOCATION in data


def _standalone_present(env):
    home=Path(env["HOME"])
    checked_folder(home)
    root=Path(env.get("XDG_CONFIG_HOME") or home/".config")
    unit_dir=root/"systemd"/"user"
    if (os.path.lexists(unit_dir/SYSTEMD_UNIT_NAME)
            or os.path.lexists(unit_dir/"graphical-session.target.wants"/SYSTEMD_UNIT_NAME)):
        return True
    lua=root/"hypr"/"hyprland.lua"
    if os.path.lexists(lua):
        _path,_info,data=hyprland_lua_target(env).read()
        if locate_hyprland_lua_block(data) is not None:
            return True
    conf=root/"hypr"/"hyprland.conf"
    if os.path.lexists(conf):
        _path,_info,data=hyprland_conf_target(env).read()
        if locate_hyprland_block(data) is not None:
            return True
    return False


def enable(env,source,expected,hardware=False):
    with operation(env) as (base,current,old):
        require(not _standalone_present(env),
                "Há um início automático independente da Ananta. Use ananta-hyprland disable antes de fixar o modo legado.")
        release=stage(source,base,expected)
        original=current[2].replace(old,ORIGINAL,1)
        backup=base/("execs-"+hashlib.sha256(original).hexdigest()+".lua")
        if not os.path.lexists(backup):
            atomic(backup,original,0o600,lambda:require(not os.path.lexists(backup),"Cópia já existente."))
        require(not backup.is_symlink() and backup.is_file() and backup.read_bytes()==original,
                "A cópia de recuperação diverge do original.")
        new=PREFIX+LOCATION+expected.encode()+b'/ananta-hyprland\\" _login'+(
            b" --brilho" if hardware else b"")+b" || "+END
        require(MANAGED.fullmatch(new),"Formato de inicialização inesperado.")
        replace_line(env,current,old,new)
        return release


def disable(env):
    with operation(env) as (_base,current,old):
        replace_line(env,current,old,ORIGINAL)
        return old!=ORIGINAL


def _config_root(env) -> Path:
    home = Path(env["HOME"])
    checked_folder(home)
    raw = env.get("XDG_CONFIG_HOME")
    root = Path(raw) if raw else home / ".config"
    if not root.exists():
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
    checked_folder(root)
    return root


def _trusted_template_data(candidate: Path, trusted_uid: int) -> bytes | None:
    try:
        if not os.path.lexists(candidate) or os.path.islink(candidate):
            return None
        info = candidate.lstat()
        if (
            candidate.resolve() != candidate
            or not stat.S_ISREG(info.st_mode)
            or info.st_uid != trusted_uid
            or info.st_mode & 0o022
            or info.st_size > LIMIT
        ):
            return None
    except OSError:
        return None
    try:
        with os.fdopen(os.open(candidate, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as fd:
            if not os.path.samestat(info, os.fstat(fd.fileno())):
                return None
            data = fd.read(LIMIT + 1)
    except OSError:
        return None
    if len(data) > LIMIT or b"\0" in data:
        return None
    return data


def seed_hyprland_config(
    env,
    *,
    template_dirs=HYPRLAND_TEMPLATE_DIRS,
    trusted_uid=0,
) -> Path | None:
    """Seed a fresh user's Hyprland config from a trusted system template."""
    raw_home = env.get("HOME")
    if not raw_home:
        return None
    home = Path(raw_home)
    if not home.is_dir():
        return None
    root = Path(env.get("XDG_CONFIG_HOME") or home / ".config")
    if (
        os.path.lexists(root / "hypr/hyprland.lua")
        or os.path.lexists(root / "hypr/hyprland.conf")
    ):
        return None
    selected = None
    for filename in ("hyprland.lua", "hyprland.conf"):
        for folder in template_dirs:
            data = _trusted_template_data(Path(folder) / filename, trusted_uid)
            if data is not None:
                selected = (filename, data)
                break
        if selected is not None:
            break
    if selected is None:
        return None
    filename, data = selected
    if filename == "hyprland.conf":
        data = re.sub(rb"(?m)^(\s*autogenerated\s*=\s*1\b)", rb"# \1", data)
    root = _config_root(env)
    hypr = root / "hypr"
    if not os.path.lexists(hypr):
        hypr.mkdir(mode=0o700)
    checked_folder(hypr)
    dest = hypr / filename

    def unchanged():
        require(not os.path.lexists(dest), "A configuração do Hyprland mudou durante a preparação.")

    atomic(dest, data, 0o644, unchanged)
    return dest


def _read_owned_regular(path: Path, missing_msg: str, unsafe_msg: str):
    checked_folder(path.parent)
    require(os.path.lexists(path), missing_msg)
    info = path.lstat()
    require(
        stat.S_ISREG(info.st_mode)
        and not stat.S_ISLNK(info.st_mode)
        and path.resolve() == path
        and info.st_uid == os.getuid()
        and not (info.st_mode & 0o022)
        and info.st_nlink == 1
        and info.st_size <= LIMIT,
        unsafe_msg,
    )
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as fd:
        require(os.path.samestat(info, os.fstat(fd.fileno())), "O arquivo mudou durante a leitura.")
        data = fd.read(LIMIT + 1)
    require(len(data) <= LIMIT and b"\0" not in data, "Arquivo inválido.")
    return path, info, data


def _escape_systemd_exec(path: Path) -> str:
    raw = str(path)
    require(not any(c in raw for c in "\r\n\0\"%$\\"), "Caminho incompatível com unidade systemd.")
    return f'"{raw}"'


class SystemdUnitTarget:
    """Pure file management for ~/.config/systemd/user/ananta-hyprland.service."""

    def __init__(self, env: dict[str, str]):
        self.env = env
        self.root = _config_root(env)
        self.unit_dir = self.root / "systemd" / "user"
        self.path = self.unit_dir / SYSTEMD_UNIT_NAME
        self.activation = self.unit_dir / "graphical-session.target.wants" / SYSTEMD_UNIT_NAME

    def _ensure_unit_dir(self) -> None:
        current = self.root
        for part in ("systemd", "user"):
            current /= part
            if not os.path.lexists(current):
                current.mkdir(mode=0o700)
            checked_folder(current)

    def render(self, release: Path, *, hardware: bool = False) -> bytes:
        launcher = release / "ananta-hyprland"
        exec_start = f"{_escape_systemd_exec(launcher)} _session"
        if hardware:
            exec_start += " --brilho"
        lines = [
            SYSTEMD_HEADER.decode("ascii"),
            "[Unit]",
            "Description=Ananta Shell for Hyprland",
            "After=graphical-session-pre.target",
            "ConditionPathExistsGlob=%t/hypr/*/.socket.sock",
            "PartOf=graphical-session.target",
            "StartLimitIntervalSec=120",
            "StartLimitBurst=4",
            "",
            "[Service]",
            "Type=simple",
            f"ExecStart={exec_start}",
            "KillMode=process",
            "Restart=on-failure",
            "RestartPreventExitStatus=75",
            "RestartSec=2",
            "",
            "[Install]",
            "WantedBy=graphical-session.target",
            "",
        ]
        return "\n".join(lines).encode("utf-8")

    def _check_existing(self):
        if not os.path.lexists(self.path):
            return None
        _, info, data = _read_owned_regular(
            self.path,
            "Unidade systemd ausente.",
            "A unidade systemd é indireta ou insegura.",
        )
        require(
            data.startswith(SYSTEMD_HEADER + b"\n"),
            "A unidade ananta-hyprland.service existente não é gerenciada pela Ananta.",
        )
        return info, data

    def _has_activation(self) -> bool:
        if not os.path.lexists(self.activation.parent):
            return False
        checked_folder(self.activation.parent)
        if not os.path.lexists(self.activation):
            return False
        info = self.activation.lstat()
        require(stat.S_ISLNK(info.st_mode) and info.st_uid == os.getuid()
                and os.readlink(self.activation) == "../" + SYSTEMD_UNIT_NAME,
                "Já existe outra ativação de ananta-hyprland.service. Ela foi preservada.")
        return True

    def _set_activation(self, enabled: bool) -> None:
        if enabled:
            self.activation.parent.mkdir(mode=0o700, exist_ok=True)
            checked_folder(self.activation.parent)
            self.activation.symlink_to("../" + SYSTEMD_UNIT_NAME)
        else:
            require(self._has_activation(), "A ativação mudou durante a remoção.")
            self.activation.unlink()

    def _write(self, before, content: bytes | None, mode=0o644) -> None:
        def unchanged():
            now = self._check_existing()
            if before is None:
                same = now is None
            else:
                same = (now is not None and os.path.samestat(now[0], before[0])
                        and now[0].st_ctime_ns == before[0].st_ctime_ns and now[1] == before[1])
            require(same, "A unidade systemd mudou durante a gravação.")

        if content is None:
            unchanged()
            self.path.unlink()
        else:
            atomic(self.path, content, mode, unchanged)

    @contextmanager
    def change(self, content: bytes | None, *, activate: bool):
        """Caller owns the startup lock. Undo our files if the compositor edit fails."""
        self._ensure_unit_dir()
        old = self._check_existing()
        linked = self._has_activation()
        old_data = old[1] if old else None
        require(not linked or old is not None, "Ativação sem unidade da Ananta. Confira o vínculo existente.")
        changed_file = content != old_data
        if changed_file:
            self._write(old, content)
        changed_link = False
        try:
            if linked != activate:
                self._set_activation(activate)
                changed_link = True
            yield changed_file or changed_link
        except BaseException:
            if changed_link:
                self._set_activation(linked)
            if changed_file:
                now = self._check_existing()
                require((now[1] if now else None) == content,
                        "A unidade mudou. Confira a configuração de início automático.")
                self._write(now, old_data, stat.S_IMODE(old[0].st_mode) if old else 0o644)
            raise

    def enable(self, source: Path, expected: str, *, hardware: bool = False) -> Path:
        with _storage_lock(self.env) as base:
            release = stage(source, base, expected)
            with self.change(self.render(release, hardware=hardware), activate=True):
                return release

    def disable(self) -> bool:
        with _storage_lock(self.env), self.change(None, activate=False) as changed:
            return changed


def systemd_unit_target(env: dict[str, str]) -> SystemdUnitTarget:
    return SystemdUnitTarget(env)


def _locate_marked_block(
    data: bytes, start: bytes, end: bytes, filename: str
) -> tuple[int, int] | None:
    """Return (start_byte, end_byte) of a marked block, or None if absent."""
    lines = data.splitlines(keepends=True)
    starts: list[int] = []
    ends: list[int] = []
    offset = 0
    offsets: list[tuple[int, int]] = []
    for idx, line in enumerate(lines):
        stripped = line.strip()
        offsets.append((offset, offset + len(line)))
        if stripped == start:
            starts.append(idx)
        elif stripped == end:
            ends.append(idx)
        offset += len(line)
    if not starts and not ends:
        return None
    require(
        len(starts) == 1 and len(ends) == 1 and starts[0] < ends[0],
        f"Marcadores da Ananta em {filename} inválidos ou duplicados. O arquivo foi preservado.",
    )
    return offsets[starts[0]][0], offsets[ends[0]][1]


def locate_hyprland_block(data: bytes) -> tuple[int, int] | None:
    return _locate_marked_block(
        data, HYPRLAND_BLOCK_START, HYPRLAND_BLOCK_END, "hyprland.conf"
    )


def locate_hyprland_lua_block(data: bytes) -> tuple[int, int] | None:
    return _locate_marked_block(
        data, HYPRLAND_LUA_BLOCK_START, HYPRLAND_LUA_BLOCK_END, "hyprland.lua"
    )


def _strip_lua_comments(text: str) -> str:
    """Remove Lua line and long block comments while keeping string literals."""
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch in "\"'":
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                c = text[i]
                out.append(c)
                i += 1
                if c == "\\" and i < n:
                    out.append(text[i])
                    i += 1
                elif c == quote:
                    break
            continue
        if ch == "-" and i + 1 < n and text[i + 1] == "-":
            j = i + 2
            if j < n and text[j] == "[":
                k = j + 1
                level = 0
                while k < n and text[k] == "=":
                    level += 1
                    k += 1
                if k < n and text[k] == "[":
                    closer = "]" + "=" * level + "]"
                    end = text.find(closer, k + 1)
                    if end == -1:
                        segment = text[i:]
                        i = n
                    else:
                        segment = text[i:end + len(closer)]
                        i = end + len(closer)
                    out.append("\n" * segment.count("\n"))
                    continue
            newline = text.find("\n", i)
            if newline == -1:
                i = n
            else:
                i = newline
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _normalize_bind_combo(mods_raw: str, key_raw: str) -> tuple[tuple[str, ...], str] | None:
    key = key_raw.strip().lower()
    if not key:
        return None
    tokens = re.split(r"[\s+_]+", mods_raw.strip())
    mods = []
    for tok in tokens:
        if not tok:
            continue
        upper = tok.upper()
        mods.append(_MOD_ALIASES.get(upper, upper))
    return (tuple(sorted(set(mods))), key)


def _extract_existing_binds(data: bytes) -> set[tuple[tuple[str, ...], str]]:
    """Extract normalized (mods, key) combos from user bind lines outside our block."""
    text = data.decode("utf-8", errors="replace")
    variables: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        var_match = re.match(r"^(\$[A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+)$", line)
        if var_match:
            variables[var_match.group(1)] = var_match.group(2).strip()
    binds: set[tuple[tuple[str, ...], str]] = set()
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        bind_match = re.match(r"^bind[a-z]*\s*=\s*(.+)$", line)
        if not bind_match:
            continue
        parts = bind_match.group(1).split(",")
        if len(parts) < 2:
            continue
        mods_raw = parts[0]
        for var_name, var_val in sorted(variables.items(), key=lambda kv: len(kv[0]), reverse=True):
            if var_name in mods_raw:
                mods_raw = mods_raw.replace(var_name, var_val)
        combo = _normalize_bind_combo(mods_raw, parts[1])
        if combo is not None:
            binds.add(combo)
    return binds


_LUA_ASSIGNMENT = re.compile(
    r"""(?:local\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*"""
    r"""(?:"([^"\\]*(?:\\.[^"\\]*)*)"|'([^'\\]*(?:\\.[^'\\]*)*)')"""
)
_LUA_STRING_LITERAL = re.compile(
    r'''(?:"([^"\\]*(?:\\.[^"\\]*)*)"|'([^'\\]*(?:\\.[^'\\]*)*)')'''
)
_LUA_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _lua_unescape(value: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(value):
        ch = value[i]
        if ch == "\\" and i + 1 < len(value):
            nxt = value[i + 1]
            out.append({"n": "\n", "t": "\t", "r": "\r"}.get(nxt, nxt))
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _split_lua_concat(expr: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    i = 0
    n = len(expr)
    while i < n:
        ch = expr[i]
        if ch in "\"'":
            quote = ch
            buf.append(ch)
            i += 1
            while i < n:
                c = expr[i]
                buf.append(c)
                i += 1
                if c == "\\" and i < n:
                    buf.append(expr[i])
                    i += 1
                elif c == quote:
                    break
            continue
        if ch == "." and i + 1 < n and expr[i + 1] == ".":
            parts.append("".join(buf))
            buf = []
            i += 2
            continue
        buf.append(ch)
        i += 1
    parts.append("".join(buf))
    return parts


def _resolve_lua_part(part: str, variables: dict[str, str]) -> str | None:
    part = part.strip()
    literal = _LUA_STRING_LITERAL.fullmatch(part)
    if literal is not None:
        raw = literal.group(1) if literal.group(1) is not None else literal.group(2)
        return _lua_unescape(raw)
    if _LUA_IDENTIFIER.fullmatch(part):
        return variables.get(part)
    return None


def _lua_call_first_arg(text: str, start: int) -> str | None:
    i = start
    n = len(text)
    depth = 0
    buf: list[str] = []
    while i < n:
        ch = text[i]
        if ch in "\"'":
            quote = ch
            buf.append(ch)
            i += 1
            while i < n:
                c = text[i]
                buf.append(c)
                i += 1
                if c == "\\" and i < n:
                    buf.append(text[i])
                    i += 1
                elif c == quote:
                    break
            continue
        if ch in "({":
            depth += 1
            buf.append(ch)
            i += 1
            continue
        if ch in ")}":
            if depth == 0:
                return "".join(buf).strip() or None
            depth -= 1
            buf.append(ch)
            i += 1
            continue
        if ch == "," and depth == 0:
            return "".join(buf).strip() or None
        buf.append(ch)
        i += 1
    return "".join(buf).strip() or None


def _legacy_lua_shortcuts(data, span):
    # Older installations delegated these keys to Ananta, removing the
    # equivalent template binds. A previous repair may only have left the comment.
    block = data[slice(*span)] if span else b''
    if not (b'anantaManaged("shell_space_"' in block or b'__ananta_bind("shell_space_' in block or
            b'-- ananta:legacy-workspaces' in block or
            '-- Fechar janela, foco com setas e espaços são gerenciados pelo bloco da Ananta'.encode() in data):
        return []
    keys = [('shell_terminal','SUPER','Q','hl.dsp.global("ananta:shell_terminal")'),
            ('shell_files','SUPER','E','hl.dsp.global("ananta:shell_files")'),
            ('close','SUPER','C','hl.dsp.window.close()')]
    for direction in ('left','right','up','down'):
        keys.append(('focus_'+direction,'SUPER',direction,f'hl.dsp.focus({{ direction = "{direction}" }})'))
    for i in range(1,11):
        keys.append((f'shell_space_{i}','SUPER',str(i%10),f'hl.dsp.focus({{ workspace = {i} }})'))
        keys.append((f'shell_send_{i}','SUPER SHIFT',str(i%10),f'hl.dsp.window.move({{ workspace = {i} }})'))
    return keys


def _extract_existing_lua_binds(data: bytes) -> set[tuple[tuple[str, ...], str]]:
    """Extract normalized bind combos from Lua bind calls outside our block."""
    text = _strip_lua_comments(data.decode("utf-8", errors="replace"))
    variables: dict[str, str] = {}
    for match in _LUA_ASSIGNMENT.finditer(text):
        raw = match.group(2) if match.group(2) is not None else match.group(3)
        variables[match.group(1)] = _lua_unescape(raw)
    binds: set[tuple[tuple[str, ...], str]] = set()
    for match in re.finditer(r"\bhl\.bind\s*\(", text):
        arg = _lua_call_first_arg(text, match.end())
        if arg is None:
            continue
        resolved: list[str] = []
        for part in _split_lua_concat(arg):
            value = _resolve_lua_part(part, variables)
            if value is None:
                resolved = []
                break
            resolved.append(value)
        if not resolved:
            continue
        chord = "".join(resolved)
        segments = [seg.strip() for seg in chord.split("+") if seg.strip()]
        if not segments:
            continue
        if len(segments) == 1:
            mods_raw = ""
            key_raw = segments[0]
        else:
            mods_raw = " ".join(segments[:-1])
            key_raw = segments[-1]
        combo = _normalize_bind_combo(mods_raw, key_raw)
        if combo is not None:
            binds.add(combo)
    return binds


def _conf_combo_to_lua(combo: str) -> str:
    mods_part, key_part = combo.split(",", 1)
    mods = mods_part.split()
    return " + ".join([*mods, key_part.strip()])


class HyprlandConfTarget:
    """Marked-block management for $XDG_CONFIG_HOME/hypr/hyprland.conf."""

    def __init__(self, env: dict[str, str]):
        self.env = env
        self.root = _config_root(env)
        self.path = self.root / "hypr" / "hyprland.conf"

    def read(self):
        return _read_owned_regular(
            self.path,
            "Arquivo hyprland.conf ausente.",
            "O arquivo hyprland.conf é indireto ou inseguro.",
        )

    def render_block(
        self,
        release: Path | None = None,
        *,
        hardware: bool = False,
        keybinds: bool = True,
        use_systemd: bool = True,
        existing_binds: set[tuple[tuple[str, ...], str]] | None = None,
        existing_env: set[str] | None = None,
        theme_env: dict[str, str] | None = None,
        trim_leading_newline: bool = False,
        keyboard: str | None = None,
        motion_preset: str | None = None,
    ) -> bytes:
        lines = [HYPRLAND_BLOCK_START.decode("ascii")]
        if trim_leading_newline:
            lines.append(HYPRLAND_NO_TRAIL_MARKER.decode("ascii"))
        detected_env = _detect_theme_env() if theme_env is None else theme_env
        skip_env = existing_env or set()
        for key, value in _clean_theme_env(detected_env).items():
            if key not in skip_env:
                lines.append(f"env = {key},{value}")
        if use_systemd:
            lines.append(f"exec-once = {_SYSTEMD_START_CMD}")
        else:
            require(release is not None, "Versão da Ananta ausente para exec-once direto.")
            launcher = release / "ananta-hyprland"
            cmd = f"{_escape_systemd_exec(launcher)} _session"
            if hardware:
                cmd += " --brilho"
            lines.append(f"exec-once = {cmd}")
        preset = normalize_keyboard_preset(keyboard)
        if preset is not None:
            layout, model, variant = preset
            lines.extend(["input {", f"    kb_layout = {layout}"])
            if model:
                lines.append(f"    kb_model = {model}")
            if variant:
                lines.append(f"    kb_variant = {variant}")
            lines.append("}")
        motion_lines = _motion_config_lines(motion_preset, lua=False)
        if motion_lines:
            lines.extend(motion_lines)
        if keybinds:
            taken = existing_binds or set()
            for key, combos in _LAUNCHER_SUPER_ALIASES:
                if not any(combo in taken for combo in combos):
                    lines.append(f"bindr = SUPER, {key}, global, quickshell:launcherToggle")
            for combo, name in STANDARD_KEYBINDS:
                mods_part, key_part = combo.split(",", 1)
                norm = _normalize_bind_combo(mods_part, key_part)
                if norm is not None and norm in taken:
                    continue
                lines.append(f"bind = {combo}, global, quickshell:{name}")
        lines.append(HYPRLAND_BLOCK_END.decode("ascii"))
        return ("\n".join(lines) + "\n").encode("utf-8")

    def enable(
        self,
        source: Path | None = None,
        expected: str | None = None,
        *,
        hardware: bool = False,
        keybinds: bool = True,
        use_systemd: bool = True,
        keyboard: str | None = None,
        motion_preset: str | None = None,
    ) -> Path | None:
        normalize_keyboard_preset(keyboard)
        _validate_motion_preset(motion_preset)
        with _storage_lock(self.env) as base:
            release = None
            if source is not None or expected is not None:
                require(source is not None and expected is not None, "Origem e versão devem ser informadas juntas.")
                release = stage(source, base, expected)
            return self._enable(base, release, hardware, keybinds, use_systemd,
                                keyboard=keyboard, motion_preset=motion_preset)

    def _enable(self, base, release, hardware, keybinds, use_systemd, keyboard=None,
                motion_preset=None):
        path, info, data = self.read()
        span = locate_hyprland_block(data)
        if span is None:
            trim_leading_newline = bool(data) and not data.endswith(b"\n")
            original = data
        else:
            existing_block = data[span[0]:span[1]]
            trim_leading_newline = (
                HYPRLAND_NO_TRAIL_MARKER in existing_block
                and span[0] > 0
                and data[span[0] - 1:span[0]] == b"\n"
            )
            cut_start = span[0] - 1 if trim_leading_newline else span[0]
            original = data[:cut_start] + data[span[1]:]
        backup = base / ("hyprland-" + hashlib.sha256(original).hexdigest() + ".conf")
        if not os.path.lexists(backup):
            atomic(backup, original, 0o600, lambda: require(not os.path.lexists(backup), "Cópia já existente."))
        require(
            not backup.is_symlink() and backup.is_file() and backup.read_bytes() == original,
            "A cópia de recuperação diverge do original.",
        )
        existing_binds = _extract_existing_binds(original) if keybinds else None
        existing_env = _extract_existing_env_vars(original)
        block = self.render_block(
            release,
            hardware=hardware,
            keybinds=keybinds,
            use_systemd=use_systemd,
            existing_binds=existing_binds,
            existing_env=existing_env,
            trim_leading_newline=trim_leading_newline,
            keyboard=keyboard,
            motion_preset=motion_preset,
        )
        if span is None:
            prefix = data if (not data or data.endswith(b"\n")) else data + b"\n"
            new_data = prefix + block
        else:
            new_data = data[:span[0]] + block + data[span[1]:]
        if new_data != data:
            def unchanged():
                other, now, contents = self.read()
                require(
                    other == path
                    and os.path.samestat(now, info)
                    and now.st_ctime_ns == info.st_ctime_ns
                    and contents == data,
                    "O arquivo hyprland.conf mudou durante a preparação.",
                )
            atomic(path, new_data, stat.S_IMODE(info.st_mode), unchanged)
        return release

    def disable(self) -> bool:
        with _storage_lock(self.env):
            return self._disable()

    def _disable(self) -> bool:
        path, info, data = self.read()
        span = locate_hyprland_block(data)
        if span is None:
            return False
        existing_block = data[span[0]:span[1]]
        cut_start = (
            span[0] - 1
            if HYPRLAND_NO_TRAIL_MARKER in existing_block
            and span[0] > 0
            and data[span[0] - 1:span[0]] == b"\n"
            else span[0]
        )
        new_data = data[:cut_start] + data[span[1]:]
        def unchanged():
            other, now, contents = self.read()
            require(
                other == path
                and os.path.samestat(now, info)
                and now.st_ctime_ns == info.st_ctime_ns
                and contents == data,
                "O arquivo hyprland.conf mudou durante a remoção.",
            )
        atomic(path, new_data, stat.S_IMODE(info.st_mode), unchanged)
        return True


def hyprland_conf_target(env: dict[str, str]) -> HyprlandConfTarget:
    return HyprlandConfTarget(env)


class HyprlandLuaTarget:
    """Marked-block management for $XDG_CONFIG_HOME/hypr/hyprland.lua."""

    def __init__(self, env: dict[str, str]):
        self.env = env
        self.root = _config_root(env)
        self.path = self.root / "hypr" / "hyprland.lua"

    def read(self):
        return _read_owned_regular(
            self.path,
            "Arquivo hyprland.lua ausente.",
            "O arquivo hyprland.lua é indireto ou inseguro.",
        )

    def render_block(
        self,
        release: Path | None = None,
        *,
        hardware: bool = False,
        keybinds: bool = True,
        use_systemd: bool = True,
        existing_binds: set[tuple[tuple[str, ...], str]] | None = None,
        legacy_shortcuts=(),
        existing_env: set[str] | None = None,
        theme_env: dict[str, str] | None = None,
        trim_leading_newline: bool = False,
        keyboard: str | None = None,
        motion_preset: str | None = None,
    ) -> bytes:
        lines = [HYPRLAND_LUA_BLOCK_START.decode("ascii")]
        if trim_leading_newline:
            lines.append(HYPRLAND_LUA_NO_TRAIL_MARKER.decode("ascii"))
        detected_env = _detect_theme_env() if theme_env is None else theme_env
        skip_env = existing_env or set()
        for key, value in _clean_theme_env(detected_env).items():
            if key not in skip_env:
                lines.append(f'hl.env("{key}", "{value}")')
        if use_systemd:
            lines.extend([
                'hl.on("hyprland.start", function()',
                f'    hl.exec_cmd("{_SYSTEMD_START_CMD}")',
                "end)",
            ])
        else:
            require(release is not None, "Versão da Ananta ausente para início direto em hyprland.lua.")
            launcher = _escape_systemd_exec(release / "ananta-hyprland").replace('"', '\\"')
            cmd = f"{launcher} _session"
            if hardware:
                cmd += " --brilho"
            lines.extend([
                'hl.on("hyprland.start", function()',
                f'    hl.exec_cmd("{cmd}")',
                "end)",
            ])
        preset = normalize_keyboard_preset(keyboard)
        if preset is not None:
            layout, model, variant = preset
            parts = [f'kb_layout = "{layout}"']
            if model:
                parts.append(f'kb_model = "{model}"')
            if variant:
                parts.append(f'kb_variant = "{variant}"')
            lines.append("hl.config({ input = { " + ", ".join(parts) + " } })")
        motion_lines = _motion_config_lines(motion_preset, lua=True)
        if motion_lines:
            lines.extend(motion_lines)
        if keybinds:
            taken = existing_binds or set()
            managed_to_emit: list[tuple[str, str, str, bool]] = []
            for name, mods, key, is_release in LUA_MANAGED_KEYBINDS:
                if name == "shell_launcher":
                    for alias, combos in _LAUNCHER_SUPER_ALIASES:
                        if not any(combo in taken for combo in combos):
                            managed_to_emit.append((name, "", alias, is_release))
                    continue
                norm = _normalize_bind_combo(mods, key)
                if norm is not None and norm in taken:
                    continue
                managed_to_emit.append((name, mods, key, is_release))
            globals_to_emit: list[tuple[str, str]] = []
            for combo, name in STANDARD_KEYBINDS:
                if name in _LUA_MANAGED_EQUIVALENTS:
                    continue
                mods_part, key_part = combo.split(",", 1)
                norm = _normalize_bind_combo(mods_part, key_part)
                if norm is not None and norm in taken:
                    continue
                globals_to_emit.append((combo, name))
            if legacy_shortcuts:
                lines.append('-- ananta:legacy-workspaces')
            if managed_to_emit or legacy_shortcuts:
                lines.extend([
                    "__ananta_keybinds_v1 = __ananta_keybinds_v1 or {}",
                    "local function __ananta_bind(name, chord, dispatcher, extra)",
                    '    local options = { description = "Ananta · " .. name }',
                    "    if extra then",
                    "        for k, v in pairs(extra) do options[k] = v end",
                    "    end",
                    "    local handle = hl.bind(chord, dispatcher, options)",
                    "    local previous = __ananta_keybinds_v1[name]",
                    "    if previous then",
                    "        __ananta_keybinds_v1[name] = {",
                    "            remove = function()",
                    "                previous:remove()",
                    "                handle:remove()",
                    "            end,",
                    "        }",
                    "    else",
                    "        __ananta_keybinds_v1[name] = handle",
                    "    end",
                    "end",
                ])
                for name, mods, key, is_release in managed_to_emit:
                    chord = key if not mods else f"{mods} + {key}"
                    if is_release:
                        lines.append(
                            f'__ananta_bind("{name}", "{chord}", hl.dsp.global("ananta:{name}_tap"), {{ release = true }})'
                        )
                    else:
                        lines.append(
                            f'__ananta_bind("{name}", "{chord}", hl.dsp.global("ananta:{name}"))'
                        )
                for name, mods, key, dispatcher in legacy_shortcuts:
                    if _normalize_bind_combo(mods,key) not in taken:
                        chord = _conf_combo_to_lua(f'{mods}, {key}')
                        lines.append(f'__ananta_bind("{name}", "{chord}", {dispatcher})')
            for combo, name in globals_to_emit:
                lines.append(
                    f'hl.bind("{_conf_combo_to_lua(combo)}", hl.dsp.global("quickshell:{name}"))'
                )
        lines.append(HYPRLAND_LUA_BLOCK_END.decode("ascii"))
        return ("\n".join(lines) + "\n").encode("utf-8")

    def enable(
        self,
        source: Path | None = None,
        expected: str | None = None,
        *,
        hardware: bool = False,
        keybinds: bool = True,
        use_systemd: bool = True,
        keyboard: str | None = None,
        motion_preset: str | None = None,
    ) -> Path | None:
        normalize_keyboard_preset(keyboard)
        _validate_motion_preset(motion_preset)
        with _storage_lock(self.env) as base:
            release = None
            if source is not None or expected is not None:
                require(source is not None and expected is not None, "Origem e versão devem ser informadas juntas.")
                release = stage(source, base, expected)
            return self._enable(base, release, hardware, keybinds, use_systemd,
                                keyboard=keyboard, motion_preset=motion_preset)

    def _enable(self, base, release, hardware, keybinds, use_systemd, keyboard=None,
                motion_preset=None):
        path, info, data = self.read()
        span = locate_hyprland_lua_block(data)
        if span is None:
            trim_leading_newline = bool(data) and not data.endswith(b"\n")
            original = data
        else:
            existing_block = data[span[0]:span[1]]
            trim_leading_newline = (
                HYPRLAND_LUA_NO_TRAIL_MARKER in existing_block
                and span[0] > 0
                and data[span[0] - 1:span[0]] == b"\n"
            )
            cut_start = span[0] - 1 if trim_leading_newline else span[0]
            original = data[:cut_start] + data[span[1]:]
        backup = base / ("hyprland-" + hashlib.sha256(original).hexdigest() + ".lua")
        if not os.path.lexists(backup):
            atomic(backup, original, 0o600, lambda: require(not os.path.lexists(backup), "Cópia já existente."))
        require(
            not backup.is_symlink() and backup.is_file() and backup.read_bytes() == original,
            "A cópia de recuperação diverge do original.",
        )
        existing_binds = _extract_existing_lua_binds(original) if keybinds else None
        existing_env = _extract_existing_lua_env_vars(original)
        block = self.render_block(
            release,
            legacy_shortcuts=_legacy_lua_shortcuts(data,span),
            hardware=hardware,
            keybinds=keybinds,
            use_systemd=use_systemd,
            existing_binds=existing_binds,
            existing_env=existing_env,
            trim_leading_newline=trim_leading_newline,
            keyboard=keyboard,
            motion_preset=motion_preset,
        )
        if span is None:
            prefix = data if (not data or data.endswith(b"\n")) else data + b"\n"
            new_data = prefix + block
        else:
            new_data = data[:span[0]] + block + data[span[1]:]
        if new_data != data:
            def unchanged():
                other, now, contents = self.read()
                require(
                    other == path
                    and os.path.samestat(now, info)
                    and now.st_ctime_ns == info.st_ctime_ns
                    and contents == data,
                    "O arquivo hyprland.lua mudou durante a preparação.",
                )
            atomic(path, new_data, stat.S_IMODE(info.st_mode), unchanged)
        return release

    def disable(self) -> bool:
        with _storage_lock(self.env):
            return self._disable()

    def _disable(self) -> bool:
        path, info, data = self.read()
        span = locate_hyprland_lua_block(data)
        if span is None:
            return False
        existing_block = data[span[0]:span[1]]
        cut_start = (
            span[0] - 1
            if HYPRLAND_LUA_NO_TRAIL_MARKER in existing_block
            and span[0] > 0
            and data[span[0] - 1:span[0]] == b"\n"
            else span[0]
        )
        new_data = data[:cut_start] + data[span[1]:]
        def unchanged():
            other, now, contents = self.read()
            require(
                other == path
                and os.path.samestat(now, info)
                and now.st_ctime_ns == info.st_ctime_ns
                and contents == data,
                "O arquivo hyprland.lua mudou durante a remoção.",
            )
        atomic(path, new_data, stat.S_IMODE(info.st_mode), unchanged)
        return True


def hyprland_lua_target(env: dict[str, str]) -> HyprlandLuaTarget:
    return HyprlandLuaTarget(env)


def _parse_verified_unit(env, unit, before):
    error = "A configuração de início automático mudou. Confira a sessão."
    releases = Path(env["HOME"]) / ".local/share/ananta/hyprland/releases"
    match = re.search(rb"/releases/([a-f0-9]{64})/ananta-hyprland\" _session( --brilho)?\n", before[1])
    require(match, error)
    pin = match[1].decode()
    hardware = bool(match[2])
    require(before[1] == unit.render(releases / pin, hardware=hardware), error)
    return pin, hardware


def login_pin(env, *, replace=None) -> str:
    """Inspect an existing pin. A writer must already hold the storage lock.

    Never enable a disabled target, migrate startup modes or regenerate binds.
    Only an exact managed entry can be moved to a verified installed release.
    """
    error = "A configuração de início automático mudou. Confira a sessão."
    home = Path(env["HOME"])
    root = Path(env.get("XDG_CONFIG_HOME") or home / ".config")
    if not root.exists():
        require(replace is None, error)
        return ""
    unit = systemd_unit_target(env)
    conf = hyprland_conf_target(env)
    lua = hyprland_lua_target(env)
    block = False
    lua_block = False
    if os.path.lexists(lua.path):
        data = lua.read()[2]
        bounds = locate_hyprland_lua_block(data)
        if bounds:
            lua_block = True
            require(b"systemctl --user start " + SYSTEMD_UNIT_NAME.encode() in data[slice(*bounds)], error)
    if os.path.lexists(conf.path):
        data = conf.read()[2]
        bounds = locate_hyprland_block(data)
        if bounds:
            block = True
            require(b"systemctl --user start " + SYSTEMD_UNIT_NAME.encode() in data[slice(*bounds)], error)
    require(not (lua_block and block), error)
    block = block or lua_block
    before = unit._check_existing()
    linked = unit._has_activation()
    legacy = legacy_managed(env)
    if legacy:
        require(not (block or linked or before), error)
        current = startup(env)
        line = locate(current[2])
        match = MANAGED.fullmatch(line)
        require(match, error)
        pin = match[1].decode()
    elif not (block or linked):
        pin = ""
    else:
        require(before, error)
        releases = home / ".local/share/ananta/hyprland/releases"
        pin, hardware = _parse_verified_unit(env, unit, before)
    if replace is not None:
        expected, new = replace
        require(pin and pin == expected and re.fullmatch("[a-f0-9]{64}", new), error)
        if legacy:
            replace_line(env, current, line, line.replace(pin.encode(), new.encode(), 1))
        elif pin != new:
            unit._write(before, unit.render(releases / new, hardware=hardware), stat.S_IMODE(before[0].st_mode))
        return new
    return pin


def standalone_autostart_status(env: dict[str, str], expected: str) -> str:
    """Read-only: report outdated standalone autostart state without writing."""
    raw_home = env.get("HOME")
    if not raw_home:
        return ""
    home = Path(raw_home)
    if not home.is_dir():
        return ""
    root = Path(env.get("XDG_CONFIG_HOME") or home / ".config")
    if not root.exists():
        return ""
    try:
        if legacy_managed(env):
            return ""
        unit = systemd_unit_target(env)
        before = unit._check_existing()
        lua = hyprland_lua_target(env)
        conf = hyprland_conf_target(env)
        lua_data = lua.read()[2] if os.path.lexists(lua.path) else None
        conf_data = conf.read()[2] if os.path.lexists(conf.path) else None
        lua_span = locate_hyprland_lua_block(lua_data) if lua_data is not None else None
        conf_span = locate_hyprland_block(conf_data) if conf_data is not None else None
        if before is None:
            if lua_span is not None or conf_span is not None:
                return "unknown"
            return ""
        releases = home / ".local/share/ananta/hyprland/releases"
        match = re.search(rb"/releases/([a-f0-9]{64})/ananta-hyprland\" _session( --brilho)?\n", before[1])
        if not match:
            return "unknown"
        old_pin = match[1].decode()
        hardware = bool(match[2])
        if before[1] != unit.render(releases / old_pin, hardware=hardware):
            return "unknown"
        if lua_span is not None and conf_span is not None:
            return "unknown"
        theme_required = "QT_QPA_PLATFORMTHEME" in _detect_theme_env()
        if lua_span is not None:
            lua_block = lua_data[lua_span[0]:lua_span[1]]
            if (
                b"dbus-update-activation-environment" not in lua_block
                or b"PAM_KWALLET5_LOGIN" not in lua_block
            ):
                return "lua"
            if theme_required:
                outside_lua = lua_data[:lua_span[0]] + lua_data[lua_span[1]:]
                block_env = _extract_existing_lua_env_vars(lua_block)
                user_env = _extract_existing_lua_env_vars(outside_lua)
                if ("QT_QPA_PLATFORMTHEME" not in block_env
                        and "QT_QPA_PLATFORMTHEME" not in user_env):
                    return "lua"
        if lua_data is not None and lua_span is None and conf_span is None and unit._has_activation():
            return "lua"
        if conf_span is not None:
            existing_block = conf_data[conf_span[0]:conf_span[1]]
            if (
                b"dbus-update-activation-environment" not in existing_block
                or b"PAM_KWALLET5_LOGIN" not in existing_block
            ):
                return "conf"
            trim_leading_newline = (
                HYPRLAND_NO_TRAIL_MARKER in existing_block
                and conf_span[0] > 0
                and conf_data[conf_span[0] - 1:conf_span[0]] == b"\n"
            )
            cut_start = conf_span[0] - 1 if trim_leading_newline else conf_span[0]
            original = conf_data[:cut_start] + conf_data[conf_span[1]:]
            if theme_required:
                block_env = _extract_existing_env_vars(existing_block)
                user_env = _extract_existing_env_vars(original)
                if ("QT_QPA_PLATFORMTHEME" not in block_env
                        and "QT_QPA_PLATFORMTHEME" not in user_env):
                    return "conf"
            existing = _extract_existing_binds(original)
            block_binds = _extract_existing_binds(existing_block)
            if any(
                not any(combo in existing for combo in combos)
                and not any(combo in block_binds for combo in combos)
                for _, combos in _LAUNCHER_SUPER_ALIASES
            ):
                return "conf"
        if old_pin != expected:
            return "pin"
        return ""
    except (Conflict, OSError, ValueError):
        return "unknown"


def _apply_standalone_locked(
    env, base, source: Path, expected: str, hardware: bool,
    keyboard: str | None = None,
) -> str:
    normalize_keyboard_preset(keyboard)
    unit = systemd_unit_target(env)
    conf = hyprland_conf_target(env)
    lua = hyprland_lua_target(env)
    require(not legacy_managed(env),
            "Há um início automático legado da Ananta em execs.lua. Use ananta-hyprland disable antes de fixar o modo independente.")
    lua_data = lua.read()[2] if os.path.lexists(lua.path) else None
    conf_data = conf.read()[2] if os.path.lexists(conf.path) else None
    lua_span = locate_hyprland_lua_block(lua_data) if lua_data is not None else None
    conf_span = locate_hyprland_block(conf_data) if conf_data is not None else None
    require(
        not (lua_span is not None and conf_span is not None),
        "Há blocos da Ananta em hyprland.lua e hyprland.conf. Remova um deles antes de continuar.",
    )
    if conf_span is not None:
        target = conf
    elif lua_data is not None:
        target = lua
    elif conf_data is not None:
        target = conf
    else:
        target = None
    release = stage(source, base, expected)
    with unit.change(unit.render(release, hardware=hardware), activate=target is None):
        if target is conf:
            conf._enable(base, release, hardware, keybinds=True, use_systemd=True, keyboard=keyboard)
        elif target is lua:
            lua._enable(base, release, hardware, keybinds=True, use_systemd=True, keyboard=keyboard)
    if target is lua:
        return "hyprland.lua"
    if target is conf:
        return "hyprland.conf"
    return ""


def _configure_standalone_locked(
    env, base, source: Path, expected: str, *,
    template_dirs=HYPRLAND_TEMPLATE_DIRS, trusted_uid=0,
    keyboard: str | None = None, hardware: bool | None = None,
) -> str:
    normalize_keyboard_preset(keyboard)
    require(
        not legacy_managed(env),
        "Há um início automático legado da Ananta em execs.lua. Use ananta-hyprland disable antes de fixar o modo independente.",
    )
    unit = systemd_unit_target(env)
    before = unit._check_existing()
    if before is not None:
        _old_pin, previous_hardware = _parse_verified_unit(env, unit, before)
        if hardware is None:
            hardware = previous_hardware
    seed_hyprland_config(env, template_dirs=template_dirs, trusted_uid=trusted_uid)
    target_name = _apply_standalone_locked(
        env, base, source, expected, hardware=bool(hardware), keyboard=keyboard
    )
    return target_name or "systemd"


def enable_standalone(env, source: Path, expected: str, hardware=False, keyboard=None) -> str:
    """Prefer the existing marked block, then Lua/conf, else systemd."""
    normalize_keyboard_preset(keyboard)
    with _storage_lock(env) as base:
        return _apply_standalone_locked(
            env, base, source, expected, hardware, keyboard=keyboard
        )


def _repair_standalone_locked(env, base, source: Path, expected: str) -> str:
    require(
        not legacy_managed(env),
        "Há um início automático legado da Ananta em execs.lua. Use ananta-hyprland disable antes de reparar o modo independente.",
    )
    home = Path(env["HOME"])
    root = Path(env.get("XDG_CONFIG_HOME") or home / ".config")
    if not root.exists():
        return ""
    unit = systemd_unit_target(env)
    before = unit._check_existing()
    lua = hyprland_lua_target(env)
    conf = hyprland_conf_target(env)
    lua_data = lua.read()[2] if os.path.lexists(lua.path) else None
    conf_data = conf.read()[2] if os.path.lexists(conf.path) else None
    lua_span = locate_hyprland_lua_block(lua_data) if lua_data is not None else None
    conf_span = locate_hyprland_block(conf_data) if conf_data is not None else None
    require(
        not (lua_span is not None and conf_span is not None),
        "Há blocos da Ananta em hyprland.lua e hyprland.conf. Remova um deles antes de continuar.",
    )
    if before is None and lua_span is None and conf_span is None:
        return ""
    require(before is not None, "A configuração de início automático mudou. Confira a sessão.")
    _old_pin, hardware = _parse_verified_unit(env, unit, before)
    target_name = _apply_standalone_locked(env, base, source, expected, hardware=hardware)
    return target_name or "systemd"


def repair_standalone(env, source: Path, expected: str) -> str:
    with _storage_lock(env) as base:
        return _repair_standalone_locked(env, base, source, expected)


def disable_standalone(env) -> bool:
    unit = systemd_unit_target(env)
    conf = hyprland_conf_target(env)
    lua = hyprland_lua_target(env)
    with _storage_lock(env):
        lua_data = lua.read()[2] if os.path.lexists(lua.path) else None
        conf_data = conf.read()[2] if os.path.lexists(conf.path) else None
        lua_span = locate_hyprland_lua_block(lua_data) if lua_data is not None else None
        conf_span = locate_hyprland_block(conf_data) if conf_data is not None else None
        with unit.change(None, activate=False) as changed:
            removed_lua = lua._disable() if lua_span is not None else False
            removed_conf = conf._disable() if conf_span is not None else False
            return removed_lua or removed_conf or changed


KEYBOARD_PRESETS: dict[str, tuple[str, str, str]] = {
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


def normalize_keyboard_preset(value: str | None) -> tuple[str, str, str] | None:
    if value is None or value == "":
        return None
    key = str(value).strip().lower()
    if key not in KEYBOARD_PRESETS:
        raise Conflict("Layout de teclado desconhecido.")
    return KEYBOARD_PRESETS[key]


def _load_hypr_motion():
    import importlib.util
    path = Path(__file__).resolve().parent / "adapters" / "hyprland" / "hypr_motion.py"
    spec = importlib.util.spec_from_file_location("ananta_hypr_motion", path)
    require(spec is not None and spec.loader is not None,
            "Perfil de movimento da Ananta indisponível.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _validate_motion_preset(motion_preset):
    if motion_preset is None or motion_preset == "custom":
        return None
    require(isinstance(motion_preset, str), "Perfil de movimento da Ananta inválido.")
    try:
        module = _load_hypr_motion()
    except (OSError, ImportError, AttributeError, ValueError) as err:
        raise Conflict("Perfil de movimento da Ananta indisponível.") from err
    require(module.valid_preset(motion_preset), "Perfil de movimento da Ananta inválido.")
    return module


def _motion_config_lines(motion_preset, *, lua):
    module = _validate_motion_preset(motion_preset)
    if module is None:
        return []
    try:
        if lua:
            return module.render_lua_lines(motion_preset, include_enable=True)
        return module.render_conf_lines(motion_preset)
    except ValueError as err:
        raise Conflict("Perfil de movimento da Ananta inválido.") from err


def _strip_managed_block(data: bytes, span: tuple[int, int] | None, trim_marker: bytes) -> bytes:
    if span is None:
        return data
    existing_block = data[span[0]:span[1]]
    cut_start = (
        span[0] - 1
        if trim_marker in existing_block
        and span[0] > 0
        and data[span[0] - 1:span[0]] == b"\n"
        else span[0]
    )
    return data[:cut_start] + data[span[1]:]


def _conf_shortcut_counts(data: bytes) -> tuple[int, int]:
    span = locate_hyprland_block(data)
    original = _strip_managed_block(data, span, HYPRLAND_NO_TRAIL_MARKER)
    taken = _extract_existing_binds(original)
    preserved = 0
    managed = 0
    launcher_preserved, launcher_managed = _launcher_alias_counts(taken)
    preserved += launcher_preserved
    managed += launcher_managed
    for combo, _name in STANDARD_KEYBINDS:
        mods_part, key_part = combo.split(",", 1)
        norm = _normalize_bind_combo(mods_part, key_part)
        if norm is not None and norm in taken:
            preserved += 1
        else:
            managed += 1
    return preserved, managed


def _lua_shortcut_counts(data: bytes) -> tuple[int, int]:
    span = locate_hyprland_lua_block(data)
    original = _strip_managed_block(data, span, HYPRLAND_LUA_NO_TRAIL_MARKER)
    taken = _extract_existing_lua_binds(original)
    preserved = 0
    managed = 0
    for _, mods, key, _ in _legacy_lua_shortcuts(data,span):
        if _normalize_bind_combo(mods,key) in taken:
            preserved += 1
        else:
            managed += 1
    for name, mods, key, _is_release in LUA_MANAGED_KEYBINDS:
        if name == "shell_launcher":
            launcher_preserved, launcher_managed = _launcher_alias_counts(taken)
            preserved += launcher_preserved
            managed += launcher_managed
            continue
        else:
            norm = _normalize_bind_combo(mods, key)
            collision = norm is not None and norm in taken
        if collision:
            preserved += 1
        else:
            managed += 1
    for combo, name in STANDARD_KEYBINDS:
        if name in _LUA_MANAGED_EQUIVALENTS:
            continue
        mods_part, key_part = combo.split(",", 1)
        norm = _normalize_bind_combo(mods_part, key_part)
        if norm is not None and norm in taken:
            preserved += 1
        else:
            managed += 1
    return preserved, managed


def inspect_compositor_target(
    env,
    *,
    template_dirs=HYPRLAND_TEMPLATE_DIRS,
    trusted_uid=0,
) -> dict:
    """Read-only summary of the Hyprland startup target; never writes files."""
    fallback = {
        "compositor": "hyprland",
        "mode": "systemd",
        "path": "",
        "has_block": False,
        "backup_supported": False,
        "preserved_shortcuts": 0,
        "managed_shortcuts": len(STANDARD_KEYBINDS) + 2,
    }
    try:
        raw_home = env.get("HOME") if hasattr(env, "get") else None
        if not raw_home:
            return fallback
        home = Path(raw_home)
        if not home.is_dir():
            return fallback
        root = Path(env.get("XDG_CONFIG_HOME") or home / ".config")
        if has_end4_startup(env):
            return {
                **fallback,
                "mode": "end4",
                "path": str(root / "hypr/hyprland/execs.lua"),
                "has_block": False,
                "backup_supported": True,
            }
        lua_path = root / "hypr/hyprland.lua"
        conf_path = root / "hypr/hyprland.conf"
        lua_data = None
        conf_data = None
        if os.path.lexists(lua_path):
            lua_data = _read_owned_regular(
                lua_path,
                "Arquivo hyprland.lua ausente.",
                "O arquivo hyprland.lua é indireto ou inseguro.",
            )[2]
        if os.path.lexists(conf_path):
            conf_data = _read_owned_regular(
                conf_path,
                "Arquivo hyprland.conf ausente.",
                "O arquivo hyprland.conf é indireto ou inseguro.",
            )[2]
        lua_span = locate_hyprland_lua_block(lua_data) if lua_data is not None else None
        conf_span = locate_hyprland_block(conf_data) if conf_data is not None else None
        require(
            not (lua_span is not None and conf_span is not None),
            "Há blocos da Ananta em hyprland.lua e hyprland.conf. Remova um deles antes de continuar.",
        )
        if conf_span is not None or (conf_data is not None and lua_data is None):
            preserved, managed = _conf_shortcut_counts(conf_data)
            return {
                **fallback,
                "mode": "hyprland.conf",
                "path": str(conf_path),
                "has_block": conf_span is not None,
                "backup_supported": True,
                "preserved_shortcuts": preserved,
                "managed_shortcuts": managed,
            }
        if lua_data is not None:
            preserved, managed = _lua_shortcut_counts(lua_data)
            return {
                **fallback,
                "mode": "hyprland.lua",
                "path": str(lua_path),
                "has_block": lua_span is not None,
                "backup_supported": True,
                "preserved_shortcuts": preserved,
                "managed_shortcuts": managed,
            }
        for filename, mode in (
            ("hyprland.lua", "seed:hyprland.lua"),
            ("hyprland.conf", "seed:hyprland.conf"),
        ):
            for folder in template_dirs:
                data = _trusted_template_data(Path(folder) / filename, trusted_uid)
                if data is None:
                    continue
                if filename == "hyprland.conf":
                    data = re.sub(rb"(?m)^(\s*autogenerated\s*=\s*1\b)", rb"# \1", data)
                if filename == "hyprland.lua":
                    preserved, managed = _lua_shortcut_counts(data)
                else:
                    preserved, managed = _conf_shortcut_counts(data)
                return {
                    **fallback,
                    "mode": mode,
                    "path": str(root / "hypr" / filename),
                    "has_block": False,
                    "backup_supported": True,
                    "preserved_shortcuts": preserved,
                    "managed_shortcuts": managed,
                }
        return fallback
    except (Conflict, OSError, ValueError):
        return fallback
