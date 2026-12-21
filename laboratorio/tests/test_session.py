"""Only temporary directories and mocked launchers; never starts Jay."""
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
import session
import bindings
import window_preview
from jay_config import tomlkit


class SessionPolicy(unittest.TestCase):
    def test_open_flags_match_the_legacy_profile_and_preview_commands(self):
        for english, portuguese in [
            (["--window", "--thumbnails"], ["--janela", "--miniaturas"]),
            (["--session"], ["--sessao"]),
            (["--doctor"], ["--diagnostico"]),
            (["--prepare"], ["--preparar"]),
            (["--export", "layout", "--file", "a b", "--with-jay", "--no-images"],
             ["--exportar", "layout", "--arquivo", "a b", "--com-jay", "--sem-imagens"]),
            (["--inspect", "a b", "--with-personal-images"], ["--inspecionar", "a b", "--com-imagens-pessoais"]),
            (["--apply", "a b", "--keep-background", "--skip-jay"], ["--aplicar", "a b", "--sem-fundo", "--sem-jay"]),
            (["--undo-profile"], ["--desfazer-perfil"]),
            (["--list-profiles"], ["--listar-perfis"]),
        ]:
            self.assertEqual(session.options(english), session.options(portuguese))


    def test_help_marks_jay_modes_as_legacy(self):
        for lang, marker, phrases in (
            ("pt_BR.UTF-8", "[legado]",
             ("Modos do Jay", "Inicia o Jay", "Inclui ajustes do Jay", "Ignora ajustes do Jay")),
            ("C.UTF-8", "[legacy]",
             ("Jay modes", "Start Jay", "Export Jay", "Skip Jay")),
        ):
            out = io.StringIO()
            with self.subTest(lang=lang), patch.dict(os.environ, {"LANG": lang}, clear=True), \
                    patch.object(sys, "stdout", out), self.assertRaises(SystemExit):
                session.options(["--help"])
            text = out.getvalue()
            self.assertEqual(text.count(marker), 4)
            for phrase in phrases:
                self.assertIn(phrase, text)

    def test_jay_modes_warn_to_stderr_without_polluting_stdout(self):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, "argv", ["session.py", "--preparar"]), \
                patch.dict(os.environ, {"LANG": "pt_BR.UTF-8"}, clear=True), \
                patch.object(sys, "stdout", out), patch.object(sys, "stderr", err), \
                patch.object(session.binaries, "resolve", return_value="/test/qs"), \
                patch.object(session.binaries, "resolve_env_map", return_value={}), \
                patch.object(session.shutil, "which", return_value="/test/qs"), \
                patch.object(session.session_identity, "desktop_environment", return_value={}), \
                patch.object(session, "prepare", return_value=Path("/tmp/ananta-test")):
            self.assertEqual(session.main(), 0)
        self.assertEqual(out.getvalue(), "/tmp/ananta-test\n")
        self.assertEqual(err.getvalue(),
                         "Aviso: o suporte ao Jay está descontinuado e será removido em versões futuras.\n")

        out, err = io.StringIO(), io.StringIO()
        result = {"formato": "ananta", "jay": True}
        with patch.object(sys, "argv", ["session.py", "--exportar", "destino", "--com-jay"]), \
                patch.dict(os.environ, {"LANG": "C.UTF-8"}, clear=True), \
                patch.object(sys, "stdout", out), patch.object(sys, "stderr", err), \
                patch.object(session.profiles, "export_profile", return_value=result) as export:
            self.assertEqual(session.main(), 0)
        export.assert_called_once()
        self.assertTrue(export.call_args.kwargs["include_jay"])
        self.assertEqual(out.getvalue(), json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        self.assertEqual(json.loads(out.getvalue()), result)
        self.assertEqual(err.getvalue(),
                         "Warning: Jay support is deprecated and will be removed in future releases.\n")

    def test_editor_clears_desktop_intent_even_when_inherited(self):
        inherited = dict(JAY_SHELL_SESSION="1", ANANTA_DESKTOP="1", ANANTA_SESSION_BACKEND="hyprland",
                         ANANTA_SESSION_ROLE="lab", ANANTA_COMPOSITOR_EXE="/usr/bin/Hyprland",
                         ANANTA_SESSION_PID="245", ANANTA_LAB_PIN="3:5:8", ANANTA_HARDWARE="1", JAY_WINDOW_PREVIEWS="1")
        with patch.dict(os.environ,inherited,clear=True), patch.object(sys,"argv",["session.py"]), \
                patch.object(session.binaries,"resolve",side_effect=lambda name, **k: "/usr/bin/qs" if name == "qs" else None), \
                patch.object(session.shutil,"which",return_value="/usr/bin/qs"), \
                patch.object(os,"execvpe",side_effect=SystemExit(0)) as launch:
            with self.assertRaises(SystemExit):
                session.main()
        self.assertEqual(launch.call_args.args[0],"/usr/bin/qs")
        self.assertFalse(inherited.keys() & launch.call_args.args[2].keys())


    def test_diagnostics_skip_profiles_and_restore_paths_after_optional_failure(self):
        directories = []
        def compile_helper(kind, directory):
            directories.append(directory)
            self.assertTrue(directory.is_dir())
            if kind == "gamma":
                raise subprocess.CalledProcessError(1, "cc")
            target = directory / kind
            target.touch()
            return target

        with patch.object(session, "prepare") as prepare, patch.object(session, "compositor", return_value="/jay"), \
                patch.object(session.session_tools, "build", side_effect=compile_helper), \
                patch.object(window_preview, "build", side_effect=ValueError), \
                patch.object(session.session_tools.binaries, "resolve", side_effect=lambda name, **k: "/tools/" + name), \
                patch.object(session.shutil, "which", side_effect=lambda name, **k: "/tools/" + name), \
                patch.object(sys, "argv", ["session.py", "--diagnostico"]), \
                patch.object(sys, "stdout", new_callable=io.StringIO) as output:
            self.assertEqual(session.main(), 0)
            prepare.assert_not_called()
        self.assertIn("leitor compilado", output.getvalue())
        self.assertIn("verifique cc, wayland-scanner", output.getvalue())
        self.assertIn("libpng", output.getvalue())
        self.assertTrue(directories and all(not p.exists() for p in directories))

    def test_diagnostics_missing_jay_still_reports_other_dependencies(self):
        with patch.object(session, "compositor", side_effect=session.config.JayError("ausente")), \
                patch.object(session.session_tools, "build", side_effect=OSError), \
                patch.object(window_preview, "build", side_effect=OSError), \
                patch.object(session.session_tools.binaries, "resolve", return_value=None), \
                patch.object(session.session_tools.shutil, "which", return_value=None), \
                patch.object(session.shutil, "which", return_value=None), \
                patch.object(sys, "argv", ["session.py", "--diagnostico"]), \
                patch.object(sys, "stdout", new_callable=io.StringIO) as output:
            self.assertEqual(session.main(), 1)
        self.assertIn("MAFU_JAY", output.getvalue())
        self.assertIn("Quickshell", output.getvalue())
        self.assertIn("Histórico de imagens", output.getvalue())

    def test_disposable_session_reaps_detached_helper_only(self):
        previous = signal.getsignal(signal.SIGTERM)
        sibling = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(10)"])
        try:
            with self.assertRaisesRegex(ValueError, "cancelled"):
                with session.private_children():
                    child = os.fork()
                    if not child:
                        os.setsid()
                        pid = os.fork()
                        if not pid:
                            signal.signal(signal.SIGTERM, signal.SIG_DFL)
                            signal.alarm(8)
                            signal.pause()
                            os._exit(0)
                        (self.root / "grandchild").write_text(str(pid))
                        os._exit(0)
                    os.waitpid(child, 0)
                    adopted = int((self.root / "grandchild").read_text())
                    self.assertEqual(os.waitpid(adopted, os.WNOHANG), (0, 0))
                    raise ValueError("cancelled")
            with self.assertRaises(ChildProcessError):
                os.waitpid(adopted, os.WNOHANG)
            self.assertIsNone(sibling.poll())
            self.assertEqual(signal.getsignal(signal.SIGTERM), previous)
        finally:
            sibling.terminate()
            sibling.wait(timeout=3)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.private = self.root / "private"
        self.private.mkdir()
        self.active_state = self.root / "real-state"
        real = self.active_state / session.config.APP_DIR
        real.mkdir(parents=True)
        self.original = {
            real / "shell.json": json.dumps({"notes": ["private"], "city": {"name": "private"}}),
            real / session.config.CONFIG_NAME: "active config must not be read or rewritten",
        }
        for path, source in self.original.items():
            path.write_text(source, encoding="utf-8")

    def draft(self, argv, *, env, **kwargs):
        self.assertEqual(argv[1:], ["-B", str(LAB / "session.py"), "--preparar"])
        self.assertTrue(kwargs["check"])
        state = Path(env["XDG_STATE_HOME"])
        self.assertNotEqual(state, self.active_state)
        file = state / session.config.APP_DIR / session.config.CONFIG_NAME
        file.parent.mkdir(parents=True)
        doc = tomlkit.document()
        with patch.object(bindings.binaries, "resolve",
                          side_effect=lambda name: "/test/qs" if name == "qs" else None):
            bindings.configure(doc, {"shell_launcher": "Super_L"}, initial=True)
        file.write_text(tomlkit.dumps(doc), encoding="utf-8")

    def test_main_never_prepares_the_active_profile_for_a_window(self):
        for flags, opt_in in ((["--janela"], False), (["--janela", "--miniaturas"], True),
                              (["--window"], False), (["--window", "--thumbnails"], True)):
            with self.subTest(flags=flags), patch.object(sys, "argv", ["session.py", *flags]), \
                 patch.object(session.shutil, "which", return_value="/test/qs"), \
                 patch.object(session, "compositor", return_value="/test/jay"), \
                 patch.object(session, "prepare") as prepare, \
                 patch.dict(os.environ, ELECTRON_RUN_AS_NODE="1", T3CODE_THREAD_ID="test"), \
                 patch.object(session, "wayland_window", return_value=0) as launch:
                self.assertEqual(session.main(), 0)
                self.assertEqual(launch.call_args.args[0], ["/test/jay"])
                self.assertNotIn("ELECTRON_RUN_AS_NODE", launch.call_args.args[1])
                self.assertNotIn("T3CODE_THREAD_ID", launch.call_args.args[1])
                self.assertEqual(launch.call_args.kwargs["previews"], opt_in)
                prepare.assert_not_called()

    def test_normal_window_uses_disposable_state_and_no_capture_for_qs(self):
        parent = self.root / "parent"
        parent.mkdir()
        sensitive = (*session.session_tools.ENV, "JAY_WINDOW_PREVIEWS", "JAY_CONFIG_SCHEMA", "JAY_SCHEMA", "JAY_PREVIEW_GALLERY",
                     "JAY_PREVIEW_WALLPAPER", "JAY_PREVIEW_ASSETS", "XDG_PICTURES_DIR")
        env = {name: str(self.root / "ignored") for name in sensitive}
        env.update(WAYLAND_DISPLAY="wayland-test", XDG_RUNTIME_DIR=str(parent),
                   XDG_STATE_HOME=str(self.active_state), XDG_CONFIG_HOME=str(self.root / "real-config"),
                   HOME=str(self.root / "real-home"))
        snapshot = dict(env)

        def launch(argv, *, env):
            runtime = Path(env["XDG_RUNTIME_DIR"])
            self.assertEqual(argv[:4], ["dbus-run-session", "--", "/test/jay", "--config-dir"])
            self.assertEqual(argv[-3:], ["run", "--backends", "wayland"])
            self.assertEqual(env["WAYLAND_DISPLAY"], str(parent / "wayland-test"))
            for key in ("HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME", "TMPDIR"):
                self.assertEqual(Path(env[key]).parent, runtime)
            self.assertTrue(all(key not in env for key in sensitive))
            folder = runtime / "state" / session.config.APP_DIR
            self.assertEqual(Path(argv[4]), folder)
            self.assertFalse((folder / "shell.json").exists())
            doc = tomlkit.parse((folder / session.config.CONFIG_NAME).read_text(encoding="utf-8")).unwrap()
            for item in doc["clients"][1:]:
                self.assertEqual(item["match"]["tag"], bindings.TAG)
                self.assertNotEqual(item["match"]["exe"], doc["clients"][0]["match"]["exe"])
                self.assertNotIn("session-lock", item["capabilities"])
                self.assertNotIn("gamma-control-manager", item["capabilities"])
            self.assertNotIn("ANANTA_HARDWARE", doc["on-graphics-initialized"]["exec"]["env"])
            self.assertNotIn("session-lock", doc["clients"][0]["capabilities"])
            self.assertNotIn("screencopy", doc["clients"][0]["capabilities"])
            return 0

        with patch.object(Path, "is_socket", return_value=True), \
             patch.object(session.subprocess, "run", side_effect=self.draft), \
             patch.object(session.subprocess, "call", side_effect=launch), \
             patch.object(session.session_tools, "build", return_value=self.private / "text-helper"), \
             patch.object(window_preview, "enable") as opt_in:
            self.assertEqual(session.wayland_window(["/test/jay"], env), 0)
            opt_in.assert_not_called()
        self.assertEqual(env, snapshot)
        self.assertEqual(list(parent.iterdir()), [])
        for path, source in self.original.items():
            self.assertEqual(path.read_text(encoding="utf-8"), source)

    def test_opt_in_build_error_cannot_leave_partial_permissions(self):
        def broken(doc, runtime):
            doc["clients"][0]["capabilities"].append("screencopy")
            doc["on-graphics-initialized"]["exec"]["env"][window_preview.OPT_IN] = "1"
            raise OSError("test failure")

        with patch.object(session.subprocess, "run", side_effect=self.draft), \
             patch.object(session.session_tools, "build", return_value=self.private / "text-helper"), \
             patch.object(window_preview, "enable", side_effect=broken) as opt_in:
            folder = session.preview_profile(self.private, {"PATH": os.defpath}, previews=True)
        opt_in.assert_called_once()
        doc = tomlkit.parse((folder / session.config.CONFIG_NAME).read_text(encoding="utf-8")).unwrap()
        self.assertNotIn("session-lock", doc["clients"][0]["capabilities"])
        self.assertNotIn("screencopy", doc["clients"][0]["capabilities"])
        self.assertNotIn(window_preview.OPT_IN, doc["on-graphics-initialized"]["exec"]["env"])

    def test_nested_preview_requires_a_trusted_shell_rule(self):
        def no_rule(*args, env, **kwargs):
            path = Path(env["XDG_STATE_HOME"]) / session.config.APP_DIR / session.config.CONFIG_NAME
            path.parent.mkdir(parents=True)
            path.write_text("show-bar = false\n")

        with patch.object(session.subprocess, "run", side_effect=no_rule), \
                patch.object(session.session_tools, "enable") as enable, \
                self.assertRaisesRegex(session.config.JayError, "Quickshell"):
            session.preview_profile(self.private, {"PATH": os.defpath})
        enable.assert_not_called()
