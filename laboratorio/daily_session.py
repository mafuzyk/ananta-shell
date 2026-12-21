#!/usr/bin/env python3
"""Hyprland daily session supervisor: legacy end4 handoff and standalone mode.

Legacy end4 mode performs a temporary end4 <-> Ananta handoff inside one
running Hyprland instance using the existing Lua qsConfig.
Standalone mode (_session / servir) runs Ananta directly on standard or Lua
Hyprland without end4-pC, Lua, or qsConfig switching.
"""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import select as select_module
import signal
import socket
import stat
import struct
import subprocess as sp
import sys
import time
import tempfile

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import binaries
import session_identity as identity
import session_services
import session_tools
import daily_install
from adapters.hyprland.settings import Connection, exclusive, restore_trial, trial_path
from daily_lock import SessionLock
from service_recovery import RecoveryState

OLD = "end4-pC"
NAME = "ananta-daily"
QS = binaries.resolve("qs") or "/usr/bin/qs"
SERVICES = ("org.freedesktop.Notifications","org.kde.StatusNotifierWatcher")
ERRORS = (OSError, ValueError, RuntimeError, sp.SubprocessError)


class Refused(RuntimeError):
    """Only fixed, local diagnostics should cross the control socket."""


class RecoveryExhausted(Refused):
    """The service manager must not replenish a spent UI restart budget."""


def require(condition, message):
    if not condition:
        raise Refused(message)


def _qs_bin(env=None):
    if env and env.get("ANANTA_QS") and os.access(env["ANANTA_QS"], os.X_OK):
        return env["ANANTA_QS"]
    return binaries.resolve("qs") or QS


def _busctl_bin(env=None):
    if env and env.get("ANANTA_BUSCTL") and os.access(env["ANANTA_BUSCTL"], os.X_OK):
        return env["ANANTA_BUSCTL"]
    binary = binaries.resolve("busctl")
    require(bool(binary), "Utilitário busctl indisponível.")
    return binary


def _systemctl_bin(env=None):
    if env and env.get("ANANTA_SYSTEMCTL") and os.access(env["ANANTA_SYSTEMCTL"], os.X_OK):
        return env["ANANTA_SYSTEMCTL"]
    binary = binaries.resolve("systemctl")
    require(bool(binary), "Utilitário systemctl indisponível.")
    return binary


def gamma_helper(env):
    """Build or reuse the private wlr-gamma helper for opt-in Hyprland hardware."""
    try:
        state_base = Path(env.get("XDG_STATE_HOME") or Path(env["HOME"]) / ".local" / "state")
        state = state_base / "ananta" / "daily"
        state.mkdir(mode=0o700, parents=True, exist_ok=True)
        daily_install.checked_folder(state)
        src = HERE / "display_gamma.c"
        xml = HERE / "protocols" / "wlr-gamma-control-unstable-v1.xml"
        if not (src.is_file() and xml.is_file()):
            return ""
        stamp = hashlib.sha256(src.read_bytes() + b"\0" + xml.read_bytes()).hexdigest()
        dest = state / "ananta-tools" / "ananta-gamma"
        marker = state / "ananta-tools" / "ananta-gamma.sha256"
        if (dest.is_file() and not dest.is_symlink() and dest.stat().st_uid == os.getuid()
                and stat.S_IMODE(dest.stat().st_mode) == 0o500
                and marker.is_file() and not marker.is_symlink()
                and marker.read_text().strip() == stamp):
            return str(dest.resolve())
        built = session_tools.build("gamma", state)
        marker.write_text(stamp + "\n")
        os.chmod(marker, 0o600)
        return str(built.resolve())
    except ERRORS:
        return ""


def discover_hyprland_env(source):
    """Fail-closed discovery of Hyprland/Wayland env for systemd user unit launches.

    Only fills missing HYPRLAND_INSTANCE_SIGNATURE and/or WAYLAND_DISPLAY if
    EXACTLY ONE live user-owned Hyprland instance (and matching Wayland socket)
    exists under XDG_RUNTIME_DIR. Refuses if 0 or >1 candidates exist.
    """
    env = dict(source)
    has_sig = bool(env.get("HYPRLAND_INSTANCE_SIGNATURE"))
    has_disp = bool(env.get("WAYLAND_DISPLAY"))
    if has_sig and has_disp and env.get("XDG_SESSION_TYPE", "wayland") == "wayland":
        return env
    runtime_raw = env.get("XDG_RUNTIME_DIR", "")
    require(bool(runtime_raw) and os.path.isabs(runtime_raw),
            "XDG_RUNTIME_DIR ausente para localizar o Hyprland.")
    runtime = Path(runtime_raw)
    require(identity._private_dir(runtime),
            "XDG_RUNTIME_DIR inválido ou inseguro.")
    hypr_root = runtime / "hypr"
    require(hypr_root.is_dir() and not hypr_root.is_symlink(),
            "Nenhuma instância ativa do Hyprland encontrada.")
    root_info = hypr_root.lstat()
    require(stat.S_ISDIR(root_info.st_mode) and root_info.st_uid == os.getuid()
            and not (root_info.st_mode & 0o022),
            "Pasta de sockets do Hyprland insegura.")

    live_instances: list[tuple[str, int]] = []
    for entry in sorted(hypr_root.iterdir()):
        if has_sig and entry.name != env["HYPRLAND_INSTANCE_SIGNATURE"]:
            continue
        if not re.fullmatch(r"[A-Za-z0-9_+-][A-Za-z0-9_+.-]{0,159}", entry.name):
            continue
        try:
            info = entry.lstat()
            if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
                    or (info.st_mode & 0o022)):
                continue
            p1 = identity._peer(entry / ".socket.sock")
            p2 = identity._peer(entry / ".socket2.sock")
        except (OSError, ValueError):
            continue
        if p1 == p2:
            live_instances.append((entry.name, p1))

    require(len(live_instances) == 1,
            "Nenhuma instância ativa do Hyprland encontrada." if not live_instances
            else "Múltiplas instâncias do Hyprland detectadas; defina HYPRLAND_INSTANCE_SIGNATURE.")
    sig, peer_pid = live_instances[0]
    env["HYPRLAND_INSTANCE_SIGNATURE"] = sig

    if not has_disp:
        displays: list[str] = []
        for entry in sorted(runtime.iterdir()):
            if not re.fullmatch(r"wayland-[0-9]{1,8}", entry.name):
                continue
            try:
                if identity._peer(entry) == peer_pid:
                    displays.append(entry.name)
            except (OSError, ValueError):
                continue
        require(len(displays) == 1,
                "Nenhum socket Wayland correspondente ao Hyprland foi encontrado." if not displays
                else "Múltiplos displays Wayland para o mesmo Hyprland; defina WAYLAND_DISPLAY.")
        env["WAYLAND_DISPLAY"] = displays[0]
    env["XDG_SESSION_TYPE"] = "wayland"
    return env


def ensure_flatpak_data_dirs(env, *, system_root="/var/lib/flatpak/exports/share"):
    if env.get('MAFU_NESTED') or env.get('ANANTA_GUEST'):
        return env
    home = env.get('HOME', '')
    data = env.get('XDG_DATA_HOME') or os.path.join(home, '.local/share')
    candidates = [system_root]
    if os.path.isabs(home) and home != '/nonexistent' and os.path.isabs(data):
        candidates.insert(0, os.path.join(data, 'flatpak/exports/share'))
    parts = [p for p in (env.get('XDG_DATA_DIRS') or '/usr/local/share:/usr/share').split(':') if p]
    seen = {os.path.normpath(p) for p in parts}
    for path in candidates:
        if ':' not in path and os.path.normpath(path) not in seen and os.path.isdir(path):
            parts.append(path)
            seen.add(os.path.normpath(path))
            env['XDG_DATA_DIRS'] = ':'.join(parts)
    return env


def desktop_env(source, hardware=False, persistent=False, *, standalone=False):
    require(os.getuid() != 0 and not any(key in source for key in (
        "WAYLAND_SOCKET", "MAFU_NESTED", "ANANTA_GUEST", "ANANTA_LAB_PIN",
        "JAY_SHELL_SESSION", "QS_MANIFEST", "QS_CONFIG_PATH", "QS_CONFIG_NAME")),
        "A troca exige o Hyprland local, sem outra seleção do Quickshell.")
    clean = {k:v for k,v in identity.desktop_environment(source).items()
             if not k.startswith(("ANANTA_", "JAY_PREVIEW_", "JAY_WINDOW_"))}
    if standalone:
        clean.pop("qsConfig", None)
        clean = discover_hyprland_env(clean)
    hypr_exe = binaries.resolve("Hyprland") or identity.resolve_hyprland_exe(clean) or "/usr/bin/Hyprland"
    env = identity.hyprland_desktop(clean, hypr_exe)
    require(env["ANANTA_SESSION_ROLE"] == "attached", "A sessão não foi confirmada.")
    env.update(ANANTA_DAILY="1", PYTHONDONTWRITEBYTECODE="1")
    ensure_flatpak_data_dirs(env)
    if env.get("QT_QPA_PLATFORMTHEME") == "kde" and not env.get("KDE_SESSION_VERSION"):
        env["KDE_SESSION_VERSION"] = "6"
    if not standalone:
        env["qsConfig"] = NAME
    else:
        env["ANANTA_DAILY_STANDALONE"] = "1"
    if persistent:
        env["ANANTA_DAILY_PERSISTENT"]="1"
    if hardware:
        env["ANANTA_HARDWARE"]="1"
        helper = gamma_helper(env)
        if helper:
            env["ANANTA_GAMMA_HELPER"]=helper
    env.update(binaries.resolve_env_map())
    if "ANANTA_WL_COPY" in env and "ANANTA_FFMPEG" in env and "ANANTA_FFPROBE" in env:
        env["ANANTA_CLIP_IMAGES"]="1"
    return env


def checked_path(env):
    config = Path(env.get("XDG_CONFIG_HOME") or Path(env["HOME"])/".config")/"quickshell"
    require(config.is_absolute() and config.resolve() == config and config.is_dir()
            and config.stat().st_uid == os.getuid() and not config.stat().st_mode & 0o022,
            "Pasta de configurações do Quickshell incompatível.")
    require((config/OLD/"shell.qml").is_file() and not (config/"shell.qml").exists()
            and not (config/"manifest.conf").exists(), "A configuração nomeada do end4 não está disponível.")
    return config


def expired_link(link,env):
    """Only our exact, no-longer-existing per-login path can be reclaimed."""
    try:
        info=link.lstat()
    except FileNotFoundError:
        return None
    if link.name!=NAME or not stat.S_ISLNK(info.st_mode) or info.st_uid!=os.getuid():
        return None
    runtime=Path(env["XDG_RUNTIME_DIR"])
    raw=os.readlink(link)
    target=Path(raw)
    if (not runtime.is_absolute() or target.parent.parent!=runtime or str(target)!=raw or
            target.name!="shell" or not re.fullmatch(r"ananta-daily-[a-z0-9_]{8}",target.parent.name)):
        return None
    try:
        target.parent.lstat()
    except FileNotFoundError:
        return info
    return None


@contextmanager
def alias(link,env=None):
    """The temporary name is how existing 'qs -c $qsConfig' binds find us."""
    target=HERE
    if env is not None:
        # An abrupt power loss clears the runtime, but not the config folder.
        # An intermediate link distinguishes that case from a user's own path.
        target=Path(env["ANANTA_DAILY_EVENTS"]).parent/"shell"
        target.symlink_to(HERE,target_is_directory=True)
        stale=expired_link(link,env)
        if stale and os.path.samestat(stale,link.lstat()):
            link.unlink()
    try:
        link.symlink_to(target, target_is_directory=True)
    except FileExistsError:
        raise Refused("O nome ananta-daily já está ocupado. Nenhum arquivo foi substituído.") from None
    original = link.lstat()
    try:
        yield
    finally:
        try:
            if os.path.samestat(original,link.lstat()) and link.is_symlink() and os.readlink(link)==str(target):
                link.unlink()
        except FileNotFoundError:
            pass


def quickshell_process(pid, qs_bin=None):
    path = Path("/proc")/str(pid)
    target_qs = qs_bin or _qs_bin()
    try:
        return type(pid) is int and pid > 1 and path.stat().st_uid==os.getuid() and os.path.samefile(path/"exe",target_qs)
    except OSError:
        return False


def _process_environ(pid):
    try:
        raw = (Path("/proc") / str(pid) / "environ").read_bytes()
    except OSError:
        return None
    values = {}
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        if b"=" not in entry:
            return None
        key, _, value = entry.partition(b"=")
        if not key or key in values:
            return None
        try:
            values[key.decode("utf-8")] = value.decode("utf-8")
        except UnicodeDecodeError:
            return None
    return values


def _process_stat(pid):
    try:
        raw = (Path("/proc") / str(pid) / "stat").read_text()
        rest = raw[raw.rindex(")") + 2:].split()
        return rest[0], int(rest[1])
    except (OSError, ValueError, IndexError):
        return None


def _parent_cmdline(ppid):
    try:
        return (Path("/proc") / str(ppid) / "cmdline").read_bytes()
    except OSError:
        return None


def instance(rows, folder):
    require(isinstance(rows,list), "Não foi possível ler as instâncias do Quickshell.")
    matches=[r.get("pid") for r in rows if isinstance(r,dict) and r.get("config_path")==str(folder/"shell.qml")]
    if not matches:
        return None
    require(len(matches)==1 and quickshell_process(matches[0]), "Instância ausente ou ambígua do Quickshell.")
    return matches[0]


def invoke(env, *args, timeout=2):
    result=sp.run(args, env=env, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.DEVNULL,
                  timeout=timeout, check=True)
    return result.stdout.decode("utf-8").strip()


def check_lifetime(env, pid):
    """Only stop the old UI when its user service will leave other apps alone."""
    uid=os.getuid()
    prefix=f"0::/user.slice/user-{uid}.slice/user@{uid}.service/"
    cgroup=(Path("/proc")/str(pid)/"cgroup").read_text()
    # A normal login scope has no main process. A transient .service can
    # instead terminate everything launched by its MainPID when that PID exits.
    path=next((line[len(prefix):] for line in cgroup.splitlines() if line.startswith(prefix)), "")
    unit=path.rsplit("/",1)[-1]
    if not unit.endswith(".service"):
        return
    reason="Não foi possível confirmar a proteção dos aplicativos do end4."
    require(re.fullmatch(r"[a-zA-Z0-9_.:@\\-]+\.service",unit),reason)
    try:
        raw=invoke(env,_systemctl_bin(env),"--user","--no-pager","show",
                   "--property=MainPID,ExitType,KillMode,RemainAfterExit,Restart","--",unit)
    except (OSError,sp.SubprocessError) as exc:
        raise Refused(reason) from exc
    props=dict(line.split("=",1) for line in raw.splitlines() if "=" in line)
    main=props.get("MainPID","")
    require(main.isascii() and main.isdecimal(),reason)
    # Once the launcher has exited, systemd keeps ExitType=cgroup services
    # active with MainPID=0. This also covers a subsequent trial after rollback.
    if main=="0":
        require(props.get("ExitType")=="cgroup",reason)
    elif int(main)!=pid:
        return
    require(props.get("Restart")=="no", "O serviço do end4 pode reiniciar a barra durante a troca.")
    require(props.get("ExitType")=="cgroup" or props.get("RemainAfterExit")=="yes"
            or props.get("KillMode") in ("process","none"),
            "Encerrar o serviço do end4 pode fechar aplicativos. A troca foi cancelada.")


def owners(env):
    # Query the bus itself. Never auto-start a daemon merely to check ownership.
    busctl = _busctl_bin(env)
    def ask(method,name):
        return invoke(env,busctl,"--user","--auto-start=no","--no-pager","--timeout=1s",
                      "call","org.freedesktop.DBus","/org/freedesktop/DBus","org.freedesktop.DBus",
                      method,"s",name)
    result=[]
    for name in SERVICES:
        present=ask("NameHasOwner",name)
        if present=="b false":
            result.append(None)
            continue
        require(present=="b true", "O barramento de sessão não respondeu.")
        try:
            value=ask("GetConnectionUnixProcessID",name)
        except sp.CalledProcessError:
            # The departing QS can drop a name between the two D-Bus calls.
            # Only a fresh negative answer counts as vacant.
            if ask("NameHasOwner",name)=="b false":
                result.append(None)
                continue
            raise
        require(value.startswith("u ") and value[2:].isdigit(), "Não foi possível conferir os serviços.")
        result.append(int(value[2:]))
    return tuple(result)


def validate_owners(pid, values):
    require(values==(pid,pid), "A bandeja ou as notificações têm outro responsável. Troca recusada.")


def validate_standalone_owners(values):
    busy = [name for name, pid in zip(SERVICES, values) if pid is not None]
    require(not busy,
            "Serviços D-Bus já ocupados por outro daemon (" + ", ".join(busy) + "). "
            "Encerre o daemon existente antes de iniciar a Ananta.")


def select_shell_script(enable):
    before,after=(OLD,NAME) if enable else (NAME,OLD)
    # Never overwrite a new, unrelated selection after a user-initiated reload.
    return (f'if os.getenv("qsConfig")=="{before}" then hl.env("qsConfig","{after}") end'
            + (f';assert(os.getenv("qsConfig")=="{after}")' if enable else ""))


def select(peer,enable):
    peer.apply(select_shell_script(enable))


def can_return(data,pid):
    return (data.get("pid")==pid and data.get("desktop") is True and data.get("ready") is True
            and data.get("busy") is False and data.get("locked") is False)


def wait_for(fn, seconds, reason):
    end=time.monotonic()+seconds
    while True:
        if value:=fn():
            return value
        if time.monotonic()>=end:
            raise Refused(reason)
        time.sleep(.09)


def ui_process(env, name):
    return sp.Popen([_qs_bin(env),"-n","-c",name],env=env,cwd=env["HOME"],stdin=sp.DEVNULL,
                    stdout=sp.DEVNULL,stderr=sp.DEVNULL,start_new_session=True)


def standalone_ui_process(env):
    return sp.Popen([_qs_bin(env),"-n","-p",str(HERE)],env=env,cwd=env["HOME"],stdin=sp.DEVNULL,
                    stdout=sp.DEVNULL,stderr=sp.DEVNULL,start_new_session=True)


def _detect_provider(peer):
    try:
        status = peer.query("status")
        if isinstance(status, dict) and status.get("configProvider") == "lua":
            return "lua"
    except ERRORS:
        pass
    return "standard"


class Handoff:
    def __init__(self, source, *, hardware=False, login=False):
        self.env=desktop_env(source,hardware,login)
        self.env["ANANTA_HYPRLAND_PROVIDER"]="lua"
        self.old_env={k:v for k,v in identity.desktop_environment(source).items() if not k.startswith("ANANTA_")}
        self.old_env["qsConfig"]=OLD
        self.login=login
        self.version=daily_install.version(HERE.parent)
        self.hardware=hardware
        self.peer=Connection(self.env)
        self.config=checked_path(self.env)
        self.lock=SessionLock(self.env)
        self.old_pid=None
        self.child=None
        self.switched=False
        self.stopping=False
        self.selected=False
        self.restored=False
        self.return_warning=False

    def rows(self):
        # QS is display-scoped by default. Never use --any-display.
        # Quickshell 0.3.2 returns this literal even with --json when
        # starting for the first time. Other non-JSON responses are errors.
        result=invoke(self.env,_qs_bin(self.env),"list","--all","--json")
        rows=[] if result=="No running instances." else json.loads(result)
        require(isinstance(rows,list) and all(isinstance(r,dict) for r in rows),
                "Não foi possível ler as instâncias do Quickshell.")
        return rows

    def current(self,name):
        return instance(self.rows(),self.config/name)

    def released(self):
        # The bare QS from the restart bind may exit between listing and
        # checking /proc. Do not act on its PID, simply wait for an empty list
        # for this specific configuration. Other configurations are unrelated.
        path=str(self.config/NAME/"shell.qml")
        return all(row.get("config_path")!=path for row in self.rows())

    def verify(self):
        if self.login:
            expected=Path(self.env["HOME"])/".local/share/ananta/hyprland/releases"/self.version
            require(HERE.parent==expected,"A versão de login mudou. Retomando o end4.")
        require(self.peer.query("status").get("configProvider")=="lua","A troca exige a configuração Lua do Hyprland.")
        self.peer.apply('assert(os.getenv("qsConfig")=="end4-pC");'
                        'assert(__ananta_keybinds_v1==nil or '
                        '(type(__ananta_keybinds_v1)=="table" and next(__ananta_keybinds_v1)==nil))')
        require((not os.path.lexists(self.config/NAME) or expired_link(self.config/NAME,self.env))
                and not self.current(NAME),
                "Já existe uma configuração ou instância ananta-daily.")
        self.old_pid=self.current(OLD)
        require(self.login == (self.old_pid is None), "O estado atual do end4 não permite a troca.")
        validate_owners(self.old_pid, owners(self.env))
        if self.old_pid:
            check_lifetime(self.env,self.old_pid)
        require(not any(r.get("description","").startswith("Ananta · ") for r in self.peer.query("binds")),
                "Há atalhos de outra instância da Ananta neste compositor.")
        require(all((HERE/name).is_file() for name in ("shell.qml","adapters/hyprland/DailyShortcuts.qml",
                "adapters/hyprland/DailyTray.qml","adapters/hyprland/DailyLink.qml","daily_logind.py","settings.qml","welcome.qml")),
                "A instalação está incompleta.")
        self.lock.verify(self.peer)

    def stop_original(self):
        if self.old_pid is not None:
            pid=self.old_pid
            with os.fdopen(os.pidfd_open(pid),"rb",buffering=0) as handle:
                require(self.current(OLD)==pid, "O end4 mudou durante a conferência.")
                validate_owners(pid,owners(self.env))
                check_lifetime(self.env,pid)
                self.lock.check_unlocked()
                require(not select_module.select([handle],[],[],0)[0], "O end4 foi encerrado durante a conferência.")
                self.switched=True
                invoke(self.env,_qs_bin(self.env),"kill","--pid",str(pid))
                require(select_module.select([handle],[],[],4)[0],"O end4 não confirmou o encerramento.")
        else:
            self.switched=True
        wait_for(lambda: owners(self.env)==(None,None),3,"Os serviços do end4 não foram liberados.")
        require(not any(i.get("name","").startswith("quickshell:") for i in self.peer.query("globalshortcuts")),
                "Outra shell ainda responde aos atalhos do end4.")

    def call(self,*args):
        return invoke(self.env,_qs_bin(self.env),"ipc","--pid",str(self.child.pid),"call","handoff",*args,timeout=1.6)

    def status(self):
        if not self.child or self.child.poll() is not None:
            return {}
        try:
            data=json.loads(self.call("status"))
            if isinstance(data,dict) and data.get("pid")==self.child.pid:
                return data
        except ERRORS:
            pass
        return {}

    def start_ui(self):
        validate_owners(None,owners(self.env))
        self.env["ANANTA_DAILY_LOCK"]=self.lock.session
        self.child=ui_process(self.env,NAME)
        def ready():
            require(self.child.poll() is None,"A Ananta encerrou durante a inicialização.")
            status=self.status()
            if status.get("ready"):
                self.lock.tick(self.call)
            if not status.get("ready"):
                return False
            roles=owners(self.env)
            for required,owner in zip(("notices","tray"),roles):
                if status.get(required) and owner!=self.child.pid:
                    return False
            return status
        result=wait_for(ready,12,"A Ananta não confirmou o desktop, os atalhos, a bandeja ou as notificações.")
        require(self.current(NAME)==self.child.pid,"Instância inesperada da Ananta.")
        # The old profile dispatches these names and also probes QS via its
        # configured name before running a secondary launcher.
        names={s.get("name") for s in self.peer.query("globalshortcuts")}
        require(all("quickshell:"+n in names for n in ("settingsToggle","overviewClipboardToggle",
                "overviewWorkspacesToggle","sidebarRightToggle","regionScreenshot","sessionToggle")),
                "O Hyprland não confirmou os atalhos essenciais.")
        self.selected=True
        select(self.peer,True)
        return result

    def stop_ui(self):
        if self.child and self.child.poll() is None:
            self.child.terminate()
            try:
                self.child.wait(timeout=4)
            except sp.TimeoutExpired:
                self.child.kill()
                self.child.wait(timeout=2)

    def restore(self):
        if not self.switched:
            return
        self.stop_ui()
        try:
            with exclusive(self.env):
                restore_trial(self.peer,trial_path(self.env))
        except ERRORS:
            # A missing monitor or conflicting editor must never strand the
            # user without the previous UI. Report an incomplete rollback.
            self.return_warning=True
        try:
            if self.selected:
                select(self.peer,False)
            self.peer.apply('if type(__ananta_keybinds_v1)=="table" then '
                            'for _,key in pairs(__ananta_keybinds_v1) do key:remove() end;'
                            '__ananta_keybinds_v1=nil end')
        except ERRORS:
            # Never launch a new shell on a replacement compositor.
            Connection(self.env).call("j/status")
            self.peer.call("j/status")
        previous=self.current(OLD)
        if previous:
            wait_for(lambda: self.current(OLD)==previous and owners(self.env)==(previous,previous),
                     5,"O end4 não retomou os serviços.")
            self.restored=True
            return
        wait_for(lambda: owners(self.env)==(None,None),3,"Outro serviço assumiu a sessão.")
        original=ui_process(self.old_env,OLD)
        wait_for(lambda: self.current(OLD)==original.pid and owners(self.env)==(original.pid,original.pid),
                 10,"O end4 não confirmou o retorno dos serviços.")
        self.restored=True

    def loop(self,server,stream):
        # The monitor is owned by this supervisor, independent of the lifetime
        # of a particular UI. A clean external 'qs kill' is end4's reload key.
        last_restart=0.0
        failures=0
        next_check=time.monotonic()+24
        while not self.stopping:
            self.lock.tick(self.call)
            if self.child.poll() is not None:
                if self.child.returncode or time.monotonic()-last_restart < 12 or self.lock.running:
                    raise Refused("A interface encerrou inesperadamente.")
                last_restart=time.monotonic()
                # The second command in the legacy restart launches a bare
                # Quickshell. Let it release its instance before our -n launch.
                time.sleep(.25)
                wait_for(self.released,4,"O reinício anterior ainda está ativo.")
                self.start_ui()
            if time.monotonic() >= next_check:
                # Only spawn an IPC client if the UI missed two heartbeats.
                # A single slow frame or delayed reload is not a reason to exit.
                next_check=time.monotonic()+4
                report=self.status()
                if report.get("desktop") and report.get("ready"):
                    failures=0
                elif not self.lock.running:
                    failures+=1
                    require(failures<3,"O desktop perdeu a conexão.")
            readable=select_module.select([server,stream.listener,self.lock.monitor.stdout,*stream.channels()],
                                          [],[],.1 if self.lock.running else .4)[0]
            if self.lock.monitor.stdout in readable:
                self.lock.tick(self.call)
            pulse,changed=stream.receive(readable,self.child.pid)
            if pulse:
                failures=0
                next_check=time.monotonic()+24
            if changed:
                select(self.peer,True)
            if server in readable:
                channel,_=server.accept()
                with channel:
                    channel.settimeout(1)
                    try:
                        _,uid,_=struct.unpack("3i",channel.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
                        if uid!=os.getuid():
                            continue
                        request=channel.recv(64)
                        if request==b"estado":
                            data=self.status()
                            reply=b"pronta" if data.get("ready") else b"iniciando"
                        elif request in (b"voltar",b"versao"):
                            if self.lock.running or not can_return(self.status(),self.child.pid):
                                reply=b"ocupada"
                            else:
                                try:
                                    self.lock.check_unlocked()
                                except ERRORS:
                                    channel.send(b"ocupada")
                                    continue
                                if request==b"versao":
                                    channel.send(self.version.encode()+bytes([int(self.hardware)+48]))
                                    continue
                                self.stopping=True
                                try:
                                    self.restore()
                                except ERRORS:
                                    reply=b"falha"
                                else:
                                    reply=b"revisar" if self.return_warning else b"end4"
                        else:
                            reply=b"invalido"
                        channel.send(reply)
                    except (TimeoutError,BrokenPipeError,ConnectionResetError):
                        pass

    def watch(self):
        def stop(*_):
            self.stopping=True
        for sig in (signal.SIGTERM,signal.SIGINT,signal.SIGHUP):
            signal.signal(sig,stop)
        with endpoint(self.env) as server, events(self.env) as stream:
            self.verify()
            try:
                self.lock.start()
                with alias(self.config/NAME,self.env):
                    try:
                        self.stop_original()
                        self.start_ui()
                        print("pronta",flush=True)
                        self.loop(server,stream)
                    finally:
                        if not self.restored:
                            self.restore()
            finally:
                self.lock.close()


class StandaloneSession:
    """Distro-agnostic Hyprland session supervisor without end4-pC or Lua."""

    def __init__(self, source, *, hardware=False):
        self.env = desktop_env(source, hardware=hardware, persistent=True, standalone=True)
        self.version = daily_install.version(HERE.parent)
        self.hardware = hardware
        self.peer = Connection(self.env)
        self.env["ANANTA_HYPRLAND_PROVIDER"] = _detect_provider(self.peer)
        self.lock = SessionLock(self.env)
        self.child = None
        self.stopping = False
        self.recovery = RecoveryState()

    def rows(self):
        result = invoke(self.env, _qs_bin(self.env), "list", "--all", "--json")
        rows = [] if result == "No running instances." else json.loads(result)
        require(isinstance(rows, list) and all(isinstance(r, dict) for r in rows),
                "Não foi possível ler as instâncias do Quickshell.")
        return rows

    def _proven_orphan(self, pid, qs_bin):
        """Only a leftover persistent standalone UI from this exact session."""
        if not quickshell_process(pid, qs_bin=qs_bin):
            return False
        info = _process_stat(pid)
        if info is None:
            return False
        state, ppid = info
        if state in ("Z", "X") or ppid == os.getpid():
            return False
        try:
            if os.getsid(pid) != pid:
                return False
        except OSError:
            return False
        parent_cmd = _parent_cmdline(ppid)
        if parent_cmd is None or b"daily_session.py" in parent_cmd:
            return False
        child = _process_environ(pid)
        if child is None:
            return False
        expected = self.env
        if expected.get("ANANTA_SESSION_ROLE", "attached") != "attached":
            return False
        required = {
            "ANANTA_DAILY": "1",
            "ANANTA_DAILY_STANDALONE": "1",
            "ANANTA_DAILY_PERSISTENT": "1",
            "ANANTA_SESSION_ROLE": "attached",
            "ANANTA_SESSION_BACKEND": expected.get("ANANTA_SESSION_BACKEND", "hyprland"),
            "ANANTA_DESKTOP": "1",
        }
        if any(child.get(key) != value for key, value in required.items()):
            return False
        if any(key in child for key in ("MAFU_NESTED", "JAY_SHELL_SESSION", "WAYLAND_SOCKET",
                                        "ANANTA_GUEST", "QS_CONFIG_PATH", "QS_CONFIG_NAME")):
            return False
        keys = ["HOME", "XDG_RUNTIME_DIR", "WAYLAND_DISPLAY"]
        if required["ANANTA_SESSION_BACKEND"] == "hyprland":
            keys.append("HYPRLAND_INSTANCE_SIGNATURE")
        for key in keys:
            value = expected.get(key)
            if not value or child.get(key) != value:
                return False
        session_pid = expected.get("ANANTA_SESSION_PID")
        if session_pid and child.get("ANANTA_SESSION_PID") != session_pid:
            return False
        return True

    def reap_orphan_ui(self):
        target_config = str(HERE / "shell.qml")
        qs_bin = _qs_bin(self.env)
        try:
            entries = self.rows()
        except ERRORS:
            return
        orphans = []
        for row in entries:
            if row.get("config_path") != target_config:
                continue
            pid = row.get("pid")
            try:
                if pid not in orphans and self._proven_orphan(pid, qs_bin):
                    orphans.append(pid)
            except ERRORS:
                continue
        if not orphans:
            return
        for pid in orphans:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                continue
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if not any(quickshell_process(pid, qs_bin=qs_bin) for pid in orphans):
                break
            time.sleep(0.09)
        else:
            for pid in orphans:
                if quickshell_process(pid, qs_bin=qs_bin):
                    try:
                        os.kill(pid, signal.SIGKILL)
                    except OSError:
                        pass
        orphan_set = set(orphans)
        end = time.monotonic() + 3.0
        while time.monotonic() < end:
            try:
                current_owners = owners(self.env)
            except ERRORS:
                break
            if not any(owner in orphan_set for owner in current_owners):
                break
            time.sleep(0.09)

    def verify(self):
        self.reap_orphan_ui()
        validate_standalone_owners(owners(self.env))
        require(all((HERE / name).is_file() for name in (
            "shell.qml", "adapters/hyprland/DailyShortcuts.qml",
            "adapters/hyprland/DailyTray.qml", "adapters/hyprland/DailyLink.qml",
            "daily_logind.py", "settings.qml", "welcome.qml")),
            "A instalação está incompleta.")
        self.lock.verify(self.peer)

    def call(self, *args):
        return invoke(self.env, _qs_bin(self.env), "ipc", "--pid", str(self.child.pid),
                      "call", "handoff", *args, timeout=1.6)

    def status(self):
        if not self.child or self.child.poll() is not None:
            return {}
        try:
            data = json.loads(self.call("status"))
            if isinstance(data, dict) and data.get("pid") == self.child.pid:
                data["recovery"] = self.recovery.status(time.monotonic())
                return data
        except ERRORS:
            pass
        return {}

    def diagnostics(self):
        data = self.status()
        now = time.monotonic()
        recovery = self.recovery.status(now)
        shell = {'serviceState':recovery['state'], 'restartCount':recovery['restartCount']}
        offset = time.time() - now
        for key in ('lastFailure','nextRetryAt'):
            stamp = recovery[key]
            shell[key] = None if stamp is None else round((stamp+offset)*1000)
        stats = data.get('stats')
        if not isinstance(stats,dict) or stats.get('serviceState') not in (
                'inactive','starting','healthy','waiting','recovering','exhausted'):
            stats = {'serviceState':'unavailable'}
        safe = {'serviceState':stats['serviceState']}
        for key in ('restartCount','lastFailure','nextRetryAt'):
            number = stats.get(key)
            safe[key] = number if type(number) is int and 0 <= number <= 2**53 else None
        return json.dumps(dict(ready=data.get('ready') is True,shell=shell,stats=safe)).encode('ascii')

    def start_ui(self):
        validate_standalone_owners(owners(self.env))
        self.env["ANANTA_DAILY_LOCK"] = self.lock.session
        self.child = standalone_ui_process(self.env)

        def ready():
            require(self.child.poll() is None, "A Ananta encerrou durante a inicialização.")
            status = self.status()
            if status.get("ready"):
                self.lock.tick(self.call)
            if not status.get("ready"):
                return False
            roles = owners(self.env)
            for required, owner in zip(("notices", "tray"), roles):
                if status.get(required) and owner != self.child.pid:
                    return False
            return status

        result = wait_for(ready, 12, "A Ananta não confirmou o desktop, os atalhos, a bandeja ou as notificações.")
        self.recovery.ready(time.monotonic())
        return result

    def stop_ui(self):
        if self.child and self.child.poll() is None:
            self.child.terminate()
            try:
                self.child.wait(timeout=4)
            except sp.TimeoutExpired:
                self.child.kill()
                self.child.wait(timeout=2)

    def loop(self, server, stream):
        failures = 0
        next_check = time.monotonic() + 24
        retry_at = None
        while not self.stopping:
            self.lock.tick(self.call)
            down = self.child.poll() is not None
            if down:
                # Keep servicing the locker and control socket throughout backoff.
                if retry_at is None:
                    retry = self.recovery.failure(time.monotonic())
                    retry_at = retry['next_retry_at'] if retry else float('inf')
                if not self.lock.running:
                    if retry_at == float('inf'):
                        raise RecoveryExhausted('Três reinícios falharam; recuperação interrompida.')
                    if time.monotonic() >= retry_at:
                        self.start_ui()
                        retry_at = None
                        failures = 0
                        next_check = time.monotonic() + 24
                        continue
            elif time.monotonic() >= next_check:
                next_check = time.monotonic() + 4
                report = self.status()
                if report.get("desktop") and report.get("ready"):
                    self.recovery.confirm_stable(time.monotonic())
                    failures = 0
                elif not self.lock.running:
                    failures += 1
                    require(failures < 3, "O desktop perdeu a conexão.")
            monitor = self.lock.monitor.stdout if self.lock.monitor else None
            readable = select_module.select(
                [server, stream.listener, *([monitor] if monitor else []), *stream.channels()],
                [], [], .1 if down or self.lock.running else .4,
            )[0]
            if monitor in readable:
                self.lock.tick(self.call)
            pulse, _changed = stream.receive(readable, self.child.pid)
            if pulse and not down:
                self.recovery.confirm_stable(time.monotonic())
                failures = 0
                next_check = time.monotonic() + 24
            if server in readable:
                channel, _ = server.accept()
                with channel:
                    channel.settimeout(1)
                    try:
                        _, uid, _ = struct.unpack("3i", channel.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
                        if uid != os.getuid():
                            continue
                        request = channel.recv(64)
                        if request == b"diagnostics":
                            reply = self.diagnostics()
                        elif request == b"estado":
                            data = self.status()
                            reply = b"pronta" if data.get("ready") else b"iniciando"
                        elif down:
                            reply = b"ocupada"
                        elif request.startswith(b"action:") and self.env.get("ANANTA_SESSION_BACKEND") in ("niri", "mangowc", "labwc"):
                            action = request[7:]
                            if self.lock.running or action not in (b"menu", b"controls", b"notices", b"settings", b"compositor", b"power-menu", b"lock", b"windows", b"dashboard", b"clipboard"):
                                reply = b"invalido"
                            else:
                                try:
                                    reply = b"ok" if self.call("action", action.decode()) == "true" else b"ocupada"
                                except ERRORS:
                                    reply = b"ocupada"
                        elif request in (b"voltar", b"parar", b"versao"):
                            if self.lock.running or not can_return(self.status(), self.child.pid):
                                reply = b"ocupada"
                            else:
                                try:
                                    self.lock.check_unlocked()
                                except ERRORS:
                                    channel.send(b"ocupada")
                                    continue
                                if request == b"versao":
                                    channel.send(b"standalone:" + self.version.encode() + bytes([int(self.hardware) + 48]))
                                    continue
                                self.stopping = True
                                self.stop_ui()
                                reply = b"parada"
                        else:
                            reply = b"invalido"
                        channel.send(reply)
                    except (TimeoutError, BrokenPipeError, ConnectionResetError):
                        pass

    def watch(self):
        def stop(*_):
            self.stopping = True
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            signal.signal(sig, stop)
        with endpoint(self.env) as server, events(self.env) as stream:
            self.verify()
            session_services.bootstrap_desktop_services(self.env)
            try:
                self.lock.start()
                try:
                    self.start_ui()
                    print("pronta", flush=True)
                    self.loop(server, stream)
                finally:
                    self.stop_ui()
            finally:
                self.lock.close()


class EventStream:
    """Accept tiny notifications only from our own current Quickshell PID."""
    def __init__(self,listener):
        self.listener=listener
        self.ui=None
        self.pid=None

    def channels(self):
        return (self.ui,) if self.ui else ()

    def close(self):
        if self.ui:
            self.ui.close()
            self.ui=None
            self.pid=None

    def receive(self,readable,pid):
        if self.pid!=pid:
            self.close()
        if self.listener in readable:
            conn,_=self.listener.accept()
            peer=struct.unpack("3i",conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
            if peer[:2]==(pid,os.getuid()):
                self.close()
                self.ui,self.pid=conn,pid
            else:
                conn.close()
        if self.ui and self.ui in readable:
            try:
                data=self.ui.recv(256)
            except ConnectionResetError:
                data=b""
            if data and not data.strip(b"pc"):
                return True,b"c" in data
            self.close()
        return False,False


@contextmanager
def events(env):
    with tempfile.TemporaryDirectory(prefix="ananta-daily-",dir=env["XDG_RUNTIME_DIR"]) as folder:
        path=str(Path(folder)/"events")
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as listener:
            listener.bind(path)
            listener.listen(4)
            stream=EventStream(listener)
            env["ANANTA_DAILY_EVENTS"]=path
            try:
                yield stream
            finally:
                stream.close()
                env.pop("ANANTA_DAILY_EVENTS",None)


def address(env):
    runtime=Path(env["XDG_RUNTIME_DIR"])
    if env.get("ANANTA_SESSION_BACKEND") in ("niri", "mangowc", "labwc"):
        key = ":".join(env[k] for k in ("ANANTA_SESSION_BACKEND", "WAYLAND_DISPLAY", "ANANTA_SESSION_PID"))
    else:
        key = env["HYPRLAND_INSTANCE_SIGNATURE"]
    token=hashlib.sha256(key.encode()).hexdigest()[:16]
    return runtime/f"ananta-daily-{token}.sock"


@contextmanager
def endpoint(env):
    path=address(env)
    with os.fdopen(os.open(path.with_suffix(".lock"),os.O_CREAT|os.O_NOFOLLOW|os.O_RDWR|os.O_NONBLOCK,
                           0o600),"r+b") as guard, socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET) as server:
        try:
            fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refused("A troca já está ativa nesta sessão.") from None
        if os.path.lexists(path):
            old=path.lstat()
            require(stat.S_ISSOCK(old.st_mode) and old.st_uid==os.getuid(),"Canal ocupado.")
            path.unlink()
        server.bind(str(path))
        node=path.lstat()
        try:
            server.listen(4)
            yield server
        finally:
            if path.is_socket() and os.path.samestat(path.lstat(),node):
                path.unlink()


def _cleanup_stale_endpoint(path: Path) -> bool:
    """Remove a dead user-owned control socket only when its lock is free and connect is refused."""
    try:
        sock_info = path.lstat()
    except OSError:
        return False
    if not stat.S_ISSOCK(sock_info.st_mode) or sock_info.st_uid != os.getuid():
        return False
    lock_path = path.with_suffix(".lock")
    lock_fd = None
    try:
        try:
            lock_info = lock_path.lstat()
        except FileNotFoundError:
            lock_info = None
        if lock_info is not None:
            if not stat.S_ISREG(lock_info.st_mode) or lock_info.st_uid != os.getuid():
                return False
            lock_fd = os.open(lock_path, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return False
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as probe:
            probe.settimeout(1.0)
            try:
                probe.connect(str(path))
                return False
            except ConnectionRefusedError:
                pass
            except OSError:
                return False
        if path.is_socket() and os.path.samestat(path.lstat(), sock_info):
            path.unlink()
        if lock_fd is not None and lock_path.is_file():
            try:
                if os.path.samestat(lock_path.lstat(), os.fstat(lock_fd)):
                    lock_path.unlink()
            except OSError:
                pass
        return True
    except OSError:
        return False
    finally:
        if lock_fd is not None:
            os.close(lock_fd)


def control(env,command):
    with socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET) as sock:
        sock.settimeout(22)
        sock.connect(str(address(env)))
        _,uid,_=struct.unpack("3i",sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
        require(uid==os.getuid(),"Supervisor incorreto.")
        sock.send(command.encode())
        return sock.recv(1024 if command=='diagnostics' else 128).decode("ascii")


def supervisor_command(source, hardware, subcommand="_watch"):
    python_bin = binaries.resolve_python() or "/usr/bin/python3"
    command = [python_bin, "-ISB", str(HERE / "daily_session.py"), subcommand] + (
        ["--brilho"] if hardware else []
    )
    runtime = source.get("XDG_RUNTIME_DIR", "")
    systemd_run = binaries.resolve("systemd-run")
    if not systemd_run and os.access("/usr/bin/systemd-run", os.X_OK):
        systemd_run = "/usr/bin/systemd-run"
    if (runtime and os.path.isabs(runtime) and systemd_run and os.access(systemd_run, os.X_OK)
            and not any(k in source for k in ("MAFU_NESTED", "ANANTA_GUEST", "WAYLAND_SOCKET"))):
        private = Path(runtime) / "systemd" / "private"
        try:
            info = private.lstat()
        except OSError:
            info = None
        if info is not None and stat.S_ISSOCK(info.st_mode) and info.st_uid == os.getuid():
            unit = f"ananta-daily-{secrets.token_hex(6)}.scope"
            return [
                systemd_run, "--user", "--scope", "--quiet",
                f"--unit={unit}", "--description=Ananta Hyprland daily supervisor",
                "--", *command,
            ]
    return command


def detached(source,hardware,subcommand="_watch"):
    source = identity.desktop_environment(source)
    proc=sp.Popen(supervisor_command(source,hardware,subcommand=subcommand),env=source,cwd=source["HOME"],
                  stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.DEVNULL,start_new_session=True)
    # One bounded readiness message. There is no background stream or user log.
    with proc.stdout:
        if not select_module.select([proc.stdout],[],[],45)[0]:
            proc.terminate()
            raise Refused("Tempo esgotado. Confira o estado antes de tentar de novo.")
        answer=proc.stdout.readline(1024).decode().strip()
        if answer=="pronta":
            return
        raise Refused(answer or "O supervisor não conseguiu iniciar a troca.")


def main(argv):
    os.umask(0o077)
    allowed_cmds = ("testar","estado","voltar","verificar","fixar","desfazer","servir","_watch","_login","_session")
    diagnostics = argv == ['estado','--json']
    if diagnostics:
        argv = ['estado']
    brilho_cmds = ("testar","servir","_watch","_login","_session")
    if not argv or argv[0] not in allowed_cmds or (
            argv[1:] and (argv[1:]!=["--brilho"] or argv[0] not in brilho_cmds)):
        print("Uso: ananta-hyprland check | try [--brightness] | start [--brightness] | status | stop | enable | disable")
        return 2
    command=argv[0]
    hw="--brilho" in argv
    if command=="desfazer":
        require(os.getuid()!=0 and not any(k in os.environ for k in ("MAFU_NESTED","ANANTA_GUEST","WAYLAND_SOCKET")),
                "Use a sua conta local para restaurar a entrada.")
        legacy_present=daily_install.legacy_managed(os.environ)
        standalone_changed=daily_install.disable_standalone(os.environ)
        legacy_changed=daily_install.disable(os.environ) if legacy_present else False
        if legacy_changed and not standalone_changed:
            print("O próximo login usará o end4. A sessão atual continua aberta.")
        elif standalone_changed:
            print("Inicialização da Ananta removida. A sessão atual continua aberta.")
        elif legacy_present:
            print("O end4 já está selecionado para o próximo login.")
        else:
            print("A inicialização da Ananta já está desativada.")
    elif command in ("estado","voltar","fixar"):
        env=desktop_env(os.environ, standalone=True)
        try:
            reply=control(env,"diagnostics" if diagnostics else "versao" if command=="fixar" else command)
        except ConnectionRefusedError:
            if command=="voltar":
                _cleanup_stale_endpoint(address(env))
            raise Refused("A Ananta não está em execução nesta sessão.") from None
        except FileNotFoundError:
            raise Refused("A Ananta não está em execução nesta sessão.") from None
        if diagnostics:
            require(reply.startswith('{'),"O supervisor atual não oferece diagnóstico JSON.")
            print(reply)
            return 0
        if reply=="ocupada":
            raise Refused("A Ananta está ocupada. Aguarde as operações em andamento, desbloqueie a tela "
                          "se necessário e salve os rascunhos antes de tentar de novo.")
        if command=="fixar":
            if reply.startswith("standalone:"):
                payload=reply[len("standalone:"):]
                require(len(payload)==65 and payload[-1] in "01","A versão em teste não foi confirmada.")
                ver,hw_flag=payload[:64],payload[-1]=="1"
                configured = daily_install.enable_standalone(env, HERE.parent, ver, hardware=hw_flag)
                if configured:
                    print(f"Início da Ananta configurado em {configured}.")
                else:
                    print("Serviço habilitado para sessões Hyprland que iniciam graphical-session.target. "
                          "Sem esse alvo, inicie ananta-hyprland start com o compositor.")
                print("Para remover o início automático, use ananta-hyprland disable.")
                return 0
            require(len(reply)==65 and reply[-1] in "01","A versão em teste não foi confirmada.")
            daily_install.enable(env,HERE.parent,reply[:64],reply[-1]=="1")
            print("Ananta definida para o próximo login. Para desfazer, use ananta-hyprland disable")
            return 0
        if reply=="revisar":
            raise Refused("O end4 voltou. Confira as alterações do Hyprland que não puderam ser restauradas.")
        require(reply in ("pronta","iniciando","end4","parada"),"A volta não foi confirmada.")
        print({"pronta":"Ananta ativa.","iniciando":"A Ananta está iniciando.",
               "end4":"O end4 voltou e recuperou a bandeja e as notificações.",
               "parada":"Ananta encerrada."}[reply])
    elif command=="testar":
        detached(os.environ,hw,subcommand="_watch")
        print("Ananta ativa. Para voltar, use ananta-hyprland stop")
    elif command=="servir":
        detached(os.environ,hw,subcommand="_session")
        print("Ananta ativa em modo independente. Para encerrar, use ananta-hyprland stop")
    elif command=="_session":
        task=StandaloneSession(os.environ,hardware=hw)
        try:
            task.watch()
        except RecoveryExhausted as error:
            print(error, flush=True)
            return 75
    else:
        task=Handoff(os.environ,hardware=hw,login=command=="_login")
        if command=="verificar":
            task.verify()
            print("Hyprland, end4, bloqueador, bandeja e notificações conferidos. Sessão intacta.")
        else:
            try:
                task.watch()
            except ERRORS as error:
                if task.restored:
                    # The login command already has "|| exec qs ...". If
                    # rollback succeeded, a failure exit would start it twice.
                    if command=="_login":
                        return 0
                    raise Refused(("Falha na troca. " if not isinstance(error,Refused) else str(error)+" ")
                                  + "O end4 voltou.") from None
                raise
    return 0


if __name__=="__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except ERRORS as error:
        print(str(error) if isinstance(error,(Refused,daily_install.Conflict)) else
              "Não foi possível confirmar a sessão, o bloqueio ou os serviços do desktop.",flush=True)
        sys.exit(1)
