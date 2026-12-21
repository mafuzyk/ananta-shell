"""User-session entry point for the Wayland compositors without Hyprland IPC."""
from __future__ import annotations

import os
from pathlib import Path
import select
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import binaries
import daily_session as daily
import session_identity as identity
import user_install
from daily_lock import SessionLock


def environment(source, backend):
    daily.require(os.getuid() != 0 and backend in user_install.PORTABLE and not any(
        key in source for key in ("MAFU_NESTED", "WAYLAND_SOCKET", "ANANTA_GUEST", "JAY_SHELL_SESSION",
                                  "ANANTA_LAB_PIN", "QS_MANIFEST", "QS_CONFIG_PATH", "QS_CONFIG_NAME")),
        "É necessária uma sessão Wayland local.")
    clean = {k: v for k, v in identity.desktop_environment(source).items()
             if not k.startswith("ANANTA_") and k != "qsConfig"}
    env = identity.portable_desktop(clean, backend)
    env.update(ANANTA_DAILY_PERSISTENT="1", ANANTA_DAILY_STANDALONE="1", PYTHONDONTWRITEBYTECODE="1",
               XDG_CURRENT_DESKTOP="mango" if backend == "mangowc" else backend)
    env.update(binaries.resolve_env_map())
    daily.ensure_flatpak_data_dirs(env)
    return env


class WaylandLock(SessionLock):
    """swaylock writes a newline only once the compositor has secured the session."""
    locker_name = "swaylock"
    ready_fd = None

    def spawn_locker(self):
        read, write = os.pipe2(os.O_CLOEXEC)
        try:
            process = sp.Popen([self.hyprlock_bin, "--ready-fd", str(write)], env=self.env,
                               pass_fds=(write,), cwd=self.env["HOME"], start_new_session=True,
                               stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
        except BaseException:
            os.close(read)
            raise
        finally:
            os.close(write)
        self.ready_fd = read
        return process

    def compositor_locked(self):
        live = self.locker is not None and self.locker.poll() is None
        if self.ready_fd is not None and (not live or select.select([self.ready_fd], [], [], 0)[0]):
            try:
                return live and os.read(self.ready_fd, 1) == b"\n"
            finally:
                os.close(self.ready_fd)
                self.ready_fd = None
        return live and self.confirmed

    def close(self):
        if self.ready_fd is not None:
            os.close(self.ready_fd)
            self.ready_fd = None
        super().close()


class DisplayOnly:
    """Private runtime directory without a login: no lock or power capability."""
    monitor = None
    session = ""
    running = False

    def tick(self, notify):
        pass

    def check_unlocked(self):
        pass


class PortableSession(daily.StandaloneSession):
    def __init__(self, env):
        self.env = env
        self.version = daily.daily_install.version(HERE.parent)
        self.pid = int(env["ANANTA_SESSION_PID"])
        self.hardware = self.stopping = False
        self.child = None
        self.recovery = daily.RecoveryState()
        self.lock = WaylandLock(env) if env.get("XDG_SESSION_ID") or env["XDG_RUNTIME_DIR"] == f"/run/user/{os.getuid()}" else DisplayOnly()

    def verify(self):
        self.reap_orphan_ui()
        daily.validate_standalone_owners(daily.owners(self.env))
        if isinstance(self.lock, WaylandLock):
            self.lock.verify(self)

    def watch(self):
        if isinstance(self.lock, WaylandLock):
            return super().watch()
        with daily.endpoint(self.env) as server, daily.events(self.env) as stream:
            self.verify()
            try:
                self.start_ui()
                print("pronta", flush=True)
                self.loop(server, stream)
            finally:
                self.stop_ui()


def start(backend):
    proc = sp.Popen([sys.executable, "-ISB", str(HERE / "portable_session.py"), backend, "_watch"],
                    stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.DEVNULL, start_new_session=True)
    with proc.stdout:
        if not select.select([proc.stdout], [], [], 35)[0]:
            proc.terminate()
            raise daily.Refused("Tempo esgotado ao iniciar a sessão.")
        answer = proc.stdout.readline(1024).decode().strip()
        daily.require(answer == "pronta", answer or "O supervisor não iniciou.")


def main(argv):
    os.umask(0o077)
    if len(argv) < 2 or argv[0] not in user_install.PORTABLE:
        return 2
    backend, command, *args = argv
    command = {"servir":"start", "estado":"status", "voltar":"stop", "fixar":"enable",
               "desfazer":"disable", "reparar":"repair", "personalizar":"settings"}.get(command, command)
    diagnostics = command == 'status' and args == ['--json']
    if not diagnostics and len(args) != int(command == "action"):
        return 2
    if command in ("enable", "disable", "repair"):
        print(user_install.configure_portable(os.environ, backend, enable=command != "disable"))
        return 0
    if command == "start":
        start(backend)
        print(f"Ananta · {backend}")
        return 0
    env = environment(os.environ, backend)
    if command == "_watch":
        PortableSession(env).watch()
        return 0
    if command == "settings":
        command, args = "action", ["settings"]
    if command == "action":
        if not args[0].isascii() or len(args[0]) > 24:
            return 2
        request = "action:" + args[0]
    elif command in ("status", "stop"):
        request = "estado" if command == "status" else "voltar"
    else:
        return 2
    if diagnostics:
        reply = daily.control(env, 'diagnostics')
        daily.require(reply.startswith('{'), 'O supervisor atual não oferece diagnóstico JSON.')
        print(reply)
        return 0
    reply = daily.control(env, request)
    print(reply)
    return 0 if reply in ("pronta", "parada", "ok") else 1


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except daily.ERRORS as error:
        print(f"Ananta: {error}", file=sys.stdout if sys.argv[-1] == "_watch" else sys.stderr, flush=True)
        sys.exit(1)
