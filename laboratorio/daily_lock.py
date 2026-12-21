"""Forward the active login's Lock signal to the installed external locker.

This process never handles a password or claims that starting a process is
confirmation of a Wayland lock. The locker outlives both shell processes.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import select
import subprocess as sp
import sys
import time

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import binaries


class SessionLock:
    locker_name = "hyprlock"
    def __init__(self, env):
        self.env=env
        self.session=env.get("XDG_SESSION_ID","")
        self.system={"PATH":binaries.trusted_path() or "/usr/bin:/bin","LC_ALL":"C","HOME":"/nonexistent"}
        self.busctl_bin=binaries.resolve("busctl")
        self.loginctl_bin=binaries.resolve("loginctl")
        self.hyprlock_bin=binaries.resolve(self.locker_name)
        self.python_bin=binaries.resolve_python()
        self.path=""
        self.monitor=None
        self.locker=None
        self.buffer=b""
        self.pending=False
        self.running=False
        self.watching=False
        self.sleep_pending=False
        self.confirmed=False
        self.notified=False
        self.confirmed_notified=False
        self.peer=None

    def _busctl(self):
        binary = self.busctl_bin or binaries.resolve("busctl")
        if not binary:
            raise RuntimeError("Falta o bloqueador ou a sessão local.")
        self.busctl_bin = binary
        return binary

    def read(self,*args):
        return sp.check_output(args,env=self.system,timeout=2,stdin=sp.DEVNULL,
                               stderr=sp.DEVNULL,text=True).strip()

    def check_unlocked(self):
        if self.monitor:
            self.drain()
        if self.pending or self.running or self.sleep_pending or self.compositor_locked():
            raise RuntimeError("Bloqueio em andamento.")
        # Validate typed properties on the exact login1 object monitored below.
        # loginctl's formatted output varies by systemd version and locale.
        answer=self.read(self._busctl(),"--system","--auto-start=no","--timeout=1s",
            "get-property","org.freedesktop.login1",self.path,"org.freedesktop.login1.Session",
            "User","Active","LockedHint","Type","Remote")
        rows=answer.splitlines()
        if (len(rows)!=5 or not re.fullmatch(r'\(uo\) '+str(os.getuid())+
                r' "/org/freedesktop/login1/user/[a-zA-Z0-9_]+"',rows[0]) or
                rows[1]!="b true" or rows[2]!="b false" or
                rows[3] not in ('s "wayland"','s "tty"') or rows[4]!="b false"):
            raise RuntimeError("A sessão local precisa estar ativa e desbloqueada.")
        for item in Path("/proc").iterdir():
            if not item.name.isdigit():
                continue
            try:
                if item.stat().st_uid==os.getuid() and (item/"comm").read_bytes().strip() in (
                        b"hyprlock",b"swaylock",b"gtklock",b"waylock"):
                    raise RuntimeError("Outro bloqueador está ativo.")
            except OSError:
                continue

    def compositor_locked(self):
        state=self.peer.query("locked")
        if not isinstance(state,dict) or type(state.get("locked")) is not bool:
            raise RuntimeError("O compositor não informou o estado do bloqueio.")
        return state["locked"]

    def verify(self,peer):
        self.peer=peer
        self.loginctl_bin=binaries.resolve("loginctl")
        self.hyprlock_bin=binaries.resolve(self.locker_name)
        self.busctl_bin=binaries.resolve("busctl")
        self.python_bin=binaries.resolve_python()
        if not all((self.loginctl_bin,self.hyprlock_bin,self.busctl_bin,self.python_bin)):
            raise RuntimeError("Falta o bloqueador ou a sessão local.")
        # Shells started by a user service may not inherit XDG_SESSION_ID.
        # Prefer the compositor's login object to an inherited terminal ID.
        args=(self.busctl_bin,"--system","--auto-start=no","--timeout=1s",
              "call","org.freedesktop.login1","/org/freedesktop/login1","org.freedesktop.login1.Manager")
        try:
            answer=self.read(*args,"GetSessionByPID","u",str(peer.pid))
        except sp.CalledProcessError:
            if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}",self.session):
                raise RuntimeError("Falta o identificador da sessão local.") from None
            answer=self.read(*args,"GetSession","s",self.session)
        result=re.fullmatch(r'o "(/org/freedesktop/login1/session/[a-zA-Z0-9_]+)"',answer)
        if not result:
            raise RuntimeError("Sessão ausente no logind.")
        self.path=result[1]
        key=self.read(self.busctl_bin,"--system","--auto-start=no","--timeout=1s",
                      "get-property","org.freedesktop.login1",self.path,"org.freedesktop.login1.Session","Id")
        current=re.fullmatch(r's "([a-zA-Z0-9][a-zA-Z0-9_-]{0,63})"',key)
        if not current or (self.session and self.session!=current[1]):
            raise RuntimeError("O identificador do login diverge do compositor.")
        self.session=current[1]
        self.check_unlocked()

    def start(self):
        python_bin=self.python_bin or binaries.resolve_python()
        if not python_bin:
            raise RuntimeError("Falta o bloqueador ou a sessão local.")
        self.monitor=sp.Popen([python_bin,"-IBu",str(Path(__file__).with_name("daily_logind.py")),self.path],
            env=dict(self.system,ANANTA_LOGIND_PARENT=str(os.getpid())),
            stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.DEVNULL,bufsize=0)
        end=time.monotonic()+3
        while not self.watching and time.monotonic()<end:
            self.drain(.15)
        if not self.watching or self.pending:
            raise RuntimeError("Não foi possível acompanhar o bloqueio da sessão.")

    def drain(self,timeout=0):
        fd=self.monitor.stdout
        if self.monitor.poll() is not None:
            raise RuntimeError("O monitor do logind encerrou.")
        if not select.select([fd],[],[],timeout)[0]:
            return
        chunk=os.read(fd.fileno(),8192)
        if not chunk or len(self.buffer)>65536:
            raise RuntimeError("O monitor do logind perdeu o canal.")
        self.buffer+=chunk
        while b"\n" in self.buffer:
            line,self.buffer=self.buffer.split(b"\n",1)
            if line==b"ready":
                self.watching=True
            elif line in (b"lock",b"sleep"):
                self.pending=True
                if line==b"sleep":
                    self.sleep_pending=True
            elif line==b"awake":
                self.sleep_pending=False
            else:
                raise RuntimeError("Resposta inesperada do logind.")

    def spawn_locker(self):
        hyprlock=self.hyprlock_bin or binaries.resolve("hyprlock")
        if not hyprlock:
            raise RuntimeError("Bloqueador hyprlock ausente.")
        config=Path(self.env.get("XDG_CONFIG_HOME") or Path(self.env["HOME"])/".config")/"hypr/hyprlock.conf"
        command=[hyprlock]
        if not config.is_file() and Path("/usr/share/hypr/hyprlock.conf").is_file():
            command+=["--config","/usr/share/hypr/hyprlock.conf"]
        return sp.Popen(command,env=self.env,cwd=self.env["HOME"],
                        stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL,start_new_session=True)

    def tick(self,notify):
        self.drain()
        def tell(*args):
            try:
                notify(*args)
                return True
            except (OSError,ValueError,RuntimeError,sp.SubprocessError):
                # The lock must also work while the shell is restarting.
                return False
        if self.pending:
            self.pending=False
            if not self.running:
                self.confirmed=self.compositor_locked()
                self.locker=None if self.confirmed else self.spawn_locker()
                self.running=True
                self.notified=False
                self.confirmed_notified=False
        if self.running:
            if not self.notified:
                self.notified=tell("privacy","true")
            external_done=self.locker is None or self.locker.poll() is not None
            if not self.confirmed or self.sleep_pending or external_done:
                locked=self.compositor_locked()
                if locked:
                    self.confirmed=True
                    if not self.confirmed_notified:
                        self.confirmed_notified=tell("lockConfirmed","true")
                    if self.sleep_pending:
                        self.monitor.stdin.write(b"1")
                        self.sleep_pending=False
                elif external_done:
                    self.running=False
                    self.notified=False
                    self.confirmed_notified=False
                    tell("privacy","false")
                    if not self.confirmed or (self.locker and self.locker.returncode):
                        tell("lockFailed")

    def close(self):
        if self.monitor:
            self.monitor.stdin.close()
            try:
                self.monitor.wait(timeout=2)
            except sp.TimeoutExpired:
                self.monitor.kill()
                self.monitor.wait()
            self.monitor.stdout.close()
