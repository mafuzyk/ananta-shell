#!/usr/bin/env python3
"""Isolated unit tests for session_clock.py (100% mocked, zero real D-Bus/timedatectl calls)."""

from __future__ import annotations

import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
import session_clock  # noqa: E402


BASE_KEYS = {"ok", "reason", "zone", "ntp", "canNtp", "synchronized"}
ZONES_KEYS = BASE_KEYS | {"zones"}


def _show_output(
    *,
    zone: str = "America/Sao_Paulo",
    can_ntp: str = "yes",
    ntp: str = "yes",
    synchronized: str = "yes",
) -> str:
    return (
        f"Timezone={zone}\n"
        f"CanNTP={can_ntp}\n"
        f"NTP={ntp}\n"
        f"NTPSynchronized={synchronized}\n"
    )


def _proc(returncode: int = 0, stdout: str = "", stderr: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(
        args=["/usr/bin/timedatectl"],
        returncode=returncode,
        stdout=stdout,
        stderr=stderr,
    )


class SessionClockTests(unittest.TestCase):
    def setUp(self):
        self.real_env = {
            "JAY_SHELL_SESSION": "1",
            "ANANTA_SESSION_PID": "4242",
            "PATH": "/tmp/untrusted:/usr/bin",
            "TZ": "Pacific/Kiritimati",
            "LD_PRELOAD": "/tmp/evil.so",
            "DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/user/1000/bus",
        }
        self.sample_zones = lambda: {
            "America/Sao_Paulo",
            "America/Argentina/Buenos_Aires",
            "America/Port-au-Prince",
            "Etc/GMT+3",
            "Europe/Lisbon",
            "posix/America/Sao_Paulo",
            "posix/UTC",
            "right/America/Sao_Paulo",
            "right/UTC",
            "localtime",
            "posixrules",
        }

    def _assert_contract(self, result: session_clock.ClockResult, *, expect_zones: bool = False) -> dict[str, object]:
        line = result.to_json()
        self.assertNotIn("\n", line)
        data = json.loads(line)
        self.assertEqual(set(data.keys()), ZONES_KEYS if expect_zones else BASE_KEYS)
        self.assertIsInstance(data["ok"], bool)
        self.assertIsInstance(data["reason"], str)
        self.assertIsInstance(data["zone"], str)
        self.assertIsInstance(data["ntp"], bool)
        self.assertIsInstance(data["canNtp"], bool)
        self.assertIsInstance(data["synchronized"], bool)
        if data["ok"]:
            self.assertEqual(data["reason"], "")
        else:
            self.assertTrue(data["reason"])
        if expect_zones:
            self.assertIsInstance(data["zones"], list)
            self.assertTrue(all(isinstance(item, str) for item in data["zones"]))
        return data

    # --- Session / preview / editor isolation ---

    def test_preview_and_editor_block_read_and_mutations_without_dbus_calls(self):
        blocked_envs = [
            {},
            {"DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/user/1000/bus"},
            {"JAY_SHELL_SESSION": "1"},
            {"JAY_SHELL_SESSION": "1", "ANANTA_SESSION_PID": ""},
            {"JAY_SHELL_SESSION": "1", "ANANTA_SESSION_PID": "0"},
            {"JAY_SHELL_SESSION": "1", "ANANTA_SESSION_PID": "1"},
            {"JAY_SHELL_SESSION": "1", "ANANTA_SESSION_PID": "-10"},
            {"JAY_SHELL_SESSION": "1", "ANANTA_SESSION_PID": "0123"},
            {"JAY_SHELL_SESSION": "1", "ANANTA_SESSION_PID": "1234\n"},
            {"JAY_SHELL_SESSION": "1", "ANANTA_SESSION_PID": "abc"},
            {"JAY_SHELL_SESSION": "0", "ANANTA_SESSION_PID": "1234"},
            {"ANANTA_SESSION_PID": "1234"},
            {"JAY_SHELL_SESSION": "1", "ANANTA_SESSION_PID": "1234", "MAFU_NESTED": "1"},
            {"JAY_SHELL_SESSION": "1", "ANANTA_SESSION_PID": "1234", "MAFU_NESTED": ""},
        ]
        commands = [
            ["read"],
            ["zone", "America/Sao_Paulo"],
            ["ntp", "on"],
            ["ntp", "off"],
            ["time", "2026-12-14T16:45"],
        ]

        def fail_if_called(*_args, **_kwargs):
            self.fail("runner must never be called outside real dedicated Jay session")

        for env in blocked_envs:
            for argv in commands:
                with self.subTest(env=env, argv=argv):
                    res = session_clock.execute(
                        argv,
                        env=env,
                        zones_provider=self.sample_zones,
                        runner=fail_if_called,
                    )
                    data = self._assert_contract(res)
                    self.assertFalse(data["ok"])
                    self.assertEqual(data["reason"], "preview")

    def test_minimum_valid_session_pid_is_two(self):
        calls = []

        def runner(cmd, *, timeout, env):
            calls.append((cmd, timeout, env))
            return _proc(0, _show_output())

        res = session_clock.execute(
            ["read"],
            env={"JAY_SHELL_SESSION": "1", "ANANTA_SESSION_PID": "2"},
            runner=runner,
        )
        data = self._assert_contract(res)
        self.assertTrue(data["ok"])
        self.assertEqual(len(calls), 1)

    # --- Zones listing ---

    def test_zones_works_in_preview_without_dbus_filters_posix_right_and_includes_utc(self):
        def fail_if_called(*_args, **_kwargs):
            self.fail("zones must never invoke timedatectl or D-Bus")

        res = session_clock.execute(
            ["zones"],
            env={"MAFU_NESTED": "1"},
            zones_provider=lambda: {
                "Europe/Lisbon",
                "America/Sao_Paulo",
                "posix/UTC",
                "posix/America/Sao_Paulo",
                "right/Europe/Lisbon",
                "posix",
                "right",
                "localtime",
                "posixrules",
                "../etc/passwd",
                "Bad Zone",
            },
            runner=fail_if_called,
        )
        data = self._assert_contract(res, expect_zones=True)
        self.assertTrue(data["ok"])
        self.assertEqual(data["zones"], ["America/Sao_Paulo", "Europe/Lisbon", "UTC"])

    def test_zones_uses_zoneinfo_available_timezones_scoped_to_zoneinfo_dir_and_restores_tzpath(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_zoneinfo = Path(tmp)
            original_tzpath = session_clock.zoneinfo.TZPATH
            observed_tzpath = []

            def fake_available():
                observed_tzpath.append(session_clock.zoneinfo.TZPATH)
                return {"America/Sao_Paulo", "posix/America/Sao_Paulo", "right/UTC"}

            with patch.object(session_clock.zoneinfo, "available_timezones", side_effect=fake_available):
                res = session_clock.execute(["zones"], env={}, zoneinfo_dir=fake_zoneinfo)

            self.assertEqual(session_clock.zoneinfo.TZPATH, original_tzpath)
            self.assertEqual(observed_tzpath, [(str(fake_zoneinfo),)])
            data = self._assert_contract(res, expect_zones=True)
            self.assertTrue(data["ok"])
            self.assertEqual(data["zones"], ["America/Sao_Paulo", "UTC"])

    def test_zones_missing_or_empty_returns_unavailable(self):
        res_empty = session_clock.execute(["zones"], env={}, zones_provider=lambda: set())
        data_empty = self._assert_contract(res_empty, expect_zones=True)
        self.assertFalse(data_empty["ok"])
        self.assertEqual(data_empty["reason"], "unavailable")
        self.assertEqual(data_empty["zones"], [])

        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing-zoneinfo"
            res_missing = session_clock.execute(["zones"], env={}, zoneinfo_dir=missing)
        data_missing = self._assert_contract(res_missing, expect_zones=True)
        self.assertFalse(data_missing["ok"])
        self.assertEqual(data_missing["reason"], "unavailable")
        self.assertEqual(data_missing["zones"], [])

    # --- CLI & argument validation ---

    def test_invalid_commands_and_arity(self):
        bad_argvs = [
            [],
            ["status"],
            ["--help"],
            ["read", "extra"],
            ["zones", "extra"],
            ["zone"],
            ["zone", "UTC", "extra"],
            ["ntp"],
            ["ntp", "on", "extra"],
            ["ntp", "true"],
            ["ntp", "false"],
            ["ntp", "1"],
            ["ntp", "0"],
            ["ntp", "ON"],
            ["ntp", "OFF"],
            ["time"],
            ["time", "2026-12-14T16:45", "extra"],
        ]

        def fail_if_called(*_args, **_kwargs):
            self.fail("runner must not be called on invalid command")

        for argv in bad_argvs:
            with self.subTest(argv=argv):
                res = session_clock.execute(
                    argv,
                    env=self.real_env,
                    zones_provider=self.sample_zones,
                    runner=fail_if_called,
                )
                data = self._assert_contract(res)
                self.assertFalse(data["ok"])
                self.assertEqual(data["reason"], "invalid")

    def test_invalid_and_injection_zone_ids_rejected(self):
        bad_zones = [
            "",
            "..",
            "../etc/passwd",
            "America/../UTC",
            "America/.",
            "/UTC",
            "/usr/share/zoneinfo/UTC",
            "UTC/",
            "America//Sao_Paulo",
            "America\\Sao_Paulo",
            "-h",
            "--help",
            "--no-pager",
            "posix/UTC",
            "posix/America/Sao_Paulo",
            "right/UTC",
            "right/America/Sao_Paulo",
            "posix",
            "right",
            "localtime",
            "posixrules",
            "UTC\n",
            "UTC\x00",
            "America/Sao_Paulo;id",
            "America/Sao_Paulo$(id)",
            "America/Sao_Paulo ",
            "A" * 129,
            "America/A/B/C/D",
            "Mars/Olympus_Mons",
        ]

        def fail_if_called(*_args, **_kwargs):
            self.fail("runner must not be called for invalid zone ID")

        for zone_id in bad_zones:
            with self.subTest(zone_id=zone_id):
                res = session_clock.execute(
                    ["zone", zone_id],
                    env=self.real_env,
                    zones_provider=self.sample_zones,
                    runner=fail_if_called,
                )
                data = self._assert_contract(res)
                self.assertFalse(data["ok"])
                self.assertEqual(data["reason"], "invalid")

    def test_invalid_dates_and_times_rejected(self):
        bad_times = [
            "",
            "2026-12-14 16:45",
            "2026-12-14T16:45:00",
            "2026-12-14T16:45Z",
            "2026-12-14T16:45-03:00",
            "2026-12-14T16:45\n",
            " 2026-12-14T16:45",
            "2026-2-4T6:5",
            "2025-02-29T12:00",
            "2100-02-29T12:00",
            "2026-04-31T10:00",
            "2026-13-01T10:00",
            "2026-00-10T10:00",
            "2026-01-00T10:00",
            "2026-01-01T24:00",
            "2026-01-01T12:60",
            "1969-12-31T23:59",
            "2100-01-01T00:00",
            "0001-01-01T00:00",
            "9999-01-01T00:00",
            "\u0662\u0660\u0662\u0666-\u0661\u0662-\u0661\u0664T\u0661\u0666:\u0664\u0665",
            "2026-12-14T16:45;reboot",
            "--help",
        ]

        def fail_if_called(*_args, **_kwargs):
            self.fail("runner must not be called for invalid date/time")

        for ts in bad_times:
            with self.subTest(ts=ts):
                res = session_clock.execute(
                    ["time", ts],
                    env=self.real_env,
                    runner=fail_if_called,
                )
                data = self._assert_contract(res)
                self.assertFalse(data["ok"])
                self.assertEqual(data["reason"], "invalid")

    # --- read ---

    def test_read_queries_timedatectl_show_with_property_names_and_sanitized_env(self):
        calls = []

        def runner(cmd, *, timeout, env):
            calls.append((cmd, timeout, env))
            return _proc(0, _show_output(zone="America/Sao_Paulo", can_ntp="yes", ntp="no", synchronized="no"))

        res = session_clock.execute(["read"], env=self.real_env, runner=runner)
        data = self._assert_contract(res)
        self.assertEqual(
            data,
            {
                "ok": True,
                "reason": "",
                "zone": "America/Sao_Paulo",
                "ntp": False,
                "canNtp": True,
                "synchronized": False,
            },
        )
        self.assertEqual(len(calls), 1)
        cmd, timeout, child_env = calls[0]
        self.assertEqual(
            cmd,
            [
                "/usr/bin/timedatectl",
                "show",
                "--property=Timezone",
                "--property=CanNTP",
                "--property=NTP",
                "--property=NTPSynchronized",
            ],
        )
        self.assertEqual(timeout, session_clock.READ_TIMEOUT_SECONDS)
        self.assertEqual(child_env["LC_ALL"], "C")
        self.assertEqual(child_env["LANG"], "C")
        self.assertEqual(child_env["PATH"], session_clock.DEFAULT_PATH)
        self.assertTrue(child_env["PATH"].startswith("/usr/bin:/bin"))
        self.assertNotIn("TZ", child_env)
        self.assertNotIn("LD_PRELOAD", child_env)
        self.assertNotIn("DBUS_SESSION_BUS_ADDRESS", child_env)

    def test_read_allows_empty_timezone_and_rejects_corrupt_show_output(self):
        res_empty_tz = session_clock.execute(
            ["read"],
            env=self.real_env,
            runner=lambda *_a, **_k: _proc(0, _show_output(zone="", can_ntp="no", ntp="no", synchronized="no")),
        )
        data_empty = self._assert_contract(res_empty_tz)
        self.assertTrue(data_empty["ok"])
        self.assertEqual(data_empty["zone"], "")
        self.assertFalse(data_empty["canNtp"])

        bad_outputs = [
            "",
            "Timezone=UTC\nCanNTP=yes\nNTPSynchronized=yes\n",  # missing NTP
            "Timezone=UTC\nCanNTP=maybe\nNTP=yes\nNTPSynchronized=yes\n",
            "garbage without equals\n",
            "Timezone=UTC\x07\nCanNTP=yes\nNTP=yes\nNTPSynchronized=yes\n",
        ]
        for stdout in bad_outputs:
            with self.subTest(stdout=stdout):
                res = session_clock.execute(
                    ["read"],
                    env=self.real_env,
                    runner=lambda *_a, _out=stdout, **_k: _proc(0, _out),
                )
                data = self._assert_contract(res)
                self.assertFalse(data["ok"])
                self.assertEqual(data["reason"], "failed")

    # --- zone ---

    def test_zone_sets_valid_timezone_and_confirms_state(self):
        for target in ("America/Sao_Paulo", "UTC", "Etc/GMT+3", "America/Argentina/Buenos_Aires", "America/Port-au-Prince"):
            with self.subTest(target=target):
                calls = []

                def runner(cmd, *, timeout, env, _target=target):
                    calls.append((cmd, timeout))
                    if cmd[1] == "set-timezone":
                        return _proc(0)
                    return _proc(0, _show_output(zone=_target, can_ntp="yes", ntp="yes", synchronized="yes"))

                res = session_clock.execute(
                    ["zone", target],
                    env=self.real_env,
                    zones_provider=self.sample_zones,
                    runner=runner,
                )
                data = self._assert_contract(res)
                self.assertTrue(data["ok"])
                self.assertEqual(data["zone"], target)
                self.assertEqual(calls[0], (["/usr/bin/timedatectl", "set-timezone", target], session_clock.WRITE_TIMEOUT_SECONDS))
                self.assertEqual(calls[1][0][:2], ["/usr/bin/timedatectl", "show"])
                self.assertEqual(calls[1][1], session_clock.READ_TIMEOUT_SECONDS)

    # --- ntp ---

    def test_ntp_on_and_off_and_unsupported(self):
        # ntp on when CanNTP=yes
        calls = []
        responses = [
            _proc(0, _show_output(zone="UTC", can_ntp="yes", ntp="no", synchronized="no")),
            _proc(0),
            _proc(0, _show_output(zone="UTC", can_ntp="yes", ntp="yes", synchronized="yes")),
        ]

        def runner_on(cmd, *, timeout, env):
            calls.append((cmd, timeout))
            return responses.pop(0)

        res_on = session_clock.execute(["ntp", "on"], env=self.real_env, runner=runner_on)
        data_on = self._assert_contract(res_on)
        self.assertTrue(data_on["ok"])
        self.assertTrue(data_on["ntp"])
        self.assertTrue(data_on["synchronized"])
        self.assertEqual(calls[1], (["/usr/bin/timedatectl", "set-ntp", "true"], session_clock.WRITE_TIMEOUT_SECONDS))

        # ntp on when CanNTP=no must not call set-ntp
        calls_unsup = []

        def runner_unsup(cmd, *, timeout, env):
            calls_unsup.append(cmd)
            return _proc(0, _show_output(zone="UTC", can_ntp="no", ntp="no", synchronized="no"))

        res_unsup = session_clock.execute(["ntp", "on"], env=self.real_env, runner=runner_unsup)
        data_unsup = self._assert_contract(res_unsup)
        self.assertFalse(data_unsup["ok"])
        self.assertEqual(data_unsup["reason"], "ntp_unsupported")
        self.assertEqual(data_unsup["zone"], "UTC")
        self.assertEqual(len(calls_unsup), 1)
        self.assertEqual(calls_unsup[0][1], "show")

        # ntp off
        calls_off = []
        responses_off = [
            _proc(0),
            _proc(0, _show_output(zone="UTC", can_ntp="yes", ntp="no", synchronized="no")),
        ]

        def runner_off(cmd, *, timeout, env):
            calls_off.append((cmd, timeout))
            return responses_off.pop(0)

        res_off = session_clock.execute(["ntp", "off"], env=self.real_env, runner=runner_off)
        data_off = self._assert_contract(res_off)
        self.assertTrue(data_off["ok"])
        self.assertFalse(data_off["ntp"])
        self.assertEqual(calls_off[0], (["/usr/bin/timedatectl", "set-ntp", "false"], session_clock.WRITE_TIMEOUT_SECONDS))

    # --- time ---

    def test_time_refuses_when_ntp_active_without_disabling_ntp(self):
        calls = []

        def runner(cmd, *, timeout, env):
            calls.append(cmd)
            return _proc(0, _show_output(zone="America/Sao_Paulo", can_ntp="yes", ntp="yes", synchronized="yes"))

        res = session_clock.execute(["time", "2026-12-14T16:45"], env=self.real_env, runner=runner)
        data = self._assert_contract(res)
        self.assertFalse(data["ok"])
        self.assertEqual(data["reason"], "ntp_active")
        self.assertTrue(data["ntp"])
        self.assertEqual(data["zone"], "America/Sao_Paulo")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], "show")

    def test_time_sets_local_time_when_ntp_inactive_including_leap_day(self):
        calls = []
        responses = [
            _proc(0, _show_output(zone="America/Sao_Paulo", can_ntp="yes", ntp="no", synchronized="no")),
            _proc(0),
            _proc(0, _show_output(zone="America/Sao_Paulo", can_ntp="yes", ntp="no", synchronized="no")),
        ]

        def runner(cmd, *, timeout, env):
            calls.append((cmd, timeout))
            return responses.pop(0)

        res = session_clock.execute(["time", "2024-02-29T23:59"], env=self.real_env, runner=runner)
        data = self._assert_contract(res)
        self.assertTrue(data["ok"])
        self.assertFalse(data["ntp"])
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[0][0][1], "show")
        self.assertEqual(calls[1], (["/usr/bin/timedatectl", "set-time", "2024-02-29 23:59:00"], session_clock.WRITE_TIMEOUT_SECONDS))
        self.assertEqual(calls[2][0][1], "show")
        self.assertTrue(all(cmd[1] != "set-ntp" for cmd, _ in calls))

    def test_time_race_when_ntp_enabled_externally_maps_to_ntp_active(self):
        responses = [
            _proc(0, _show_output(zone="UTC", can_ntp="yes", ntp="no", synchronized="no")),
            _proc(1, stderr="Failed to set time: Automatic time synchronization is enabled\n"),
        ]
        res = session_clock.execute(
            ["time", "2026-12-14T16:45"],
            env=self.real_env,
            runner=lambda *_a, **_k: responses.pop(0),
        )
        data = self._assert_contract(res)
        self.assertFalse(data["ok"])
        self.assertEqual(data["reason"], "ntp_active")

    # --- Error classification & subprocess safety ---

    def test_error_classification_for_permission_service_timeout_and_missing_binary(self):
        cases = [
            (FileNotFoundError("no timedatectl"), "unavailable"),
            (PermissionError("not executable"), "permission"),
            (subprocess.TimeoutExpired(["/usr/bin/timedatectl"], 3.0), "timeout"),
            (_proc(1, stderr="Failed to set timezone: Access denied\n"), "permission"),
            (_proc(1, stderr="Failed to set ntp: Interactive authentication required.\n"), "permission"),
            (_proc(1, stderr="Failed to set time: Authentication cancelled\n"), "permission"),
            (_proc(1, stderr="Failed to connect to bus: No such file or directory\n"), "unavailable"),
            (_proc(1, stderr="System has not been booted with systemd as init system (PID 1). Can't operate.\n"), "unavailable"),
            (_proc(1, stderr="Failed to query server: Unit dbus-org.freedesktop.timedate1.service not found.\n"), "unavailable"),
            (_proc(1, stderr="Failed to query server: Connection timed out\n"), "timeout"),
            (_proc(1, stderr="Failed to set ntp: NTP not supported\n"), "ntp_unsupported"),
            (_proc(1, stderr="Failed to query server: unexpected error\n"), "failed"),
        ]
        for outcome, expected_reason in cases:
            with self.subTest(expected_reason=expected_reason, outcome=outcome):
                def runner(*_args, _outcome=outcome, **_kwargs):
                    if isinstance(_outcome, BaseException):
                        raise _outcome
                    return _outcome

                res = session_clock.execute(["read"], env=self.real_env, runner=runner)
                data = self._assert_contract(res)
                self.assertFalse(data["ok"])
                self.assertEqual(data["reason"], expected_reason)

    def test_relative_timedatectl_path_is_refused(self):
        def fail_if_called(*_args, **_kwargs):
            self.fail("relative binary path must never be executed")

        res = session_clock.execute(
            ["read"],
            env=self.real_env,
            timedatectl_bin="timedatectl",
            runner=fail_if_called,
        )
        data = self._assert_contract(res)
        self.assertFalse(data["ok"])
        self.assertEqual(data["reason"], "unavailable")

    def test_missing_trusted_timedatectl_is_unavailable_without_executing_raw_path(self):
        def fail_if_called(*_args, **_kwargs):
            self.fail("untrusted timedatectl path must never be executed")

        with patch.object(session_clock.binaries, "resolve", return_value=None):
            for argv in (["read"], ["ntp", "on"],
                         ["time", "2024-01-02T03:04"]):
                with self.subTest(argv=argv):
                    res = session_clock.execute(
                        argv, env=self.real_env, runner=fail_if_called)
                    data = self._assert_contract(res)
                    self.assertFalse(data["ok"])
                    self.assertEqual(data["reason"], "unavailable")

    def test_explicit_timedatectl_override_is_honored_without_trusted_lookup(self):
        calls = []

        def runner(cmd, *, timeout, env):
            calls.append(cmd)
            return _proc(0, _show_output())

        with patch.object(session_clock.binaries, "resolve",
                          side_effect=AssertionError("trusted lookup")):
            res = session_clock.execute(
                ["read"], env=self.real_env,
                timedatectl_bin="/opt/trusted/timedatectl", runner=runner)
        self.assertTrue(res.ok)
        self.assertEqual(calls[0][0], "/opt/trusted/timedatectl")

    def test_default_runner_uses_no_shell_devnull_stdin_timeout_and_normal_polkit(self):
        captured = {}

        def fake_subprocess_run(cmd, **kwargs):
            captured["cmd"] = cmd
            captured["kwargs"] = kwargs
            return _proc(0, _show_output())

        with patch.object(session_clock.subprocess, "run", side_effect=fake_subprocess_run):
            res = session_clock.execute(["read"], env=self.real_env)

        self.assertTrue(res.ok)
        self.assertEqual(captured["cmd"][0], "/usr/bin/timedatectl")
        self.assertNotIn("sudo", captured["cmd"])
        self.assertNotIn("--no-ask-password", captured["cmd"])
        self.assertIs(captured["kwargs"]["shell"], False)
        self.assertIs(captured["kwargs"]["stdin"], subprocess.DEVNULL)
        self.assertIs(captured["kwargs"]["capture_output"], True)
        self.assertIs(captured["kwargs"]["text"], True)
        self.assertIs(captured["kwargs"]["check"], False)
        self.assertEqual(captured["kwargs"]["timeout"], session_clock.READ_TIMEOUT_SECONDS)

    # --- main() CLI output & exit codes ---

    def test_main_prints_single_json_line_and_handles_exit_codes(self):
        ok_res = session_clock.ClockResult(
            ok=True, reason="", zone="UTC", ntp=True, can_ntp=True, synchronized=True
        )
        with patch.object(session_clock, "execute", return_value=ok_res), \
                patch.object(sys, "stdout", new_callable=io.StringIO) as out:
            rc = session_clock.main(["read"])
        self.assertEqual(rc, 0)
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])["zone"], "UTC")

        err_res = session_clock.ClockResult(ok=False, reason="permission")
        with patch.object(session_clock, "execute", return_value=err_res), \
                patch.object(sys, "stdout", new_callable=io.StringIO) as out:
            rc = session_clock.main(["ntp", "on"])
        self.assertEqual(rc, 1)
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])["reason"], "permission")

        with patch.object(session_clock, "execute", side_effect=RuntimeError("boom")), \
                patch.object(sys, "stdout", new_callable=io.StringIO) as out:
            rc = session_clock.main(["read"])
        self.assertEqual(rc, 1)
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0]), {
            "ok": False,
            "reason": "failed",
            "zone": "",
            "ntp": False,
            "canNtp": False,
            "synchronized": False,
        })


if __name__ == "__main__":
    unittest.main()
