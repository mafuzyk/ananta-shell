"""Portable Niri/MangoWC/labwc identity under private temporary roots only."""
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent))
import session_identity as mod


class PortableIdentityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="validar-jay-", dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.rt = self.root / "runtime"
        self.rt.mkdir(mode=0o700)
        for folder in ("home", "state", "config", "cache"):
            (self.root / folder).mkdir(mode=0o700)
        self.python = str(Path(sys.executable).resolve())
        self.binaries = {}
        self.peers = {}
        stack = ExitStack()
        self.addCleanup(stack.close)
        for index, (backend, name, display) in enumerate((
                ("niri", "niri", "wayland-1000"),
                ("mangowc", "mango", "wayland-1001"),
                ("labwc", "labwc", "wayland-1002"))):
            peer = stack.enter_context(self.peer_process(name, display, f"p{index}"))
            self.peers[backend] = (peer[0], display)
            self.binaries[backend] = peer[1]

    def env_for(self, backend="niri", display=None):
        if display is None:
            display = self.peers[backend][1]
        return {
            "HOME": str(self.root / "home"),
            "XDG_STATE_HOME": str(self.root / "state"),
            "XDG_CONFIG_HOME": str(self.root / "config"),
            "XDG_CACHE_HOME": str(self.root / "cache"),
            "XDG_RUNTIME_DIR": str(self.rt),
            "WAYLAND_DISPLAY": display,
            "XDG_SESSION_TYPE": "wayland",
            "ANANTA_SESSION_BACKEND": backend,
            "ANANTA_SESSION_ROLE": "attached",
            "ANANTA_DAILY": "1",
            "ANANTA_DESKTOP": "1",
            "ANANTA_SESSION_PID": str(self.peers[backend][0].pid),
            "ANANTA_COMPOSITOR_EXE": str(self.binaries[backend].resolve()),
        }

    def endpoint(self, path):
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(server.close)
        server.settimeout(0.25)
        server.bind(str(path))
        server.listen(64)
        return server

    @contextmanager
    def peer_process(self, name, display, tag):
        prefix = self.root / "comps" / tag
        prefix.mkdir(parents=True, mode=0o755)
        binary = prefix / name
        shutil.copyfile(self.python, binary)
        binary.chmod(0o755)
        script = (
            "import socket,sys\n"
            "path=sys.argv[1]\n"
            "s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)\n"
            "s.bind(path)\n"
            "s.listen(16)\n"
            "print('ready',flush=True)\n"
            "sys.stdin.readline()\n"
        )
        child = subprocess.Popen(
            [str(binary), "-S", "-B", "-c", script, str(self.rt / display)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
            env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8",
                 "PYTHONHOME": sys.base_prefix, "HOME": str(self.root)})
        try:
            ready = select.select([child.stdout], [], [], 3)[0]
            self.assertTrue(ready)
            self.assertEqual(child.stdout.readline().strip(), "ready")
            yield child, binary, prefix
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=2)
            for stream in (child.stdin, child.stdout):
                if stream:
                    stream.close()

    def test_each_portable_backend_validates_the_live_peer(self):
        for backend in mod.PORTABLE_BACKENDS:
            with self.subTest(backend=backend):
                env = self.env_for(backend)
                self.assertEqual(mod.identify(env),
                    dict(version=1, backend=backend, role="attached",
                         identityValid=True, reason=""))
                manual = env | {"XDG_SESSION_TYPE": "tty"}
                self.assertTrue(mod.identify(manual)["identityValid"])

    def test_invalid_role_daily_markers_runtime_display_and_executable(self):
        base = self.env_for("niri")
        early = (
            {"ANANTA_SESSION_ROLE": "managed"},
            {"ANANTA_SESSION_ROLE": "lab"},
            {"ANANTA_SESSION_ROLE": "editor"},
            {"ANANTA_DAILY": "0"},
            {"ANANTA_DAILY": ""},
            {"ANANTA_DAILY": None},
            {"MAFU_NESTED": "1"},
            {"ANANTA_GUEST": "1"},
            {"ANANTA_LAB_PIN": "1:2:3"},
            {"WAYLAND_SOCKET": "2"},
            {"WAYLAND_SOCKET": ""},
            {"XDG_SESSION_TYPE": "x11"},
            {"ANANTA_SESSION_PID": "0"},
            {"ANANTA_SESSION_PID": "1"},
            {"WAYLAND_DISPLAY": "../wayland-1000"},
            {"WAYLAND_DISPLAY": str(self.rt / "wayland-1000")},
            {"ANANTA_COMPOSITOR_EXE": ""},
            {"ANANTA_COMPOSITOR_EXE": "relative/niri"},
            {"ANANTA_COMPOSITOR_EXE": "/usr/bin/false"},
            {"ANANTA_COMPOSITOR_EXE": self.binaries["labwc"].resolve().__str__()},
            {"ANANTA_SESSION_BACKEND": "mango"},
            {"ANANTA_SESSION_BACKEND": "hyprland"},
            {"JAY_SHELL_SESSION": "1"},
        )
        with patch.object(mod, "_peer", side_effect=AssertionError("unexpected IPC")):
            for fields in early:
                with self.subTest(fields=fields):
                    self.assertFalse(mod.identify(base | fields)["identityValid"])
            self.rt.chmod(0o755)
            try:
                self.assertFalse(mod.identify(base)["identityValid"])
            finally:
                self.rt.chmod(0o700)
            self.assertFalse(mod.identify({})["identityValid"])
        for fields in (
            {"ANANTA_SESSION_PID": str(self.peers["niri"][0].pid + 1)},
            {"ANANTA_SESSION_PID": str(self.peers["mangowc"][0].pid)},
            {"ANANTA_SESSION_PID": str(os.getppid())},
        ):
            with self.subTest(fields=fields):
                self.assertFalse(mod.identify(base | fields)["identityValid"])
        (self.rt / "wayland-1099").symlink_to("wayland-1000")
        self.assertFalse(mod.identify(base | {"WAYLAND_DISPLAY": "wayland-1099"})["identityValid"])

    def test_portable_desktop_returns_attached_daily_and_clears_parent_hyprland(self):
        fake_parent = self.root / "Hyprland"
        fake_parent.write_text("#!/bin/sh\nexit 0\n")
        fake_parent.chmod(0o755)
        source = {
            "HOME": str(self.root / "home"),
            "XDG_STATE_HOME": str(self.root / "state"),
            "XDG_RUNTIME_DIR": str(self.rt),
            "WAYLAND_DISPLAY": "wayland-1000",
            "XDG_SESSION_TYPE": "tty",
            "HYPRLAND_INSTANCE_SIGNATURE": "parent-hyprland",
            "HYPRLAND_CMD": "Hyprland",
            "ANANTA_SESSION_BACKEND": "hyprland",
            "ANANTA_SESSION_ROLE": "attached",
            "ANANTA_SESSION_PID": "1",
            "ANANTA_COMPOSITOR_EXE": str(fake_parent),
        }
        original = dict(source)
        selected = mod.portable_desktop(source, "niri")
        self.assertEqual(source, original)
        self.assertEqual(selected["ANANTA_SESSION_BACKEND"], "niri")
        self.assertEqual(selected["ANANTA_SESSION_ROLE"], "attached")
        self.assertEqual(selected["ANANTA_DAILY"], "1")
        self.assertEqual(selected["ANANTA_DESKTOP"], "1")
        self.assertEqual(selected["ANANTA_SESSION_PID"], str(self.peers["niri"][0].pid))
        self.assertEqual(selected["ANANTA_COMPOSITOR_EXE"], str(self.binaries["niri"].resolve()))
        self.assertEqual(selected["XDG_SESSION_TYPE"], "wayland")
        self.assertEqual(selected["QT_QPA_PLATFORM"], "wayland")
        self.assertNotIn("HYPRLAND_INSTANCE_SIGNATURE", selected)
        self.assertNotIn("HYPRLAND_CMD", selected)
        self.assertEqual(mod.identify(selected)["identityValid"], True)
        missing = dict(source, ANANTA_COMPOSITOR_EXE="/nonexistent/Hyprland")
        self.assertEqual(mod.portable_desktop(missing, "niri")["ANANTA_COMPOSITOR_EXE"],
                         str(self.binaries["niri"].resolve()))
        mango_source = {
            **source,
            "ANANTA_SESSION_BACKEND": "mangowc",
            "WAYLAND_DISPLAY": self.peers["mangowc"][1],
            "ANANTA_COMPOSITOR_EXE": str(self.binaries["mangowc"]),
        }
        self.assertEqual(mod.portable_desktop(mango_source, "mangowc")["ANANTA_SESSION_BACKEND"],
                         "mangowc")

    def test_portable_desktop_refuses_mixed_or_foreign_sessions(self):
        base = {
            "HOME": str(self.root / "home"),
            "XDG_RUNTIME_DIR": str(self.rt),
            "WAYLAND_DISPLAY": "wayland-1000",
            "XDG_SESSION_TYPE": "wayland",
        }
        for fields in (
            {"JAY_SHELL_SESSION": "1"},
            {"WAYLAND_SOCKET": ""},
            {"MAFU_NESTED": "1"},
            {"ANANTA_GUEST": "1"},
            {"ANANTA_LAB_PIN": "1:2:3"},
            {"XDG_SESSION_TYPE": "x11"},
            {"WAYLAND_DISPLAY": "../wayland-1000"},
            {"ANANTA_COMPOSITOR_EXE": "/usr/bin/false"},
            {"ANANTA_COMPOSITOR_EXE": "relative/niri"},
        ):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                mod.portable_desktop(base | fields, "niri")
        for backend in ("hyprland", "jay", "", "none", "NIRI", "mango", None):
            with self.subTest(backend=backend), self.assertRaises(ValueError):
                mod.portable_desktop(base, backend)

    def test_local_atomic_snapshot_executable_without_root_escalation(self):
        prefix = self.root / "local-prefix"
        old = prefix / "old"
        new = prefix / "new"
        for folder in (old, new):
            folder.mkdir(parents=True, mode=0o755)
        first = old / "niri"
        second = new / "niri"
        for path in (first, second):
            path.write_text("#!/bin/sh\nexit 0\n")
            path.chmod(0o755)
        self.assertTrue(mod._same_executable(first, second))
        self.assertFalse(mod._same_executable(first, new / "other"))
        world = prefix / "world" / "niri"
        world.parent.mkdir(mode=0o777)
        world.parent.chmod(0o777)
        world.write_text("#!/bin/sh\nexit 0\n")
        world.chmod(0o755)
        self.assertFalse(mod._same_executable(first, world))
        with tempfile.TemporaryDirectory(prefix="validar-jay-", dir="/tmp") as other:
            other_path = Path(other) / "niri"
            other_path.write_text("#!/bin/sh\nexit 0\n")
            other_path.chmod(0o755)
            self.assertFalse(mod._same_executable(first, other_path))
        # A user-owned copy cannot impersonate a system executable.
        fake = self.root / "fake-proc"
        fake.mkdir(mode=0o755)
        copied = fake / Path(self.python).name
        copied.write_text("#!/bin/sh\nexit 0\n")
        copied.chmod(0o755)
        (fake / "exe").symlink_to(copied)
        self.assertFalse(mod._same_executable(fake / "exe", Path(self.python)))
        self.assertTrue(mod._safe_executable_path(self.binaries["niri"]))
        self.assertFalse(mod._safe_executable_path(world))

    def test_isolated_user_prefix_peer_resolved_without_trusting_source(self):
        with self.peer_process("niri", "wayland-2000", "isolated") as (child, binary, prefix):
            source = {
                "HOME": str(self.root / "home"),
                "XDG_STATE_HOME": str(self.root / "state"),
                "XDG_RUNTIME_DIR": str(self.rt),
                "WAYLAND_DISPLAY": "wayland-2000",
                "XDG_SESSION_TYPE": "tty",
                "HYPRLAND_INSTANCE_SIGNATURE": "parent",
            }
            selected = mod.portable_desktop(source, "niri")
            self.assertEqual(selected["ANANTA_SESSION_PID"], str(child.pid))
            self.assertEqual(selected["ANANTA_COMPOSITOR_EXE"], str(binary.resolve()))
            self.assertTrue(mod.identify(selected)["identityValid"])
            prefix.chmod(0o777)
            self.assertFalse(mod.identify(selected)["identityValid"])
            binary.chmod(0o777)
            with self.assertRaises(ValueError):
                mod.portable_desktop(source, "niri")

    def test_hyprland_named_peer_cannot_satisfy_portable_backend(self):
        with self.peer_process("Hyprland", "wayland-3000", "hypr") as (child, binary, prefix):
            source = {
                "HOME": str(self.root / "home"),
                "XDG_RUNTIME_DIR": str(self.rt),
                "WAYLAND_DISPLAY": "wayland-3000",
                "XDG_SESSION_TYPE": "wayland",
            }
            for backend in mod.PORTABLE_BACKENDS:
                with self.subTest(backend=backend), self.assertRaises(ValueError):
                    mod.portable_desktop(source, backend)

    def test_unrelated_basename_is_never_accepted_as_portable(self):
        with self.peer_process("compositor", "wayland-4000", "arbitrary") as (child, binary, prefix):
            source = {
                "HOME": str(self.root / "home"),
                "XDG_RUNTIME_DIR": str(self.rt),
                "WAYLAND_DISPLAY": "wayland-4000",
                "XDG_SESSION_TYPE": "wayland",
            }
            for backend in mod.PORTABLE_BACKENDS:
                with self.subTest(backend=backend), self.assertRaises(ValueError):
                    mod.portable_desktop(source, backend)
            env = {
                **source,
                "ANANTA_SESSION_BACKEND": "niri",
                "ANANTA_SESSION_ROLE": "attached",
                "ANANTA_DAILY": "1",
                "ANANTA_SESSION_PID": str(child.pid),
                "ANANTA_COMPOSITOR_EXE": str(binary),
            }
            self.assertFalse(mod.identify(env)["identityValid"])

    def test_cli_identity_and_monitor_work_for_portable_backend(self):
        env = {**os.environ, **self.env_for("niri")}
        command = [sys.executable, "-I", "-S", "-B", mod.__file__]
        result = subprocess.run(command, env=env, capture_output=True, text=True,
                                timeout=4, check=True)
        self.assertEqual(json.loads(result.stdout), dict(
            version=1, backend="niri", role="attached",
            identityValid=True, reason=""))
        with subprocess.Popen(command + ["--watch"], env=env,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, text=True) as child:
            try:
                self.assertTrue(select.select([child.stdout], [], [], 3)[0])
                reply = json.loads(child.stdout.readline())
                self.assertTrue(reply["identityValid"])
                self.assertEqual(reply["backend"], "niri")
                self.assertTrue(0 < reply["generation"] <= 2147483645)
                child.stdin.close()
                self.assertEqual(child.wait(timeout=2), 0)
                self.assertEqual(child.stdout.read(), "")
            finally:
                if child.poll() is None:
                    child.terminate()
                    child.wait(timeout=2)


PREFIX = Path(os.environ.get("ANANTA_TEST_PREFIX", "/usr"))
COMPOSITORS = PREFIX / "bin"
COMPOSITOR_LIBS = PREFIX / "lib"
REAL_BINARIES = {
    "niri": COMPOSITORS / "niri",
    "mangowc": COMPOSITORS / "mango",
    "labwc": COMPOSITORS / "labwc",
}


@unittest.skipUnless(os.environ.get("ANANTA_TEST_PREFIX") and all(path.is_file() for path in REAL_BINARIES.values()),
                     "real compositor fixtures are unavailable")
class RealPortableIdentityTests(unittest.TestCase):
    """Launch the real headless-free fixtures inside a private runtime only."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="validar-jay-", dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.rt = self.root / "runtime"
        self.rt.mkdir(mode=0o700)
        for folder in ("home", "state", "config", "cache"):
            (self.root / folder).mkdir(mode=0o700)
        self.children = []
        self.addCleanup(self.stop)

    def stop(self):
        for child in reversed(self.children):
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=3)
        self.children.clear()

    def environment(self, **extra):
        env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(self.root / "home"),
            "XDG_CONFIG_HOME": str(self.root / "config"),
            "XDG_CACHE_HOME": str(self.root / "cache"),
            "XDG_STATE_HOME": str(self.root / "state"),
            "XDG_DATA_HOME": str(self.root / "data"),
            "XDG_RUNTIME_DIR": str(self.rt),
            "XDG_SESSION_TYPE": "tty",
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "LD_LIBRARY_PATH": str(COMPOSITOR_LIBS),
            "WLR_BACKENDS": "headless",
            "WLR_RENDERER": "pixman",
            "WLR_LIBINPUT_NO_DEVICES": "1",
            "MESA_SHADER_CACHE_DISABLE": "true",
            "MESA_GLSL_CACHE_DISABLE": "true",
        }
        env.update(extra)
        return env

    def wait_socket(self, pattern, timeout=8):
        deadline = __import__("time").monotonic() + timeout
        while __import__("time").monotonic() < deadline:
            matches = sorted(path for path in self.rt.glob(pattern) if path.is_socket())
            if matches:
                return matches[0]
            __import__("time").sleep(0.05)
        self.fail(f"no Wayland socket matching {pattern}")

    def launch(self, argv, env, timeout=8):
        child = subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.children.append(child)
        return child

    def verify_live(self, backend, binary, source):
        selected = mod.portable_desktop(source, backend)
        self.assertEqual(selected["ANANTA_COMPOSITOR_EXE"], str(binary.resolve()))
        self.assertEqual(selected["ANANTA_SESSION_ROLE"], "attached")
        self.assertEqual(selected["ANANTA_DAILY"], "1")
        self.assertTrue(int(selected["ANANTA_SESSION_PID"]) > 1)
        self.assertTrue(mod.identify(selected)["identityValid"])
        watched = subprocess.run(
            [sys.executable, "-I", "-S", "-B", mod.__file__],
            env={**os.environ, **selected}, capture_output=True, text=True,
            timeout=4, check=True)
        self.assertTrue(json.loads(watched.stdout)["identityValid"])
        return selected

    def test_real_labwc_headless(self):
        env = self.environment()
        self.launch([str(REAL_BINARIES["labwc"]), "-C", str(self.root / "config")], env)
        socket_path = self.wait_socket("wayland-*")
        source = {
            "HOME": env["HOME"], "XDG_CONFIG_HOME": env["XDG_CONFIG_HOME"],
            "XDG_CACHE_HOME": env["XDG_CACHE_HOME"], "XDG_STATE_HOME": env["XDG_STATE_HOME"],
            "XDG_RUNTIME_DIR": env["XDG_RUNTIME_DIR"],
            "WAYLAND_DISPLAY": socket_path.name, "XDG_SESSION_TYPE": "tty",
            "HYPRLAND_INSTANCE_SIGNATURE": "parent",
        }
        selected = self.verify_live("labwc", REAL_BINARIES["labwc"], source)
        self.assertNotIn("HYPRLAND_INSTANCE_SIGNATURE", selected)

    def test_real_mangowc_headless(self):
        env = self.environment()
        self.launch([str(REAL_BINARIES["mangowc"])], env)
        socket_path = self.wait_socket("wayland-*")
        source = {
            "HOME": env["HOME"], "XDG_CONFIG_HOME": env["XDG_CONFIG_HOME"],
            "XDG_CACHE_HOME": env["XDG_CACHE_HOME"], "XDG_STATE_HOME": env["XDG_STATE_HOME"],
            "XDG_RUNTIME_DIR": env["XDG_RUNTIME_DIR"],
            "WAYLAND_DISPLAY": socket_path.name, "XDG_SESSION_TYPE": "tty",
            "HYPRLAND_INSTANCE_SIGNATURE": "parent",
        }
        self.verify_live("mangowc", REAL_BINARIES["mangowc"], source)

    def test_real_niri_nested_inside_private_headless_host(self):
        host_env = self.environment()
        self.launch([str(REAL_BINARIES["labwc"]), "-C", str(self.root / "config")], host_env)
        host_socket = self.wait_socket("wayland-*")
        niri_env = self.environment(
            WAYLAND_DISPLAY=host_socket.name, XDG_SESSION_TYPE="wayland",
            XDG_CONFIG_HOME=str(self.root / "niri-config"))
        (self.root / "niri-config").mkdir(mode=0o700)
        self.launch([str(REAL_BINARIES["niri"])], niri_env)
        deadline = __import__("time").monotonic() + 10
        own = None
        while __import__("time").monotonic() < deadline:
            candidates = [p for p in self.rt.glob("wayland-*")
                          if p.is_socket() and p.name != host_socket.name]
            if candidates:
                own = sorted(candidates)[0]
                break
            __import__("time").sleep(0.05)
        self.assertIsNotNone(own, "niri did not publish a nested Wayland socket")
        source = {
            "HOME": niri_env["HOME"], "XDG_CONFIG_HOME": niri_env["XDG_CONFIG_HOME"],
            "XDG_CACHE_HOME": niri_env["XDG_CACHE_HOME"], "XDG_STATE_HOME": niri_env["XDG_STATE_HOME"],
            "XDG_RUNTIME_DIR": niri_env["XDG_RUNTIME_DIR"],
            "WAYLAND_DISPLAY": own.name, "XDG_SESSION_TYPE": "tty",
            "HYPRLAND_INSTANCE_SIGNATURE": "parent",
        }
        self.verify_live("niri", REAL_BINARIES["niri"], source)


if __name__ == "__main__":
    unittest.main()
