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
from installer_i18n import tr
from daily_install import Conflict, require

COMMANDS = {"instalar", "atualizar", "reverter", "remover", "versao", "reparar"}
PORTABLE = ("niri", "mangowc", "labwc")
SHORTCUTS = (
    ("hyprland", "Ananta Shell", "Open Ananta in Hyprland", "Iniciar a Ananta no Hyprland", "servir"),
    ("personalizar", "Ananta Settings", "Customize the desktop", "Personalizar a área de trabalho", "personalizar"),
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


def main(argv):
    os.umask(0o077)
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
