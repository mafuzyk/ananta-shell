"""Testes simulados de screen_record.py: sem captura, subprocesso, sinal ou IPC reais."""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
import screen_record as mod


class FakeChild:
    """Filho simulado; os sinais são registrados em memória, nunca enviados."""

    def __init__(self, pid=1_500_000_000, returncode=None, on_signal=None, on_poll=None):
        self.pid = pid
        self.returncode = returncode
        self.signals = []
        self.on_signal = on_signal
        self.on_poll = on_poll
        self.wait_calls = []

    def poll(self):
        if self.on_poll is not None:
            self.on_poll(self)
        return self.returncode

    def send_signal(self, sig):
        self.signals.append(sig)
        if self.returncode is None and self.on_signal is not None:
            code = self.on_signal(self, sig)
            if code is not None:
                self.returncode = code

    def wait(self, timeout=None):
        self.wait_calls.append(timeout)
        return self.returncode


class FakeSpawn:
    def __init__(self, child=None, on_spawn=None, error=None):
        self.calls = []
        self.child = child
        self.on_spawn = on_spawn
        self.error = error

    def __call__(self, argv, env):
        self.calls.append((list(argv), dict(env)))
        if self.error is not None:
            raise self.error
        if self.on_spawn is not None:
            return self.on_spawn(argv, env)
        return self.child


def arg_value(argv, flag):
    return argv[argv.index(flag) + 1]


def temp_of(argv):
    return Path(arg_value(argv, "--file"))


def write_video(path, fmt, payload=b"conteudo-falso", prefix=True):
    if not prefix:
        path.write_bytes(payload)
    elif fmt == "mkv":
        path.write_bytes(b"\x1a\x45\xdf\xa3" + payload)
    else:
        path.write_bytes(b"\x00\x00\x00\x18ftypisom" + payload)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="ananta-screen-record-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        os.chmod(self.root, 0o700)
        self.runtime = self.root / "runtime"
        self.runtime.mkdir(mode=0o700)
        os.chmod(self.runtime, 0o700)
        self.home = self.root / "home"
        self.home.mkdir(mode=0o700)
        self.videos = self.root / "videos"
        self.env = {
            "HOME": str(self.home),
            "XDG_RUNTIME_DIR": str(self.runtime),
            "XDG_VIDEOS_DIR": str(self.videos),
            "WAYLAND_DISPLAY": "wayland-1",
            "XDG_SESSION_TYPE": "wayland",
            "JAY_SHELL_SESSION": "1",
            "ANANTA_SESSION_PID": str(os.getpid()),
            "ANANTA_RECORDER": mod.RECORDER,
            "PATH": "/usr/bin:/bin",
            "LC_ALL": "C.UTF-8",
            "MAFU_JAY": "/usr/bin/jay",
        }
        # Salvaguardas: qualquer tentativa de processo, sinal de grupo ou IPC
        # reais falha imediatamente, salvo quando o próprio teste mocka o alvo.
        self.identify_patch = patch.object(
            mod.session_identity, "identify",
            side_effect=AssertionError("IPC real proibido no teste"))
        self.identify = self.identify_patch.start()
        self.addCleanup(self.identify_patch.stop)
        self.getpgid_patch = patch.object(mod.os, "getpgid", side_effect=ProcessLookupError)
        self.getpgid = self.getpgid_patch.start()
        self.addCleanup(self.getpgid_patch.stop)
        self.killpg_patch = patch.object(
            mod.os, "killpg", side_effect=AssertionError("sinal de grupo real proibido"))
        self.killpg = self.killpg_patch.start()
        self.addCleanup(self.killpg_patch.stop)
        self.popen_patch = patch.object(
            mod.subprocess, "Popen", side_effect=AssertionError("subprocesso real proibido"))
        self.popen = self.popen_patch.start()
        self.addCleanup(self.popen_patch.stop)

    def valid_session(self, backend="jay", role="managed", desktop=None):
        report = {"version": 1, "backend": backend, "role": role,
                  "identityValid": True, "reason": ""}
        self.identify.side_effect = None
        self.identify.return_value = report
        if desktop is not None:
            self.env["ANANTA_DESKTOP"] = desktop
        return report

    def use_tool(self, value=mod.RECORDER):
        p = patch.object(mod, "_tool", return_value=value)
        self.addCleanup(p.stop)
        return p.start()

    def make_pipe(self, data=None, close_write=False):
        read_fd, write_fd = os.pipe()
        state = {"r": read_fd, "w": write_fd}

        def close(which):
            fd = state[which]
            if fd is not None:
                state[which] = None
                try:
                    os.close(fd)
                except OSError:
                    pass

        self.addCleanup(lambda: (close("r"), close("w")))
        if data is not None:
            os.write(write_fd, data)
        if close_write:
            close("w")
        return read_fd, write_fd, close

    def flow(self, spawn, *, output="video", data=b"stop\n", close_write=False,
             env=None, fmt="mkv", emit=None, stdin_fd=None, **kwargs):
        events = []
        if stdin_fd is None:
            read_fd, _write_fd, _close = self.make_pipe(data, close_write)
            stdin_fd = read_fd
        result = mod.record(output, fmt=fmt, env=self.env if env is None else env,
                            emit=events.append if emit is None else emit,
                            spawn=spawn, stdin_fd=stdin_fd, **kwargs)
        return result, events

    def stop_spawn(self, fmt="mkv", payload=b"conteudo", returncode=0, on_sigint=None,
                   prefix=True):
        children = []

        def on_spawn(argv, env):
            temp = temp_of(argv)

            def on_signal(child, sig):
                if sig == signal.SIGINT:
                    write_video(temp, fmt, payload, prefix=prefix)
                    if on_sigint is not None:
                        on_sigint(argv, env, temp)
                    return returncode
                return -sig

            child = FakeChild(on_signal=on_signal)
            children.append(child)
            return child

        return FakeSpawn(on_spawn=on_spawn), children

    def assert_no_partials(self):
        # O lock oculto em runtime é permanente e privado; temporários de vídeo
        # (.ananta-*.part) não podem sobrar em nenhuma hipótese.
        leftovers = [str(p) for p in self.root.rglob(".ananta-*.part")]
        self.assertEqual(leftovers, [], f"temporários remanescentes: {leftovers}")

    def assert_lock_free(self, runtime=None):
        runtime = self.runtime if runtime is None else runtime
        fd = mod._acquire_lock(runtime)
        os.close(fd)


class InputTests(Base):
    def test_defaults_and_flags_are_parsed(self):
        args = mod._parse(["video"])
        self.assertEqual((args.output, args.fps, args.format, args.audio,
                          args.monitor, args.region),
                         ("video", 30, "mkv", False, None, None))
        args = mod._parse(["video.mp4", "--fps", "60", "--format", "mp4", "--audio",
                           "--monitor", "DP-2", "--region", "-10", "-20", "640", "480"])
        self.assertEqual((args.output, args.fps, args.format, args.audio,
                          args.monitor, args.region),
                         ("video.mp4", 60, "mp4", True, "DP-2", [-10, -20, 640, 480]))
        args = mod._parse(["video", "--fps=30", "--format=mkv", "--region", "0", "0", "1", "1"])
        self.assertEqual((args.fps, args.format, args.region), (30, "mkv", [0, 0, 1, 1]))
        self.assertEqual(mod._normalize("video", 30, "mkv", False, None, None),
                         ("video.mkv", None))
        self.assertEqual(mod._normalize("video.mp4", 60, "mp4", True, "HDMI-A-1",
                                        [-10, -20, 640, 480]),
                         ("video.mp4", (-10, -20, 640, 480)))
        self.assertEqual(mod._normalize("reuniao.2026", 30, "mkv", False, None, None)[0],
                         "reuniao.2026.mkv")
        self.assertEqual(mod._normalize("Ação da equipe", 30, "mkv", False, None, None)[0],
                         "Ação da equipe.mkv")
        self.assertEqual(mod._normalize("video.MKV", 30, "mkv", False, None, None)[0],
                         "video.MKV")

    def test_invalid_arguments_never_touch_session_or_disk(self):
        spawn = FakeSpawn(error=AssertionError("não podia iniciar"))
        base = dict(fps=30, fmt="mkv", audio=False, monitor=None, region=None)
        cases = [
            ("vazio", {"output": ""}), ("barra", {"output": "a/b"}),
            ("pai", {"output": "../fora"}), ("oculto", {"output": ".oculto"}),
            ("extensão-conflitante", {"output": "video.mp4"}),
            ("webm", {"output": "video.webm"}),
            ("mp4-com-mkv", {"output": "video.mp4", "fmt": "mkv"}),
            ("mkv-com-mp4", {"output": "video.mkv", "fmt": "mp4"}),
            ("começa-hífen", {"output": "-video"}),
            ("controle", {"output": "video\n"}),
            ("espaço-final", {"output": "video "}),
            ("ponto-final", {"output": "video."}),
            ("barra-invertida", {"output": "video\\x"}),
            ("longo", {"output": "a" * 161}),
            ("fps-24", {"fps": 24}), ("fps-float", {"fps": 60.0}),
            ("fps-string", {"fps": "30"}), ("fps-bool", {"fps": True}),
            ("fmt-avi", {"fmt": "avi"}), ("fmt-webm", {"fmt": "webm"}),
            ("fmt-maiúsculo", {"fmt": "MKV"}), ("fmt-vazio", {"fmt": ""}),
            ("audio-int", {"audio": 1}), ("monitor-int", {"monitor": 0}),
            ("monitor-injection", {"monitor": "-o"}), ("monitor-missing", {"monitor": ""}),
            ("região-zero", {"region": [0, 0, 0, 10]}),
            ("região-altura-zero", {"region": [0, 0, 10, 0]}),
            ("região-grande", {"region": [0, 0, 32769, 1]}),
            ("região-x", {"region": [131073, 0, 10, 10]}),
            ("região-y", {"region": [0, -131073, 10, 10]}),
            ("região-área", {"region": [0, 0, 9000, 9000]}),
            ("região-curta", {"region": [0, 0, 10]}),
            ("região-bool", {"region": [0, 0, 10, True]}),
            ("região-float", {"region": [0, 0, 10, 10.0]}),
            ("região-string", {"region": "0,0 10x10"}),
        ]
        for name, override in cases:
            with self.subTest(case=name):
                kwargs = base | {k: v for k, v in override.items() if k != "output"}
                output = override.get("output", "video")
                events = []
                result = mod.record(output, env=self.env, emit=events.append,
                                    spawn=spawn, stdin_fd=-1, **kwargs)
                expected = {"event": "done", "ok": False, "path": "", "reason": "input"}
                self.assertEqual(result, expected)
                self.assertEqual(events, [expected])
        self.identify.assert_not_called()
        self.assertEqual(spawn.calls, [])
        self.popen.assert_not_called()
        self.assertFalse(self.videos.exists())
        self.assertEqual(list(self.runtime.iterdir()), [])
        self.assert_no_partials()

    def test_parser_errors_emit_only_done_input(self):
        bad_arguments = [
            ["video", "--fps", "24"], ["video", "--fps", "60.0"],
            ["video", "--format", "webm"], ["video", "--format", "MP4"],
            ["video", "--region", "1", "2", "3"],
            ["video", "--region", "1", "2", "x", "4"],
            [], ["video", "--desconhecida"], ["video", "--fps", "30", "extra"],
            ["video", "--form", "mp4"],
        ]
        with patch.object(mod, "record") as record, \
                patch.object(sys, "stdout", new_callable=io.StringIO) as out:
            for argv in bad_arguments:
                with self.subTest(argv=argv):
                    out.seek(0)
                    out.truncate(0)
                    self.assertEqual(mod.main(argv), 2)
                    self.assertEqual(
                        [json.loads(line) for line in out.getvalue().splitlines()],
                        [{"event": "done", "ok": False, "path": "", "reason": "input"}])
                    record.assert_not_called()
        self.identify.assert_not_called()
        self.popen.assert_not_called()

    def test_main_maps_compatible_flags_and_exit_codes(self):
        with patch.object(mod, "record", return_value=mod._done("", "/x/video.mp4")) as record:
            code = mod.main(["meu video.mp4", "--fps", "60", "--format", "mp4", "--audio",
                             "--monitor", "DP-2", "--region", "-5", "6", "640", "480"])
            self.assertEqual(code, 0)
            record.assert_called_once_with("meu video.mp4", fps=60, fmt="mp4", audio=True,
                                           monitor="DP-2", region=[-5, 6, 640, 480])
        with patch.object(mod, "record", return_value=mod._done("", "/x/video.mkv")) as record:
            self.assertEqual(mod.main(["video"]), 0)
            record.assert_called_once_with("video", fps=30, fmt="mkv", audio=False,
                                           monitor=None, region=None)
        for reason, expected_code in (("input", 2), ("preview", 1), ("unavailable", 1),
                                      ("busy", 1), ("save", 1), ("failed", 1),
                                      ("cancelled", 1), ("timeout", 1)):
            with self.subTest(reason=reason), \
                    patch.object(mod, "record", return_value=mod._done(reason)):
                self.assertEqual(mod.main(["video"]), expected_code)
        self.identify.assert_not_called()
        self.popen.assert_not_called()

    def test_main_real_in_nested_environment_refuses_before_session(self):
        clean = {"MAFU_NESTED": "1", "HOME": "/nonexistent",
                 "PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
        with patch.dict(mod.os.environ, clean, clear=True), \
                patch.object(sys, "stdout", new_callable=io.StringIO) as out:
            self.assertEqual(mod.main(["video"]), 1)
            self.assertEqual([json.loads(line) for line in out.getvalue().splitlines()],
                             [{"event": "done", "ok": False, "path": "", "reason": "preview"}])
            out.seek(0)
            out.truncate(0)
            self.assertEqual(mod.main(["video", "--fps", "24"]), 2)
            self.assertEqual([json.loads(line) for line in out.getvalue().splitlines()],
                             [{"event": "done", "ok": False, "path": "", "reason": "input"}])
        self.identify.assert_not_called()
        self.popen.assert_not_called()
        self.assertFalse(self.videos.exists())
        self.assertEqual(list(self.runtime.iterdir()), [])

    def test_help_is_normal_and_creates_nothing(self):
        with patch.object(sys, "stdout", new_callable=io.StringIO) as out:
            with self.assertRaises(SystemExit) as caught:
                mod.main(["--help"])
            self.assertEqual(caught.exception.code, 0)
            text = out.getvalue()
            for flag in ("--fps", "--format", "--audio", "--monitor", "--region", "OUTPUT"):
                self.assertIn(flag, text)
        self.identify.assert_not_called()
        self.popen.assert_not_called()


class ContextTests(Base):
    def test_preview_refusals_never_call_identify_or_spawn(self):
        cases = []
        for value in ("1", "", "0"):
            cases.append((f"MAFU_NESTED={value!r}", {"MAFU_NESTED": value}))
        for value in ("9", ""):
            cases.append((f"WAYLAND_SOCKET={value!r}", {"WAYLAND_SOCKET": value}))
        base = self.env
        cases += [
            ("runtime ausente", {k: v for k, v in base.items() if k != "XDG_RUNTIME_DIR"}),
            ("runtime vazio", base | {"XDG_RUNTIME_DIR": ""}),
            ("runtime relativo", base | {"XDG_RUNTIME_DIR": "runtime"}),
            ("runtime raiz", base | {"XDG_RUNTIME_DIR": "/"}),
            ("runtime barra final", base | {"XDG_RUNTIME_DIR": str(self.runtime) + "/"}),
            ("runtime ponto-ponto", base | {"XDG_RUNTIME_DIR": str(self.runtime) + "/../runtime"}),
            ("display ausente", {k: v for k, v in base.items() if k != "WAYLAND_DISPLAY"}),
        ]
        for display in ("", "wayland", "wayland-", "wayland-123456789", "../wayland-1",
                        "wayland-1/../wayland-1", "wayland-1/x", "wayland-1\n", "weston-1"):
            cases.append((f"display {display!r}", base | {"WAYLAND_DISPLAY": display}))
        spawn = FakeSpawn(error=AssertionError("spawn não podia ocorrer"))
        for name, env in cases:
            with self.subTest(case=name):
                events = []
                result = mod.record("video", env=env, emit=events.append, spawn=spawn,
                                    stdin_fd=-1)
                expected = {"event": "done", "ok": False, "path": "", "reason": "preview"}
                self.assertEqual(result, expected)
                self.assertEqual(events, [expected])

        # Runtime com symlink, arquivo comum ou permissões largas.
        linked = self.root / "runtime-link"
        linked.symlink_to(self.runtime)
        regular = self.root / "runtime-file"
        regular.write_bytes(b"x")
        wide = self.root / "runtime-wide"
        wide.mkdir(mode=0o700)
        os.chmod(wide, 0o755)
        loose = self.root / "runtime-loose"
        loose.mkdir(mode=0o700)
        os.chmod(loose, 0o770)
        for name, runtime in (("symlink", linked), ("arquivo", regular),
                              ("modo-0755", wide), ("modo-0770", loose)):
            with self.subTest(case=name):
                env = base | {"XDG_RUNTIME_DIR": str(runtime)}
                events = []
                result = mod.record("video", env=env, emit=events.append, spawn=spawn,
                                    stdin_fd=-1)
                self.assertEqual(result["reason"], "preview")
                self.assertFalse(result["ok"])
                self.assertEqual(events, [result])
        self.identify.assert_not_called()
        self.assertEqual(spawn.calls, [])
        self.popen.assert_not_called()
        self.assertFalse(self.videos.exists())
        self.assertFalse((self.runtime / mod.LOCK_NAME).exists())
        self.assert_no_partials()

    def test_unconfirmed_or_incompatible_identity_is_preview(self):
        reports = [
            {"version": 1, "backend": "jay", "role": "managed", "identityValid": False,
             "reason": "editor"},
            {"version": 1, "backend": "jay", "role": "managed", "identityValid": "true",
             "reason": ""},
            {"version": 1, "backend": "jay", "role": "lab", "identityValid": True, "reason": ""},
            {"version": 1, "backend": "jay", "role": "attached", "identityValid": True,
             "reason": ""},
            {"version": 1, "backend": "jay", "role": "editor", "identityValid": True,
             "reason": ""},
            {"version": 1, "backend": "hyprland", "role": "attached", "identityValid": True,
             "reason": ""},
            {"version": 1, "backend": "hyprland", "role": "lab", "identityValid": True,
             "reason": ""},
            {"version": 1, "backend": "none", "role": "editor", "identityValid": True,
             "reason": ""},
            {"version": 1, "backend": "outro", "role": "managed", "identityValid": True,
             "reason": ""},
            {"version": 1, "backend": "jay", "role": "managed", "identityValid": False,
             "reason": "unverified"},
            None, {}, "jay",
        ]
        spawn = FakeSpawn(error=AssertionError("spawn não podia ocorrer"))
        for index, report in enumerate(reports):
            with self.subTest(case=index, report=report):
                self.identify.reset_mock()
                self.identify.side_effect = None
                self.identify.return_value = report
                events = []
                result = mod.record("video", env=self.env, emit=events.append, spawn=spawn,
                                    stdin_fd=-1)
                expected = {"event": "done", "ok": False, "path": "", "reason": "preview"}
                self.assertEqual(result, expected)
                self.assertEqual(events, [expected])
                self.identify.assert_called_once_with(self.env)
        for error in (OSError("sem peer"), RuntimeError("falhou"), ValueError("sumiu")):
            with self.subTest(error=type(error).__name__):
                self.identify.reset_mock()
                self.identify.side_effect = error
                events = []
                result = mod.record("video", env=self.env, emit=events.append, spawn=spawn,
                                    stdin_fd=-1)
                self.assertEqual(result["reason"], "preview")
                self.assertEqual(events, [result])
                self.identify.assert_called_once_with(self.env)
        self.assertEqual(spawn.calls, [])
        self.popen.assert_not_called()
        self.assertFalse(self.videos.exists())
        self.assertFalse((self.runtime / mod.LOCK_NAME).exists())

        # Hyprland anexado sem ANANTA_DESKTOP=1 também é recusado.
        for desktop in (None, "0", "true", "yes"):
            with self.subTest(desktop=desktop):
                env = dict(self.env)
                if desktop is None:
                    env.pop("ANANTA_DESKTOP", None)
                else:
                    env["ANANTA_DESKTOP"] = desktop
                self.identify.reset_mock()
                self.identify.side_effect = None
                self.identify.return_value = {
                    "version": 1, "backend": "hyprland", "role": "attached",
                    "identityValid": True, "reason": ""}
                events = []
                result = mod.record("video", env=env, emit=events.append, spawn=spawn,
                                    stdin_fd=-1)
                self.assertEqual(result["reason"], "preview")
                self.identify.assert_called_once_with(env)

    def test_accepted_sessions_pass_identity_and_stop_at_unavailable_tool(self):
        cases = [
            ("jay-managed", {}, {"version": 1, "backend": "jay", "role": "managed",
                                 "identityValid": True, "reason": ""},
             "unavailable"),
            ("hyprland-attached", {"ANANTA_DESKTOP": "1"},
             {"version": 1, "backend": "hyprland", "role": "attached",
              "identityValid": True, "reason": ""}, "unavailable"),
            ("hyprland-sem-desktop", {},
             {"version": 1, "backend": "hyprland", "role": "attached",
              "identityValid": True, "reason": ""}, "preview"),
            ("jay-attached", {},
             {"version": 1, "backend": "jay", "role": "attached",
              "identityValid": True, "reason": ""}, "preview"),
        ]
        spawn = FakeSpawn(error=AssertionError("spawn não podia ocorrer"))
        for name, fields, report, expected_reason in cases:
            with self.subTest(case=name):
                env = self.env | fields
                if "ANANTA_DESKTOP" not in fields:
                    env.pop("ANANTA_DESKTOP", None)
                self.identify.reset_mock()
                self.identify.side_effect = None
                self.identify.return_value = report
                events = []
                with patch.object(mod, "_tool", return_value="") as tool:
                    result = mod.record("video", env=env, emit=events.append, spawn=spawn,
                                        stdin_fd=-1)
                    if expected_reason == "unavailable":
                        tool.assert_called_once_with(env)
                    else:
                        tool.assert_not_called()
                self.assertEqual(result, {"event": "done", "ok": False, "path": "",
                                          "reason": expected_reason})
                self.assertEqual(events, [result])
                self.identify.assert_called_once_with(env)
        self.assertEqual(spawn.calls, [])
        self.popen.assert_not_called()
        self.assertFalse(self.videos.exists())
        self.assertFalse((self.runtime / mod.LOCK_NAME).exists())

    def test_unavailable_tool_creates_nothing(self):
        self.valid_session()
        self.use_tool("")
        spawn = FakeSpawn(error=AssertionError("spawn não podia ocorrer"))
        result, events = self.flow(spawn, stdin_fd=-1)
        self.assertEqual(result, {"event": "done", "ok": False, "path": "",
                                  "reason": "unavailable"})
        self.assertEqual(events, [result])
        self.assertEqual(spawn.calls, [])
        self.assertFalse(self.videos.exists())
        self.assertEqual(list(self.runtime.iterdir()), [])


class ToolAndArgvTests(Base):
    def test_tool_requires_real_usr_bin_wf_recorder(self):
        trusted_root = self.root / "trusted-bin"
        trusted_root.mkdir(mode=0o755)
        wf = trusted_root / "wf-recorder"
        wf.write_bytes(b"#!/bin/sh\n")
        os.chmod(wf, 0o755)
        other = trusted_root / "outro"
        other.write_bytes(b"#!/bin/sh\n")
        os.chmod(other, 0o755)
        wf2 = trusted_root / "wf-recorder2"
        wf2.write_bytes(b"#!/bin/sh\n")
        os.chmod(wf2, 0o755)
        untrusted_dir = self.root / "tmp-bin"
        untrusted_dir.mkdir(mode=0o755)
        untrusted_wf = untrusted_dir / "wf-recorder"
        untrusted_wf.write_bytes(b"#!/bin/sh\n")
        os.chmod(untrusted_wf, 0o755)

        real_is_trusted = mod.binaries.is_trusted
        uid = os.getuid()
        with patch.object(
            mod.binaries, "is_trusted",
            side_effect=lambda p, name=None: real_is_trusted(p, name, roots=(str(trusted_root),), trusted_uid=uid),
        ):
            self.assertEqual(mod._tool({"ANANTA_RECORDER": str(wf)}), str(wf.resolve()))
            self.assertEqual(mod._tool({"ANANTA_RECORDER": str(trusted_root / ".." / "trusted-bin" / "wf-recorder")}),
                             str(wf.resolve()))
            for value in (None, "", "wf-recorder", "bin/wf-recorder", str(other),
                          str(wf2), str(untrusted_wf), 123, str(wf) + "\x00"):
                with self.subTest(value=value):
                    self.assertEqual(mod._tool({} if value is None
                                               else {"ANANTA_RECORDER": value}), "")
            os.chmod(wf, 0o644)
            self.assertEqual(mod._tool({"ANANTA_RECORDER": str(wf)}), "")
            os.unlink(wf)
            self.assertEqual(mod._tool({"ANANTA_RECORDER": str(wf)}), "")
            wf.mkdir(mode=0o755)
            self.assertEqual(mod._tool({"ANANTA_RECORDER": str(wf)}), "")
        self.identify.assert_not_called()
        self.assertEqual(self.popen.call_args_list, [])

    def test_build_argv_maps_only_compatible_wf_recorder_flags(self):
        temp = Path("/videos/Ananta/.ananta-abc.part")
        self.assertEqual(
            mod._build_argv("/usr/bin/wf-recorder", temp, 30, "mkv", False, None, None),
            ["/usr/bin/wf-recorder", "--file", str(temp), "--muxer", "matroska",
             "--framerate", "30", "--overwrite"])
        full = mod._build_argv("/usr/bin/wf-recorder", temp, 60, "mp4", True, "DP-2",
                               (10, 20, 640, 480))
        self.assertEqual(
            full,
            ["/usr/bin/wf-recorder", "--file", str(temp), "--muxer", "mp4",
             "--framerate", "60", "--overwrite", "--output", "DP-2", "--geometry", "10,20 640x480", "--audio"])
        self.assertEqual(full[-1], "--audio")
        negative = mod._build_argv("/usr/bin/wf-recorder", temp, 30, "mkv", False, None,
                                   (-10, -20, 800, 600))
        self.assertEqual(arg_value(negative, "--geometry"), "-10,-20 800x600")
        self.assertNotIn("--audio", negative)
        self.assertNotIn("--no-cursor", negative)
        for argv in (full, negative):
            self.assertEqual(argv[0], mod.RECORDER)
            for forbidden in ("sh", "-c", "sudo", "bash", ";", "&&", "|"):
                self.assertNotIn(forbidden, argv)
        self.assertEqual(
            mod._build_argv("/usr/bin/wf-recorder", temp, 30, "mkv", False, "eDP-1", None)[-2:],
            ["--output", "eDP-1"])

    def test_child_env_is_minimal_and_never_inherits_dangerous_names(self):
        env = {
            "HOME": "/home/teste", "XDG_RUNTIME_DIR": "/run/user/1",
            "WAYLAND_DISPLAY": "wayland-1", "XDG_SESSION_TYPE": "wayland",
            "PULSE_SERVER": "unix:/run/user/1/pulse/native",
            "LC_ALL": "C.UTF-8",
            "MAFU_NESTED": "1", "WAYLAND_SOCKET": "7", "PATH": "/usr/bin:/bin",
            "LD_PRELOAD": "/tmp/x.so", "ANANTA_RECORDER": mod.RECORDER,
            "PYTHONPATH": "/tmp", "DESKTOP_STARTUP_ID": "x", "HOME_EXTRA": None,
        }
        result = mod._child_env(env)
        self.assertEqual(result, {
            "HOME": "/home/teste", "XDG_RUNTIME_DIR": "/run/user/1",
            "WAYLAND_DISPLAY": "wayland-1", "XDG_SESSION_TYPE": "wayland",
            "PULSE_SERVER": "unix:/run/user/1/pulse/native", "LC_ALL": "C.UTF-8",
        })
        for forbidden in ("MAFU_NESTED", "WAYLAND_SOCKET", "PATH", "LD_PRELOAD",
                          "ANANTA_RECORDER", "PYTHONPATH", "DESKTOP_STARTUP_ID"):
            self.assertNotIn(forbidden, result)

    def test_spawn_has_no_shell_and_uses_own_session(self):
        argv = ["/usr/bin/wf-recorder", "--file", "/tmp/x"]
        env = {"HOME": "/home/teste"}
        sentinel = FakeChild(returncode=0)
        with patch.object(mod.subprocess, "Popen", return_value=sentinel) as popen:
            self.assertIs(mod._spawn(argv, env), sentinel)
            popen.assert_called_once_with(
                argv, stdin=mod.subprocess.DEVNULL, stdout=mod.subprocess.DEVNULL,
                stderr=mod.subprocess.DEVNULL, env=env, close_fds=True,
                start_new_session=True, shell=False)
        self.identify.assert_not_called()


class DestinationTests(Base):
    def test_private_location_and_atomic_publication_in_xdg_videos(self):
        self.valid_session()
        self.use_tool()
        observed = {}

        def inspect(argv, env, temp):
            info = temp.lstat()
            observed.update({
                "temp": temp, "mode": stat.S_IMODE(info.st_mode),
                "regular": stat.S_ISREG(info.st_mode),
                "name": temp.name,
                "final_during": (self.videos / "Ananta" / "video.mkv").exists(),
                "ananta_mode": stat.S_IMODE((self.videos / "Ananta").lstat().st_mode),
                "env": env,
            })

        spawn, children = self.stop_spawn(on_sigint=inspect)
        before = signal.getsignal(signal.SIGTERM)
        result, events = self.flow(spawn)
        after = signal.getsignal(signal.SIGTERM)
        final = self.videos / "Ananta" / "video.mkv"
        self.assertEqual(result, {"event": "done", "ok": True, "path": str(final), "reason": ""})
        self.assertEqual(events, [{"event": "started"}, result])
        self.assertEqual(before, after)
        self.assertTrue(final.is_file())
        self.assertEqual(final.read_bytes(), b"\x1a\x45\xdf\xa3conteudo")
        self.assertEqual(stat.S_IMODE(final.lstat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((self.videos / "Ananta").lstat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(self.videos.lstat().st_mode), 0o700)
        self.assertEqual(list((self.videos / "Ananta").iterdir()), [final])
        self.assertTrue(observed["regular"])
        self.assertEqual(observed["mode"], 0o600)
        self.assertTrue(observed["name"].startswith(".ananta-"))
        self.assertTrue(observed["name"].endswith(".part"))
        self.assertFalse(observed["final_during"])
        self.assertEqual(observed["ananta_mode"], 0o700)
        self.assertEqual(observed["env"], mod._child_env(self.env))
        for forbidden in ("MAFU_NESTED", "WAYLAND_SOCKET", "PATH", "LD_PRELOAD"):
            self.assertNotIn(forbidden, observed["env"])
        self.assertEqual(children[0].signals, [signal.SIGINT])
        self.assertEqual(children[0].returncode, 0)
        argv, _env = spawn.calls[0]
        self.assertEqual(argv[0], mod.RECORDER)
        self.assertEqual(argv[1:7], ["--file", str(observed["temp"]), "--muxer",
                                     "matroska", "--framerate", "30"])
        self.assertEqual(argv[7:], ["--overwrite"])
        self.assert_no_partials()
        self.assert_lock_free()

    def test_default_home_videos_used_when_xdg_videos_is_absent_or_empty(self):
        self.valid_session()
        self.use_tool()
        for index, marker in enumerate(("absent", "empty")):
            with self.subTest(case=marker):
                output = f"video-{index}"
                env = dict(self.env)
                if marker == "absent":
                    env.pop("XDG_VIDEOS_DIR", None)
                else:
                    env["XDG_VIDEOS_DIR"] = ""
                spawn, _children = self.stop_spawn()
                result, events = self.flow(spawn, output=output, env=env)
                final = self.home / "Vídeos" / "Ananta" / f"{output}.mkv"
                self.assertTrue(result["ok"])
                self.assertEqual(result["path"], str(final))
                self.assertEqual(events, [{"event": "started"}, result])
                self.assertTrue(final.is_file())
                self.assertEqual(stat.S_IMODE(final.lstat().st_mode), 0o600)
                self.assertEqual(stat.S_IMODE(final.parent.lstat().st_mode), 0o700)
        self.assert_no_partials()
        self.assert_lock_free()

    def test_output_name_and_container_extension_rules(self):
        self.valid_session()
        self.use_tool()
        cases = [
            ("video", "mkv", "video.mkv"),
            ("video.mp4", "mp4", "video.mp4"),
            ("video.MP4", "mp4", "video.MP4"),
            ("reuniao.2026", "mkv", "reuniao.2026.mkv"),
            ("Ação da equipe", "mp4", "Ação da equipe.mp4"),
        ]
        for output, fmt, expected_name in cases:
            with self.subTest(output=output, fmt=fmt):
                spawn, _children = self.stop_spawn(fmt=fmt)
                result, _events = self.flow(spawn, output=output, fmt=fmt)
                self.assertTrue(result["ok"], result)
                self.assertEqual(Path(result["path"]).name, expected_name)
                self.assertEqual(Path(result["path"]).parent, self.videos / "Ananta")
                header = Path(result["path"]).read_bytes()[:8]
                if fmt == "mkv":
                    self.assertTrue(header.startswith(b"\x1a\x45\xdf\xa3"))
                else:
                    self.assertEqual(header[4:8], b"ftyp")
        self.assert_no_partials()

    def test_existing_base_mode_is_preserved_and_private_ananta_is_accepted(self):
        self.valid_session()
        self.use_tool()
        self.videos.mkdir(mode=0o700)
        os.chmod(self.videos, 0o755)
        ananta = self.videos / "Ananta"
        ananta.mkdir(mode=0o700)
        os.chmod(ananta, 0o700)
        spawn, _children = self.stop_spawn()
        result, _events = self.flow(spawn)
        self.assertTrue(result["ok"], result)
        self.assertEqual(stat.S_IMODE(self.videos.lstat().st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(ananta.lstat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(Path(result["path"]).lstat().st_mode), 0o600)

    def test_collisions_are_refused_without_starting_or_replacing(self):
        self.valid_session()
        self.use_tool()
        ananta = self.videos / "Ananta"
        ananta.mkdir(parents=True, mode=0o700)
        os.chmod(self.videos, 0o700)
        os.chmod(ananta, 0o700)
        existing = ananta / "video.mkv"
        existing.write_bytes(b"existente")
        os.chmod(existing, 0o600)
        spawn = FakeSpawn(error=AssertionError("colisão não podia iniciar"))
        result, events = self.flow(spawn, data=None, close_write=True)
        self.assertEqual(result, {"event": "done", "ok": False, "path": "",
                                  "reason": "save"})
        self.assertEqual(events, [result])
        self.assertEqual(spawn.calls, [])
        self.assertEqual(existing.read_bytes(), b"existente")
        self.assert_no_partials()
        self.assert_lock_free()

        broken_target = self.root / "alvo-intocado"
        broken = ananta / "quebrado.mkv"
        broken.symlink_to(broken_target)
        result, events = self.flow(spawn, output="quebrado", data=None, close_write=True)
        self.assertEqual(result["reason"], "save")
        self.assertEqual(events, [result])
        self.assertTrue(broken.is_symlink())
        self.assertFalse(broken_target.exists())
        self.assertEqual(spawn.calls, [])

        (ananta / "pasta.mkv").mkdir(mode=0o700)
        result, _events = self.flow(spawn, output="pasta", data=None, close_write=True)
        self.assertEqual(result["reason"], "save")
        self.assertEqual(spawn.calls, [])
        self.assert_no_partials()

    def test_symlinks_and_unsafe_destinations_are_refused(self):
        self.valid_session()
        self.use_tool()
        spawn = FakeSpawn(error=AssertionError("destino inválido não podia iniciar"))
        cases = []

        # 1. pasta de vídeos é symlink
        base1 = self.root / "caso1"
        base1.mkdir(mode=0o700)
        outside1 = base1 / "fora"
        outside1.mkdir(mode=0o700)
        link1 = base1 / "videos"
        link1.symlink_to(outside1)
        cases.append(("videos-symlink", self.env | {"XDG_VIDEOS_DIR": str(link1)}, outside1))

        # 2. subpasta Ananta é symlink
        base2 = self.root / "caso2"
        base2.mkdir(mode=0o700)
        videos2 = base2 / "videos"
        videos2.mkdir(mode=0o700)
        outside2 = base2 / "fora"
        outside2.mkdir(mode=0o700)
        (videos2 / "Ananta").symlink_to(outside2)
        cases.append(("ananta-symlink", self.env | {"XDG_VIDEOS_DIR": str(videos2)}, outside2))

        # 3. componente intermediário do XDG_VIDEOS_DIR é symlink
        base3 = self.root / "caso3"
        base3.mkdir(mode=0o700)
        real3 = base3 / "real"
        real3.mkdir(mode=0o700)
        (base3 / "link").symlink_to(real3)
        cases.append(("componente-symlink", self.env | {
            "XDG_VIDEOS_DIR": str(base3 / "link" / "sub")}, real3))

        # 4. Ananta existente com permissões públicas
        base4 = self.root / "caso4"
        base4.mkdir(mode=0o700)
        videos4 = base4 / "videos"
        videos4.mkdir(mode=0o700)
        ananta4 = videos4 / "Ananta"
        ananta4.mkdir(mode=0o700)
        os.chmod(ananta4, 0o755)
        cases.append(("ananta-0755", self.env | {"XDG_VIDEOS_DIR": str(videos4)}, None))

        # 5. base existente é arquivo comum
        base5 = self.root / "caso5"
        base5.mkdir(mode=0o700)
        arquivo5 = base5 / "videos"
        arquivo5.write_bytes(b"nao-e-pasta")
        cases.append(("base-arquivo", self.env | {"XDG_VIDEOS_DIR": str(arquivo5)}, None))

        # 6. caminhos inválidos
        cases.append(("xdg-relativo", self.env | {"XDG_VIDEOS_DIR": "videos"}, None))
        cases.append(("xdg-raiz", self.env | {"XDG_VIDEOS_DIR": "/"}, None))
        cases.append(("xdg-nao-texto", self.env | {"XDG_VIDEOS_DIR": 123}, None))
        env_sem_xdg = {k: v for k, v in self.env.items() if k != "XDG_VIDEOS_DIR"}
        cases.append(("home-ausente", env_sem_xdg | {"HOME": ""}, None))
        cases.append(("home-relativo", env_sem_xdg | {"HOME": "home"}, None))

        # 7. fallback ~/Vídeos é symlink
        home7 = self.root / "home7"
        home7.mkdir(mode=0o700)
        outside7 = self.root / "fora7"
        outside7.mkdir(mode=0o700)
        (home7 / "Vídeos").symlink_to(outside7)
        cases.append(("home-videos-symlink", env_sem_xdg | {"HOME": str(home7)}, outside7))

        for name, env, outside in cases:
            with self.subTest(case=name):
                result, events = self.flow(spawn, env=env, data=None, close_write=True)
                self.assertEqual(result, {"event": "done", "ok": False, "path": "",
                                          "reason": "save"})
                self.assertEqual(events, [result])
                if outside is not None:
                    self.assertEqual(list(outside.iterdir()), [])
        self.assertEqual(spawn.calls, [])
        self.assertEqual(stat.S_IMODE(ananta4.lstat().st_mode), 0o755)
        self.assertEqual(arquivo5.read_bytes(), b"nao-e-pasta")
        self.assertTrue((home7 / "Vídeos").is_symlink())
        self.assert_no_partials()

    def test_spawn_failure_and_media_failures_leave_nothing_partial(self):
        self.valid_session()
        self.use_tool()
        for error in (OSError("sumiu"), subprocess.SubprocessError("falhou"),
                      ValueError("argv")):
            with self.subTest(stage="spawn", error=type(error).__name__):
                spawn = FakeSpawn(error=error)
                result, events = self.flow(spawn, data=None, close_write=True)
                self.assertEqual(result, {"event": "done", "ok": False, "path": "",
                                          "reason": "failed"})
                self.assertEqual(events, [result])
                self.assertEqual(len(spawn.calls), 1)
                self.assert_no_partials()
                self.assert_lock_free()
        ananta = self.videos / "Ananta"
        self.assertEqual(list(ananta.iterdir()), [])

        cases = [
            ("codigo-1", 1, b"conteudo", "mkv", True),
            ("codigo-sinal", -signal.SIGTERM, b"conteudo", "mkv", True),
            ("mkv-sem-cabecalho", 0, b"nao-e-video", "mkv", False),
            ("mp4-com-cabecalho-mkv", 0, b"\x1a\x45\xdf\xa3conteudo", "mp4", False),
            ("mkv-com-cabecalho-mp4", 0, b"\x00\x00\x00\x18ftypisom", "mkv", False),
        ]
        for name, returncode, payload, fmt, prefix in cases:
            with self.subTest(case=name):
                spawn, children = self.stop_spawn(fmt=fmt, payload=payload,
                                                  returncode=returncode, prefix=prefix)
                result, events = self.flow(spawn, output=f"falha-{name}", fmt=fmt)
                self.assertEqual(result, {"event": "done", "ok": False, "path": "",
                                          "reason": "failed"})
                self.assertEqual(events, [{"event": "started"}, result])
                self.assertEqual(children[0].signals, [signal.SIGINT])
                self.assert_no_partials()
                self.assert_lock_free()
                self.assertFalse(any(p.name.startswith("falha-") for p in ananta.iterdir()))

        # wf-recorder sai com 0, mas não cria conteúdo algum.
        def on_spawn_empty(argv, env):
            return FakeChild(returncode=0)

        spawn = FakeSpawn(on_spawn=on_spawn_empty)
        result, events = self.flow(spawn, output="vazio", data=None, close_write=True)
        self.assertEqual(result["reason"], "failed")
        self.assertEqual(events, [{"event": "started"}, result])
        self.assertEqual(list(ananta.iterdir()), [])
        self.assert_no_partials()

    def test_publish_race_and_link_failures_preserve_existing_target(self):
        self.valid_session()
        self.use_tool()
        ananta = self.videos / "Ananta"
        ananta.mkdir(parents=True, mode=0o700)
        os.chmod(self.videos, 0o700)
        os.chmod(ananta, 0o700)
        final = ananta / "corrida.mkv"

        def create_intruder(argv, env, temp):
            final.write_bytes(b"intruso")
            os.chmod(final, 0o600)

        spawn, children = self.stop_spawn(on_sigint=create_intruder)
        result, events = self.flow(spawn, output="corrida")
        self.assertEqual(result, {"event": "done", "ok": False, "path": "",
                                  "reason": "save"})
        self.assertEqual(events, [{"event": "started"}, result])
        self.assertEqual(final.read_bytes(), b"intruso")
        self.assertEqual(children[0].signals, [signal.SIGINT])
        self.assert_no_partials()
        self.assert_lock_free()

        # Symlink plantado no destino durante a gravação também é colisão.
        final.unlink()
        target = self.root / "nao-tocar"
        link = ananta / "link-corrida.mkv"

        def plant_symlink(argv, env, temp):
            link.symlink_to(target)

        spawn, _children = self.stop_spawn(on_sigint=plant_symlink)
        result, events = self.flow(spawn, output="link-corrida")
        self.assertEqual(result["reason"], "save")
        self.assertEqual(events, [{"event": "started"}, result])
        self.assertTrue(link.is_symlink())
        self.assertFalse(target.exists())
        self.assert_no_partials()

        # Falha de hard link não deixa arquivo final nem temporário.
        spawn, _children = self.stop_spawn()
        with patch.object(mod.os, "link", side_effect=OSError("sem link")):
            result, events = self.flow(spawn, output="sem-link")
        self.assertEqual(result["reason"], "save")
        self.assertEqual(events, [{"event": "started"}, result])
        self.assertFalse((ananta / "sem-link.mkv").exists())
        self.assert_no_partials()
        self.assert_lock_free()

        # Falha ao remover o temporário desfaz a publicação e limpa tudo.
        spawn, _children = self.stop_spawn()
        real_unlink = mod.os.unlink
        calls = []

        def flaky_unlink(path, *args, **kwargs):
            calls.append(Path(path))
            if len(calls) == 1:
                raise OSError("falha temporária")
            return real_unlink(path, *args, **kwargs)

        with patch.object(mod.os, "unlink", side_effect=flaky_unlink):
            result, events = self.flow(spawn, output="desfazer")
        self.assertEqual(result["reason"], "save")
        self.assertEqual(events, [{"event": "started"}, result])
        self.assertFalse((ananta / "desfazer.mkv").exists())
        self.assert_no_partials()
        self.assert_lock_free()

    def test_destination_creation_failure_is_save_and_cleans_lock(self):
        self.valid_session()
        self.use_tool()
        spawn = FakeSpawn(error=AssertionError("não podia iniciar"))
        with patch.object(mod.tempfile, "mkstemp", side_effect=OSError("sem espaço")):
            result, events = self.flow(spawn, data=None, close_write=True)
        self.assertEqual(result, {"event": "done", "ok": False, "path": "",
                                  "reason": "save"})
        self.assertEqual(events, [result])
        self.assertEqual(spawn.calls, [])
        self.assert_no_partials()
        self.assertTrue((self.videos / "Ananta").is_dir())
        self.assertEqual(list((self.videos / "Ananta").iterdir()), [])
        self.assert_lock_free()


class FlowTests(Base):
    def test_stop_publishes_with_minimal_jsonl_on_stdout(self):
        self.valid_session()
        self.use_tool()
        spawn, children = self.stop_spawn()
        read_fd, _write_fd, _close = self.make_pipe(b"stop\n")
        out = io.StringIO()
        final = self.videos / "Ananta" / "video.mkv"
        with patch.object(sys, "stdout", out):
            result = mod.record("video", env=self.env, spawn=spawn, stdin_fd=read_fd)
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(json.loads(lines[0]), {"event": "started"})
        expected = {"event": "done", "ok": True, "path": str(final), "reason": ""}
        self.assertEqual(json.loads(lines[1]), expected)
        self.assertEqual(result, expected)
        self.assertTrue(final.is_file())
        self.assertEqual(children[0].signals, [signal.SIGINT])
        self.assert_no_partials()

    def test_done_is_emitted_after_lock_is_released(self):
        self.valid_session()
        self.use_tool()
        spawn, _children = self.stop_spawn()
        events = []
        lock_state = []

        def emit(event):
            events.append(event)
            if event["event"] == "done":
                fd = mod._acquire_lock(self.runtime)
                lock_state.append(True)
                os.close(fd)

        result, _ = self.flow(spawn, emit=emit)
        self.assertTrue(result["ok"])
        self.assertEqual(lock_state, [True])
        self.assertEqual([e["event"] for e in events], ["started", "done"])
        self.assert_lock_free()

    def test_flags_are_forwarded_end_to_end(self):
        self.valid_session()
        self.use_tool()
        spawn, children = self.stop_spawn(fmt="mp4")
        result, events = self.flow(
            spawn, output="video.mp4", fmt="mp4", fps=60, audio=True, monitor="DP-2",
            region=(10, 20, 640, 480))
        self.assertTrue(result["ok"], result)
        self.assertEqual(events, [{"event": "started"}, result])
        self.assertEqual(Path(result["path"]).name, "video.mp4")
        self.assertEqual(Path(result["path"]).read_bytes()[4:8], b"ftyp")
        argv, env = spawn.calls[0]
        temp = temp_of(argv)
        self.assertEqual(argv, [mod.RECORDER, "--file", str(temp), "--muxer", "mp4",
                                "--framerate", "60", "--overwrite", "--output", "DP-2", "--geometry", "10,20 640x480",
                                "--audio"])
        self.assertEqual(env, mod._child_env(self.env))
        self.assertEqual(children[0].signals, [signal.SIGINT])
        self.assert_no_partials()

    def test_cancel_discards_even_when_recorder_exits_cleanly(self):
        self.valid_session()
        self.use_tool()
        spawn, children = self.stop_spawn()
        result, events = self.flow(spawn, data=b"cancel\n")
        final = self.videos / "Ananta" / "video.mkv"
        self.assertEqual(result, {"event": "done", "ok": False, "path": "",
                                  "reason": "cancelled"})
        self.assertEqual(events, [{"event": "started"}, result])
        self.assertEqual(children[0].signals, [signal.SIGINT])
        self.assertEqual(children[0].returncode, 0)
        self.assertFalse(final.exists())
        self.assertEqual(list(final.parent.iterdir()), [])
        self.assert_no_partials()
        self.assert_lock_free()

    def test_eof_and_invalid_stdin_cancel(self):
        self.valid_session()
        self.use_tool()
        spawn, children = self.stop_spawn()
        result, events = self.flow(spawn, data=None, close_write=True)
        self.assertEqual(result, {"event": "done", "ok": False, "path": "",
                                  "reason": "cancelled"})
        self.assertEqual(events, [{"event": "started"}, result])
        self.assertEqual(children[0].signals, [signal.SIGINT])
        self.assert_no_partials()
        self.assert_lock_free()

        spawn, children = self.stop_spawn()
        result, events = self.flow(spawn, stdin_fd=-1)
        self.assertEqual(result["reason"], "cancelled")
        self.assertEqual(events, [{"event": "started"}, result])
        self.assertEqual(children[0].signals, [signal.SIGINT])
        self.assert_no_partials()
        self.assert_lock_free()

    def test_stdin_accepts_crlf_and_ignores_unknown_lines(self):
        self.valid_session()
        self.use_tool()
        spawn, children = self.stop_spawn()
        result, events = self.flow(spawn, data=b"\nfoo\nstop extra\nSTOPING\nstop\r\n")
        final = self.videos / "Ananta" / "video.mkv"
        self.assertEqual(result, {"event": "done", "ok": True, "path": str(final),
                                  "reason": ""})
        self.assertEqual(events, [{"event": "started"}, result])
        self.assertEqual(children[0].signals, [signal.SIGINT])
        self.assertTrue(final.is_file())
        self.assert_no_partials()

    def test_fragmented_command_is_joined_before_stop(self):
        self.valid_session()
        self.use_tool()
        spawn, children = self.stop_spawn()
        read_fd, write_fd, _close = self.make_pipe(b"sto")
        events = []

        def emit(event):
            events.append(event)
            if event["event"] == "started":
                os.write(write_fd, b"p\n")

        result = mod.record("video", env=self.env, emit=emit, spawn=spawn, stdin_fd=read_fd)
        self.assertTrue(result["ok"], result)
        self.assertEqual(events, [{"event": "started"}, result])
        self.assertEqual(children[0].signals, [signal.SIGINT])
        self.assert_no_partials()
        self.assert_lock_free()

    def test_cancel_wins_when_both_commands_arrive_together(self):
        self.valid_session()
        self.use_tool()
        spawn, children = self.stop_spawn()
        result, events = self.flow(spawn, data=b"cancel\nstop\n")
        self.assertEqual(result, {"event": "done", "ok": False, "path": "",
                                  "reason": "cancelled"})
        self.assertEqual(events, [{"event": "started"}, result])
        self.assertEqual(children[0].signals, [signal.SIGINT])
        self.assertFalse((self.videos / "Ananta" / "video.mkv").exists())
        self.assert_no_partials()
        self.assert_lock_free()

    def test_publication_forces_private_mode_even_if_recorder_loosens_temp(self):
        self.valid_session()
        self.use_tool()

        def on_spawn(argv, env):
            temp = temp_of(argv)

            def on_signal(child, sig):
                if sig == signal.SIGINT:
                    write_video(temp, "mkv")
                    os.chmod(temp, 0o644)
                    return 0
                return -sig

            return FakeChild(on_signal=on_signal)

        spawn = FakeSpawn(on_spawn=on_spawn)
        result, _events = self.flow(spawn, output="modo")
        final = self.videos / "Ananta" / "modo.mkv"
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["path"], str(final))
        self.assertEqual(stat.S_IMODE(final.lstat().st_mode), 0o600)
        self.assert_no_partials()

    def test_wrapper_sigterm_sigint_sighup_cancel_without_orphans(self):
        self.valid_session()
        self.use_tool()
        for signame in ("SIGTERM", "SIGINT", "SIGHUP"):
            sig = getattr(signal, signame)
            with self.subTest(signal=signame):
                spawn, children = self.stop_spawn()
                read_fd, _write_fd, _close = self.make_pipe(None)
                saved = {}
                calls = []

                def fake_signal(number, handler):
                    calls.append((number, handler))
                    previous = ("anterior", number)
                    saved[number] = handler
                    return previous

                events = []

                def emit(event):
                    events.append(event)
                    if event["event"] == "started":
                        saved[sig](sig, None)

                with patch.object(mod.signal, "signal", side_effect=fake_signal):
                    result = mod.record("video", env=self.env, emit=emit, spawn=spawn,
                                        stdin_fd=read_fd)
                final = self.videos / "Ananta" / "video.mkv"
                self.assertEqual(result["reason"], "cancelled")
                self.assertEqual(events, [{"event": "started"}, result])
                self.assertEqual(children[0].signals, [signal.SIGINT])
                self.assertFalse(final.exists())
                # Instalou e restaurou cada handler.
                restored = [number for number, handler in calls
                            if handler == ("anterior", number)]
                self.assertEqual(set(restored), {getattr(signal, n)
                                                 for n in ("SIGTERM", "SIGINT", "SIGHUP")})
                self.assert_no_partials()
                self.assert_lock_free()

    def test_stop_timeout_kills_only_child_group_and_discards(self):
        self.valid_session()
        self.use_tool()

        children = []

        def on_spawn(argv, env):
            temp = temp_of(argv)

            def on_signal(child, sig):
                if sig == signal.SIGINT:
                    write_video(temp, "mkv")
                    return None  # ignora SIGINT
                return -sig

            child = FakeChild(on_signal=on_signal)
            children.append(child)
            return child

        spawn = FakeSpawn(on_spawn=on_spawn)
        result, events = self.flow(spawn, stop_timeout=0.05)
        self.assertEqual(result, {"event": "done", "ok": False, "path": "",
                                  "reason": "failed"})
        self.assertEqual(events, [{"event": "started"}, result])
        self.assertEqual(children[0].signals, [signal.SIGINT, signal.SIGKILL])
        self.assertFalse((self.videos / "Ananta" / "video.mkv").exists())
        self.assert_no_partials()
        self.assert_lock_free()
        # O fake registra os sinais; o grupo real nunca é tocado (mock global).
        self.assertEqual(self.killpg.call_count, 0)

    def test_stop_timeout_records_sigint_then_sigkill_and_wait(self):
        self.valid_session()
        self.use_tool()
        children = []

        def on_spawn(argv, env):
            temp = temp_of(argv)

            def on_signal(child, sig):
                if sig == signal.SIGINT:
                    write_video(temp, "mkv")
                    return None
                return -9

            child = FakeChild(on_signal=on_signal)
            children.append(child)
            return child

        spawn = FakeSpawn(on_spawn=on_spawn)
        result, events = self.flow(spawn, stop_timeout=0.05)
        child = children[0]
        self.assertEqual(result["reason"], "failed")
        self.assertEqual(events, [{"event": "started"}, result])
        self.assertEqual(child.signals, [signal.SIGINT, signal.SIGKILL])
        self.assertEqual(child.wait_calls, [1.0])
        self.assertEqual(child.returncode, -9)
        self.assertFalse((self.videos / "Ananta" / "video.mkv").exists())
        self.assert_no_partials()
        self.assert_lock_free()

    def test_natural_exit_success_and_failure(self):
        self.valid_session()
        self.use_tool()

        def on_spawn_ok(argv, env):
            write_video(temp_of(argv), "mkv")
            return FakeChild(returncode=0)

        spawn = FakeSpawn(on_spawn=on_spawn_ok)
        result, events = self.flow(spawn, output="natural-ok", data=None, close_write=False)
        final = self.videos / "Ananta" / "natural-ok.mkv"
        self.assertEqual(result, {"event": "done", "ok": True, "path": str(final),
                                  "reason": ""})
        self.assertEqual(events, [{"event": "started"}, result])
        self.assertTrue(final.is_file())
        self.assertEqual(spawn.calls[0][0][:3], [mod.RECORDER, "--file",
                                                 str(temp_of(spawn.calls[0][0]))])

        def on_spawn_fail(argv, env):
            write_video(temp_of(argv), "mkv")
            return FakeChild(returncode=1)

        spawn = FakeSpawn(on_spawn=on_spawn_fail)
        result, events = self.flow(spawn, output="natural-fail", data=None)
        self.assertEqual(result, {"event": "done", "ok": False, "path": "",
                                  "reason": "failed"})
        self.assertEqual(events, [{"event": "started"}, result])
        self.assertFalse((self.videos / "Ananta" / "natural-fail.mkv").exists())
        self.assert_no_partials()
        self.assert_lock_free()

    def test_two_hour_limit_discards_and_stops_child(self):
        self.assertEqual(mod.MAX_DURATION, 7200)
        self.assertGreater(mod.STOP_TIMEOUT, 0)
        self.valid_session()
        self.use_tool()
        children = []

        def on_spawn(argv, env):
            temp = temp_of(argv)

            def on_signal(child, sig):
                if sig == signal.SIGINT:
                    write_video(temp, "mkv")
                    return None
                return -9

            child = FakeChild(on_signal=on_signal)
            children.append(child)
            return child

        spawn = FakeSpawn(on_spawn=on_spawn)
        result, events = self.flow(spawn, data=None, max_duration=0.04, stop_timeout=0.05)
        self.assertEqual(result, {"event": "done", "ok": False, "path": "",
                                  "reason": "timeout"})
        self.assertEqual(events, [{"event": "started"}, result])
        self.assertEqual(children[0].signals, [signal.SIGINT, signal.SIGKILL])
        self.assertFalse((self.videos / "Ananta" / "video.mkv").exists())
        self.assert_no_partials()
        self.assert_lock_free()

    def test_busy_lock_prevents_second_instance(self):
        self.valid_session()
        self.use_tool()
        spawn, children = self.stop_spawn()
        second = []
        events = []

        def emit(event):
            events.append(event)
            if event["event"] == "started" and not second:
                second_events = []
                second_spawn = FakeSpawn(error=AssertionError("segunda instância não podia iniciar"))
                res = mod.record("outra", env=self.env, emit=second_events.append,
                                 spawn=second_spawn, stdin_fd=-1)
                second.append((res, second_events, second_spawn))

        result, _ = self.flow(spawn, emit=emit)
        self.assertTrue(result["ok"], result)
        self.assertEqual([e["event"] for e in events], ["started", "done"])
        self.assertEqual(len(second), 1)
        second_result, second_events, second_spawn = second[0]
        expected = {"event": "done", "ok": False, "path": "", "reason": "busy"}
        self.assertEqual(second_result, expected)
        self.assertEqual(second_events, [expected])
        self.assertEqual(second_spawn.calls, [])
        self.assertFalse((self.videos / "Ananta" / "outra.mkv").exists())
        self.assertEqual(children[0].signals, [signal.SIGINT])
        self.assert_no_partials()
        self.assert_lock_free()

    def test_lock_is_private_exclusive_and_refuses_symlink_or_special_file(self):
        fd = mod._acquire_lock(self.runtime)
        lock = self.runtime / mod.LOCK_NAME
        info = lock.lstat()
        self.assertTrue(stat.S_ISREG(info.st_mode))
        self.assertEqual(info.st_uid, os.getuid())
        self.assertEqual(stat.S_IMODE(info.st_mode), 0o600)
        with self.assertRaises(mod._Reject) as caught:
            mod._acquire_lock(self.runtime)
        self.assertEqual(caught.exception.reason, "busy")
        os.close(fd)
        self.assert_lock_free()
        self.assertTrue(lock.exists())

        # Arquivo de lock pré-existente com modo largo é corrigido para 0600.
        other = self.root / "runtime-outro"
        other.mkdir(mode=0o700)
        loose = other / mod.LOCK_NAME
        loose.write_bytes(b"lock")
        os.chmod(loose, 0o644)
        fd = mod._acquire_lock(other)
        self.assertEqual(stat.S_IMODE(loose.lstat().st_mode), 0o600)
        os.close(fd)

        # Symlink no lock nunca é seguido nem altera o alvo.
        linked_runtime = self.root / "runtime-link-lock"
        linked_runtime.mkdir(mode=0o700)
        target = self.root / "alvo-lock"
        target.write_bytes(b"intocado")
        os.chmod(target, 0o644)
        (linked_runtime / mod.LOCK_NAME).symlink_to(target)
        with self.assertRaises(mod._Reject) as caught:
            mod._acquire_lock(linked_runtime)
        self.assertEqual(caught.exception.reason, "busy")
        self.assertEqual(target.read_bytes(), b"intocado")
        self.assertEqual(stat.S_IMODE(target.lstat().st_mode), 0o644)

        # FIFO não bloqueia a abertura e é recusado por não ser arquivo regular.
        fifo_runtime = self.root / "runtime-fifo"
        fifo_runtime.mkdir(mode=0o700)
        os.mkfifo(fifo_runtime / mod.LOCK_NAME, 0o600)
        with self.assertRaises(mod._Reject) as caught:
            mod._acquire_lock(fifo_runtime)
        self.assertEqual(caught.exception.reason, "busy")


class SignalTests(Base):
    def test_signal_child_targets_only_own_group_or_child(self):
        child = FakeChild(pid=4242)
        with patch.object(mod.os, "getpgid", return_value=4242) as getpgid, \
                patch.object(mod.os, "killpg") as killpg:
            self.assertTrue(mod._signal_child(child, signal.SIGINT))
            getpgid.assert_called_once_with(4242)
            killpg.assert_called_once_with(4242, signal.SIGINT)
            self.assertEqual(child.signals, [])
        with patch.object(mod.os, "getpgid", return_value=4242), \
                patch.object(mod.os, "killpg", side_effect=ProcessLookupError):
            self.assertFalse(mod._signal_child(child, signal.SIGINT))
        with patch.object(mod.os, "getpgid", return_value=999), \
                patch.object(mod.os, "killpg",
                             side_effect=AssertionError("grupo errado não podia ser sinalizado")):
            self.assertTrue(mod._signal_child(child, signal.SIGTERM))
            self.assertEqual(child.signals, [signal.SIGTERM])
        with patch.object(mod.os, "getpgid", side_effect=ProcessLookupError):
            self.assertTrue(mod._signal_child(child, signal.SIGINT))
            self.assertEqual(child.signals, [signal.SIGTERM, signal.SIGINT])
        child.returncode = 0
        with patch.object(mod.os, "getpgid") as getpgid, \
                patch.object(mod.os, "killpg") as killpg:
            self.assertFalse(mod._signal_child(child, signal.SIGINT))
            getpgid.assert_not_called()
            killpg.assert_not_called()

    def test_stop_child_escalation_and_unreaped_path(self):
        child = FakeChild(on_signal=lambda fake, sig: 0)
        self.assertEqual(mod._stop_child(child, 0.02), ("exited", 0))
        self.assertEqual(child.signals, [signal.SIGINT])

        class Stubborn(FakeChild):
            def send_signal(self, sig):
                self.signals.append(sig)

            def wait(self, timeout=None):
                self.wait_calls.append(timeout)
                raise subprocess.TimeoutExpired("wf-recorder", timeout)

        stubborn = Stubborn()
        self.assertEqual(mod._stop_child(stubborn, 0.01), ("unreaped", None))
        self.assertEqual(stubborn.signals, [signal.SIGINT, signal.SIGKILL])
        self.assertEqual(stubborn.wait_calls, [1.0])


class OutputTests(Base):
    def test_done_shape_and_reasons(self):
        self.assertEqual(mod.REASONS, ("", "unavailable", "preview", "input", "busy",
                                       "failed", "save", "cancelled", "timeout"))
        self.assertEqual(mod._done(), {"event": "done", "ok": True, "path": "",
                                       "reason": ""})
        self.assertEqual(mod._done("", "/x/video.mkv"),
                         {"event": "done", "ok": True, "path": "/x/video.mkv",
                          "reason": ""})
        for reason in mod.REASONS:
            with self.subTest(reason=reason):
                done = mod._done(reason, "/x/video.mkv")
                self.assertEqual(list(done), ["event", "ok", "path", "reason"])
                self.assertEqual(done["event"], "done")
                self.assertIs(done["ok"], reason == "")
                self.assertEqual(done["reason"], reason)
                self.assertEqual(done["path"], "/x/video.mkv" if reason == "" else "")

    def test_stdout_emit_survives_closed_pipe_without_writing_anything_else(self):
        class Broken:
            def write(self, _text):
                raise BrokenPipeError

            def flush(self):
                raise BrokenPipeError

        with patch.object(sys, "stdout", Broken()):
            self.assertIsNone(mod._stdout_emit({"event": "started"}))
        out = io.StringIO()
        with patch.object(sys, "stdout", out):
            mod._stdout_emit({"event": "started"})
            mod._stdout_emit(mod._done("save"))
        lines = out.getvalue().splitlines()
        self.assertEqual([json.loads(line) for line in lines],
                         [{"event": "started"},
                          {"event": "done", "ok": False, "path": "", "reason": "save"}])


if __name__ == "__main__":
    unittest.main()
