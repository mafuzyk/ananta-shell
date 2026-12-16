"""Opt-in offscreen test; requires the private transient cgroup created by testar-portabilidade.py."""
import contextlib
import json
import os
from pathlib import Path
import select
import shutil
import socket
import struct
import subprocess
import tempfile
import time
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "adapters/hyprland"
MIB = 1024 * 1024


def memory_budget():
    group = Path("/sys/fs/cgroup") / Path("/proc/self/cgroup").read_text().strip().split("::")[1][1:]
    cap = (group / "memory.max").read_text().strip()
    # The stand-alone invocation and the smaller suite share
    # the same host margin. Never admit an unbounded or larger cgroup.
    if cap not in {str(288 * MIB), str(384 * MIB)}:
        raise RuntimeError("Wrong cgroup limit: memory.max")
    return int(cap) // MIB


def headroom():
    mem = Path("/proc/meminfo").read_text().split("MemAvailable:")[1].split()[0]
    psi = Path("/proc/pressure/memory").read_text().splitlines()
    if int(mem) < (6144 + memory_budget()) * 1024 or any(float(row.split()[1][6:]) > .10 for row in psi):
        raise RuntimeError("Headroom or PSI outside the lab budget")


def check_limits():
    group = Path("/sys/fs/cgroup") / Path("/proc/self/cgroup").read_text().strip().split("::")[1][1:]
    expected = {"memory.swap.max": "0", "pids.max": "48"}
    for name, value in expected.items():
        if (group / name).read_text().strip() != value:
            raise RuntimeError("Wrong cgroup limit: " + name)
    quota, period = (group / "cpu.max").read_text().split()
    if int(quota) > int(period):
        raise RuntimeError("CPU over one core")
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    headroom()


def private_env(tmp, mode):
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen",
           "QT_QUICK_BACKEND": "software", "QT_QPA_OFFSCREEN_NO_GLX": "1",
           "QSG_RENDER_LOOP": "basic", "QML_DISABLE_DISK_CACHE": "1", "MAFU_NESTED": "1",
           "WAYLAND_DISPLAY": str(tmp / "no-display"), "ANANTA_FIXTURE": mode, "HYPRLAND_INSTANCE_SIGNATURE": tmp.name}
    for key in ("HOME", "XDG_RUNTIME_DIR", "XDG_CACHE_HOME", "XDG_DATA_HOME",
                "XDG_STATE_HOME", "XDG_CONFIG_HOME", "TMPDIR"):
        directory = tmp / key.lower()
        directory.mkdir(mode=0o700)
        env[key] = str(directory)
    for key in ("DBUS_SESSION_BUS_ADDRESS", "DBUS_SYSTEM_BUS_ADDRESS"):
        env[key] = "unix:path=" + str(tmp / "no-bus")
    return env


SHELL = """
import QtQuick
import Quickshell

ShellRoot {
    id: test
    readonly property string mode: Quickshell.env("ANANTA_FIXTURE")
    property bool partial: false
    property string savedId: ""
    QtObject {
        id: ctx
        property string backend: "hyprland"
        property string role: test.mode === "editor" ? "editor" : "lab"
        property bool identityValid: true
        property int generation: test.mode === "renewed" ? 9 : 8
        property var outputs: [{id:"DP-1",name:"DP-1",x:0,y:0,width:1920,height:1080,scale:1}]
    }
    Loader { id: adapter }
    Component.onCompleted: adapter.setSource(Qt.resolvedUrl("Adapter.qml"), {sessionContext:ctx})
    Timer {
        interval: 25; repeat: true; running: true
        onTriggered: {
            if (!adapter.item) return
            const s = adapter.item.snapshot
            const result = adapter.item.perform("focus", "fixture", ctx.generation)
            if (test.mode === "editor" || !ctx.identityValid) {
                if (s.phase !== "detached" || s.outputs.length || s.spaces.length || s.windows.length
                    || result !== "stale") return
            } else if (test.mode === "missing") {
                if (s.phase !== "ready" || s.outputs.length !== 1 || result !== "unsupported"
                    || s.capabilities.observeWindows.state !== "unavailable") return
            } else {
                if (s.phase !== "ready" || s.windows.length !== 1 || s.spaces.length !== 2) return
                const w = s.windows[0], space = s.spaces.find(x => x.name === "1")
                const named = s.spaces.find(x => x.name === "escrita")
                if (result !== "unsupported" || s.generation !== ctx.generation || !space || !named
                    || w.appId !== "org.Fixture" || !space.focused || !space.active || named.focused
                    || named.kind !== "normal" || named.id === space.id || named.id === named.name
                    || space.id === space.name || space.outputIds[0] !== "DP-1"
                    || w.spaceId !== space.id || w.outputIds[0] !== "DP-1") return
                if (test.mode === "renewed") {
                    if (w.title !== "Fresh" || w.active || adapter.item.perform("focus",w.id,8) !== "stale")
                        return
                } else {
                    if (!test.savedId && w.title === "First" && !w.active) {
                        test.savedId = w.id
                        gc()  // Native object identity must survive collection of temporary JS wrappers.
                        console.info("HYPR_OBSERVED")
                    } else if (!test.partial && w.id === test.savedId && !w.active && w.title === "Pending") {
                        test.partial = true
                        console.info("HYPR_PARTIAL")
                    } else if (test.partial && w.id === test.savedId && w.active && w.title === "Second") {
                        ctx.identityValid = false
                    }
                    return
                }
            }
            stop()
            console.info("HYPR_OK")
            Qt.callLater(Qt.quit)
        }
    }
}
"""

SPACE = {"id": 1, "name": "1", "address": "0x1101"}
REPLIES = {
    b"j/status": {"configProvider": "lua"},
    b"j/monitors": [{"id": 0, "name": "DP-1", "x": 0, "y": 0, "width": 1920,
                     "height": 1080, "scale": 1, "focused": True, "activeWorkspace": SPACE}],
    b"j/workspaces": [{**SPACE, "monitor": "DP-1", "monitorID": 0, "windows": 1},
                      {"id": -1302, "name": "escrita", "address": "0x1102",
                       "monitor": "DP-1", "monitorID": 0, "windows": 0}],
    b"j/clients": [{"address": "0x123a", "title": "First", "class": "org.Fixture",
                    "mapped": True, "hidden": False, "workspace": SPACE, "monitor": 0,
                    "at": [0, 0], "size": [640, 480], "focusHistoryID": 0}],
}


@unittest.skipUnless(os.getenv("ANANTA_HYPRLAND_OFFSCREEN") == "1", "private cgroup required")
class AdapterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        check_limits()

    def run_case(self, mode):
        headroom()
        with tempfile.TemporaryDirectory(prefix="aq-", dir="/tmp") as directory, \
                contextlib.ExitStack() as stack:
            tmp = Path(directory)
            env = private_env(tmp, mode)
            ipc = Path(env["XDG_RUNTIME_DIR"]) / "hypr" / tmp.name
            ipc.mkdir(mode=0o700, parents=True)
            for filename in ("Adapter.qml", "Snapshot.js", "Native.qml"):
                shutil.copyfile(SOURCE / filename, tmp / filename)
            if mode == "missing":
                (tmp / "Native.qml").write_text("import Ananta.Fixture.NotInstalled\nQtObject {}")
            (tmp / "shell.qml").write_text(SHELL)

            listeners = []
            for name in (".socket.sock", ".socket2.sock"):
                peer = stack.enter_context(socket.socket(socket.AF_UNIX))
                peer.bind(str(ipc / name))
                peer.listen(8)
                listeners.append(peer)
            log = stack.enter_context((tmp / "log").open("wb"))
            child = subprocess.Popen(["/usr/bin/qs", "-p", str(tmp / "shell.qml")], cwd=tmp,
                                     env=env, stdout=log, stderr=log, stdin=subprocess.DEVNULL)
            requests, events, stage = [], None, 0
            native = mode in ("native", "renewed")
            try:
                deadline = time.monotonic() + 5
                while child.poll() is None and time.monotonic() < deadline:
                    headroom()
                    for server in select.select(listeners, [], [], .025)[0]:
                        conn = stack.enter_context(server.accept()[0])
                        conn.settimeout(.5)
                        pid, uid, _ = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
                        self.assertEqual((pid, uid), (child.pid, os.getuid()))
                        self.assertTrue(native, "unapproved native load")
                        if server == listeners[1]:
                            self.assertIsNone(events)
                            events = conn
                            continue
                        request = conn.recv(512)
                        self.assertIn(request, REPLIES, "unexpected IPC request")
                        requests.append(request)
                        reply = REPLIES[request]
                        if mode == "renewed" and request == b"j/clients":
                            reply = [{**reply[0], "title": "Fresh"}]
                        conn.sendall(json.dumps(reply).encode())
                        conn.close()
                    markers = (tmp / "log").read_bytes()
                    if events and stage == 0 and b"HYPR_OBSERVED" in markers:
                        events.sendall(b"windowtitlev2>>ffee,early\nwindowtitlev2>>123a,Pending\n")
                        stage = 1
                    elif events and stage == 1 and b"HYPR_PARTIAL" in markers:
                        events.sendall(b"activewindowv2>>123a\nwindowtitlev2>>123a,Second\n")
                        stage = 2
            finally:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=2)
            output = (tmp / "log").read_text(errors="replace")[-2500:]
            self.assertEqual(child.returncode, 0, output)
            self.assertIn("HYPR_OK", output)
            self.assertNotRegex(output, r"TypeError|ReferenceError|Binding loop|Cannot assign")
            self.assertEqual(stage, 2 if mode == "native" else 0)
            self.assertCountEqual(requests, list(REPLIES) if native else [])

    def test_editor_does_not_open_ipc(self):
        self.run_case("editor")

    def test_missing_module_falls_back(self):
        self.run_case("missing")

    def test_native_reactive_read_only_and_fresh_process(self):
        self.run_case("native")
        self.run_case("renewed")


if __name__ == "__main__":
    unittest.main()
