#!/usr/bin/env python3
"""Tests for launcher_files.py using only artificial TemporaryDirectory trees.

Run from laboratorio/:
    env -i HOME=/nonexistent PATH=/usr/bin:/bin LC_ALL=C.UTF-8 MAFU_NESTED=1 \
        python3 -B tests/test_launcher_files.py
"""
from __future__ import annotations

from contextlib import ExitStack
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

LAB = Path(__file__).resolve().parent.parent
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))

import launcher_files as lf  # noqa: E402

CLI_ENV_BASE = {
    "PATH": "/usr/bin:/bin",
    "LC_ALL": "C.UTF-8",
    "MAFU_NESTED": "1",
}


def mkdir(path: str) -> str:
    os.makedirs(path, exist_ok=True)
    return path


def write(path: str, data: str = "", mode: int = 0o644) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(data)
    os.chmod(path, mode)
    return path


class LauncherFilesBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="lf_home_")
        self.home = os.path.realpath(self._tmp.name)
        self._outside_tmp = tempfile.TemporaryDirectory(prefix="lf_out_")
        self.outside = os.path.realpath(self._outside_tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()
        self._outside_tmp.cleanup()

    def p(self, *parts: str) -> str:
        return os.path.join(self.home, *parts)

    def o(self, *parts: str) -> str:
        return os.path.join(self.outside, *parts)

    def request(self, folders, query="alvo", **extra):
        req = {"folders": list(folders), "query": query}
        req.update(extra)
        return req

    def run_search(self, folders=None, query="alvo", **extra):
        if folders is None:
            folders = [self.p("Docs")]
        return lf.search(self.request(folders, query, **extra), home=self.home)

    def run_cli(self, payload, *, env_home=None, raw=None):
        env = dict(CLI_ENV_BASE)
        env["HOME"] = self.home if env_home is None else env_home
        if raw is None:
            data = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        elif isinstance(raw, str):
            data = raw.encode("utf-8")
        else:
            data = raw
        proc = subprocess.run(
            [sys.executable, "-ISB", "launcher_files.py"],
            cwd=str(LAB),
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            timeout=15,
        )
        out = proc.stdout.decode("utf-8")
        lines = out.splitlines()
        self.assertEqual(len(lines), 1, f"expected one output line, got {out!r}")
        self.assertTrue(out.endswith("\n"))
        return proc, json.loads(lines[0])


class TestSelection(LauncherFilesBase):
    def test_explicit_selection_rechecks_metadata_without_returning_paths(self):
        directory, path = self.p("Docs"), self.p("Docs", "café.txt")
        os.mkdir(directory)
        with open(path, "wb") as target:
            target.write(b"private")
        query = {"folders": [directory], "target": path}
        process, result = self.run_cli(query)
        self.assertEqual((process.returncode, result), (0, lf._success([])))
        os.chmod(path, 0o700)
        self.assertEqual(self.run_cli(query)[1], lf._failure("invalid-target"))
        os.unlink(path)
        os.symlink(self.outside, path)
        self.assertEqual(self.run_cli(query)[1], lf._failure("invalid-target"))
        os.unlink(path)
        self.assertEqual(self.run_cli(query)[1], lf._failure("invalid-target"))

    def test_explicit_selection_rejects_mismatched_roots_and_extra_options(self):
        root = self.p("Images")
        os.makedirs(self.p("Images", "Album"))
        query = {"folders": [root], "target": self.p("Images", "Album")}
        self.assertTrue(self.run_cli(query)[1]["ok"])
        for invalid in ({"folders": []}, {"target": self.home}, {"target": 42},
                        {"folders": [self.outside]}, {"query": "album"}):
            process, answer = self.run_cli({**query, **invalid})
            self.assertEqual(process.returncode, 1)
            self.assertFalse(answer["ok"])
            self.assertEqual(answer["items"], [])


class TestNoConfiguration(LauncherFilesBase):
    def test_no_folders_does_zero_disk_queries(self):
        with ExitStack() as stack:
            mocks = {}
            for name in ("open", "scandir", "stat", "lstat", "fstat", "listdir"):
                mocks[name] = stack.enter_context(mock.patch.object(lf.os, name))
            realpath = stack.enter_context(mock.patch.object(lf.os.path, "realpath"))
            res = lf.search({"folders": [], "query": "ab"}, home=self.home)
            self.assertEqual(res, {"ok": True, "partial": False, "reason": "", "items": []})
            res = lf.search({"folders": [], "query": "ab", "limit": 1})
            self.assertTrue(res["ok"])
            for name, mocked in mocks.items():
                mocked.assert_not_called()
            realpath.assert_not_called()

    def test_missing_or_null_folders_is_no_configuration(self):
        for req in (
            {"query": "ab"},
            {"folders": None, "query": "ab"},
            {"query": "ab", "folders": [], "files": False, "dirs": False},
        ):
            res = lf.search(req, home=self.home)
            self.assertEqual(res, {"ok": True, "partial": False, "reason": "", "items": []})

    def test_no_config_cli_with_nonexistent_home(self):
        proc, res = self.run_cli({"folders": [], "query": "ab"}, env_home="/nonexistent")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, b"")
        self.assertEqual(res, {"ok": True, "partial": False, "reason": "", "items": []})

    def test_configured_temp_folder_rejected_when_home_is_nonexistent(self):
        docs = mkdir(self.p("Docs"))
        proc, res = self.run_cli(
            {"folders": [docs], "query": "alvo"}, env_home="/nonexistent"
        )
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(res["reason"], "invalid-folder")
        self.assertEqual(res["items"], [])

    def test_home_env_unset_or_relative_is_rejected(self):
        docs = mkdir(self.p("Docs"))
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("HOME", None)
            res = lf.search(self.request([docs]), home=None)
            self.assertFalse(res["ok"])
            self.assertEqual(res["reason"], "invalid-folder")
        with mock.patch.dict(os.environ, {"HOME": "relative/home"}, clear=False):
            res = lf.search(self.request([docs]), home=None)
            self.assertFalse(res["ok"])
            self.assertEqual(res["reason"], "invalid-folder")


class TestRequestValidation(LauncherFilesBase):
    def test_bad_stdin_lines(self):
        cases = [
            b"",
            b"   \n",
            b"{not json}\n",
            b"[]\n",
            b"null\n",
            b'{"folders":[],"query":"ab"}\n{"x":1}\n',
            b'{"folders":[],"query":"ab","limit":NaN}\n',
            b"\xff\xfe\n",
            b"{" + b" " * (lf.MAX_INPUT_BYTES + 5) + b"}\n",
        ]
        for raw in cases:
            proc, res = self.run_cli(None, raw=raw)
            self.assertEqual(proc.returncode, 1, raw[:40])
            self.assertEqual(res, {"ok": False, "partial": False,
                                   "reason": "bad-request", "items": []})

    def test_query_rules(self):
        docs = mkdir(self.p("Docs"))
        for bad in (
            "", "a", " a ", "!", "a.", "ç", "1", "  ", "\x1b[31m", "a\tb",
            "a" * (lf.MAX_QUERY_CHARS + 1), None, 12,
        ):
            res = lf.search({"folders": [docs], "query": bad}, home=self.home)
            self.assertFalse(res["ok"], repr(bad))
            self.assertEqual(res["reason"], "invalid-query", repr(bad))
        good_128 = "a" * lf.MAX_QUERY_CHARS
        res = lf.search({"folders": [docs], "query": good_128}, home=self.home)
        self.assertTrue(res["ok"])
        self.assertEqual(res["reason"], "")

    def test_field_types_and_limits(self):
        docs = mkdir(self.p("Docs"))
        base = {"folders": [docs], "query": "ab"}
        bad_requests = [
            {**base, "folders": "not-a-list"},
            {**base, "folders": [123]},
            {**base, "files": 1},
            {**base, "dirs": "yes"},
            {**base, "hidden": 0},
            {**base, "limit": 0},
            {**base, "limit": -3},
            {**base, "limit": True},
            {**base, "limit": "12"},
            {**base, "depth": -1},
            {**base, "depth": True},
            {**base, "depth": "5"},
        ]
        for req in bad_requests:
            res = lf.search(req, home=self.home)
            self.assertFalse(res["ok"], req)
            self.assertEqual(res["items"], [], req)
            self.assertIn(res["reason"], ("bad-request", "invalid-folder"))
        # High numeric limits are clamped, never trusted.
        write(self.p("Docs", "ab1.txt"))
        write(self.p("Docs", "ab2.txt"))
        res = lf.search({**base, "limit": 9999, "depth": 9999}, home=self.home)
        self.assertTrue(res["ok"])
        self.assertEqual(len(res["items"]), 2)

    def test_output_shape_and_schema(self):
        docs = mkdir(self.p("Docs"))
        sub = mkdir(os.path.join(docs, "Sub"))
        write(os.path.join(sub, "alvo.txt"))
        res = lf.search(
            {"folders": [docs], "query": "alvo", "files": True, "dirs": True,
             "hidden": False, "limit": 12, "depth": 5},
            home=self.home,
        )
        self.assertEqual(list(res.keys()), ["ok", "partial", "reason", "items"])
        self.assertIs(res["ok"], True)
        self.assertIs(res["partial"], False)
        self.assertEqual(res["reason"], "")
        self.assertEqual(len(res["items"]), 1)
        item = res["items"][0]
        self.assertEqual(list(item.keys()), ["name", "path", "dir", "subtitle"])
        self.assertEqual(item["name"], "alvo.txt")
        self.assertEqual(item["path"], os.path.join(sub, "alvo.txt"))
        self.assertTrue(os.path.isabs(item["path"]))
        self.assertIs(item["dir"], False)
        self.assertEqual(item["subtitle"], "~/Docs/Sub")

    def test_module_has_no_process_launching_code(self):
        source = Path(lf.__file__).read_text(encoding="utf-8")
        for token in ("subprocess", "Popen", "xdg-open", "os.system", "os.exec"):
            self.assertNotIn(token, source)


class TestSearchBehaviour(LauncherFilesBase):
    def setUp(self) -> None:
        super().setUp()
        self.docs = mkdir(self.p("Docs"))

    def test_ranking_exact_prefix_contains_and_stability(self):
        mkdir(os.path.join(self.docs, "nota"))
        write(os.path.join(self.docs, "nota.txt"))
        write(os.path.join(self.docs, "Nota Antiga.txt"))
        write(os.path.join(self.docs, "minha nota.txt"))
        write(os.path.join(self.docs, "outro.txt"))
        res = self.run_search(query="nota")
        self.assertTrue(res["ok"])
        self.assertFalse(res["partial"])
        names = [item["name"] for item in res["items"]]
        self.assertEqual(names[0], "nota")
        self.assertEqual(names[-1], "minha nota.txt")
        self.assertEqual(set(names), {"nota", "nota.txt", "Nota Antiga.txt", "minha nota.txt"})
        self.assertEqual(
            names,
            ["nota", "Nota Antiga.txt", "nota.txt", "minha nota.txt"],
        )
        again = self.run_search(query="nota")
        self.assertEqual(res, again)
        self.assertIs(res["items"][0]["dir"], True)
        self.assertEqual(res["items"][0]["subtitle"], "~/Docs")
        self.assertEqual(res["items"][1]["subtitle"], "~/Docs")

    def test_accent_insensitive_case_insensitive(self):
        mkdir(os.path.join(self.docs, "Coração"))
        write(os.path.join(self.docs, "coração.txt"))
        write(os.path.join(self.docs, "meu coração.md"))
        write(os.path.join(self.docs, "coracao-sem-acento.txt"))
        res = self.run_search(query="CORACAO")
        names = [item["name"] for item in res["items"]]
        self.assertEqual(names[0], "Coração")
        self.assertIn("coração.txt", names)
        self.assertIn("meu coração.md", names)
        self.assertIn("coracao-sem-acento.txt", names)
        self.assertEqual(res["items"][0]["subtitle"], "~/Docs")
        # Query with accents also matches names without accents.
        res2 = self.run_search(query="coração")
        names2 = [item["name"] for item in res2["items"]]
        self.assertIn("coracao-sem-acento.txt", names2)
        self.assertEqual(names, names2)

    def test_multiple_terms_require_all_terms(self):
        write(os.path.join(self.docs, "Relatório Final.pdf"))
        write(os.path.join(self.docs, "Final Relatório.txt"))
        write(os.path.join(self.docs, "Relatório.pdf"))
        mkdir(os.path.join(self.docs, "Relatório Final"))
        res = self.run_search(query="relatorio final")
        names = [item["name"] for item in res["items"]]
        self.assertEqual(names[0], "Relatório Final")
        self.assertIn("Relatório Final.pdf", names)
        self.assertIn("Final Relatório.txt", names)
        self.assertNotIn("Relatório.pdf", names)
        res_rev = self.run_search(query="final relatorio")
        names_rev = [item["name"] for item in res_rev["items"]]
        self.assertNotIn("Relatório.pdf", names_rev)
        self.assertIn("Final Relatório.txt", names_rev)
        self.assertIn("Relatório Final.pdf", names_rev)

    def test_files_and_dirs_toggles(self):
        alfa_dir = mkdir(os.path.join(self.docs, "alfa_pasta"))
        write(os.path.join(alfa_dir, "alfa_arquivo.txt"))
        res_dirs = self.run_search(query="alfa", files=False, dirs=True)
        self.assertEqual([i["name"] for i in res_dirs["items"]], ["alfa_pasta"])
        res_files = self.run_search(query="alfa", files=True, dirs=False)
        self.assertEqual([i["name"] for i in res_files["items"]], ["alfa_arquivo.txt"])
        with mock.patch.object(lf.os, "scandir") as scandir:
            res_none = self.run_search(query="alfa", files=False, dirs=False)
            self.assertTrue(res_none["ok"])
            self.assertEqual(res_none["items"], [])
            scandir.assert_not_called()

    def test_hidden_noise_executables_and_desktop_skipped(self):
        write(os.path.join(self.docs, "visivel.txt"))
        write(os.path.join(self.docs, "alvo_visivel.txt"))
        write(os.path.join(self.docs, ".alvo_oculto.txt"))
        hidden_dir = mkdir(os.path.join(self.docs, ".oculta"))
        write(os.path.join(hidden_dir, "alvo_dentro_oculta.txt"))
        normal = mkdir(os.path.join(self.docs, "normal"))
        write(os.path.join(normal, "alvo_normal.txt"))
        mkdir(os.path.join(self.docs, "alvo_pasta"))
        for noise in (".git", "node_modules", "cache", ".cache",
                      "projeto_cache", "__pycache__", ".pytest_cache"):
            d = mkdir(os.path.join(self.docs, noise))
            write(os.path.join(d, "alvo_ruido.txt"))
        write(os.path.join(self.docs, "alvo_app.desktop"), mode=0o644)
        app = write(os.path.join(self.docs, "alvo_run.sh"), mode=0o755)
        write(os.path.join(self.docs, "alvo_leia.sh"), mode=0o644)
        # Symlinks (file and directory) must never be returned or walked.
        outside_dir = mkdir(os.path.join(self.outside, "fora"))
        write(os.path.join(outside_dir, "alvo_link_dir.txt"))
        os.symlink(outside_dir, os.path.join(self.docs, "alvo_link_pasta"))
        os.symlink(app, os.path.join(self.docs, "alvo_link_exec"))
        write(os.path.join(self.outside, "alvo_link_alvo.txt"))
        os.symlink(os.path.join(self.outside, "alvo_link_alvo.txt"),
                   os.path.join(self.docs, "alvo_symlink.txt"))

        res = self.run_search(query="alvo")
        names = [item["name"] for item in res["items"]]
        self.assertEqual(
            set(names),
            {"alvo_visivel.txt", "alvo_normal.txt", "alvo_pasta", "alvo_leia.sh"},
        )
        self.assertNotIn("alvo_ruido.txt", names)
        self.assertNotIn("alvo_app.desktop", names)
        self.assertNotIn("alvo_run.sh", names)
        self.assertNotIn("alvo_link_dir.txt", names)
        self.assertNotIn("alvo_link_alvo.txt", names)
        self.assertNotIn("alvo_symlink.txt", names)
        self.assertNotIn("alvo_oculto.txt", names)
        self.assertNotIn("alvo_dentro_oculta.txt", names)

        hidden = self.run_search(query="alvo", hidden=True)
        hidden_names = [item["name"] for item in hidden["items"]]
        self.assertIn(".alvo_oculto.txt", hidden_names)
        self.assertIn("alvo_dentro_oculta.txt", hidden_names)
        self.assertIn("alvo_visivel.txt", hidden_names)
        self.assertNotIn("alvo_ruido.txt", hidden_names)
        self.assertNotIn("alvo_app.desktop", hidden_names)
        self.assertNotIn("alvo_run.sh", hidden_names)
        self.assertNotIn("alvo_link_alvo.txt", hidden_names)

        # Cache/VCS directories are discarded even when hidden=true.
        self.assertEqual(self.run_search(query="cache", hidden=True)["items"], [])
        self.assertEqual(self.run_search(query="git", hidden=True)["items"], [])
        self.assertEqual(self.run_search(query="node", hidden=True)["items"], [])
        self.assertEqual(self.run_search(query="pycache", hidden=True)["items"], [])

    def test_depth_limit(self):
        d1 = mkdir(os.path.join(self.docs, "alvo1"))
        d2 = mkdir(os.path.join(d1, "alvo2"))
        mkdir(os.path.join(d2, "alvo3"))
        expected = {
            0: ["alvo1"],
            1: ["alvo1", "alvo2"],
            2: ["alvo1", "alvo2", "alvo3"],
            5: ["alvo1", "alvo2", "alvo3"],
        }
        for depth, names in expected.items():
            res = self.run_search(query="alvo", files=False, dirs=True, depth=depth)
            self.assertEqual([i["name"] for i in res["items"]], names, depth)

    def test_limit_and_partial_flag(self):
        for i in range(5):
            write(os.path.join(self.docs, f"alvo{i}.txt"))
        res = self.run_search(query="alvo", limit=2)
        self.assertTrue(res["ok"])
        self.assertTrue(res["partial"])
        self.assertEqual(len(res["items"]), 2)
        self.assertEqual([i["name"] for i in res["items"]], ["alvo0.txt", "alvo1.txt"])
        full = self.run_search(query="alvo", limit=5)
        self.assertFalse(full["partial"])
        self.assertEqual(len(full["items"]), 5)
        capped = self.run_search(query="alvo", limit=999)
        self.assertFalse(capped["partial"])
        self.assertEqual(len(capped["items"]), 5)

    def test_scan_time_budget_partial(self):
        for i in range(8):
            d = mkdir(os.path.join(self.docs, f"grupo{i}"))
            for j in range(4):
                write(os.path.join(d, f"alvo{i}_{j}.txt"))
        ticks = [0.0]

        def fake_clock():
            value = ticks[0]
            ticks[0] += 0.03
            return value

        res = lf.search(self.request([self.docs], "alvo"), home=self.home, clock=fake_clock)
        self.assertTrue(res["ok"])
        self.assertTrue(res["partial"])
        self.assertLess(len(res["items"]), 32)
        self.assertGreaterEqual(len(res["items"]), 1)

    def test_zero_scan_budget_stops_before_listing(self):
        write(os.path.join(self.docs, "alvo.txt"))
        with mock.patch.object(lf, "SCAN_BUDGET_SECONDS", 0.0):
            res = self.run_search(query="alvo")
        self.assertTrue(res["ok"])
        self.assertTrue(res["partial"])
        self.assertEqual(res["items"], [])

    def test_entry_budget_partial(self):
        for i in range(12):
            write(os.path.join(self.docs, f"alvo{i:02d}.txt"))
        with mock.patch.object(lf, "MAX_ENTRIES", 4):
            res = self.run_search(query="alvo")
        self.assertTrue(res["ok"])
        self.assertTrue(res["partial"])
        self.assertLessEqual(len(res["items"]), 4)

    def test_directory_budget_partial(self):
        for i in range(4):
            d = mkdir(os.path.join(self.docs, f"alvo_dir{i}"))
            write(os.path.join(d, "alvo_dentro.txt"))
        with mock.patch.object(lf, "MAX_DIRS", 1):
            res = self.run_search(query="alvo", files=False, dirs=True)
        self.assertTrue(res["ok"])
        self.assertTrue(res["partial"])
        self.assertEqual(len(res["items"]), 4)

    def test_oserror_on_one_subdir_is_tolerated(self):
        if os.geteuid() == 0:
            self.skipTest("root ignores directory permissions")
        write(os.path.join(self.docs, "alvo_bom.txt"))
        blocked = mkdir(os.path.join(self.docs, "travada"))
        write(os.path.join(blocked, "alvo_oculto_pela_permissao.txt"))
        os.chmod(blocked, 0o000)
        try:
            res = self.run_search(query="alvo")
            self.assertTrue(res["ok"])
            self.assertTrue(res["partial"])
            names = [i["name"] for i in res["items"]]
            self.assertIn("alvo_bom.txt", names)
            self.assertNotIn("alvo_oculto_pela_permissao.txt", names)
        finally:
            os.chmod(blocked, 0o755)

    def test_explicit_noise_root_returns_no_items(self):
        nm = mkdir(os.path.join(self.docs, "projeto", "node_modules"))
        write(os.path.join(nm, "alvo_pacote.txt"))
        res = self.run_search(folders=[nm], query="alvo")
        self.assertTrue(res["ok"])
        self.assertEqual(res["items"], [])
        git_dir = mkdir(os.path.join(self.docs, ".git"))
        write(os.path.join(git_dir, "alvo_git.txt"))
        res = self.run_search(folders=[git_dir], query="alvo", hidden=True)
        self.assertTrue(res["ok"])
        self.assertEqual(res["items"], [])

    def test_multiple_folders_deduplicated(self):
        docs2 = mkdir(self.p("Docs2"))
        write(os.path.join(self.docs, "alvo_a.txt"))
        write(os.path.join(docs2, "alvo_b.txt"))
        res = self.run_search(folders=[self.docs, docs2, self.docs], query="alvo")
        self.assertTrue(res["ok"])
        self.assertEqual(
            [i["name"] for i in res["items"]], ["alvo_a.txt", "alvo_b.txt"]
        )
        self.assertEqual(
            sorted({i["subtitle"] for i in res["items"]}), ["~/Docs", "~/Docs2"]
        )


class TestFolderAuthorization(LauncherFilesBase):
    def setUp(self) -> None:
        super().setUp()
        self.docs = mkdir(self.p("Docs"))
        write(os.path.join(self.docs, "alvo.txt"))

    def assert_rejected(self, folders, reason="invalid-folder"):
        res = lf.search(self.request(folders, "alvo"), home=self.home)
        self.assertFalse(res["ok"], folders)
        self.assertEqual(res["reason"], reason, folders)
        self.assertFalse(res["partial"])
        self.assertEqual(res["items"], [])

    def test_rejects_home_itself_outside_relative_and_missing(self):
        self.assert_rejected([self.home])
        self.assert_rejected([self.outside])
        self.assert_rejected([os.path.join(self.outside, "Docs")])
        self.assert_rejected([self.p("NaoExiste")])
        self.assert_rejected(["Docs"])
        self.assert_rejected(["."])
        self.assert_rejected(["/"])
        self.assert_rejected([self.p("Docs", "alvo.txt")])

    def test_rejects_dot_dotdot_and_odd_spellings(self):
        mkdir(self.p("Outro"))
        for bad in (
            self.p("Docs", "..", "Docs"),
            self.p("Docs", "..", "Outro"),
            self.p(".", "Docs"),
            self.p("Docs", "."),
            self.home + "//Docs",
            self.home + "/./Docs",
            self.home + "/../" + os.path.basename(self.home) + "/Docs",
        ):
            self.assert_rejected([bad])

    def test_rejects_control_backslash_and_escape_characters(self):
        for bad in (
            self.p("Do\x1bcs"),
            self.p("Docs\n"),
            self.p("Docs\t"),
            self.p("Docs\x7f"),
            self.p("Docs\u202e"),
            self.p("Docs\\x2e\\x2e"),
            self.p("Docs") + "\x00",
        ):
            self.assert_rejected([bad])

    def test_rejects_symlink_folder_and_symlink_ancestor(self):
        mkdir(os.path.join(self.docs, "Sub"))
        write(os.path.join(self.docs, "Sub", "alvo_sub.txt"))
        os.symlink(self.docs, self.p("Atalho"))
        os.symlink(self.docs, self.p("AliasAncestral"))
        self.assert_rejected([self.p("Atalho")])
        self.assert_rejected([self.p("AliasAncestral", "Sub")])

    def test_rejects_blocked_pseudo_filesystems(self):
        for bad in ("/proc", "/proc/self", "/dev", "/dev/shm", "/sys"):
            res = lf.search(self.request([bad], "alvo"), home=self.home)
            self.assertFalse(res["ok"], bad)
            self.assertEqual(res["items"], [])
        res = lf.search(self.request([self.docs], "alvo"), home="/proc")
        self.assertFalse(res["ok"])
        self.assertEqual(res["reason"], "invalid-folder")

    def test_max_six_folders(self):
        dirs = []
        for i in range(7):
            d = mkdir(self.p(f"Pasta{i}"))
            write(os.path.join(d, f"alvo{i}.txt"))
            dirs.append(d)
        self.assert_rejected(dirs, reason="too-many-folders")
        res = lf.search(self.request(dirs[:6], "alvo"), home=self.home)
        self.assertTrue(res["ok"])
        self.assertEqual(len(res["items"]), 6)

    def test_any_invalid_folder_rejects_whole_request(self):
        self.assert_rejected([self.docs, self.outside])
        self.assert_rejected([self.outside, self.docs])

    def test_physical_home_resolves_home_symlink(self):
        real_home = mkdir(self.p("HomeReal"))
        real_docs = mkdir(os.path.join(real_home, "Docs"))
        write(os.path.join(real_docs, "alvo_real.txt"))
        home_link = self.p("HomeLink")
        os.symlink(real_home, home_link)
        self.assertEqual(lf.physical_home(home_link), real_home)
        res = lf.search(self.request([real_docs], "alvo"), home=home_link)
        self.assertTrue(res["ok"], res)
        self.assertEqual([i["name"] for i in res["items"]], ["alvo_real.txt"])
        # Spelling the folder through the symlinked HOME alias is refused.
        res_alias = lf.search(
            self.request([os.path.join(home_link, "Docs")], "alvo"), home=home_link
        )
        self.assertFalse(res_alias["ok"])
        self.assertEqual(res_alias["reason"], "invalid-folder")

    def test_trailing_slash_is_normalized(self):
        res = lf.search(self.request([self.docs + "/"], "alvo"), home=self.home)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["items"][0]["name"], "alvo.txt")

    def test_uses_home_env_when_not_injected(self):
        with mock.patch.dict(os.environ, {"HOME": self.home}, clear=False):
            res = lf.search({"folders": [self.docs], "query": "alvo"})
        self.assertTrue(res["ok"], res)


class TestValidateTarget(LauncherFilesBase):
    def setUp(self) -> None:
        super().setUp()
        self.docs = mkdir(self.p("Docs"))
        self.sub = mkdir(os.path.join(self.docs, "Sub"))
        self.file = write(os.path.join(self.docs, "alvo.txt"), "conteudo")
        self.nested = write(os.path.join(self.sub, "ok.txt"), "conteudo")
        self.exec_file = write(os.path.join(self.docs, "roda.sh"), "#!/bin/sh\n", 0o755)
        self.desktop = write(os.path.join(self.docs, "app.desktop"), "[Desktop Entry]\n")
        self.folder_file = [self.docs]

    def test_accepts_regular_file_and_directory_inside_folders(self):
        self.assertTrue(lf.validate_target(self.file, self.folder_file, home=self.home))
        self.assertTrue(lf.validate_target(self.sub, self.folder_file, home=self.home))
        self.assertTrue(lf.validate_target(self.nested, self.folder_file, home=self.home))
        # Exact two-positional-argument signature uses HOME env.
        with mock.patch.dict(os.environ, {"HOME": self.home}, clear=False):
            self.assertTrue(lf.validate_target(self.file, [self.docs]))

    def test_rejects_outside_folder_home_itself_and_invalid_paths(self):
        outside_folder = mkdir(self.p("Fora"))
        outside_file = write(os.path.join(outside_folder, "alvo.txt"))
        self.assertFalse(lf.validate_target(outside_file, self.folder_file, home=self.home))
        self.assertFalse(lf.validate_target(self.docs, self.folder_file, home=self.home))
        self.assertFalse(lf.validate_target(self.home, self.folder_file, home=self.home))
        self.assertFalse(lf.validate_target(self.outside, self.folder_file, home=self.home))
        for bad in (
            os.path.join(self.docs, "..", "Docs", "alvo.txt"),
            os.path.join(self.docs, ".", "alvo.txt"),
            "Docs/alvo.txt",
            os.path.join(self.docs, "nao_existe.txt"),
            self.docs + "\n",
            self.docs + "/alvo.txt\x00",
        ):
            self.assertFalse(lf.validate_target(bad, self.folder_file, home=self.home), repr(bad))

    def test_rejects_executables_desktop_and_symlinks(self):
        self.assertFalse(lf.validate_target(self.exec_file, self.folder_file, home=self.home))
        self.assertFalse(lf.validate_target(self.desktop, self.folder_file, home=self.home))
        link = os.path.join(self.docs, "link.txt")
        os.symlink(self.file, link)
        self.assertFalse(lf.validate_target(link, self.folder_file, home=self.home))
        alias = os.path.join(self.docs, "Alias")
        os.symlink(self.sub, alias)
        self.assertFalse(lf.validate_target(alias, self.folder_file, home=self.home))
        self.assertFalse(
            lf.validate_target(os.path.join(alias, "ok.txt"), self.folder_file, home=self.home)
        )
        # Symlinked configured folder is also refused.
        folder_link = self.p("DocsLink")
        os.symlink(self.docs, folder_link)
        self.assertFalse(lf.validate_target(self.file, [folder_link], home=self.home))

    def test_rejects_bad_or_empty_folder_configuration(self):
        for folders in ([], [self.outside], [self.home], ["Docs"], ["/proc"]):
            self.assertFalse(lf.validate_target(self.file, folders, home=self.home), folders)
        dirs = [mkdir(self.p(f"D{i}")) for i in range(7)]
        self.assertFalse(lf.validate_target(self.file, dirs, home=self.home))

    def test_does_not_open_or_read_regular_file(self):
        real_open = os.open
        opened = []

        def spy_open(path, flags, *args, **kwargs):
            if not (flags & os.O_DIRECTORY):
                raise AssertionError(f"non-directory open attempted: {path!r}")
            opened.append(path)
            return real_open(path, flags, *args, **kwargs)

        with mock.patch.object(lf.os, "open", side_effect=spy_open), \
                mock.patch("builtins.open", side_effect=AssertionError("builtins.open used")):
            self.assertTrue(lf.validate_target(self.file, self.folder_file, home=self.home))
            self.assertTrue(lf.validate_target(self.nested, self.folder_file, home=self.home))
            self.assertTrue(lf.validate_target(self.sub, self.folder_file, home=self.home))
        self.assertTrue(opened)

    def test_unreadable_regular_file_still_validated_from_metadata(self):
        if os.geteuid() == 0:
            self.skipTest("root can read mode 000 files")
        os.chmod(self.file, 0o000)
        try:
            self.assertTrue(lf.validate_target(self.file, self.folder_file, home=self.home))
        finally:
            os.chmod(self.file, 0o644)


class TestCrossFilesystemAndFakeEntries(unittest.TestCase):
    def test_entries_on_another_device_and_symlinks_are_skipped(self):
        def fake_stat(mode, dev):
            return types.SimpleNamespace(st_mode=mode, st_dev=dev)

        class FakeEntry:
            def __init__(self, name, mode, dev):
                self.name = name
                self._st = fake_stat(mode, dev)

            def stat(self, follow_symlinks=False):
                return self._st

        class FakeIter:
            def __init__(self, entries):
                self._entries = iter(entries)
                self.closed = False

            def __iter__(self):
                return self

            def __next__(self):
                return next(self._entries)

            def close(self):
                self.closed = True

        entries = [
            FakeEntry("alvo_ok.txt", stat.S_IFREG | 0o644, 111),
            FakeEntry("montado", stat.S_IFDIR | 0o755, 222),
            FakeEntry("alvo_outro_fs.txt", stat.S_IFREG | 0o644, 222),
            FakeEntry("alvo_link", stat.S_IFLNK | 0o777, 111),
            FakeEntry("alvo_fifo", stat.S_IFIFO | 0o600, 111),
        ]
        fake_iter = FakeIter(entries)
        roots = [("/fake/home/Docs", 9001, 111)]
        with mock.patch.object(lf.os, "scandir", return_value=fake_iter) as scandir, \
                mock.patch.object(lf.os, "open", side_effect=AssertionError("must not open")), \
                mock.patch.object(lf.os, "close") as close:
            items, partial = lf._scan_roots(
                roots, "/fake/home", "alvo", ["alvo"],
                True, True, False, 12, 5, lambda: 0.0,
            )
        self.assertEqual([i["name"] for i in items], ["alvo_ok.txt"])
        self.assertEqual(items[0]["subtitle"], "~/Docs")
        self.assertEqual(scandir.call_count, 1)
        self.assertTrue(fake_iter.closed)
        close.assert_called()
        self.assertFalse(partial)


class TestCliEndToEnd(LauncherFilesBase):
    def setUp(self) -> None:
        super().setUp()
        self.docs = mkdir(self.p("Documentos"))
        write(os.path.join(self.docs, "Relatório Final.pdf"))

    def test_cli_success_one_line_json(self):
        proc, res = self.run_cli({
            "folders": [self.docs], "query": "relatorio final",
            "files": True, "dirs": True, "hidden": False, "limit": 12, "depth": 5,
        })
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, b"")
        self.assertEqual(res["ok"], True)
        self.assertEqual(res["partial"], False)
        self.assertEqual(res["reason"], "")
        self.assertEqual(res["items"], [{
            "name": "Relatório Final.pdf",
            "path": os.path.join(self.docs, "Relatório Final.pdf"),
            "dir": False,
            "subtitle": "~/Documentos",
        }])

    def test_cli_invalid_query_and_invalid_folder(self):
        proc, res = self.run_cli({"folders": [self.docs], "query": "a"})
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(res["reason"], "invalid-query")
        proc, res = self.run_cli({"folders": [self.outside], "query": "alvo"})
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(res["reason"], "invalid-folder")
        self.assertTrue(self.outside)  # outside exists but is not under HOME

    def test_in_process_main_reads_text_stream(self):
        out = io.StringIO()
        req = json.dumps({"folders": [self.docs], "query": "relatorio"}) + "\n"
        code = lf.main(stdin=io.StringIO(req), stdout=out, home=self.home)
        self.assertEqual(code, 0)
        parsed = json.loads(out.getvalue())
        self.assertTrue(parsed["ok"])
        self.assertEqual(parsed["items"][0]["name"], "Relatório Final.pdf")


if __name__ == "__main__":
    unittest.main(verbosity=2)
