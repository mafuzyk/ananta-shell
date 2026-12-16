#!/usr/bin/env python3
"""Isolated unit tests for display_light.py (mocks + TemporaryDirectory only)."""

from __future__ import annotations

import fcntl
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1]
SCRIPT = LAB / "display_light.py"
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))

import display_light  # noqa: E402
from synthetic_binaries import synthetic_binaries


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


class FakeSysfs:
    """Build toy /sys trees inside a TemporaryDirectory."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.sys = root / "sys"
        self.runtime = root / "runtime"
        self.runtime.mkdir(parents=True, exist_ok=True)
        (self.sys / "class" / "drm").mkdir(parents=True, exist_ok=True)
        (self.sys / "class" / "backlight").mkdir(parents=True, exist_ok=True)

    def add_internal(
        self,
        connector: str = "eDP-1",
        *,
        card: str = "card0",
        status: str = "connected",
        backlight_name: str | None = "intel_backlight",
        brightness: int = 500,
        max_brightness: int = 1000,
        link_via: str = "bl_device",
        bl_type: str = "raw",
    ) -> Path | None:
        gpu_dev = self.sys / "devices" / "pci0000:00" / "0000:00:02.0"
        gpu_dev.mkdir(parents=True, exist_ok=True)
        conn_real = gpu_dev / "drm" / card / f"{card}-{connector}"
        conn_real.mkdir(parents=True, exist_ok=True)
        write_text(conn_real / "status", f"{status}\n")
        (conn_real / "device").symlink_to(gpu_dev)

        conn_link = self.sys / "class" / "drm" / f"{card}-{connector}"
        if not conn_link.exists():
            conn_link.symlink_to(conn_real)

        if backlight_name is None:
            return None

        bl_real = gpu_dev / "drm" / card / f"{card}-{connector}" / backlight_name
        bl_real.mkdir(parents=True, exist_ok=True)
        write_text(bl_real / "brightness", f"{brightness}\n")
        write_text(bl_real / "max_brightness", f"{max_brightness}\n")
        if bl_type:
            write_text(bl_real / "type", f"{bl_type}\n")

        if link_via == "bl_device":
            (bl_real / "device").symlink_to(conn_real)
        elif link_via == "gpu_only":
            (bl_real / "device").symlink_to(gpu_dev)
            # Keep backlight outside connector dir so only gpu_dev links them.
            standalone = gpu_dev / "backlight" / backlight_name
            standalone.parent.mkdir(parents=True, exist_ok=True)
            bl_real.rename(standalone)
            bl_real = standalone
        elif link_via == "unlinked":
            standalone = self.sys / "devices" / "platform" / backlight_name
            standalone.parent.mkdir(parents=True, exist_ok=True)
            bl_real.rename(standalone)
            bl_real = standalone
        elif link_via == "conn_child":
            pass  # Already inside conn_real.

        bl_class = self.sys / "class" / "backlight" / backlight_name
        bl_class.symlink_to(bl_real)
        return bl_real

    def add_external(
        self,
        connector: str = "DP-1",
        *,
        card: str = "card0",
        status: str = "connected",
        bus: int | None = 4,
        via_i2c_dev_subdir: bool = False,
    ) -> Path:
        gpu_dev = self.sys / "devices" / "pci0000:00" / "0000:00:02.0"
        conn_real = gpu_dev / "drm" / card / f"{card}-{connector}"
        conn_real.mkdir(parents=True, exist_ok=True)
        write_text(conn_real / "status", f"{status}\n")

        if bus is not None:
            if via_i2c_dev_subdir:
                aux_dir = gpu_dev / f"drm_dp_aux_{connector}"
                (aux_dir / "i2c-dev" / f"i2c-{bus}").mkdir(parents=True, exist_ok=True)
                (conn_real / "ddc").symlink_to(aux_dir)
            else:
                i2c_dir = gpu_dev / f"i2c-{bus}"
                i2c_dir.mkdir(parents=True, exist_ok=True)
                (conn_real / "ddc").symlink_to(i2c_dir)

        conn_link = self.sys / "class" / "drm" / f"{card}-{connector}"
        conn_link.symlink_to(conn_real)
        return conn_real


class FakeExecutor:
    """Mock subprocess runner recording exact argv, timeout, and env."""

    def __init__(self, handler=None) -> None:
        self.calls: list[tuple[list[str], float, dict[str, str]]] = []
        self.handler = handler

    def __call__(
        self,
        cmd: list[str],
        *,
        timeout: float,
        env: dict[str, str],
    ) -> subprocess.CompletedProcess[str]:
        self.calls.append((list(cmd), timeout, dict(env)))
        if self.handler is not None:
            return self.handler(cmd, timeout=timeout, env=env)
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")


class FakePeer:
    """Mock verified settings.Connection; only j/monitors is queried."""

    def __init__(self, monitors) -> None:
        self.monitors = monitors
        self.queries: list[str] = []

    def query(self, name: str):
        self.queries.append(name)
        if name != "monitors":
            raise AssertionError(f"unexpected query: {name}")
        if isinstance(self.monitors, BaseException):
            raise self.monitors
        return self.monitors


class TestDisplayLight(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.fx = FakeSysfs(self.root)
        self.real_env = {
            "JAY_SHELL_SESSION": "1",
            "ANANTA_HARDWARE": "1",
            "XDG_RUNTIME_DIR": str(self.fx.runtime),
            "HOME": str(self.root / "fake-home"),
        }
        context = synthetic_binaries(display_light.binaries, ("ddcutil",))
        context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)

    def test_session_and_hardware_env_gates_block_as_preview(self) -> None:
        self.fx.add_internal("eDP-1", brightness=400, max_brightness=1000)
        self.fx.add_external("DP-1", bus=4)
        runner = FakeExecutor()

        blocked_envs = [
            {},
            {"JAY_SHELL_SESSION": "1"},
            {"ANANTA_HARDWARE": "1"},
            {"JAY_SHELL_SESSION": "0", "ANANTA_HARDWARE": "1"},
            {"JAY_SHELL_SESSION": "1", "ANANTA_HARDWARE": "0"},
            {"JAY_SHELL_SESSION": "1", "ANANTA_HARDWARE": "1", "MAFU_NESTED": "1"},
            {"JAY_SHELL_SESSION": "1", "ANANTA_HARDWARE": "1", "MAFU_NESTED": ""},
        ]
        for env in blocked_envs:
            for argv in (["read", "eDP-1"], ["set", "DP-1", "50"], ["step", "eDP-1", "10"]):
                with self.subTest(env=env, argv=argv):
                    res = display_light.execute(
                        argv,
                        env=env,
                        sys_root=self.fx.sys,
                        runner=runner,
                    )
                    self.assertFalse(res.ok)
                    self.assertEqual(res.backend, "")
                    self.assertEqual(res.value, -1)
                    self.assertEqual(res.reason, "preview")
        self.assertEqual(runner.calls, [])

    def test_virtual_outputs_explicitly_refused_as_unsupported(self) -> None:
        runner = FakeExecutor()
        virtual_names = [
            "VO-Lab",
            "VO-1",
            "vo-main",
            "WL-1",
            "wl-2",
            "HEADLESS",
            "HEADLESS-1",
            "Headless-2",
            "VIRTUAL1",
            "X11-1",
            "WAYLAND-1",
            "Writeback-1",
            "Dummy-1",
        ]
        for name in virtual_names:
            with self.subTest(output=name):
                res = display_light.execute(
                    ["read", name],
                    env=self.real_env,
                    sys_root=self.fx.sys,
                    runner=runner,
                )
                self.assertFalse(res.ok)
                self.assertEqual(res.backend, "")
                self.assertEqual(res.value, -1)
                self.assertEqual(res.reason, "unsupported")
        self.assertEqual(runner.calls, [])

    def test_invalid_arguments_and_names_return_invalid(self) -> None:
        runner = FakeExecutor()
        bad_argvs = [
            [],
            ["detect"],
            ["read"],
            ["read", "DP-1", "extra"],
            ["set", "DP-1"],
            ["set", "DP-1", "50", "extra"],
            ["set", "DP-1", "4"],
            ["set", "DP-1", "0"],
            ["set", "DP-1", "101"],
            ["set", "DP-1", "-5"],
            ["set", "DP-1", "+50"],
            ["set", "DP-1", "50.5"],
            ["set", "DP-1", "abc"],
            ["step", "DP-1"],
            ["step", "DP-1", "26"],
            ["step", "DP-1", "-26"],
            ["step", "DP-1", "5.0"],
            ["step", "DP-1", "10", "extra"],
            ["read", ""],
            ["read", "../DP-1"],
            ["read", "DP-1/ddc"],
            ["read", "-DP-1"],
            ["read", ".DP-1"],
            ["read", "DP-1;true"],
            ["read", "DP 1"],
            ["read", "DP-1\n"],
            ["read", "A" * 65],
        ]
        for argv in bad_argvs:
            with self.subTest(argv=argv):
                res = display_light.execute(
                    argv,
                    env=self.real_env,
                    sys_root=self.fx.sys,
                    runner=runner,
                )
                self.assertFalse(res.ok)
                self.assertEqual(res.backend, "")
                self.assertEqual(res.value, -1)
                self.assertEqual(res.reason, "invalid")
        self.assertEqual(runner.calls, [])

    def test_cli_subprocess_blocks_preview_and_outputs_single_json_line(self) -> None:
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": str(self.root / "no-home"),
            "XDG_CONFIG_HOME": str(self.root / "no-cfg"),
            "XDG_CACHE_HOME": str(self.root / "no-cache"),
            "JAY_SHELL_SESSION": "1",
            "ANANTA_HARDWARE": "1",
            "MAFU_NESTED": "1",
        }
        cases = [
            (["read", "eDP-1"], "preview", 1),
            (["step", "DP-1", "-10"], "preview", 1),
            (["set", "DP-1", "4"], "invalid", 1),
        ]
        for argv, expected_reason, expected_rc in cases:
            with self.subTest(argv=argv):
                proc = subprocess.run(
                    [sys.executable, "-B", str(SCRIPT), *argv],
                    env=env,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=5,
                    check=False,
                )
                self.assertEqual(proc.returncode, expected_rc)
                self.assertEqual(proc.stderr, "")
                lines = proc.stdout.splitlines()
                self.assertEqual(len(lines), 1)
                payload = json.loads(lines[0])
                self.assertEqual(
                    payload,
                    {"ok": False, "backend": "", "value": -1, "reason": expected_reason},
                )

    def test_backlight_sysfs_read_set_step_and_confirm(self) -> None:
        bl_dir = self.fx.add_internal(
            "eDP-1",
            brightness=240,
            max_brightness=800,
            link_via="bl_device",
        )
        assert bl_dir is not None
        runner = FakeExecutor()

        r_read = display_light.execute(
            ["read", "eDP-1"],
            env=self.real_env,
            sys_root=self.fx.sys,
            brightnessctl_bin="",
            runner=runner,
        )
        self.assertEqual(r_read.to_dict(), {"ok": True, "backend": "backlight", "value": 30, "reason": ""})

        r_set = display_light.execute(
            ["set", "eDP-1", "75"],
            env=self.real_env,
            sys_root=self.fx.sys,
            brightnessctl_bin="",
            runner=runner,
        )
        self.assertEqual(r_set.to_dict(), {"ok": True, "backend": "backlight", "value": 75, "reason": ""})
        self.assertEqual((bl_dir / "brightness").read_text(encoding="utf-8").strip(), "600")

        r_step_up = display_light.execute(
            ["step", "eDP-1", "+10"],
            env=self.real_env,
            sys_root=self.fx.sys,
            brightnessctl_bin="",
            runner=runner,
        )
        self.assertEqual(r_step_up.to_dict(), {"ok": True, "backend": "backlight", "value": 85, "reason": ""})
        self.assertEqual((bl_dir / "brightness").read_text(encoding="utf-8").strip(), "680")

        # Stepping down never goes below 5%.
        display_light.execute(
            ["set", "eDP-1", "10"],
            env=self.real_env,
            sys_root=self.fx.sys,
            brightnessctl_bin="",
            runner=runner,
        )
        r_step_floor = display_light.execute(
            ["step", "eDP-1", "-25"],
            env=self.real_env,
            sys_root=self.fx.sys,
            brightnessctl_bin="",
            runner=runner,
        )
        self.assertEqual(r_step_floor.to_dict(), {"ok": True, "backend": "backlight", "value": 5, "reason": ""})
        self.assertEqual((bl_dir / "brightness").read_text(encoding="utf-8").strip(), "40")
        self.assertEqual(runner.calls, [])

    def test_backlight_step_clamps_ceiling_to_100_and_respects_small_max(self) -> None:
        bl_dir = self.fx.add_internal(
            "LVDS-1",
            brightness=14,
            max_brightness=15,
            link_via="conn_child",
        )
        assert bl_dir is not None

        res = display_light.execute(
            ["step", "LVDS-1", "25"],
            env=self.real_env,
            sys_root=self.fx.sys,
            brightnessctl_bin="",
        )
        self.assertEqual(res.to_dict(), {"ok": True, "backend": "backlight", "value": 100, "reason": ""})
        self.assertEqual((bl_dir / "brightness").read_text(encoding="utf-8").strip(), "15")

        res_min = display_light.execute(
            ["set", "LVDS-1", "5"],
            env=self.real_env,
            sys_root=self.fx.sys,
            brightnessctl_bin="",
        )
        self.assertTrue(res_min.ok)
        self.assertGreaterEqual(int((bl_dir / "brightness").read_text(encoding="utf-8").strip()), 1)

    def test_backlight_ambiguous_or_disconnected_refused(self) -> None:
        # Two unlinked backlights with one internal connector -> ambiguous -> unavailable.
        self.fx.add_internal("eDP-1", backlight_name="intel_backlight", link_via="unlinked")
        extra_bl = self.fx.sys / "devices" / "platform" / "acpi_video0"
        extra_bl.mkdir(parents=True, exist_ok=True)
        write_text(extra_bl / "brightness", "5\n")
        write_text(extra_bl / "max_brightness", "10\n")
        (self.fx.sys / "class" / "backlight" / "acpi_video0").symlink_to(extra_bl)

        res = display_light.execute(
            ["read", "eDP-1"],
            env=self.real_env,
            sys_root=self.fx.sys,
            brightnessctl_bin="",
        )
        self.assertEqual(res.to_dict(), {"ok": False, "backend": "", "value": -1, "reason": "unavailable"})

        # Disconnected internal connector -> unavailable.
        self.fx.add_internal(
            "DSI-1",
            card="card1",
            status="disconnected",
            backlight_name="dsi_bl",
            link_via="bl_device",
        )
        res2 = display_light.execute(
            ["read", "DSI-1"],
            env=self.real_env,
            sys_root=self.fx.sys,
            brightnessctl_bin="",
        )
        self.assertEqual(res2.to_dict(), {"ok": False, "backend": "", "value": -1, "reason": "unavailable"})

    def test_backlight_gpu_only_single_panel_and_multi_panel_selection(self) -> None:
        # Single internal panel linked via shared GPU device -> unambiguous.
        self.fx.add_internal("eDP-1", brightness=300, max_brightness=1000, link_via="gpu_only")
        res = display_light.execute(
            ["read", "eDP-1"],
            env=self.real_env,
            sys_root=self.fx.sys,
            brightnessctl_bin="",
        )
        self.assertEqual(res.to_dict(), {"ok": True, "backend": "backlight", "value": 30, "reason": ""})

        # Adding a second internal panel without a direct link makes the gpu_only backlight ambiguous.
        self.fx.add_internal("eDP-2", card="card1", backlight_name=None)
        res_ambiguous = display_light.execute(
            ["read", "eDP-1"],
            env=self.real_env,
            sys_root=self.fx.sys,
            brightnessctl_bin="",
        )
        self.assertEqual(res_ambiguous.to_dict(), {"ok": False, "backend": "", "value": -1, "reason": "unavailable"})

        # If eDP-1 has a direct connector link, eDP-1 succeeds while unlinked eDP-2 is refused.
        bl_direct = self.fx.add_internal(
            "LVDS-1",
            card="card2",
            backlight_name="lvds_bl",
            brightness=60,
            max_brightness=100,
            link_via="bl_device",
        )
        assert bl_direct is not None
        res_direct = display_light.execute(
            ["read", "LVDS-1"],
            env=self.real_env,
            sys_root=self.fx.sys,
            brightnessctl_bin="",
        )
        self.assertEqual(res_direct.to_dict(), {"ok": True, "backend": "backlight", "value": 60, "reason": ""})
        res_other = display_light.execute(
            ["read", "eDP-2"],
            env=self.real_env,
            sys_root=self.fx.sys,
            brightnessctl_bin="",
        )
        self.assertEqual(res_other.to_dict(), {"ok": False, "backend": "", "value": -1, "reason": "unavailable"})

    def test_backlight_brightnessctl_fallback_with_explicit_device(self) -> None:
        bl_dir = self.fx.add_internal(
            "eDP-1",
            brightness=500,
            max_brightness=1000,
            link_via="bl_device",
        )
        assert bl_dir is not None
        brightness_file = bl_dir / "brightness"
        brightness_file.chmod(0o444)
        self.addCleanup(lambda: brightness_file.chmod(0o644) if brightness_file.exists() else None)

        # Without brightnessctl -> permission error.
        res_perm = display_light.execute(
            ["set", "eDP-1", "60"],
            env=self.real_env,
            sys_root=self.fx.sys,
            brightnessctl_bin="",
        )
        self.assertEqual(res_perm.to_dict(), {"ok": False, "backend": "backlight", "value": -1, "reason": "permission"})

        # With brightnessctl -> calls -d intel_backlight explicitly, then confirms by reading.
        def fake_bctl(cmd: list[str], *, timeout: float, env: dict[str, str]):
            self.assertEqual(cmd, ["/usr/bin/brightnessctl", "-m", "-d", "intel_backlight", "set", "600"])
            self.assertLessEqual(timeout, 3.0)
            brightness_file.chmod(0o644)
            brightness_file.write_text("600\n", encoding="utf-8")
            brightness_file.chmod(0o444)
            return subprocess.CompletedProcess(cmd, 0, stdout="intel_backlight,backlight,600,60%,1000\n", stderr="")

        runner = FakeExecutor(fake_bctl)
        res_ok = display_light.execute(
            ["set", "eDP-1", "60"],
            env=self.real_env,
            sys_root=self.fx.sys,
            brightnessctl_bin="/usr/bin/brightnessctl",
            runner=runner,
        )
        self.assertEqual(res_ok.to_dict(), {"ok": True, "backend": "backlight", "value": 60, "reason": ""})
        self.assertEqual(len(runner.calls), 1)

    def test_ddc_read_set_step_with_native_max_and_sanitized_env(self) -> None:
        self.fx.add_external("DP-1", bus=4)
        state = {"cur": 128, "max": 255}

        def fake_ddc(cmd: list[str], *, timeout: float, env: dict[str, str]):
            self.assertEqual(env["HOME"], "/nonexistent")
            self.assertEqual(env["XDG_CACHE_HOME"], "/nonexistent")
            self.assertEqual(env["XDG_CONFIG_HOME"], "/nonexistent")
            self.assertNotIn("detect", cmd)
            self.assertEqual(cmd[:6], [
                "/usr/bin/ddcutil",
                "--noconfig",
                "--disable-capabilities-cache",
                "--disable-dynamic-sleep",
                "--bus",
                "4",
            ])
            if cmd[6:] == ["getvcp", "10", "--terse"]:
                return subprocess.CompletedProcess(
                    cmd, 0, stdout=f"VCP 10 C {state['cur']} {state['max']}\n", stderr=""
                )
            if len(cmd) == 9 and cmd[6:8] == ["setvcp", "10"]:
                state["cur"] = int(cmd[8])
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
            raise AssertionError(f"unexpected ddcutil command: {cmd}")

        runner = FakeExecutor(fake_ddc)

        r_read = display_light.execute(["read", "DP-1"], env=self.real_env, sys_root=self.fx.sys, runner=runner)
        self.assertEqual(r_read.to_dict(), {"ok": True, "backend": "ddc", "value": 50, "reason": ""})
        self.assertEqual(len(runner.calls), 1)

        # set 80% -> round(0.80 * 255) = 204; confirmed via getvcp -> 80%.
        r_set = display_light.execute(["set", "DP-1", "80"], env=self.real_env, sys_root=self.fx.sys, runner=runner)
        self.assertEqual(r_set.to_dict(), {"ok": True, "backend": "ddc", "value": 80, "reason": ""})
        self.assertEqual(state["cur"], 204)
        self.assertEqual(len(runner.calls), 4)  # read + (read, write, confirm)

        # step -25 from 80% -> 55% -> round(0.55 * 255) = 140; step down floor at 5%.
        state["cur"] = 20  # ~8%
        r_step = display_light.execute(["step", "DP-1", "-25"], env=self.real_env, sys_root=self.fx.sys, runner=runner)
        self.assertEqual(r_step.to_dict(), {"ok": True, "backend": "ddc", "value": 5, "reason": ""})
        self.assertEqual(state["cur"], 13)  # round(5 * 255 / 100) = 13

    def test_missing_trusted_ddcutil_fails_closed_without_raw_execution(self) -> None:
        self.fx.add_external("DP-1", bus=4)
        runner = FakeExecutor()
        with patch.object(display_light.binaries, "resolve", return_value=None):
            res = display_light.execute(["read", "DP-1"], env=self.real_env,
                                        sys_root=self.fx.sys, runner=runner)
        self.assertEqual(res.to_dict(), {"ok": False, "backend": "", "value": -1,
                                         "reason": "unavailable"})
        self.assertEqual(runner.calls, [])

    def test_explicit_ddcutil_override_is_honored(self) -> None:
        self.fx.add_external("DP-1", bus=4)

        def fake_ddc(cmd, *, timeout, env):
            return subprocess.CompletedProcess(cmd, 0, stdout="VCP 10 C 42 100\n", stderr="")

        runner = FakeExecutor(fake_ddc)
        with patch.object(display_light.binaries, "resolve",
                          side_effect=AssertionError("trusted lookup")):
            res = display_light.execute(["read", "DP-1"], env=self.real_env,
                                        sys_root=self.fx.sys,
                                        ddcutil_bin="/opt/trusted/ddcutil", runner=runner)
        self.assertEqual(res.to_dict(), {"ok": True, "backend": "ddc", "value": 42, "reason": ""})
        self.assertEqual(runner.calls[0][0][0], "/opt/trusted/ddcutil")

    def _delayed_ddc(self, replies, *, set_code=0):
        self.fx.add_external("DP-1", bus=4)
        responses = iter(["VCP 10 C 40 100", *replies])

        def handle(cmd, **options):
            if "setvcp" in cmd:
                self.assertEqual(cmd[-2:], ["10", "45"])
                return subprocess.CompletedProcess(cmd, set_code, stdout="", stderr="")
            self.assertIn("getvcp", cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout=next(responses), stderr="")

        run = FakeExecutor(handle)
        peer = FakePeer([{"name": "DP-1"}])
        with patch.object(display_light.hypr_settings, "Connection", return_value=peer):
            result = display_light.execute(["step", "DP-1", "5"], env=self.daily_env(),
                                           sys_root=self.fx.sys, runner=run)
        self.assertEqual(sum("setvcp" in call[0] for call in run.calls), 1)
        self.assertEqual(len(run.calls), 2 + len(replies))
        return result

    def test_ddc_empty_confirmation_after_change_retries_only_read(self):
        result = self._delayed_ddc(["", "VCP 10 C 45 100"])
        self.assertEqual(result.to_dict(), {"ok": True, "backend": "ddc", "value": 45, "reason": ""})

    def test_ddc_lagging_confirmation_uses_actual_monitor_value(self):
        result = self._delayed_ddc(["VCP 10 C 40 100", "VCP 10 C 44 100"])
        self.assertEqual(result.to_dict(), {"ok": True, "backend": "ddc", "value": 44, "reason": ""})

    def test_ddc_two_stale_replies_do_not_count_as_confirmation(self):
        result = self._delayed_ddc(["VCP 10 C 40 100", "VCP 10 C 40 100"])
        self.assertEqual((result.ok, result.reason), (False, "unconfirmed"))

    def test_ddc_native_scale_change_is_not_a_confirmed_value(self):
        result = self._delayed_ddc(["VCP 10 C 45 255"])
        self.assertEqual((result.ok, result.reason), (False, "unconfirmed"))

    def test_ddc_lost_confirmation_does_not_claim_no_hardware_or_success(self):
        result = self._delayed_ddc(["", ""])
        self.assertEqual(result.to_dict(), {"ok": False, "backend": "ddc", "value": -1,
                                            "reason": "unconfirmed"})

    def test_ddc_uncertain_exit_recovers_only_on_confirmed_target(self):
        self.assertTrue(self._delayed_ddc(["VCP 10 C 45 100"], set_code=1).ok)

    def test_ddc_uncertain_exit_does_not_invent_success(self):
        result = self._delayed_ddc(["VCP 10 C 40 100"], set_code=1)
        self.assertFalse(result.ok)
        self.assertEqual(result.value, -1)

    def test_backlight_written_but_confirmation_missing(self):
        directory = self.fx.add_internal("eDP-1", brightness=400, max_brightness=1000)
        with patch.object(display_light, "_read_backlight",
                          side_effect=[((400, 1000), ""), (None, "unavailable"), (None, "busy")]):
            result = display_light.execute(["set", "eDP-1", "76"], env=self.real_env,
                                           sys_root=self.fx.sys, brightnessctl_bin="")
        self.assertEqual((directory/"brightness").read_text().strip(), "760")
        self.assertEqual(result.to_dict(), {"ok": False, "backend": "backlight", "value": -1,
                                            "reason": "unconfirmed"})

    def test_ddc_i2c_dev_subdir_mapping(self) -> None:
        self.fx.add_external("HDMI-A-1", card="card1", bus=11, via_i2c_dev_subdir=True)

        def fake_ddc(cmd: list[str], *, timeout: float, env: dict[str, str]):
            self.assertIn("--bus", cmd)
            idx = cmd.index("--bus")
            self.assertEqual(cmd[idx + 1], "11")
            return subprocess.CompletedProcess(cmd, 0, stdout="VCP 10 C 42 100\n", stderr="")

        runner = FakeExecutor(fake_ddc)
        res = display_light.execute(["read", "HDMI-A-1"], env=self.real_env, sys_root=self.fx.sys, runner=runner)
        self.assertEqual(res.to_dict(), {"ok": True, "backend": "ddc", "value": 42, "reason": ""})

    def test_ddc_no_blind_write_on_read_failure_and_error_reasons(self) -> None:
        self.fx.add_external("DP-1", bus=7)

        scenarios = [
            (subprocess.CompletedProcess([], 1, stdout="", stderr="cannot open /dev/i2c-7: Permission denied"), "permission"),
            (subprocess.CompletedProcess([], 1, stdout="", stderr="Device or resource busy"), "busy"),
            (subprocess.CompletedProcess([], 1, stdout="VCP 10 ERR\n", stderr="Unsupported feature code 10"), "unsupported"),
            (subprocess.CompletedProcess([], 1, stdout="", stderr="Display not found"), "unavailable"),
        ]
        for proc_res, expected_reason in scenarios:
            with self.subTest(reason=expected_reason):
                def fail_read(cmd: list[str], *, timeout: float, env: dict[str, str], _res=proc_res):
                    return subprocess.CompletedProcess(cmd, _res.returncode, stdout=_res.stdout, stderr=_res.stderr)

                runner = FakeExecutor(fail_read)
                res = display_light.execute(["set", "DP-1", "50"], env=self.real_env, sys_root=self.fx.sys, runner=runner)
                self.assertEqual(res.to_dict(), {"ok": False, "backend": "ddc", "value": -1, "reason": expected_reason})
                # Must stop after the failed read — never attempt setvcp!
                self.assertEqual(len(runner.calls), 1)
                self.assertIn("getvcp", runner.calls[0][0])

        # TimeoutExpired -> timeout, single attempt, no retries or write.
        def timeout_runner(cmd: list[str], *, timeout: float, env: dict[str, str]):
            raise subprocess.TimeoutExpired(cmd=cmd, timeout=timeout)

        t_runner = FakeExecutor(timeout_runner)
        res_t = display_light.execute(["set", "DP-1", "50"], env=self.real_env, sys_root=self.fx.sys, runner=t_runner)
        self.assertEqual(res_t.to_dict(), {"ok": False, "backend": "ddc", "value": -1, "reason": "timeout"})
        self.assertEqual(len(t_runner.calls), 1)

        # Missing /usr/bin/ddcutil -> unavailable.
        def missing_runner(cmd: list[str], *, timeout: float, env: dict[str, str]):
            raise FileNotFoundError(cmd[0])

        m_runner = FakeExecutor(missing_runner)
        res_m = display_light.execute(["read", "DP-1"], env=self.real_env, sys_root=self.fx.sys, runner=m_runner)
        self.assertEqual(res_m.to_dict(), {"ok": False, "backend": "ddc", "value": -1, "reason": "unavailable"})

    def test_ddc_no_confirmation_read_if_setvcp_fails(self) -> None:
        self.fx.add_external("DP-1", bus=4)

        def fail_on_write(cmd: list[str], *, timeout: float, env: dict[str, str]):
            if "getvcp" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout="VCP 10 C 50 100\n", stderr="")
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="Device or resource busy")

        runner = FakeExecutor(fail_on_write)
        res = display_light.execute(["set", "DP-1", "70"], env=self.real_env, sys_root=self.fx.sys, runner=runner)
        self.assertEqual(res.to_dict(), {"ok": False, "backend": "ddc", "value": -1, "reason": "busy"})
        self.assertEqual(len(runner.calls), 2)  # getvcp + failed setvcp; NO confirmation read.

    def test_external_without_ddc_or_disconnected_never_runs_ddcutil(self) -> None:
        self.fx.add_external("DP-1", bus=None, status="connected")
        self.fx.add_external("HDMI-A-1", bus=5, status="disconnected")
        runner = FakeExecutor()

        for out in ("DP-1", "HDMI-A-1", "DP-99"):
            res = display_light.execute(["read", out], env=self.real_env, sys_root=self.fx.sys, runner=runner)
            self.assertEqual(res.to_dict(), {"ok": False, "backend": "", "value": -1, "reason": "unavailable"})
        self.assertEqual(runner.calls, [])

    def test_flock_busy_returns_busy_without_calling_runner(self) -> None:
        self.fx.add_external("DP-1", bus=4)
        lock_file = self.fx.runtime / "ananta-display-light-ddc-bus-4.lock"
        fd = os.open(lock_file, os.O_CREAT | os.O_RDWR, 0o600)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.addCleanup(fcntl.flock, fd, fcntl.LOCK_UN)

        runner = FakeExecutor()
        res = display_light.execute(["read", "DP-1"], env=self.real_env, sys_root=self.fx.sys, runner=runner)
        self.assertEqual(res.to_dict(), {"ok": False, "backend": "ddc", "value": -1, "reason": "busy"})
        self.assertEqual(runner.calls, [])

    def daily_env(self) -> dict[str, str]:
        return {
            "ANANTA_DAILY": "1",
            "ANANTA_HARDWARE": "1",
            "ANANTA_SESSION_BACKEND": "hyprland",
            "ANANTA_SESSION_ROLE": "attached",
            "ANANTA_DESKTOP": "1",
            "XDG_RUNTIME_DIR": str(self.fx.runtime),
            "HOME": str(self.root / "fake-home"),
        }

    def test_daily_env_gates_block_before_connection_or_hardware(self) -> None:
        self.fx.add_internal("eDP-1", brightness=400, max_brightness=1000)
        self.fx.add_external("DP-1", bus=4)
        base = self.daily_env()
        runner = FakeExecutor()
        blocked = [
            {k: v for k, v in base.items() if k != "ANANTA_DAILY"},
            {**base, "ANANTA_DAILY": "0"},
            {**base, "ANANTA_HARDWARE": "0"},
            {k: v for k, v in base.items() if k != "ANANTA_HARDWARE"},
            {**base, "ANANTA_SESSION_BACKEND": "jay"},
            {**base, "ANANTA_SESSION_BACKEND": ""},
            {**base, "ANANTA_SESSION_ROLE": "managed"},
            {**base, "ANANTA_SESSION_ROLE": "lab"},
            {**base, "ANANTA_SESSION_ROLE": "editor"},
            {**base, "ANANTA_DESKTOP": "0"},
            {k: v for k, v in base.items() if k != "ANANTA_DESKTOP"},
            {**base, "MAFU_NESTED": "1"},
            {**base, "MAFU_NESTED": ""},
            {**base, "WAYLAND_SOCKET": "7"},
            {**base, "WAYLAND_SOCKET": ""},
            {**base, "JAY_SHELL_SESSION": "1"},
            {**base, "JAY_SHELL_SESSION": "0"},
            {**base, "JAY_SHELL_SESSION": ""},
        ]
        # Ordinary attached Hyprland without the daily opt-in stays closed.
        attached = {k: v for k, v in base.items() if k != "ANANTA_DAILY"}
        for env in blocked + [attached]:
            for argv in (["read", "eDP-1"], ["set", "DP-1", "50"], ["step", "eDP-1", "5"]):
                with self.subTest(env=env, argv=argv), \
                        patch.object(display_light.hypr_settings, "Connection",
                                     side_effect=AssertionError("must not connect")):
                    res = display_light.execute(
                        argv,
                        env=env,
                        sys_root=self.fx.sys,
                        runner=runner,
                    )
                    self.assertEqual(res.to_dict(), {
                        "ok": False, "backend": "", "value": -1, "reason": "preview",
                    })
        self.assertEqual(runner.calls, [])
        self.assertEqual(
            (self.fx.sys / "devices/pci0000:00/0000:00:02.0/drm/card0/card0-eDP-1/intel_backlight/brightness")
            .read_text(encoding="utf-8").strip(),
            "400",
        )

    def test_daily_verified_active_monitor_reads_and_adjusts_physical_light(self) -> None:
        bl_dir = self.fx.add_internal("eDP-1", brightness=400, max_brightness=1000)
        assert bl_dir is not None
        env = self.daily_env()
        peer = FakePeer([{"id": 0, "name": "eDP-1", "disabled": False, "width": 1920, "height": 1080}])
        with patch.object(display_light.hypr_settings, "Connection", return_value=peer) as connect:
            res_read = display_light.execute(
                ["read", "eDP-1"], env=env, sys_root=self.fx.sys, brightnessctl_bin="")
            self.assertEqual(res_read.to_dict(), {
                "ok": True, "backend": "backlight", "value": 40, "reason": "",
            })
            res_set = display_light.execute(
                ["set", "eDP-1", "75"], env=env, sys_root=self.fx.sys, brightnessctl_bin="")
            self.assertEqual(res_set.to_dict(), {
                "ok": True, "backend": "backlight", "value": 75, "reason": "",
            })
            res_step = display_light.execute(
                ["step", "eDP-1", "-5"], env=env, sys_root=self.fx.sys, brightnessctl_bin="")
            self.assertEqual(res_step.to_dict(), {
                "ok": True, "backend": "backlight", "value": 70, "reason": "",
            })
        self.assertEqual(connect.call_count, 3)
        for call in connect.call_args_list:
            self.assertEqual(call.args, (env,))
        self.assertEqual(peer.queries, ["monitors", "monitors", "monitors"])
        self.assertEqual((bl_dir / "brightness").read_text(encoding="utf-8").strip(), "700")

    def test_daily_connection_and_monitor_rejections_never_touch_hardware(self) -> None:
        self.fx.add_external("DP-1", bus=4)
        runner = FakeExecutor()
        env = self.daily_env()
        scenarios = [
            ("connection-error", ValueError("unverified"), None, "preview"),
            ("connection-timeout", TimeoutError("slow"), None, "timeout"),
            ("query-error", None, OSError("closed"), "unavailable"),
            ("query-timeout", None, TimeoutError("slow"), "timeout"),
            ("missing", None, [{"name": "HDMI-A-1"}], "unavailable"),
            ("disabled", None, [{"name": "DP-1", "disabled": True}], "unavailable"),
            ("disabled-truthy", None, [{"name": "DP-1", "disabled": 1}], "unavailable"),
            ("duplicate", None, [{"name": "DP-1"}, {"name": "DP-1"}], "unavailable"),
            ("not-list", None, {"name": "DP-1"}, "unavailable"),
            ("bad-row", None, [{"name": "DP-1"}, "row"], "unavailable"),
            ("empty", None, [], "unavailable"),
        ]
        for label, connect_error, monitors, expected_reason in scenarios:
            with self.subTest(label=label):
                peer = FakePeer(monitors)
                connection = (
                    patch.object(display_light.hypr_settings, "Connection", side_effect=connect_error)
                    if connect_error is not None else
                    patch.object(display_light.hypr_settings, "Connection", return_value=peer)
                )
                with connection:
                    res = display_light.execute(
                        ["set", "DP-1", "50"],
                        env=env,
                        sys_root=self.fx.sys,
                        runner=runner,
                    )
                self.assertEqual(res.to_dict(), {
                    "ok": False, "backend": "", "value": -1, "reason": expected_reason,
                })
        self.assertEqual(runner.calls, [])

    def test_daily_virtual_output_is_refused_before_connection(self) -> None:
        env = self.daily_env()
        with patch.object(display_light.hypr_settings, "Connection",
                          side_effect=AssertionError("must not connect")):
            for name in ("VO-Lab", "WL-1", "HEADLESS-1", "Dummy-1"):
                with self.subTest(output=name):
                    res = display_light.execute(
                        ["read", name], env=env, sys_root=self.fx.sys, runner=FakeExecutor())
                    self.assertEqual(res.to_dict(), {
                        "ok": False, "backend": "", "value": -1, "reason": "unsupported",
                    })

    def test_daily_keeps_target_lock_and_jay_never_uses_daily_connection(self) -> None:
        self.fx.add_external("DP-1", bus=4)
        env = self.daily_env()
        lock_file = self.fx.runtime / "ananta-display-light-ddc-bus-4.lock"
        fd = os.open(lock_file, os.O_CREAT | os.O_RDWR, 0o600)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.addCleanup(fcntl.flock, fd, fcntl.LOCK_UN)
        runner = FakeExecutor()
        peer = FakePeer([{"name": "DP-1"}])
        with patch.object(display_light.hypr_settings, "Connection", return_value=peer):
            res = display_light.execute(
                ["read", "DP-1"], env=env, sys_root=self.fx.sys, runner=runner)
        self.assertEqual(res.to_dict(), {
            "ok": False, "backend": "ddc", "value": -1, "reason": "busy",
        })
        self.assertEqual(peer.queries, ["monitors"])
        self.assertEqual(runner.calls, [])
        fcntl.flock(fd, fcntl.LOCK_UN)

        # The original Jay path stays unchanged and never opens a Hyprland connection.
        def fake_ddc(cmd: list[str], *, timeout: float, env: dict[str, str]):
            return subprocess.CompletedProcess(cmd, 0, stdout="VCP 10 C 128 255\n", stderr="")

        with patch.object(display_light.hypr_settings, "Connection",
                          side_effect=AssertionError("jay must not connect")):
            jay_res = display_light.execute(
                ["read", "DP-1"],
                env=self.real_env,
                sys_root=self.fx.sys,
                runner=FakeExecutor(fake_ddc),
            )
        self.assertEqual(jay_res.to_dict(), {
            "ok": True, "backend": "ddc", "value": 50, "reason": "",
        })

    def test_main_prints_one_json_line_with_mocked_execute(self) -> None:
        fake_res = display_light.LightResult(ok=True, backend="ddc", value=65, reason="")
        stdout = io.StringIO()
        with patch.object(display_light, "execute", return_value=fake_res) as mock_exec, \
             patch.object(sys, "stdout", stdout):
            rc = display_light.main(["read", "DP-1"])
        self.assertEqual(rc, 0)
        mock_exec.assert_called_once_with(["read", "DP-1"])
        lines = stdout.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0]), {"ok": True, "backend": "ddc", "value": 65, "reason": ""})


if __name__ == "__main__":
    unittest.main()
