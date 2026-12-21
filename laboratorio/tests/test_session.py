"""Only temporary directories and mocked launchers; never starts a real session."""
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
import session


class SessionPolicy(unittest.TestCase):
    def test_profile_flags_match_between_english_and_portuguese(self):
        for english, portuguese in [
            (["--doctor"], ["--diagnostico"]),
            (["--export", "layout", "--file", "a b", "--no-images"],
             ["--exportar", "layout", "--arquivo", "a b", "--sem-imagens"]),
            (["--inspect", "a b", "--with-personal-images"],
             ["--inspecionar", "a b", "--com-imagens-pessoais"]),
            (["--apply", "a b", "--keep-background"],
             ["--aplicar", "a b", "--sem-fundo"]),
            (["--undo-profile"], ["--desfazer-perfil"]),
            (["--list-profiles"], ["--listar-perfis"]),
        ]:
            with self.subTest(english=english):
                self.assertEqual(session.options(english), session.options(portuguese))

    def test_removed_jay_flags_are_rejected(self):
        for flag in ("--window", "--janela", "--session", "--sessao",
                     "--prepare", "--preparar", "--with-jay", "--com-jay",
                     "--skip-jay", "--sem-jay", "--thumbnails", "--miniaturas"):
            with self.subTest(flag=flag), patch.object(sys, "stderr", io.StringIO()), \
                    self.assertRaises(SystemExit) as result:
                session.options([flag])
            self.assertEqual(result.exception.code, 2)

    def test_help_lists_hyprland_and_profile_commands_in_both_languages(self):
        for lang, phrases in (
            ("pt_BR.UTF-8", ("Exporta o perfil atual em TOML.",
                              "Abre no Hyprland atual.",
                              "Verifica as ferramentas sem iniciar a sessão.")),
            ("C.UTF-8", ("Export the current profile as TOML.",
                          "Open on the current Hyprland desktop.",
                          "Check tools without starting a session.")),
        ):
            out = io.StringIO()
            with self.subTest(lang=lang), patch.dict(os.environ, {"LANG": lang}, clear=True), \
                    patch.object(sys, "argv", ["session.py", "--help"]), \
                    patch.object(sys, "stdout", out), self.assertRaises(SystemExit) as result:
                session.main()
            self.assertEqual(result.exception.code, 0)
            text = out.getvalue()
            for flag in ("--hyprland", "--doctor", "--diagnostico", "--export", "--exportar",
                         "--inspect", "--inspecionar", "--apply", "--aplicar",
                         "--undo-profile", "--desfazer-perfil",
                         "--list-profiles", "--listar-perfis"):
                self.assertIn(flag, text)
            for phrase in phrases:
                self.assertIn(phrase, text)
            for removed in ("--window", "--janela", "--session", "--sessao",
                            "--prepare", "--preparar", "--with-jay", "--com-jay"):
                self.assertNotIn(removed, text)

    def test_standalone_editor_clears_desktop_intent_even_when_inherited(self):
        inherited = dict(JAY_SHELL_SESSION="1", ANANTA_DESKTOP="1", ANANTA_SESSION_BACKEND="hyprland",
                         ANANTA_SESSION_ROLE="lab", ANANTA_COMPOSITOR_EXE="/usr/bin/Hyprland",
                         ANANTA_SESSION_PID="245", ANANTA_LAB_PIN="3:5:8", ANANTA_HARDWARE="1",
                         JAY_WINDOW_PREVIEWS="1")
        with patch.dict(os.environ, inherited, clear=True), patch.object(sys, "argv", ["session.py"]), \
                patch.object(session.binaries, "resolve",
                             side_effect=lambda name, **k: "/usr/bin/qs" if name == "qs" else None), \
                patch.object(session.binaries, "resolve_env_map", return_value={}), \
                patch.object(session.shutil, "which", return_value="/usr/bin/qs"), \
                patch.object(session.ananta_state, "migrate_legacy_state", return_value=False), \
                patch.object(os, "execvpe", side_effect=SystemExit(0)) as launch:
            with self.assertRaises(SystemExit):
                session.main()
        self.assertEqual(launch.call_args.args[0], "/usr/bin/qs")
        self.assertTrue(launch.call_args.args[1][-2:] == ["-n", "-p"]
                        or launch.call_args.args[1][1:3] == ["-n", "-p"])
        child = launch.call_args.args[2]
        self.assertFalse(inherited.keys() & child.keys())
        self.assertEqual(child["ANANTA_QS"], "/usr/bin/qs")
        self.assertEqual(child["PYTHONDONTWRITEBYTECODE"], "1")

    def test_hyprland_delegates_to_verified_session_identity(self):
        desktop = {"HOME": "/home/test", "ANANTA_SESSION_BACKEND": "hyprland",
                   "ANANTA_SESSION_ROLE": "attached", "ANANTA_DESKTOP": "1",
                   "ANANTA_COMPOSITOR_EXE": "/usr/bin/Hyprland"}
        def verified(source, executable):
            self.assertEqual(executable, "/usr/bin/Hyprland")
            return {**source, **desktop}
        with patch.dict(os.environ, {}, clear=True), \
                patch.object(sys, "argv", ["session.py", "--hyprland"]), \
                patch.object(session.binaries, "resolve",
                             side_effect=lambda name, **k: "/usr/bin/" + name
                             if name in ("qs", "Hyprland") else None), \
                patch.object(session.binaries, "resolve_env_map", return_value={}), \
                patch.object(session.shutil, "which", return_value="/usr/bin/qs"), \
                patch.object(session.session_identity, "desktop_environment", return_value={"HOME": "/home/test"}), \
                patch.object(session.session_identity, "hyprland_desktop",
                             side_effect=verified) as hyprland, \
                patch.object(session.session_identity, "recovery_lab", return_value=False), \
                patch.object(os, "execvpe", side_effect=SystemExit(0)) as launch:
            with self.assertRaises(SystemExit):
                session.main()
        hyprland.assert_called_once()
        self.assertEqual(hyprland.call_args.args[1], "/usr/bin/Hyprland")
        self.assertEqual(launch.call_args.args[0], "/usr/bin/qs")
        child = launch.call_args.args[2]
        for key, value in desktop.items():
            self.assertEqual(child[key], value)
        self.assertEqual(child["ANANTA_QS"], "/usr/bin/qs")

    def test_hyprland_rejects_inherited_jay_session_fail_closed(self):
        with patch.dict(os.environ, {"JAY_SHELL_SESSION": "1"}, clear=True), \
                patch.object(sys, "argv", ["session.py", "--hyprland"]), \
                patch.object(session.binaries, "resolve", return_value="/usr/bin/qs"), \
                patch.object(session.shutil, "which", return_value="/usr/bin/qs"), \
                patch.object(session.session_identity, "hyprland_desktop") as hyprland, \
                patch.object(os, "execvpe") as launch:
            with self.assertRaises(session.SessionError):
                session.main()
        hyprland.assert_not_called()
        launch.assert_not_called()

    def test_doctor_delegates_to_dependencies_without_starting_session(self):
        for flag in ("--doctor", "--diagnostico"):
            with self.subTest(flag=flag), patch.object(sys, "argv", ["session.py", flag]), \
                    patch.object(session.dependencies, "main", return_value=0) as diagnose, \
                    patch.object(session.binaries, "resolve", side_effect=AssertionError("qs lookup")), \
                    patch.object(os, "execvpe", side_effect=AssertionError("launch")):
                self.assertEqual(session.main(), 0)
            diagnose.assert_called_once_with([])

    def test_missing_quick_shell_is_a_session_error(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(sys, "argv", ["session.py"]), \
                patch.object(session.binaries, "resolve", return_value=None), \
                patch.object(session.shutil, "which", return_value=None), \
                patch.object(os, "execvpe") as launch:
            with self.assertRaisesRegex(session.SessionError, "Quickshell"):
                session.main()
        launch.assert_not_called()

    def test_profile_commands_forward_arguments_and_print_json(self):
        def run(argv, target, result):
            out = io.StringIO()
            with patch.object(sys, "argv", ["session.py", *argv]), \
                    patch.object(sys, "stdout", out), \
                    patch.object(session.profiles, target, return_value=result) as called, \
                    patch.object(os, "execvpe", side_effect=AssertionError("launch")):
                self.assertEqual(session.main(), 0)
            self.assertEqual(json.loads(out.getvalue()), result)
            self.assertEqual(out.getvalue(), json.dumps(result, ensure_ascii=False, indent=2) + "\n")
            return called

        called = run(["--export", "Meu Perfil", "--arquivo", "/tmp/a", "--sem-imagens"],
                     "export_profile", {"ok": True, "path": "/tmp/a"})
        called.assert_called_once_with("Meu Perfil", include_assets=False,
                                       include_personal_assets=False, target_path="/tmp/a")

        called = run(["--exportar", "Com imagens", "--com-imagens-pessoais"],
                     "export_profile", {"ok": True, "path": "/tmp/b"})
        called.assert_called_once_with("Com imagens", include_assets=True,
                                       include_personal_assets=True, target_path="")

        called = run(["--inspecionar", "perfil.toml", "--sem-fundo"],
                     "inspect_profile", {"ok": True, "name": "Perfil"})
        called.assert_called_once_with("perfil.toml", include_backdrop=False)

        called = run(["--apply", "perfil.toml", "--sem-fundo"],
                     "apply_profile", {"ok": True, "appliedJay": False})
        called.assert_called_once_with("perfil.toml", include_backdrop=False)

        called = run(["--desfazer-perfil"], "undo_profile", {"ok": True, "canUndo": False})
        called.assert_called_once_with()

        called = run(["--listar-perfis"], "list_profiles", {"ok": True, "items": []})
        called.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
