"""Update inventory contract: synthetic replies only, never real IPC, network
or subprocesses."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import updates as app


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


def req(**overrides):
    doc = {"flatpak": False, "brew": False, "aur": False,
           "ignored": [], "online": False}
    doc.update(overrides)
    return doc


def proc(returncode=0, stdout=""):
    return subprocess.CompletedProcess([], returncode, stdout=stdout, stderr="")


class FakeRunner:
    """Strict scripted runner: an unexpected extra subprocess fails the test."""

    def __init__(self, outcomes=()):
        self.outcomes = list(outcomes)
        self.calls = []

    def __call__(self, cmd, *, timeout, env):
        self.calls.append((list(cmd), timeout, dict(env)))
        if not self.outcomes:
            raise AssertionError("unexpected subprocess")
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


class FakeFetcher:
    """Strict scripted HTTP fetcher; never touches the network."""

    def __init__(self, outcomes=()):
        self.outcomes = list(outcomes)
        self.calls = []

    def __call__(self, url, timeout):
        self.calls.append((url, timeout))
        if not self.outcomes:
            raise AssertionError("unexpected network request")
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def bins(mapping):
    return lambda tool: mapping.get(tool)


def aur_ok(version="2.0"):
    body = json.dumps({
        "type": "multiinfo", "resultcount": 1,
        "results": [{"Name": "aurpkg", "Version": version}],
    }).encode("utf-8")
    return (200, body)


class ContractAndValidation(unittest.TestCase):
    def test_result_shape_and_reason_vocabulary(self):
        for reason in ("usage", "blocked", "unverified", "error"):
            result = app._failure(reason)
            self.assertEqual(list(result),
                             ["ok", "reason", "partial",
                              "sources", "items", "total"])
            self.assertIs(result["ok"], False)
            self.assertEqual(result["reason"], reason)
            self.assertIs(result["partial"], False)
            self.assertEqual(result["sources"], [])
            self.assertEqual(result["items"], [])
            self.assertEqual(result["total"], 0)
        self.assertEqual(app._failure("secret-raw-error")["reason"], "error")
        self.assertEqual(app._failure(None)["reason"], "error")

        source = app._source("pacman", "local", True, "", 3)
        self.assertEqual(list(source),
                         ["id", "strategy", "ok", "reason", "count"])
        self.assertIs(source["ok"], True)
        self.assertEqual(source["count"], 3)
        bad_reason = app._source("pacman", "local", False, "bogus", 9)
        self.assertEqual(bad_reason["reason"], "error")
        self.assertIs(bad_reason["ok"], False)
        self.assertEqual(bad_reason["count"], 0)
        bad_ok = app._source("pacman", "local", True, "offline", 4)
        self.assertIs(bad_ok["ok"], False)
        self.assertEqual(bad_ok["reason"], "offline")
        self.assertEqual(bad_ok["count"], 0)
        false_ok = app._source("pacman", "local", 1, "", 1)
        self.assertIs(false_ok["ok"], False)
        self.assertEqual(false_ok["reason"], "error")
        self.assertEqual(false_ok["count"], 0)

    def test_invalid_requests_are_usage_before_gate_detection_or_runner(self):
        base = req(online=True, flatpak=True, brew=True, aur=True)
        bad_docs = [
            None, [], "x", 42,
            {}, {"flatpak": False},
            {**base, "extra": True},
            {k: v for k, v in base.items() if k != "ignored"},
        ]
        for key in ("flatpak", "brew", "aur", "online"):
            for value in (0, 1, "true", None, [], {}):
                bad_docs.append({**base, key: value})
        base_ignored = [
            "ignored", None, {}, "foo",
            ["ok"] * 129,
            [""], ["a" * 129], ["-foo"], ["foo bar"], ["foo*"],
            ["foo?"], ["foo[1]"], ["foo\\bar"], ["á"], [1], [None],
            ["foo\nbar"], ["foo/bar"], ["foo\tbar"],
        ]
        for ignored in base_ignored:
            bad_docs.append({**base, "ignored": ignored})
        runner = FakeRunner()
        fetcher = FakeFetcher()
        with patch.object(app.session_identity, "identify",
                          side_effect=AssertionError("identify")) as identify, \
                patch.object(app, "_binary_path",
                             side_effect=AssertionError("detect")) as detect:
            for doc in bad_docs:
                with self.subTest(doc=repr(doc)[:80]):
                    self.assertEqual(
                        app.list_updates(doc, JAY_ENV, runner=runner,
                                         fetcher=fetcher),
                        app._failure("usage"))
        identify.assert_not_called()
        detect.assert_not_called()
        self.assertEqual(runner.calls, [])
        self.assertEqual(fetcher.calls, [])

    def test_boundary_ignored_list_is_accepted(self):
        names = ["a" + str(i).zfill(127) for i in range(128)]
        self.assertTrue(all(len(name) == 128 for name in names))
        runner = FakeRunner()
        fetcher = FakeFetcher()
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", return_value=None):
            result = app.list_updates(req(ignored=names), JAY_ENV,
                                      runner=runner, fetcher=fetcher)
        self.assertEqual(result, {
            "ok": True, "reason": "", "partial": False,
            "sources": [], "items": [], "total": 0})


class IdentityGate(unittest.TestCase):
    def test_nested_guest_and_wayland_socket_block_before_subprocess_or_network(self):
        runner = FakeRunner()
        fetcher = FakeFetcher()
        for key in ("MAFU_NESTED", "ANANTA_GUEST", "WAYLAND_SOCKET"):
            for value in ("1", ""):
                env = dict(JAY_ENV, **{key: value})
                with self.subTest(key=key, value=value):
                    self.assertEqual(app._preflight(env), ("blocked", ""))
                    with patch.object(app.session_identity, "identify",
                                      side_effect=AssertionError("identify")), \
                         patch.object(app, "_binary_path",
                                      side_effect=AssertionError("binary detection")):
                        result = app.list_updates(req(online=True, flatpak=True, aur=True), env,
                                                  runner=runner, fetcher=fetcher)
                    self.assertEqual(result, app._failure("blocked"))

        self.assertEqual(runner.calls, [])
        self.assertEqual(fetcher.calls, [])

    def test_preflight_blocks_before_identify_detection_or_subprocess(self):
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
        fetcher = FakeFetcher()
        with patch.object(app.session_identity, "identify",
                          side_effect=AssertionError("identify")) as identify, \
                patch.object(app, "_binary_path",
                             side_effect=AssertionError("detect")) as detect:
            for env in cases:
                with self.subTest(env=env):
                    request = req(flatpak=True, brew=True, aur=True,
                                  online=True)
                    self.assertEqual(
                        app.list_updates(request, env, runner=runner,
                                         fetcher=fetcher),
                        app._failure("blocked"))
                    self.assertEqual(
                        app.list_updates(req(), env, runner=runner,
                                         fetcher=fetcher),
                        app._failure("blocked"))
        identify.assert_not_called()
        detect.assert_not_called()
        self.assertEqual(runner.calls, [])
        self.assertEqual(fetcher.calls, [])
        for value in (None, 42, "env", []):
            self.assertEqual(app._preflight(value), ("blocked", ""))

    def test_identify_mismatch_or_error_is_unverified_without_detection(self):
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
            dict(HYPR_REPORT, identityValid=False),
        ]
        errors = [OSError("no peer"), RuntimeError("bad"), ValueError("bad"),
                  TypeError("bad"), KeyError("bad")]
        for report in bad_reports:
            with self.subTest(report=report):
                with patch.object(app.session_identity, "identify",
                                  return_value=report) as identify, \
                        patch.object(app, "_binary_path",
                                     side_effect=AssertionError("detect")) as detect:
                    self.assertEqual(
                        app.list_updates(req(flatpak=True, online=True),
                                         JAY_ENV, runner=FakeRunner(),
                                         fetcher=FakeFetcher()),
                        app._failure("unverified"))
                identify.assert_called_once_with(JAY_ENV)
                detect.assert_not_called()
        for error in errors:
            with self.subTest(error=type(error).__name__):
                with patch.object(app.session_identity, "identify",
                                  side_effect=error) as identify, \
                        patch.object(app, "_binary_path",
                                     side_effect=AssertionError("detect")) as detect:
                    self.assertEqual(
                        app.list_updates(req(), HYPR_ENV, runner=FakeRunner(),
                                         fetcher=FakeFetcher()),
                        app._failure("unverified"))
                identify.assert_called_once_with(HYPR_ENV)
                detect.assert_not_called()

    def test_allowed_contexts_identify_once_before_any_detection(self):
        for env, report in ((JAY_ENV, JAY_REPORT), (HYPR_ENV, HYPR_REPORT)):
            with self.subTest(env=env):
                events = []

                def fake_identify(actual):
                    events.append(("identify", actual))
                    return report

                def fake_detect(tool):
                    events.append(("detect", tool))
                    return None

                with patch.object(app.session_identity, "identify",
                                  side_effect=fake_identify) as identify, \
                        patch.object(app, "_binary_path",
                                     side_effect=fake_detect) as detect:
                    result = app.list_updates(
                        req(), env, runner=FakeRunner(), fetcher=FakeFetcher())
                identify.assert_called_once_with(env)
                self.assertEqual(events[0], ("identify", env))
                self.assertEqual([tool for kind, tool in events[1:] if kind == "detect"],
                                 ["pacman", "apt", "dnf", "moss", "zypper",
                                  "dnf5", "apk", "xbps-install"])
                self.assertEqual(len(events), 9)
                self.assertEqual(result, {
                    "ok": True, "reason": "", "partial": False,
                    "sources": [], "items": [], "total": 0})
                self.assertEqual(app._preflight(env)[0], "")


class LocalSources(unittest.TestCase):
    def test_binary_path_uses_fixed_absolute_candidates_only(self):
        checked = []
        target = "/usr/local/bin/brew"

        def fake_is_trusted(path, **kwargs):
            checked.append((path, kwargs.get("expected_name"),
                            tuple(kwargs.get("roots") or ())))
            return path == target

        with patch.object(app.binaries, "is_trusted",
                          side_effect=fake_is_trusted):
            self.assertEqual(app._binary_path("brew"), target)
        candidates = list(app.BINARY_CANDIDATES["brew"])
        self.assertEqual([item[0] for item in checked],
                         candidates[:candidates.index(target) + 1])
        for _, expected_name, roots in checked:
            self.assertEqual(expected_name, "brew")
            self.assertEqual(roots, app.TRUSTED_BIN_DIRS)
        for candidate in candidates:
            self.assertTrue(candidate.startswith("/"))
            self.assertNotIn("/home/linuxbrew", candidate)
        for root in app.TRUSTED_BIN_DIRS:
            self.assertIn(root + "/brew", candidates)
        last = candidates[-1]
        with patch.object(app.binaries, "is_trusted",
                          side_effect=lambda path, **_: path == last):
            self.assertEqual(app._binary_path("brew"), last)
        with patch.object(app.binaries, "is_trusted",
                          return_value=False) as trusted:
            self.assertIsNone(app._binary_path("pacman"))
            self.assertIsNone(app._binary_path("unknown"))
        self.assertEqual(
            [entry.args[0] for entry in trusted.call_args_list],
            list(app.BINARY_CANDIDATES["pacman"]))
        for entry in trusted.call_args_list:
            self.assertEqual(entry.kwargs,
                             {"expected_name": "pacman",
                              "roots": app.TRUSTED_BIN_DIRS})

    def test_binary_path_rejects_writable_and_symlinked_spoofed_binaries(self):
        with tempfile.TemporaryDirectory(prefix="updates-spoof-",
                                         dir="/tmp") as tmp:
            base = Path(os.path.realpath(tmp))
            # User-owned or group/world-writable roots and executables are
            # rejected even when the file is executable and named correctly.
            fake_root = base / "bin"
            fake_root.mkdir()
            spoof = fake_root / "pacman"
            spoof.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            spoof.chmod(0o777)
            fake_root.chmod(0o777)
            with patch.object(app, "BINARY_CANDIDATES",
                              {"pacman": (str(spoof),)}), \
                    patch.object(app, "TRUSTED_BIN_DIRS", (str(fake_root),)):
                self.assertIsNone(app._binary_path("pacman"))
            # A symlink in a trusted-looking root pointing to a writable
            # outside target is rejected after realpath verification.
            trusted_like = base / "trusted-bin"
            trusted_like.mkdir(mode=0o755)
            outside = base / "outside"
            outside.mkdir()
            target = outside / "pacman"
            target.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            target.chmod(0o777)
            link = trusted_like / "pacman"
            os.symlink(target, link)
            with patch.object(app, "BINARY_CANDIDATES",
                              {"pacman": (str(link),)}), \
                    patch.object(app, "TRUSTED_BIN_DIRS", (str(trusted_like),)):
                self.assertIsNone(app._binary_path("pacman"))
            # A candidate outside the fixed trusted roots is ignored too.
            with patch.object(app, "BINARY_CANDIDATES",
                              {"pacman": (str(target),)}):
                self.assertIsNone(app._binary_path("pacman"))

    def test_pacman_qu_parses_filters_and_uses_fixed_argv(self):
        runner = FakeRunner([
            proc(0, "linux 6.8.1-1 -> 6.8.2-1\n"
                    "lib32-foo 1:2.0-1 -> 1:2.1-1 [ignored]\n"),
        ])
        mapping = {"pacman": "/usr/bin/pacman"}
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)) as detect:
            result = app.list_updates(
                req(ignored=["linux"]), JAY_ENV,
                runner=runner, fetcher=FakeFetcher())
        detect.assert_called_with("xbps-install")
        self.assertEqual(result, {
            "ok": True, "reason": "", "partial": False,
            "sources": [{"id": "pacman", "strategy": "local",
                         "ok": True, "reason": "", "count": 1}],
            "items": [{"name": "lib32-foo", "version": "1:2.0-1",
                       "next": "1:2.1-1", "source": "pacman"}],
            "total": 1,
        })
        self.assertEqual(len(runner.calls), 1)
        cmd, timeout, env = runner.calls[0]
        self.assertEqual(cmd, ["/usr/bin/pacman", "--color", "never", "-Qu"])
        self.assertEqual(timeout, app.PACKAGE_TIMEOUT)
        self.assertLessEqual(timeout, 10.0)
        self.assertEqual(env, app.CHILD_ENV)
        for forbidden in ("update", "upgrade", "install", "remove", "sudo",
                          "-Sy", "-Syu", "sh", "bash", "download", "refresh"):
            self.assertNotIn(forbidden, cmd)
        for inherited in ("JAY_SHELL_SESSION", "ANANTA_SESSION_PID",
                          "WAYLAND_DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE"):
            self.assertNotIn(inherited, env)

    def test_ignored_names_are_exact_never_globs(self):
        runner = FakeRunner([proc(0, "foo 1 -> 2\nfoobar 1 -> 2\n")])
        mapping = {"pacman": "/usr/bin/pacman"}
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            result = app.list_updates(req(ignored=["foo"]), JAY_ENV,
                                      runner=runner, fetcher=FakeFetcher())
        self.assertEqual([item["name"] for item in result["items"]],
                         ["foobar"])
        self.assertEqual(result["sources"][0]["count"], 1)
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            rejected = app.list_updates(req(ignored=["foo*"]), JAY_ENV,
                                        runner=runner, fetcher=FakeFetcher())
        self.assertEqual(rejected, app._failure("usage"))

    def test_pacman_failures_are_short_coded_and_never_leaked(self):
        cases = [
            (proc(1, "secret-error"), "unavailable"),
            (proc(0, "garbage secret-line\n"), "protocol"),
            (proc(0, b"\xff\xfe"), "protocol"),
            (subprocess.TimeoutExpired("pacman", 3.0), "timeout"),
            (FileNotFoundError("secret-path"), "unavailable"),
            (OSError("secret-path"), "unavailable"),
            (subprocess.SubprocessError("secret-sub"), "unavailable"),
            (RuntimeError("secret-runtime"), "error"),
            (app.OutputLimitError(), "protocol"),
        ]
        for outcome, reason in cases:
            with self.subTest(reason=reason, outcome=type(outcome).__name__):
                runner = FakeRunner([outcome])
                mapping = {"pacman": "/usr/bin/pacman"}
                with patch.object(app.session_identity, "identify",
                                  return_value=JAY_REPORT), \
                        patch.object(app, "_binary_path",
                                     side_effect=bins(mapping)):
                    result = app.list_updates(req(), JAY_ENV, runner=runner,
                                              fetcher=FakeFetcher())
                self.assertIs(result["ok"], True)
                self.assertEqual(result["reason"], "")
                self.assertIs(result["partial"], True)
                self.assertEqual(result["items"], [])
                self.assertEqual(result["total"], 0)
                self.assertEqual(result["sources"], [{
                    "id": "pacman", "strategy": "local",
                    "ok": False, "reason": reason, "count": 0}])
                encoded = json.dumps(result)
                for secret in ("secret", "garbage"):
                    self.assertNotIn(secret, encoded)
                self.assertEqual(len(runner.calls), 1)
        runner = FakeRunner([proc(0, "x" * 17)])
        mapping = {"pacman": "/usr/bin/pacman"}
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)), \
                patch.object(app, "MAX_OUTPUT_BYTES", 16):
            result = app.list_updates(req(), JAY_ENV, runner=runner,
                                      fetcher=FakeFetcher())
        self.assertEqual(result["sources"][0]["reason"], "protocol")

    def test_empty_pacman_output_is_clean_success(self):
        mapping = {"pacman": "/usr/bin/pacman"}
        for outcome in (proc(0, ""), proc(1, ""), proc(1, " \n\t\n")):
            with self.subTest(returncode=outcome.returncode,
                              stdout=outcome.stdout):
                runner = FakeRunner([outcome])
                with patch.object(app.session_identity, "identify",
                                  return_value=JAY_REPORT), \
                        patch.object(app, "_binary_path",
                                     side_effect=bins(mapping)):
                    result = app.list_updates(req(), JAY_ENV, runner=runner,
                                              fetcher=FakeFetcher())
                self.assertEqual(result, {
                    "ok": True, "reason": "", "partial": False,
                    "sources": [{"id": "pacman", "strategy": "local",
                                 "ok": True, "reason": "", "count": 0}],
                    "items": [], "total": 0})
        for outcome in (proc(1, "linux 1 -> 2\n"), proc(2, ""),
                        proc(2, "secret")):
            with self.subTest(returncode=outcome.returncode,
                              stdout=outcome.stdout):
                runner = FakeRunner([outcome])
                with patch.object(app.session_identity, "identify",
                                  return_value=JAY_REPORT), \
                        patch.object(app, "_binary_path",
                                     side_effect=bins(mapping)):
                    result = app.list_updates(req(), JAY_ENV, runner=runner,
                                              fetcher=FakeFetcher())
                self.assertEqual(result["sources"], [{
                    "id": "pacman", "strategy": "local", "ok": False,
                    "reason": "unavailable", "count": 0}])
                self.assertIs(result["partial"], True)
                self.assertEqual(result["items"], [])

    def test_apt_list_uses_read_only_options_and_parses(self):
        runner = FakeRunner([proc(0, (
            "Listing...\n"
            "libc6/bookworm-updates 2.36-9+deb12u4 amd64 "
            "[upgradable from: 2.36-9+deb12u3]\n"
            "tzdata/bookworm-updates 2024a-0+deb12u1 all "
            "[upgradable from: 1.0]\n"
            "noversion/bookworm 1.0 amd64\n"
        ))])
        mapping = {"apt": "/usr/bin/apt"}
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            result = app.list_updates(req(ignored=["tzdata"]), JAY_ENV,
                                      runner=runner, fetcher=FakeFetcher())
        self.assertEqual(result["items"], [
            {"name": "libc6", "version": "2.36-9+deb12u3",
             "next": "2.36-9+deb12u4", "source": "apt"},
            {"name": "noversion", "version": "",
             "next": "1.0", "source": "apt"},
        ])
        self.assertEqual(result["sources"], [{
            "id": "apt", "strategy": "local",
            "ok": True, "reason": "", "count": 2}])
        cmd, timeout, env = runner.calls[0]
        self.assertEqual(cmd, [
            "/usr/bin/apt",
            "-o", "Debug::NoLocking=true",
            "-o", "Dir::Cache=/nonexistent",
            "-o", "Dir::Cache::archives=/nonexistent",
            "list", "--upgradable",
        ])
        self.assertEqual(timeout, app.PACKAGE_TIMEOUT)
        self.assertEqual(env, app.CHILD_ENV)
        for forbidden in ("update", "upgrade", "install", "remove", "sudo",
                          "apt-get", "clean", "autoclean", "sh"):
            self.assertNotIn(forbidden, cmd)
        for path_arg in ("Dir::Cache=/nonexistent",
                         "Dir::Cache::archives=/nonexistent"):
            self.assertIn(path_arg, cmd)
        for outcome, reason in [
            (proc(0, "bad apt line\n"), "protocol"),
            (proc(1, ""), "unavailable"),
            (subprocess.TimeoutExpired("apt", 3.0), "timeout"),
        ]:
            with self.subTest(reason=reason):
                bad_runner = FakeRunner([outcome])
                with patch.object(app.session_identity, "identify",
                                  return_value=JAY_REPORT), \
                        patch.object(app, "_binary_path",
                                     side_effect=bins(mapping)):
                    bad = app.list_updates(req(), JAY_ENV, runner=bad_runner,
                                           fetcher=FakeFetcher())
                self.assertEqual(bad["sources"][0]["reason"], reason)
                self.assertIs(bad["partial"], True)

    def test_dnf_cacheonly_parses_rc_100_and_0(self):
        runner = FakeRunner([proc(100, (
            "Repositories loaded.\n"
            "Upgrades (2):\n"
            "Last metadata expiration check: 0:10:00 ago.\n"
            "curl.x86_64 8.5.0-1.fc40 updates\n"
            "kernel.x86_64 6.8.5-300.fc40 updates\n"
            "Obsoleting Packages\n"
            "old.x86_64 1.0 repo\n"
        ))])
        mapping = {"dnf": "/usr/bin/dnf"}
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            result = app.list_updates(req(), JAY_ENV, runner=runner,
                                      fetcher=FakeFetcher())
        self.assertEqual(result["items"], [
            {"name": "curl", "version": "", "next": "8.5.0-1.fc40",
             "source": "dnf"},
            {"name": "kernel", "version": "", "next": "6.8.5-300.fc40",
             "source": "dnf"},
        ])
        self.assertEqual(result["sources"][0]["count"], 2)
        cmd, timeout, env = runner.calls[0]
        self.assertEqual(cmd, [
            "/usr/bin/dnf", "--cacheonly", "--quiet",
            "--color=never", "check-update",
        ])
        self.assertEqual(timeout, app.PACKAGE_TIMEOUT)
        self.assertEqual(env, app.CHILD_ENV)
        for forbidden in ("update", "upgrade", "install", "remove", "sudo",
                          "makecache", "refresh", "--refresh", "sh"):
            self.assertNotIn(forbidden, cmd)
        cases = [
            (proc(0, ""), None, True, 0),
            (proc(1, "error output\n"), "unavailable", False, 0),
            (proc(0, "bad line\n"), "protocol", False, 0),
            (subprocess.TimeoutExpired("dnf", 3.0), "timeout", False, 0),
        ]
        for outcome, reason, ok, count in cases:
            with self.subTest(reason=reason, outcome=type(outcome).__name__):
                bad_runner = FakeRunner([outcome])
                with patch.object(app.session_identity, "identify",
                                  return_value=JAY_REPORT), \
                        patch.object(app, "_binary_path",
                                     side_effect=bins(mapping)):
                    bad = app.list_updates(req(), JAY_ENV, runner=bad_runner,
                                           fetcher=FakeFetcher())
                source = bad["sources"][0]
                self.assertIs(source["ok"], ok)
                self.assertEqual(source["reason"], reason or "")
                self.assertEqual(source["count"], count)

    def test_binary_candidates_cover_trusted_distro_roots_without_path(self):
        roots = ("/usr/bin", "/bin", "/sbin", "/usr/sbin", "/usr/local/bin",
                 "/run/current-system/sw/bin", "/run/current-system/profile/bin")
        for tool in ("pacman", "apt", "dnf", "moss", "zypper", "dnf5",
                     "apk", "xbps-install", "flatpak", "brew"):
            candidates = app.BINARY_CANDIDATES[tool]
            self.assertTrue(all(candidate.startswith("/")
                                for candidate in candidates))
            for root in roots:
                self.assertIn(root + "/" + tool, candidates)
        for candidates in app.BINARY_CANDIDATES.values():
            self.assertTrue(all(candidate.startswith("/")
                                for candidate in candidates))
        target = "/run/current-system/sw/bin/apk"
        with patch.object(app.binaries, "is_trusted",
                          side_effect=lambda path, **_: path == target):
            self.assertEqual(app._binary_path("apk"), target)

    def test_underscore_package_names_parse_across_sources(self):
        runner = FakeRunner([
            proc(0, "wpa_supplicant 2:2.10-9 -> 2:2.11-1\n"),
            proc(0, "java-1_7_0-openjdk/bookworm 17.0.9 amd64 "
                    "[upgradable from: 17.0.8]\n"),
            proc(0, "com.calibre_ebook.calibre  5.0.0-1 => 5.1.0-1 "
                    "- E-book manager\n"),
        ])
        mapping = {
            "pacman": "/usr/bin/pacman",
            "apt": "/usr/bin/apt",
            "moss": "/usr/bin/moss",
        }
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            result = app.list_updates(req(), JAY_ENV, runner=runner,
                                      fetcher=FakeFetcher())
        self.assertEqual(result["items"], [
            {"name": "wpa_supplicant", "version": "2:2.10-9",
             "next": "2:2.11-1", "source": "pacman"},
            {"name": "java-1_7_0-openjdk", "version": "17.0.8",
             "next": "17.0.9", "source": "apt"},
            {"name": "com.calibre_ebook.calibre", "version": "5.0.0-1",
             "next": "5.1.0-1", "source": "moss"},
        ])
        self.assertEqual([source["count"] for source in result["sources"]],
                         [1, 1, 1])

    def test_moss_pkg_list_sync_parses_rows_and_empty_is_clean(self):
        runner = FakeRunner([
            proc(0, (
                "\x1b[1mbash\x1b[0m   "
                "\x1b[35m5.2.26\x1b[0m-\x1b[2m1\x1b[0m => "
                "\x1b[32m5.2.26\x1b[0m-\x1b[2m2\x1b[0m - "
                "GNU Bourne Again SHell\n"
                "curl  8.8.0-1 => 8.9.0-1 - Command line tool\n"
                "com.calibre_ebook.calibre 7.0.0-1 => 7.1.0-1 - "
                "E-book manager\n"
                "wpa_supplicant  2:2.10-9 - Wi-Fi supplicant\n"
            )),
            proc(0, ""),
        ])
        mapping = {"moss": "/usr/bin/moss"}
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            result = app.list_updates(req(ignored=["bash"]), JAY_ENV,
                                      runner=runner, fetcher=FakeFetcher())
        self.assertEqual(result["items"], [
            {"name": "com.calibre_ebook.calibre", "version": "7.0.0-1",
             "next": "7.1.0-1", "source": "moss"},
            {"name": "curl", "version": "8.8.0-1", "next": "8.9.0-1",
             "source": "moss"},
            {"name": "wpa_supplicant", "version": "2:2.10-9", "next": "",
             "source": "moss"},
        ])
        self.assertEqual(result["sources"], [{
            "id": "moss", "strategy": "local", "ok": True,
            "reason": "", "count": 3}])
        cmd, timeout, env = runner.calls[0]
        self.assertEqual(cmd, ["/usr/bin/moss", "pkg", "list", "--sync"])
        self.assertEqual(timeout, app.PACKAGE_TIMEOUT)
        self.assertEqual(env, app.CHILD_ENV)
        for forbidden in ("update", "upgrade", "install", "remove",
                          "sudo", "sh", "bash"):
            self.assertNotIn(forbidden, cmd)
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            clean = app.list_updates(req(), JAY_ENV, runner=runner,
                                     fetcher=FakeFetcher())
        self.assertIs(clean["ok"], True)
        self.assertEqual(clean["sources"], [{
            "id": "moss", "strategy": "local", "ok": True,
            "reason": "", "count": 0}])
        for outcome, reason in [
            (proc(0, "garbage secret-line\n"), "protocol"),
            (proc(1, "secret"), "unavailable"),
            (proc(1, ""), "unavailable"),
            (subprocess.TimeoutExpired("moss", 3.0), "timeout"),
        ]:
            with self.subTest(reason=reason):
                bad_runner = FakeRunner([outcome])
                with patch.object(app.session_identity, "identify",
                                  return_value=JAY_REPORT), \
                        patch.object(app, "_binary_path",
                                     side_effect=bins(mapping)):
                    bad = app.list_updates(req(), JAY_ENV,
                                           runner=bad_runner,
                                           fetcher=FakeFetcher())
                self.assertEqual(bad["sources"][0]["reason"], reason)
                self.assertNotIn("secret", json.dumps(bad))

    def test_zypper_no_refresh_list_updates_parses_table_rows(self):
        runner = FakeRunner([
            proc(0, (
                "Loading repository data...\n"
                "Reading installed packages...\n"
                "Warning: Ignoring 'priority' in repo config.\n"
                "Retrieving repository 'repo-oss' metadata...\n"
                "\n"
                "S | Repository | Name | Current Version | "
                "Available Version | Arch\n"
                "--+------------+------+-----------------+"
                "-------------------+-----\n"
                "v | repo-oss | curl | 8.5.0-1.1 | 8.6.0-1.1 | x86_64\n"
                "v | Main Repository | kernel-default | 6.8.0-1.1 | "
                "6.8.1-1.1 | x86_64\n"
                "v | repo-oss | ignored | 1.0 | 2.0 | noarch\n"
            )),
            proc(0, "Loading repository data...\n"
                    "Reading installed packages...\n"
                    "No updates found.\n"),
        ])
        mapping = {"zypper": "/usr/bin/zypper"}
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            result = app.list_updates(req(ignored=["ignored"]), JAY_ENV,
                                      runner=runner, fetcher=FakeFetcher())
        self.assertEqual(result["items"], [
            {"name": "curl", "version": "8.5.0-1.1",
             "next": "8.6.0-1.1", "source": "zypper"},
            {"name": "kernel-default", "version": "6.8.0-1.1",
             "next": "6.8.1-1.1", "source": "zypper"},
        ])
        self.assertEqual(result["sources"], [{
            "id": "zypper", "strategy": "local", "ok": True,
            "reason": "", "count": 2}])
        cmd, timeout, env = runner.calls[0]
        self.assertEqual(cmd, [
            "/usr/bin/zypper", "--non-interactive", "--no-refresh",
            "list-updates",
        ])
        self.assertEqual(timeout, app.PACKAGE_TIMEOUT)
        self.assertEqual(env, app.CHILD_ENV)
        for forbidden in ("update", "refresh", "install", "remove",
                          "sudo", "sh", "bash"):
            self.assertNotIn(forbidden, cmd)
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            clean = app.list_updates(req(), JAY_ENV, runner=runner,
                                     fetcher=FakeFetcher())
        self.assertIs(clean["ok"], True)
        self.assertEqual(clean["sources"][0]["count"], 0)
        for outcome, reason in [
            (proc(0, "v | repo | pkg | 1 | 2\n"), "protocol"),
            (proc(0, "x | repo | pkg | 1 | 2 | arch\n"), "protocol"),
            (proc(0, "not a table\n"), "protocol"),
            (proc(1, ""), "unavailable"),
            (subprocess.TimeoutExpired("zypper", 3.0), "timeout"),
        ]:
            with self.subTest(reason=reason):
                bad_runner = FakeRunner([outcome])
                with patch.object(app.session_identity, "identify",
                                  return_value=JAY_REPORT), \
                        patch.object(app, "_binary_path",
                                     side_effect=bins(mapping)):
                    bad = app.list_updates(req(), JAY_ENV,
                                           runner=bad_runner,
                                           fetcher=FakeFetcher())
                self.assertEqual(bad["sources"][0]["reason"], reason)
                self.assertEqual(bad["sources"][0]["count"], 0)

    def test_dnf5_fallback_runs_when_dnf_absent_or_usr_bin_dnf5_present(self):
        output = ("Repositories loaded.\n"
                  "Upgrades (1):\n"
                  "curl.x86_64 8.5.0-1.fc41 updates\n")
        # dnf absent: dnf5 is the fallback even from another trusted root.
        mapping = {"dnf5": "/usr/local/bin/dnf5"}
        runner = FakeRunner([proc(100, output)])
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            result = app.list_updates(req(), JAY_ENV, runner=runner,
                                      fetcher=FakeFetcher())
        self.assertEqual(result["items"], [{
            "name": "curl", "version": "", "next": "8.5.0-1.fc41",
            "source": "dnf5"}])
        self.assertEqual(result["sources"], [{
            "id": "dnf5", "strategy": "local", "ok": True,
            "reason": "", "count": 1}])
        cmd, timeout, env = runner.calls[0]
        self.assertEqual(cmd, [
            "/usr/local/bin/dnf5", "check-update", "--cacheonly",
            "--quiet", "--color=never",
        ])
        self.assertEqual(timeout, app.PACKAGE_TIMEOUT)
        self.assertEqual(env, app.CHILD_ENV)
        for forbidden in ("update", "upgrade", "install", "remove",
                          "sudo", "makecache", "refresh", "--refresh", "sh"):
            self.assertNotIn(forbidden, cmd)

        # dnf present and /usr/bin/dnf5 absent: dnf5 is not attempted.
        mapping = {"dnf": "/usr/bin/dnf",
                   "dnf5": "/run/current-system/sw/bin/dnf5"}
        runner = FakeRunner([proc(0, "Repositories loaded.\n")])
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            only_dnf = app.list_updates(req(), JAY_ENV, runner=runner,
                                        fetcher=FakeFetcher())
        self.assertEqual([source["id"] for source in only_dnf["sources"]],
                         ["dnf"])
        self.assertEqual(len(runner.calls), 1)

        # Fedora 41+: /usr/bin/dnf5 present, so both readable cache sources run.
        mapping = {"dnf": "/usr/bin/dnf", "dnf5": "/usr/bin/dnf5"}
        runner = FakeRunner([proc(0, ""), proc(100, output)])
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            both = app.list_updates(req(), JAY_ENV, runner=runner,
                                    fetcher=FakeFetcher())
        self.assertEqual([source["id"] for source in both["sources"]],
                         ["dnf", "dnf5"])
        self.assertEqual(both["items"][0]["source"], "dnf5")

    def test_apk_version_less_than_skips_header_and_splits_versions(self):
        runner = FakeRunner([
            proc(0, (
                "Installed:                                Available:\n"
                "musl-1.2.5-r0 < 1.2.5-r1\n"
                "ca-certificates-20240226-r0 < 20240227-r0\n"
            )),
            proc(0, "Installed:                                "
                    "Available:\n"),
        ])
        mapping = {"apk": "/usr/bin/apk"}
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            result = app.list_updates(req(), JAY_ENV, runner=runner,
                                      fetcher=FakeFetcher())
        self.assertEqual(result["items"], [
            {"name": "ca-certificates", "version": "20240226-r0",
             "next": "20240227-r0", "source": "apk"},
            {"name": "musl", "version": "1.2.5-r0",
             "next": "1.2.5-r1", "source": "apk"},
        ])
        self.assertEqual(result["sources"], [{
            "id": "apk", "strategy": "local", "ok": True,
            "reason": "", "count": 2}])
        cmd, timeout, env = runner.calls[0]
        self.assertEqual(cmd, ["/usr/bin/apk", "version", "-l", "<"])
        self.assertEqual(timeout, app.PACKAGE_TIMEOUT)
        self.assertEqual(env, app.CHILD_ENV)
        for forbidden in ("update", "upgrade", "install", "remove",
                          "sudo", "sh", "bash"):
            self.assertNotIn(forbidden, cmd)
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            clean = app.list_updates(req(), JAY_ENV, runner=runner,
                                     fetcher=FakeFetcher())
        self.assertIs(clean["ok"], True)
        self.assertEqual(clean["sources"][0]["count"], 0)
        for outcome, reason in [
            (proc(0, "musl-1.2.5-r0 = 1.2.5-r1\n"), "protocol"),
            (proc(0, "bad row\n"), "protocol"),
            (proc(1, ""), "unavailable"),
            (subprocess.TimeoutExpired("apk", 3.0), "timeout"),
        ]:
            with self.subTest(reason=reason):
                bad_runner = FakeRunner([outcome])
                with patch.object(app.session_identity, "identify",
                                  return_value=JAY_REPORT), \
                        patch.object(app, "_binary_path",
                                     side_effect=bins(mapping)):
                    bad = app.list_updates(req(), JAY_ENV,
                                           runner=bad_runner,
                                           fetcher=FakeFetcher())
                self.assertEqual(bad["sources"][0]["reason"], reason)

    def test_xbps_install_un_parses_updates_without_sync_flag(self):
        runner = FakeRunner([
            proc(0, "foo-1.0_1 update 1.1_1\n"
                    "foo-bar-0.9_2 update 1.0_1\n"),
            proc(0, ""),
        ])
        mapping = {"xbps-install": "/usr/bin/xbps-install"}
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            result = app.list_updates(req(), JAY_ENV, runner=runner,
                                      fetcher=FakeFetcher())
        self.assertEqual(result["items"], [
            {"name": "foo", "version": "1.0_1", "next": "1.1_1",
             "source": "xbps"},
            {"name": "foo-bar", "version": "0.9_2", "next": "1.0_1",
             "source": "xbps"},
        ])
        self.assertEqual(result["sources"], [{
            "id": "xbps", "strategy": "local", "ok": True,
            "reason": "", "count": 2}])
        cmd, timeout, env = runner.calls[0]
        self.assertEqual(cmd, ["/usr/bin/xbps-install", "-un"])
        self.assertEqual(timeout, app.PACKAGE_TIMEOUT)
        self.assertEqual(env, app.CHILD_ENV)
        self.assertNotIn("-S", cmd)
        self.assertNotIn("--sync", cmd)
        for forbidden in ("update", "upgrade", "install", "remove",
                          "sudo", "sh", "bash"):
            self.assertNotIn(forbidden, cmd)
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            clean = app.list_updates(req(), JAY_ENV, runner=runner,
                                     fetcher=FakeFetcher())
        self.assertIs(clean["ok"], True)
        self.assertEqual(clean["sources"][0]["count"], 0)
        for outcome, reason in [
            (proc(0, "foo-1.0_1 1.1_1\n"), "protocol"),
            (proc(0, "garbage\n"), "protocol"),
            (proc(1, ""), "unavailable"),
            (subprocess.TimeoutExpired("xbps-install", 3.0), "timeout"),
        ]:
            with self.subTest(reason=reason):
                bad_runner = FakeRunner([outcome])
                with patch.object(app.session_identity, "identify",
                                  return_value=JAY_REPORT), \
                        patch.object(app, "_binary_path",
                                     side_effect=bins(mapping)):
                    bad = app.list_updates(req(), JAY_ENV,
                                           runner=bad_runner,
                                           fetcher=FakeFetcher())
                self.assertEqual(bad["sources"][0]["reason"], reason)

    def test_no_local_binaries_is_clean_empty_result(self):
        runner = FakeRunner()
        fetcher = FakeFetcher()
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", return_value=None):
            result = app.list_updates(req(online=True), JAY_ENV,
                                      runner=runner, fetcher=fetcher)
        self.assertEqual(result, {
            "ok": True, "reason": "", "partial": False,
            "sources": [], "items": [], "total": 0})
        self.assertEqual(runner.calls, [])
        self.assertEqual(fetcher.calls, [])


class NetworkFlatpakBrew(unittest.TestCase):
    def test_offline_requested_sources_are_unavailable_without_detection(self):
        runner = FakeRunner()
        fetcher = FakeFetcher()
        detected = []

        def detect(tool):
            detected.append(tool)
            return None

        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT) as identify, \
                patch.object(app, "_binary_path", side_effect=detect):
            result = app.list_updates(
                req(flatpak=True, brew=True, aur=True, online=False),
                JAY_ENV, runner=runner, fetcher=fetcher)
        identify.assert_called_once_with(JAY_ENV)
        # Only local backends are detected while offline; network sources are
        # marked offline without probing their binaries or invoking them.
        self.assertEqual(detected, ["pacman", "apt", "dnf", "moss", "zypper",
                                    "dnf5", "apk", "xbps-install"])
        self.assertEqual(result, {
            "ok": True, "reason": "", "partial": True,
            "sources": [
                {"id": "flatpak", "strategy": "network",
                 "ok": False, "reason": "offline", "count": 0},
                {"id": "brew", "strategy": "network",
                 "ok": False, "reason": "offline", "count": 0},
                {"id": "aur", "strategy": "network",
                 "ok": False, "reason": "offline", "count": 0},
            ],
            "items": [], "total": 0,
        })
        self.assertEqual(runner.calls, [])
        self.assertEqual(fetcher.calls, [])

    def test_unrequested_network_sources_are_never_detected_or_run(self):
        seen = []
        runner = FakeRunner()
        fetcher = FakeFetcher()

        def detect(tool):
            seen.append(tool)
            return None

        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=detect):
            result = app.list_updates(req(online=True), JAY_ENV,
                                      runner=runner, fetcher=fetcher)
        self.assertEqual(seen, ["pacman", "apt", "dnf", "moss", "zypper",
                                "dnf5", "apk", "xbps-install"])
        self.assertEqual(result["sources"], [])
        self.assertEqual(runner.calls, [])
        self.assertEqual(fetcher.calls, [])

    def test_flatpak_missing_then_parsed_with_fixed_command(self):
        runner = FakeRunner()
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins({})):
            missing = app.list_updates(
                req(flatpak=True, online=True), JAY_ENV,
                runner=runner, fetcher=FakeFetcher())
        self.assertEqual(missing["sources"], [{
            "id": "flatpak", "strategy": "network",
            "ok": False, "reason": "missing", "count": 0}])
        self.assertIs(missing["partial"], True)
        self.assertEqual(runner.calls, [])

        runner = FakeRunner([
            proc(0, "org.mozilla.firefox\t121.0\n"
                    "org.example.App\t2.0\n"
                    "org.example.NoVersion\n"
                    "org.example.Trailing\t\n"),
        ])
        mapping = {"flatpak": "/usr/bin/flatpak"}
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            result = app.list_updates(
                req(flatpak=True, online=True, ignored=["org.example.App"]),
                JAY_ENV, runner=runner, fetcher=FakeFetcher())
        self.assertEqual(result["items"], [
            {"name": "org.example.NoVersion", "version": "",
             "next": "", "source": "flatpak"},
            {"name": "org.example.Trailing", "version": "",
             "next": "", "source": "flatpak"},
            {"name": "org.mozilla.firefox", "version": "",
             "next": "121.0", "source": "flatpak"},
        ])
        self.assertEqual(result["sources"], [{
            "id": "flatpak", "strategy": "network",
            "ok": True, "reason": "", "count": 3}])
        self.assertIs(result["partial"], False)
        cmd, timeout, env = runner.calls[0]
        self.assertEqual(cmd, [
            "/usr/bin/flatpak", "remote-ls", "--updates",
            "--columns=application,version",
        ])
        self.assertEqual(timeout, app.NETWORK_TIMEOUT)
        self.assertLessEqual(timeout, 10.0)
        self.assertEqual(env, app.CHILD_ENV)
        for forbidden in ("update", "install", "uninstall", "repair",
                          "override", "sudo", "sh", "bash"):
            self.assertNotIn(forbidden, cmd)
        self.assertEqual(env["HOME"], "/nonexistent")

        cases = [
            (proc(0, "bad app!\n"), "protocol"),
            (proc(0, "a\tb\tc\n"), "protocol"),
            (proc(0, "bad app!\t1.0\n"), "protocol"),
            (proc(0, b"\xff"), "protocol"),
            (proc(1, "secret-stderr"), "unavailable"),
            (subprocess.TimeoutExpired("flatpak", 8.0), "timeout"),
            (RuntimeError("secret-flatpak"), "error"),
        ]
        for outcome, reason in cases:
            with self.subTest(reason=reason):
                bad_runner = FakeRunner([outcome])
                with patch.object(app.session_identity, "identify",
                                  return_value=JAY_REPORT), \
                        patch.object(app, "_binary_path",
                                     side_effect=bins(mapping)):
                    bad = app.list_updates(
                        req(flatpak=True, online=True), JAY_ENV,
                        runner=bad_runner, fetcher=FakeFetcher())
                source = bad["sources"][0]
                self.assertIs(source["ok"], False)
                self.assertEqual(source["reason"], reason)
                self.assertEqual(source["count"], 0)
                self.assertIs(bad["partial"], True)
                self.assertNotIn("secret", json.dumps(bad))

    def test_brew_missing_and_json_v2_v1_parsing(self):
        runner = FakeRunner()
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins({})):
            missing = app.list_updates(
                req(brew=True, online=True), JAY_ENV,
                runner=runner, fetcher=FakeFetcher())
        self.assertEqual(missing["sources"], [{
            "id": "brew", "strategy": "network",
            "ok": False, "reason": "missing", "count": 0}])
        self.assertEqual(runner.calls, [])

        v2 = json.dumps({
            "formulae": [
                {"name": "git", "installed_versions": ["2.44.0"],
                 "current_version": "2.45.0"},
                {"name": "same", "installed_versions": ["1.0"],
                 "current_version": "1.0"},
            ],
            "casks": [
                {"token": "firefox", "installed_versions": ["120.0"],
                 "current_version": "121.0"},
            ],
        })
        v1 = json.dumps([
            {"name": "git", "installed_versions": ["2.44.0"],
             "current_version": "2.45.0"},
        ])
        for payload, expected_names in ((v2, ["firefox", "git"]),
                                        (v1, ["git"])):
            with self.subTest(payload=payload[:20]):
                runner = FakeRunner([proc(0, payload)])
                mapping = {"brew": "/usr/bin/brew"}
                with patch.object(app.session_identity, "identify",
                                  return_value=JAY_REPORT), \
                        patch.object(app, "_binary_path",
                                     side_effect=bins(mapping)):
                    result = app.list_updates(
                        req(brew=True, online=True), JAY_ENV,
                        runner=runner, fetcher=FakeFetcher())
                self.assertEqual([item["name"] for item in result["items"]],
                                 expected_names)
                self.assertEqual(result["sources"], [{
                    "id": "brew", "strategy": "network",
                    "ok": True, "reason": "", "count": len(expected_names)}])
                cmd, timeout, env = runner.calls[0]
                self.assertEqual(cmd, ["/usr/bin/brew", "outdated", "--json"])
                self.assertEqual(timeout, app.NETWORK_TIMEOUT)
                self.assertEqual(env, {**app.CHILD_ENV, **app.BREW_ENV})
                self.assertEqual(env["HOMEBREW_NO_AUTO_UPDATE"], "1")
                for forbidden in ("update", "upgrade", "install", "uninstall",
                                  "reinstall", "sudo", "sh", "bash"):
                    self.assertNotIn(forbidden, cmd)

        for payload, reason in [
            ("not json", "protocol"),
            ("{}", "protocol"),
            ('{"formulae": "x", "casks": []}', "protocol"),
            ('{"formulae": [1], "casks": []}', "protocol"),
            ('{"formulae": [{"name": "git", "current_version": "2", '
             '"installed_versions": "1"}], "casks": []}', "protocol"),
            ('{"formulae": [{"name": "bad name", "current_version": "2", '
             '"installed_versions": ["1"]}], "casks": []}', "protocol"),
            ("[] trailing", "protocol"),
        ]:
            with self.subTest(payload=payload[:30]):
                runner = FakeRunner([proc(0, payload)])
                mapping = {"brew": "/usr/bin/brew"}
                with patch.object(app.session_identity, "identify",
                                  return_value=JAY_REPORT), \
                        patch.object(app, "_binary_path",
                                     side_effect=bins(mapping)):
                    bad = app.list_updates(
                        req(brew=True, online=True), JAY_ENV,
                        runner=runner, fetcher=FakeFetcher())
                self.assertEqual(bad["sources"][0]["reason"], reason)
                self.assertEqual(bad["sources"][0]["count"], 0)
        for outcome, reason in [
            (proc(1, "secret"), "unavailable"),
            (subprocess.TimeoutExpired("brew", 8.0), "timeout"),
            (RuntimeError("secret"), "error"),
        ]:
            runner = FakeRunner([outcome])
            mapping = {"brew": "/usr/bin/brew"}
            with patch.object(app.session_identity, "identify",
                              return_value=JAY_REPORT), \
                    patch.object(app, "_binary_path", side_effect=bins(mapping)):
                bad = app.list_updates(
                    req(brew=True, online=True), JAY_ENV,
                    runner=runner, fetcher=FakeFetcher())
            self.assertEqual(bad["sources"][0]["reason"], reason)
            self.assertNotIn("secret", json.dumps(bad))

    def test_one_source_failure_keeps_other_items_with_partial_true(self):
        runner = FakeRunner([
            subprocess.TimeoutExpired("flatpak", 8.0),
            proc(0, json.dumps({"formulae": [
                {"name": "git", "installed_versions": ["1"],
                 "current_version": "2"}], "casks": []})),
        ])
        mapping = {"flatpak": "/usr/bin/flatpak", "brew": "/usr/bin/brew"}
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            result = app.list_updates(
                req(flatpak=True, brew=True, online=True), JAY_ENV,
                runner=runner, fetcher=FakeFetcher())
        self.assertIs(result["ok"], True)
        self.assertEqual(result["reason"], "")
        self.assertIs(result["partial"], True)
        self.assertEqual(result["items"], [{
            "name": "git", "version": "1", "next": "2", "source": "brew"}])
        self.assertEqual([(source["id"], source["ok"], source["reason"],
                           source["count"]) for source in result["sources"]],
                         [("flatpak", False, "timeout", 0),
                          ("brew", True, "", 1)])
        self.assertEqual(result["total"], 1)


class AurSource(unittest.TestCase):
    def test_aur_url_and_parsing_only_use_foreign_package_names(self):
        qm = "foo 1.0\nbar-bin 2.0-1\nignored-aur 3.0\nzeta 4.0\n"
        runner = FakeRunner([proc(0, ""), proc(0, qm)])
        payload = json.dumps({
            "type": "multiinfo", "resultcount": 4,
            "results": [
                {"Name": "foo", "Version": "1.1", "Secret": "leak"},
                {"Name": "bar-bin", "Version": "2.0-1"},
                {"Name": "not-requested", "Version": "9.9",
                 "Description": "never-asked"},
                {"Name": "zeta", "Version": "4.1"},
            ],
        }).encode("utf-8")
        fetcher = FakeFetcher([(200, payload)])
        mapping = {"pacman": "/usr/bin/pacman"}
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            result = app.list_updates(
                req(aur=True, online=True, ignored=["ignored-aur"]),
                JAY_ENV, runner=runner, fetcher=fetcher)
        self.assertEqual(len(runner.calls), 2)
        self.assertEqual(runner.calls[0][0],
                         ["/usr/bin/pacman", "--color", "never", "-Qu"])
        qm_cmd, qm_timeout, qm_env = runner.calls[1]
        self.assertEqual(qm_cmd,
                         ["/usr/bin/pacman", "--color", "never", "-Qm"])
        self.assertEqual(qm_timeout, app.PACKAGE_TIMEOUT)
        self.assertEqual(qm_env, app.CHILD_ENV)
        self.assertEqual(len(fetcher.calls), 1)
        url, timeout = fetcher.calls[0]
        self.assertEqual(timeout, app.AUR_TIMEOUT)
        self.assertLessEqual(timeout, 10.0)
        parsed = urllib.parse.urlsplit(url)
        self.assertEqual(parsed.scheme, "https")
        self.assertEqual(parsed.netloc, "aur.archlinux.org")
        self.assertEqual(parsed.path, "/rpc/v5/info")
        self.assertEqual(urllib.parse.parse_qs(parsed.query)["arg[]"],
                         ["bar-bin", "foo", "zeta"])
        self.assertNotIn("ignored-aur", url)
        self.assertNotIn("user", url.lower())
        # bar-bin has the same version, so only foo and zeta are reported.
        self.assertEqual(result["items"], [
            {"name": "foo", "version": "1.0", "next": "1.1", "source": "aur"},
            {"name": "zeta", "version": "4.0", "next": "4.1", "source": "aur"},
        ])
        self.assertEqual([(source["id"], source["ok"], source["count"])
                          for source in result["sources"]],
                         [("pacman", True, 0), ("aur", True, 2)])
        self.assertIs(result["partial"], False)
        encoded = json.dumps(result)
        for secret in ("leak", "never-asked", "not-requested"):
            self.assertNotIn(secret, encoded)

    def test_aur_foreign_names_accept_underscores(self):
        qm = "wpa_supplicant 2:2.10-9\nfoo_bar 1.0\n"
        runner = FakeRunner([proc(0, ""), proc(0, qm)])
        payload = json.dumps({
            "type": "multiinfo", "resultcount": 2,
            "results": [
                {"Name": "wpa_supplicant", "Version": "2:2.11-1"},
                {"Name": "foo_bar", "Version": "2.0"},
            ],
        }).encode("utf-8")
        fetcher = FakeFetcher([(200, payload)])
        mapping = {"pacman": "/usr/bin/pacman"}
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            result = app.list_updates(req(aur=True, online=True), JAY_ENV,
                                      runner=runner, fetcher=fetcher)
        self.assertEqual(result["items"], [
            {"name": "foo_bar", "version": "1.0", "next": "2.0",
             "source": "aur"},
            {"name": "wpa_supplicant", "version": "2:2.10-9",
             "next": "2:2.11-1", "source": "aur"},
        ])
        parsed = urllib.parse.urlsplit(fetcher.calls[0][0])
        self.assertEqual(urllib.parse.parse_qs(parsed.query)["arg[]"],
                         ["foo_bar", "wpa_supplicant"])

    def test_aur_batches_are_bounded_and_names_are_capped(self):
        names = [f"pkg{i:03d}" for i in range(160)]
        qm = "".join(f"{name} 1.0\n" for name in names)
        runner = FakeRunner([proc(0, ""), proc(0, qm)])
        empty = json.dumps({"type": "multiinfo", "results": []}).encode()
        fetcher = FakeFetcher([(200, empty)] * 3)
        mapping = {"pacman": "/usr/bin/pacman"}
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            result = app.list_updates(req(aur=True, online=True), JAY_ENV,
                                      runner=runner, fetcher=fetcher)
        self.assertTrue(result["ok"])
        self.assertEqual(len(fetcher.calls), 3)
        batch_sizes = []
        sent = []
        for url, _ in fetcher.calls:
            parsed = urllib.parse.urlsplit(url)
            self.assertEqual(parsed.netloc, "aur.archlinux.org")
            values = urllib.parse.parse_qs(parsed.query)["arg[]"]
            batch_sizes.append(len(values))
            sent.extend(values)
        self.assertEqual(batch_sizes, [50, 50, 50])
        self.assertEqual(sent, names[:app.AUR_MAX_NAMES])
        self.assertEqual(len(set(sent)), len(sent))

    def test_aur_offline_missing_pacman_and_foreign_errors(self):
        runner = FakeRunner()
        fetcher = FakeFetcher()
        seen = []

        def detect_missing(tool):
            seen.append(tool)
            return None

        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path",
                             side_effect=detect_missing):
            missing = app.list_updates(
                req(aur=True, online=True), JAY_ENV,
                runner=runner, fetcher=fetcher)
        self.assertEqual(missing["sources"], [{
            "id": "aur", "strategy": "network",
            "ok": False, "reason": "missing", "count": 0}])
        self.assertEqual(seen, ["pacman", "apt", "dnf", "moss", "zypper",
                                "dnf5", "apk", "xbps-install", "pacman"])
        self.assertEqual(runner.calls, [])
        self.assertEqual(fetcher.calls, [])

        mapping = {"pacman": "/usr/bin/pacman"}
        cases = [
            ([proc(0, ""), proc(2, "secret")], "unavailable"),
            ([proc(0, ""), proc(1, "")], None),
            ([proc(0, ""), proc(1, "surprise\n")], "unavailable"),
            ([proc(0, ""), proc(0, "bad line here\n")], "protocol"),
            ([proc(0, ""), proc(0, b"\xff")], "protocol"),
            ([proc(0, ""), subprocess.TimeoutExpired("pacman", 3.0)],
             "timeout"),
            ([proc(0, ""), RuntimeError("secret")], "error"),
        ]
        for outcomes, reason in cases:
            with self.subTest(reason=reason,
                              outcome=type(outcomes[1]).__name__):
                bad_runner = FakeRunner(outcomes)
                with patch.object(app.session_identity, "identify",
                                  return_value=JAY_REPORT), \
                        patch.object(app, "_binary_path",
                                     side_effect=bins(mapping)):
                    result = app.list_updates(
                        req(aur=True, online=True), JAY_ENV,
                        runner=bad_runner, fetcher=FakeFetcher())
                aur = result["sources"][-1]
                if reason is None:
                    self.assertIs(aur["ok"], True)
                    self.assertEqual(aur["reason"], "")
                    self.assertEqual(aur["count"], 0)
                else:
                    self.assertIs(aur["ok"], False)
                    self.assertEqual(aur["reason"], reason)
                    self.assertEqual(aur["count"], 0)
                    self.assertNotIn("secret", json.dumps(result))
                    self.assertNotIn("surprise", json.dumps(result))

        detected = []

        def detect_offline(tool):
            detected.append(tool)
            return None

        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=detect_offline):
            offline = app.list_updates(
                req(aur=True, online=False), JAY_ENV,
                runner=FakeRunner(), fetcher=FakeFetcher())
        # No second pacman probe for AUR while offline.
        self.assertEqual(detected, ["pacman", "apt", "dnf", "moss", "zypper",
                                    "dnf5", "apk", "xbps-install"])
        self.assertEqual(offline["sources"][0]["reason"], "offline")

    def test_aur_fetch_and_protocol_failures_are_fail_closed(self):
        mapping = {"pacman": "/usr/bin/pacman"}
        good = json.dumps({"type": "multiinfo", "results": [
            {"Name": "aurpkg", "Version": "2.0"}]}).encode()
        bad_payloads = [
            b"\xff",
            b"not json",
            b"[]",
            json.dumps({"type": "error"}).encode(),
            json.dumps({"type": "multiinfo", "results": {}}).encode(),
            json.dumps({"type": "multiinfo", "results": [1]}).encode(),
            json.dumps({"type": "multiinfo", "results": [
                {"Name": 1, "Version": "2"}]}).encode(),
        ]
        cases = [
            ((500, good), "unavailable"),
            (("200", good), "protocol"),
            (None, "protocol"),
            ((200, bad_payloads[0]), "protocol"),
            ((200, bad_payloads[1]), "protocol"),
            ((200, bad_payloads[2]), "protocol"),
            ((200, bad_payloads[3]), "protocol"),
            ((200, bad_payloads[4]), "protocol"),
            ((200, bad_payloads[5]), "protocol"),
            ((200, bad_payloads[6]), "protocol"),
            (TimeoutError("secret"), "timeout"),
            (OSError("secret"), "unavailable"),
            (ValueError("secret"), "unavailable"),
            (subprocess.SubprocessError("secret"), "unavailable"),
            (RuntimeError("secret-response"), "error"),
            (app.OutputLimitError(), "protocol"),
        ]
        for outcome, reason in cases:
            with self.subTest(reason=reason,
                              outcome=repr(outcome)[:40]):
                runner = FakeRunner([proc(0, ""), proc(0, "aurpkg 1.0\n")])
                fetcher = FakeFetcher([outcome])
                with patch.object(app.session_identity, "identify",
                                  return_value=JAY_REPORT), \
                        patch.object(app, "_binary_path",
                                     side_effect=bins(mapping)):
                    result = app.list_updates(
                        req(aur=True, online=True), JAY_ENV,
                        runner=runner, fetcher=fetcher)
                aur = result["sources"][-1]
                self.assertEqual(aur["id"], "aur")
                self.assertIs(aur["ok"], False)
                self.assertEqual(aur["reason"], reason)
                self.assertEqual(aur["count"], 0)
                self.assertEqual(result["items"], [])
                self.assertIs(result["partial"], True)
                self.assertNotIn("secret", json.dumps(result))
        # A failed later batch discards the whole source, never half results.
        names = "".join(f"pkg{i:03d} 1.0\n" for i in range(51))
        runner = FakeRunner([proc(0, ""), proc(0, names)])
        first = json.dumps({"type": "multiinfo", "results": [
            {"Name": "pkg000", "Version": "2.0"}]}).encode()
        fetcher = FakeFetcher([(200, first), (500, b"")])
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            result = app.list_updates(req(aur=True, online=True), JAY_ENV,
                                      runner=runner, fetcher=fetcher)
        self.assertEqual(len(fetcher.calls), 2)
        self.assertEqual(result["items"], [])
        self.assertEqual(result["sources"][-1]["reason"], "unavailable")
        self.assertEqual(result["sources"][-1]["count"], 0)
        # Oversized body from an injected fetcher is protocol.
        runner = FakeRunner([proc(0, ""), proc(0, "aurpkg 1.0\n")])
        fetcher = FakeFetcher([(200, b"x" * 65)])
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)), \
                patch.object(app, "MAX_RESPONSE_BYTES", 64):
            result = app.list_updates(req(aur=True, online=True), JAY_ENV,
                                      runner=runner, fetcher=fetcher)
        self.assertEqual(result["sources"][-1]["reason"], "protocol")

    def test_default_fetcher_enforces_fixed_https_endpoint_and_limits(self):
        url = app._aur_url(["foo"])
        with patch.object(app.urllib.request, "build_opener",
                          side_effect=AssertionError("network")) as build:
            for bad in (
                "http://aur.archlinux.org/rpc/v5/info?arg[]=foo",
                "https://example.com/rpc/v5/info?arg[]=foo",
                "https://aur.archlinux.org/rpc/v5/search?arg[]=foo",
                "https://aur.archlinux.org/rpc/v5/info",
            ):
                with self.subTest(bad=bad):
                    with self.assertRaises(ValueError):
                        app._default_fetcher(bad, 1.0)
        build.assert_not_called()

        captured = {}

        class FakeResponse:
            def __init__(self, data=b'{"ok":1}', status=200, final_url=url):
                self.data = data
                self.status = status
                self.final_url = final_url

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def geturl(self):
                return self.final_url

            def read(self, limit):
                return self.data[:limit]

        class FakeOpener:
            def __init__(self, response=None, error=None):
                self.response = response
                self.error = error

            def open(self, request, timeout=None):
                captured["request"] = request
                captured["timeout"] = timeout
                if self.error is not None:
                    raise self.error
                return self.response

        fake_opener = FakeOpener(FakeResponse())
        with patch.object(app.urllib.request, "build_opener",
                          return_value=fake_opener) as build:
            self.assertEqual(app._default_fetcher(url, 2.5),
                             (200, b'{"ok":1}'))
        self.assertEqual(captured["timeout"], 2.5)
        request = captured["request"]
        self.assertEqual(request.get_method(), "GET")
        self.assertEqual(request.full_url, url)
        self.assertEqual(request.get_header("User-agent"), "ananta-updates/1")
        self.assertIsNone(request.get_header("Authorization"))
        self.assertIsNone(request.get_header("Cookie"))
        args = build.call_args.args
        self.assertEqual(len(args), 2)
        self.assertIsInstance(args[0], urllib.request.ProxyHandler)
        self.assertIsInstance(args[1],
                              urllib.request.HTTPRedirectHandler)

        with patch.object(app.urllib.request, "build_opener",
                          return_value=FakeOpener(FakeResponse(status=503))):
            self.assertEqual(app._default_fetcher(url, 1.0), (503, b""))
        with patch.object(app.urllib.request, "build_opener",
                          return_value=FakeOpener(FakeResponse(
                              final_url="https://elsewhere.invalid/"))):
            self.assertEqual(app._default_fetcher(url, 1.0), (0, b""))
        error_body = io.BytesIO()
        http_error = urllib.error.HTTPError(url, 404, "no", {}, error_body)
        with patch.object(app.urllib.request, "build_opener",
                          return_value=FakeOpener(error=http_error)):
            self.assertEqual(app._default_fetcher(url, 1.0), (404, b""))
        error_body.close()
        http_error.close()
        timeout_error = urllib.error.URLError(TimeoutError("slow"))
        with patch.object(app.urllib.request, "build_opener",
                          return_value=FakeOpener(error=timeout_error)):
            with self.assertRaises(TimeoutError):
                app._default_fetcher(url, 1.0)
        net_error = urllib.error.URLError(OSError("down"))
        with patch.object(app.urllib.request, "build_opener",
                          return_value=FakeOpener(error=net_error)):
            with self.assertRaises(OSError):
                app._default_fetcher(url, 1.0)
        with patch.object(app.urllib.request, "build_opener",
                          return_value=FakeOpener(FakeResponse(data=b"12345"))), \
                patch.object(app, "MAX_RESPONSE_BYTES", 4):
            with self.assertRaises(app.OutputLimitError):
                app._default_fetcher(url, 1.0)


class AggregationLimits(unittest.TestCase):
    def test_hard_cap_500_items_and_consistent_counts(self):
        lines = "".join(
            f"pkg{i:04d} 1.0 -> 2.0\n" for i in range(700))
        runner = FakeRunner([proc(0, lines)])
        mapping = {"pacman": "/usr/bin/pacman"}
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            result = app.list_updates(req(), JAY_ENV, runner=runner,
                                      fetcher=FakeFetcher())
        self.assertEqual(app.MAX_ITEMS, 500)
        self.assertEqual(result["total"], 500)
        self.assertEqual(len(result["items"]), 500)
        self.assertEqual(sum(source["count"] for source in result["sources"]),
                         500)
        self.assertEqual(result["sources"][0]["count"], 500)
        self.assertEqual(result["items"][0]["name"], "pkg0000")
        self.assertEqual(result["items"][-1]["name"], "pkg0499")
        self.assertEqual(len({item["name"] for item in result["items"]}), 500)
        for item in result["items"]:
            self.assertEqual(list(item),
                             ["name", "version", "next", "source"])
        for source in result["sources"]:
            self.assertEqual(list(source),
                             ["id", "strategy", "ok", "reason", "count"])

    def test_source_order_duplicate_dedupe_and_partial_aggregation(self):
        runner = FakeRunner([
            proc(0, "pacpkg 1 -> 2\npacpkg 1 -> 2\n"),
            proc(0, "aptpkg/suite 2 amd64 "
                    "[upgradable from: 1]\n"),
            proc(100, "dnfpkg.x86_64 2 repo\n"),
            proc(1, ""),
            proc(0, json.dumps({"formulae": [
                {"name": "brewpkg", "installed_versions": ["1"],
                 "current_version": "2"}], "casks": []})),
            proc(0, "aurpkg 1\n"),
        ])
        fetcher = FakeFetcher([aur_ok("2.0")])
        mapping = {
            "pacman": "/usr/bin/pacman",
            "apt": "/usr/bin/apt",
            "dnf": "/usr/bin/dnf",
            "flatpak": "/usr/bin/flatpak",
            "brew": "/usr/bin/brew",
        }
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            result = app.list_updates(
                req(flatpak=True, brew=True, aur=True, online=True),
                JAY_ENV, runner=runner, fetcher=fetcher)
        self.assertIs(result["ok"], True)
        self.assertEqual(result["reason"], "")
        self.assertIs(result["partial"], True)
        self.assertEqual(result["total"], 5)
        self.assertEqual(len(result["items"]), 5)
        self.assertEqual(
            [(item["source"], item["name"]) for item in result["items"]],
            [("pacman", "pacpkg"), ("apt", "aptpkg"), ("dnf", "dnfpkg"),
             ("brew", "brewpkg"), ("aur", "aurpkg")])
        self.assertEqual(
            [(source["id"], source["strategy"], source["ok"],
              source["reason"], source["count"])
             for source in result["sources"]],
            [("pacman", "local", True, "", 1),
             ("apt", "local", True, "", 1),
             ("dnf", "local", True, "", 1),
             ("flatpak", "network", False, "unavailable", 0),
             ("brew", "network", True, "", 1),
             ("aur", "network", True, "", 1)])
        self.assertEqual(result["total"],
                         sum(source["count"] for source in result["sources"]))
        self.assertEqual(len(runner.calls), 6)
        self.assertEqual(len(fetcher.calls), 1)


class FakePopen:
    def __init__(self, cmd, *, data=b"", rc=0, hold_open=False,
                 capture=None, **kwargs):
        if capture is not None:
            capture.append((list(cmd), kwargs))
        self.stdout = FakeStdout(data, hold_open=hold_open)
        self._rc = rc
        self._hold = hold_open
        self.returncode = None
        self.killed = False

    def poll(self):
        if self._hold and not self.killed:
            return None
        return self._rc if self.returncode is None else self.returncode

    def kill(self):
        self.killed = True
        self.returncode = -9

    def wait(self, timeout=None):
        if self._hold and not self.killed:
            raise subprocess.TimeoutExpired("fake", timeout)
        if self.returncode is None:
            self.returncode = self._rc
        return self.returncode


class FakeStdout:
    def __init__(self, data=b"", *, hold_open=False):
        read_fd, write_fd = os.pipe()
        if data:
            os.write(write_fd, data)
        if hold_open:
            self._write_fd = write_fd
        else:
            os.close(write_fd)
            self._write_fd = None
        self._file = os.fdopen(read_fd, "rb", buffering=0)

    def fileno(self):
        return self._file.fileno()

    def close(self):
        try:
            self._file.close()
        except OSError:
            pass
        if self._write_fd is not None:
            try:
                os.close(self._write_fd)
            except OSError:
                pass
            self._write_fd = None


class DefaultRunnerAndMain(unittest.TestCase):
    def test_default_runner_isolates_env_and_uses_no_shell(self):
        captured = []

        def fake_popen(cmd, **kwargs):
            return FakePopen(cmd, data=b"ok\n", rc=0, capture=captured, **kwargs)

        with patch.object(app.subprocess, "Popen", side_effect=fake_popen):
            result = app._default_runner(
                ["/usr/bin/pacman", "--color", "never", "-Qu"],
                timeout=2.0, env=dict(app.CHILD_ENV))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b"ok\n")
        self.assertEqual(result.stderr, b"")
        self.assertEqual(len(captured), 1)
        cmd, kwargs = captured[0]
        self.assertEqual(cmd, ["/usr/bin/pacman", "--color", "never", "-Qu"])
        self.assertIs(kwargs["shell"], False)
        self.assertIs(kwargs["stdin"], subprocess.DEVNULL)
        self.assertIs(kwargs["stdout"], subprocess.PIPE)
        self.assertIs(kwargs["stderr"], subprocess.DEVNULL)
        self.assertIs(kwargs["close_fds"], True)
        self.assertEqual(kwargs["env"], app.CHILD_ENV)
        self.assertIsNot(kwargs["env"], app.CHILD_ENV)
        for key in ("PATH", "HOME", "LC_ALL", "LANG"):
            self.assertIn(key, kwargs["env"])
        self.assertNotIn("JAY_SHELL_SESSION", kwargs["env"])
        self.assertNotIn("WAYLAND_DISPLAY", kwargs["env"])

    def test_default_runner_times_out_and_limits_output(self):
        captured = []

        def hang_popen(cmd, **kwargs):
            return FakePopen(cmd, hold_open=True, capture=captured, **kwargs)

        with patch.object(app.subprocess, "Popen", side_effect=hang_popen):
            with self.assertRaises(subprocess.TimeoutExpired):
                app._default_runner(["/usr/bin/pacman"], timeout=0.05,
                                    env=dict(app.CHILD_ENV))
        # Overflow is rejected and the child is killed.
        procs = []

        def big_popen(cmd, **kwargs):
            fake = FakePopen(cmd, data=b"012345678", **kwargs)
            procs.append(fake)
            return fake

        with patch.object(app.subprocess, "Popen", side_effect=big_popen), \
                patch.object(app, "MAX_OUTPUT_BYTES", 8):
            with self.assertRaises(app.OutputLimitError):
                app._default_runner(["/usr/bin/pacman"], timeout=2.0,
                                    env=dict(app.CHILD_ENV))
        self.assertTrue(procs[0].killed)

    def test_main_prints_one_json_line_and_exit_codes(self):
        runner = FakeRunner([proc(0, "libc6/suite 2 amd64 "
                                          "[upgradable from: 1]\n")])
        fetcher = FakeFetcher()
        mapping = {"apt": "/usr/bin/apt"}
        stdin = io.StringIO(json.dumps(req()) + "\n")
        out = io.StringIO()
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT) as identify, \
                patch.object(app, "_binary_path", side_effect=bins(mapping)):
            code = app.main([], JAY_ENV, runner=runner, fetcher=fetcher,
                            stdin=stdin, stdout=out)
        self.assertEqual(code, 0)
        identify.assert_called_once_with(JAY_ENV)
        text = out.getvalue()
        self.assertEqual(text.count("\n"), 1)
        self.assertTrue(text.endswith("\n"))
        payload = json.loads(text)
        self.assertEqual(list(payload),
                         ["ok", "reason", "partial",
                          "sources", "items", "total"])
        self.assertEqual(payload["ok"], True)
        self.assertEqual(payload["reason"], "")
        self.assertEqual(payload["partial"], False)
        self.assertEqual(payload["items"], [{
            "name": "libc6", "version": "1", "next": "2", "source": "apt"}])
        self.assertEqual(payload["total"], 1)
        self.assertEqual(len(runner.calls), 1)

        # Binary stdin and binary stdout streams also work.
        runner = FakeRunner([proc(0, "")])
        stdin = io.BytesIO((json.dumps(req()) + "\n").encode("utf-8"))
        out = io.StringIO()
        with patch.object(app.session_identity, "identify",
                          return_value=HYPR_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins({})):
            code = app.main([], HYPR_ENV, runner=runner,
                            fetcher=FakeFetcher(), stdin=stdin, stdout=out)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())["total"], 0)

    def test_main_usage_rejections_never_read_or_run(self):
        out = io.StringIO()
        with patch.object(app.session_identity, "identify",
                          side_effect=AssertionError("identify")) as identify, \
                patch.object(app, "_binary_path",
                             side_effect=AssertionError("detect")) as detect:
            for argv in (["extra"], [1], ["--help"], ["run"]):
                with self.subTest(argv=argv):
                    out = io.StringIO()
                    code = app.main(argv, JAY_ENV, runner=FakeRunner(),
                                    fetcher=FakeFetcher(), stdin=None,
                                    stdout=out)
                    self.assertEqual(code, 1)
                    self.assertEqual(json.loads(out.getvalue()),
                                     app._failure("usage"))
                    self.assertEqual(out.getvalue().count("\n"), 1)
            class NoRead:
                def read(self, _limit):
                    raise AssertionError("stdin read for usage argv")
            code = app.main(["extra"], JAY_ENV, runner=FakeRunner(),
                            fetcher=FakeFetcher(), stdin=NoRead(),
                            stdout=io.StringIO())
            self.assertEqual(code, 1)

            bad_inputs = [
                io.StringIO(""), io.StringIO("\n"),
                io.StringIO("not json\n"),
                io.StringIO(json.dumps(req()) + "\n" + json.dumps(req()) + "\n"),
                io.StringIO(json.dumps(req()) + "\r\n"),
                io.BytesIO(b"\xff\xfe\n"),
                io.BytesIO(b"[]\n"),
                io.StringIO(json.dumps({**req(), "flatpak": 1}) + "\n"),
                io.StringIO(json.dumps(req(ignored=["x*"])) + "\n"),
            ]
            for stream in bad_inputs:
                with self.subTest(stream=repr(getattr(
                        stream, "getvalue", lambda: b"")())[:40]):
                    out = io.StringIO()
                    code = app.main([], JAY_ENV, runner=FakeRunner(),
                                    fetcher=FakeFetcher(), stdin=stream,
                                    stdout=out)
                    self.assertEqual(code, 1)
                    self.assertEqual(json.loads(out.getvalue()),
                                     app._failure("usage"))
                    self.assertEqual(out.getvalue().count("\n"), 1)
            out = io.StringIO()
            oversized = io.StringIO(" " * 100 + json.dumps(req()) + "\n")
            with patch.object(app, "MAX_INPUT_BYTES", 64):
                code = app.main([], JAY_ENV, runner=FakeRunner(),
                                fetcher=FakeFetcher(), stdin=oversized,
                                stdout=out)
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(out.getvalue())["reason"], "usage")
        identify.assert_not_called()
        detect.assert_not_called()

    def test_main_blocked_unverified_error_and_broken_pipe(self):
        valid = json.dumps(req(flatpak=True, online=True)) + "\n"
        for env in (dict(JAY_ENV, MAFU_NESTED="1"),
                    dict(JAY_ENV, MAFU_NESTED=""),
                    dict(JAY_ENV, WAYLAND_SOCKET=""),
                    dict(JAY_ENV, ANANTA_SESSION_ROLE="lab"),
                    {}):
            with self.subTest(env=env):
                out = io.StringIO()
                with patch.object(app.session_identity, "identify",
                                  side_effect=AssertionError("identify")) as identify, \
                        patch.object(app, "_binary_path",
                                     side_effect=AssertionError("detect")) as detect:
                    code = app.main([], env, runner=FakeRunner(),
                                    fetcher=FakeFetcher(),
                                    stdin=io.StringIO(valid), stdout=out)
                self.assertEqual(code, 1)
                self.assertEqual(json.loads(out.getvalue()),
                                 app._failure("blocked"))
                self.assertEqual(out.getvalue().count("\n"), 1)
                identify.assert_not_called()
                detect.assert_not_called()

        out = io.StringIO()
        with patch.object(app.session_identity, "identify",
                          return_value=dict(JAY_REPORT, identityValid=False)), \
                patch.object(app, "_binary_path",
                             side_effect=AssertionError("detect")) as detect:
            code = app.main([], JAY_ENV, runner=FakeRunner(),
                            fetcher=FakeFetcher(),
                            stdin=io.StringIO(valid), stdout=out)
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out.getvalue()),
                         app._failure("unverified"))
        detect.assert_not_called()

        out = io.StringIO()
        with patch.object(app, "list_updates",
                          side_effect=RuntimeError("secret-boom")):
            code = app.main([], JAY_ENV, runner=FakeRunner(),
                            fetcher=FakeFetcher(),
                            stdin=io.StringIO(json.dumps(req()) + "\n"),
                            stdout=out)
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out.getvalue()), app._failure("error"))
        self.assertNotIn("secret-boom", out.getvalue())

        class BrokenOut:
            def write(self, _text):
                raise BrokenPipeError()
            def flush(self):
                raise BrokenPipeError()

        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT), \
                patch.object(app, "_binary_path", side_effect=bins({})):
            code = app.main([], JAY_ENV, runner=FakeRunner(),
                            fetcher=FakeFetcher(),
                            stdin=io.StringIO(json.dumps(req()) + "\n"),
                            stdout=BrokenOut())
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
