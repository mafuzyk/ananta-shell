"""Contract tests for laboratorio/desktop_launch.py and DesktopLaunch.js."""
from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1]
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))

import desktop_launch as dl

SCRIPT = LAB / "desktop_launch.py"
JS_HELPER = LAB / "DesktopLaunch.js"

LOLIFOX_EXEC = r'''sh -c '"/home/mafu/.local/opt/lolifox/Browser/start-lolifox" || ([ !  -x "/home/mafu/.local/opt/lolifox/Browser/start-lolifox" ] && "$(dirname "$*")"/Browser/start-lolifox)' dummy %k'''


def _base_env(home: Path, **extra: str) -> dict[str, str]:
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(home),
        "XDG_DATA_HOME": str(home / ".local/share"),
        "XDG_DATA_DIRS": str(home / "share"),
        "LC_ALL": "C.UTF-8",
        "LANG": "C.UTF-8",
        "MAFU_NESTED": "1",
    }
    env.update(extra)
    return env


def _wait_for(path: Path, timeout: float = 4.0) -> str:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists():
            text = path.read_text(encoding="utf-8")
            if text:
                return text
        time.sleep(0.02)
    raise AssertionError(f"timed out waiting for {path}")


class DesktopLaunchTests(unittest.TestCase):
    def test_export_link_and_missing_id_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            base = home/'.local/share/flatpak'
            share = base/'exports/share'
            target = base/'app/org.example.Game/x86_64/stable/version/export/share/applications/org.example.Game.desktop'
            target.parent.mkdir(parents=True)
            target.write_text('[Desktop Entry]\nType=Application\nExec=echo ok\n')
            link = share/'applications'/target.name
            link.parent.mkdir(parents=True)
            link.symlink_to(target)
            bad = home/'.local/share/applications/evil.desktop'
            bad.parent.mkdir()
            bad.symlink_to(target)
            env = _base_env(home, XDG_DATA_DIRS=str(share))
            self.assertIsNone(dl.find_desktop_file('evil', env))
            self.assertEqual(dl.find_desktop_file('org.example.Game', env), str(link))
            self.assertEqual(dl.read_desktop_entry(str(link)).get('exec'),'echo ok')
            for name, args, ok in [('missing',[],False),('missing',['--exec','echo ok'],True),('../evil',['--exec','echo ok'],False)]:
                run = subprocess.run([sys.executable,str(SCRIPT),'--dry-run','--id',name,*args],env=env,capture_output=True)
                self.assertEqual(run.returncode==0,ok,run.stderr)

    def test_exact_start_lolifox_exec_parses_without_splitting_shell_snippet(self):
        desktop = "/home/mafu/.local/share/applications/start-lolifox.desktop"
        snippet = (
            '"/home/mafu/.local/opt/lolifox/Browser/start-lolifox" || '
            '([ !  -x "/home/mafu/.local/opt/lolifox/Browser/start-lolifox" ] && '
            '"$(dirname "$*")"/Browser/start-lolifox)'
        )
        self.assertEqual(
            dl.parse_exec(LOLIFOX_EXEC, desktop_path=desktop),
            ["sh", "-c", snippet, "dummy", desktop],
        )

    def test_exec_actually_runs_synthetic_script_via_sh_c(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "start-synthetic"
            script.write_text("#!/bin/sh\nprintf 'ran\\n' > \"$OUT\"\n", encoding="utf-8")
            script.chmod(0o700)
            desktop = root / "start-synthetic.desktop"
            exec_line = (
                f'''sh -c '"{script}" || ([ !  -x "{script}" ] && '''
                f'''"$(dirname "$*")"/start-synthetic)' dummy %k'''
            )
            argv = dl.parse_exec(exec_line, desktop_path=str(desktop))
            self.assertEqual(argv[:2], ["sh", "-c"])
            self.assertEqual(argv[-2:], ["dummy", str(desktop)])
            marker = root / "marker"
            env = _base_env(root, OUT=str(marker))
            subprocess.run(argv, env=env, check=True)
            self.assertEqual(marker.read_text(encoding="utf-8"), "ran\n")

            # A shell snippet with an invalid field-code-looking %s stays
            # literal and executes normally.
            marker = root / "marker2"
            exec_line = (
                "sh -c 'printf \"%s\" \"$*\" > \"$OUT\"' dummy %k"
            )
            argv = dl.parse_exec(exec_line, desktop_path=str(desktop))
            env = _base_env(root, OUT=str(marker))
            subprocess.run(argv, env=env, check=True)
            self.assertEqual(marker.read_text(encoding="utf-8"), str(desktop))

    def test_quotes_escapes_and_field_codes(self):
        self.assertEqual(
            dl.parse_exec(r'"/opt/My App/bin" "say \"hi\"" "back\\slash"'),
            ["/opt/My App/bin", 'say "hi"', "back\\slash"],
        )
        self.assertEqual(
            dl.parse_exec(r'cmd "a\$b\`c"'),
            ["cmd", "a$b`c"],
        )
        self.assertEqual(
            dl.parse_exec(r"cmd 'a\nb'"),
            ["cmd", "a\\nb"],
        )
        self.assertEqual(
            dl.parse_exec(r"cmd a\ b"),
            ["cmd", "a b"],
        )
        self.assertEqual(dl.parse_exec('cmd "" \'\' end'), ["cmd", "", "", "end"])

        self.assertEqual(
            dl.parse_exec(
                "app %% %i %c %k %f %F %u %U %d %D %n %N %v %m",
                desktop_path="/tmp/a.desktop", name="My App", icon="my-icon",
            ),
            ["app", "%", "--icon", "my-icon", "My App", "/tmp/a.desktop"],
        )
        self.assertEqual(
            dl.parse_exec("app %f %F %u %U %d %D %n %N %v %m"),
            ["app"],
        )
        self.assertEqual(
            dl.parse_exec("app %k %c %i"),
            ["app"],
        )
        self.assertEqual(
            dl.parse_exec(
                "app --file=%f --name=%c --icon=%i --key=%k --pct=100%% --s=%s",
                desktop_path="/tmp/a.desktop", name="My App", icon="my-icon",
            ),
            [
                "app", "--file=", "--name=My App", "--icon=my-icon",
                "--key=/tmp/a.desktop", "--pct=100%", "--s=%s",
            ],
        )
        self.assertEqual(
            dl.parse_exec(r"sh -c 'printf %s %z' dummy"),
            ["sh", "-c", "printf %s %z", "dummy"],
        )
        for bad in (
            "", "   ", "cmd 'unclosed", 'cmd "unclosed', r'cmd "a\"',
            "cmd \\", "cmd\x00x", "%f %U %n",
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                dl.parse_exec(bad)

    def test_read_desktop_entry_parses_and_unescapes_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "entry.desktop"
            path.write_text(
                "[Desktop Entry]\n"
                "Name=My\\sApp\\\\X\n"
                "Exec=cmd\\sarg\\targ\\rline\\nnext\n"
                "Path=/tmp/with\\sspace\n"
                "Terminal=true\n"
                "Icon=ic\\n\n"
                "\n"
                "[Desktop Action Extra]\n"
                "Name=Ignored\n"
                "Exec=ignored\n",
                encoding="utf-8",
            )
            entry = dl.read_desktop_entry(path)
            self.assertEqual(entry["Name"], "My App\\X")
            self.assertEqual(entry["Exec"], "cmd arg\targ\rline\nnext")
            self.assertEqual(entry["Path"], "/tmp/with space")
            self.assertIs(entry["Terminal"], True)
            self.assertEqual(entry["Icon"], "ic\n")
            self.assertIs(entry["terminal"], True)
            self.assertEqual(entry["exec"], entry["Exec"])

            path.write_text("[Desktop Entry]\nName=Only\n", encoding="utf-8")
            entry = dl.read_desktop_entry(path)
            self.assertEqual(entry["exec"], "")
            self.assertEqual(entry["path"], "")
            self.assertIs(entry["terminal"], False)
            self.assertEqual(entry["icon"], "")

    def test_find_desktop_file_supports_ids_subdirectories_and_data_dirs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            data = home / ".local/share"
            apps = data / "applications"
            (apps / "kde").mkdir(parents=True)
            (apps / "kde/foo.desktop").write_text("[Desktop Entry]\nName=KdeFoo\n", encoding="utf-8")
            (apps / "kde/foo-bar.desktop").write_text("[Desktop Entry]\nName=KdeFooBar\n", encoding="utf-8")
            (apps / "vendor/app").mkdir(parents=True)
            (apps / "vendor/app/name.desktop").write_text("[Desktop Entry]\nName=Vendor\n", encoding="utf-8")
            (apps / "literal-id.desktop").write_text("[Desktop Entry]\nName=Literal\n", encoding="utf-8")
            (apps / "literal").mkdir()
            (apps / "literal/id.desktop").write_text("[Desktop Entry]\nName=Nested\n", encoding="utf-8")
            sysapps = root / "sys" / "applications"
            sysapps.mkdir(parents=True)
            (sysapps / "system-app.desktop").write_text("[Desktop Entry]\nName=System\n", encoding="utf-8")
            env = {
                "HOME": str(home),
                "XDG_DATA_HOME": str(data),
                "XDG_DATA_DIRS": str(root / "sys"),
            }
            self.assertEqual(dl.find_desktop_file("kde-foo", env), str(apps / "kde/foo.desktop"))
            self.assertEqual(dl.find_desktop_file("kde-foo.desktop", env), str(apps / "kde/foo.desktop"))
            self.assertEqual(dl.find_desktop_file("kde-foo-bar", env), str(apps / "kde/foo-bar.desktop"))
            self.assertEqual(dl.find_desktop_file("vendor-app-name", env), str(apps / "vendor/app/name.desktop"))
            self.assertEqual(dl.find_desktop_file("literal-id", env), str(apps / "literal-id.desktop"))
            self.assertEqual(dl.find_desktop_file("literal-id", env), str(apps / "literal-id.desktop"))
            self.assertEqual(dl.find_desktop_file("system-app", env), str(sysapps / "system-app.desktop"))
            self.assertIsNone(dl.find_desktop_file("does-not-exist", env))
            # A symlink escaping the applications directory is refused.
            outside = root / "outside.desktop"
            outside.write_text("[Desktop Entry]\nName=Evil\n", encoding="utf-8")
            (apps / "escape.desktop").symlink_to(outside)
            self.assertIsNone(dl.find_desktop_file("escape", env))
            for bad in ("../evil", "/etc/passwd", "a\x00b", "", "foo/../bar", "./x"):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    dl.find_desktop_file(bad, env)

    def test_wrap_terminal_prefers_custom_and_uses_wezterm_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            bindir = Path(tmp) / "bin"
            bindir.mkdir()

            def executable(name: str, mode: int = 0o700) -> Path:
                path = bindir / name
                path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                path.chmod(mode)
                return path

            env = {"PATH": str(bindir)}
            self.assertEqual(dl.wrap_terminal(["echo", "hi"], env=env), ["echo", "hi"])
            wezterm = executable("wezterm")
            self.assertEqual(
                dl.wrap_terminal(["echo", "hi"], env=env),
                [str(wezterm), "start", "--", "echo", "hi"],
            )
            custom = executable("mytty")
            self.assertEqual(
                dl.wrap_terminal(["echo", "hi"], terminal_cmd=str(custom), env=env),
                [str(custom), "-e", "echo", "hi"],
            )
            not_executable = executable("badterm", 0o600)
            self.assertEqual(
                dl.wrap_terminal(["echo", "hi"], terminal_cmd=str(not_executable), env=env),
                [str(wezterm), "start", "--", "echo", "hi"],
            )
            foot = executable("foot")
            self.assertEqual(
                dl.wrap_terminal(["echo", "hi"], env=env),
                [str(foot), "-e", "echo", "hi"],
            )
            koral = executable("koral")
            self.assertEqual(
                dl.wrap_terminal(["echo", "hi"], env=env),
                [str(koral), "-e", "echo", "hi"],
            )

    def test_launch_env_skips_sandboxes_and_preserves_existing_values(self):
        detected = {
            "QT_QPA_PLATFORMTHEME": "kde",
            "KDE_SESSION_VERSION": "6",
            "XDG_MENU_PREFIX": "plasma-",
            "QT_QPA_PLATFORM": "wayland;xcb",
        }
        with patch.object(dl, "_detect_theme_env", return_value=detected):
            source = {"HOME": "/home/test", "PATH": "/usr/bin"}
            result = dl.launch_env(source)
            self.assertIsNot(result, source)
            self.assertEqual(source, {"HOME": "/home/test", "PATH": "/usr/bin"})
            self.assertEqual(result, {**source, **detected})

            preserve = {
                "HOME": "/home/test",
                "QT_QPA_PLATFORMTHEME": "qt6ct",
                "XDG_MENU_PREFIX": "",
            }
            result = dl.launch_env(preserve)
            self.assertEqual(result["QT_QPA_PLATFORMTHEME"], "qt6ct")
            self.assertEqual(result["XDG_MENU_PREFIX"], "")
            self.assertEqual(result["KDE_SESSION_VERSION"], "6")
            self.assertEqual(result["QT_QPA_PLATFORM"], "wayland;xcb")

        for key in ("MAFU_NESTED", "ANANTA_GUEST"):
            with self.subTest(key=key):
                with patch.object(dl, "_detect_theme_env", side_effect=AssertionError("must skip")):
                    source = {"HOME": "/home/test", key: "1"}
                    result = dl.launch_env(source)
                    self.assertEqual(result, source)
                    self.assertIsNot(result, source)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plugin = root / "plugins"
            plugin.mkdir()
            menus = root / "menus"
            menus.mkdir()
            menu = menus / "plasma-applications.menu"
            menu.write_text("<Menu/>", encoding="utf-8")
            with patch.object(dl, "QT6_PLATFORMTHEME_DIRS", (str(plugin),)), \
                    patch.object(dl, "XDG_MENU_PATHS", (str(menu),)):
                (plugin / "KDEPlasmaPlatformTheme6.so").write_text("kde", encoding="utf-8")
                self.assertEqual(
                    dl._fallback_theme_env(),
                    {
                        "QT_QPA_PLATFORMTHEME": "kde",
                        "KDE_SESSION_VERSION": "6",
                        "XDG_MENU_PREFIX": "plasma-",
                        "QT_QPA_PLATFORM": "wayland;xcb",
                    },
                )
                (plugin / "KDEPlasmaPlatformTheme6.so").unlink()
                (plugin / "libqt6ct.so").write_text("qt6ct", encoding="utf-8")
                with patch.object(dl, "XDG_MENU_PATHS", ()):
                    self.assertEqual(
                        dl._fallback_theme_env(),
                        {"QT_QPA_PLATFORMTHEME": "qt6ct", "QT_QPA_PLATFORM": "wayland;xcb"},
                    )

    def test_cli_dry_run_path_and_traversal_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            data = home / ".local/share"
            apps = data / "applications"
            apps.mkdir(parents=True)
            workdir = root / "work dir"
            workdir.mkdir()
            desktop = apps / "start-demo.desktop"
            desktop.write_text(
                "[Desktop Entry]\n"
                "Name=Demo App\n"
                "Icon=demo-icon\n"
                "Path=" + str(workdir) + "\n"
                "Terminal=false\n"
                "Exec=sh -c 'printf \"%s\" \"$*\" > \"$OUT\"' dummy %k\n",
                encoding="utf-8",
            )
            env = _base_env(home)
            env["XDG_DATA_HOME"] = str(data)
            dry = subprocess.run(
                [sys.executable, "-ISB", str(SCRIPT), "--id", "start-demo", "--dry-run"],
                env=env, capture_output=True, text=True, check=True,
            )
            payload = json.loads(dry.stdout)
            desktop_path = dl.find_desktop_file("start-demo", env)
            self.assertEqual(desktop_path, str(desktop))
            self.assertEqual(
                payload["argv"],
                ["sh", "-c", f'printf "%s" "$*" > "$OUT"', "dummy", desktop_path],
            )
            self.assertEqual(payload["cwd"], str(workdir))
            self.assertEqual(payload["env_added"], {})

            # Missing working directory falls back to HOME.
            missing = subprocess.run(
                [sys.executable, "-ISB", str(SCRIPT), "--id", "start-demo",
                 "--workdir", str(root / "missing"), "--dry-run"],
                env=env, capture_output=True, text=True, check=True,
            )
            self.assertEqual(json.loads(missing.stdout)["cwd"], str(home))

            # Terminal=true wraps through the available terminal.
            bindir = root / "bin"
            bindir.mkdir()
            wezterm = bindir / "wezterm"
            wezterm.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            wezterm.chmod(0o700)
            terminal_desktop = apps / "in-terminal.desktop"
            terminal_desktop.write_text(
                "[Desktop Entry]\nName=Term\nExec=echo hello\nTerminal=true\n",
                encoding="utf-8",
            )
            term_env = dict(env, PATH=str(bindir))
            wrapped = subprocess.run(
                [sys.executable, "-ISB", str(SCRIPT), "--id", "in-terminal", "--dry-run"],
                env=term_env, capture_output=True, text=True, check=True,
            )
            self.assertEqual(
                json.loads(wrapped.stdout)["argv"],
                [str(wezterm), "start", "--", "echo", "hello"],
            )

            # Actual launch uses Path= as cwd, expands %k, and runs sh -c.
            marker = root / "marker"
            launch_env = dict(env, OUT=str(marker))
            launched = subprocess.run(
                [sys.executable, "-ISB", str(SCRIPT), "--id", "start-demo"],
                env=launch_env, capture_output=True, text=True, check=True,
            )
            self.assertEqual(launched.returncode, 0)
            self.assertEqual(_wait_for(marker), desktop_path)

            # Traversal IDs are rejected before any process starts.
            for bad in ("../evil", "/etc/passwd"):
                with self.subTest(bad=bad):
                    bad_run = subprocess.run(
                        [sys.executable, "-ISB", str(SCRIPT), "--id", bad, "--dry-run"],
                        env=env, capture_output=True, text=True,
                    )
                    self.assertNotEqual(bad_run.returncode, 0)
            with patch.dict(os.environ, env, clear=True), \
                    patch.object(dl.subprocess, "Popen") as popen, \
                    contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertNotEqual(dl.main(["--id", "a\x00b", "--dry-run"]), 0)
                popen.assert_not_called()

    def test_desktop_launch_js_logic_in_node_vm(self):
        node = shutil.which("node") or "/usr/bin/node"
        if not os.path.exists(node):
            self.skipTest("node unavailable")
        script = """
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(SCRIPT_PATH, "utf8");
const sandbox = {};
vm.runInNewContext(source, sandbox, {filename: "DesktopLaunch.js"});
const D = sandbox;
const base = {execString: "firefox %u", command: ["firefox", "%u"],
              runInTerminal: false, workingDirectory: ""};
const out = {
  needsNull: D.needsHelper(null, "kde"),
  needsPlain: D.needsHelper(base, "kde"),
  needsSingleQuote: D.needsHelper(Object.assign({}, base,
      {execString: "sh -c 'echo hi'"}), "kde"),
  needsK: D.needsHelper(Object.assign({}, base, {execString: "app %k"}), "kde"),
  needsI: D.needsHelper(Object.assign({}, base, {execString: "app %i"}), "kde"),
  needsC: D.needsHelper(Object.assign({}, base, {execString: "app %c"}), "kde"),
  needsTerminal: D.needsHelper(Object.assign({}, base, {runInTerminal: true}), "kde"),
  needsWorkdir: D.needsHelper(Object.assign({}, base,
      {workingDirectory: "/tmp"}), "kde"),
  needsEmptyCommand: D.needsHelper({execString: "firefox %u", command: [],
      runInTerminal: false, workingDirectory: ""}, "kde"),
  needsMissingCommand: D.needsHelper({execString: "firefox %u"}, "kde"),
  needsNoTheme: D.needsHelper(base, ""),
  needsUndefinedTheme: D.needsHelper(base, undefined),
  needsEmptyExec: D.needsHelper({execString: "", command: ["x"]}, ""),
  fullArgs: D.helperArgs("python3", "/app/desktop_launch.py", {
      id: "start-lolifox.desktop",
      execString: "sh -c 'x'",
      workingDirectory: "/tmp/w",
      name: "Demo",
      icon: "demo",
      runInTerminal: true
  }, "/usr/bin/koral"),
  minimalArgs: D.helperArgs("python3", "/app/desktop_launch.py",
      {id: "foo.desktop", command: ["foo"]}, "")
};
console.log(JSON.stringify(out));
""".replace("SCRIPT_PATH", json.dumps(str(JS_HELPER)))
        result = subprocess.run(
            [node, "-e", script], capture_output=True, text=True, check=True,
        )
        data = json.loads(result.stdout)
        self.assertEqual(data["needsNull"], False)
        self.assertEqual(data["needsPlain"], False)
        for key in (
            "needsSingleQuote", "needsK", "needsI", "needsC", "needsTerminal",
            "needsWorkdir", "needsEmptyCommand", "needsMissingCommand",
            "needsNoTheme", "needsUndefinedTheme",
        ):
            with self.subTest(key=key):
                self.assertIs(data[key], True)
        self.assertIs(data["needsEmptyExec"], False)
        self.assertEqual(
            data["fullArgs"],
            [
                "python3", "-ISB", "/app/desktop_launch.py",
                "--id", "start-lolifox.desktop",
                "--exec", "sh -c 'x'",
                "--workdir", "/tmp/w",
                "--name", "Demo",
                "--icon", "demo",
                "--terminal",
                "--terminal-cmd", "/usr/bin/koral",
            ],
        )
        self.assertEqual(
            data["minimalArgs"],
            ["python3", "-ISB", "/app/desktop_launch.py", "--id", "foo.desktop"],
        )


if __name__ == "__main__":
    unittest.main()
