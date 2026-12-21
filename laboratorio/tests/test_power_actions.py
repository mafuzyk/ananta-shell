"""Power backend contract: synthetic replies only, never real IPC or commands."""
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import power_actions as app
from synthetic_binaries import synthetic_binaries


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
HYPR_REPORT = {
    "version": 1, "identityValid": True, "backend": "hyprland",
    "role": "attached", "reason": "",
}
EMPTY_AVAILABLE = {action: "na" for action in app.ACTIONS}


def proc(returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess([], returncode, stdout=stdout, stderr=stderr)


def reply(status):
    return proc(0, json.dumps({"type": "s", "data": [status]}) + "\n")


def void_ok():
    return proc(0, '{"type":"","data":[]}\n')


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


class ContractAndUsage(unittest.TestCase):
    def test_result_shape_and_fixed_vocabulary(self):
        results = [
            app._failure("usage"),
            app._success(EMPTY_AVAILABLE),
            app._result(available={"suspend": "bogus", "reboot": "yes",
                                   "poweroff": ["yes"], "hibernate": None}),
            app._failure("blocked", {"suspend": "yes", "reboot": "challenge"}),
        ]
        for result in results:
            with self.subTest(result=result):
                self.assertEqual(list(result), ["ok", "reason", "available"])
                self.assertEqual(list(result["available"]), list(app.ACTIONS))
                self.assertIs(type(result["ok"]), bool)
                self.assertIs(type(result["reason"]), str)
                self.assertTrue(set(result["available"].values())
                                <= {"yes", "no", "challenge", "na"})
        self.assertEqual(results[2]["available"], {
            "suspend": "na", "hibernate": "na", "reboot": "yes", "poweroff": "na"})
        self.assertEqual(results[3]["available"], {
            "suspend": "yes", "hibernate": "na", "reboot": "challenge", "poweroff": "na"})

    def test_usage_and_confirmation_are_rejected_before_probe_or_service(self):
        runner = FakeRunner()
        with patch.object(app.session_identity, "identify",
                          side_effect=AssertionError("identify")) as identify:
            usage = [
                [], ["capabilities", "extra"], ["run"],
                ["run", "halt", "--confirmed"], ["run", "suspend", "--force"],
                ["run", "suspend", "--confirmed", "extra"],
                ["run", "--confirmed", "suspend"], ["capabilities", 1],
                "capabilities", None,
            ]
            for argv in usage:
                with self.subTest(argv=argv):
                    result = app.execute(argv, env=HYPR_ENV, runner=runner)
                    self.assertEqual(result, app._failure("usage"))
            for action in app.ACTIONS:
                with self.subTest(action=action):
                    self.assertEqual(
                        app.execute(["run", action], env=HYPR_ENV, runner=runner),
                        app._failure("confirmation-required"))
                    self.assertEqual(
                        app.run(action, HYPR_ENV, runner=runner),
                        app._failure("confirmation-required"))
            for false_value in (False, 0, 1, "true", "yes", None, [True]):
                with self.subTest(confirmed=false_value):
                    self.assertEqual(
                        app.run("suspend", HYPR_ENV, confirmed=false_value,
                                runner=runner),
                        app._failure("confirmation-required"))
            self.assertEqual(app.run("halt", HYPR_ENV, confirmed=True, runner=runner),
                             app._failure("usage"))
            self.assertEqual(app.run(["suspend"], HYPR_ENV, confirmed=True,
                                     runner=runner), app._failure("usage"))
        identify.assert_not_called()
        self.assertEqual(runner.calls, [])

    def test_preflight_blocks_before_identify_or_service(self):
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
            dict(hypr, JAY_SHELL_SESSION="0"), dict(hypr, JAY_SHELL_SESSION="true"),
        ]
        runner = FakeRunner()
        with patch.object(app.session_identity, "identify",
                          side_effect=AssertionError("identify")) as identify:
            for env in cases:
                with self.subTest(env=env):
                    self.assertEqual(app.capabilities(env, runner=runner),
                                     app._failure("blocked"))
                    for action in app.ACTIONS:
                        self.assertEqual(
                            app.run(action, env, confirmed=True, runner=runner),
                            app._failure("blocked"))
        identify.assert_not_called()
        self.assertEqual(runner.calls, [])
        for value in (None, 42, "env", []):
            self.assertEqual(app._preflight(value), ("blocked", ""))


class IdentityGate(unittest.TestCase):
    def test_allowed_hyprland_context_probes_identity_once_and_queries_only_after(self):
        runner = FakeRunner([reply("yes")] * 4)
        with synthetic_binaries(app.binaries, ("busctl",)), \
                patch.object(app.session_identity, "identify",
                             return_value=HYPR_REPORT) as identify:
            result = app.capabilities(HYPR_ENV, runner=runner)
        identify.assert_called_once_with(HYPR_ENV)
        self.assertTrue(result["ok"])
        self.assertEqual(result["reason"], "")
        self.assertEqual(result["available"],
                         {action: "yes" for action in app.ACTIONS})
        self.assertEqual(len(runner.calls), 4)

    def test_legacy_jay_and_backend_jay_fail_closed_without_service(self):
        legacy = {"JAY_SHELL_SESSION": "1", "ANANTA_SESSION_ROLE": "managed",
                  "ANANTA_SESSION_PID": "4242", "HOME": "/nonexistent",
                  "XDG_RUNTIME_DIR": "/nonexistent", "WAYLAND_DISPLAY": "wayland-9"}
        for env in (JAY_ENV, legacy):
            with self.subTest(env=env):
                runner = FakeRunner()
                self.assertEqual(app.capabilities(env, runner=runner),
                                 app._failure("unverified"))
                for action in app.ACTIONS:
                    self.assertEqual(
                        app.run(action, env, confirmed=True, runner=runner),
                        app._failure("unverified"))
                self.assertEqual(runner.calls, [])

    def test_identify_mismatch_or_error_is_unverified_without_service(self):
        bad_reports = [
            None, {}, [], "ok",
            dict(HYPR_REPORT, identityValid=False),
            dict(HYPR_REPORT, identityValid=1),
            dict(HYPR_REPORT, backend="jay"),
            dict(HYPR_REPORT, role="editor"),
            dict(HYPR_REPORT, role="lab"),
            dict(HYPR_REPORT, role="managed"),
        ]
        for report in bad_reports:
            with self.subTest(report=report):
                runner = FakeRunner()
                with patch.object(app.session_identity, "identify",
                                  return_value=report) as identify:
                    self.assertEqual(app.capabilities(HYPR_ENV, runner=runner),
                                     app._failure("unverified"))
                    self.assertEqual(
                        app.run("suspend", HYPR_ENV, confirmed=True, runner=runner),
                        app._failure("unverified"))
                identify.assert_called_with(HYPR_ENV)
                self.assertEqual(runner.calls, [])
        errors = [OSError("no peer"), RuntimeError("bad"), ValueError("bad"),
                  TypeError("bad"), KeyError("bad")]
        for error in errors:
            with self.subTest(error=type(error).__name__):
                runner = FakeRunner()
                with patch.object(app.session_identity, "identify",
                                  side_effect=error) as identify:
                    self.assertEqual(app.capabilities(HYPR_ENV, runner=runner),
                                     app._failure("unverified"))
                    self.assertEqual(
                        app.run("poweroff", HYPR_ENV, confirmed=True,
                                runner=runner),
                        app._failure("unverified"))
                self.assertEqual(identify.call_count, 2)
                self.assertEqual(runner.calls, [])


class CapabilitiesBackend(unittest.TestCase):
    def setUp(self):
        context = synthetic_binaries(app.binaries, ("busctl",))
        context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)

    def test_maps_four_capabilities_with_fixed_busctl_arguments(self):
        runner = FakeRunner([reply("yes"), reply("no"),
                             reply("challenge"), reply("na")])
        with patch.object(app.session_identity, "identify",
                          return_value=HYPR_REPORT):
            result = app.capabilities(HYPR_ENV, runner=runner)
        self.assertEqual(result, {
            "ok": True, "reason": "",
            "available": {"suspend": "yes", "hibernate": "no",
                          "reboot": "challenge", "poweroff": "na"},
        })
        self.assertEqual(len(runner.calls), 4)
        expected_methods = ["CanSuspend", "CanHibernate", "CanReboot", "CanPowerOff"]
        for (cmd, timeout, env), method in zip(runner.calls, expected_methods):
            with self.subTest(method=method):
                self.assertEqual(cmd[0], "/usr/bin/busctl")
                self.assertEqual(cmd[0], app.BUSCTL)
                self.assertEqual(cmd[1:], [
                    "--system", "--no-pager", "--json=short", "--auto-start=no",
                    "--allow-interactive-authorization=no",
                    "--timeout=" + app.QUERY_BUS_TIMEOUT,
                    "call", "org.freedesktop.login1", "/org/freedesktop/login1",
                    "org.freedesktop.login1.Manager", method,
                ])
                self.assertEqual(timeout, app.QUERY_TIMEOUT)
                self.assertLessEqual(timeout, 2.0)
                self.assertEqual(env, app.CHILD_ENV)
                self.assertNotIn("b", cmd)
                self.assertNotIn("true", cmd)

    def test_inhibited_statuses_map_to_no_without_echoing_raw_values(self):
        for raw in ("inhibited", "inhibitor-blocked",
                    "challenge-inhibitor-blocked"):
            with self.subTest(raw=raw):
                runner = FakeRunner([reply(raw)] + [reply("yes")] * 3)
                with patch.object(app.session_identity, "identify",
                                  return_value=HYPR_REPORT):
                    result = app.capabilities(HYPR_ENV, runner=runner)
                self.assertTrue(result["ok"])
                self.assertEqual(result["reason"], "")
                self.assertEqual(result["available"], {
                    "suspend": "no", "hibernate": "yes",
                    "reboot": "yes", "poweroff": "yes"})
                self.assertNotIn(raw, json.dumps(result))

    def test_terse_and_byte_replies_are_accepted_strictly_once(self):
        for payload, expected in (
            (b's "yes"\n', "yes"), ('s "challenge"\r\n', "challenge"),
            (b'{"type":"s","data":["no"]}', "no"),
            (b'{"type":"s","data":["na"]}\n', "na"),
        ):
            with self.subTest(payload=payload):
                runner = FakeRunner([proc(0, payload)] + [reply("na")] * 3)
                with patch.object(app.session_identity, "identify",
                                  return_value=HYPR_REPORT):
                    result = app.capabilities(HYPR_ENV, runner=runner)
                self.assertTrue(result["ok"])
                self.assertEqual(result["available"]["suspend"], expected)
                self.assertEqual(result["available"]["hibernate"], "na")

    def test_malformed_or_unknown_reply_is_protocol_and_never_echoed(self):
        payloads = [
            None, "", "\n", b"", b"\xff", 123,
            b"not json", b"[]", b'"yes"', b"{}",
            b'{"type":"s"}', b'{"data":["yes"]}',
            b'{"type":"i","data":[1]}',
            b'{"type":"s","data":[]}',
            b'{"type":"s","data":["yes","no"]}',
            b'{"type":"s","data":[["yes"]]}',
            b'{"type":"s","data":["maybe"]}',
            b'{"type":"s","data":["YES"]}',
            b'{"type":"s","data":["yes"]}\n{"type":"s","data":["no"]}',
            b'{"type":"s","data":["yes"]} trailing',
            b's "yes" trailing', b's maybe', b'x "yes"',
            b'{"type":"s","data":["' + b"a" * 5000 + b'"]}',
            "s " + '"' + "a" * 5000 + '"',
            " " * 5000,
        ]
        for payload in payloads:
            with self.subTest(payload=repr(payload)[:60]):
                runner = FakeRunner([proc(0, payload), reply("yes"),
                                     reply("challenge"), reply("no")])
                with patch.object(app.session_identity, "identify",
                                  return_value=HYPR_REPORT):
                    result = app.capabilities(HYPR_ENV, runner=runner)
                self.assertFalse(result["ok"])
                self.assertEqual(result["reason"], "protocol")
                self.assertEqual(result["available"], {
                    "suspend": "na", "hibernate": "yes",
                    "reboot": "challenge", "poweroff": "no"})
                self.assertEqual(len(runner.calls), 4)

    def test_query_errors_are_bounded_and_keep_partial_available(self):
        cases = [
            ([reply("yes"), subprocess.TimeoutExpired("busctl", 1.5),
              reply("challenge"), reply("na")],
             "timeout", {"suspend": "yes", "hibernate": "na",
                         "reboot": "challenge", "poweroff": "na"}),
            ([FileNotFoundError("busctl"), reply("yes"), reply("no"),
              reply("challenge")],
             "unavailable", {"suspend": "na", "hibernate": "yes",
                             "reboot": "no", "poweroff": "challenge"}),
            ([proc(1, '{"type":"s","data":["yes"]}'), reply("yes"),
              reply("no"), reply("na")],
             "unavailable", {"suspend": "na", "hibernate": "yes",
                             "reboot": "no", "poweroff": "na"}),
            ([reply("yes"), RuntimeError("secret-error"), reply("no"),
              reply("yes")],
             "error", {"suspend": "yes", "hibernate": "na",
                       "reboot": "no", "poweroff": "yes"}),
            ([reply("yes"), reply("yes"), reply("bogus"), reply("yes")],
             "protocol", {"suspend": "yes", "hibernate": "yes",
                          "reboot": "na", "poweroff": "yes"}),
        ]
        for outcomes, reason, available in cases:
            with self.subTest(reason=reason, first=outcomes[0]):
                runner = FakeRunner(outcomes)
                with patch.object(app.session_identity, "identify",
                                  return_value=HYPR_REPORT):
                    result = app.capabilities(HYPR_ENV, runner=runner)
                self.assertFalse(result["ok"])
                self.assertEqual(result["reason"], reason)
                self.assertEqual(result["available"], available)
                self.assertEqual(len(runner.calls), 4)
                self.assertNotIn("secret-error", json.dumps(result))

    def test_untrusted_busctl_fails_closed_without_running_raw_path(self):
        runner = FakeRunner()
        with patch.object(app.session_identity, "identify",
                          return_value=HYPR_REPORT), \
                patch.object(app.binaries, "resolve", return_value=None):
            caps = app.capabilities(HYPR_ENV, runner=runner)
            action = app.run("suspend", HYPR_ENV, confirmed=True, runner=runner)
        self.assertEqual(caps, app._failure("unavailable"))
        self.assertEqual(action, app._failure("unavailable"))
        self.assertEqual(runner.calls, [])

    def test_explicit_busctl_override_is_honored(self):
        runner = FakeRunner([reply("yes"), reply("no"),
                             reply("challenge"), reply("na")])
        with patch.object(app.session_identity, "identify",
                          return_value=HYPR_REPORT), \
                patch.object(app, "BUSCTL", "/opt/trusted/busctl"), \
                patch.object(app.binaries, "resolve",
                             side_effect=AssertionError("trusted lookup")):
            result = app.capabilities(HYPR_ENV, runner=runner)
        self.assertTrue(result["ok"], result)
        self.assertEqual([call[0][0] for call in runner.calls],
                         ["/opt/trusted/busctl"] * 4)

    def test_error_reason_priority_is_deterministic(self):
        runner = FakeRunner([proc(1, "failure"), reply("yes"),
                             proc(0, "bad payload"), reply("yes")])
        with patch.object(app.session_identity, "identify",
                          return_value=HYPR_REPORT):
            result = app.capabilities(HYPR_ENV, runner=runner)
        self.assertEqual(result["reason"], "unavailable")
        runner = FakeRunner([subprocess.TimeoutExpired("busctl", 1.5),
                             proc(1, "failure"), proc(0, "bad payload"),
                             reply("yes")])
        with patch.object(app.session_identity, "identify",
                          return_value=HYPR_REPORT):
            result = app.capabilities(HYPR_ENV, runner=runner)
        self.assertEqual(result["reason"], "timeout")


class RunActionBackend(unittest.TestCase):
    def setUp(self):
        context = synthetic_binaries(app.binaries, ("busctl",))
        context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)

    def run_action(self, action, outcomes, env=HYPR_ENV, report=HYPR_REPORT):
        runner = FakeRunner(outcomes)
        with patch.object(app.session_identity, "identify",
                          return_value=report) as identify:
            result = app.run(action, env, confirmed=True, runner=runner)
        identify.assert_called_once_with(env)
        return result, runner

    def test_each_confirmed_action_requeries_and_uses_exact_method_true(self):
        for action in app.ACTIONS:
            with self.subTest(action=action):
                can_method, do_method = app.ACTION_METHODS[action]
                result, runner = self.run_action(
                    action, [reply("yes"), void_ok()])
                self.assertEqual(result["ok"], True)
                self.assertEqual(result["reason"], "")
                expected_available = dict(EMPTY_AVAILABLE)
                expected_available[action] = "yes"
                self.assertEqual(result["available"], expected_available)
                self.assertEqual(len(runner.calls), 2)

                query_cmd, query_timeout, query_env = runner.calls[0]
                self.assertEqual(query_cmd[-1], can_method)
                self.assertEqual(query_cmd[0], "/usr/bin/busctl")
                self.assertIn("--system", query_cmd)
                self.assertIn("--allow-interactive-authorization=no", query_cmd)
                self.assertEqual(query_cmd[query_cmd.index("call"):], [
                    "call", "org.freedesktop.login1",
                    "/org/freedesktop/login1",
                    "org.freedesktop.login1.Manager", can_method])
                self.assertEqual(query_timeout, app.QUERY_TIMEOUT)
                self.assertEqual(query_env, app.CHILD_ENV)

                action_cmd, action_timeout, action_env = runner.calls[1]
                self.assertEqual(action_cmd[0], "/usr/bin/busctl")
                self.assertIn("--system", action_cmd)
                self.assertIn("--allow-interactive-authorization=yes", action_cmd)
                self.assertIn("--auto-start=no", action_cmd)
                self.assertEqual(action_cmd[action_cmd.index("call"):], [
                    "call", "org.freedesktop.login1",
                    "/org/freedesktop/login1",
                    "org.freedesktop.login1.Manager", do_method,
                    "b", "true"])
                self.assertEqual(action_timeout, app.ACTION_TIMEOUT)
                self.assertLessEqual(action_timeout, 10.0)
                self.assertEqual(action_env, app.CHILD_ENV)
                joined = " ".join(action_cmd).lower()
                for forbidden in ("sudo", "/bin/sh", "force", "ignore",
                                  "skip", "withflags", "halt", "hybrid",
                                  "sleep(", "sleepthen", "interactive=false"):
                    self.assertNotIn(forbidden, joined)

    def test_challenge_is_admitted_and_reported_as_challenge(self):
        result, runner = self.run_action(
            "reboot", [reply("challenge"), void_ok()])
        self.assertTrue(result["ok"])
        self.assertEqual(result["reason"], "")
        self.assertEqual(result["available"], {
            "suspend": "na", "hibernate": "na",
            "reboot": "challenge", "poweroff": "na"})
        self.assertEqual(len(runner.calls), 2)
        self.assertEqual(runner.calls[1][0][-3:], ["Reboot", "b", "true"])

    def test_no_na_and_inhibited_statuses_never_trigger_action(self):
        for raw, mapped in (("no", "no"), ("na", "na"),
                            ("inhibited", "no"),
                            ("inhibitor-blocked", "no"),
                            ("challenge-inhibitor-blocked", "no")):
            with self.subTest(raw=raw):
                result, runner = self.run_action("suspend", [reply(raw)])
                self.assertFalse(result["ok"])
                self.assertEqual(result["reason"], "unavailable")
                self.assertEqual(result["available"], {
                    "suspend": mapped, "hibernate": "na",
                    "reboot": "na", "poweroff": "na"})
                self.assertEqual(len(runner.calls), 1)
                self.assertEqual(runner.calls[0][0][-1], "CanSuspend")
                self.assertNotIn("Suspend", runner.calls[0][0])

    def test_specific_capability_failures_never_trigger_action(self):
        cases = [
            (subprocess.TimeoutExpired("busctl", 1.5), "timeout"),
            (FileNotFoundError("busctl"), "unavailable"),
            (PermissionError("busctl"), "unavailable"),
            (proc(1, '{"type":"s","data":["yes"]}', "secret-error"), "unavailable"),
            (proc(0, "malformed"), "protocol"),
            (RuntimeError("secret-error"), "error"),
        ]
        for outcome, reason in cases:
            with self.subTest(reason=reason, outcome=type(outcome).__name__):
                result, runner = self.run_action("hibernate", [outcome])
                self.assertFalse(result["ok"])
                self.assertEqual(result["reason"], reason)
                self.assertEqual(result["available"], EMPTY_AVAILABLE)
                self.assertEqual(len(runner.calls), 1)
                self.assertEqual(runner.calls[0][0][-1], "CanHibernate")
                self.assertNotIn("secret-error", json.dumps(result))
        for action, (can_method, do_method) in app.ACTION_METHODS.items():
            with self.subTest(action=action):
                result, runner = self.run_action(
                    action, [proc(1, '{"type":"s","data":["yes"]}')])
                self.assertEqual(result["reason"], "unavailable")
                self.assertEqual(len(runner.calls), 1)
                self.assertEqual(runner.calls[0][0][-1], can_method)
                self.assertNotIn(do_method, runner.calls[0][0])

    def test_action_failures_are_not_retried_or_leaked(self):
        cases = [
            (proc(1, '{"type":"","data":[]}', "secret-stderr"), "rejected"),
            (proc(2, "secret-stdout", "secret-stderr"), "rejected"),
            (subprocess.TimeoutExpired("busctl", 10.0), "timeout"),
            (FileNotFoundError("busctl"), "unavailable"),
            (OSError("busctl"), "unavailable"),
            (subprocess.SubprocessError("secret-error"), "unavailable"),
            (RuntimeError("secret-error"), "error"),
        ]
        for action in app.ACTIONS:
            can_method, do_method = app.ACTION_METHODS[action]
            for outcome, reason in cases:
                with self.subTest(action=action, reason=reason,
                                  outcome=type(outcome).__name__):
                    result, runner = self.run_action(
                        action, [reply("yes"), outcome])
                    self.assertFalse(result["ok"])
                    self.assertEqual(result["reason"], reason)
                    self.assertEqual(result["available"][action], "yes")
                    self.assertEqual(len(runner.calls), 2)
                    self.assertEqual(runner.calls[0][0][-1], can_method)
                    self.assertEqual(runner.calls[1][0][-3:],
                                     [do_method, "b", "true"])
                    encoded = json.dumps(result)
                    for secret in ("secret-stderr", "secret-stdout",
                                   "secret-error"):
                        self.assertNotIn(secret, encoded)
        # A successful action is never followed by a second action call.
        result, runner = self.run_action("poweroff", [reply("yes"), void_ok()])
        self.assertTrue(result["ok"])
        self.assertEqual(len(runner.calls), 2)


class DefaultRunnerAndMain(unittest.TestCase):
    def setUp(self):
        context = synthetic_binaries(app.binaries, ("busctl",))
        context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)

    def test_default_runner_isolates_subprocess_and_environment(self):
        parent = dict(HYPR_ENV, SECRET_TOKEN="top-secret",
                      DBUS_SYSTEM_BUS_ADDRESS="unix:path=/tmp/foreign-bus",
                      XDG_RUNTIME_DIR="/run/user/9999", LANG="fr_FR",
                      LC_ALL="pt_BR", ANANTA_DESKTOP="1")
        captured = []

        def fake_subprocess_run(cmd, **kwargs):
            captured.append((list(cmd), dict(kwargs)))
            method = cmd[-3] if cmd[-2] == "b" else cmd[-1]
            if method.startswith("Can"):
                return subprocess.CompletedProcess(
                    cmd, 0, '{"type":"s","data":["yes"]}\n', None)
            return subprocess.CompletedProcess(cmd, 0, '{"type":"","data":[]}\n', None)

        with patch.object(app.session_identity, "identify",
                          return_value=HYPR_REPORT), \
                patch.object(app.subprocess, "run",
                             side_effect=fake_subprocess_run) as run:
            caps = app.capabilities(parent)
            action = app.run("suspend", parent, confirmed=True)
        self.assertTrue(caps["ok"])
        self.assertTrue(action["ok"])
        self.assertEqual(run.call_count, 6)
        self.assertEqual(len(captured), 6)
        for cmd, kwargs in captured:
            with self.subTest(cmd=cmd):
                self.assertEqual(cmd[0], "/usr/bin/busctl")
                self.assertIn("--system", cmd)
                self.assertIs(kwargs["shell"], False)
                self.assertIs(kwargs["stdin"], subprocess.DEVNULL)
                self.assertIs(kwargs["stdout"], subprocess.PIPE)
                self.assertIs(kwargs["stderr"], subprocess.DEVNULL)
                self.assertIs(kwargs["check"], False)
                self.assertIs(kwargs["text"], True)
                self.assertIn(kwargs["timeout"],
                              (app.QUERY_TIMEOUT, app.ACTION_TIMEOUT))
                self.assertEqual(kwargs["env"], app.CHILD_ENV)
                for secret in ("SECRET_TOKEN", "DBUS_SYSTEM_BUS_ADDRESS",
                               "XDG_RUNTIME_DIR", "WAYLAND_DISPLAY",
                               "HYPRLAND_INSTANCE_SIGNATURE", "ANANTA_DESKTOP"):
                    self.assertNotIn(secret, kwargs["env"])
                self.assertNotIn("top-secret", repr(kwargs))
        self.assertEqual(captured[0][0][-1], "CanSuspend")
        self.assertEqual(captured[3][0][-1], "CanPowerOff")
        self.assertEqual(captured[4][0][-1], "CanSuspend")
        self.assertEqual(captured[5][0][-3:], ["Suspend", "b", "true"])
        self.assertEqual(captured[4][1]["timeout"], app.QUERY_TIMEOUT)
        self.assertEqual(captured[5][1]["timeout"], app.ACTION_TIMEOUT)

    def test_main_prints_one_json_line_and_exit_codes(self):
        out = io.StringIO()
        runner = FakeRunner([reply("yes"), reply("no"),
                             reply("challenge"), reply("na")])
        with patch.object(app.session_identity, "identify",
                          return_value=HYPR_REPORT):
            code = app.main(["capabilities"], HYPR_ENV, runner=runner,
                            stream=out)
        self.assertEqual(code, 0)
        text = out.getvalue()
        self.assertEqual(text.count("\n"), 1)
        self.assertTrue(text.endswith("\n"))
        payload = json.loads(text)
        self.assertEqual(list(payload), ["ok", "reason", "available"])
        self.assertEqual(payload, {
            "ok": True, "reason": "",
            "available": {"suspend": "yes", "hibernate": "no",
                          "reboot": "challenge", "poweroff": "na"}})
        self.assertEqual(len(runner.calls), 4)

        out = io.StringIO()
        runner = FakeRunner()
        with patch.object(app.session_identity, "identify",
                          side_effect=AssertionError("identify")):
            code = app.main(["run", "suspend"], HYPR_ENV, runner=runner,
                            stream=out)
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out.getvalue()), {
            "ok": False, "reason": "confirmation-required",
            "available": EMPTY_AVAILABLE})
        self.assertEqual(out.getvalue().count("\n"), 1)
        self.assertEqual(runner.calls, [])

        out = io.StringIO()
        code = app.main(["run"], HYPR_ENV, runner=FakeRunner(), stream=out)
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out.getvalue())["reason"], "usage")

        out = io.StringIO()
        runner = FakeRunner([reply("challenge"), void_ok()])
        with patch.object(app.session_identity, "identify",
                          return_value=HYPR_REPORT) as identify:
            code = app.main(["run", "poweroff", "--confirmed"], HYPR_ENV,
                            runner=runner, stream=out)
        self.assertEqual(code, 0)
        identify.assert_called_once_with(HYPR_ENV)
        payload = json.loads(out.getvalue())
        self.assertEqual(payload, {
            "ok": True, "reason": "",
            "available": {"suspend": "na", "hibernate": "na",
                          "reboot": "na", "poweroff": "challenge"}})
        self.assertEqual(len(runner.calls), 2)

    def test_main_recovers_with_json_on_internal_error_and_broken_pipe(self):
        out = io.StringIO()
        with patch.object(app, "execute", side_effect=RuntimeError("secret")):
            code = app.main(["capabilities"], HYPR_ENV, stream=out)
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out.getvalue()), {
            "ok": False, "reason": "error", "available": EMPTY_AVAILABLE})
        self.assertEqual(out.getvalue().count("\n"), 1)
        self.assertNotIn("secret", out.getvalue())

        class Broken:
            def write(self, _text):
                raise BrokenPipeError

            def flush(self):
                raise BrokenPipeError

        runner = FakeRunner([reply("yes"), reply("yes"),
                             reply("yes"), reply("yes")])
        with patch.object(app.session_identity, "identify",
                          return_value=HYPR_REPORT):
            code = app.main(["capabilities"], HYPR_ENV, runner=runner,
                            stream=Broken())
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
