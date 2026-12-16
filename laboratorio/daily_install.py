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


def _standalone_present(env):
    home=Path(env["HOME"])
    checked_folder(home)
    root=Path(env.get("XDG_CONFIG_HOME") or home/".config")
    unit_dir=root/"systemd"/"user"
    if (os.path.lexists(unit_dir/SYSTEMD_UNIT_NAME)
            or os.path.lexists(unit_dir/"graphical-session.target.wants"/SYSTEMD_UNIT_NAME)):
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
            "",
            "[Service]",
            "Type=simple",
            f"ExecStart={exec_start}",
            "KillMode=process",
            "Restart=on-failure",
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


def locate_hyprland_block(data: bytes) -> tuple[int, int] | None:
    """Return (start_byte, end_byte) of the managed block, or None if absent."""
    lines = data.splitlines(keepends=True)
    starts: list[int] = []
    ends: list[int] = []
    offset = 0
    offsets: list[tuple[int, int]] = []
    for idx, line in enumerate(lines):
        stripped = line.strip()
        offsets.append((offset, offset + len(line)))
        if stripped == HYPRLAND_BLOCK_START:
            starts.append(idx)
        elif stripped == HYPRLAND_BLOCK_END:
            ends.append(idx)
        offset += len(line)
    if not starts and not ends:
        return None
    require(
        len(starts) == 1 and len(ends) == 1 and starts[0] < ends[0],
        "Marcadores da Ananta em hyprland.conf inválidos ou duplicados. O arquivo foi preservado.",
    )
    return offsets[starts[0]][0], offsets[ends[0]][1]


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
        trim_leading_newline: bool = False,
    ) -> bytes:
        lines = [HYPRLAND_BLOCK_START.decode("ascii")]
        if trim_leading_newline:
            lines.append(HYPRLAND_NO_TRAIL_MARKER.decode("ascii"))
        if use_systemd:
            lines.append(
                "exec-once = systemctl --user import-environment "
                "WAYLAND_DISPLAY HYPRLAND_INSTANCE_SIGNATURE XDG_CURRENT_DESKTOP XDG_SESSION_TYPE "
                "XDG_CONFIG_HOME XDG_STATE_HOME XDG_DATA_HOME XDG_CACHE_HOME "
                "QT_QPA_PLATFORMTHEME KDE_SESSION_VERSION "
                f"&& systemctl --user daemon-reload && systemctl --user start {SYSTEMD_UNIT_NAME}"
            )
        else:
            require(release is not None, "Versão da Ananta ausente para exec-once direto.")
            launcher = release / "ananta-hyprland"
            cmd = f"{_escape_systemd_exec(launcher)} _session"
            if hardware:
                cmd += " --brilho"
            lines.append(f"exec-once = {cmd}")
        if keybinds:
            taken = existing_binds or set()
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
    ) -> Path | None:
        with _storage_lock(self.env) as base:
            release = None
            if source is not None or expected is not None:
                require(source is not None and expected is not None, "Origem e versão devem ser informadas juntas.")
                release = stage(source, base, expected)
            return self._enable(base, release, hardware, keybinds, use_systemd)

    def _enable(self, base, release, hardware, keybinds, use_systemd):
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
        block = self.render_block(
            release,
            hardware=hardware,
            keybinds=keybinds,
            use_systemd=use_systemd,
            existing_binds=existing_binds,
            trim_leading_newline=trim_leading_newline,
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
    block = False
    if os.path.lexists(conf.path):
        data = conf.read()[2]
        bounds = locate_hyprland_block(data)
        if bounds:
            block = True
            require(b"systemctl --user start " + SYSTEMD_UNIT_NAME.encode() in data[slice(*bounds)], error)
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
        match = re.search(rb"/releases/([a-f0-9]{64})/ananta-hyprland\" _session( --brilho)?\n", before[1])
        require(match, error)
        pin = match[1].decode()
        hardware = bool(match[2])
        require(before[1] == unit.render(releases / pin, hardware=hardware), error)
    if replace is not None:
        expected, new = replace
        require(pin and pin == expected and re.fullmatch("[a-f0-9]{64}", new), error)
        if legacy:
            replace_line(env, current, line, line.replace(pin.encode(), new.encode(), 1))
        elif pin != new:
            unit._write(before, unit.render(releases / new, hardware=hardware), stat.S_IMODE(before[0].st_mode))
        return new
    return pin


def enable_standalone(env, source: Path, expected: str, hardware=False) -> bool:
    """Use exec-once when possible. Otherwise hook the systemd graphical session."""
    unit = systemd_unit_target(env)
    conf = hyprland_conf_target(env)
    with _storage_lock(env) as base:
        require(not legacy_managed(env),
                "Há um início automático legado da Ananta em execs.lua. Use ananta-hyprland disable antes de fixar o modo independente.")
        use_conf = os.path.lexists(conf.path)
        if use_conf:
            locate_hyprland_block(conf.read()[2])
        release = stage(source, base, expected)
        with unit.change(unit.render(release, hardware=hardware), activate=not use_conf):
            if use_conf:
                conf._enable(base, release, hardware, keybinds=True, use_systemd=True)
        return use_conf


def disable_standalone(env) -> bool:
    unit = systemd_unit_target(env)
    conf = hyprland_conf_target(env)
    with _storage_lock(env):
        use_conf = os.path.lexists(conf.path)
        if use_conf:
            locate_hyprland_block(conf.read()[2])
        with unit.change(None, activate=False) as changed:
            removed = conf._disable() if use_conf else False
            return removed or changed
