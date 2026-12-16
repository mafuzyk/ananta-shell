"""Compilação isolada, gate e eventos com peer Wayland fictício para idle_watch.c.

O binário é compilado em um diretório descartável em /tmp com as mesmas flags do
session_tools.build() e sempre executado com XDG_RUNTIME_DIR/WAYLAND_DISPLAY
isolados em /tmp. Nenhum teste conversa com compositor real, sessão do usuário,
GUI, D-Bus, rede ou hardware.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import queue
import select
import shlex
import shutil
import signal
import socket
import struct
import subprocess
import tempfile
import threading
import time
import unittest

LAB = Path(__file__).resolve().parents[1]
SOURCE = LAB / "idle_watch.c"
PROTOCOL_XML = Path("/usr/share/wayland-protocols/staging/ext-idle-notify/ext-idle-notify-v1.xml")
POWER_XML = LAB / "protocols" / "wlr-output-power-management-unstable-v1.xml"
TOOL_PATH = "/usr/bin:/bin"
STATE: dict[str, object] = {}

KINDS = ("dim", "lock", "sleep", "off")


def wl_str(text: str) -> bytes:
    raw = text.encode("utf-8") + b"\x00"
    pad = (-len(raw)) % 4
    return struct.pack("=I", len(raw)) + raw + (b"\x00" * pad)


def read_str(payload: bytes, offset: int) -> tuple[str, int]:
    (length,) = struct.unpack_from("=I", payload, offset)
    offset += 4
    raw = payload[offset:offset + length]
    text = raw[:-1].decode("utf-8") if length > 0 else ""
    offset += length + ((-length) % 4)
    return text, offset


def wl_msg(obj_id: int, opcode: int, payload: bytes = b"") -> bytes:
    size = 8 + len(payload)
    return struct.pack("=II", obj_id, (size << 16) | opcode) + payload


class FakeWaylandServer:
    """Servidor Wayland mínimo em socket Unix em /tmp simulando ext_idle_notifier_v1."""

    def __init__(
        self,
        sock_path: Path,
        *,
        advertise_manager: bool = True,
        manager_version: int = 2,
        manager_count: int = 1,
        seats: list[dict] | None = None,
        extra_globals: list[tuple[str, int]] | None = None,
        close_immediately: bool = False,
        stall_forever: bool = False,
        close_on_notification: bool = False,
        auto_idle_on_create: bool = False,
        stale_idled_on_destroy: bool = False,
        display_error_on: str | None = None,
        display_error_code: int = 0,
        advertise_power: bool = False,
        power_version: int = 1,
        power_count: int = 1,
        outputs: list[dict] | None = None,
        fail_power_set: bool = False,
    ) -> None:
        self.sock_path = sock_path
        self.advertise_manager = advertise_manager
        self.manager_version = manager_version
        self.manager_count = manager_count if advertise_manager else 0
        self.seats = list(seats) if seats is not None else [{"version": 5}]
        self.extra_globals = list(extra_globals or [])
        self.close_immediately = close_immediately
        self.stall_forever = stall_forever
        self.close_on_notification = close_on_notification
        self.auto_idle_on_create = auto_idle_on_create
        self.stale_idled_on_destroy = stale_idled_on_destroy
        self.display_error_on = display_error_on
        self.display_error_code = display_error_code
        self.power_count = power_count if advertise_power else 0
        self.power_version = power_version
        self.outputs = [dict(output) for output in (outputs or [])]
        self.fail_power_set = fail_power_set
        self.power_objects: list[dict] = []
        self.registry_id: int | None = None

        self.globals_list: list[tuple[int, str, int]] = []
        next_name = 1
        for _ in range(self.manager_count):
            self.globals_list.append((next_name, "ext_idle_notifier_v1", manager_version))
            next_name += 1
        for seat in self.seats:
            self.globals_list.append((next_name, "wl_seat", seat.get("version", 5)))
            next_name += 1
        for _ in range(self.power_count):
            self.globals_list.append((next_name, "zwlr_output_power_manager_v1", power_version))
            next_name += 1
        for output in self.outputs:
            self.globals_list.append((next_name, "wl_output", output.get("version", 4)))
            output["global"] = next_name
            output.setdefault("mode", 1)
            next_name += 1
        for iface, version in self.extra_globals:
            self.globals_list.append((next_name, iface, version))
            next_name += 1

        self.requests: list[tuple] = []
        self.binds: list[dict] = []
        self.notifications: list[dict] = []
        self.errors: list[str] = []
        self._stop = threading.Event()
        self._send_lock = threading.Lock()
        self._conn: socket.socket | None = None
        self._server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        if sock_path.exists():
            sock_path.unlink()
        self._server.bind(str(sock_path))
        self._server.listen(4)
        self._server.setblocking(False)
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5)
        try:
            self._server.close()
        except OSError:
            pass
        try:
            if self.sock_path.exists():
                self.sock_path.unlink()
        except OSError:
            pass

    def _send_raw(self, data: bytes) -> bool:
        with self._send_lock:
            conn = self._conn
            if conn is None:
                return False
            view = memoryview(data)
            while view and not self._stop.is_set():
                try:
                    sent = conn.send(view)
                    view = view[sent:]
                except BlockingIOError:
                    try:
                        select.select([], [conn], [], 0.05)
                    except OSError:
                        return False
                except OSError:
                    return False
            return not view

    def send_notification_event(self, notif_id: int, event: str) -> bool:
        opcode = 0 if event == "idled" else 1
        return self._send_raw(wl_msg(notif_id, opcode))

    def send_power_mode(self, power_id: int, mode: int) -> bool:
        """Compositor reports a power mode change for an output power object."""
        return self._send_raw(wl_msg(power_id, 0, struct.pack("=I", mode)))

    def send_power_failed(self, power_id: int) -> bool:
        return self._send_raw(wl_msg(power_id, 1))

    def send_global_remove(self, name: int) -> bool:
        if self.registry_id is None:
            return False
        return self._send_raw(wl_msg(self.registry_id, 1, struct.pack("=I", name)))

    def power_object_for_output(self, output_global: int) -> dict | None:
        for meta in self.power_objects:
            if meta["output_global"] == output_global:
                return meta
        return None

    def _run(self) -> None:
        conn: socket.socket | None = None
        try:
            while not self._stop.is_set():
                try:
                    r, _, _ = select.select([self._server], [], [], 0.05)
                except OSError:
                    return
                if r:
                    conn, _ = self._server.accept()
                    break
            if conn is None:
                return
            self._conn = conn
            if self.close_immediately:
                conn.close()
                self._conn = None
                return
            conn.setblocking(False)
            try:
                self._serve_client(conn)
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
        except Exception as exc:  # pragma: no cover - diagnóstico de teste
            self.errors.append(repr(exc))
        finally:
            self._conn = None
            if conn is not None:
                try:
                    conn.close()
                except OSError:
                    pass

    def _serve_client(self, conn: socket.socket) -> None:
        if self.stall_forever:
            while not self._stop.is_set():
                time.sleep(0.05)
            return

        globals_by_name = {g[0]: g for g in self.globals_list}
        objects: dict[int, tuple[str, dict]] = {1: ("wl_display", {})}
        buf = bytearray()

        def send(data: bytes) -> bool:
            return self._send_raw(data)

        while not self._stop.is_set():
            try:
                r, _, _ = select.select([conn], [], [], 0.05)
            except (OSError, ValueError):
                return
            if not r:
                continue
            try:
                chunk = conn.recv(4096)
            except BlockingIOError:
                continue
            if not chunk:
                return
            buf.extend(chunk)

            while len(buf) >= 8 and not self._stop.is_set():
                obj_id, size_op = struct.unpack_from("=II", buf, 0)
                size = size_op >> 16
                opcode = size_op & 0xFFFF
                if size < 8 or len(buf) < size:
                    break
                payload = bytes(buf[8:size])
                del buf[:size]

                entry = objects.get(obj_id)
                if entry is None:
                    continue
                iface, meta = entry

                if iface == "wl_display":
                    if opcode == 0:  # sync(new_id callback)
                        (cb_id,) = struct.unpack_from("=I", payload, 0)
                        send(wl_msg(cb_id, 0, struct.pack("=I", 0)))
                        send(wl_msg(1, 1, struct.pack("=I", cb_id)))
                    elif opcode == 1:  # get_registry(new_id registry)
                        (reg_id,) = struct.unpack_from("=I", payload, 0)
                        objects[reg_id] = ("wl_registry", {})
                        self.registry_id = reg_id
                        for gname, giface, gver in self.globals_list:
                            send(wl_msg(reg_id, 0, struct.pack("=I", gname) +
                                        wl_str(giface) + struct.pack("=I", gver)))

                elif iface == "wl_registry" and opcode == 0:  # bind
                    (gname,) = struct.unpack_from("=I", payload, 0)
                    giface, off = read_str(payload, 4)
                    gver, new_id = struct.unpack_from("=II", payload, off)
                    ginfo = globals_by_name.get(gname)
                    record = {
                        "name": gname, "interface": giface, "version": gver, "id": new_id,
                    }
                    self.binds.append(record)
                    if ginfo is None:
                        continue
                    _, real_iface, _ = ginfo
                    objects[new_id] = (real_iface, {"id": new_id, "global": gname})
                    if real_iface == "ext_idle_notifier_v1":
                        if self.display_error_on == "bind":
                            send(wl_msg(1, 0, struct.pack("=II", 1, self.display_error_code) +
                                        wl_str("negado pelo peer fictício")))
                    elif real_iface == "wl_seat":
                        # Evento normal de capacidade; o listener do helper é inerte.
                        send(wl_msg(new_id, 0, struct.pack("=I", 0)))
                    elif real_iface == "wl_output":
                        output = next(o for o in self.outputs if o["global"] == gname)
                        objects[new_id] = ("wl_output", {
                            "id": new_id, "global": gname, "mode": output.get("mode", 1),
                        })
                    elif real_iface == "zwlr_output_power_manager_v1":
                        objects[new_id] = ("zwlr_output_power_manager_v1",
                                           {"id": new_id, "global": gname})

                elif iface == "wl_seat":
                    self.requests.append(("seat_request", obj_id, opcode))

                elif iface == "ext_idle_notifier_v1":
                    if opcode == 0:  # destroy
                        self.requests.append(("manager_destroy", obj_id))
                        objects.pop(obj_id, None)
                        send(wl_msg(1, 1, struct.pack("=I", obj_id)))
                    elif opcode in (1, 2):
                        new_id, timeout, seat_id = struct.unpack_from("=III", payload, 0)
                        input_variant = opcode == 2
                        self.requests.append((
                            "get_input_idle_notification" if input_variant else "get_idle_notification",
                            obj_id, new_id, timeout, seat_id,
                        ))
                        nmeta = {
                            "id": new_id, "manager": obj_id, "timeout": timeout,
                            "seat": seat_id, "idle": False, "destroyed": False,
                            "input_variant": input_variant,
                        }
                        self.notifications.append(nmeta)
                        objects[new_id] = ("ext_idle_notification_v1", nmeta)
                        if self.close_on_notification:
                            return
                        if self.display_error_on == "create":
                            send(wl_msg(1, 0, struct.pack("=II", obj_id, self.display_error_code) +
                                        wl_str("negado pelo peer fictício")))
                        elif self.auto_idle_on_create:
                            nmeta["idle"] = True
                            send(wl_msg(new_id, 0))

                elif iface == "ext_idle_notification_v1":
                    if opcode == 0:  # destroy
                        self.requests.append(("destroy", obj_id))
                        meta["destroyed"] = True
                        objects.pop(obj_id, None)
                        if self.stale_idled_on_destroy:
                            # Simula evento já em voo, emitido antes de o servidor
                            # processar o destroy; o cliente precisa descartá-lo.
                            send(wl_msg(obj_id, 0))
                        send(wl_msg(1, 1, struct.pack("=I", obj_id)))

                elif iface == "wl_output":
                    if opcode == 0:  # release (v3+); versão 1 não tem requests
                        self.requests.append(("output_release", obj_id))
                        objects.pop(obj_id, None)
                        send(wl_msg(1, 1, struct.pack("=I", obj_id)))

                elif iface == "zwlr_output_power_manager_v1":
                    if opcode == 0:  # get_output_power(new_id, output)
                        new_id, output_id = struct.unpack_from("=II", payload, 0)
                        output_meta = objects.get(output_id)
                        mode = output_meta[1].get("mode", 1) if output_meta else 1
                        pmeta = {
                            "id": new_id, "manager": obj_id, "output": output_id,
                            "output_global": output_meta[1].get("global") if output_meta else None,
                            "mode": mode, "set_modes": [], "destroyed": False,
                            "failed": False,
                        }
                        self.power_objects.append(pmeta)
                        objects[new_id] = ("zwlr_output_power_v1", pmeta)
                        self.requests.append(("get_output_power", obj_id, new_id, output_id))
                        send(wl_msg(new_id, 0, struct.pack("=I", mode)))
                    elif opcode == 1:  # destroy
                        self.requests.append(("power_manager_destroy", obj_id))
                        objects.pop(obj_id, None)
                        send(wl_msg(1, 1, struct.pack("=I", obj_id)))

                elif iface == "zwlr_output_power_v1":
                    if opcode == 0:  # set_mode(mode)
                        (mode,) = struct.unpack_from("=I", payload, 0)
                        meta["set_modes"].append(mode)
                        self.requests.append(("set_mode", obj_id, mode))
                        if self.fail_power_set:
                            meta["failed"] = True
                            send(wl_msg(obj_id, 1))
                        else:
                            meta["mode"] = mode
                            send(wl_msg(obj_id, 0, struct.pack("=I", mode)))
                    elif opcode == 1:  # destroy
                        self.requests.append(("power_destroy", obj_id))
                        meta["destroyed"] = True
                        objects.pop(obj_id, None)
                        send(wl_msg(1, 1, struct.pack("=I", obj_id)))


class Helper:
    def __init__(self, env: dict[str, str], exe: str | Path | None = None) -> None:
        self.proc = subprocess.Popen(
            [str(exe if exe is not None else STATE["exe"])],
            env=env,
            cwd=str(STATE["tmp"]),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self._lines: queue.Queue[bytes] = queue.Queue()
        self._stderr = bytearray()
        self._out_thread = threading.Thread(target=self._read_stdout, daemon=True)
        self._err_thread = threading.Thread(target=self._read_stderr, daemon=True)
        self._out_thread.start()
        self._err_thread.start()

    def _read_stdout(self) -> None:
        assert self.proc.stdout is not None
        try:
            for raw in self.proc.stdout:
                self._lines.put(raw)
        except (OSError, ValueError):
            pass

    def _read_stderr(self) -> None:
        assert self.proc.stderr is not None
        try:
            data = self.proc.stderr.read()
            self._stderr.extend(data)
        except (OSError, ValueError):
            pass

    def send(self, data: bytes | str) -> None:
        assert self.proc.stdin is not None
        raw = data.encode("utf-8") if isinstance(data, str) else data
        self.proc.stdin.write(raw)
        self.proc.stdin.flush()

    def close_stdin(self) -> None:
        if self.proc.stdin is not None and not self.proc.stdin.closed:
            try:
                self.proc.stdin.close()
            except OSError:
                pass

    def read_raw_line(self, timeout: float = 3.0) -> bytes:
        try:
            return self._lines.get(timeout=timeout)
        except queue.Empty as exc:
            raise AssertionError(
                f"nenhuma linha em {timeout:.1f}s; stderr={bytes(self._stderr)!r}"
            ) from exc

    def read_json(self, timeout: float = 3.0) -> dict:
        raw = self.read_raw_line(timeout)
        if not raw.endswith(b"\n"):
            raise AssertionError(f"linha sem newline: {raw!r}")
        return json.loads(raw.decode("utf-8"))

    def expect_no_line(self, timeout: float = 0.2) -> None:
        try:
            raw = self._lines.get(timeout=timeout)
        except queue.Empty:
            return
        raise AssertionError(f"linha inesperada: {raw!r}; stderr={bytes(self._stderr)!r}")

    def wait(self, timeout: float = 5.0) -> int:
        rc = self.proc.wait(timeout=timeout)
        self._out_thread.join(timeout=2)
        self._err_thread.join(timeout=2)
        return rc

    def rest_raw_lines(self) -> list[bytes]:
        lines: list[bytes] = []
        while True:
            try:
                lines.append(self._lines.get_nowait())
            except queue.Empty:
                return lines

    def rest_json(self) -> list[dict]:
        lines = []
        for raw in self.rest_raw_lines():
            if not raw.endswith(b"\n"):
                raise AssertionError(f"linha sem newline: {raw!r}")
            lines.append(json.loads(raw.decode("utf-8")))
        return lines

    def wait_and_json(self, timeout: float = 5.0) -> tuple[int, list[dict]]:
        rc = self.wait(timeout=timeout)
        return rc, self.rest_json()

    def cleanup(self) -> None:
        self.close_stdin()
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=2)
        self._out_thread.join(timeout=1)
        self._err_thread.join(timeout=1)
        for stream in (self.proc.stdout, self.proc.stderr):
            if stream is not None and not stream.closed:
                try:
                    stream.close()
                except OSError:
                    pass


def clean_env(display: str = "ananta-sem-compositor") -> dict[str, str]:
    tmp = str(STATE["tmp"])
    return {
        "PATH": TOOL_PATH,
        "LC_ALL": "C",
        "TMPDIR": tmp,
        "XDG_RUNTIME_DIR": tmp,
        "WAYLAND_DISPLAY": display,
    }


def jay_env(display: str = "ananta-sem-compositor", *, helper: str | Path | None = None) -> dict[str, str]:
    env = clean_env(display)
    env["JAY_SHELL_SESSION"] = "1"
    env["ANANTA_IDLE_HELPER"] = str(helper if helper is not None else STATE["exe"])
    return env


def hypr_env(display: str = "ananta-sem-compositor", *, helper: str | Path | None = None) -> dict[str, str]:
    env = clean_env(display)
    env["ANANTA_SESSION_BACKEND"] = "hyprland"
    env["ANANTA_SESSION_ROLE"] = "attached"
    env["ANANTA_DESKTOP"] = "1"
    env["ANANTA_IDLE_HELPER"] = str(helper if helper is not None else STATE["exe"])
    return env


def power_env(display: str = "ananta-sem-compositor", *, helper: str | Path | None = None) -> dict[str, str]:
    env = jay_env(display, helper=helper)
    env["ANANTA_IDLE_DPMS"] = "1"
    return env


def merged(env: dict[str, str], overrides: dict[str, str | None]) -> dict[str, str]:
    result = dict(env)
    for key, value in overrides.items():
        if value is None:
            result.pop(key, None)
        else:
            result[key] = value
    return result


def run_sync(args: list[str], env: dict[str, str], timeout: float = 6.0):
    return subprocess.run(
        [str(STATE["exe"]), *args],
        env=env,
        cwd=str(STATE["tmp"]),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def single_json(proc) -> dict:
    lines = proc.stdout.splitlines()
    if len(lines) != 1 or not proc.stdout.endswith("\n"):
        raise AssertionError(f"esperava uma linha JSON, veio {proc.stdout!r}")
    return json.loads(lines[0])


def failed(reason: str) -> dict:
    return {"event": "failed", "reason": reason}


def wait_for(predicate, timeout: float = 3.0, message: str = "condição não atingida") -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError(message)


def setUpModule() -> None:
    for tool in ("wayland-scanner", "cc", "pkg-config"):
        if shutil.which(tool, path=TOOL_PATH) is None:
            raise unittest.SkipTest(f"{tool} indisponível")
    if not SOURCE.is_file():
        raise unittest.SkipTest(f"fonte ausente: {SOURCE}")
    if not PROTOCOL_XML.is_file():
        raise unittest.SkipTest(f"protocolo ausente: {PROTOCOL_XML}")
    if not POWER_XML.is_file():
        raise unittest.SkipTest(f"protocolo ausente: {POWER_XML}")
    root = Path(tempfile.mkdtemp(prefix="ananta-idle-teste-", dir="/tmp"))
    os.chmod(root, 0o700)
    STATE["root"] = root
    STATE["tmp"] = root / "run"
    Path(STATE["tmp"]).mkdir(mode=0o700)
    build_env = {"PATH": TOOL_PATH, "LC_ALL": "C", "TMPDIR": str(root)}
    header = root / "ext-idle-notify-v1-client-protocol.h"
    code = root / "protocol.c"
    exe = root / "ananta-idle"
    power_header = root / "wlr-output-power-management-unstable-v1-client-protocol.h"
    power_code = root / "power-protocol.c"
    power_exe = root / "ananta-idle-power"
    common_flags = [
        "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror",
        "-D_FORTIFY_SOURCE=2", "-fstack-protector-strong", "-I.",
    ]
    try:
        flags_proc = subprocess.run(
            ["pkg-config", "--cflags", "--libs", "wayland-client"],
            cwd=root, env=build_env, check=True, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=20,
        )
        wl_flags = shlex.split(flags_proc.stdout.strip())
        for args in (
            ["wayland-scanner", "client-header", str(PROTOCOL_XML), str(header)],
            ["wayland-scanner", "private-code", str(PROTOCOL_XML), str(code)],
            ["wayland-scanner", "client-header", str(POWER_XML), str(power_header)],
            ["wayland-scanner", "private-code", str(POWER_XML), str(power_code)],
            [
                "cc", *common_flags, str(SOURCE), "protocol.c", *wl_flags,
                "-lm", "-o", str(exe),
            ],
            [
                "cc", *common_flags, "-DANANTA_IDLE_POWER", str(SOURCE), "protocol.c",
                "power-protocol.c", *wl_flags, "-lm", "-o", str(power_exe),
            ],
        ):
            subprocess.run(args, cwd=root, env=build_env, check=True,
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    except Exception:
        shutil.rmtree(root, ignore_errors=True)
        raise
    exe.chmod(0o500)
    power_exe.chmod(0o500)
    STATE["exe"] = exe
    STATE["exe_power"] = power_exe


def tearDownModule() -> None:
    root = STATE.get("root")
    if root is not None:
        shutil.rmtree(root, ignore_errors=True)


class Base(unittest.TestCase):
    _counter = 0

    def start_server(self, **kwargs) -> tuple[FakeWaylandServer, str]:
        Base._counter += 1
        name = f"wayland-ananta-idle-{os.getpid()}-{Base._counter}"
        path = Path(STATE["tmp"]) / name
        server = FakeWaylandServer(path, **kwargs)
        server.start()
        self.addCleanup(server.stop)
        return server, name

    def start_helper(self, env: dict[str, str], exe: str | Path | None = None) -> Helper:
        helper = Helper(env, exe=exe)
        self.addCleanup(helper.cleanup)
        return helper


class GateTests(Base):
    def test_recusa_gate_e_argumentos_antes_de_conectar(self):
        tmp = Path(STATE["tmp"])
        sock_name = "wayland-ananta-idle-negado"
        sock_path = tmp / sock_name
        if sock_path.exists():
            sock_path.unlink()
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(listener.close)
        listener.bind(str(sock_path))
        listener.listen(8)
        listener.setblocking(False)
        self.addCleanup(lambda: sock_path.exists() and sock_path.unlink())

        root = Path(STATE["root"])
        copy = root / "copia-idle"
        if not copy.exists():
            shutil.copy2(STATE["exe"], copy)
            copy.chmod(0o500)
        other_link = root / "atalho-outro"
        if not other_link.exists():
            other_link.symlink_to("/bin/true")

        valid = jay_env(sock_name)
        cases: list[tuple[str, list[str], dict[str, str]]] = []

        def add(label: str, env: dict[str, str], args: list[str] | None = None):
            cases.append((label, args or [], env))

        add("argumento extra", valid, ["extra"])
        add("sem ambiente de gate", clean_env(sock_name))
        add("so JAY", merged(clean_env(sock_name), {"JAY_SHELL_SESSION": "1"}))
        add("so helper", merged(clean_env(sock_name), {"ANANTA_IDLE_HELPER": str(STATE["exe"])}))
        for session in ("0", "true", "", "1 ", "yes", "2"):
            add(f"JAY={session!r}", merged(valid, {"JAY_SHELL_SESSION": session}))
        bad_helpers = (
            "ananta-idle",
            str(STATE["exe"]) + "/",
            "/bin/true",
            str(other_link),
            str(copy),
            str(root / "inexistente"),
            str(tmp),
            "",
            " " + str(STATE["exe"]),
        )
        for value in bad_helpers:
            add(f"helper invalido {value!r}", merged(valid, {"ANANTA_IDLE_HELPER": value}))
        for backend in ("", "outro", "Hyprland", "hyprland"):
            add(
                f"Jay com backend {backend!r}",
                merged(valid, {
                    "ANANTA_SESSION_BACKEND": backend,
                    "ANANTA_SESSION_ROLE": "attached",
                    "ANANTA_DESKTOP": "1",
                }),
            )
        for value in ("", "3", "/tmp/wayland-0"):
            add(f"WAYLAND_SOCKET={value!r}", merged(valid, {"WAYLAND_SOCKET": value}))
        for value in ("", "1", "0"):
            add(f"MAFU_NESTED={value!r}", merged(valid, {"MAFU_NESTED": value}))

        hypr = hypr_env(sock_name)
        add("Hypr sem backend", merged(hypr, {"ANANTA_SESSION_BACKEND": None}))
        for backend in ("", "jay", "Hyprland"):
            add(f"Hypr backend {backend!r}", merged(hypr, {"ANANTA_SESSION_BACKEND": backend}))
        add("Hypr sem role", merged(hypr, {"ANANTA_SESSION_ROLE": None}))
        for role in ("", "lab", "attached "):
            add(f"Hypr role {role!r}", merged(hypr, {"ANANTA_SESSION_ROLE": role}))
        add("Hypr sem desktop", merged(hypr, {"ANANTA_DESKTOP": None}))
        for desktop in ("0", "true", "1 "):
            add(f"Hypr desktop {desktop!r}", merged(hypr, {"ANANTA_DESKTOP": desktop}))
        for jay in ("1", "", "0"):
            add(f"Hypr com JAY={jay!r}", merged(hypr, {"JAY_SHELL_SESSION": jay}))
        add("Hypr sem helper", merged(hypr, {"ANANTA_IDLE_HELPER": None}))
        add("Hypr com MAFU_NESTED", merged(hypr, {"MAFU_NESTED": "1"}))
        add("Hypr com WAYLAND_SOCKET", merged(hypr, {"WAYLAND_SOCKET": ""}))

        for label, args, env in cases:
            with self.subTest(caso=label):
                proc = run_sync(args, env)
                self.assertEqual(proc.returncode, 1, (label, proc.stdout, proc.stderr))
                self.assertEqual(single_json(proc), failed("input"), label)
                with self.assertRaises(BlockingIOError, msg=f"conectou apesar do gate: {label}"):
                    listener.accept()

    def test_gate_aceita_jay_hyprland_e_symlink_para_proprio_exe(self):
        root = Path(STATE["root"])
        link = root / "atalho-idle"
        if not link.exists():
            link.symlink_to(STATE["exe"])
        accepted = {
            "jay backend ausente": jay_env(),
            "jay backend jay": merged(jay_env(), {"ANANTA_SESSION_BACKEND": "jay"}),
            "jay symlink": jay_env(helper=link),
            "hyprland": hypr_env(),
            "hyprland symlink": hypr_env(helper=link),
        }
        for label, env in accepted.items():
            with self.subTest(caso=label):
                proc = run_sync([], env)
                self.assertEqual(proc.returncode, 1, (label, proc.stdout, proc.stderr))
                self.assertEqual(single_json(proc), failed("disconnected"), label)


class InputAndLifecycleTests(Base):
    def assert_invalid_line(self, line: bytes) -> None:
        server, display = self.start_server()
        helper = self.start_helper(jay_env(display))
        helper.send(line)
        rc, lines = helper.wait_and_json(timeout=3)
        self.assertEqual(rc, 1, (line, lines, bytes(helper._stderr)))
        self.assertEqual(lines, [failed("input")], line)
        self.assertEqual(server.notifications, [], line)
        self.assertEqual(
            [r for r in server.requests if r[0] != "manager_destroy"], [], line
        )

    def test_linhas_invalidas_falham_com_input_e_nada_e_criado(self):
        invalid = [
            b"\n",
            b" \n",
            b"watch\n",
            b"watch \n",
            b"watch 5\n",
            b"watch 5 5\n",
            b"watch 5 5 5\n",
            b"watch 5 5 5 5 5\n",
            b"watch 0 0 0 0 extra\n",
            b"watch 4 0 0 0\n",
            b"watch 0 4 0 0\n",
            b"watch 0 0 4 0\n",
            b"watch 0 0 0 4\n",
            b"watch 1 5 5 5\n",
            b"watch 5 2 5 5\n",
            b"watch 5 5 3 5\n",
            b"watch 5 5 5 4\n",
            b"watch 86401 0 0 0\n",
            b"watch 0 86401 0 0\n",
            b"watch 0 0 86401 0\n",
            b"watch 0 0 0 86401\n",
            b"watch 999999999999999999999 0 0 0\n",
            b"watch -5 0 0 0\n",
            b"watch +5 0 0 0\n",
            b"watch 05 0 0 0\n",
            b"watch 00 0 0 0\n",
            b"watch 5 0 0 00\n",
            b"watch 5.0 0 0 0\n",
            b"watch 5  5 0 0\n",
            b" watch 5 5 0 0\n",
            b"watch 5 5 0 0 \n",
            b"watch\t5\t5\t0\t0\n",
            b"watch 5 5 0 0\r\n",
            b"Watch 5 5 0 0\n",
            b"quit \n",
            b"quit\r\n",
            b"QUIT\n",
            b"quit now\n",
            b"watch 5 0 0 0\x00junk\n",
            b"watch 5 0 0 \xff\n",
            b"watch " + (b"0" * 200) + b"\n",
        ]
        for line in invalid:
            with self.subTest(linha=line):
                self.assert_invalid_line(line)

    def test_linha_invalida_depois_de_watch_valido_falha_apos_ready(self):
        server, display = self.start_server()
        helper = self.start_helper(jay_env(display))
        helper.send("watch 5 0 0 0\nwatch 1 0 0 0\n")
        self.assertEqual(helper.read_json(), {"event": "ready", "revision": 1})
        rc, lines = helper.wait_and_json(timeout=3)
        self.assertEqual(rc, 1)
        self.assertEqual(lines, [failed("input")])
        self.assertEqual(len(server.notifications), 1)

    def test_quit_e_eof_finalizam_em_silencio(self):
        # quit após um watch válido
        server, display = self.start_server()
        helper = self.start_helper(jay_env(display))
        helper.send("watch 5 0 0 0\n")
        self.assertEqual(helper.read_json(), {"event": "ready", "revision": 1})
        wait_for(lambda: len(server.notifications) == 1)
        notif_id = server.notifications[0]["id"]
        helper.send("quit\n")
        rc, lines = helper.wait_and_json(timeout=3)
        self.assertEqual(rc, 0)
        self.assertEqual(lines, [])
        wait_for(lambda: ("destroy", notif_id) in server.requests)
        wait_for(lambda: any(r[0] == "manager_destroy" for r in server.requests))

        # EOF sem nenhuma linha
        server2, display2 = self.start_server()
        helper2 = self.start_helper(jay_env(display2))
        helper2.close_stdin()
        rc2, lines2 = helper2.wait_and_json(timeout=3)
        self.assertEqual(rc2, 0)
        self.assertEqual(lines2, [])
        self.assertEqual(server2.notifications, [])
        wait_for(lambda: any(r[0] == "manager_destroy" for r in server2.requests))

        # EOF após watch e com linha incompleta sem newline: não executa a parcial
        server3, display3 = self.start_server()
        helper3 = self.start_helper(jay_env(display3))
        helper3.send("watch 5 0 0 0\n")
        self.assertEqual(helper3.read_json(), {"event": "ready", "revision": 1})
        wait_for(lambda: len(server3.notifications) == 1)
        helper3.send("watch 6 0 0 0")
        helper3.close_stdin()
        rc3, lines3 = helper3.wait_and_json(timeout=3)
        self.assertEqual(rc3, 0)
        self.assertEqual(lines3, [])
        self.assertEqual(len(server3.notifications), 1)

    def test_sinais_finalizam_sem_acoes(self):
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            with self.subTest(sinal=sig):
                server, display = self.start_server()
                helper = self.start_helper(jay_env(display))
                helper.send("watch 5 0 0 0\n")
                self.assertEqual(helper.read_json(), {"event": "ready", "revision": 1})
                wait_for(lambda: len(server.notifications) == 1)
                notif_id = server.notifications[0]["id"]
                helper.proc.send_signal(sig)
                rc, lines = helper.wait_and_json(timeout=3)
                self.assertEqual(rc, 0, bytes(helper._stderr))
                self.assertEqual(lines, [])
                wait_for(lambda: ("destroy", notif_id) in server.requests)
                wait_for(lambda: any(r[0] == "manager_destroy" for r in server.requests))
                self.assertEqual(server.errors, [])


class PeerRefusalTests(Base):
    def assert_startup_failure(self, reason: str, **server_kwargs) -> tuple[FakeWaylandServer, Helper]:
        server, display = self.start_server(**server_kwargs)
        helper = self.start_helper(jay_env(display))
        rc, lines = helper.wait_and_json(timeout=4)
        self.assertEqual(rc, 1, (lines, bytes(helper._stderr)))
        self.assertEqual(lines, [failed(reason)])
        return server, helper

    def test_recusa_sem_manager_versao_invalida_e_seats_ambiguas(self):
        server, _ = self.assert_startup_failure("unsupported", advertise_manager=False)
        self.assertEqual(server.binds, [])
        self.assertEqual(server.notifications, [])

        server, _ = self.assert_startup_failure("unsupported", manager_version=0)
        self.assertEqual(server.binds, [])

        server, _ = self.assert_startup_failure("ambiguous", seats=[])
        self.assertEqual(server.binds, [])

        server, _ = self.assert_startup_failure(
            "ambiguous", seats=[{"version": 5}, {"version": 4}],
        )
        self.assertEqual(server.binds, [])

        server, _ = self.assert_startup_failure("ambiguous", manager_count=2)
        self.assertEqual(server.binds, [])

    def test_apenas_seat_e_manager_sao_ligados_na_versao_1(self):
        server, display = self.start_server(
            manager_version=2,
            seats=[{"version": 5}],
            extra_globals=[("wl_output", 4), ("wl_compositor", 6), ("zwp_idle_inhibit_manager_v1", 1)],
        )
        helper = self.start_helper(jay_env(display))
        helper.send("watch 5 0 0 0\n")
        self.assertEqual(helper.read_json(), {"event": "ready", "revision": 1})
        wait_for(lambda: len(server.notifications) == 1)
        interfaces = [b["interface"] for b in server.binds]
        self.assertEqual(set(interfaces), {"wl_seat", "ext_idle_notifier_v1"})
        self.assertEqual(len(interfaces), 2)
        for bind in server.binds:
            self.assertEqual(bind["version"], 1, bind)
        notification = server.notifications[0]
        self.assertFalse(notification["input_variant"])
        self.assertEqual(
            [r for r in server.requests if r[0] == "get_input_idle_notification"], []
        )
        self.assertEqual([r for r in server.requests if r[0] == "seat_request"], [])
        helper.send("quit\n")
        rc, lines = helper.wait_and_json(timeout=3)
        self.assertEqual((rc, lines), (0, []))
        self.assertEqual(server.errors, [])

    def test_disconnected_sem_socket_ou_queda(self):
        proc = run_sync([], jay_env())
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(single_json(proc), failed("disconnected"))

        server, _ = self.assert_startup_failure("disconnected", close_immediately=True)
        self.assertEqual(server.errors, [])

        server2, display2 = self.start_server(close_on_notification=True)
        helper = self.start_helper(jay_env(display2))
        helper.send("watch 5 0 0 0\n")
        self.assertEqual(helper.read_json(), {"event": "ready", "revision": 1})
        rc, lines = helper.wait_and_json(timeout=3)
        self.assertEqual(rc, 1)
        self.assertEqual(lines, [failed("disconnected")])

    def test_timeout_de_handshake_limitado_a_3s(self):
        server, display = self.start_server(stall_forever=True)
        started = time.monotonic()
        helper = self.start_helper(jay_env(display))
        rc, lines = helper.wait_and_json(timeout=6)
        elapsed = time.monotonic() - started
        self.assertEqual(rc, 1)
        self.assertEqual(lines, [failed("disconnected")])
        self.assertGreaterEqual(elapsed, 2.7)
        self.assertLess(elapsed, 4.8)
        self.assertEqual(server.notifications, [])

    def test_erro_de_protocolo_wayland_vira_protocol(self):
        server, display = self.start_server(display_error_on="bind")
        helper = self.start_helper(jay_env(display))
        rc, lines = helper.wait_and_json(timeout=4)
        self.assertEqual(rc, 1)
        self.assertEqual(lines, [failed("protocol")])

        server2, display2 = self.start_server(display_error_on="create")
        helper2 = self.start_helper(jay_env(display2))
        helper2.send("watch 5 0 0 0\n")
        self.assertEqual(helper2.read_json(), {"event": "ready", "revision": 1})
        rc2, lines2 = helper2.wait_and_json(timeout=4)
        self.assertEqual(rc2, 1)
        self.assertEqual(lines2, [failed("protocol")])


class EventTests(Base):
    def start_watch_process(self, **server_kwargs):
        server, display = self.start_server(**server_kwargs)
        helper = self.start_helper(jay_env(display))
        return server, helper

    def assert_sequence_failure(self, send_events) -> None:
        server, helper = self.start_watch_process()
        helper.send("watch 5 0 0 0\n")
        self.assertEqual(helper.read_json(), {"event": "ready", "revision": 1})
        wait_for(lambda: len(server.notifications) == 1)
        notif_id = server.notifications[0]["id"]
        send_events(server, helper, notif_id)
        rc, lines = helper.wait_and_json(timeout=3)
        self.assertEqual(rc, 1)
        self.assertEqual(lines, [failed("protocol")])

    def test_notificacoes_por_tipo_e_eventos_idle_resume(self):
        server, helper = self.start_watch_process(manager_version=2, seats=[{"version": 5}])
        helper.send("watch 30 60 120 86400\n")
        self.assertEqual(helper.read_json(), {"event": "ready", "revision": 1})
        wait_for(lambda: len(server.notifications) == 4)
        requests = [r for r in server.requests if r[0] == "get_idle_notification"]
        self.assertEqual(len(requests), 4)
        self.assertEqual(
            [r[0] for r in server.requests if r[0].startswith("get_")],
            ["get_idle_notification"] * 4,
        )
        manager_bind = next(b for b in server.binds if b["interface"] == "ext_idle_notifier_v1")
        seat_bind = next(b for b in server.binds if b["interface"] == "wl_seat")
        self.assertEqual(manager_bind["version"], 1)
        self.assertEqual([r[3] for r in requests], [30000, 60000, 120000, 86400000])
        for request, meta in zip(requests, server.notifications):
            self.assertEqual(request[1], manager_bind["id"])
            self.assertEqual(request[2], meta["id"])
            self.assertEqual(request[4], seat_bind["id"])
            self.assertEqual(meta["seat"], seat_bind["id"])
            self.assertFalse(meta["input_variant"])
        ids = [n["id"] for n in server.notifications]
        for kind, notif_id in zip(KINDS, ids):
            self.assertTrue(server.send_notification_event(notif_id, "idled"))
            self.assertEqual(
                helper.read_json(), {"event": "idle", "kind": kind, "revision": 1}
            )
        for kind, notif_id in reversed(list(zip(KINDS, ids))):
            self.assertTrue(server.send_notification_event(notif_id, "resumed"))
            self.assertEqual(
                helper.read_json(), {"event": "resume", "kind": kind, "revision": 1}
            )
        # Após retomar, o mesmo objeto pode ficar inativo novamente.
        self.assertTrue(server.send_notification_event(ids[2], "idled"))
        self.assertEqual(helper.read_json(), {"event": "idle", "kind": "sleep", "revision": 1})
        helper.expect_no_line(0.15)
        helper.send("quit\n")
        rc, lines = helper.wait_and_json(timeout=3)
        self.assertEqual((rc, lines), (0, []))
        self.assertEqual(server.errors, [])

    def test_ready_antes_de_idle_em_criacao_e_revisao_incremental(self):
        server, helper = self.start_watch_process(auto_idle_on_create=True)
        helper.send("watch 5 0 0 0\n")
        self.assertEqual(helper.read_json(), {"event": "ready", "revision": 1})
        self.assertEqual(helper.read_json(), {"event": "idle", "kind": "dim", "revision": 1})
        wait_for(lambda: len(server.notifications) == 1)
        first_id = server.notifications[0]["id"]

        helper.send("watch 0 7 0 0\n")
        self.assertEqual(helper.read_json(), {"event": "ready", "revision": 2})
        self.assertEqual(helper.read_json(), {"event": "idle", "kind": "lock", "revision": 2})
        wait_for(lambda: len(server.notifications) == 2)
        second_id = server.notifications[1]["id"]
        wait_for(lambda: ("destroy", first_id) in server.requests)
        wait_for(lambda: any(r[0] == "get_idle_notification" and r[2] == second_id
                             for r in server.requests))

        helper.send("watch 0 0 0 0\n")
        self.assertEqual(helper.read_json(), {"event": "ready", "revision": 3})
        helper.expect_no_line(0.2)
        wait_for(lambda: ("destroy", second_id) in server.requests)
        self.assertEqual(len(server.notifications), 2)
        helper.send("quit\n")
        rc, lines = helper.wait_and_json(timeout=3)
        self.assertEqual((rc, lines), (0, []))
        self.assertEqual(server.errors, [])

    def test_zeros_desligam_e_novo_watch_destroi_antes_de_criar(self):
        server, helper = self.start_watch_process()
        helper.send("watch 5 0 7 0\n")
        self.assertEqual(helper.read_json(), {"event": "ready", "revision": 1})
        wait_for(lambda: len(server.notifications) == 2)
        old_ids = [n["id"] for n in server.notifications]
        self.assertEqual([n["timeout"] for n in server.notifications], [5000, 7000])
        self.assertEqual([n["input_variant"] for n in server.notifications], [False, False])

        helper.send("watch 0 9 0 10\n")
        self.assertEqual(helper.read_json(), {"event": "ready", "revision": 2})
        wait_for(lambda: len(server.notifications) == 4)
        new_ids = [n["id"] for n in server.notifications[2:]]
        self.assertEqual([n["timeout"] for n in server.notifications[2:]], [9000, 10000])
        wait_for(lambda: all(("destroy", nid) in server.requests for nid in old_ids))
        destroy_positions = [
            next(i for i, r in enumerate(server.requests) if r == ("destroy", nid))
            for nid in old_ids
        ]
        create_positions = [
            next(i for i, r in enumerate(server.requests)
                 if r[0] == "get_idle_notification" and r[2] == nid)
            for nid in new_ids
        ]
        self.assertLess(max(destroy_positions), min(create_positions))

        # Os dois novos objetos correspondem a LOCK e OFF, nessa ordem.
        server.send_notification_event(new_ids[0], "idled")
        self.assertEqual(helper.read_json(), {"event": "idle", "kind": "lock", "revision": 2})
        server.send_notification_event(new_ids[1], "idled")
        self.assertEqual(helper.read_json(), {"event": "idle", "kind": "off", "revision": 2})
        server.send_notification_event(new_ids[1], "resumed")
        self.assertEqual(helper.read_json(), {"event": "resume", "kind": "off", "revision": 2})

        helper.send("watch 0 0 0 0\n")
        self.assertEqual(helper.read_json(), {"event": "ready", "revision": 3})
        wait_for(lambda: all(("destroy", nid) in server.requests for nid in new_ids))
        helper.expect_no_line(0.2)
        self.assertEqual(len(server.notifications), 4)
        helper.send("quit\n")
        rc, lines = helper.wait_and_json(timeout=3)
        self.assertEqual((rc, lines), (0, []))
        self.assertEqual(server.errors, [])

    def test_eventos_antigos_sao_descartados_apos_novo_watch(self):
        server, helper = self.start_watch_process(stale_idled_on_destroy=True)
        helper.send("watch 5 0 0 0\n")
        self.assertEqual(helper.read_json(), {"event": "ready", "revision": 1})
        wait_for(lambda: len(server.notifications) == 1)
        old_id = server.notifications[0]["id"]

        helper.send("watch 7 0 0 0\n")
        self.assertEqual(helper.read_json(), {"event": "ready", "revision": 2})
        wait_for(lambda: len(server.notifications) == 2)
        new_id = server.notifications[1]["id"]
        wait_for(lambda: ("destroy", old_id) in server.requests)
        # O idled do objeto antigo, já em voo, não pode virar evento do watch novo.
        helper.expect_no_line(0.25)
        self.assertIsNone(helper.proc.poll())
        server.send_notification_event(new_id, "idled")
        self.assertEqual(helper.read_json(), {"event": "idle", "kind": "dim", "revision": 2})
        helper.send("quit\n")
        rc, lines = helper.wait_and_json(timeout=3)
        self.assertEqual((rc, lines), (0, []))
        self.assertEqual(server.errors, [])

    def test_sequencias_de_eventos_invalidas_falham_com_protocol(self):
        def idle_twice(server, helper, nid):
            server.send_notification_event(nid, "idled")
            self.assertEqual(
                helper.read_json(), {"event": "idle", "kind": "dim", "revision": 1}
            )
            server.send_notification_event(nid, "idled")

        def resume_first(server, helper, nid):
            server.send_notification_event(nid, "resumed")

        def resume_twice(server, helper, nid):
            server.send_notification_event(nid, "idled")
            self.assertEqual(
                helper.read_json(), {"event": "idle", "kind": "dim", "revision": 1}
            )
            server.send_notification_event(nid, "resumed")
            self.assertEqual(
                helper.read_json(), {"event": "resume", "kind": "dim", "revision": 1}
            )
            server.send_notification_event(nid, "resumed")

        for label, callback in (
            ("idled duas vezes", idle_twice),
            ("resumed antes de idled", resume_first),
            ("resumed duas vezes", resume_twice),
        ):
            with self.subTest(caso=label):
                self.assert_sequence_failure(callback)

    def test_consumo_de_cpu_em_repouso(self):
        server, helper = self.start_watch_process()
        helper.send("watch 30 60 120 240\n")
        self.assertEqual(helper.read_json(), {"event": "ready", "revision": 1})
        wait_for(lambda: len(server.notifications) == 4)
        requests_before = list(server.requests)

        def ticks() -> int:
            raw = Path(f"/proc/{helper.proc.pid}/stat").read_text(encoding="ascii")
            fields = raw.rsplit(")", 1)[1].split()
            return int(fields[11]) + int(fields[12])

        before = ticks()
        time.sleep(0.6)
        after = ticks()
        self.assertLessEqual(after - before, 2)
        self.assertEqual(server.requests, requests_before)
        self.assertIsNone(helper.proc.poll())
        helper.send("quit\n")
        rc, lines = helper.wait_and_json(timeout=3)
        self.assertEqual((rc, lines), (0, []))
        self.assertEqual(server.errors, [])


class PowerTests(Base):
    """Controle opcional de energia das saídas, sempre com peer fictício."""

    def start_power(self, *, dpms: bool = True, **kwargs):
        kwargs.setdefault("advertise_power", True)
        kwargs.setdefault("outputs", [{"mode": 1}])
        server, display = self.start_server(**kwargs)
        exe = STATE["exe_power"]
        env = power_env(display, helper=exe) if dpms else jay_env(display, helper=exe)
        helper = self.start_helper(env, exe=exe)
        return server, helper

    def expect_power_objects(self, server, count: int) -> dict[int, int]:
        wait_for(lambda: len(server.power_objects) == count,
                 message=f"esperava {count} objetos de energia")
        return {meta["output_global"]: meta["id"] for meta in server.power_objects}

    def set_modes(self, server, power_id: int) -> list[int]:
        for meta in server.power_objects:
            if meta["id"] == power_id:
                return list(meta["set_modes"])
        return []

    def offline(self, server, helper) -> dict[int, int]:
        """Aplica um watch só OFF, espera o ready e devolve os objetos de energia."""
        helper.send("watch 0 0 0 10\n")
        self.assertEqual(helper.read_json(), {"event": "ready", "revision": 1})
        ids = self.expect_power_objects(server, len(server.outputs))
        wait_for(lambda: len(server.notifications) == 1)
        return ids

    def idle_off(self, server, helper) -> None:
        wait_for(lambda: len(server.notifications) == 1)
        notif_id = server.notifications[0]["id"]
        self.assertTrue(server.send_notification_event(notif_id, "idled"))
        self.assertEqual(helper.read_json(), {"event": "idle", "kind": "off", "revision": 1})

    def resume_off(self, server, helper) -> None:
        notif_id = server.notifications[0]["id"]
        self.assertTrue(server.send_notification_event(notif_id, "resumed"))
        self.assertEqual(helper.read_json(), {"event": "resume", "kind": "off", "revision": 1})

    def test_sem_dpms_ou_sem_tempo_off_nao_toca_as_saidas(self):
        # Compilado com ANANTA_IDLE_POWER, mas sem ANANTA_IDLE_DPMS=1.
        server, helper = self.start_power(dpms=False)
        helper.send("watch 0 0 0 10\n")
        self.assertEqual(helper.read_json(), {"event": "ready", "revision": 1})
        helper.expect_no_line(0.2)
        self.assertEqual(server.power_objects, [])
        wait_for(lambda: len(server.notifications) == 1)
        interfaces = {bind["interface"] for bind in server.binds}
        self.assertEqual(interfaces, {"wl_seat", "ext_idle_notifier_v1"})
        self.idle_off(server, helper)
        helper.expect_no_line(0.2)
        self.assertEqual([r for r in server.requests if r[0] == "set_mode"], [])
        self.assertEqual(server.power_objects, [])
        helper.send("quit\n")
        rc, lines = helper.wait_and_json(timeout=3)
        self.assertEqual((rc, lines), (0, []))
        self.assertEqual(server.errors, [])

        # Com DPMS ligado, mas o quarto tempo zero: nenhuma notificação OFF,
        # nenhuma alteração de modo, nenhuma linha extra.
        server2, helper2 = self.start_power()
        helper2.send("watch 5 0 0 0\n")
        self.assertEqual(helper2.read_json(), {"event": "ready", "revision": 1})
        helper2.expect_no_line(0.2)
        wait_for(lambda: len(server2.notifications) == 1)
        self.assertEqual(
            [r for r in server2.requests if r[0] == "set_mode"], []
        )
        helper2.send("quit\n")
        rc2, lines2 = helper2.wait_and_json(timeout=3)
        self.assertEqual((rc2, lines2), (0, []))
        self.assertEqual(server2.errors, [])

    def test_liga_manager_e_saidas_na_versao_1_somente_com_dpms(self):
        server, helper = self.start_power(outputs=[{"mode": 1}, {"mode": 1}])
        helper.send("watch 5 0 0 0\n")
        self.assertEqual(helper.read_json(), {"event": "ready", "revision": 1})
        wait_for(lambda: len(server.power_objects) == 2)
        by_interface = {}
        for bind in server.binds:
            by_interface.setdefault(bind["interface"], []).append(bind["version"])
        self.assertEqual(by_interface.get("wl_seat"), [1])
        self.assertEqual(by_interface.get("ext_idle_notifier_v1"), [1])
        self.assertEqual(by_interface.get("zwlr_output_power_manager_v1"), [1])
        self.assertEqual(by_interface.get("wl_output"), [1, 1])
        helper.send("quit\n")
        rc, lines = helper.wait_and_json(timeout=3)
        self.assertEqual((rc, lines), (0, []))
        self.assertEqual(server.errors, [])

    def test_desliga_so_as_ligadas_e_reativa_no_resume(self):
        server, helper = self.start_power(outputs=[{"mode": 1}, {"mode": 0}])
        ids = self.offline(server, helper)
        globals_ = [output["global"] for output in server.outputs]
        self.idle_off(server, helper)
        self.assertEqual(helper.read_json(),
                         {"event": "power", "state": "off", "revision": 1})
        wait_for(lambda: self.set_modes(server, ids[globals_[0]]) == [0])
        self.assertEqual(self.set_modes(server, ids[globals_[1]]), [])

        self.resume_off(server, helper)
        self.assertEqual(helper.read_json(),
                         {"event": "power", "state": "on", "revision": 1})
        wait_for(lambda: self.set_modes(server, ids[globals_[0]]) == [0, 1])
        self.assertEqual(self.set_modes(server, ids[globals_[1]]), [])
        helper.expect_no_line(0.15)

        helper.send("quit\n")
        rc, lines = helper.wait_and_json(timeout=3)
        self.assertEqual((rc, lines), (0, []))
        self.assertEqual(server.errors, [])

    def test_nao_reativa_saida_que_o_compositor_ja_religou(self):
        server, helper = self.start_power(outputs=[{"mode": 1}])
        ids = self.offline(server, helper)
        power_id = ids[server.outputs[0]["global"]]
        self.idle_off(server, helper)
        self.assertEqual(helper.read_json(),
                         {"event": "power", "state": "off", "revision": 1})
        wait_for(lambda: self.set_modes(server, power_id) == [0])

        # Outro cliente (ou o compositor) liga a saída: deixa de ser nossa.
        self.assertTrue(server.send_power_mode(power_id, 1))
        self.resume_off(server, helper)
        helper.expect_no_line(0.2)
        self.assertEqual(self.set_modes(server, power_id), [0])

        helper.send("quit\n")
        rc, lines = helper.wait_and_json(timeout=3)
        self.assertEqual((rc, lines), (0, []))
        self.assertEqual(server.errors, [])

    def test_reativa_ao_alterar_watch(self):
        server, helper = self.start_power(outputs=[{"mode": 1}])
        ids = self.offline(server, helper)
        power_id = ids[server.outputs[0]["global"]]
        self.idle_off(server, helper)
        self.assertEqual(helper.read_json(),
                         {"event": "power", "state": "off", "revision": 1})
        wait_for(lambda: self.set_modes(server, power_id) == [0])

        helper.send("watch 5 0 0 0\n")
        self.assertEqual(helper.read_json(),
                         {"event": "power", "state": "on", "revision": 1})
        self.assertEqual(helper.read_json(), {"event": "ready", "revision": 2})
        wait_for(lambda: self.set_modes(server, power_id) == [0, 1])
        wait_for(lambda: len(server.notifications) == 2)

        helper.send("quit\n")
        rc, lines = helper.wait_and_json(timeout=3)
        self.assertEqual((rc, lines), (0, []))
        self.assertEqual(server.errors, [])

    def test_reativa_em_eof_e_sinal(self):
        server, helper = self.start_power(outputs=[{"mode": 1}])
        ids = self.offline(server, helper)
        power_id = ids[server.outputs[0]["global"]]
        self.idle_off(server, helper)
        self.assertEqual(helper.read_json(),
                         {"event": "power", "state": "off", "revision": 1})
        wait_for(lambda: self.set_modes(server, power_id) == [0])

        helper.close_stdin()
        rc, lines = helper.wait_and_json(timeout=3)
        self.assertEqual((rc, lines), (0, []))
        wait_for(lambda: self.set_modes(server, power_id) == [0, 1])

        server2, helper2 = self.start_power(outputs=[{"mode": 1}])
        ids2 = self.offline(server2, helper2)
        power_id2 = ids2[server2.outputs[0]["global"]]
        self.idle_off(server2, helper2)
        self.assertEqual(helper2.read_json(),
                         {"event": "power", "state": "off", "revision": 1})
        wait_for(lambda: self.set_modes(server2, power_id2) == [0])
        helper2.proc.send_signal(signal.SIGTERM)
        rc2, lines2 = helper2.wait_and_json(timeout=3)
        self.assertEqual((rc2, lines2), (0, []))
        wait_for(lambda: self.set_modes(server2, power_id2) == [0, 1])
        self.assertEqual(server.errors, [])
        self.assertEqual(server2.errors, [])

    def test_sem_idle_off_nenhum_modo_muda(self):
        server, helper = self.start_power(outputs=[{"mode": 1}])
        helper.send("watch 5 0 10 240\n")
        self.assertEqual(helper.read_json(), {"event": "ready", "revision": 1})
        self.expect_power_objects(server, 1)
        wait_for(lambda: len(server.notifications) == 3)
        sleep_notif = server.notifications[1]
        server.send_notification_event(sleep_notif["id"], "idled")
        self.assertEqual(helper.read_json(),
                         {"event": "idle", "kind": "sleep", "revision": 1})
        helper.expect_no_line(0.2)
        self.assertEqual([m["set_modes"] for m in server.power_objects], [[]])
        helper.send("quit\n")
        rc, lines = helper.wait_and_json(timeout=3)
        self.assertEqual((rc, lines), (0, []))
        self.assertEqual(server.errors, [])

    def test_unsupported_nao_aborta(self):
        # Sem zwlr_output_power_manager_v1.
        server, helper = self.start_power(advertise_power=False, outputs=[{"mode": 1}])
        helper.send("watch 0 0 0 10\n")
        self.assertEqual(helper.read_json(), {"event": "ready", "revision": 1})
        self.assertEqual(helper.read_json(),
                         {"event": "power", "state": "unsupported", "revision": 1})
        wait_for(lambda: len(server.notifications) == 1)
        interfaces = {bind["interface"] for bind in server.binds}
        self.assertEqual(interfaces, {"wl_seat", "ext_idle_notifier_v1"})
        self.idle_off(server, helper)
        helper.expect_no_line(0.2)
        self.assertEqual([r for r in server.requests if r[0] == "set_mode"], [])
        helper.send("quit\n")
        rc, lines = helper.wait_and_json(timeout=3)
        self.assertEqual((rc, lines), (0, []))
        self.assertEqual(server.errors, [])

        # Manager presente, nenhuma saída.
        server2, helper2 = self.start_power(outputs=[])
        helper2.send("watch 0 0 0 10\n")
        self.assertEqual(helper2.read_json(), {"event": "ready", "revision": 1})
        self.assertEqual(helper2.read_json(),
                         {"event": "power", "state": "unsupported", "revision": 1})
        wait_for(lambda: len(server2.notifications) == 1)
        self.idle_off(server2, helper2)
        helper2.expect_no_line(0.2)
        self.assertEqual([r for r in server2.requests if r[0] == "set_mode"], [])
        helper2.send("quit\n")
        rc2, lines2 = helper2.wait_and_json(timeout=3)
        self.assertEqual((rc2, lines2), (0, []))
        self.assertEqual(server2.errors, [])

    def test_falha_do_objeto_e_reportada_sem_abortar(self):
        server, helper = self.start_power(outputs=[{"mode": 1}], fail_power_set=True)
        ids = self.offline(server, helper)
        power_id = ids[server.outputs[0]["global"]]
        self.idle_off(server, helper)
        self.assertEqual(helper.read_json(),
                         {"event": "power", "state": "off", "revision": 1})
        self.assertEqual(helper.read_json(),
                         {"event": "power", "state": "failed", "revision": 1})
        wait_for(lambda: self.set_modes(server, power_id) == [0])

        # A marca foi limpa: o resume não tenta religar o que falhou.
        self.resume_off(server, helper)
        helper.expect_no_line(0.2)
        self.assertEqual(self.set_modes(server, power_id), [0])
        self.assertIsNone(helper.proc.poll())
        helper.send("quit\n")
        rc, lines = helper.wait_and_json(timeout=3)
        self.assertEqual((rc, lines), (0, []))
        self.assertEqual(server.errors, [])

    def test_saida_removida_e_esquecida_e_as_demais_voltam(self):
        server, helper = self.start_power(outputs=[{"mode": 1}, {"mode": 1}])
        ids = self.offline(server, helper)
        first, second = [output["global"] for output in server.outputs]
        first_id, second_id = ids[first], ids[second]
        self.idle_off(server, helper)
        self.assertEqual(helper.read_json(),
                         {"event": "power", "state": "off", "revision": 1})
        wait_for(lambda: self.set_modes(server, first_id) == [0])
        wait_for(lambda: self.set_modes(server, second_id) == [0])

        self.assertTrue(server.send_global_remove(first))
        wait_for(lambda: ("power_destroy", first_id) in server.requests)
        self.resume_off(server, helper)
        self.assertEqual(helper.read_json(),
                         {"event": "power", "state": "on", "revision": 1})
        wait_for(lambda: self.set_modes(server, second_id) == [0, 1])
        self.assertEqual(self.set_modes(server, first_id), [0])
        helper.expect_no_line(0.15)

        helper.send("quit\n")
        rc, lines = helper.wait_and_json(timeout=3)
        self.assertEqual((rc, lines), (0, []))
        self.assertEqual(server.errors, [])


if __name__ == "__main__":
    unittest.main()
