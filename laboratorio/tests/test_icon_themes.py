#!/usr/bin/env python3
"""Synthetic contract tests for icon_themes.py.

Only temporary /tmp fixture trees and mocked identities are used; no real
session, real HOME, real icon directories, image decoding, network, GUI or IPC.
Run from laboratorio/:
    env -i HOME=/nonexistent PATH=/usr/bin:/bin LC_ALL=C.UTF-8 MAFU_NESTED=1 \
        python3 -B tests/test_icon_themes.py
"""
from __future__ import annotations

import ast
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parent.parent
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))

import app_icons  # noqa: E402
import icon_themes as app  # noqa: E402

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
BLOCKED_ENV = {
    "MAFU_NESTED": "1", "HOME": "/nonexistent",
    "PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8",
}
RESULT_KEYS = ["ok", "reason", "icons", "cursors", "paths"]


def make_index(*, name=None, dirs=(), scaled=(), sections=None,
               inherits=None, hidden=False, extra=()):
    lines = ["[Icon Theme]"]
    if name is not None:
        lines.append("Name=" + name)
    if dirs:
        lines.append("Directories=" + ",".join(dirs))
    if scaled:
        lines.append("ScaledDirectories=" + ",".join(scaled))
    if inherits is not None:
        lines.append("Inherits=" + inherits)
    if hidden:
        lines.append("Hidden=true")
    lines.extend(extra)
    for rel, values in (sections or {}).items():
        lines.append("")
        lines.append("[" + rel + "]")
        for key, value in values.items():
            lines.append(f"{key}={value}")
    return "\n".join(lines) + "\n"


class Fixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="icon-themes-test-", dir="/tmp")
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(os.path.realpath(self._tmp.name))
        self.sysroot = self.base / "sys"
        self.home = self.base / "home"
        self.outside = self.base / "outside"
        for directory in (self.sysroot, self.home, self.outside):
            directory.mkdir()

    def put(self, path: Path, data=b"") -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, str):
            data = data.encode("utf-8")
        path.write_bytes(data)
        return path

    def theme(self, root: Path, tid: str, *, name=None, dirs=(), scaled=(),
              sections=None, inherits=None, hidden=False, raw=None,
              extra=()) -> Path:
        folder = root / tid
        folder.mkdir(parents=True, exist_ok=True)
        if raw is None:
            raw = make_index(name=name, dirs=dirs, scaled=scaled,
                             sections=sections, inherits=inherits,
                             hidden=hidden, extra=extra)
        self.put(folder / "index.theme", raw)
        return folder

    def simple_theme(self, root: Path, tid: str, *, name=None, size=48,
                     rel="48x48/apps", files=(), cursors=False,
                     inherits=None, hidden=False) -> Path:
        folder = self.theme(
            root, tid, name=name if name is not None else tid,
            dirs=[rel],
            sections={rel: {"Size": size, "Context": "Applications"}},
            inherits=inherits, hidden=hidden)
        for filename in files:
            self.put(folder / rel / filename)
        if cursors:
            self.put(folder / "cursors" / "left_ptr")
        return folder

    def run_main(self, payload, *, env=None, argv=None, roots=None, home_roots=None):
        stream = io.BytesIO(payload) if isinstance(payload, bytes) else io.StringIO(payload)
        output = io.StringIO()
        code = app.main(
            [] if argv is None else argv,
            stdin=stream, stdout=output,
            env=BLOCKED_ENV if env is None else env,
            system_roots=[self.sysroot] if roots is None else roots,
            home_roots=home_roots,
        )
        text = output.getvalue()
        self.assertTrue(text.endswith("\n"), repr(text))
        lines = text.splitlines()
        self.assertEqual(len(lines), 1, repr(text))
        return code, json.loads(lines[0]), text


class RequestAndCliContract(Fixture):
    def test_list_has_exact_shape_compact_line_and_empty_paths(self):
        self.simple_theme(self.sysroot, "alpha", name="Alpha", files=("alpha.png",),
                          cursors=True)
        code, result, _ = self.run_main('{"action":"list"}\n', env=BLOCKED_ENV)
        self.assertEqual(code, 0)
        self.assertEqual(list(result), RESULT_KEYS)
        self.assertIs(result["ok"], True)
        self.assertEqual(result["reason"], "")
        self.assertEqual(result["icons"], [{"id": "alpha", "name": "Alpha"}])
        self.assertEqual(result["cursors"], [{"id": "alpha", "name": "Alpha"}])
        self.assertEqual(result["paths"], {})
        self.assertEqual(list(result["icons"][0]), ["id", "name"])

    def test_resolve_returns_only_resolved_paths_and_empty_catalog(self):
        self.simple_theme(self.sysroot, "alpha", files=("known.png",))
        code, result, _ = self.run_main(json.dumps({
            "action": "resolve", "theme": "alpha",
            "names": ["known", "absent"], "size": 48,
        }) + "\n")
        self.assertEqual(code, 0)
        self.assertEqual(list(result), RESULT_KEYS)
        self.assertTrue(result["ok"])
        self.assertEqual(result["icons"], [])
        self.assertEqual(result["cursors"], [])
        self.assertEqual(result["paths"], {
            "known": str(self.sysroot / "alpha" / "48x48/apps/known.png")})
        # Omitted size uses the documented default of 48.
        code, result, _ = self.run_main(json.dumps({
            "action": "resolve", "theme": "alpha", "names": ["known"],
        }) + "\n")
        self.assertEqual((code, result["paths"]), (0, {
            "known": str(self.sysroot / "alpha" / "48x48/apps/known.png")}))

    def test_usage_and_malformed_inputs_fail_closed(self):
        class MustNotRead:
            def read(self, _size):
                raise AssertionError("stdin must not be read for invalid argv")

        output = io.StringIO()
        code = app.main(["extra"], stdin=MustNotRead(), stdout=output,
                        env=BLOCKED_ENV, system_roots=[self.sysroot])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(output.getvalue()), app._failure("usage"))

        malformed = [
            "", "\n", "   \n", "{", "[]", "null", "1", '"text"',
            '{"action":"list"}\n{"action":"list"}\n',
            '{"action":"list"}\r{"action":"list"}\r',
            '{"action":"list","x":NaN}\n',
            '{"action":"list","x":Infinity}\n',
            '{"action":"list","extra":1}\n',
            '{"action":"bogus"}\n',
            "{}",
            b"\xff\xfe\n",
            (" " * (app.MAX_INPUT_BYTES + 1)),
            ('{"action":"list","x":"' + "a" * app.MAX_INPUT_BYTES + '"}\n'),
        ]
        for payload in malformed:
            with self.subTest(payload=repr(payload)[:80]):
                code, result, _ = self.run_main(payload)
                self.assertEqual(code, 1)
                self.assertEqual(result, app._failure("bad-request"))

    def test_valid_trailing_crlf_and_non_object_requests(self):
        self.simple_theme(self.sysroot, "alpha", files=("a.png",))
        code, result, _ = self.run_main(b'{"action":"list"}\r\n')
        self.assertEqual((code, result["ok"]), (0, True))
        for payload in ("null\n", "[]\n", '"x"\n', "42\n", "true\n"):
            code, result, _ = self.run_main(payload)
            self.assertEqual((code, result), (1, app._failure("bad-request")))

    def test_limits_and_identifier_validation(self):
        self.simple_theme(self.sysroot, "alpha", files=("alpha.png",))
        roots = [self.sysroot]
        too_many = {"action": "resolve", "theme": "alpha",
                    "names": [f"n{i}" for i in range(app.MAX_NAMES + 1)],
                    "size": 48}
        self.assertEqual(app.execute(too_many, BLOCKED_ENV, system_roots=roots),
                         app._failure("too-many-names"))
        maximum = {"action": "resolve", "theme": "alpha",
                   "names": [f"n{i}" for i in range(app.MAX_NAMES)],
                   "size": 48}
        result = app.execute(maximum, BLOCKED_ENV, system_roots=roots)
        self.assertTrue(result["ok"])
        self.assertEqual(result["paths"], {})

        bad_names = ["../secret", "dir/file", "dir\\file", "..", ".",
                     ".hidden", "", "a..b", "a\x00b", "a\nb", "a b",
                     "a" * (app.MAX_IDENT_CHARS + 1), 7, None, ["x"], "café"]
        for name in bad_names:
            with self.subTest(name=name):
                request = {"action": "resolve", "theme": "alpha",
                           "names": ["alpha", name], "size": 48}
                self.assertEqual(
                    app.execute(request, BLOCKED_ENV, system_roots=roots),
                    app._failure("invalid-name"))

        bad_themes = ["../alpha", "dir/alpha", "dir\\alpha", "..", ".",
                      ".hidden", "", "a..b", "a\x00b",
                      "a" * (app.MAX_IDENT_CHARS + 1)]
        for theme in bad_themes:
            with self.subTest(theme=theme):
                request = {"action": "resolve", "theme": theme,
                           "names": ["alpha"], "size": 48}
                self.assertEqual(
                    app.execute(request, BLOCKED_ENV, system_roots=roots),
                    app._failure("invalid-theme"))

        missing = {"action": "resolve", "theme": "Absent",
                   "names": ["alpha"], "size": 48}
        self.assertEqual(app.execute(missing, BLOCKED_ENV, system_roots=roots),
                         app._failure("theme-not-found"))

        bad_sizes = [0, -1, app.MAX_ICON_SIZE + 1, True, False,
                     "48", 48.0, None, [48]]
        for size in bad_sizes:
            with self.subTest(size=size):
                request = {"action": "resolve", "theme": "alpha",
                           "names": ["alpha"], "size": size}
                self.assertEqual(
                    app.execute(request, BLOCKED_ENV, system_roots=roots),
                    app._failure("bad-request"))

        bad_requests = [
            None, [], "list",
            {"action": "resolve", "theme": "alpha", "names": "alpha"},
            {"action": "resolve", "theme": "alpha", "names": ["alpha"], "extra": 1},
            {"action": "resolve", "names": ["alpha"]},
            {"action": "resolve", "theme": 5, "names": ["alpha"]},
            {"action": "resolve", "theme": "alpha"},
            {"action": "list", "names": []},
            {"action": ["list"]},
        ]
        for request in bad_requests:
            with self.subTest(request=request):
                self.assertEqual(
                    app.execute(request, BLOCKED_ENV, system_roots=roots),
                    app._failure("bad-request"))

    def test_process_line_accepts_bytes_and_rejects_oversized(self):
        self.simple_theme(self.sysroot, "alpha", files=("alpha.png",))
        result = app.process_line(b'{"action":"list"}\r\n', BLOCKED_ENV,
                                  system_roots=[self.sysroot])
        self.assertTrue(result["ok"])
        self.assertEqual(app.process_line(b"\xff", BLOCKED_ENV,
                                          system_roots=[self.sysroot]),
                         app._failure("bad-request"))
        self.assertEqual(app.process_line(b" " * (app.MAX_INPUT_BYTES + 1),
                                          BLOCKED_ENV,
                                          system_roots=[self.sysroot]),
                         app._failure("bad-request"))
        self.assertEqual(app.process_line(b"{" + b" " * (app.MAX_INPUT_BYTES),
                                          BLOCKED_ENV,
                                          system_roots=[self.sysroot]),
                         app._failure("bad-request"))
        self.assertEqual(app.main([], stdin=io.StringIO("x" * (app.MAX_INPUT_BYTES + 1)),
                                  stdout=io.StringIO(), env=BLOCKED_ENV,
                                  system_roots=[self.sysroot]),
                         1)

    def test_main_catches_internal_error_and_write_failure(self):
        with patch.object(app, "process_line", side_effect=RuntimeError("boom")):
            code, result, _ = self.run_main('{"action":"list"}\n')
        self.assertEqual((code, result), (1, app._failure("error")))

        class BrokenOutput:
            def write(self, _text):
                raise BrokenPipeError()

        code = app.main([], stdin=io.StringIO('{"action":"list"}\n'),
                        stdout=BrokenOutput(), env=BLOCKED_ENV,
                        system_roots=[self.sysroot])
        self.assertEqual(code, 1)

    def test_real_cli_rejects_invalid_input_without_touching_roots(self):
        proc = subprocess.run(
            [sys.executable, "-ISB", "icon_themes.py"],
            cwd=str(LAB), input=b"not json\n", stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, env=dict(BLOCKED_ENV), timeout=15,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stderr, b"")
        lines = proc.stdout.decode("utf-8").splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0]), app._failure("bad-request"))

        proc = subprocess.run(
            [sys.executable, "-ISB", "icon_themes.py", "extra"],
            cwd=str(LAB), input=b'{"action":"list"}\n', stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, env=dict(BLOCKED_ENV), timeout=15,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stderr, b"")
        lines = proc.stdout.decode("utf-8").splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0]), app._failure("usage"))


class CatalogAndSessionGate(Fixture):
    def test_catalog_lists_real_icons_and_cursors_with_friendly_names(self):
        # Theme with icons and cursors (alias symlink included).
        alpha = self.simple_theme(self.sysroot, "alpha", name="Alpha Friendly",
                                 files=("alpha.png",), cursors=True)
        os.symlink("left_ptr", alpha / "cursors" / "default")

        # Icon theme with cleaned Name and arbitrary context path.
        self.theme(self.sysroot, "beta", name="  Beta\t  Theme  ",
                   dirs=["Applications/48"],
                   sections={"Applications/48": {"Size": 48, "Context": "Applications"}})
        self.put(self.sysroot / "beta" / "Applications/48/beta.png")

        # Cursor-only theme.
        gamma = self.theme(self.sysroot, "gamma", name="Gamma Cursors")
        self.put(gamma / "cursors" / "left_ptr")
        os.symlink("left_ptr", gamma / "cursors" / "pointer")

        # Metadata-only valid theme belongs to icons, not cursors.
        self.theme(self.sysroot, "minimal", name="Minimal Theme")

        # Hidden theme is not listed, even with assets.
        self.simple_theme(self.sysroot, "hidden", name="Hidden", files=("h.png",),
                          cursors=True, hidden=True)

        # Invalid UTF-8, oversized index.theme, duplicate keys, no [Icon Theme],
        # and missing index.theme are ignored completely.
        self.theme(self.sysroot, "badutf", raw=b"[Icon Theme]\nName=Bad\xff\n")
        self.theme(self.sysroot, "big", raw=b"[Icon Theme]\nName=Big\n" +
                   b"#" * (app.MAX_INDEX_BYTES + 1))
        self.theme(self.sysroot, "dupe", raw="[Icon Theme]\nName=One\nName=Two\n")
        self.theme(self.sysroot, "nosection", raw="Name=No Section\n")
        noindex = self.sysroot / "noindex"
        (noindex / "48x48/apps").mkdir(parents=True)
        self.put(noindex / "48x48/apps/no.png")
        (self.sysroot / ".dot").mkdir()
        self.put(self.sysroot / ".dot/index.theme", "[Icon Theme]\nName=Dot\n")

        # Escaping theme symlink is not followed into the catalog.
        escaped = self.outside / "escaped-theme"
        escaped.mkdir()
        self.put(escaped / "index.theme", "[Icon Theme]\nName=Escaped\n")
        os.symlink(escaped, self.sysroot / "escape")

        # Cursor themes whose only cursor is an escaping symlink are not listed
        # as cursors; valid icon dir keeps this theme in icons.
        badcursor = self.simple_theme(self.sysroot, "badcursor", name="Bad Cursor",
                                      files=("ok.png",))
        (badcursor / "cursors").mkdir()
        self.put(self.outside / "outside-cursor")
        os.symlink(self.outside / "outside-cursor",
                   badcursor / "cursors" / "left_ptr")
        # A cursor-only theme with no valid local cursor belongs to neither
        # catalog list (and must not fall into icons just because dirs=[]).
        badcursoronly = self.theme(self.sysroot, "badcursoronly",
                                   name="Bad Cursor Only")
        (badcursoronly / "cursors").mkdir()
        os.symlink(self.outside / "outside-cursor",
                   badcursoronly / "cursors" / "left_ptr")

        result = app.list_catalog(BLOCKED_ENV, system_roots=[self.sysroot],
                                  home_roots=[self.home])
        self.assertEqual(list(result), RESULT_KEYS)
        self.assertEqual(result["ok"], True)
        self.assertEqual(result["reason"], "")
        self.assertEqual(result["paths"], {})
        self.assertEqual(result["icons"], [
            {"id": "alpha", "name": "Alpha Friendly"},
            {"id": "badcursor", "name": "Bad Cursor"},
            {"id": "beta", "name": "Beta Theme"},
            {"id": "minimal", "name": "Minimal Theme"},
        ])
        self.assertEqual(result["cursors"], [
            {"id": "alpha", "name": "Alpha Friendly"},
            {"id": "gamma", "name": "Gamma Cursors"},
        ])
        for entry in result["icons"] + result["cursors"]:
            self.assertEqual(list(entry), ["id", "name"])

    def test_name_fallback_and_truncation_and_long_theme_id(self):
        self.theme(self.sysroot, "fallback", name="")
        long_name = "N" * (app.MAX_THEME_NAME_CHARS + 20)
        self.theme(self.sysroot, "longname", name="  " + long_name + "  ")
        result = app.list_catalog(BLOCKED_ENV, system_roots=[self.sysroot])
        names = {entry["id"]: entry["name"] for entry in result["icons"]}
        self.assertEqual(names["fallback"], "fallback")
        self.assertEqual(names["longname"], "N" * app.MAX_THEME_NAME_CHARS)

        long_id = "T" + "a" * (app.MAX_IDENT_CHARS - 1)
        self.theme(self.sysroot, long_id, name="Long Id")
        too_long = "T" + "a" * app.MAX_IDENT_CHARS
        self.theme(self.sysroot, too_long, name="Too Long")
        result = app.list_catalog(BLOCKED_ENV, system_roots=[self.sysroot])
        self.assertIn({"id": long_id, "name": "Long Id"}, result["icons"])
        self.assertNotIn(too_long, [entry["id"] for entry in result["icons"]])

    def test_home_roots_are_ignored_outside_verified_real_session(self):
        self.simple_theme(self.sysroot, "sys-theme", name="System", files=("s.png",),
                          cursors=True)
        h1 = self.base / "h1"
        h2 = self.base / "h2"
        self.simple_theme(h1, "home-theme", name="Home", files=("h.png",))
        self.simple_theme(h2, "local-theme", name="Local", files=("l.png",),
                          cursors=True)
        blocked_cases = [
            BLOCKED_ENV,
            {},
            {"HOME": str(self.home)},
            dict(JAY_ENV, MAFU_NESTED="1"),
            dict(JAY_ENV, MAFU_NESTED=""),
            dict(JAY_ENV, WAYLAND_SOCKET="7"),
            dict(JAY_ENV, WAYLAND_SOCKET=""),
            dict(JAY_ENV, ANANTA_SESSION_ROLE="editor"),
            dict(JAY_ENV, ANANTA_SESSION_ROLE="lab"),
            dict(JAY_ENV, ANANTA_SESSION_ROLE="attached"),
            dict(JAY_ENV, ANANTA_SESSION_BACKEND="hyprland"),
            dict(HYPR_ENV, MAFU_NESTED="1"),
            dict(HYPR_ENV, WAYLAND_SOCKET="3"),
            dict(HYPR_ENV, ANANTA_SESSION_ROLE="editor"),
            dict(HYPR_ENV, ANANTA_SESSION_ROLE="lab"),
            dict(HYPR_ENV, ANANTA_SESSION_ROLE="managed"),
            dict(HYPR_ENV, ANANTA_DESKTOP="0"),
            dict(HYPR_ENV, ANANTA_DESKTOP="1", JAY_SHELL_SESSION="1"),
        ]
        with patch.object(app.session_identity, "identify",
                          side_effect=AssertionError("must not identify")) as identify:
            for env in blocked_cases:
                with self.subTest(env=env):
                    result = app.list_catalog(
                        env, system_roots=[self.sysroot],
                        home_roots=[h1, h2])
                    self.assertEqual([e["id"] for e in result["icons"]], ["sys-theme"])
                    self.assertEqual([e["id"] for e in result["cursors"]], ["sys-theme"])
        identify.assert_not_called()

    def test_verified_session_reads_physical_home_roots_first(self):
        verified_home = self.base / "verified-home"
        first = verified_home / ".icons"
        second = verified_home / ".local/share/icons"
        self.simple_theme(first, "Override", name="User Override",
                          files=("u.png",))
        self.simple_theme(second, "Override", name="Local Loses",
                          files=("u.png",))
        self.simple_theme(second, "LocalOnly", name="Local Only",
                          files=("l.png",), cursors=True)
        self.simple_theme(self.sysroot, "Override", name="System Loses",
                          files=("s.png",))
        self.simple_theme(self.sysroot, "SystemOnly", name="System Only",
                          files=("s.png",))
        env = dict(JAY_ENV, HOME=str(verified_home))
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT) as identify:
            result = app.list_catalog(env, system_roots=[self.sysroot])
        identify.assert_called_once_with(env)
        self.assertEqual(result["icons"], [
            {"id": "LocalOnly", "name": "Local Only"},
            {"id": "Override", "name": "User Override"},
            {"id": "SystemOnly", "name": "System Only"},
        ])
        self.assertEqual(result["cursors"], [
            {"id": "LocalOnly", "name": "Local Only"}])

        # Explicit home_roots fixture also needs a verified session.
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT) as identify:
            result = app.list_catalog(dict(JAY_ENV), system_roots=[self.sysroot],
                                      home_roots=[first, second])
        identify.assert_called_once()
        self.assertIn("LocalOnly", [e["id"] for e in result["icons"]])

        # Attached Hyprland session follows the same shared gate.
        hypr_env = dict(HYPR_ENV, HOME=str(verified_home))
        with patch.object(app.session_identity, "identify",
                          return_value=HYPR_REPORT) as identify:
            result = app.list_catalog(hypr_env, system_roots=[self.sysroot])
        identify.assert_called_once_with(hypr_env)
        self.assertIn("LocalOnly", [e["id"] for e in result["icons"]])
        self.assertIn("Override", [e["id"] for e in result["icons"]])

    def test_unverified_reports_or_unsafe_home_never_read_user_roots(self):
        h1 = self.base / "h1"
        self.simple_theme(h1, "home-theme", name="Home", files=("h.png",))
        self.simple_theme(self.sysroot, "sys-theme", name="System", files=("s.png",))
        bad_reports = [
            None, {}, [], "ok",
            dict(JAY_REPORT, identityValid=False),
            dict(JAY_REPORT, identityValid=1),
            dict(JAY_REPORT, backend="hyprland"),
            dict(JAY_REPORT, role="editor"),
            dict(JAY_REPORT, role="lab"),
            dict(JAY_REPORT, role="attached"),
        ]
        for report in bad_reports:
            with self.subTest(report=report):
                with patch.object(app.session_identity, "identify",
                                  return_value=report):
                    result = app.list_catalog(JAY_ENV, system_roots=[self.sysroot],
                                              home_roots=[h1])
                self.assertEqual([e["id"] for e in result["icons"]], ["sys-theme"])

        with patch.object(app.session_identity, "identify",
                          side_effect=OSError("probe failure")):
            result = app.list_catalog(JAY_ENV, system_roots=[self.sysroot],
                                      home_roots=[h1])
        self.assertEqual([e["id"] for e in result["icons"]], ["sys-theme"])

        file_home = self.base / "not-a-directory"
        self.put(file_home)
        unsafe_envs = [
            dict(JAY_ENV, HOME=str(self.home)),
            dict(JAY_ENV, HOME="relative/home"),
            dict(JAY_ENV, HOME=""),
            dict(JAY_ENV, HOME="/nonexistent"),
            dict(JAY_ENV, HOME="/proc"),
            dict(JAY_ENV, HOME="/dev"),
            dict(JAY_ENV, HOME="/sys"),
            dict(JAY_ENV, HOME=str(file_home)),
        ]
        for env in unsafe_envs:
            with self.subTest(home=env.get("HOME")):
                with patch.object(app.session_identity, "identify",
                                  return_value=JAY_REPORT):
                    roots = app.available_roots(env, system_roots=[self.sysroot])
                self.assertEqual(roots, [Path(os.path.realpath(self.sysroot))])

    def test_root_precedence_and_symlinked_root_canonicalization(self):
        # A real root symlink is canonicalized; duplicate roots are removed.
        linked_root = self.base / "linked-sys"
        os.symlink(self.sysroot, linked_root)
        self.simple_theme(self.sysroot, "alpha", files=("a.png",))
        roots = app.available_roots(BLOCKED_ENV, system_roots=[
            linked_root, self.sysroot, "/nonexistent-root"])
        self.assertEqual(roots, [Path(os.path.realpath(self.sysroot))])

    def test_xdg_data_dirs_icons_roots_join_system_roots(self):
        data_root = self.base / "xdg-data"
        icons_root = data_root / "icons"
        self.simple_theme(icons_root, "xdg-theme", name="XDG Theme",
                          files=("x.png",))
        env = dict(BLOCKED_ENV,
                   XDG_DATA_DIRS=str(data_root) + "::relative/path:/nonexistent")
        trusted = {Path(os.path.realpath(data_root)),
                   Path(os.path.realpath(icons_root))}
        with patch.object(app, "SYSTEM_ICON_ROOTS", (self.sysroot,)), \
                patch.object(app, "_trusted_system_dir",
                             side_effect=lambda path: path in trusted):
            roots = app.available_roots(env, home_roots=[self.home])
            result = app.list_catalog(env, home_roots=[self.home])
            self.assertEqual(roots, [
                Path(os.path.realpath(icons_root)),
                Path(os.path.realpath(self.sysroot)),
            ])
            self.assertIn({"id": "xdg-theme", "name": "XDG Theme"},
                          result["icons"])
            # Home roots remain gated by the shared session gate even when
            # XDG_DATA_DIRS is present in the environment.
            self.simple_theme(self.home, "home-theme", name="Home",
                              files=("h.png",))
            blocked = app.list_catalog(env, home_roots=[self.home])
            self.assertNotIn("home-theme",
                             [entry["id"] for entry in blocked["icons"]])
            # Relative or malformed entries are ignored.
            bad = app.available_roots(
                dict(BLOCKED_ENV, XDG_DATA_DIRS="relative:/bad\x00path:"),
                home_roots=[])
            self.assertEqual(bad, [Path(os.path.realpath(self.sysroot))])

    def test_xdg_data_dirs_rejects_writable_or_user_owned_roots(self):
        data_root = self.base / "xdg-data"
        icons_root = data_root / "icons"
        self.simple_theme(icons_root, "xdg-theme", name="XDG Theme",
                          files=("x.png",))
        env = dict(BLOCKED_ENV, XDG_DATA_DIRS=str(data_root))

        # Temporary user-owned dirs are never trusted for XDG_DATA_DIRS.
        with patch.object(app, "SYSTEM_ICON_ROOTS", (self.sysroot,)):
            self.assertEqual(app._xdg_icon_roots(env), [])
            self.assertEqual(app.available_roots(env, home_roots=[]),
                             [Path(os.path.realpath(self.sysroot))])
            result = app.list_catalog(env, home_roots=[])
        self.assertEqual(result["icons"], [])
        self.assertNotIn("xdg-theme", json.dumps(result))

        # A writable data dir is rejected; a trusted data dir with a writable
        # icons subdir is rejected too.
        data_root.chmod(0o777)
        with patch.object(app, "SYSTEM_ICON_ROOTS", (self.sysroot,)):
            self.assertEqual(app._xdg_icon_roots(env), [])
        data_root.chmod(0o755)
        with patch.object(
                app, "_trusted_system_dir",
                side_effect=lambda path: path == data_root):
            self.assertEqual(app._xdg_icon_roots(env), [])

        # Gate logic itself: only root-owned, non-group/world-writable dirs.
        fake_dir = self.base / "fake-root"
        fake_dir.mkdir()
        root_owned = SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_uid=0)
        user_owned = SimpleNamespace(st_mode=stat.S_IFDIR | 0o755,
                                     st_uid=1000)
        writable = SimpleNamespace(st_mode=stat.S_IFDIR | 0o775, st_uid=0)
        with patch.object(app.os, "stat", return_value=root_owned):
            self.assertTrue(app._trusted_system_dir(fake_dir))
        with patch.object(app.os, "stat", return_value=user_owned):
            self.assertFalse(app._trusted_system_dir(fake_dir))
        with patch.object(app.os, "stat", return_value=writable):
            self.assertFalse(app._trusted_system_dir(fake_dir))

    def test_cursor_status_rejects_escaping_symlink_and_non_directory(self):
        # Theme with no icon dirs whose cursors/ symlink escapes the root: it
        # is not a cursor theme and has no cursors/ directory entry.
        escaped = self.theme(self.sysroot, "escape-cursors",
                             name="Escape Cursors")
        self.put(self.outside / "cursors" / "left_ptr")
        os.symlink(self.outside / "cursors", escaped / "cursors")
        self.assertEqual(app._cursor_status([escaped], [self.sysroot]),
                         (False, False))

        real = self.simple_theme(self.sysroot, "real-cursors",
                                 name="Real Cursors", cursors=True)
        self.assertEqual(app._cursor_status([real], [self.sysroot]),
                         (True, True))

        dangling = self.theme(self.sysroot, "dangling-cursors",
                              name="Dangling")
        os.symlink("missing-target", dangling / "cursors")
        self.assertEqual(app._cursor_status([dangling], [self.sysroot]),
                         (False, False))

        file_theme = self.theme(self.sysroot, "file-cursors",
                                name="File Cursors")
        self.put(file_theme / "cursors", b"not a dir")
        self.assertEqual(app._cursor_status([file_theme], [self.sysroot]),
                         (False, False))

        result = app.list_catalog(BLOCKED_ENV, system_roots=[self.sysroot])
        self.assertEqual(result["cursors"], [
            {"id": "real-cursors", "name": "Real Cursors"}])
        # Without a real cursors/ directory any of these metadata-only themes
        # must remain visible as icon themes instead of disappearing.
        for theme_id, name in (("escape-cursors", "Escape Cursors"),
                               ("dangling-cursors", "Dangling"),
                               ("file-cursors", "File Cursors")):
            self.assertIn({"id": theme_id, "name": name}, result["icons"])


class Resolution(Fixture):
    def test_exact_size_beats_threshold_and_scalable_and_only_png_or_svg(self):
        sections = {
            "scalable/apps": {
                "Size": 128, "MinSize": 8, "MaxSize": 512,
                "Type": "Scalable", "Context": "Applications",
            },
            "48x48/apps": {
                "Size": 48, "Threshold": 4,
                "Type": "Threshold", "Context": "Applications",
            },
            "40x40/apps": {
                "Size": 40, "Threshold": 8,
                "Type": "Threshold", "Context": "Places",
            },
            "64x64/apps": {"Size": 64, "Type": "Fixed"},
            "96x96/apps": {"Size": 96, "Threshold": 4},
        }
        folder = self.theme(
            self.sysroot, "sized", name="Sized",
            dirs=list(sections), sections=sections)
        self.put(folder / "scalable/apps/exact.svg")
        self.put(folder / "scalable/apps/scalable.svg")
        self.put(folder / "48x48/apps/exact.png")
        self.put(folder / "48x48/apps/exact.svg")  # same dir: PNG wins
        self.put(folder / "48x48/apps/svgonly.svg")
        self.put(folder / "48x48/apps/unsupported.webp")
        self.put(folder / "48x48/apps/unsupported.xpm")
        self.put(folder / "40x40/apps/threshold.png")
        self.put(folder / "64x64/apps/fixed.png")
        self.put(folder / "96x96/apps/wide.png")

        names = ["exact", "svgonly", "scalable", "threshold", "fixed",
                 "wide", "unsupported", "missing"]
        result = app.resolve_icons("sized", names, 48, BLOCKED_ENV,
                                   system_roots=[self.sysroot])
        base = self.sysroot / "sized"
        self.assertTrue(result["ok"])
        self.assertEqual(list(result), RESULT_KEYS)
        self.assertEqual(result["paths"], {
            "exact": str(base / "48x48/apps/exact.png"),
            "svgonly": str(base / "48x48/apps/svgonly.svg"),
            "scalable": str(base / "scalable/apps/scalable.svg"),
            "threshold": str(base / "40x40/apps/threshold.png"),
        })

        # Threshold boundary: 49 is outside Size=40 +/- 8.
        result = app.resolve_icons("sized", ["threshold", "scalable"], 49,
                                   BLOCKED_ENV, system_roots=[self.sysroot])
        self.assertEqual(result["paths"], {
            "scalable": str(base / "scalable/apps/scalable.svg")})
        # Fixed matches only its exact size.
        result = app.resolve_icons("sized", ["fixed", "wide", "threshold"], 64,
                                   BLOCKED_ENV, system_roots=[self.sysroot])
        self.assertEqual(result["paths"], {
            "fixed": str(base / "64x64/apps/fixed.png")})
        # Scalable bounds are inclusive.
        result = app.resolve_icons("sized", ["scalable"], 8, BLOCKED_ENV,
                                   system_roots=[self.sysroot])
        self.assertEqual(result["paths"], {
            "scalable": str(base / "scalable/apps/scalable.svg")})
        result = app.resolve_icons("sized", ["scalable"], 513, BLOCKED_ENV,
                                   system_roots=[self.sysroot])
        self.assertEqual(result["paths"], {})

    def test_threshold_default_type_and_scaled_directories_preference(self):
        sections = {
            "48x48/apps": {"Size": 48, "Context": "Applications"},
            "48x48@2/apps": {
                "Size": 48, "Scale": 2, "Context": "Applications",
            },
        }
        folder = self.theme(
            self.sysroot, "scaled", name="Scaled",
            dirs=["48x48/apps"], scaled=["48x48@2/apps"], sections=sections)
        self.put(folder / "48x48/apps/both.png")
        self.put(folder / "48x48@2/apps/both.png")
        self.put(folder / "48x48@2/apps/only2.png")
        base = self.sysroot / "scaled"
        result = app.resolve_icons("scaled", ["both", "only2"], 48,
                                   BLOCKED_ENV, system_roots=[self.sysroot])
        self.assertEqual(result["paths"], {
            "both": str(base / "48x48/apps/both.png"),
            "only2": str(base / "48x48@2/apps/only2.png"),
        })
        # Missing Type defaults to Threshold with Threshold=2.
        result = app.resolve_icons("scaled", ["both"], 50, BLOCKED_ENV,
                                   system_roots=[self.sysroot])
        self.assertIn("both", result["paths"])
        result = app.resolve_icons("scaled", ["both"], 51, BLOCKED_ENV,
                                   system_roots=[self.sysroot])
        self.assertEqual(result["paths"], {})

    def test_context_subdirectories_and_multiple_roots_with_override(self):
        userroot = self.base / "userroot"
        userroot.mkdir()
        sections = {
            "48x48/apps": {"Size": 48, "Context": "Applications"},
            "48x48/places": {"Size": 48, "Context": "Places"},
            "Applications/48": {"Size": 48, "Context": "Applications"},
            "48x48/actions": {"Size": 48, "Context": "Actions"},
        }
        theme = self.theme(
            userroot, "multi", name="Multi",
            dirs=["48x48/apps", "48x48/places", "Applications/48"],
            sections=sections)
        self.put(theme / "48x48/apps/override.png")
        self.put(theme / "48x48/apps/useronly.png")
        self.put(theme / "48x48/places/place.png")
        self.put(theme / "Applications/48/apps.png")
        self.put(theme / "48x48/actions/unlisted.png")
        sys_theme = self.theme(
            self.sysroot, "multi", name="System Loses",
            dirs=["48x48/apps"],
            sections={"48x48/apps": {"Size": 48, "Context": "Applications"}})
        self.put(sys_theme / "48x48/apps/override.png")
        self.put(sys_theme / "48x48/apps/sysonly.png")

        # Blocked lab env must ignore home_roots entirely.
        blocked = app.resolve_icons(
            "multi", ["override", "useronly", "sysonly", "place", "apps",
                      "unlisted"],
            48, BLOCKED_ENV, system_roots=[self.sysroot], home_roots=[userroot])
        self.assertEqual(blocked["paths"], {
            "override": str(sys_theme / "48x48/apps/override.png"),
            "sysonly": str(sys_theme / "48x48/apps/sysonly.png"),
        })

        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT):
            result = app.resolve_icons(
                "multi", ["override", "useronly", "sysonly", "place", "apps",
                          "unlisted", "override"],
                48, dict(JAY_ENV, HOME=str(self.home)),
                system_roots=[self.sysroot], home_roots=[userroot])
        self.assertEqual(result["paths"], {
            "override": str(theme / "48x48/apps/override.png"),
            "useronly": str(theme / "48x48/apps/useronly.png"),
            "sysonly": str(sys_theme / "48x48/apps/sysonly.png"),
            "place": str(theme / "48x48/places/place.png"),
            "apps": str(theme / "Applications/48/apps.png"),
        })
        self.assertNotIn("unlisted", result["paths"])
        self.assertEqual(list(result["paths"]), [
            "override", "useronly", "sysonly", "place", "apps"])

    def test_inherits_cycle_depth_order_and_hicolor_always_last(self):
        child = self.theme(
            self.sysroot, "child", name="Child", dirs=["48x48/apps"],
            sections={"48x48/apps": {"Size": 48}},
            inherits="hicolor,parent,missing,parent")
        self.put(child / "48x48/apps/child.png")
        parent = self.theme(
            self.sysroot, "parent", name="Parent", dirs=["48x48/apps"],
            sections={"48x48/apps": {"Size": 48}},
            inherits="grand,child,hicolor")
        self.put(parent / "48x48/apps/shared.png")
        self.put(parent / "48x48/apps/parent.png")
        grand = self.theme(
            self.sysroot, "grand", name="Grand", dirs=["48x48/apps"],
            sections={"48x48/apps": {"Size": 48}},
            inherits="parent")
        self.put(grand / "48x48/apps/grand.png")
        self.put(grand / "48x48/apps/shared.png")
        hicolor = self.theme(
            self.sysroot, "hicolor", name="Hicolor", dirs=["48x48/apps"],
            sections={"48x48/apps": {"Size": 48}})
        self.put(hicolor / "48x48/apps/hicol.png")
        self.put(hicolor / "48x48/apps/shared.png")

        result = app.resolve_icons(
            "child", ["child", "shared", "parent", "grand", "hicol", "none"],
            48, BLOCKED_ENV, system_roots=[self.sysroot])
        self.assertTrue(result["ok"])
        self.assertEqual(result["paths"], {
            "child": str(child / "48x48/apps/child.png"),
            "shared": str(parent / "48x48/apps/shared.png"),
            "parent": str(parent / "48x48/apps/parent.png"),
            "grand": str(grand / "48x48/apps/grand.png"),
            "hicol": str(hicolor / "48x48/apps/hicol.png"),
        })

        # Requesting hicolor itself does not duplicate or loop.
        result = app.resolve_icons("hicolor", ["hicol"], 48, BLOCKED_ENV,
                                   system_roots=[self.sysroot])
        self.assertEqual(result["paths"], {
            "hicol": str(hicolor / "48x48/apps/hicol.png")})

        # Hidden themes are omitted from the catalog but resolve explicitly.
        hidden = self.simple_theme(self.sysroot, "secret", name="Secret",
                                   files=("hidden.png",), hidden=True)
        uses_hidden = self.theme(self.sysroot, "uses-hidden", name="Uses Hidden",
                                 inherits="secret")
        self.assertTrue(app.resolve_icons(
            "secret", ["hidden"], 48, BLOCKED_ENV,
            system_roots=[self.sysroot])["ok"])
        self.assertEqual(app.resolve_icons(
            "uses-hidden", ["hidden"], 48, BLOCKED_ENV,
            system_roots=[self.sysroot])["paths"], {
                "hidden": str(hidden / "48x48/apps/hidden.png")})
        listing = app.list_catalog(BLOCKED_ENV, system_roots=[self.sysroot])
        self.assertNotIn("secret", [e["id"] for e in listing["icons"]])
        self.assertIn("uses-hidden", [e["id"] for e in listing["icons"]])
        self.assertTrue((uses_hidden / "index.theme").is_file())

    def test_inherits_chain_limit_without_hicolor(self):
        root = self.base / "chain"
        root.mkdir()
        total = app.MAX_THEME_CHAIN + 3
        for index in range(total):
            inherits = f"limit{index + 1}" if index + 1 < total else None
            folder = self.theme(
                root, f"limit{index}", name=f"L{index}",
                dirs=["48x48/apps"],
                sections={"48x48/apps": {"Size": 48}},
                inherits=inherits)
            if index == app.MAX_THEME_CHAIN - 1:
                self.put(folder / "48x48/apps/edge.png")
            if index == app.MAX_THEME_CHAIN:
                self.put(folder / "48x48/apps/beyond.png")
        result = app.resolve_icons("limit0", ["edge", "beyond"], 48,
                                   BLOCKED_ENV, system_roots=[root])
        self.assertEqual(result["paths"], {
            "edge": str(root / f"limit{app.MAX_THEME_CHAIN - 1}" /
                        "48x48/apps/edge.png")})

    def test_symlinks_are_resolved_only_inside_authorized_roots(self):
        secret = self.put(self.outside / "secret.png")
        escaped_file = self.put(self.outside / "escaped-dir/apps/escaped.png")
        folder = self.theme(
            self.sysroot, "links", name="Links",
            dirs=["48x48/apps", "escape/apps"],
            sections={
                "48x48/apps": {"Size": 48, "Context": "Applications"},
                "escape/apps": {"Size": 48, "Context": "Applications"},
            })
        apps = folder / "48x48/apps"
        good = self.put(apps / "good.png")
        os.symlink("good.png", apps / "link.png")
        os.symlink(good, apps / "abs.png")
        os.symlink(secret, apps / "evil.png")
        os.symlink("loop.png", apps / "loop.png")
        os.symlink(".", apps / "dirlink.png")
        os.symlink(self.outside / "escaped-dir", folder / "escape")

        # Theme directory escaping the root is ignored.
        outside_theme = self.theme(
            self.outside, "escapedtheme", name="Outside",
            dirs=["48x48/apps"],
            sections={"48x48/apps": {"Size": 48}})
        self.put(outside_theme / "48x48/apps/outside.png")
        os.symlink(outside_theme, self.sysroot / "escapedtheme")
        # index.theme escaping the root is ignored.
        idx_theme = self.sysroot / "idxlink"
        idx_theme.mkdir()
        self.put(self.outside / "idx.theme", "[Icon Theme]\nName=Evil\n")
        os.symlink(self.outside / "idx.theme", idx_theme / "index.theme")
        # Cursor symlink escaping the root does not create a cursor theme.
        cursorlink = self.simple_theme(self.sysroot, "cursorlink",
                                       name="Cursor Link", files=("ok.png",))
        self.put(self.outside / "outside-cursors/left_ptr")
        os.symlink(self.outside / "outside-cursors", cursorlink / "cursors")

        real_open = os.open
        opened = []

        def tracking_open(path, flags, *args, **kwargs):
            opened.append(os.fspath(path))
            return real_open(path, flags, *args, **kwargs)

        with patch.object(app.os, "open", side_effect=tracking_open):
            result = app.resolve_icons(
                "links", ["good", "link", "abs", "evil", "loop", "dirlink",
                          "escaped", "missing"],
                48, BLOCKED_ENV, system_roots=[self.sysroot])
        expected_good = str(good)
        self.assertEqual(result["paths"], {
            "good": expected_good,
            "link": expected_good,
            "abs": expected_good,
        })
        self.assertTrue(all(path.endswith("index.theme") for path in opened), opened)
        self.assertFalse(any(path.endswith((".png", ".svg")) for path in opened))
        self.assertNotIn(str(secret), json.dumps(result))
        self.assertNotIn(str(escaped_file), json.dumps(result))

        catalog = app.list_catalog(BLOCKED_ENV, system_roots=[self.sysroot])
        icon_ids = [entry["id"] for entry in catalog["icons"]]
        cursor_ids = [entry["id"] for entry in catalog["cursors"]]
        self.assertIn("links", icon_ids)
        self.assertIn("cursorlink", icon_ids)
        self.assertNotIn("cursorlink", cursor_ids)
        self.assertNotIn("escapedtheme", icon_ids)
        self.assertNotIn("idxlink", icon_ids)
        self.assertEqual(app.resolve_icons(
            "escapedtheme", ["outside"], 48, BLOCKED_ENV,
            system_roots=[self.sysroot]), app._failure("theme-not-found"))

    def test_unreadable_image_is_not_opened_or_decoded(self):
        folder = self.simple_theme(self.sysroot, "opaque", files=("locked.png",))
        locked = folder / "48x48/apps/locked.png"
        os.chmod(locked, 0)
        try:
            result = app.resolve_icons("opaque", ["locked"], 48, BLOCKED_ENV,
                                       system_roots=[self.sysroot])
        finally:
            os.chmod(locked, 0o644)
        self.assertEqual(result["paths"], {
            "locked": str(folder / "48x48/apps/locked.png")})


class DistroAssetDiscovery(Fixture):
    def test_xdg_backgrounds_and_default_wallpaper_are_discovered(self):
        data_root = self.base / "data"
        distro_dir = data_root / "backgrounds" / "auroraos"
        image = self.put(distro_dir / "AuroraBorealis.jpg", b"image")
        release = {"ID": "auroraos", "NAME": "Aurora",
                   "PRETTY_NAME": "Aurora 3"}
        with patch.dict(os.environ, {"XDG_DATA_DIRS": str(data_root)}):
            info = app_icons.system_info([self.sysroot], release)
        self.assertEqual(info["backgrounds"], str(distro_dir))
        self.assertEqual(info["defaultWallpaper"], str(image))

    def test_generic_background_folder_and_legacy_shape_without_image(self):
        data_root = self.base / "data"
        root = data_root / "backgrounds"
        image = self.put(root / "night.png", b"image")
        release = {"ID": "otherdistro", "NAME": "Other",
                   "PRETTY_NAME": "Other 1"}
        with patch.dict(os.environ, {"XDG_DATA_DIRS": str(data_root)}):
            info = app_icons.system_info([self.sysroot], release)
        self.assertEqual(info["backgrounds"], str(root))
        self.assertEqual(info["defaultWallpaper"], str(image))

        empty_root = self.base / "empty-backgrounds"
        (empty_root / "otherdistro").mkdir(parents=True)
        legacy = app_icons.system_info([self.sysroot], release, empty_root)
        self.assertEqual(legacy, {
            "name": "Other", "pretty": "Other 1", "logo": "",
            "backgrounds": str(empty_root / "otherdistro"),
        })
        self.assertNotIn("defaultWallpaper", legacy)

    def test_distro_background_folder_wins_over_generic_roots(self):
        first = self.base / "data"
        (first / "backgrounds").mkdir(parents=True)
        second = self.base / "sys-share"
        image = self.put(
            second / "backgrounds" / "auroraos" / "aurora.webp", b"image")
        release = {"ID": "auroraos", "NAME": "Aurora"}
        info = app_icons.system_info(
            [self.sysroot], release,
            backgrounds=[first / "backgrounds",
                         second / "backgrounds"])
        self.assertEqual(info["backgrounds"],
                         str(second / "backgrounds" / "auroraos"))
        self.assertEqual(info["defaultWallpaper"], str(image))


class SourceBoundaries(unittest.TestCase):
    def test_module_is_stdlib_only_without_execution_network_or_writes(self):
        source = (LAB / "icon_themes.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        forbidden = {"subprocess", "socket", "urllib", "http", "ftplib",
                     "shutil", "sqlite3", "ctypes", "multiprocessing"}
        self.assertEqual(imported & forbidden, set())
        for token in ("os.system", "os.popen", "write_text(", "write_bytes(",
                      "mkdir(", "unlink(", "rename(", "requests.", "urlopen("):
            self.assertNotIn(token, source)
        self.assertNotIn("open(", source.replace("os.open(", ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)
