"""Session sound contract: mocked player, pure PCM/WAV synthesis, no real audio."""
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import session_sound as app
from synthetic_binaries import TRUSTED_PATH, synthetic_binaries


JAY_ENV = {
    "JAY_SHELL_SESSION": "1",
    "ANANTA_SESSION_BACKEND": "jay",
    "ANANTA_SESSION_ROLE": "managed",
    "ANANTA_SESSION_PID": "4242",
    "HOME": "/nonexistent",
    "XDG_RUNTIME_DIR": "/nonexistent",
    "WAYLAND_DISPLAY": "wayland-9",
}
HYPR_ENV = {
    "ANANTA_DESKTOP": "1",
    "ANANTA_SESSION_BACKEND": "hyprland",
    "ANANTA_SESSION_ROLE": "attached",
    "ANANTA_SESSION_PID": "4242",
    "HYPRLAND_INSTANCE_SIGNATURE": "synthetic",
    "HOME": "/nonexistent",
    "XDG_RUNTIME_DIR": "/nonexistent",
    "WAYLAND_DISPLAY": "wayland-9",
}
JAY_REPORT = {
    "version": 1, "identityValid": True, "backend": "jay",
    "role": "managed", "reason": "",
}
HYPR_REPORT = {
    "version": 1, "identityValid": True, "backend": "hyprland",
    "role": "attached", "reason": "",
}
EXPECTED_CHILD_ENV = {
    "PATH": TRUSTED_PATH,
    "HOME": "/nonexistent",
    "LC_ALL": "C",
    "LANG": "C",
    "XDG_RUNTIME_DIR": "/nonexistent",
    "PIPEWIRE_RUNTIME_DIR": "/nonexistent",
    "PIPEWIRE_REMOTE": "pipewire-0",
}


def proc(returncode=0, stdout=b"", stderr=b""):
    return subprocess.CompletedProcess([], returncode, stdout=stdout, stderr=stderr)


class FakeRunner:
    """Strict scripted player: any unexpected call fails the test."""

    def __init__(self, outcomes=(), inspect=None):
        self.outcomes = list(outcomes)
        self.calls = []
        self.inspect = inspect

    def __call__(self, cmd, *, timeout, env, pass_fds):
        self.calls.append((list(cmd), timeout, dict(env), tuple(pass_fds)))
        if self.inspect is not None:
            self.inspect(list(cmd), tuple(pass_fds))
        if not self.outcomes:
            raise AssertionError("unexpected player call")
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def run_mocked(argv, env=JAY_ENV, report=JAY_REPORT, outcomes=(proc(0),),
               inspect=None):
    runner = FakeRunner(outcomes, inspect=inspect)
    with synthetic_binaries(app.binaries, ("pw-play",)), \
            patch.object(app.session_identity, "identify",
                         return_value=report) as identify:
        result = app.execute(argv, env=env, runner=runner)
    return result, runner, identify


# ---------------------------------------------------------------------------
# Synthetic container fixtures (pure bytes, never decoded or played).
# ---------------------------------------------------------------------------

def _lacing(payload):
    segments = [255] * (len(payload) // 255)
    remainder = len(payload) % 255
    if remainder or not segments:
        segments.append(remainder)
    else:
        segments.append(0)
    return segments


def ogg_page(header_type, granule, serial, sequence, payload):
    segments = _lacing(payload)
    header = (
        b"OggS" + bytes([0, header_type])
        + struct.pack("<q", granule) + struct.pack("<I", serial)
        + struct.pack("<I", sequence) + b"\x00\x00\x00\x00"
        + bytes([len(segments)]) + bytes(segments)
    )
    return header + payload


def ogg_opus(granule=48312, pre_skip=312, serial=77):
    head = (b"OpusHead" + bytes([1, 1]) + struct.pack("<H", pre_skip)
            + struct.pack("<I", 48000) + struct.pack("<h", 0) + bytes([0]))
    return (ogg_page(0x02, 0, serial, 0, head)
            + ogg_page(0x04, granule, serial, 1, b"\x00" * 16))


def ogg_vorbis(granule=44100, rate=44100, serial=55):
    ident = (b"\x01vorbis" + struct.pack("<I", 0) + bytes([2])
             + struct.pack("<I", rate) + struct.pack("<iii", 0, 0, 0)
             + bytes([0xB8, 1]))
    return (ogg_page(0x02, 0, serial, 0, ident)
            + ogg_page(0x04, granule, serial, 1, b"\x00" * 16))


def flac_bytes(rate=44100, total=44100, frame=True):
    packed = ((rate << 44) | ((2 - 1) << 41) | ((16 - 1) << 36) | total)
    streaminfo = (struct.pack(">HH", 4096, 4096) + b"\x00\x00\x00"
                  + b"\x00\x00\x00" + packed.to_bytes(8, "big")
                  + b"\x00" * 16)
    header = bytes([0x80]) + len(streaminfo).to_bytes(3, "big")
    return b"fLaC" + header + streaminfo + (b"\xff\xf8\x00\x00" if frame else b"")


def long_wav_bytes(seconds=11, rate=8000):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(1)
        output.setframerate(rate)
        output.writeframes(b"\x80" * (rate * seconds))
    return buffer.getvalue()


def write_file(root, relative, data):
    path = Path(root) / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)
    return str(path)


class ContractAndUsage(unittest.TestCase):
    def test_result_shape_and_fixed_vocabulary(self):
        results = [
            app._success("internal"),
            app._success("system"),
            app._success("file"),
            app._failure("usage"),
            app._failure("timeout", "file"),
            app._success("bogus"),
            app._failure("error", "/tmp/leak"),
            app._result(ok=True, reason="x", source="internal"),
            app._result(ok="yes", reason="", source="internal"),
            app._result(ok=False, reason=None, source=None),
        ]
        for result in results:
            with self.subTest(result=result):
                self.assertEqual(list(result), ["ok", "reason", "source"])
                self.assertIs(type(result["ok"]), bool)
                self.assertIs(type(result["reason"]), str)
                self.assertIs(type(result["source"]), str)
                self.assertIn(result["source"], ("", "system", "file", "internal"))
                if result["ok"]:
                    self.assertEqual(result["reason"], "")
                    self.assertNotEqual(result["source"], "")
        self.assertEqual(results[0], {"ok": True, "reason": "", "source": "internal"})
        self.assertEqual(results[3], {"ok": False, "reason": "usage", "source": ""})
        self.assertEqual(results[4], {"ok": False, "reason": "timeout", "source": "file"})
        self.assertEqual(results[5], {"ok": False, "reason": "error", "source": ""})
        self.assertEqual(results[6], {"ok": False, "reason": "error", "source": ""})
        self.assertEqual(results[7], {"ok": False, "reason": "x", "source": "internal"})
        self.assertEqual(results[8], {"ok": False, "reason": "error", "source": "internal"})

    def test_usage_is_rejected_before_gate_or_player(self):
        runner = FakeRunner()
        usage = [
            [], ["login"], ["halt", "--theme", "ananta", "--volume", "50"],
            ["login", "--theme", "bogus", "--volume", "50"],
            ["login", "--theme", "ananta"],
            ["login", "--volume", "50"],
            ["login", "--theme=ananta", "--volume=50"],
            ["login", "--theme", "ananta", "--volume", "0"],
            ["login", "--theme", "ananta", "--volume", "101"],
            ["login", "--theme", "ananta", "--volume", "-1"],
            ["login", "--theme", "ananta", "--volume", "50.0"],
            ["login", "--theme", "ananta", "--volume", "abc"],
            ["login", "--theme", "ananta", "--volume", ""],
            ["login", "--theme", "ananta", "--volume", "1000"],
            ["login", "--theme", "ananta", "--volume", " 50"],
            ["login", "--theme", "ananta", "--volume", "50", "--extra", "x"],
            ["login", "--theme", "ananta", "--theme", "ocean", "--volume", "50"],
            ["login", "--theme", "ananta", "--volume", "50", "--volume", "60"],
            ["login", "--theme", "ananta", "--volume", "50", "--file"],
            ["login", "--theme", "ananta", "--volume", "50", "--file", "/tmp/a",
             "--file", "/tmp/b"],
            ["login", "--theme", "ananta", "--volume"],
            ["login", "--theme", "ananta", "--volume", "50", "extra"],
            ["login", 1, "--theme", "ananta"],
            ["login", "--theme", "ananta", "--volume", 50],
            "login", None,
        ]
        with patch.object(app.session_identity, "identify",
                          side_effect=AssertionError("identify")) as identify, \
                patch.object(app.os, "open", side_effect=AssertionError("open")), \
                patch.object(app.os, "memfd_create",
                             side_effect=AssertionError("memfd")):
            for argv in usage:
                with self.subTest(argv=argv):
                    self.assertEqual(app.execute(argv, env=JAY_ENV, runner=runner),
                                     app._failure("usage"))
            bad_calls = [
                dict(event="halt", theme="ananta", volume=50),
                dict(event=["login"], theme="ananta", volume=50),
                dict(event="login", theme="Ananta", volume=50),
                dict(event="login", theme="ananta", volume=0),
                dict(event="login", theme="ananta", volume=101),
                dict(event="login", theme="ananta", volume="50"),
                dict(event="login", theme="ananta", volume=True),
                dict(event="login", theme="ananta", volume=50.0),
                dict(event="login", theme="ananta", volume=50, file=42),
                dict(event="login", theme="ananta", volume=50, file=[]),
            ]
            for call in bad_calls:
                with self.subTest(call=call):
                    self.assertEqual(
                        app.play(env=JAY_ENV, runner=runner, **call),
                        app._failure("usage"))
        identify.assert_not_called()
        self.assertEqual(runner.calls, [])

    def test_cli_flag_order_and_volume_mapping_are_flexible(self):
        seen = []

        def inspect(cmd, fds):
            seen.append(cmd)

        runner = FakeRunner([proc(0), proc(0)], inspect=inspect)
        with synthetic_binaries(app.binaries, ("pw-play",)), \
                patch.object(app.session_identity, "identify",
                             return_value=JAY_REPORT):
            first = app.execute(
                ["login", "--volume", "007", "--theme", "ananta"],
                env=JAY_ENV, runner=runner)
            second = app.execute(
                ["login", "--volume", "100", "--theme", "ananta"],
                env=JAY_ENV, runner=runner)
        self.assertEqual(first, app._success("internal"))
        self.assertEqual(second, app._success("internal"))
        self.assertEqual(seen[0][1], "--volume=0.07")
        self.assertEqual(seen[1][1], "--volume=1.00")

    def test_main_prints_one_json_line_without_paths(self):
        runner = FakeRunner([proc(0)])
        stream = io.StringIO()
        with synthetic_binaries(app.binaries, ("pw-play",)), \
                patch.object(app.session_identity, "identify",
                             return_value=JAY_REPORT) as identify:
            code = app.main(["test", "--theme", "ananta", "--volume", "100"],
                            env=JAY_ENV, runner=runner, stream=stream)
        identify.assert_called_once_with(JAY_ENV)
        self.assertEqual(code, 0)
        text = stream.getvalue()
        self.assertTrue(text.endswith("\n"))
        self.assertEqual(text.count("\n"), 1)
        self.assertNotIn("/", text)
        self.assertNotIn("tmp", text.lower())
        self.assertEqual(text, '{"ok":true,"reason":"","source":"internal"}\n')
        self.assertEqual(json.loads(text),
                         {"ok": True, "reason": "", "source": "internal"})

        stream = io.StringIO()
        with patch.object(app.session_identity, "identify",
                          side_effect=AssertionError("identify")) as identify:
            code = app.main(["test", "--theme", "ananta", "--volume", "50"],
                            env={}, runner=FakeRunner(), stream=stream)
        identify.assert_not_called()
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(stream.getvalue()),
                         {"ok": False, "reason": "blocked", "source": ""})
        self.assertEqual(stream.getvalue().count("\n"), 1)

        stream = io.StringIO()
        with patch.object(app, "execute", side_effect=RuntimeError("boom")):
            code = app.main(["test"], env=JAY_ENV, stream=stream)
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(stream.getvalue()),
                         {"ok": False, "reason": "error", "source": ""})

    def test_ambient_nested_test_process_is_blocked_by_default(self):
        stream = io.StringIO()
        with patch.object(app.session_identity, "identify",
                          side_effect=AssertionError("identify")) as identify:
            code = app.main(["volume", "--theme", "ananta", "--volume", "50"],
                            stream=stream)
        identify.assert_not_called()
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(stream.getvalue()),
                         {"ok": False, "reason": "blocked", "source": ""})


class SessionGate(unittest.TestCase):
    def test_preflight_blocks_before_identify_and_any_io(self):
        jay = JAY_ENV
        hypr = HYPR_ENV
        hypr_no_desktop = dict(hypr)
        hypr_no_desktop.pop("ANANTA_DESKTOP")
        hypr_no_backend = dict(hypr)
        hypr_no_backend.pop("ANANTA_SESSION_BACKEND")
        jay_no_legacy = dict(jay)
        jay_no_legacy.pop("JAY_SHELL_SESSION")
        cases = [
            {}, {"HOME": "/nonexistent"},
            dict(jay, MAFU_NESTED="1"), dict(jay, MAFU_NESTED=""),
            dict(jay, WAYLAND_SOCKET="7"), dict(jay, WAYLAND_SOCKET=""),
            dict(jay, ANANTA_SESSION_ROLE="editor"),
            dict(jay, ANANTA_SESSION_ROLE="lab"),
            dict(jay, ANANTA_SESSION_ROLE="attached"),
            dict(jay, ANANTA_SESSION_ROLE=""),
            dict(jay, ANANTA_SESSION_BACKEND="hyprland"),
            dict(jay, ANANTA_SESSION_BACKEND="none"),
            dict(jay, ANANTA_SESSION_BACKEND=""),
            jay_no_legacy, dict(jay, JAY_SHELL_SESSION="true"),
            dict(jay, JAY_SHELL_SESSION="0"), dict(jay, JAY_SHELL_SESSION=""),
            {"ANANTA_SESSION_BACKEND": "jay", "ANANTA_SESSION_ROLE": "managed",
             "ANANTA_SESSION_PID": "4242"},
            dict(hypr, MAFU_NESTED="1"), dict(hypr, MAFU_NESTED=""),
            dict(hypr, WAYLAND_SOCKET="3"), dict(hypr, WAYLAND_SOCKET=""),
            dict(hypr, ANANTA_SESSION_ROLE="editor"),
            dict(hypr, ANANTA_SESSION_ROLE="lab"),
            dict(hypr, ANANTA_SESSION_ROLE="managed"),
            dict(hypr, ANANTA_SESSION_ROLE=""),
            dict(hypr, ANANTA_SESSION_BACKEND="jay"),
            dict(hypr, ANANTA_SESSION_BACKEND="none"),
            dict(hypr, ANANTA_SESSION_BACKEND=""),
            hypr_no_desktop, hypr_no_backend,
            dict(hypr, ANANTA_DESKTOP="0"), dict(hypr, ANANTA_DESKTOP="true"),
            dict(hypr, ANANTA_DESKTOP="1", JAY_SHELL_SESSION="1"),
            dict(hypr, JAY_SHELL_SESSION="0"),
            dict(hypr, JAY_SHELL_SESSION="true"),
        ]
        runner = FakeRunner()
        with patch.object(app.session_identity, "identify",
                          side_effect=AssertionError("identify")) as identify, \
                patch.object(app.os, "open",
                             side_effect=AssertionError("file io")), \
                patch.object(app.os, "memfd_create",
                             side_effect=AssertionError("memfd io")), \
                patch.object(app, "_find_system_sound",
                             side_effect=AssertionError("system lookup")), \
                patch.object(app, "_synthesize",
                             side_effect=AssertionError("synth")):
            for env in cases:
                with self.subTest(env=env):
                    self.assertEqual(
                        app.execute(["test", "--theme", "ananta", "--volume", "50"],
                                    env=env, runner=runner),
                        app._failure("blocked"))
                    self.assertEqual(
                        app.execute(["login", "--theme", "freedesktop",
                                     "--volume", "50", "--file", "/tmp/a.wav"],
                                    env=env, runner=runner),
                        app._failure("blocked"))
                    self.assertEqual(
                        app.play("volume", env, theme="ananta", volume=50,
                                 runner=runner),
                        app._failure("blocked"))
        identify.assert_not_called()
        self.assertEqual(runner.calls, [])
        for value in (None, 42, "env", [], object()):
            self.assertEqual(app._preflight(value), ("blocked", ""))

    def test_identity_mismatch_or_error_is_unverified_without_io(self):
        bad_reports = [
            None, {}, [], "ok",
            dict(JAY_REPORT, identityValid=False),
            dict(JAY_REPORT, identityValid=1),
            dict(JAY_REPORT, backend="hyprland"),
            dict(JAY_REPORT, role="editor"),
            dict(JAY_REPORT, role="lab"),
            dict(JAY_REPORT, role="attached"),
            dict(HYPR_REPORT, backend="jay"),
            dict(HYPR_REPORT, role="managed"),
            dict(HYPR_REPORT, role="lab"),
            dict(HYPR_REPORT, identityValid=False),
        ]
        for report in bad_reports:
            with self.subTest(report=report):
                env = HYPR_ENV if isinstance(report, dict) and report.get("role") == "managed" else JAY_ENV
                runner = FakeRunner()
                with patch.object(app.session_identity, "identify",
                                  return_value=report), \
                        patch.object(app.os, "open",
                                     side_effect=AssertionError("file io")), \
                        patch.object(app.os, "memfd_create",
                                     side_effect=AssertionError("memfd io")):
                    self.assertEqual(
                        app.execute(["test", "--theme", "ananta", "--volume", "50"],
                                    env=env, runner=runner),
                        app._failure("unverified"))
                self.assertEqual(runner.calls, [])
        for error in (RuntimeError("x"), OSError("x"), ValueError("x")):
            runner = FakeRunner()
            with patch.object(app.session_identity, "identify", side_effect=error), \
                    patch.object(app.os, "memfd_create",
                                 side_effect=AssertionError("memfd io")):
                self.assertEqual(
                    app.execute(["test", "--theme", "ananta", "--volume", "50"],
                                env=JAY_ENV, runner=runner),
                    app._failure("unverified"))
            self.assertEqual(runner.calls, [])

    def test_allowed_contexts_identify_once_then_do_io(self):
        events = []
        real_memfd = os.memfd_create

        def fake_identify(env):
            events.append("identify")
            return JAY_REPORT if env is JAY_ENV else HYPR_REPORT

        def fake_memfd(*args, **kwargs):
            events.append("memfd")
            return real_memfd(*args, **kwargs)

        def inspect(cmd, fds):
            events.append("player")
            self.assertEqual(len(fds), 1)
            self.assertEqual(cmd[0], "/usr/bin/pw-play")
            self.assertEqual(cmd[-1], f"/proc/self/fd/{fds[0]}")

        for env, report in ((JAY_ENV, JAY_REPORT), (HYPR_ENV, HYPR_REPORT)):
            events.clear()
            runner = FakeRunner([proc(0)], inspect=inspect)
            with synthetic_binaries(app.binaries, ("pw-play",)), \
                    patch.object(app.session_identity, "identify",
                                 side_effect=fake_identify) as identify, \
                    patch.object(app.os, "memfd_create", side_effect=fake_memfd):
                result = app.execute(["test", "--theme", "ananta", "--volume", "50"],
                                     env=env, runner=runner)
            with self.subTest(env=env):
                self.assertEqual(result, app._success("internal"))
                identify.assert_called_once_with(env)
                self.assertEqual(events, ["identify", "memfd", "player"])
                self.assertEqual(len(runner.calls), 1)


class UserFileValidation(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(self.temp.cleanup)
        self.root = self.temp.name

    def run_file(self, path, theme="freedesktop", volume="25", event="test",
                 outcomes=(proc(0),), inspect=None, env=JAY_ENV):
        return run_mocked([event, "--theme", theme, "--volume", volume,
                           "--file", path], env=env, outcomes=outcomes,
                          inspect=inspect)

    def assert_rejected(self, path, reason):
        runner = FakeRunner()
        with synthetic_binaries(app.binaries, ("pw-play",)), \
                patch.object(app.session_identity, "identify",
                             return_value=JAY_REPORT) as identify, \
                patch.object(app.os, "memfd_create",
                             side_effect=AssertionError("fallback synth")):
            result = app.execute(
                ["test", "--theme", "freedesktop", "--volume", "25",
                 "--file", path], env=JAY_ENV, runner=runner)
        identify.assert_called_once_with(JAY_ENV)
        self.assertEqual(result, app._failure(reason))
        self.assertEqual(runner.calls, [])

    def test_valid_user_files_are_validated_and_played_from_same_fd(self):
        fixtures = [
            ("one.wav", app._wav_bytes("test"), "wav"),
            ("one.oga", ogg_vorbis(), "ogg"),
            ("two.ogg", ogg_opus(), "ogg"),
            ("three.flac", flac_bytes(), "flac"),
        ]
        for name, data, expected_format in fixtures:
            with self.subTest(name=name):
                self.assertEqual(app._inspect_audio(data), (expected_format, ""))
                path = write_file(self.root, name, data)
                seen = {}

                def inspect(cmd, fds):
                    self.assertEqual(len(fds), 1)
                    seen["fd"] = fds[0]
                    seen["data"] = os.pread(fds[0], len(data) + 16, 0)
                    seen["cmd"] = cmd
                    self.assertTrue(os.path.exists(f"/proc/self/fd/{fds[0]}"))

                result, runner, identify = self.run_file(
                    path, volume="25", inspect=inspect)
                identify.assert_called_once_with(JAY_ENV)
                self.assertEqual(result, app._success("file"))
                self.assertEqual(seen["data"], data)
                cmd, timeout, env, pass_fds = runner.calls[0]
                self.assertEqual(cmd[0], "/usr/bin/pw-play")
                self.assertEqual(cmd[1], "--volume=0.25")
                self.assertEqual(cmd[2], f"/proc/self/fd/{seen['fd']}")
                self.assertEqual(pass_fds, (seen["fd"],))
                self.assertEqual(timeout, 6.0)
                self.assertEqual(env, EXPECTED_CHILD_ENV)
                self.assertNotIn(path, " ".join(cmd))
                self.assertNotIn(self.root, " ".join(cmd))
                with self.assertRaises(OSError):
                    os.fstat(seen["fd"])

    def test_valid_formats_and_duration_limits(self):
        self.assertEqual(app._inspect_audio(ogg_opus(granule=48312)), ("ogg", ""))
        self.assertEqual(app._inspect_audio(ogg_vorbis(granule=44100)), ("ogg", ""))
        self.assertEqual(app._inspect_audio(flac_bytes()), ("flac", ""))
        self.assertEqual(app._inspect_audio(ogg_opus(granule=48000 * 30 + 312)),
                         ("", "too-long"))
        self.assertEqual(app._inspect_audio(ogg_vorbis(granule=44100 * 30)),
                         ("", "too-long"))
        self.assertEqual(app._inspect_audio(flac_bytes(total=44100 * 30)),
                         ("", "too-long"))
        self.assertEqual(app._inspect_audio(long_wav_bytes(seconds=11)),
                         ("", "too-long"))
        self.assertEqual(app._inspect_audio(long_wav_bytes(seconds=10)),
                         ("wav", ""))

    def test_unsafe_paths_uris_missing_and_non_regular(self):
        target = write_file(self.root, "real.wav", app._wav_bytes("test"))
        link = os.path.join(self.root, "link.wav")
        os.symlink(target, link)
        real_dir = os.path.join(self.root, "dir")
        os.mkdir(real_dir)
        write_file(real_dir, "inside.wav", app._wav_bytes("test"))
        alias = os.path.join(self.root, "alias")
        os.symlink(real_dir, alias)
        fifo = os.path.join(self.root, "pipe.wav")
        os.mkfifo(fifo)
        cases = [
            ("", "unsafe"),
            ("relative.wav", "unsafe"),
            ("./relative.wav", "unsafe"),
            (f"file://{target}", "unsafe"),
            ("https://example.com/sound.wav", "unsafe"),
            ("data:audio/wav;base64,AAAA", "unsafe"),
            ("/" + "a" * 5000, "unsafe"),
            (os.path.join(self.root, "bad\nname.wav"), "unsafe"),
            (self.root + "/../" + os.path.basename(self.root) + "/real.wav", "unsafe"),
            (self.root + "/./real.wav", "unsafe"),
            ("/", "unsafe"),
            ("/dev/null", "unsafe"),
            ("/dev/zero", "unsafe"),
            (self.root, "unsafe"),
            (link, "unsafe"),
            (os.path.join(alias, "inside.wav"), "unsafe"),
            (fifo, "unsafe"),
            (os.path.join(self.root, "missing.wav"), "missing"),
            (os.path.join(self.root, "missing-dir", "a.wav"), "missing"),
            (os.path.join(target, "child.wav"), "missing"),
        ]
        for path, reason in cases:
            with self.subTest(path=path):
                self.assert_rejected(path, reason)

    def test_size_signature_and_structure_rejections(self):
        empty = write_file(self.root, "empty.wav", b"")
        self.assert_rejected(empty, "invalid-file")
        text = write_file(self.root, "notes.txt", b"not an audio file at all")
        self.assert_rejected(text, "unsupported")
        mp3 = write_file(self.root, "fake.mp3", b"ID3\x04" + b"\x00" * 64)
        self.assert_rejected(mp3, "unsupported")

        wav = app._wav_bytes("test")
        trunc_wav = write_file(self.root, "trunc.wav", wav[:-12])
        self.assert_rejected(trunc_wav, "invalid-file")
        riff_only = write_file(self.root, "riff.wav", b"RIFF\x24\x00\x00\x00WAVE")
        self.assert_rejected(riff_only, "invalid-file")
        bad_align = bytearray(wav)
        fmt_pos = bytes(bad_align).find(b"fmt ")
        struct.pack_into("<H", bad_align, fmt_pos + 8 + 12, 1)
        self.assert_rejected(write_file(self.root, "align.wav", bytes(bad_align)),
                             "invalid-file")
        bad_rate = bytearray(wav)
        struct.pack_into("<I", bad_rate, fmt_pos + 8 + 4, 100)
        struct.pack_into("<I", bad_rate, fmt_pos + 8 + 8, 200)
        self.assert_rejected(write_file(self.root, "rate.wav", bytes(bad_rate)),
                             "invalid-file")

        self.assert_rejected(
            write_file(self.root, "bad.ogg", b"OggS" + b"\x00" * 40),
            "invalid-file")
        self.assert_rejected(
            write_file(self.root, "bad.oga", ogg_opus(granule=0)),
            "invalid-file")
        wrong_serial = (ogg_page(0x02, 0, 1, 0, b"OpusHead" + bytes([1, 1])
                                 + struct.pack("<H", 0) + struct.pack("<I", 48000)
                                 + b"\x00" * 3)
                        + ogg_page(0x04, 48000, 2, 1, b"\x00" * 8))
        self.assert_rejected(write_file(self.root, "serial.ogg", wrong_serial),
                             "invalid-file")
        self.assert_rejected(
            write_file(self.root, "video.ogg",
                       ogg_page(0x02, 0, 1, 0, b"\x80theora" + b"\x00" * 20)),
            "unsupported")
        self.assert_rejected(
            write_file(self.root, "bad.flac", b"fLaC" + b"\x00" * 40),
            "invalid-file")
        self.assert_rejected(
            write_file(self.root, "noframe.flac", flac_bytes(frame=False)),
            "invalid-file")
        self.assert_rejected(
            write_file(self.root, "zerorate.flac", flac_bytes(rate=0)),
            "invalid-file")
        self.assert_rejected(
            write_file(self.root, "short.flac", flac_bytes(total=0)),
            "invalid-file")

        sparse = os.path.join(self.root, "huge.wav")
        with open(sparse, "wb") as handle:
            handle.write(wav[:64])
            handle.truncate(app.MAX_FILE_BYTES + 1)
        self.assert_rejected(sparse, "too-large")

    def test_invalid_user_file_never_falls_back_to_internal(self):
        path = write_file(self.root, "broken.wav", b"RIFFxxxxWAVE")
        result, runner, identify = self.run_file(path, theme="ananta")
        identify.assert_called_once_with(JAY_ENV)
        self.assertEqual(result, app._failure("invalid-file"))
        self.assertEqual(runner.calls, [])


class SystemThemeLookup(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(self.temp.cleanup)
        self.root = self.temp.name
        self.patcher = patch.object(app, "SYSTEM_SOUND_ROOT", self.root)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def test_theme_vocabulary_and_candidate_paths(self):
        self.assertEqual(app.THEMES, ("system", "freedesktop", "ocean", "yaru", "ananta"))
        self.assertEqual(app.THEME_DIRS["system"], ("freedesktop", "ocean"))
        self.assertEqual(app.THEME_DIRS["ananta"], ())
        candidates = list(app._system_candidates("system", "login"))
        self.assertEqual(candidates[0], "freedesktop/stereo/service-login.oga")
        self.assertIn("ocean/stereo/desktop-login.wav", candidates)
        self.assertTrue(all(".." not in item and item.endswith(
            (".oga", ".ogg", ".wav")) for item in candidates))
        self.assertEqual(list(app._system_candidates("ananta", "test")), [])
        for event in app.EVENTS:
            self.assertIn(event, app.EVENT_SOUNDS)
            self.assertTrue(app.EVENT_SOUNDS[event])
            self.assertTrue(list(app._system_candidates("freedesktop", event)))

    def test_system_theme_searches_freedesktop_then_ocean(self):
        wav = app._wav_bytes("login")
        write_file(self.root, "ocean/stereo/desktop-login.wav", wav)
        seen = {}

        def inspect(cmd, fds):
            seen["data"] = os.pread(fds[0], 1024 * 1024, 0)

        result, runner, identify = run_mocked(
            ["login", "--theme", "system", "--volume", "40"],
            inspect=inspect)
        identify.assert_called_once_with(JAY_ENV)
        self.assertEqual(result, app._success("system"))
        self.assertEqual(seen["data"], wav)
        self.assertEqual(runner.calls[0][0][1], "--volume=0.40")

    def test_freedesktop_does_not_borrow_from_ocean(self):
        write_file(self.root, "ocean/stereo/desktop-login.oga", ogg_opus())
        result, runner, _ = run_mocked(
            ["login", "--theme", "freedesktop", "--volume", "40"])
        self.assertEqual(result, app._success("internal"))
        self.assertEqual(len(runner.calls), 1)
        result_ocean, _, _ = run_mocked(
            ["login", "--theme", "ocean", "--volume", "40"])
        self.assertEqual(result_ocean, app._success("system"))
        result_yaru, _, _ = run_mocked(
            ["login", "--theme", "yaru", "--volume", "40"])
        self.assertEqual(result_yaru, app._success("internal"))

    def test_system_sound_uses_descriptor_and_accepts_root_symlinks(self):
        data = ogg_opus(granule=48000 + 312)
        write_file(self.root, "freedesktop/stereo/device-added.oga", data)
        os.symlink("device-added.oga",
                   os.path.join(self.root, "freedesktop/stereo/power-plug.oga"))
        seen = {}

        def inspect(cmd, fds):
            seen["fd"] = fds[0]
            seen["data"] = os.pread(fds[0], 4096, 0)
            seen["cmd"] = cmd

        result, runner, _ = run_mocked(
            ["plug", "--theme", "freedesktop", "--volume", "60"],
            inspect=inspect)
        self.assertEqual(result, app._success("system"))
        self.assertEqual(seen["data"], data)
        self.assertEqual(seen["cmd"][-1], f"/proc/self/fd/{seen['fd']}")
        self.assertNotIn("device-added", " ".join(seen["cmd"]))
        with self.assertRaises(OSError):
            os.fstat(seen["fd"])

    def test_invalid_or_escaping_system_candidates_fall_back_to_internal(self):
        write_file(self.root, "freedesktop/stereo/alarm-clock-elapsed.oga",
                   b"garbage")
        write_file(self.root, "freedesktop/stereo/bell.oga", b"OggS" + b"\x00" * 8)
        result, runner, _ = run_mocked(
            ["timer", "--theme", "freedesktop", "--volume", "50"])
        self.assertEqual(result, app._success("internal"))
        self.assertEqual(len(runner.calls), 1)

        outside = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(outside.cleanup)
        target = write_file(outside.name, "outside.oga", ogg_opus(granule=48000))
        link = os.path.join(self.root, "ocean/stereo/bell.oga")
        os.makedirs(os.path.dirname(link), exist_ok=True)
        os.symlink(target, link)
        result, runner, _ = run_mocked(
            ["test", "--theme", "ocean", "--volume", "50"])
        self.assertEqual(result, app._success("internal"))
        self.assertEqual(len(runner.calls), 1)

    def test_ananta_theme_never_touches_system_files(self):
        write_file(self.root, "freedesktop/stereo/bell.oga", ogg_opus(granule=48000))
        with patch.object(app, "_find_system_sound",
                          side_effect=AssertionError("system lookup")):
            result, runner, _ = run_mocked(
                ["test", "--theme", "ananta", "--volume", "50"])
        self.assertEqual(result, app._success("internal"))
        self.assertEqual(len(runner.calls), 1)


class InternalSynth(unittest.TestCase):
    def test_each_event_is_a_short_clean_pcm_motive(self):
        rendered = {}
        for event in app.EVENTS:
            with self.subTest(event=event):
                data = app._wav_bytes(event)
                self.assertEqual(app._inspect_audio(data), ("wav", ""))
                self.assertEqual(data, app._wav_bytes(event))
                with wave.open(io.BytesIO(data), "rb") as source:
                    self.assertEqual(source.getnchannels(), 1)
                    self.assertEqual(source.getsampwidth(), 2)
                    self.assertEqual(source.getframerate(), app.SYNTH_RATE)
                    frames = source.getnframes()
                    samples = struct.unpack("<" + "h" * frames,
                                            source.readframes(frames))
                expected = sum(duration for _, duration in app.MOTIVES[event])
                self.assertAlmostEqual(frames / app.SYNTH_RATE, expected, places=2)
                self.assertGreater(frames / app.SYNTH_RATE, 0.05)
                self.assertLess(frames / app.SYNTH_RATE, 2.0)
                self.assertEqual(samples[0], 0)
                self.assertEqual(samples[-1], 0)
                peak = max(abs(value) for value in samples)
                self.assertGreater(peak, 2000)
                self.assertLessEqual(peak, int(app.MOTIVE_AMPLITUDE * 32767) + 1)
                self.assertLess(peak, 32767)
                rms = (sum(value * value for value in samples) / frames) ** 0.5
                self.assertGreater(rms, 200)
                biggest_step = max(abs(samples[i + 1] - samples[i])
                                   for i in range(frames - 1))
                self.assertLess(biggest_step, 1700)
                rendered[event] = data
                self.assertNotIn(b"\xff\xff", data[:44])
        self.assertEqual(len(set(rendered.values())), len(app.EVENTS))

    def test_motives_are_distinct_note_sequences(self):
        sequences = [tuple(app.MOTIVES[event]) for event in app.EVENTS]
        self.assertEqual(len(set(sequences)), len(app.EVENTS))
        for event in app.EVENTS:
            for frequency, duration in app.MOTIVES[event]:
                self.assertGreater(frequency, 100)
                self.assertLess(frequency, 4000)
                self.assertGreater(duration, 0.02)
                self.assertLess(duration, 1.0)

    def test_ananta_uses_memfd_only_and_closes_it(self):
        seen = {}

        def inspect(cmd, fds):
            self.assertEqual(len(fds), 1)
            seen["fd"] = fds[0]
            seen["data"] = os.pread(fds[0], 1024 * 1024, 0)
            seen["cmd"] = cmd
            seen["open"] = True

        with synthetic_binaries(app.binaries, ("pw-play",)), \
                patch.object(app.session_identity, "identify",
                             return_value=JAY_REPORT), \
                patch.object(app.os, "open",
                             side_effect=AssertionError("disk open")):
            runner = FakeRunner([proc(0)], inspect=inspect)
            result = app.execute(["timer", "--theme", "ananta", "--volume", "70"],
                                 env=JAY_ENV, runner=runner)
        self.assertEqual(result, app._success("internal"))
        self.assertEqual(seen["data"], app._wav_bytes("timer"))
        self.assertEqual(seen["cmd"][0], "/usr/bin/pw-play")
        self.assertEqual(seen["cmd"][1], "--volume=0.70")
        self.assertEqual(seen["cmd"][2], f"/proc/self/fd/{seen['fd']}")
        fd = runner.calls[0][3][0]
        self.assertEqual(fd, seen["fd"])
        self.assertEqual(runner.calls[0][1], 6.0)
        self.assertEqual(runner.calls[0][2], EXPECTED_CHILD_ENV)
        with self.assertRaises(OSError):
            os.fstat(fd)

    def test_memfd_failure_is_unavailable_without_player(self):
        runner = FakeRunner()
        with synthetic_binaries(app.binaries, ("pw-play",)), \
                patch.object(app.session_identity, "identify",
                             return_value=JAY_REPORT), \
                patch.object(app.os, "memfd_create", side_effect=OSError("no")):
            result = app.execute(["break", "--theme", "ananta", "--volume", "50"],
                                 env=JAY_ENV, runner=runner)
        self.assertEqual(result, app._failure("unavailable"))
        self.assertEqual(runner.calls, [])


class PlayerAndEnvironment(unittest.TestCase):
    def test_fixed_absolute_argv_and_volume_mapping(self):
        self.assertEqual(app.PW_PLAY, "/usr/bin/pw-play")
        self.assertEqual(app.PLAYER_TIMEOUT, 6.0)
        for percent, expected in ((1, "0.01"), (42, "0.42"), (99, "0.99"),
                                  (100, "1.00")):
            with self.subTest(percent=percent):
                result, runner, identify = run_mocked(
                    ["volume", "--theme", "ananta", "--volume", str(percent)])
                identify.assert_called_once_with(JAY_ENV)
                self.assertEqual(result, app._success("internal"))
                cmd, timeout, env, pass_fds = runner.calls[0]
                fd = pass_fds[0]
                self.assertEqual(cmd, ["/usr/bin/pw-play",
                                       "--volume=" + expected,
                                       f"/proc/self/fd/{fd}"])
                self.assertEqual(timeout, 6.0)
                self.assertEqual(env, EXPECTED_CHILD_ENV)

    def test_child_environment_is_minimal_and_does_not_inherit_secrets(self):
        env = dict(JAY_ENV,
                   SECRET_TOKEN="do-not-leak",
                   DBUS_SESSION_BUS_ADDRESS="unix:path=/tmp/bus",
                   DISPLAY=":0",
                   PIPEWIRE_REMOTE="remote-socket",
                   PIPEWIRE_RUNTIME_DIR="/evil",
                   LANG="pt_BR.UTF-8",
                   LC_ALL="pt_BR.UTF-8",
                   WAYLAND_DISPLAY="wayland-9")
        runner = FakeRunner([proc(0)])
        with synthetic_binaries(app.binaries, ("pw-play",)), \
                patch.object(app.session_identity, "identify",
                             return_value=JAY_REPORT):
            result = app.execute(["plug", "--theme", "ananta", "--volume", "30"],
                                 env=env, runner=runner)
        self.assertEqual(result, app._success("internal"))
        child = runner.calls[0][2]
        self.assertEqual(child, EXPECTED_CHILD_ENV)
        for forbidden in ("SECRET_TOKEN", "DBUS_SESSION_BUS_ADDRESS", "DISPLAY",
                          "WAYLAND_DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE",
                          "JAY_SHELL_SESSION", "ANANTA_SESSION_PID"):
            self.assertNotIn(forbidden, child)
        self.assertEqual(child["PIPEWIRE_REMOTE"], "pipewire-0")
        self.assertEqual(child["PATH"], TRUSTED_PATH)

    def test_missing_trusted_player_is_unavailable_without_executing_raw_path(self):
        runner = FakeRunner()
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app.binaries, "trusted_path",
                             return_value=TRUSTED_PATH), \
                patch.object(app.binaries, "is_trusted", return_value=False), \
                patch.object(app.binaries, "resolve", return_value=None):
            result = app.execute(
                ["notification", "--theme", "ananta", "--volume", "50"],
                env=JAY_ENV, runner=runner)
        self.assertEqual(result, app._failure("unavailable", "internal"))
        self.assertEqual(runner.calls, [])

    def test_empty_trusted_path_blocks_before_memfd_or_player(self):
        runner = FakeRunner()
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app.binaries, "trusted_path", return_value=""), \
                patch.object(app.os, "memfd_create",
                             side_effect=AssertionError("memfd")):
            result = app.execute(
                ["notification", "--theme", "ananta", "--volume", "50"],
                env=JAY_ENV, runner=runner)
        self.assertEqual(result, app._failure("blocked"))
        self.assertEqual(runner.calls, [])

    def test_explicit_pw_play_override_is_honored(self):
        runner = FakeRunner([proc(0)])
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app.binaries, "trusted_path",
                             return_value=TRUSTED_PATH), \
                patch.object(app, "PW_PLAY", "/opt/trusted/pw-play"), \
                patch.object(app.binaries, "is_trusted",
                             side_effect=AssertionError("trusted lookup")):
            result = app.execute(
                ["notification", "--theme", "ananta", "--volume", "50"],
                env=JAY_ENV, runner=runner)
        self.assertEqual(result, app._success("internal"))
        self.assertEqual(runner.calls[0][0][0], "/opt/trusted/pw-play")

    def test_bad_runtime_dir_is_blocked_before_memfd_or_player(self):
        for runtime in (None, "", "relative/dir", "/run/user/1\nX=1", 42):
            env = dict(JAY_ENV)
            if runtime is None:
                env.pop("XDG_RUNTIME_DIR")
            else:
                env["XDG_RUNTIME_DIR"] = runtime
            with self.subTest(runtime=runtime):
                runner = FakeRunner()
                with patch.object(app.session_identity, "identify",
                                  return_value=JAY_REPORT), \
                        patch.object(app.os, "memfd_create",
                                     side_effect=AssertionError("memfd")):
                    result = app.execute(
                        ["test", "--theme", "ananta", "--volume", "50"],
                        env=env, runner=runner)
                self.assertEqual(result, app._failure("blocked"))
                self.assertEqual(runner.calls, [])

    def test_player_failures_keep_source_and_close_fd(self):
        cases = [
            (subprocess.TimeoutExpired(cmd=["/usr/bin/pw-play"], timeout=6.0),
             "timeout"),
            (OSError("missing player"), "unavailable"),
            (ValueError("bad"), "unavailable"),
            (subprocess.SubprocessError("bad"), "unavailable"),
            (RuntimeError("unexpected"), "error"),
            (proc(1), "rejected"),
            (proc(-9), "rejected"),
            (None, "unavailable"),
            (proc("0"), "unavailable"),
            (proc(None), "unavailable"),
        ]
        for outcome, reason in cases:
            with self.subTest(reason=reason, outcome=outcome):
                opened = []

                def inspect(cmd, fds):
                    opened.append(fds[0])

                result, runner, _ = run_mocked(
                    ["notification", "--theme", "ananta", "--volume", "50"],
                    outcomes=(outcome,), inspect=inspect)
                self.assertEqual(result, app._failure(reason, "internal"))
                self.assertEqual(len(opened), 1)
                with self.assertRaises(OSError):
                    os.fstat(opened[0])

    def test_file_player_failure_and_default_runner_contract(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            path = write_file(root, "clip.wav", app._wav_bytes("test"))
            result, runner, _ = run_mocked(
                ["test", "--theme", "freedesktop", "--volume", "50",
                 "--file", path], outcomes=(proc(2),))
            self.assertEqual(result, app._failure("rejected", "file"))
            with self.assertRaises(OSError):
                os.fstat(runner.calls[0][3][0])

        cmd = ["/usr/bin/pw-play", "--volume=0.50", "/proc/self/fd/9"]
        with patch.object(app.subprocess, "run", return_value=proc(0)) as run:
            returned = app._default_runner(cmd, timeout=6.0,
                                           env=EXPECTED_CHILD_ENV,
                                           pass_fds=(9,))
        self.assertEqual(returned.returncode, 0)
        args, kwargs = run.call_args
        self.assertEqual(args, (cmd,))
        self.assertEqual(kwargs["shell"], False)
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(kwargs["stdout"], subprocess.DEVNULL)
        self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
        self.assertEqual(kwargs["timeout"], 6.0)
        self.assertEqual(kwargs["env"], EXPECTED_CHILD_ENV)
        self.assertEqual(kwargs["check"], False)
        self.assertEqual(kwargs["pass_fds"], (9,))

        with synthetic_binaries(app.binaries, ("pw-play",)), \
                patch.object(app.session_identity, "identify",
                             return_value=JAY_REPORT), \
                patch.object(app.subprocess, "run",
                             return_value=proc(0)) as run:
            result = app.execute(["break", "--theme", "ananta", "--volume", "50"],
                                 env=JAY_ENV)
        self.assertEqual(result, app._success("internal"))
        args, kwargs = run.call_args
        self.assertEqual(args[0][0], "/usr/bin/pw-play")
        self.assertEqual(args[0][1], "--volume=0.50")
        self.assertTrue(args[0][2].startswith("/proc/self/fd/"))
        self.assertEqual(kwargs["timeout"], 6.0)
        self.assertEqual(kwargs["shell"], False)
        self.assertEqual(len(kwargs["pass_fds"]), 1)
        fd = kwargs["pass_fds"][0]
        with self.assertRaises(OSError):
            os.fstat(fd)


if __name__ == "__main__":
    unittest.main(verbosity=1)
