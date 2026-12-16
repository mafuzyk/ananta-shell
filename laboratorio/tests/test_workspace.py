"""Compilação isolada, gate e testes em socket Wayland fictício do helper de workspaces.

O binário é compilado em um diretório descartável em /tmp com as mesmas flags
do session_tools.build() e sempre executado com XDG_RUNTIME_DIR/WAYLAND_DISPLAY
isolados em /tmp. Nenhum teste conversa com compositor real, GUI, D-Bus ou hardware.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import select
import shlex
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
import unittest

LAB = Path(__file__).resolve().parents[1]
SOURCE = LAB / "workspace.c"
PROTOCOL_XML = Path("/usr/share/wayland-protocols/staging/ext-workspace/ext-workspace-v1.xml")
TOOL_PATH = "/usr/bin:/bin"
STATE: dict[str, object] = {}

GROUP_CAP_CREATE_WORKSPACE = 1
WS_STATE_ACTIVE = 1
WS_STATE_URGENT = 2
WS_CAP_ACTIVATE = 1
WS_CAP_ASSIGN = 8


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
    """Servidor Wayland mínimo em socket Unix em /tmp simulando ext_workspace_manager_v1."""

    def __init__(
        self,
        sock_path: Path,
        *,
        advertise_manager: bool = True,
        outputs: list[dict] | None = None,
        extra_unbound_groups: list[dict] | None = None,
        workspaces: list[dict] | None = None,
        async_done_after_sync: bool = False,
        create_sets_active: bool = False,
        ignore_create: bool = False,
        ignore_activate: bool = False,
        race_create_other_output: str | None = None,
        send_unrelated_done_before_create: bool = False,
        remove_target_output_on_manager_bind: str | None = None,
        remove_target_group_on_create: bool = False,
        send_finished_on_bind: bool = False,
        send_finished_on_commit: bool = False,
        close_immediately: bool = False,
        close_on_commit: bool = False,
        stall_forever: bool = False,
        stall_on_commit: bool = False,
    ) -> None:
        self.sock_path = sock_path
        self.advertise_manager = advertise_manager
        self.outputs = list(outputs) if outputs is not None else [
            {"name": "DP-1", "version": 4, "has_group": True, "group_caps": GROUP_CAP_CREATE_WORKSPACE},
        ]
        self.extra_unbound_groups = list(extra_unbound_groups or [])
        self.workspaces = [dict(w) for w in (workspaces or [])]
        self.async_done_after_sync = async_done_after_sync
        self.create_sets_active = create_sets_active
        self.ignore_create = ignore_create
        self.ignore_activate = ignore_activate
        self.race_create_other_output = race_create_other_output
        self.send_unrelated_done_before_create = send_unrelated_done_before_create
        self.remove_target_output_on_manager_bind = remove_target_output_on_manager_bind
        self.remove_target_group_on_create = remove_target_group_on_create
        self.send_finished_on_bind = send_finished_on_bind
        self.send_finished_on_commit = send_finished_on_commit
        self.close_immediately = close_immediately
        self.close_on_commit = close_on_commit
        self.stall_forever = stall_forever
        self.stall_on_commit = stall_on_commit

        self.requests: list[tuple] = []
        self.errors: list[str] = []
        self._stop = threading.Event()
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

    def _run(self) -> None:
        conn: socket.socket | None = None
        try:
            while not self._stop.is_set():
                r, _, _ = select.select([self._server], [], [], 0.05)
                if r:
                    conn, _ = self._server.accept()
                    break
            if conn is None:
                return
            if self.close_immediately:
                conn.close()
                return
            conn.setblocking(False)
            try:
                self._serve_client(conn)
            except (BrokenPipeError, ConnectionResetError):
                pass
        except Exception as exc:  # pragma: no cover - diagnóstico de teste
            self.errors.append(repr(exc))
        finally:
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

        # Mapa de globais: global_name -> (iface, version, extra)
        globals_list: list[tuple[int, str, int, dict]] = []
        next_global = 1
        if self.advertise_manager:
            globals_list.append((next_global, "ext_workspace_manager_v1", 1, {}))
            next_global += 1
        for out in self.outputs:
            globals_list.append((next_global, "wl_output", out.get("version", 4), out))
            next_global += 1
        globals_by_name = {g[0]: g for g in globals_list}

        objects: dict[int, tuple[str, dict]] = {1: ("wl_display", {})}
        output_client_ids: dict[str, int] = {}
        group_ids_by_label: dict[str, int] = {}
        ws_records: dict[int, dict] = {}
        pending_ops: list[tuple] = []
        next_server_id = 0xFF000000
        manager_id: int | None = None
        registry_id: int | None = None
        deferred_done_after_sync = False

        def alloc_server_id() -> int:
            nonlocal next_server_id
            sid = next_server_id
            next_server_id += 1
            return sid

        def send(data: bytes) -> None:
            view = memoryview(data)
            while view and not self._stop.is_set():
                try:
                    sent = conn.send(view)
                    view = view[sent:]
                except BlockingIOError:
                    select.select([], [conn], [], 0.05)

        def send_done() -> None:
            if manager_id is not None:
                send(wl_msg(manager_id, 2))

        def announce_workspace(ws_spec: dict) -> int:
            assert manager_id is not None
            ws_id = alloc_server_id()
            rec = {
                "id": ws_id,
                "name": ws_spec["name"],
                "group": ws_spec.get("group"),
                "state": ws_spec.get("state", 0),
                "caps": ws_spec.get("caps", WS_CAP_ACTIVATE | WS_CAP_ASSIGN),
                "removed": False,
                "empty": ws_spec.get("empty", True),
            }
            ws_records[ws_id] = rec
            objects[ws_id] = ("ext_workspace_handle_v1", rec)
            send(wl_msg(manager_id, 1, struct.pack("=I", ws_id)))  # workspace
            send(wl_msg(ws_id, 4, struct.pack("=I", rec["caps"])))  # capabilities
            send(wl_msg(ws_id, 0, wl_str(rec["name"])))  # id
            send(wl_msg(ws_id, 1, wl_str(rec["name"])))  # name
            send(wl_msg(ws_id, 3, struct.pack("=I", rec["state"])))  # state
            if rec["group"] is not None and rec["group"] in group_ids_by_label:
                gid = group_ids_by_label[rec["group"]]
                send(wl_msg(gid, 3, struct.pack("=I", ws_id)))  # workspace_enter
            return ws_id

        buf = bytearray()
        while not self._stop.is_set():
            r, _, _ = select.select([conn], [], [], 0.05)
            if not r:
                continue
            try:
                chunk = conn.recv(4096)
            except BlockingIOError:
                continue
            if not chunk:
                return
            buf.extend(chunk)

            while len(buf) >= 8:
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
                        send(wl_msg(cb_id, 0, struct.pack("=I", 0)))  # callback.done
                        send(wl_msg(1, 1, struct.pack("=I", cb_id)))  # delete_id
                        if deferred_done_after_sync:
                            deferred_done_after_sync = False
                            send_done()
                    elif opcode == 1:  # get_registry(new_id registry)
                        (reg_id,) = struct.unpack_from("=I", payload, 0)
                        registry_id = reg_id
                        objects[reg_id] = ("wl_registry", {})
                        for gname, giface, gver, _ in globals_list:
                            send(wl_msg(
                                reg_id, 0,
                                struct.pack("=I", gname) + wl_str(giface) + struct.pack("=I", gver),
                            ))

                elif iface == "wl_registry" and opcode == 0:  # bind
                    (gname,) = struct.unpack_from("=I", payload, 0)
                    giface, off = read_str(payload, 4)
                    gver, new_id = struct.unpack_from("=II", payload, off)
                    ginfo = globals_by_name.get(gname)
                    if ginfo is None:
                        continue
                    _, _, _, extra = ginfo
                    if giface == "wl_output":
                        objects[new_id] = ("wl_output", extra)
                        output_client_ids[extra["name"]] = new_id
                        if gver >= 4:
                            send(wl_msg(new_id, 4, wl_str(extra["name"])))  # name
                        if gver >= 2:
                            send(wl_msg(new_id, 2))  # done
                    elif giface == "ext_workspace_manager_v1":
                        manager_id = new_id
                        objects[new_id] = ("ext_workspace_manager_v1", {})
                        if self.send_finished_on_bind:
                            send(wl_msg(manager_id, 3))  # finished
                            continue
                        if self.remove_target_output_on_manager_bind and registry_id is not None:
                            for gn, gi, _, ex in globals_list:
                                if gi == "wl_output" and ex.get("name") == self.remove_target_output_on_manager_bind:
                                    send(wl_msg(registry_id, 1, struct.pack("=I", gn)))
                            continue
                        # Anuncia workspaces sem grupo (como dummy_output no Jay)
                        for ws_spec in self.workspaces:
                            if ws_spec.get("group") is None:
                                announce_workspace(ws_spec)
                        # Anuncia grupos dos outputs
                        for out in self.outputs:
                            if not out.get("has_group", True):
                                continue
                            gid = alloc_server_id()
                            label = out["name"]
                            group_ids_by_label[label] = gid
                            gmeta = {"id": gid, "label": label, "caps": out.get("group_caps", GROUP_CAP_CREATE_WORKSPACE)}
                            objects[gid] = ("ext_workspace_group_handle_v1", gmeta)
                            send(wl_msg(manager_id, 0, struct.pack("=I", gid)))  # workspace_group
                            send(wl_msg(gid, 0, struct.pack("=I", gmeta["caps"])))  # capabilities
                            if label in output_client_ids:
                                send(wl_msg(gid, 1, struct.pack("=I", output_client_ids[label])))  # output_enter
                            for ws_spec in self.workspaces:
                                if ws_spec.get("group") == label:
                                    announce_workspace(ws_spec)
                        # Anuncia grupos sem output_enter (outros monitores não ligados)
                        for idx, grp in enumerate(self.extra_unbound_groups):
                            gid = alloc_server_id()
                            label = grp.get("label", f"unbound-{idx}")
                            group_ids_by_label[label] = gid
                            gmeta = {"id": gid, "label": label, "caps": grp.get("group_caps", GROUP_CAP_CREATE_WORKSPACE)}
                            objects[gid] = ("ext_workspace_group_handle_v1", gmeta)
                            send(wl_msg(manager_id, 0, struct.pack("=I", gid)))
                            send(wl_msg(gid, 0, struct.pack("=I", gmeta["caps"])))
                            for ws_spec in self.workspaces:
                                if ws_spec.get("group") == label:
                                    announce_workspace(ws_spec)
                        send_done()

                elif iface == "wl_output" and opcode == 0:  # release
                    objects.pop(obj_id, None)
                    send(wl_msg(1, 1, struct.pack("=I", obj_id)))

                elif iface == "ext_workspace_group_handle_v1":
                    if opcode == 0:  # create_workspace(string)
                        name, _ = read_str(payload, 0)
                        self.requests.append(("create_workspace", meta["label"], name))
                        pending_ops.append(("create", meta, name))
                    elif opcode == 1:  # destroy
                        objects.pop(obj_id, None)
                        send(wl_msg(1, 1, struct.pack("=I", obj_id)))

                elif iface == "ext_workspace_handle_v1":
                    if opcode == 0:  # destroy
                        objects.pop(obj_id, None)
                        send(wl_msg(1, 1, struct.pack("=I", obj_id)))
                    elif opcode == 1:  # activate
                        self.requests.append(("activate", meta["name"]))
                        pending_ops.append(("activate", meta))
                    elif opcode == 3:  # assign(group)
                        (gid,) = struct.unpack_from("=I", payload, 0)
                        gentry = objects.get(gid)
                        glabel = gentry[1]["label"] if gentry else "?"
                        self.requests.append(("assign", meta["name"], glabel))
                        pending_ops.append(("assign", meta, gid))

                elif iface == "ext_workspace_manager_v1":
                    if opcode == 1:  # stop
                        self.requests.append(("stop",))
                        send(wl_msg(obj_id, 3))  # finished
                        objects.pop(obj_id, None)
                    elif opcode == 0:  # commit
                        self.requests.append(("commit",))
                        ops = list(pending_ops)
                        pending_ops.clear()
                        if self.close_on_commit:
                            return
                        if self.stall_on_commit:
                            while not self._stop.is_set():
                                time.sleep(0.05)
                            return
                        if self.send_finished_on_commit:
                            send(wl_msg(obj_id, 3))  # finished
                            continue

                        need_done = False
                        for op in ops:
                            if op[0] == "create":
                                _, gmeta, name = op
                                if self.send_unrelated_done_before_create:
                                    send_done()
                                if self.remove_target_group_on_create:
                                    gid = gmeta["id"]
                                    for rec in ws_records.values():
                                        if not rec["removed"] and rec["group"] == gmeta["label"]:
                                            send(wl_msg(gid, 4, struct.pack("=I", rec["id"])))
                                            rec["group"] = None
                                    send(wl_msg(gid, 5))  # group.removed
                                    need_done = True
                                    continue
                                if self.ignore_create:
                                    continue
                                if self.race_create_other_output is not None:
                                    announce_workspace({
                                        "name": name,
                                        "group": self.race_create_other_output,
                                        "state": 0,
                                        "caps": WS_CAP_ACTIVATE | WS_CAP_ASSIGN,
                                    })
                                    need_done = True
                                    continue
                                if any(not r["removed"] and r["name"] == name for r in ws_records.values()):
                                    # Comportamento do Jay: ignora se nome já existe em qualquer tela
                                    continue
                                init_state = WS_STATE_ACTIVE if self.create_sets_active else 0
                                announce_workspace({
                                    "name": name,
                                    "group": gmeta["label"],
                                    "state": init_state,
                                    "caps": WS_CAP_ACTIVATE | WS_CAP_ASSIGN,
                                })
                                need_done = True

                            elif op[0] == "activate":
                                _, rec = op
                                if self.ignore_activate or rec["removed"]:
                                    continue
                                if rec["state"] & WS_STATE_ACTIVE:
                                    # Comportamento do Jay (show_workspace2 -> did_change=false):
                                    # não emite state nem done quando já ativo.
                                    continue
                                label = rec["group"]
                                gid = group_ids_by_label.get(label) if label else None
                                for other in list(ws_records.values()):
                                    if other is rec or other["removed"] or other["group"] != label:
                                        continue
                                    if other["state"] & WS_STATE_ACTIVE:
                                        other["state"] &= ~WS_STATE_ACTIVE
                                        if other.get("empty", True):
                                            if gid is not None:
                                                send(wl_msg(gid, 4, struct.pack("=I", other["id"])))
                                            send(wl_msg(other["id"], 3, struct.pack("=I", 0)))
                                            send(wl_msg(other["id"], 5))  # removed
                                            other["removed"] = True
                                            other["group"] = None
                                        else:
                                            send(wl_msg(other["id"], 3, struct.pack("=I", other["state"])))
                                rec["state"] |= WS_STATE_ACTIVE
                                send(wl_msg(rec["id"], 3, struct.pack("=I", rec["state"])))
                                need_done = True

                        if need_done:
                            if self.async_done_after_sync:
                                deferred_done_after_sync = True
                            else:
                                send_done()


def clean_env() -> dict[str, str]:
    tmp = str(STATE["tmp"])
    return {
        "PATH": TOOL_PATH,
        "LC_ALL": "C",
        "TMPDIR": tmp,
        "XDG_RUNTIME_DIR": tmp,
        "WAYLAND_DISPLAY": "ananta-sem-compositor",
    }


def setUpModule() -> None:
    for tool in ("wayland-scanner", "cc", "pkg-config"):
        if shutil.which(tool, path=TOOL_PATH) is None:
            raise unittest.SkipTest(f"{tool} indisponível")
    if not PROTOCOL_XML.is_file():
        raise unittest.SkipTest(f"protocolo ausente: {PROTOCOL_XML}")
    root = Path(tempfile.mkdtemp(prefix="ananta-workspace-teste-", dir="/tmp"))
    os.chmod(root, 0o700)
    STATE["root"] = root
    STATE["tmp"] = root / "run"
    Path(STATE["tmp"]).mkdir(mode=0o700)
    build_env = {"PATH": TOOL_PATH, "LC_ALL": "C", "TMPDIR": str(root)}
    header = root / "ext-workspace-v1-client-protocol.h"
    code = root / "protocol.c"
    exe = root / "ananta-workspace"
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
            [
                "cc", "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror",
                "-D_FORTIFY_SOURCE=2", "-fstack-protector-strong",
                "-I.", str(SOURCE), "protocol.c", *wl_flags, "-lm", "-o", str(exe),
            ],
        ):
            subprocess.run(args, cwd=root, env=build_env, check=True,
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    except Exception:
        shutil.rmtree(root, ignore_errors=True)
        raise
    exe.chmod(0o500)
    STATE["exe"] = exe


def tearDownModule() -> None:
    root = STATE.get("root")
    if root is not None:
        shutil.rmtree(root, ignore_errors=True)


def valid_env(display: str = "ananta-sem-compositor") -> dict[str, str]:
    return {
        "JAY_SHELL_SESSION": "1",
        "ANANTA_WORKSPACE_HELPER": str(STATE["exe"]),
        "WAYLAND_DISPLAY": display,
    }


def run_helper(args, env_overrides=None, cwd=None, timeout=10):
    env = clean_env()
    for key, value in (env_overrides or {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return subprocess.run(
        [str(STATE["exe"]), *args], env=env, cwd=cwd or STATE["tmp"],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout,
    )


def parse_single_json(proc) -> dict:
    lines = proc.stdout.splitlines()
    if len(lines) != 1 or not proc.stdout.endswith("\n"):
        raise AssertionError(f"esperava uma linha JSON, veio {proc.stdout!r}")
    return json.loads(lines[0])


class GateAndInputTests(unittest.TestCase):
    def assert_input_error(self, proc) -> None:
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertEqual(parse_single_json(proc), {"ok": False, "reason": "input"})

    def test_negado_sem_ambiente_de_ativacao(self):
        for extra in (
            {},
            {"JAY_SHELL_SESSION": "1"},
            {"ANANTA_WORKSPACE_HELPER": str(STATE["exe"])},
        ):
            with self.subTest(extra=extra):
                self.assert_input_error(run_helper(["--output", "DP-1", "--space", "1"], extra))

    def test_negado_sessao_diferente_de_1(self):
        for session in ("0", "true", "", "1 ", "yes", "2"):
            with self.subTest(session=session):
                env = valid_env()
                env["JAY_SHELL_SESSION"] = session
                self.assert_input_error(run_helper(["--output", "DP-1", "--space", "1"], env))

    def test_negado_helper_que_nao_aponta_para_executavel_atual(self):
        root = Path(STATE["root"])
        copy = root / "copia-workspace"
        if not copy.exists():
            shutil.copy2(STATE["exe"], copy)
            copy.chmod(0o500)
        other_link = root / "atalho-outro"
        if not other_link.exists():
            other_link.symlink_to("/bin/true")
        bad = (
            "ananta-workspace",
            str(STATE["exe"]) + "/",
            "/bin/true",
            str(other_link),
            str(copy),
            str(root / "inexistente"),
            str(STATE["tmp"]),
            " " + str(STATE["exe"]),
        )
        for value in bad:
            with self.subTest(helper=value):
                self.assert_input_error(run_helper(
                    ["--output", "DP-1", "--space", "2"],
                    {"JAY_SHELL_SESSION": "1", "ANANTA_WORKSPACE_HELPER": value},
                    cwd=STATE["root"],
                ))

    def test_symlink_para_proprio_executavel_passa_gate_por_realpath(self):
        link = Path(STATE["root"]) / "atalho-workspace"
        if not link.exists():
            link.symlink_to(STATE["exe"])
        env = valid_env()
        env["ANANTA_WORKSPACE_HELPER"] = str(link)
        proc = run_helper(["--output", "DP-1", "--space", "3"], env)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(parse_single_json(proc), {"ok": False, "reason": "disconnected"})

    def test_argumentos_invalidos(self):
        cases = [
            [],
            ["--output", "DP-1"],
            ["--space", "1"],
            ["--output", "DP-1", "--space", "1", "extra"],
            ["--output", "DP-1", "--output", "DP-2"],
            ["--space", "1", "--space", "2"],
            ["--out", "DP-1", "--space", "1"],
            ["--output", "", "--space", "1"],
            ["--output", "DP\n1", "--space", "1"],
            ["--output", "DP\t1", "--space", "1"],
            ["--output", "A" * 257, "--space", "1"],
            ["--output", "DP-1", "--space", ""],
            ["--output", "DP-1", "--space", "0"],
            ["--output", "DP-1", "--space", "11"],
            ["--output", "DP-1", "--space", "-1"],
            ["--output", "DP-1", "--space", "+1"],
            ["--output", "DP-1", "--space", "01"],
            ["--output", "DP-1", "--space", " 1"],
            ["--output", "DP-1", "--space", "1 "],
            ["--output", "DP-1", "--space", "1.0"],
            ["--output", "DP-1", "--space", "abc"],
        ]
        for args in cases:
            with self.subTest(args=args):
                self.assert_input_error(run_helper(args, valid_env()))

    def test_negacao_nao_conecta_ao_socket_wayland(self):
        tmp = Path(STATE["tmp"])
        sock_name = "wayland-ananta-ws-negado"
        sock_path = tmp / sock_name
        if sock_path.exists():
            sock_path.unlink()
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(server.close)
        server.bind(str(sock_path))
        server.listen(4)
        server.setblocking(False)
        self.addCleanup(lambda: sock_path.exists() and sock_path.unlink())

        denied = [
            ([], {}),
            (["--output", "DP-1", "--space", "1"], {}),
            (["--output", "DP-1", "--space", "1"], {"JAY_SHELL_SESSION": "1"}),
            (["--output", "DP-1", "--space", "1"], {"JAY_SHELL_SESSION": "1", "ANANTA_WORKSPACE_HELPER": "/bin/true"}),
            (["--output", "DP-1", "--space", "1"], {"JAY_SHELL_SESSION": "0", "ANANTA_WORKSPACE_HELPER": str(STATE["exe"])}),
            (["--output", "DP-1", "--space", "0"], {"JAY_SHELL_SESSION": "1", "ANANTA_WORKSPACE_HELPER": str(STATE["exe"])}),
            (["--output", "", "--space", "1"], {"JAY_SHELL_SESSION": "1", "ANANTA_WORKSPACE_HELPER": str(STATE["exe"])}),
        ]
        for args, extra in denied:
            with self.subTest(args=args, extra=extra):
                overrides = dict(extra)
                overrides["WAYLAND_DISPLAY"] = sock_name
                proc = run_helper(args, overrides)
                self.assert_input_error(proc)
                with self.assertRaises(BlockingIOError):
                    server.accept()


class ProtocolTests(unittest.TestCase):
    _counter = 0

    def start_server(self, **kwargs) -> tuple[FakeWaylandServer, str]:
        ProtocolTests._counter += 1
        name = f"wayland-ananta-ws-{os.getpid()}-{ProtocolTests._counter}"
        path = Path(STATE["tmp"]) / name
        server = FakeWaylandServer(path, **kwargs)
        server.start()
        self.addCleanup(server.stop)
        return server, name

    def assert_no_assign(self, server: FakeWaylandServer) -> None:
        assigns = [req for req in server.requests if req[0] == "assign"]
        self.assertEqual(assigns, [], f"nunca deve mover workspace com assign: {server.requests}")

    def test_ativa_workspace_existente_inativo_na_mesma_tela(self):
        server, display = self.start_server(
            workspaces=[
                {"name": "1", "group": "DP-1", "state": WS_STATE_ACTIVE, "empty": True},
                {"name": "3", "group": "DP-1", "state": 0, "empty": False},
            ],
        )
        proc = run_helper(["--output", "DP-1", "--space", "3"], valid_env(display))
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(parse_single_json(proc), {"ok": True})
        self.assertEqual(server.errors, [])
        self.assert_no_assign(server)
        self.assertEqual([r for r in server.requests if r[0] == "create_workspace"], [])
        self.assertIn(("activate", "3"), server.requests)

    def test_aceita_ordem_invertida_de_flags_e_todos_os_espacos_1_a_10(self):
        for space in range(1, 11):
            with self.subTest(space=space):
                server, display = self.start_server(
                    workspaces=[{"name": str(space), "group": "DP-1", "state": 0}],
                )
                args = ["--space", str(space), "--output", "DP-1"] if space % 2 == 0 else ["--output", "DP-1", "--space", str(space)]
                proc = run_helper(args, valid_env(display))
                self.assertEqual(proc.returncode, 0, proc.stdout)
                self.assertEqual(parse_single_json(proc), {"ok": True})
                self.assertIn(("activate", str(space)), server.requests)
                self.assert_no_assign(server)

    def test_ativa_workspace_ja_ativo_sem_evento_done_como_no_jay(self):
        server, display = self.start_server(
            workspaces=[{"name": "1", "group": "DP-1", "state": WS_STATE_ACTIVE}],
        )
        started = time.monotonic()
        proc = run_helper(["--output", "DP-1", "--space", "1"], valid_env(display))
        elapsed = time.monotonic() - started
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(parse_single_json(proc), {"ok": True})
        self.assertLess(elapsed, 1.5)
        self.assertIn(("activate", "1"), server.requests)
        self.assert_no_assign(server)

    def test_cria_e_ativa_workspace_ausente_no_monitor_indicado(self):
        server, display = self.start_server(
            outputs=[
                {"name": "DP-1", "version": 4},
                {"name": "HDMI-A-1", "version": 4},
            ],
            workspaces=[
                {"name": "1", "group": "DP-1", "state": WS_STATE_ACTIVE},
                {"name": "2", "group": "HDMI-A-1", "state": WS_STATE_ACTIVE},
            ],
        )
        proc = run_helper(["--output", "HDMI-A-1", "--space", "5"], valid_env(display))
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(parse_single_json(proc), {"ok": True})
        self.assertEqual(server.errors, [])
        self.assert_no_assign(server)
        self.assertIn(("create_workspace", "HDMI-A-1", "5"), server.requests)
        self.assertIn(("activate", "5"), server.requests)
        create_idx = server.requests.index(("create_workspace", "HDMI-A-1", "5"))
        activate_idx = server.requests.index(("activate", "5"))
        self.assertLess(create_idx, activate_idx)

    def test_cria_e_ativa_com_done_assincrono_depois_do_sync_como_no_jay(self):
        server, display = self.start_server(
            workspaces=[{"name": "1", "group": "DP-1", "state": WS_STATE_ACTIVE}],
            async_done_after_sync=True,
        )
        proc = run_helper(["--output", "DP-1", "--space", "4"], valid_env(display))
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(parse_single_json(proc), {"ok": True})
        self.assertIn(("create_workspace", "DP-1", "4"), server.requests)
        self.assertIn(("activate", "4"), server.requests)
        self.assert_no_assign(server)

    def test_cria_em_monitor_vazio_onde_jay_ja_ativa_na_criacao(self):
        server, display = self.start_server(
            workspaces=[],
            create_sets_active=True,
        )
        proc = run_helper(["--output", "DP-1", "--space", "7"], valid_env(display))
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(parse_single_json(proc), {"ok": True})
        self.assertIn(("create_workspace", "DP-1", "7"), server.requests)
        self.assert_no_assign(server)

    def test_ignora_done_nao_relacionado_antes_do_create_concluir(self):
        server, display = self.start_server(
            workspaces=[{"name": "1", "group": "DP-1", "state": WS_STATE_ACTIVE}],
            send_unrelated_done_before_create=True,
        )
        proc = run_helper(["--output", "DP-1", "--space", "6"], valid_env(display))
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(parse_single_json(proc), {"ok": True})
        self.assert_no_assign(server)

    def test_recusa_other_output_e_nunca_move_workspace_de_outra_tela(self):
        server, display = self.start_server(
            outputs=[
                {"name": "DP-1", "version": 4},
                {"name": "HDMI-A-1", "version": 4},
            ],
            workspaces=[
                {"name": "1", "group": "DP-1", "state": WS_STATE_ACTIVE},
                {"name": "3", "group": "HDMI-A-1", "state": WS_STATE_ACTIVE},
            ],
        )
        proc = run_helper(["--output", "DP-1", "--space", "3"], valid_env(display))
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(parse_single_json(proc), {"ok": False, "reason": "other-output"})
        self.assert_no_assign(server)
        self.assertEqual([r for r in server.requests if r[0] in ("create_workspace", "activate")], [])

    def test_recusa_other_output_mesmo_quando_outro_grupo_nao_tem_output_enter(self):
        server, display = self.start_server(
            outputs=[{"name": "DP-1", "version": 4}],
            extra_unbound_groups=[{"label": "outro"}],
            workspaces=[
                {"name": "1", "group": "DP-1", "state": WS_STATE_ACTIVE},
                {"name": "8", "group": "outro", "state": 0},
            ],
        )
        proc = run_helper(["--output", "DP-1", "--space", "8"], valid_env(display))
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(parse_single_json(proc), {"ok": False, "reason": "other-output"})
        self.assert_no_assign(server)

    def test_recusa_other_output_em_corrida_durante_create(self):
        server, display = self.start_server(
            outputs=[
                {"name": "DP-1", "version": 4},
                {"name": "HDMI-A-1", "version": 4},
            ],
            workspaces=[{"name": "1", "group": "DP-1", "state": WS_STATE_ACTIVE}],
            race_create_other_output="HDMI-A-1",
        )
        proc = run_helper(["--output", "DP-1", "--space", "9"], valid_env(display))
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(parse_single_json(proc), {"ok": False, "reason": "other-output"})
        self.assert_no_assign(server)

    def test_unsupported_quando_protocolo_nao_anunciado(self):
        server, display = self.start_server(advertise_manager=False)
        proc = run_helper(["--output", "DP-1", "--space", "1"], valid_env(display))
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(parse_single_json(proc), {"ok": False, "reason": "unsupported"})

    def test_unsupported_quando_wl_output_antigo_sem_nome(self):
        server, display = self.start_server(outputs=[{"name": "DP-1", "version": 3}])
        proc = run_helper(["--output", "DP-1", "--space", "1"], valid_env(display))
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(parse_single_json(proc), {"ok": False, "reason": "unsupported"})

    def test_unsupported_sem_capacidade_create_workspace(self):
        server, display = self.start_server(
            outputs=[{"name": "DP-1", "version": 4, "group_caps": 0}],
            workspaces=[{"name": "1", "group": "DP-1", "state": WS_STATE_ACTIVE}],
        )
        proc = run_helper(["--output", "DP-1", "--space", "2"], valid_env(display))
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(parse_single_json(proc), {"ok": False, "reason": "unsupported"})

    def test_unsupported_sem_capacidade_activate(self):
        server, display = self.start_server(
            workspaces=[{"name": "2", "group": "DP-1", "state": 0, "caps": 0}],
        )
        proc = run_helper(["--output", "DP-1", "--space", "2"], valid_env(display))
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(parse_single_json(proc), {"ok": False, "reason": "unsupported"})

    def test_output_ausente_ou_sem_grupo(self):
        server, display = self.start_server(outputs=[{"name": "HDMI-A-1", "version": 4}])
        proc = run_helper(["--output", "DP-1", "--space", "1"], valid_env(display))
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(parse_single_json(proc), {"ok": False, "reason": "output"})

        server2, display2 = self.start_server(outputs=[])
        proc2 = run_helper(["--output", "DP-1", "--space", "1"], valid_env(display2))
        self.assertEqual(proc2.returncode, 1)
        self.assertEqual(parse_single_json(proc2), {"ok": False, "reason": "output"})

        server3, display3 = self.start_server(
            outputs=[{"name": "DP-1", "version": 4, "has_group": False}],
        )
        proc3 = run_helper(["--output", "DP-1", "--space", "1"], valid_env(display3))
        self.assertEqual(proc3.returncode, 1)
        self.assertEqual(parse_single_json(proc3), {"ok": False, "reason": "output"})

    def test_output_removido_no_meio_do_fluxo(self):
        server, display = self.start_server(
            remove_target_output_on_manager_bind="DP-1",
        )
        proc = run_helper(["--output", "DP-1", "--space", "1"], valid_env(display))
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(parse_single_json(proc), {"ok": False, "reason": "output"})

        server2, display2 = self.start_server(
            workspaces=[{"name": "1", "group": "DP-1", "state": WS_STATE_ACTIVE}],
            remove_target_group_on_create=True,
        )
        proc2 = run_helper(["--output", "DP-1", "--space", "4"], valid_env(display2))
        self.assertEqual(proc2.returncode, 1)
        self.assertEqual(parse_single_json(proc2), {"ok": False, "reason": "output"})

    def test_unavailable_quando_compositor_recusa_create_ou_activate_ou_envia_finished(self):
        server, display = self.start_server(
            workspaces=[{"name": "1", "group": "DP-1", "state": WS_STATE_ACTIVE}],
            ignore_create=True,
        )
        started = time.monotonic()
        proc = run_helper(["--output", "DP-1", "--space", "4"], valid_env(display))
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(parse_single_json(proc), {"ok": False, "reason": "unavailable"})
        self.assertLess(time.monotonic() - started, 1.5)

        server2, display2 = self.start_server(
            workspaces=[{"name": "2", "group": "DP-1", "state": 0}],
            ignore_activate=True,
        )
        started = time.monotonic()
        proc2 = run_helper(["--output", "DP-1", "--space", "2"], valid_env(display2))
        self.assertEqual(proc2.returncode, 1)
        self.assertEqual(parse_single_json(proc2), {"ok": False, "reason": "unavailable"})
        self.assertLess(time.monotonic() - started, 1.5)

        server3, display3 = self.start_server(send_finished_on_bind=True)
        proc3 = run_helper(["--output", "DP-1", "--space", "1"], valid_env(display3))
        self.assertEqual(proc3.returncode, 1)
        self.assertEqual(parse_single_json(proc3), {"ok": False, "reason": "unavailable"})

        server4, display4 = self.start_server(
            workspaces=[{"name": "1", "group": "DP-1", "state": WS_STATE_ACTIVE}],
            send_finished_on_commit=True,
        )
        proc4 = run_helper(["--output", "DP-1", "--space", "4"], valid_env(display4))
        self.assertEqual(proc4.returncode, 1)
        self.assertEqual(parse_single_json(proc4), {"ok": False, "reason": "unavailable"})

        # Workspace sem grupo (ex.: dummy_output no Jay) não deve ser movido
        server5, display5 = self.start_server(
            workspaces=[
                {"name": "1", "group": "DP-1", "state": WS_STATE_ACTIVE},
                {"name": "4", "group": None, "state": 0},
            ],
        )
        proc5 = run_helper(["--output", "DP-1", "--space", "4"], valid_env(display5))
        self.assertEqual(proc5.returncode, 1)
        self.assertEqual(parse_single_json(proc5), {"ok": False, "reason": "unavailable"})
        self.assert_no_assign(server5)

    def test_disconnected_sem_compositor_ou_queda_de_socket(self):
        started = time.monotonic()
        proc = run_helper(["--output", "DP-1", "--space", "1"], valid_env(), timeout=5)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(parse_single_json(proc), {"ok": False, "reason": "disconnected"})
        self.assertLess(time.monotonic() - started, 1.5)

        server, display = self.start_server(close_immediately=True)
        proc2 = run_helper(["--output", "DP-1", "--space", "1"], valid_env(display), timeout=5)
        self.assertEqual(proc2.returncode, 1)
        self.assertEqual(parse_single_json(proc2), {"ok": False, "reason": "disconnected"})

        server2, display2 = self.start_server(
            workspaces=[{"name": "1", "group": "DP-1", "state": WS_STATE_ACTIVE}],
            close_on_commit=True,
        )
        proc3 = run_helper(["--output", "DP-1", "--space", "4"], valid_env(display2), timeout=5)
        self.assertEqual(proc3.returncode, 1)
        self.assertEqual(parse_single_json(proc3), {"ok": False, "reason": "disconnected"})

    def test_timeout_limitado_a_3s_em_socket_mudo(self):
        server, display = self.start_server(stall_forever=True)
        started = time.monotonic()
        proc = run_helper(["--output", "DP-1", "--space", "1"], valid_env(display), timeout=6)
        elapsed = time.monotonic() - started
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(parse_single_json(proc), {"ok": False, "reason": "timeout"})
        self.assertGreaterEqual(elapsed, 2.7)
        self.assertLess(elapsed, 4.5)

    def test_timeout_limitado_a_3s_quando_compositor_trava_no_commit(self):
        server, display = self.start_server(
            workspaces=[{"name": "1", "group": "DP-1", "state": WS_STATE_ACTIVE}],
            stall_on_commit=True,
        )
        started = time.monotonic()
        proc = run_helper(["--output", "DP-1", "--space", "4"], valid_env(display), timeout=6)
        elapsed = time.monotonic() - started
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(parse_single_json(proc), {"ok": False, "reason": "timeout"})
        self.assertGreaterEqual(elapsed, 2.7)
        self.assertLess(elapsed, 4.5)


if __name__ == "__main__":
    unittest.main()
