"""Per-user commands for the Hyprland launcher. Never change a running session."""
from __future__ import annotations

from contextlib import contextmanager, ExitStack
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "laboratorio"))
import ananta_state
import daily_install as deploy
import kde_theme_sync
import session_services
import installer_i18n as i18n
import recovery
from installer_i18n import tr
from daily_install import Conflict, require

COMMANDS = {"instalar", "atualizar", "reverter", "remover", "versao", "reparar"}
RECOVERY_COMMANDS = {"recuperar", "recover", "modo-seguro", "safe-mode"}
PORTABLE = ("niri", "mangowc", "labwc")
SHORTCUTS = (
    ("hyprland", "Ananta Shell", "Open Ananta in Hyprland", "Iniciar a Ananta no Hyprland", "servir"),
    ("personalizar", "Ananta Settings", "Customize the desktop", "Personalizar a área de trabalho", "personalizar"),
)


def _managed_system_installation():
    return (
        not (ROOT / "ananta-hyprland").exists()
        and (ROOT / "bin/jay").is_file()
        and (ROOT / "SHA256SUMS").is_file()
    )


def _directory(path: Path) -> None:
    require(path.is_absolute() and path.resolve() == path, "A pasta de instalação precisa ser direta.")
    if not path.exists():
        path.mkdir(mode=0o700, parents=True)
    deploy.checked_folder(path)


def _read(path: Path) -> bytes | str | None:
    if not os.path.lexists(path):
        return None
    if path.is_symlink():
        require(path.lstat().st_uid == os.getuid(), tr("Vínculo de outra conta em {path}.").format(path=path))
        return os.readlink(path)
    return deploy._read_owned_regular(path, "Arquivo ausente.", tr("Arquivo indireto ou inseguro em {path}.").format(path=path))[2]


def _write(path: Path, before, after) -> None:
    def check():
        require(_read(path) == before, tr("O arquivo mudou durante a instalação. Confira {path}.").format(path=path))

    if after is None:
        check()
        path.unlink()
    elif isinstance(after, str):
        with tempfile.TemporaryDirectory(dir=path.parent, prefix=".ananta-") as tmp:
            link = Path(tmp) / "link"
            link.symlink_to(after)
            check()
            link.replace(path)
    else:
        deploy.atomic(path, after, 0o644, check)


def _apply(changes):
    for path, before, _ in changes:
        require(_read(path) == before, tr("Conteúdo inesperado em {path}. O arquivo foi preservado.").format(path=path))
    for path, before, after in changes:
        if before != after:
            _write(path, before, after)


def _entry_points(home, apps, release, portable=()):
    launcher = home / ".local/bin/ananta-hyprland"
    icon = release / "laboratorio/icons/ananta.png"
    require(not any(c in str(launcher) for c in '\r\n\t"\\`$%') and "=" not in str(launcher),
            "O caminho do diretório pessoal não é compatível com atalhos de desktop.")
    entries = {launcher: os.path.relpath(release / launcher.name, launcher.parent)}
    # The aliases follow the same atomic release switch, including GUI updates.
    for name in portable:
        entries[launcher.with_name("ananta-" + name)] = launcher.name
    for suffix, name, comment, label, command in SHORTCUTS:
        if portable:
            command = 'desktop-' + command
            if suffix == 'hyprland':
                comment, label = 'Start Ananta', 'Iniciar a Ananta'
        title = {"personalizar": "Personalizar a Ananta"}.get(suffix, name)
        lines = ["[Desktop Entry]", "Type=Application", "Name=" + name, "Name[pt_BR]=" + title,
                 "Comment=" + comment, "Comment[pt_BR]=" + label, f'Exec="{launcher}" {command}',
                 f"Icon={icon}", "Terminal=false", "Categories=Settings;DesktopSettings;"]
        entries[apps / f"ananta-{suffix}.desktop"] = ("\n".join(lines) + "\n").encode()
    return entries


def _portable_targets(raw):
    targets = json.loads(raw).get("compositores", []) if raw else []
    require(isinstance(targets, list) and all(name in PORTABLE for name in targets),
            "Registro de compositores inválido.")
    return targets


def _read_state(raw, apps):
    if raw is None:
        return [], set()
    error = "O registro da instalação não confere. Nenhum arquivo foi removido."
    require(isinstance(raw, bytes), error)
    state = json.loads(raw)
    require(isinstance(state, dict) and state.get("atalhos") == str(apps),
            "Use o mesmo XDG_DATA_HOME da instalação original.")
    versions, owned = state.get("versoes"), state.get("criadas")
    require(isinstance(versions, list) and versions and isinstance(owned, list)
            and all(isinstance(v, str) and re.fullmatch("[0-9a-f]{64}", v) for v in versions + owned)
            and len(set(versions)) == len(versions) and set(owned) <= set(versions), error)
    return versions, set(owned)


def _active_daily_socket(path: Path) -> bool:
    """Return True if a control socket belongs to a live supervisor; clean up dead ones."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    except OSError:
        return True
    if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid():
        return True
    lock_path = path.with_suffix(".lock")
    lock_fd = None
    try:
        try:
            lock_info = lock_path.lstat()
        except FileNotFoundError:
            lock_info = None
        if lock_info is not None:
            if not stat.S_ISREG(lock_info.st_mode) or lock_info.st_uid != os.getuid():
                return True
            lock_fd = os.open(lock_path, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as probe:
            probe.settimeout(1.0)
            try:
                probe.connect(str(path))
                return True
            except ConnectionRefusedError:
                pass
            except FileNotFoundError:
                return False
            except OSError:
                return True
        try:
            if os.path.samestat(path.lstat(), info):
                path.unlink()
        except FileNotFoundError:
            pass
        if lock_fd is not None:
            try:
                if os.path.samestat(lock_path.lstat(), os.fstat(lock_fd)):
                    lock_path.unlink()
            except OSError:
                pass
        return False
    except OSError:
        return True
    finally:
        if lock_fd is not None:
            os.close(lock_fd)


def _check_removal(env):
    root = Path(env.get("XDG_CONFIG_HOME") or Path(env["HOME"]) / ".config")
    paths = (("systemd/user/" + deploy.SYSTEMD_UNIT_NAME, deploy.SYSTEMD_HEADER),
             ("hypr/hyprland.lua", deploy.HYPRLAND_LUA_BLOCK_START),
             ("hypr/hyprland.conf", deploy.HYPRLAND_BLOCK_START),
             ("hypr/hyprland/execs.lua", deploy.LOCATION))
    for relative, marker in paths:
        path = root / relative
        if os.path.lexists(path):
            value = _read(path)
            require(isinstance(value, bytes) and marker not in value,
                    "Remova primeiro o início automático com ananta-hyprland disable.")
    runtime = env.get("XDG_RUNTIME_DIR")
    if runtime:
        runtime_dir = Path(runtime)
        if runtime_dir.is_dir():
            for sock in runtime_dir.glob("ananta-daily-*.sock"):
                require(not _active_daily_socket(sock),
                        "Encerre a Ananta com ananta-hyprland stop antes de remover.")


def has_installation(env) -> bool:
    home = Path(env.get("HOME") or Path.home())
    state = home / ".local/share/ananta/hyprland/instalacao.json"
    return os.path.lexists(state)


def _removable(folder: Path):
    """Limit deletion to exact releases we created, including the file list."""
    deploy.checked_folder(folder)
    require(deploy.version(folder) == folder.name, tr("A cópia em {folder} mudou e foi preservada.").format(folder=folder))
    files = {src for _, src in deploy.payload(folder)}
    expected = files | {p for f in files for p in f.parents if p.is_relative_to(folder)}
    require(set(folder.rglob("*")) == expected - {folder},
            tr("Há arquivos adicionais em {folder}. A pasta foi preservada.").format(folder=folder))


@contextmanager
def _unused(folders):
    with ExitStack() as stack:
        for folder in folders:
            _removable(folder)
            fd = os.open(folder, os.O_DIRECTORY | os.O_NOFOLLOW)
            stack.callback(os.close, fd)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise Conflict("Feche o editor da Ananta antes de remover.") from None
        yield


def _entries(raw, home, apps, base):
    versions, _ = _read_state(raw, apps)
    return _entry_points(home, apps, base / "releases" / versions[-1], _portable_targets(raw)) if versions else {}


def _recover(home, apps, base):
    """The state file is replaced last. Its value decides which side won."""
    journal = base / "pendente.json"
    raw = _read(journal)
    if raw is None:
        return
    require(isinstance(raw, bytes), "Registro de atualização inválido.")
    values = json.loads(raw)
    require(isinstance(values, list) and len(values) == 2 and
            all(v is None or isinstance(v, str) for v in values), "Registro de atualização inválido.")
    states = [s.encode() if s is not None else None for s in values]
    current = _read(base / "instalacao.json")
    require(current in states, "O registro mudou após a interrupção. Os arquivos foram preservados.")
    other = states[1] if current == states[0] else states[0]
    wanted = _entries(current, home, apps, base)
    interrupted = _entries(other, home, apps, base)
    edits = []
    for path in wanted.keys() | interrupted.keys():
        found = _read(path)
        require(found in (wanted.get(path), interrupted.get(path)),
                tr("Uma alteração externa em {path} impede a recuperação.").format(path=path))
        edits.append((path, found, wanted.get(path)))
    _apply(edits)
    # A release can only be discarded if the operation itself created it, or
    # if removal committed. Refuse unknown files even after an interrupted run.
    discard = _read_state(other, apps)[1] - _read_state(current, apps)[1]
    folders = [base / "releases" / v for v in sorted(discard) if os.path.lexists(base / "releases" / v)]
    with _unused(folders):
        for folder in folders:
            shutil.rmtree(folder)
    releases = base / "releases"
    if releases.is_dir():
        deploy._clean_stale_stages(releases)
    _write(journal, raw, None)


def _commit(home, apps, base, old, new, stage_step=None):
    before = _entries(old, home, apps, base)
    after = _entries(new, home, apps, base)
    changes = [(p, before.get(p), after.get(p)) for p in (after or before)]
    if old == new:
        if stage_step is not None:
            stage_step()
        _apply(changes)
        return
    journal = base / "pendente.json"
    raw = json.dumps([v.decode() if v is not None else None for v in (old, new)]).encode()
    _write(journal, None, raw)
    try:
        if stage_step is not None:
            stage_step()
        _apply([*changes, (base / "instalacao.json", old, new)])
    except BaseException:
        _recover(home, apps, base)
        raise
    if new is not None:
        _write(journal, raw, None)


def state_key(raw):
    """Bind an interactive confirmation to the complete installation record."""
    require(raw is None or isinstance(raw, bytes), "Registro de instalação inválido.")
    return hashlib.sha256(raw or b"").hexdigest()


def installation(env):
    """Read-only snapshot. In particular, opening Settings creates no directories."""
    home = Path(env["HOME"])
    apps = Path(env.get("XDG_DATA_HOME") or home / ".local/share") / "applications"
    base = home / ".local/share/ananta/hyprland"
    raw = _read(base / "instalacao.json")
    versions, _ = _read_state(raw, apps)
    return base, versions, state_key(raw)


def pin_installed(env, expected_state, old_pin):
    """Move only an existing login pin, separately from installing the launcher."""
    require(os.getuid() != 0, "Use a sua conta, sem sudo.")
    with deploy._storage_lock(env):
        base, versions, key = installation(env)
        require(versions and key == expected_state and not os.path.lexists(base / "pendente.json"),
                "A instalação mudou. Confira a versão novamente.")
        target = base / "releases" / versions[-1]
        deploy.checked_folder(target)
        require(deploy.version(target) == versions[-1], "A versão instalada mudou.")
        deploy.login_pin(env, replace=(old_pin, versions[-1]))


def install(command, env, source=ROOT, *, expected_state=None, sync_pin=True, compositor=None):
    require(os.getuid() != 0, "Use a sua conta, sem sudo.")
    source = Path(source).resolve()
    home = Path(env["HOME"])
    apps = Path(env.get("XDG_DATA_HOME") or home / ".local/share") / "applications"
    with deploy._storage_lock(env) as base:
        releases = base / "releases"
        directories = (home / ".local/bin", apps, releases)
        if os.path.lexists(base / "pendente.json"):
            for path in directories:
                _directory(path)
            _recover(home, apps, base)
        raw = _read(base / "instalacao.json")
        versions, owned = _read_state(raw, apps)
        if expected_state is not None:
            require(state_key(raw) == expected_state, "A instalação mudou. Confira a versão novamente.")
        if not versions and command == "remover":
            return tr("A Ananta já está desinstalada nesta conta.")
        if command == "instalar" and versions:
            require(versions[-1] == deploy.version(source), "Já existe uma instalação. Use update.")
        if command != "instalar":
            require(versions, "Instale a Ananta antes de usar esse comando.")
        for path in directories:
            _directory(path)
        old = _entries(raw, home, apps, base)
        targets = _portable_targets(raw)
        if compositor in PORTABLE and compositor not in targets:
            targets.append(compositor)
        if command == "remover":
            _check_removal(env)
            if targets:
                import portable_config
                for name in targets:
                    require(not portable_config.configure(env, name, enable=False, dry_run=True),
                            f"Remova primeiro o início automático com ananta-{name} disable.")
            folders = [releases / v for v in sorted(owned)]
            for path, value in old.items():
                require(_read(path) == value, tr("Há um arquivo diferente em {path}. Ele foi preservado.").format(path=path))
            with _unused(folders):
                _commit(home, apps, base, raw, None)
                for folder in folders:
                    shutil.rmtree(folder)
                (base / "pendente.json").unlink()
            _cleanup_obsolete_preview_shortcut(env)
            return tr("Ananta removida. O perfil, os dados e as cópias de recuperação foram mantidos.")

        if command == "reverter":
            require(len(versions) > 1, "Ainda não há uma versão anterior.")
            previous_digest = versions[-1]
            versions[-1], versions[-2] = versions[-2], versions[-1]
            digest = versions[-1]
        else:
            previous_digest = ""
            digest = deploy.version(source)
            versions = [v for v in versions if v != digest] + [digest]
        target = releases / digest
        if targets:
            runtime = target if command == "reverter" else source
            require((runtime / "laboratorio/portable_session.py").is_file(),
                    "A versão escolhida não oferece suporte aos compositores instalados.")
        new = _entry_points(home, apps, target, targets)
        for path in new:
            require(_read(path) == old.get(path), tr("Há um arquivo diferente em {path}. Ele foi preservado.").format(path=path))
        created = not os.path.lexists(target)
        stage_step = None
        if command == "reverter":
            deploy.checked_folder(target)
            require(deploy.version(target) == digest, "A versão anterior mudou. A instalação foi mantida.")
        else:
            stage_step = lambda: deploy.stage(source, base, digest)
        if created:
            owned.add(digest)
        state = {"atalhos": str(apps), "versoes": versions, "criadas": sorted(owned)}
        if targets:
            state["compositores"] = sorted(targets)
        data = json.dumps(state).encode()
        _commit(home, apps, base, raw, data, stage_step=stage_step)
        pin_synced = False
        if command == "reverter" and sync_pin:
            try:
                current_pin = deploy.login_pin(env)
            except (Conflict, OSError):
                current_pin = ""
            if current_pin == previous_digest:
                deploy.login_pin(env, replace=(previous_digest, digest))
                pin_synced = True
        _cleanup_obsolete_preview_shortcut(env)
        if pin_synced:
            return tr("Ananta {version} em {launcher}. O início automático foi atualizado e a sessão atual continua como estava.").format(
                version=digest[:12], launcher=home / ".local/bin/ananta-hyprland")
        return tr("Ananta {version} em {launcher}. A sessão atual e o início automático continuam como estavam.").format(
            version=digest[:12], launcher=home / '.local/bin' / ('ananta-' + (compositor or 'hyprland')))


def configure_portable(env, compositor, *, enable=True, keyboard=None, enable_session_services=None):
    import portable_config
    require(os.getuid() != 0 and compositor in PORTABLE, "Compositor ou conta inválida.")
    with deploy._storage_lock(env) as base:
        raw = _read(base / "instalacao.json")
        require(compositor in _portable_targets(raw), f"Use ./install --compositor {compositor}.")
        apps = Path(env.get("XDG_DATA_HOME") or Path(env["HOME"]) / ".local/share") / "applications"
        versions, _ = _read_state(raw, apps)
        if enable:
            target = base / "releases" / versions[-1]
            require(deploy.version(target) == versions[-1], "A cópia instalada não corresponde à versão testada.")
            home = Path(env["HOME"])
            entries = _entries(raw, home, apps, base)
            for name in (compositor, "hyprland"):
                path = home / ".local/bin" / ("ananta-" + name)
                require(_read(path) == entries[path], f"Iniciador alterado: {path}")
            if enable_session_services is not None:
                session_services.set_session_services_enabled(env, enable_session_services)
            if session_services.session_services_enabled(env):
                session_services.ensure_portal_config(dict(env, ANANTA_SESSION_BACKEND=compositor))
            if (enable_session_services is not False
                    and session_services.session_services_enabled(env)):
                try:
                    kde_theme_sync.apply_on_install(env)
                except (OSError, ValueError, Conflict):
                    pass
        paths = portable_config.configure(env, compositor, enable=enable, keyboard=keyboard)
        return f"{compositor}: " + (", ".join(map(str, paths)) if paths else tr("pronto"))


def _cleanup_obsolete_preview_shortcut(env):
    home = Path(env["HOME"])
    path = Path(env.get("XDG_DATA_HOME") or home / ".local/share") / "applications" / "ananta-previa.desktop"
    if not os.path.lexists(path):
        return
    try:
        info = path.lstat()
        if (stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.getuid() or info.st_mode & 0o022):
            return
        data = path.read_bytes()
        marker = f'Exec="{home}/.local/bin/ananta-hyprland" previa'.encode()
        if data.startswith(b"[Desktop Entry]") and marker in data:
            path.unlink()
    except OSError:
        return


def configure_session(
    env,
    *,
    hardware: bool | None = None,
    template_dirs=deploy.HYPRLAND_TEMPLATE_DIRS,
    trusted_uid=0,
    keyboard=None,
    enable_session_services: bool | None = None,
) -> str:
    require(os.getuid() != 0, "Use a sua conta, sem sudo.")
    with deploy._storage_lock(env) as base:
        home = Path(env["HOME"])
        apps = Path(env.get("XDG_DATA_HOME") or home / ".local/share") / "applications"
        if os.path.lexists(base / "pendente.json"):
            for path in (home / ".local/bin", apps, base / "releases"):
                _directory(path)
            _recover(home, apps, base)
        raw = _read(base / "instalacao.json")
        versions, _owned = _read_state(raw, apps)
        require(versions, "Instale a Ananta antes de usar esse comando.")
        target = base / "releases" / versions[-1]
        deploy.checked_folder(target)
        require(deploy.version(target) == versions[-1], "A cópia instalada não corresponde à versão testada.")
        ananta_state.migrate_legacy_state(env)
        if enable_session_services is not None:
            session_services.set_session_services_enabled(env, bool(enable_session_services))
        try:
            _cleanup_obsolete_preview_shortcut(env)
        except OSError:
            pass
        if enable_session_services is not False and session_services.session_services_enabled(env):
            try:
                session_services.ensure_portal_config(env)
            except (OSError, Conflict):
                pass
            try:
                kde_theme_sync.apply_on_install(env)
            except (OSError, ValueError, Conflict):
                pass
        runtime = env.get("XDG_RUNTIME_DIR")
        if runtime:
            runtime_dir = Path(runtime)
            if runtime_dir.is_dir():
                for sock in runtime_dir.glob("ananta-daily-*.sock"):
                    _active_daily_socket(sock)
        if deploy.has_end4_startup(env):
            return tr("Sessão end4-pC detectada; o início automático foi preservado. Use ananta-hyprland check para testar.")
        updated = deploy._configure_standalone_locked(
            env, base, target, versions[-1],
            template_dirs=template_dirs, trusted_uid=trusted_uid,
            keyboard=keyboard, hardware=hardware,
        )
        return tr("Sessão Hyprland configurada em {target} (versão {version}). Ao entrar no Hyprland, a Ananta iniciará automaticamente.").format(
            target=updated, version=versions[-1][:12])


def repair(
    env,
    *,
    template_dirs=deploy.HYPRLAND_TEMPLATE_DIRS,
    trusted_uid=0,
    keyboard=None,
    enable_session_services: bool | None = None,
) -> str:
    return configure_session(
        env,
        template_dirs=template_dirs,
        trusted_uid=trusted_uid,
        keyboard=keyboard,
        enable_session_services=enable_session_services,
    )


def _profile_undo_status(env):
    xdg_state = env.get("XDG_STATE_HOME") if hasattr(env, "get") else None
    home = env.get("HOME") if hasattr(env, "get") else None
    if xdg_state:
        if not isinstance(xdg_state, str) or not os.path.isabs(xdg_state):
            return False, "XDG_STATE_HOME precisa ser absoluto para verificar o backup de perfil."
    elif not isinstance(home, str) or not os.path.isabs(home):
        return False, "HOME precisa ser absoluto para verificar o backup de perfil."
    try:
        path = ananta_state.state_dir(env) / "profile-undo.json"
        if not os.path.lexists(path):
            return False, "Não há um backup de perfil disponível."
        require(path.is_absolute(), "O caminho do backup de perfil é inválido.")
        deploy.checked_folder(path.parent)
        raw = deploy._read_owned_regular(
            path, "Backup de perfil ausente.", "Backup de perfil indireto ou inseguro."
        )[2]
        require(len(raw) <= 1024 * 1024, "Backup de perfil muito grande.")
        record = json.loads(raw)
        require(isinstance(record, dict) and record.get("version") == 2,
                "O backup de perfil é inválido ou antigo.")
        import shell_profile
        shell = record.get("shell")
        require(isinstance(shell, dict) and bool(shell) and any(
            key in shell_profile.SHELL_UNDO_KEYS and isinstance(change, dict)
            and isinstance(change.get("before"), dict) and "after" in change
            for key, change in shell.items()
        ), "O backup de perfil não contém alterações de shell restauráveis.")
        return True, "Há um backup de perfil válido para restauração explícita."
    except (Conflict, OSError, ValueError, TypeError) as exc:
        return False, str(exc)


def _journal_status(base, home, apps, current):
    path = base / "pendente.json"
    if not os.path.lexists(path):
        return False, True, ""
    raw = deploy._read_owned_regular(
        path, "Registro de atualização ausente.", "Registro de atualização indireto ou inseguro."
    )[2]
    values = json.loads(raw)
    require(isinstance(values, list) and len(values) == 2
            and all(value is None or isinstance(value, str) for value in values),
            "Registro de atualização inválido.")
    states = [value.encode() if value is not None else None for value in values]
    require(current in states, "O registro de atualização não corresponde à instalação atual.")
    for value in states:
        _entries(value, home, apps, base)
    return True, True, ""


def _portable_startup_managed(env, compositor, config):
    home = Path(env.get("HOME") or "")
    require(home.is_absolute(), "HOME precisa ser absoluto para inspecionar o compositor.")
    raw_config = env.get("XDG_CONFIG_HOME")
    root = Path(raw_config) if isinstance(raw_config, str) and os.path.isabs(raw_config) else home / ".config"
    if compositor == "mangowc":
        root = home / ".config"
    if compositor == "niri":
        path, markers = root / "niri/config.kdl", ((config.NIRI_START, config.NIRI_END),)
    elif compositor == "mangowc":
        root = root / "mango"
        conf, toml = root / "config.conf", root / "config.toml"
        path = conf if os.path.lexists(conf) else toml
        markers = ((config.MANGO_START, config.MANGO_END),)
    else:
        path = root / "labwc/autostart"
        markers = ((config.LABWC_AUTOSTART_START, config.LABWC_AUTOSTART_END),)
    if not os.path.lexists(path):
        return False
    raw = deploy._read_owned_regular(
        path, "Configuração de compositor ausente.", "Configuração indireta ou insegura."
    )[2]
    text = raw.decode("utf-8")
    return config._remove_blocks(text, markers)[1]


def _hyprland_startup_conflict(env):
    raw_home = env.get("HOME")
    if not raw_home:
        return False
    home = Path(raw_home)
    if not home.is_dir():
        return False
    raw_config = env.get("XDG_CONFIG_HOME")
    root = (
        Path(raw_config)
        if isinstance(raw_config, str) and os.path.isabs(raw_config)
        else home / ".config"
    )
    lua_path = root / "hypr/hyprland.lua"
    conf_path = root / "hypr/hyprland.conf"
    if not os.path.lexists(lua_path) or not os.path.lexists(conf_path):
        return False
    lua_data = deploy._read_owned_regular(
        lua_path,
        "Arquivo hyprland.lua ausente.",
        "O arquivo hyprland.lua é indireto ou inseguro.",
    )[2]
    conf_data = deploy._read_owned_regular(
        conf_path,
        "Arquivo hyprland.conf ausente.",
        "O arquivo hyprland.conf é indireto ou inseguro.",
    )[2]
    return (
        deploy.locate_hyprland_lua_block(lua_data) is not None
        and deploy.locate_hyprland_block(conf_data) is not None
    )


def recovery_report(env) -> dict:
    """Inspect installation recovery options without creating or changing files."""
    if _managed_system_installation():
        return {"ok": False, "reason": "managed"}
    state = {
        "pending": False,
        "journalValid": True,
        "installed": False,
        "previous": "",
        "currentVersionOk": False,
        "pin": "",
        "pinMatch": True,
        "compositorMode": "systemd",
        "configRepairable": False,
        "hyprlandRepairable": False,
        "profileUndoAvailable": False,
        "compositors": [],
        "portableRepairable": [],
    }
    errors = []
    versions = []
    try:
        home = Path(env.get("HOME") or "")
        require(home.is_absolute(), "HOME precisa ser um caminho absoluto.")
        apps = Path(env.get("XDG_DATA_HOME") or home / ".local/share") / "applications"
        base = home / ".local/share/ananta/hyprland"
        state["pending"] = os.path.lexists(base / "pendente.json")
        base, versions, _key = installation(env)
        if os.path.lexists(base):
            deploy.checked_folder(base)
        raw = _read(base / "instalacao.json")
        state["installed"] = bool(versions)

        if versions:
            current = versions[-1]
            target = base / "releases" / current
            try:
                deploy.checked_folder(target)
                state["currentVersionOk"] = deploy.version(target) == current
            except (Conflict, OSError, ValueError):
                state["currentVersionOk"] = False
            if len(versions) > 1:
                previous = versions[-2]
                old_target = base / "releases" / previous
                try:
                    deploy.checked_folder(old_target)
                    if deploy.version(old_target) == previous:
                        state["previous"] = previous
                except (Conflict, OSError, ValueError):
                    pass
            try:
                state["compositors"] = _portable_targets(raw)
            except (Conflict, ValueError, TypeError) as exc:
                errors.append(str(exc))

        state["pending"] = os.path.lexists(base / "pendente.json")
        try:
            _pending, state["journalValid"], journal_error = _journal_status(
                base, home, apps, raw
            )
            if journal_error:
                errors.append(journal_error)
        except (Conflict, OSError, ValueError, TypeError, KeyError) as exc:
            state["journalValid"] = False
            errors.append(str(exc))
    except (Conflict, OSError, ValueError, TypeError, KeyError) as exc:
        if state["pending"]:
            state["journalValid"] = False
        errors.append(str(exc))

    try:
        if _hyprland_startup_conflict(env):
            errors.append(
                "Há blocos da Ananta em hyprland.lua e hyprland.conf. Remova um deles antes de continuar."
            )
        target = deploy.inspect_compositor_target(env)
        state["compositorMode"] = target.get("mode", "systemd")
        if state["installed"] and state["currentVersionOk"]:
            status = deploy.standalone_autostart_status(env, versions[-1])
            state["hyprlandRepairable"] = status in {"conf", "lua", "pin"}
            if state["compositors"]:
                import portable_config
                for name in state["compositors"]:
                    if not _portable_startup_managed(env, name, portable_config):
                        continue
                    managed = portable_config.configure(env, name, enable=False, dry_run=True)
                    if managed and portable_config.configure(env, name, enable=True, dry_run=True):
                        state["portableRepairable"].append(name)
    except (Conflict, OSError, ValueError, TypeError, AttributeError) as exc:
        errors.append(str(exc))

    try:
        pin = deploy.login_pin(env)
        state["pin"] = pin
        state["pinMatch"] = not pin or (state["installed"] and pin == versions[-1])
        if pin and state["installed"] and state["currentVersionOk"] and not state["pinMatch"]:
            state["hyprlandRepairable"] = True
    except (Conflict, OSError, ValueError, TypeError, KeyError) as exc:
        errors.append(str(exc))
        state["pinMatch"] = False

    state["configRepairable"] = (
        state["hyprlandRepairable"] or bool(state["portableRepairable"])
    )

    profile_available, profile_reason = _profile_undo_status(env)
    state["profileUndoAvailable"] = profile_available
    state["profileUndoReason"] = profile_reason

    report = {"ok": not errors, "state": state, **recovery.plan(state)}
    if errors:
        report["safeMode"] = "diagnostic"
        report["summary"] = (
            "Não foi possível concluir o diagnóstico com segurança; "
            "nenhuma ação automática está disponível."
        )
        for step in report["steps"].values():
            step["available"] = False
            step["reason"] = "O diagnóstico está incompleto; nenhuma ação segura está disponível."
    report["error"] = "; ".join(errors)
    return report


def _profile_environment(env):
    keys = ("HOME", "XDG_STATE_HOME", "ANANTA_DAILY", "ANANTA_SESSION_BACKEND",
            "ANANTA_SESSION_ROLE", "MAFU_NESTED")
    previous = {key: os.environ.get(key) for key in keys}
    try:
        for key in keys:
            if key in env:
                os.environ[key] = env[key]
            else:
                os.environ.pop(key, None)
        import shell_profile
        try:
            return shell_profile.undo_profile()
        except shell_profile.ProfileError as exc:
            raise Conflict(str(exc)) from exc
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def restore_profile(env):
    """Explicitly restore a validated profile undo journal; recover selects it only by name."""
    require(os.getuid() != 0 and _recovery_environment_safe(env),
            "Use uma conta comum fora de ambiente convidado/aninhado.")
    require(not _managed_system_installation(),
            "A instalação é gerenciada pelo sistema; a recuperação por usuário foi bloqueada.")
    available, reason = _profile_undo_status(env)
    require(available, reason)
    return _profile_environment(env)


def _recovery_environment_safe(env):
    return not any(key in env for key in (
        "MAFU_NESTED", "ANANTA_GUEST", "WAYLAND_SOCKET", "ANANTA_LAB_PIN",
    ))


def recover(env, *, apply=False, step=None) -> dict:
    """Preview/apply recovery; global refusals are strings, step failures are {action,error}."""
    if _managed_system_installation():
        return {"ok": False, "reason": "managed"}
    require(isinstance(apply, bool), "apply precisa ser booleano.")
    report = recovery_report(env)
    result = {"ok": report["ok"], "report": report,
              "applied": [], "skipped": [], "errors": []}

    def skip_all(snapshot):
        return [
            {"action": name, "reason": item["reason"]}
            for name, item in snapshot["steps"].items()
        ]

    allowed_steps = {"finish", "rollback", "repair", "profile"}
    if step is not None and (not isinstance(step, str) or step not in allowed_steps):
        result["ok"] = False
        result["errors"].append(
            "O passo precisa ser finish, rollback, repair ou profile."
        )
        result["skipped"] = skip_all(report)
        return result
    if not apply:
        result["skipped"] = skip_all(report)
        return result
    if step != "profile" and (os.getuid() == 0 or not _recovery_environment_safe(env)):
        result["ok"] = False
        result["errors"].append(
            "A recuperação aplicada exige uma conta comum fora de ambiente convidado/aninhado."
        )
        result["skipped"] = skip_all(report)
        return result
    if not report["ok"]:
        result["errors"].append(report["error"] or "O relatório de recuperação é inválido.")
        result["ok"] = False
        result["skipped"] = skip_all(report)
        return result
    if step and not report["steps"][step]["available"]:
        result["ok"] = False
        result["errors"].append(
            f"O passo {step} não está disponível: {report['steps'][step]['reason']}"
        )
        result["skipped"] = skip_all(report)
        return result

    def run(action, operation):
        try:
            value = operation()
            previous = next(
                (item for item in result["applied"] if item["action"] == action), None
            )
            if previous is None:
                result["applied"].append({"action": action, "result": value})
            else:
                previous["result"] = value
            return True
        except (Conflict, OSError, ValueError, TypeError, KeyError) as exc:
            result["errors"].append({"action": action, "error": str(exc)})
            return False

    def restore_selected_profile():
        value = restore_profile(env)
        error = value.get("error") if isinstance(value, dict) else ""
        require(isinstance(value, dict) and value.get("ok") is True,
                error or "A restauração de perfil não foi concluída.")
        return value

    if step == "profile" and not run("profile", restore_selected_profile):
        result["ok"] = False
        result["skipped"] = [item for item in skip_all(report) if item["action"] != "profile"]
        return result

    if (step == "finish" or step is None) and report["steps"]["finish"]["available"]:
        home = Path(env["HOME"])
        apps = Path(env.get("XDG_DATA_HOME") or home / ".local/share") / "applications"
        base = home / ".local/share/ananta/hyprland"
        if not run("finish", lambda: _finish_recovery(env, home, apps, base)):
            result["ok"] = False
            result["skipped"] = [item for item in skip_all(report) if item["action"] != "finish"]
            return result
        report = recovery_report(env)
        result["after"] = report
        if not report["ok"]:
            result["ok"] = False
            result["errors"].append({
                "action": "finish",
                "error": report["error"] or "O relatório após a finalização é inválido.",
            })
            result["skipped"] = [item for item in skip_all(report) if item["action"] != "finish"]
            return result

    if (step == "rollback" or step is None) and report["steps"]["rollback"]["available"]:
        if not run("rollback", lambda: install("reverter", env)):
            result["ok"] = False
    elif (step == "repair" or step is None) and report["steps"]["repair"]["available"]:
        if not run("repair", lambda: _repair_recovery(env, report["state"], result["applied"])):
            result["ok"] = False

    if result["applied"] and result["applied"][-1]["action"] != "finish":
        result["after"] = recovery_report(env)
    if result.get("after") and not result["after"]["ok"]:
        result["ok"] = False
        action = result["applied"][-1]["action"]
        result["errors"].append({
            "action": action,
            "error": result["after"]["error"] or "O relatório após a recuperação é inválido.",
        })

    for name, step in report["steps"].items():
        if name not in {item["action"] for item in result["applied"]}:
            reason = (
                "A restauração de perfil exige a chamada explícita restore_profile()."
                if name == "profile" and step["available"] else step["reason"]
            )
            result["skipped"].append({"action": name, "reason": reason})
    if result["errors"]:
        result["ok"] = False
    return result


def _finish_recovery(env, home, apps, base):
    with deploy._storage_lock(env) as locked_base:
        require(locked_base == base, "A instalação mudou antes da recuperação.")
        for path in (home / ".local/bin", apps, base / "releases"):
            _directory(path)
        _recover(home, apps, base)
    return "finalizado"


def _repair_recovery(env, state, applied=None):
    compositors = state.get("portableRepairable", [])
    results = {}

    def record_applied():
        if applied is None:
            return
        previous = next(
            (item for item in applied if item["action"] == "repair"), None
        )
        if previous is None:
            applied.append({"action": "repair", "result": dict(results)})
        else:
            previous["result"] = dict(results)

    if state.get("hyprlandRepairable") is True:
        results["hyprland"] = repair(env)
        record_applied()
    if compositors:
        home = Path(env["HOME"])
        apps = Path(env.get("XDG_DATA_HOME") or home / ".local/share") / "applications"
        with deploy._storage_lock(env) as base:
            raw = _read(base / "instalacao.json")
            versions, _owned = _read_state(raw, apps)
            registered = _portable_targets(raw)
            require(versions and set(compositors) <= set(registered),
                    "A instalação ou o registro de compositores mudou.")
            target = base / "releases" / versions[-1]
            deploy.checked_folder(target)
            require(deploy.version(target) == versions[-1],
                    "A versão instalada mudou antes do reparo.")
            import portable_config
            results["portable"] = {}
            for name in compositors:
                results["portable"][name] = portable_config.configure(env, name)
                record_applied()
    if len(results) == 1:
        return next(iter(results.values()))
    return results


def main(argv):
    os.umask(0o077)
    if argv and argv[0] in RECOVERY_COMMANDS:
        rest = argv[1:]
        as_json = False
        apply = False
        step = None
        index = 0
        while index < len(rest):
            flag = rest[index]
            if flag == "--json" and not as_json:
                as_json = True
            elif flag in {"--aplicar", "--apply"} and not apply:
                apply = True
                if index + 1 < len(rest) and not rest[index + 1].startswith("--"):
                    step = rest[index + 1]
                    index += 1
            else:
                print(tr("Consulte ananta-hyprland help."), file=sys.stderr)
                return 2
            index += 1
        try:
            result = (
                recover(os.environ, apply=True, step=step)
                if apply else recovery_report(os.environ)
            )
            if result.get("reason") == "managed":
                if as_json:
                    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
                else:
                    print(
                        "A instalação é gerenciada pelo sistema; "
                        "a recuperação por usuário foi bloqueada.",
                        file=sys.stderr,
                    )
                return 1
            if as_json:
                print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            elif apply:
                print(result.get("after", result["report"])["summary"])
                for action in result["applied"]:
                    print(f'{action["action"]}: {action["result"]}')
                for error in result["errors"]:
                    print(f'erro: {error}', file=sys.stderr)
            else:
                print(result["summary"])
                for name, step in result["steps"].items():
                    print(f'{name}: {"disponível" if step["available"] else "indisponível"} — {step["reason"]}')
            return 0 if result["ok"] else 1
        except (Conflict, OSError, ValueError, KeyError, TypeError) as exc:
            print("Ananta: " + tr(str(exc)), file=sys.stderr)
            return 1
    if not argv or argv[0] not in COMMANDS:
        print(tr("Consulte ananta-hyprland help."), file=sys.stderr)
        return 2
    command = argv[0]
    source = ROOT
    rest = argv[1:]
    if rest:
        if command in ("instalar", "atualizar") and len(rest) == 2 and rest[0] == "--origem" and rest[1]:
            source = Path(rest[1])
        else:
            print(tr("Consulte ananta-hyprland help."), file=sys.stderr)
            return 2
    try:
        if command == "versao":
            print("Ananta", (ROOT / "VERSION").read_text().strip(), deploy.version(ROOT))
        elif command == "reparar":
            print(repair(os.environ))
        else:
            print(install(command, os.environ, source=source))
        return 0
    except (Conflict, OSError, ValueError, KeyError) as exc:
        print("Ananta: " + tr(str(exc)), file=sys.stderr)
        return 1


if __name__ == "__main__":
    i18n.language = i18n.detect()
    sys.exit(main(sys.argv[1:]))
