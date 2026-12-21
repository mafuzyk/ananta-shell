"""Testes sintéticos e isolados de laboratorio/dependencies.py."""
from __future__ import annotations

import builtins
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

TESTS = Path(__file__).resolve().parent
LAB = TESTS.parent
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))
import dependencies


HYPRLAND_ESSENTIAL = (
    "qs", "Hyprland", "busctl", "systemctl", "loginctl", "hyprlock", "systemd-inhibit",
)
OPTIONAL_BINARIES = (
    "grim", "wl-copy", "magick", "wf-recorder", "ffmpeg", "ffprobe", "pw-play",
    "cc", "pkg-config", "wayland-scanner", "ddcutil", "brightnessctl", "xdg-open",
    "matugen", "curl", "timedatectl", "busctl", "loginctl", "qrencode", "systemd-run",
    "pacman", "git", "xdg-desktop-portal", "xdg-desktop-portal-hyprland",
    "xdg-user-dirs-update", "xdg-mime", "polkit-kde-authentication-agent-1",
    "pam_kwallet_init",
)
UNKNOWN_IDS = (
    "qt-quick", "quickshell-core", "libcairo", "ffmpeg-libwebp", "qt-multimedia",
    "quickshell-pipewire", "wayland-client", "wayland-protocols", "ffmpeg-libx264",
    "ffmpeg-librsvg", "quickshell-pam",
)


class DependenciesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.uid = os.getuid()
        self.bin = self.root / "bin"
        self.bin.mkdir(mode=0o755)
        self.bin.chmod(0o755)
        self.project = self.root / "project"
        self.project.mkdir(mode=0o700)
        (self.project / "vendor" / "tomlkit").mkdir(parents=True, mode=0o700)
        (self.project / "vendor" / "tomlkit" / "__init__.py").write_text("", encoding="utf-8")
        (self.project / "protocols").mkdir(mode=0o700)
        for relative in dependencies.NATIVE_SOURCES:
            path = self.project / relative
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            path.write_text("/* fixture */\n", encoding="utf-8")
        self.share = self.root / "share"
        (self.share / "applications").mkdir(parents=True, mode=0o755)
        (self.share / "icons").mkdir(mode=0o755)
        self.empty_share = self.root / "empty-share"
        self.empty_share.mkdir(mode=0o755)
        self.home = self.root / "home"
        self.home.mkdir(mode=0o700)
        self.env = {
            "HOME": str(self.home),
            "PATH": "",
            "XDG_DATA_DIRS": str(self.share),
        }

    def make_exec(self, name, container=None, mode=0o755):
        if container is None:
            folder = self.bin
            folder.mkdir(parents=True, exist_ok=True)
            folder.chmod(0o755)
        else:
            folder = Path(container)
            folder.mkdir(parents=True, exist_ok=True)
        path = folder / name
        path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        path.chmod(mode)
        return path

    def install(self, names):
        for name in names:
            self.make_exec(name)

    def install_all_hyprland(self, env=None):
        self.install(HYPRLAND_ESSENTIAL + OPTIONAL_BINARIES)
        return self.check("hyprland", env=env)

    def check(self, backend="hyprland", *, env=None, roots=None, trusted_uid=None,
              project_dir=None, data_dirs=None):
        return dependencies.check(
            backend,
            env=self.env if env is None else env,
            roots=(str(self.bin),) if roots is None else roots,
            trusted_uid=self.uid if trusted_uid is None else trusted_uid,
            project_dir=self.project if project_dir is None else project_dir,
            data_dirs=(self.share,) if data_dirs is None else data_dirs,
        )

    def by_id(self, report):
        return {item["id"]: item for item in report["requirements"]}

    def test_hyprland_positive_all_requirements_have_status_and_effect(self):
        report = self.install_all_hyprland()
        self.assertTrue(report["ok"])
        self.assertEqual(report["version"], 1)
        self.assertEqual(report["backend"], "hyprland")
        self.assertEqual(report["missingEssential"], [])
        self.assertEqual(report["counts"]["missing"], 0)
        self.assertGreater(report["counts"]["ok"], 0)
        self.assertGreater(report["counts"]["unknown"], 0)
        items = self.by_id(report)
        self.assertEqual(len(items), len(report["requirements"]))
        self.assertIn("Hyprland", items)
        self.assertNotIn("jay", items)
        self.assertNotIn("libpng", items)
        for rid, item in items.items():
            self.assertEqual(set(item), {
                "id", "group", "essential", "kind", "name", "status",
                "path", "effect", "detail",
            })
            self.assertIn(item["status"], ("ok", "missing", "unknown"))
            self.assertTrue(item["effect"], rid)
            self.assertTrue(item["group"] == "base" or item["group"] in dependencies.FEATURE_LABELS)
        for rid in HYPRLAND_ESSENTIAL:
            self.assertEqual(items[rid]["status"], "ok", rid)
            self.assertTrue(items[rid]["essential"], rid)
            self.assertTrue(items[rid]["path"].startswith(str(self.bin)), rid)
        self.assertEqual(items["grim"]["path"], str(self.bin / "grim"))
        self.assertEqual(items["grim"]["status"], "ok")
        self.assertFalse(items["grim"]["essential"])
        self.assertEqual(items["tomlkit"]["status"], "ok")
        self.assertEqual(items["python"]["status"], "ok")

    def test_git_is_optional_and_separate_from_system_updates(self):
        self.install(HYPRLAND_ESSENTIAL + ("pacman",))
        report = self.check()
        self.assertTrue(report["ok"])
        items = self.by_id(report)
        self.assertEqual(items["git"]["status"], "missing")
        self.assertFalse(items["git"]["essential"])
        self.assertEqual(items["update-manager"]["status"], "ok")

    def test_magick_entry_accepts_trusted_convert_fallback(self):
        self.install(HYPRLAND_ESSENTIAL)
        self.make_exec("convert")
        report = self.check("hyprland")
        self.assertTrue(report["ok"])
        item = self.by_id(report)["magick"]
        self.assertEqual(item["status"], "ok")
        self.assertEqual(item["name"], "ImageMagick (magick/convert)")
        self.assertEqual(item["path"], str((self.bin / "convert").resolve()))
        self.assertFalse(item["essential"])

        (self.bin / "convert").unlink()
        report = self.check("hyprland")
        self.assertEqual(self.by_id(report)["magick"]["status"], "missing")

        untrusted = self.root / "untrusted-bin"
        untrusted.mkdir(mode=0o777)
        untrusted.chmod(0o777)
        self.addCleanup(untrusted.chmod, 0o700)
        self.make_exec("convert", untrusted)
        report = self.check("hyprland", roots=(str(untrusted),))
        self.assertEqual(self.by_id(report)["magick"]["status"], "missing")

    def test_hyprland_missing_optional_keeps_ok_and_explains_effects(self):
        self.install(HYPRLAND_ESSENTIAL)
        report = self.check("hyprland")
        self.assertTrue(report["ok"])
        self.assertEqual(report["missingEssential"], [])
        items = self.by_id(report)
        for rid in ("grim", "wl-copy", "ffmpeg", "ffprobe", "wf-recorder", "ddcutil",
                    "matugen", "curl", "timedatectl", "qrencode", "update-manager"):
            self.assertEqual(items[rid]["status"], "missing", rid)
            self.assertFalse(items[rid]["essential"], rid)
            self.assertTrue(items[rid]["effect"], rid)
        self.assertIn("Capturas", items["grim"]["effect"])
        self.assertIn("vídeo", items["ffmpeg"]["effect"])
        self.assertIn("cores dinâmicas", items["matugen"]["effect"])
        self.assertIn("atualizações", items["update-manager"]["effect"])
        self.assertGreater(report["counts"]["missing"], 0)
        self.assertGreater(report["counts"]["unknown"], 0)

    def test_missing_desktop_dirs_and_sources_are_optional_but_reported(self):
        self.install(HYPRLAND_ESSENTIAL)
        report = self.check("hyprland", data_dirs=(self.empty_share,))
        self.assertTrue(report["ok"])
        items = self.by_id(report)
        self.assertEqual(items["desktop-entries"]["status"], "missing")
        self.assertEqual(items["icon-themes"]["status"], "missing")

        (self.project / "display_gamma.c").unlink()
        report = self.check("hyprland")
        self.assertTrue(report["ok"])
        self.assertEqual(self.by_id(report)["native-sources"]["status"], "missing")
        self.assertIn("display_gamma.c", self.by_id(report)["native-sources"]["detail"])

    def test_missing_essentials_fail_and_bundled_tomlkit_is_checked(self):
        self.install(HYPRLAND_ESSENTIAL)
        (self.bin / "qs").unlink()
        report = self.check("hyprland")
        self.assertFalse(report["ok"])
        self.assertEqual(report["missingEssential"], ["qs"])

        self.install(("qs", "Hyprland"))
        (self.project / "vendor" / "tomlkit" / "__init__.py").unlink()
        report = self.check("hyprland")
        self.assertFalse(report["ok"])
        self.assertEqual(report["missingEssential"], ["tomlkit"])
        self.assertEqual(self.by_id(report)["tomlkit"]["status"], "missing")
        self.assertTrue(self.by_id(report)["tomlkit"]["essential"])

        (self.project / "vendor" / "tomlkit" / "__init__.py").write_text("", encoding="utf-8")
        partial = self.root / "partial-bin"
        partial.mkdir(mode=0o755)
        for name in ("qs", "busctl", "systemctl", "loginctl", "systemd-inhibit"):
            self.make_exec(name, partial)
        report = self.check("hyprland", roots=(str(partial),))
        self.assertFalse(report["ok"])
        self.assertEqual(report["missingEssential"], ["Hyprland", "hyprlock"])
        items = self.by_id(report)
        for rid in ("Hyprland", "hyprlock"):
            self.assertEqual(items[rid]["status"], "missing", rid)
            self.assertTrue(items[rid]["essential"], rid)
            self.assertEqual(items[rid]["group"], "base")
        self.assertEqual(items["qs"]["status"], "ok")
        self.assertEqual(items["systemd-inhibit"]["status"], "ok")

    def test_untrusted_roots_and_path_are_rejected_for_system_binaries(self):
        rogue = self.root / "rogue"
        rogue.mkdir(mode=0o755)
        self.make_exec("qs", rogue)
        self.make_exec("Hyprland", rogue)
        env = dict(self.env, PATH=str(rogue))
        report = self.check("hyprland", env=env)
        self.assertFalse(report["ok"])
        self.assertIn("qs", report["missingEssential"])
        self.assertIn("Hyprland", report["missingEssential"])
        self.assertEqual(self.by_id(report)["qs"]["status"], "missing")

        # A caller-supplied writable root is not trusted either.
        writable = self.root / "writable"
        writable.mkdir(mode=0o775)
        writable.chmod(0o775)
        self.make_exec("qs", writable)
        report = self.check("hyprland", roots=(str(writable),))
        self.assertEqual(self.by_id(report)["qs"]["status"], "missing")

        # A file with the wrong owner for the requested trusted_uid is rejected.
        report = self.check("hyprland", trusted_uid=self.uid + 1)
        self.assertEqual(self.by_id(report)["qs"]["status"], "missing")

    def test_unknown_modules_are_not_inferred_from_binaries_or_absence(self):
        self.install(HYPRLAND_ESSENTIAL + OPTIONAL_BINARIES)
        positive = self.check("hyprland")
        minimal_bin = self.root / "minimal"
        minimal_bin.mkdir(mode=0o755)
        for name in HYPRLAND_ESSENTIAL:
            self.make_exec(name, minimal_bin)
        minimal = self.check("hyprland", roots=(str(minimal_bin),))
        for report in (positive, minimal):
            items = self.by_id(report)
            for rid in UNKNOWN_IDS + ("quickshell-hyprland",):
                self.assertEqual(items[rid]["status"], "unknown", rid)
                self.assertFalse(items[rid]["essential"], rid)
                self.assertTrue(items[rid]["detail"], rid)
            self.assertTrue(report["ok"])

    def test_check_reads_only_metadata_without_opening_files_or_protocols(self):
        self.install_all_hyprland()
        with patch.object(builtins, "open", side_effect=AssertionError("abriu arquivo")), \
                patch.object(Path, "read_text", side_effect=AssertionError("leu arquivo")), \
                patch.object(Path, "read_bytes", side_effect=AssertionError("leu arquivo")):
            report = self.check("hyprland")
        self.assertTrue(report["ok"])
        for forbidden in ("subprocess", "socket", "urllib", "http"):
            self.assertFalse(hasattr(dependencies, forbidden), forbidden)

    def test_session_services_group_entries_and_custom_root_isolation(self):
        self.assertIn("sessao", dependencies.FEATURE_ORDER)
        self.assertEqual(
            dependencies.FEATURE_LABELS["sessao"],
            "Serviços de sessão e área de trabalho",
        )
        report = self.install_all_hyprland()
        items = self.by_id(report)
        session_ids = (
            "xdg-desktop-portal", "xdg-desktop-portal-hyprland",
            "xdg-user-dirs-update", "xdg-mime", "polkit-agent", "kwallet-pam",
        )
        for rid in session_ids:
            self.assertEqual(items[rid]["group"], "sessao", rid)
            self.assertFalse(items[rid]["essential"], rid)
            self.assertEqual(items[rid]["status"], "ok", rid)
            self.assertTrue(items[rid]["path"].startswith(str(self.bin)), rid)

        empty = self.root / "empty-bin"
        empty.mkdir(mode=0o755)
        report = self.check("hyprland", roots=(str(empty),))
        items = self.by_id(report)
        for rid in session_ids:
            self.assertEqual(items[rid]["group"], "sessao", rid)
            self.assertFalse(items[rid]["essential"], rid)
            self.assertEqual(items[rid]["status"], "missing", rid)
            self.assertEqual(items[rid]["path"], "", rid)

        extra = self.root / "extra"
        extra.mkdir(mode=0o755)
        exe = self.make_exec("tool", extra)
        self.assertEqual(
            dependencies._trusted_exec_paths(
                ("absent",), (str(exe),), roots=(str(empty),), trusted_uid=self.uid
            ),
            dependencies._Found("missing"),
        )
        with patch.object(dependencies.binaries, "DEFAULT_ROOTS", (str(empty),)):
            found = dependencies._trusted_exec_paths(
                ("absent",), (str(exe),), roots=(str(empty),), trusted_uid=self.uid
            )
        self.assertEqual(found, dependencies._Found("ok", str(exe)))

        with patch.object(dependencies.binaries, "DEFAULT_ROOTS", (str(empty),)), \
                patch.object(builtins, "open", side_effect=AssertionError("abriu arquivo")), \
                patch.object(Path, "read_text", side_effect=AssertionError("leu arquivo")), \
                patch.object(Path, "read_bytes", side_effect=AssertionError("leu arquivo")):
            self.assertEqual(
                dependencies._trusted_exec_paths(
                    ("absent",), (str(exe),), roots=(str(empty),), trusted_uid=self.uid
                ),
                dependencies._Found("ok", str(exe)),
            )

    def test_render_text_guides_initial_setup_and_maintenance(self):
        report = self.install_all_hyprland()
        text = dependencies.render_text(report)
        self.assertIn("Configuração inicial e manutenção", text)
        for needle in (
            "ABNT2", "ananta-hyprland settings", "Teclado", "Apps padrões",
            "./install --keyboard br-abnt2", "Serviços de sessão", "portal Wayland",
            "Polkit", "KWallet", "./install --no-session-services",
            "ananta-hyprland update", "rollback", "repair", "uninstall",
        ):
            self.assertIn(needle, text)

    def test_check_rejects_unknown_and_removed_jay_backend(self):
        self.assertEqual(dependencies.BACKENDS, ("hyprland", "niri", "mangowc", "labwc"))
        for backend in ("outro", "jay"):
            with self.subTest(backend=backend), self.assertRaises(ValueError):
                self.check(backend)

    def test_native_compositor_and_portal_per_backend(self):
        for backend, exe, portal in (("niri", "niri", "gnome"), ("labwc", "labwc", "wlr"), ("mangowc", "mango", "wlr")):
            report = self.check(backend)
            names = {r['id'] for r in report['requirements']}
            self.assertTrue({exe, 'swaylock', 'xdg-desktop-portal-' + portal} <= names)
            self.assertFalse({'Hyprland', 'hyprlock', 'xdg-desktop-portal-hyprland'} & names)

    def capture_main(self, argv, report):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(dependencies, "check", return_value=report) as check, \
                redirect_stdout(out), redirect_stderr(err):
            code = dependencies.main(argv)
        return code, out.getvalue(), err.getvalue(), check

    def test_cli_defaults_to_hyprland_and_text_output(self):
        report = self.install_all_hyprland()
        code, out, err, check = self.capture_main([], report)
        self.assertEqual(code, 0)
        check.assert_called_once_with("hyprland")
        self.assertEqual(err, "")
        self.assertIn("backend hyprland", out)
        self.assertIn("Base (essenciais)", out)
        self.assertIn("Captura de tela (opcional)", out)
        self.assertIn("Ausência:", out)
        self.assertIn("requisitos essenciais presentes", out)

    def test_cli_json_backend_and_exit_one_when_essential_missing(self):
        report = self.install_all_hyprland()
        code, out, err, check = self.capture_main(["--json"], report)
        self.assertEqual(code, 0)
        check.assert_called_once_with("hyprland")
        self.assertEqual(err, "")
        parsed = json.loads(out)
        self.assertEqual(parsed, report)
        self.assertEqual(parsed["backend"], "hyprland")
        self.assertTrue(parsed["ok"])

        broken = {**report, "ok": False, "missingEssential": ["qs"]}
        code, out, err, check = self.capture_main(["--json"], broken)
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["missingEssential"], ["qs"])
        code, out, err, check = self.capture_main([], broken)
        self.assertEqual(code, 1)
        self.assertIn("faltam requisitos essenciais: qs", out)

    def test_cli_invalid_arguments_exit_two_without_checking(self):
        for argv in (["--backend", "outro"], ["--backend", "jay"], ["--desconhecido"], ["sobra"], ["--backend"]):
            with self.subTest(argv=argv):
                out, err = io.StringIO(), io.StringIO()
                with patch.object(dependencies, "check", side_effect=AssertionError("não deveria verificar")), \
                        redirect_stdout(out), redirect_stderr(err):
                    code = dependencies.main(argv)
                self.assertEqual(code, 2)
                self.assertEqual(out.getvalue(), "")
                self.assertIn("erro", err.getvalue())

    def test_cli_help_exits_zero(self):
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit) as stop:
            dependencies.main(["--help"])
        self.assertEqual(stop.exception.code, 0)
        self.assertIn("--backend", out.getvalue())


if __name__ == "__main__":
    unittest.main()
