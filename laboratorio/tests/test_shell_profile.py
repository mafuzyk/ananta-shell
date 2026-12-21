#!/usr/bin/env python3
"""Testes do backend declarativo de perfis da shell (shell_profile.py)."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1]
SCRIPT = LAB / "shell_profile.py"
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))

import shell_profile as sp  # noqa: E402


def _make_png(path: Path) -> Path:
    # 1x1 PNG valido
    data = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
        b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


class ShellProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.state = self.root / "state"
        self.env_patch = {"XDG_STATE_HOME": str(self.state)}
        self._old_env = {k: os.environ.get(k) for k in self.env_patch}
        os.environ.update(self.env_patch)
        self.addCleanup(self._restore_env)

        self.wall1 = _make_png(self.root / "imgs" / "wall1.png")
        self.avatar1 = _make_png(self.root / "imgs" / "avatar1.png")
        self.wall2 = _make_png(self.root / "imgs" / "wall2.png")

    def _restore_env(self) -> None:
        for k, v in self._old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_summary_uses_visible_labels_for_bar_shapes_and_positions(self):
        shell = {"barTheme": "fluent", "barEdge": "bottom", "barStyle": "flush"}
        self.assertEqual(sp._summary_of(shell, None, {})["bar"], "Windows 11 · barra inteira na base")
        shell["barVisible"] = False
        self.assertEqual(sp._summary_of(shell, None, {})["bar"], "Windows 11 · barra oculta")

    def test_dock_layout_is_portable_and_independent_of_skin(self):
        for layout in ("bar", "compact"):
            fields = {"dockLayout": layout, "dockStyle": "rail", "dockSize": 39}
            self.assertEqual(sp._portable_shell_section(fields), fields)
        self.assertNotIn("dockLayout", sp._clean_shell_section({"dockLayout": "stretch"}))

    def _seed_shell(self, extra: dict | None = None) -> dict:
        data = {
            "version": 1,
            "barTheme": "fluent",
            "controlsTheme": "fluent",
            "settingsTheme": "fluent",
            "lockTheme": "fluent",
            "notificationsTheme": "fluent",
            "switcherTheme": "fluent",
            "barEdge": "bottom",
            "barStyle": "flush",
            "launcherMode": "start",
            "dockMode": "off",
            "widgetsVisible": False,
            "barHeight": 48,
            "barAlpha": 96,
            "barMargin": 0,
            "barRadius": 0,
            "count": 8,
            "dashOrder": ["music", "calendar", "resources"],
            "groups": [["weather"], ["menu", "search", "dock"], ["controls", "agenda"]],
            "bars": [
                [["weather"], ["menu", "search", "dock"], ["controls", "agenda"]],
                [["menu", "dashboard", "spaces"], ["agenda", "now"], ["windows", "controls", "settings"]],
                [["dashboard", "menu", "spaces"], ["agenda"], ["now", "weather", "controls", "settings"]],
            ],
            "positions": {"clock": {"x": 0.25, "y": 0.4, "zoom": 1.1}},
            "lookId": "system:windows",
            "wallpaper": str(self.wall1),
            "avatarPath": str(self.avatar1),
            "portraitPath": "",
            "scheme": "tonal-spot",
            "follow": False,
            "colors": {
                "primary": "#94cbff",
                "secondary": "#c2d9ee",
                "tertiary": "#d6c0ff",
                "primary_container": "#234772",
                "on_primary": "#072750",
                "surface": "#111827",
                "on_surface": "#ecf1fa",
                "surface_container_highest": "#35405a",
                "source_color": "#0067c0",
            },
            # Dados pessoais que NUNCA devem ser exportados nem sobrescritos
            "notes": ["Minha nota secreta"],
            "todos": [{"date": "2026-12-14", "name": "Comprar café", "done": False, "uid": 1}],
            "city": {"name": "Recife", "lat": -8.05, "lon": -34.9},
            "worldZones": ["America/Recife", "Europe/Lisbon", "Asia/Tokyo", "UTC"],
            "recent": [str(self.wall1)],
            "folder": "/tmp",
            "doNotDisturb": True,
        }
        if extra:
            data.update(extra)
        p = sp.shell_json_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        return data

    def test_custom_launcher_icon_is_portable_without_exposing_source_or_replacing_original(self):
        for ext, artwork in (("svg", LAB / "icons/ananta-symbolic.svg"), ("png", self.wall1)):
            with self.subTest(ext=ext):
                path = self.root / f"ícone #1.{ext}"
                original = artwork.read_bytes()
                path.write_bytes(original)
                self._seed_shell({"launcherIcon": "custom", "launcherIconTint": True,
                                  "launcherIconPath": str(path), "launcherMode": "spaces", "overviewGrid": "2x5",
                                  "showThumbnails": True, "rememberPreviews": True})
                exported = sp.export_profile("Ícone " + ext, include_assets=True)
                profile = Path(exported["path"])
                self.assertNotIn(str(self.root), profile.read_text())
                spec = tomllib.loads(profile.read_text())
                self.assertEqual(spec["shell"]["launcherIcon"], "custom")
                self.assertTrue(spec["shell"]["launcherIconTint"])
                self.assertEqual(spec["shell"]["launcherMode"], "spaces")
                self.assertEqual(spec["shell"]["overviewGrid"], "2x5")
                self.assertNotIn("rememberPreviews", spec["shell"])
                self.assertNotIn("showThumbnails", spec["shell"])
                icon = profile.parent / spec["backdrop"]["launcherFile"]
                self.assertEqual(icon.suffix, ".png")
                self.assertEqual(path.read_bytes(), original)
                self._seed_shell({"launcherIcon": "windows", "launcherIconTint": False, "launcherIconPath": ""})
                sp.apply_profile(str(profile))
                deployed = json.loads(sp.shell_json_path().read_text())
                self.assertEqual(deployed["launcherIcon"], "custom")
                self.assertEqual(deployed["overviewGrid"], "2x5")
                self.assertEqual(Path(deployed["launcherIconPath"]).read_bytes(), icon.read_bytes())
                sp.undo_profile()
                restored = json.loads(sp.shell_json_path().read_text())
                self.assertEqual(restored["launcherIcon"], "windows")
                self.assertFalse(restored["launcherIconTint"])
                self.assertEqual(restored["launcherIconPath"], "")
                sp.delete_profile(str(profile))

    def test_an_icon_is_never_borrowed_from_another_profile(self):
        self._seed_shell({"launcherIcon": "plasma", "launcherIconPath": str(self.wall1)})
        normal = Path(sp.export_profile("KDE")["path"])
        self.assertNotIn("launcherFile", normal.read_text())
        self._seed_shell({"launcherIcon": "custom", "launcherIconPath": str(self.wall1), "launcherIconTint": False})
        without = Path(sp.export_profile("Sem arquivos", include_assets=False)["path"])
        self.assertNotIn("launcherIcon", without.read_text())
        with_file = Path(sp.export_profile("Com arquivos")["path"])
        image = with_file.parent / tomllib.loads(with_file.read_text())["backdrop"]["launcherFile"]
        self._seed_shell({"launcherIcon": "macos", "launcherIconPath": str(self.wall2), "launcherIconTint": True})
        sp.apply_profile(str(with_file), include_backdrop=False)
        self.assertEqual(json.loads(sp.shell_json_path().read_text())["launcherIcon"], "macos")
        image.unlink()
        sp.apply_profile(str(with_file))
        current = json.loads(sp.shell_json_path().read_text())
        self.assertEqual(current["launcherIcon"], "macos")
        self.assertTrue(current["launcherIconTint"])
        self.assertEqual(current["launcherIconPath"], str(self.wall2))

    def test_sync_with_looks_js(self) -> None:
        """Garante que shell_profile.py aceita exatamente as mesmas chaves de Looks.js."""
        script = (
            "const fs = require('fs'), vm = require('vm');"
            "const ctx = {};"
            "vm.runInNewContext(fs.readFileSync(process.argv[1], 'utf8') + "
            "';this._out = {choices, ranges, flags, widgets: widgetKeys()};', ctx);"
            "console.log(JSON.stringify(ctx._out));"
        )
        proc = subprocess.run(
            ["node", "-e", script, str(LAB / "Looks.js")],
            capture_output=True, text=True, check=True, timeout=15,
        )
        js = json.loads(proc.stdout)
        self.assertEqual(set(sp.CHOICES.keys()), set(js["choices"].keys()))
        for k, vals in js["choices"].items():
            self.assertEqual(set(sp.CHOICES[k]), set(vals), f"choices mismatch in {k}")
        self.assertEqual(set(sp.RANGES.keys()), set(js["ranges"].keys()))
        for k, bounds in js["ranges"].items():
            self.assertEqual(list(sp.RANGES[k]), bounds, f"ranges mismatch in {k}")
        self.assertEqual(set(sp.FLAGS), set(js["flags"]))
        self.assertEqual(sp.WIDGET_KEYS, set(js["widgets"]))

    def test_toml_with_default_coordinates_resets_custom_layout_and_undo_restores_it(self):
        self._seed_shell({"positions": {}})
        path=Path(sp.export_profile("Padrão",include_assets=False)["path"])
        self.assertEqual(tomllib.loads(path.read_text())["shell"]["positions"],{})
        custom=self._seed_shell()["positions"]
        sp.apply_profile(str(path),include_backdrop=False)
        self.assertEqual(json.loads(sp.shell_json_path().read_text())["positions"],{})
        sp.undo_profile()
        self.assertEqual(json.loads(sp.shell_json_path().read_text())["positions"],custom)

    def test_export_inspect_apply_undo_preserves_personal_data(self) -> None:
        self._seed_shell()
        exported = sp.export_profile("Meu Windows", include_assets=True, include_personal_assets=True)
        self.assertTrue(exported["ok"])
        prof_path = Path(exported["path"])
        self.assertTrue(prof_path.is_file())
        parsed_toml = tomllib.loads(prof_path.read_text(encoding="utf-8"))
        self.assertEqual(parsed_toml["format"], sp.PROFILE_FORMAT)
        self.assertEqual(parsed_toml["version"], 1)
        self.assertEqual(parsed_toml["shell"]["barTheme"], "fluent")
        self.assertNotIn("jay", parsed_toml)
        # Dados pessoais ausentes do arquivo exportado
        raw_text = prof_path.read_text(encoding="utf-8")
        for secret in ("Minha nota secreta", "Comprar café", "Recife", "doNotDisturb"):
            self.assertNotIn(secret, raw_text)
        # Assets copiados dentro do bundle
        self.assertEqual(parsed_toml["backdrop"]["wallpaper"], "assets/wallpaper.png")
        self.assertTrue((prof_path.parent / "assets" / "wallpaper.png").is_file())
        self.assertTrue((prof_path.parent / "assets" / "avatar.png").is_file())

        # Simula outra instalacao (Ubuntu + tarefas diferentes)
        self._seed_shell({
            "barTheme": "yaru",
            "barEdge": "top",
            "launcherMode": "overview",
            "wallpaper": str(self.wall2),
            "notes": ["Nota do outro PC"],
            "todos": [{"date": "2026-12-14", "name": "Tarefa preservada", "done": False, "uid": 9}],
            "doNotDisturb": False,
        })

        inspected = sp.inspect_profile(str(prof_path))
        self.assertTrue(inspected["ok"])
        self.assertEqual(inspected["name"], "Meu Windows")
        self.assertTrue(inspected["hasBackdrop"])
        self.assertFalse(inspected["hasJay"])
        self.assertTrue(any("Barra" in c for c in inspected["changes"]))

        applied = sp.apply_profile(str(prof_path), include_backdrop=True)
        self.assertTrue(applied["ok"])
        self.assertFalse(applied["appliedJay"])
        self.assertTrue(applied["canUndo"])

        after = json.loads(sp.shell_json_path().read_text(encoding="utf-8"))
        self.assertEqual(after["barTheme"], "fluent")
        self.assertEqual(after["barEdge"], "bottom")
        self.assertEqual(after["launcherMode"], "start")
        self.assertTrue(Path(after["wallpaper"]).is_file())
        self.assertIn("profile-assets", after["wallpaper"])
        # Dados pessoais preservados!
        self.assertEqual(after["notes"], ["Nota do outro PC"])
        self.assertEqual(after["todos"][0]["name"], "Tarefa preservada")
        self.assertIs(after["doNotDisturb"], False)

        # Desfazer restaura tudo!
        undone = sp.undo_profile()
        self.assertTrue(undone["ok"])
        self.assertFalse(undone["jayRestored"])
        self.assertFalse(undone["canUndo"])
        restored = json.loads(sp.shell_json_path().read_text(encoding="utf-8"))
        self.assertEqual(restored["barTheme"], "yaru")
        self.assertEqual(restored["launcherMode"], "overview")
        self.assertEqual(restored["notes"], ["Nota do outro PC"])

    def test_rejects_path_traversal_and_invalid_profiles(self) -> None:
        self._seed_shell()
        secret_img = _make_png(self.root / "fora.png")
        bad_bundle = self.root / "bundle" / "perfil.toml"
        bad_bundle.parent.mkdir()
        bad_bundle.write_text(
            'format = "mafu-shell-profile"\n'
            'version = 1\n'
            '[meta]\nname = "Malicioso"\n'
            '[shell]\nbarTheme = "apple"\ninjected_cmd = "rm -rf /"\n'
            '[backdrop]\nwallpaper = "../fora.png"\n',
            encoding="utf-8",
        )
        res = sp.inspect_profile(str(bad_bundle))
        self.assertTrue(res["ok"])
        self.assertTrue(any("inválido" in w for w in res["warnings"]))
        self.assertFalse(res["hasBackdrop"])
        self.assertTrue(secret_img.is_file())

        # Arquivo incompatível falha com mensagem em português
        wrong = self.root / "wrong.toml"
        wrong.write_text('format = "outro"\nversion = 99\n', encoding="utf-8")
        with self.assertRaises(sp.ProfileError):
            sp.inspect_profile(str(wrong))

        # Nao permite excluir arquivo fora da pasta gerenciada
        with self.assertRaises(sp.ProfileError):
            sp.delete_profile(str(wrong))

    def test_cli_single_line_json_and_list_delete(self) -> None:
        self._seed_shell()
        env = dict(os.environ)
        env["XDG_STATE_HOME"] = str(self.state)

        def call(req: dict) -> dict:
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), json.dumps(req)],
                capture_output=True, text=True, env=env, timeout=30,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout.count("\n"), 1)
            return json.loads(proc.stdout)

        exp = call({"op": "export", "name": "CLI Test", "includeAssets": False})
        self.assertTrue(exp["ok"], exp)
        listing = call({"op": "list"})
        self.assertEqual(len(listing["items"]), 1)
        self.assertEqual(listing["items"][0]["name"], "CLI Test")

        deleted = call({"op": "delete", "path": exp["path"]})
        self.assertTrue(deleted["ok"], deleted)
        self.assertEqual(len(call({"op": "list"})["items"]), 0)

    def test_bar_gaps_roundtrip_and_legacy_undo(self):
        old = {"barMargin": 9, "barStyle": "islands"}
        self._seed_shell(old)
        gaps = {"barScreenGap": 0, "barWindowGap": 64}
        self.assertEqual(sp._clean_shell_section({"barScreenGap": 65, "barWindowGap": -1}), {})
        profile = self.root / "gaps.json"
        profile.write_text(json.dumps({"format": sp.PROFILE_FORMAT, "version": 1, "shell": gaps}))
        sp.apply_profile(str(profile), include_backdrop=False, include_jay=False)
        current = json.loads(sp.shell_json_path().read_text())
        self.assertEqual(current["barMargin"], 9)
        self.assertEqual({k: current[k] for k in gaps}, gaps)
        saved = tomllib.loads(Path(sp.export_profile("Barra", include_assets=False)["path"]).read_text())
        self.assertEqual({k: saved["shell"][k] for k in gaps}, gaps)
        sp.undo_profile()
        restored = json.loads(sp.shell_json_path().read_text())
        self.assertFalse(set(gaps).intersection(restored))
        self.assertEqual(restored["barMargin"], 9)

    def test_legacy_look_updates_both_gaps_but_end_margin_edit_is_independent(self):
        profile = self.root / "old-bar.json"
        gaps = {"barScreenGap": 1, "barWindowGap": 27}
        self._seed_shell({"barEdge": "bottom", "barTheme": "material", **gaps})
        def apply(data):
            profile.write_text(json.dumps({"format": sp.PROFILE_FORMAT, "version": 1, "shell": data}))
            sp.apply_profile(str(profile), include_backdrop=False, include_jay=False)
            current = json.loads(sp.shell_json_path().read_text())
            return current["barScreenGap"], current["barWindowGap"]
        self.assertEqual(apply({"barMargin": 12}), (1, 27))
        self.assertEqual(apply({"barMargin": 12, "barStyle": "inset"}), (0, 24))
        self.assertEqual(apply({"barMargin": 8, "barStyle": "concave", "barTheme": "breeze",
                                "barEdge": "right"}), (0, 16))
        current = json.loads(sp.shell_json_path().read_text())
        self.assertEqual(current["barStyle"], "concave")
        self.assertIn("côncava", sp._summary_of(current, None, {})["bar"])
        saved = tomllib.loads(Path(sp.export_profile("Curvas", include_assets=False)["path"]).read_text())
        self.assertEqual(saved["shell"]["barStyle"], "concave")
        self.assertEqual(apply({"barMargin": 8, "barStyle": "flush"}), (0, 0))
        self.assertEqual(apply({"barMargin": 7, "barStyle": "floating"}), (7, 7))
        self.assertEqual(apply({"barWindowGap": 19}), (7, 19))

    def test_export_without_images_never_emits_local_paths(self) -> None:
        self._seed_shell({"portraitPath": str(self.avatar1), "lookId": "look-1234567890123"})
        text_only = Path(sp.export_profile("Sem imagens", include_assets=False)["path"])
        text = text_only.read_text()
        self.assertNotIn(str(self.root), text)
        self.assertNotIn("look-1234567890123", text)
        self.assertFalse((text_only.parent / "assets").exists())
        portable = Path(sp.export_profile("Só fundo", include_assets=True)["path"])
        self.assertTrue((portable.parent / "assets" / "wallpaper.png").is_file())
        self.assertFalse((portable.parent / "assets" / "avatar.png").exists())

    def test_plan_diff_options_and_changed_source(self) -> None:
        self._seed_shell()
        profile = self.root / "profile.json"
        doc = {
            "format": sp.PROFILE_FORMAT, "version": 1,
            "shell": {"barHeight": 55, "widgetsVisible": False},
            "backdrop": {"scheme": "expressive"},
            "jay": {"theme_border_width": 6},
        }
        profile.write_text(json.dumps(doc))
        preview = sp.inspect_profile(str(profile), include_backdrop=False)
        self.assertTrue(preview["hasBackdrop"])
        self.assertFalse(preview["hasJay"])
        self.assertTrue(any("Ajustes do Jay" in w and "ignorados" in w
                            for w in preview["warnings"]))
        self.assertEqual(
            [(v["section"], v["key"], v["before"], v["after"]) for v in preview["diff"]],
            [("shell", "barHeight", 48, 55)],
        )
        token = preview["planToken"]
        doc["shell"]["barHeight"] = 56
        profile.write_text(json.dumps(doc))
        with self.assertRaises(sp.ProfileError):
            sp.apply_profile(str(profile), include_backdrop=False, plan_token=token)
        self.assertFalse(sp.undo_path().exists())

    def test_skip_backdrop_leaves_dynamic_colors_and_follow_untouched(self):
        self._seed_shell({"dynamicColors": False, "follow": False})
        profile = self.root / "palette.json"
        profile.write_text(json.dumps({
            "format": sp.PROFILE_FORMAT, "version": 1, "shell": {"barHeight": 54, "dynamicColors": True},
        }))
        plan = sp.inspect_profile(str(profile), include_backdrop=False)
        self.assertTrue(plan["hasBackdrop"])
        self.assertEqual([e["key"] for e in plan["diff"]], ["barHeight"])
        sp.apply_profile(str(profile), include_backdrop=False, plan_token=plan["planToken"])
        saved = json.loads(sp.shell_json_path().read_text())
        self.assertFalse(saved["dynamicColors"])
        self.assertFalse(saved["follow"])
        plan = sp.inspect_profile(str(profile))
        self.assertEqual({row["key"] for row in plan["diff"]}, {"dynamicColors", "follow"})
        self.assertTrue(plan["effectiveBackdrop"]["follow"])

    def test_dock_pin_changes_are_local_and_never_travel_with_profiles(self):
        self._seed_shell()
        empty = {"added": [], "removed": []}
        pins = {"added": ["app:org.kde.dolphin", "terminal"], "removed": ["files"]}
        self.assertTrue(sp._valid_local_value("dockPinChanges", empty))
        self.assertTrue(sp._valid_local_value("dockPinChanges", pins))
        self.assertNotIn("dockPinChanges", sp._clean_shell_section({"dockPinChanges": pins}))
        self.assertNotIn("dockPinChanges", sp._portable_shell_section({"dockPinChanges": pins}))
        invalid = (
            None, [], "terminal", {}, {"added": []}, {"added": [], "removed": [], "extra": []},
            {"added": "terminal", "removed": []}, {"added": [], "removed": {}},
            {"added": [1], "removed": []}, {"added": [""], "removed": []},
            {"added": ["app:"], "removed": []}, {"added": ["nao-existe"], "removed": []},
            {"added": ["terminal terminal"], "removed": []}, {"added": ["terminal\n"], "removed": []},
            {"added": ["app:" + "x" * 300], "removed": []},
            {"added": ["terminal"] * 257, "removed": []},
        )
        for bad in invalid:
            self.assertFalse(sp._valid_local_value("dockPinChanges", bad), bad)
            with self.assertRaises(sp.ProfileError, msg=str(bad)[:100]):
                sp.save_local({"dockPinChanges": {"before": {"present": False},
                                                  "after": {"present": True, "value": bad}}})
        def persist(value):
            return sp.save_local({"dockPinChanges": {
                "before": {"present": False}, "after": {"present": True, "value": value},
            }})
        self.assertTrue(persist(empty)["ok"])
        self.assertEqual(sp._read_shell_json()["dockPinChanges"], empty)
        self.assertTrue(sp.save_local({"dockPinChanges": {
            "before": {"present": True, "value": empty},
            "after": {"present": True, "value": pins},
        }})["ok"])
        self.assertEqual(sp._read_shell_json()["dockPinChanges"], pins)
        exported = Path(sp.export_profile("Pins", include_assets=False)["path"])
        self.assertNotIn("dockPinChanges", exported.read_text())
        self.assertNotIn("org.kde.dolphin", exported.read_text())
        profile = self.root / "portable.json"
        profile.write_text(json.dumps({
            "format": sp.PROFILE_FORMAT, "version": 1,
            "shell": {"barHeight": 57, "dockPinChanges": {"added": ["apps"], "removed": []}},
        }))
        sp.apply_profile(str(profile))
        self.assertEqual(sp._read_shell_json()["dockPinChanges"], pins)
        self.assertNotIn("dockPinChanges", sp.undo_path().read_text())
        sp.undo_profile()
        self.assertEqual(sp._read_shell_json()["dockPinChanges"], pins)
        proc = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "-"],
            input=json.dumps({"op": "saveLocal", "changes": {"dockPinChanges": {
                "before": {"present": True, "value": pins},
                "after": {"present": True, "value": empty},
            }}}) + "\n",
            capture_output=True, text=True, env=os.environ.copy(), timeout=30,
        )
        self.assertTrue(json.loads(proc.stdout)["changed"])
        self.assertEqual(sp._read_shell_json()["dockPinChanges"], empty)

    def test_dock_pin_builtins_match_desktop_profile(self):
        qml = (LAB / "DesktopProfile.qml").read_text(encoding="utf-8")
        block = qml.split("readonly property var builtin: [", 1)[1].split("\n    ]", 1)[0]
        self.assertEqual(set(re.findall(r'\{id:"([^"]+)"', block)), set(sp.DOCK_BUILTIN_KEYS))
        self.assertIn("property var dockPinChanges: ({added:[], removed:[]})", qml)
        self.assertIn("dockPinChanges = readDockPins(p.dockPinChanges)", qml)
        self.assertIn("dockPinChanges, slots,", qml)

    def test_windows81_is_a_public_base_style(self):
        self.assertEqual(sp.PUBLIC_BASES["system:windows81"], "Windows 8.1 Revamped")
        self._seed_shell({"lookId":"system:windows81"})
        path = Path(sp.export_profile("Win81", include_assets=False)["path"])
        self.assertEqual(tomllib.loads(path.read_text())["meta"]["base"], "system:windows81")
        self._seed_shell({"lookId":"custom:pessoal"})
        other = Path(sp.export_profile("Outro", include_assets=False)["path"])
        self.assertEqual(tomllib.loads(other.read_text())["meta"]["base"], "profile")

    def test_ananta_is_a_public_base_style(self):
        self.assertEqual(sp.PUBLIC_BASES["ananta"], "Ananta")
        self._seed_shell({"lookId":"ananta"})
        path = Path(sp.export_profile("Ananta", include_assets=False)["path"])
        self.assertEqual(tomllib.loads(path.read_text())["meta"]["base"], "ananta")

    def test_desktop_apps_stay_local(self):
        self._seed_shell()
        key = 'app:org.vinegarhq.Sober'
        for bad in (['files'],[key,key],['app:'],[None],['app:../evil']):
            self.assertFalse(sp._valid_local_value('desktopApps',bad))
        self.assertTrue(sp.save_local({'desktopApps':{'before':{'present':False},'after':{'present':True,'value':[key]}}})['ok'])
        self.assertEqual(sp._read_shell_json()['desktopApps'],[key])
        self.assertNotIn(key,Path(sp.export_profile('Desktop',include_assets=False)['path']).read_text())

    def test_dock_order_is_local_only_and_validated(self):
        self._seed_shell()
        order = ["files", "app:org.kde.dolphin", "terminal"]
        self.assertTrue(sp._valid_local_value("dockOrder", order))
        for bad in ("files", ["unknown"], ["app:"], ["files\n"], [123], ["files"] * (sp.DOCK_PIN_LIMIT + 1)):
            with self.subTest(bad=bad):
                self.assertFalse(sp._valid_local_value("dockOrder", bad))
        res = sp.save_local({"dockOrder": {"before": {"present": False}, "after": {"present": True, "value": order}}})
        self.assertTrue(res["ok"])
        self.assertEqual(sp._read_shell_json()["dockOrder"], order)
        exported = Path(sp.export_profile("DockOrder", include_assets=False)["path"])
        self.assertNotIn("dockOrder", exported.read_text())

    def test_default_apps_are_local_only_and_validated(self):
        self._seed_shell()
        chosen = {"terminal": "foot", "browser": "helium.desktop", "files": "org.kde.dolphin"}
        self.assertTrue(sp._valid_local_value("defaultApps", chosen))
        for bad in (
            "foot", ["foot"], {"unknown": "foot"}, {"terminal": "../foot"},
            {"terminal": "a/b"}, {"terminal": " foot"}, {"terminal": "foot\n"}, {"terminal": ""},
        ):
            with self.subTest(bad=bad):
                self.assertFalse(sp._valid_local_value("defaultApps", bad))
        res = sp.save_local({"defaultApps": {"before": {"present": False}, "after": {"present": True, "value": chosen}}})
        self.assertTrue(res["ok"])
        self.assertEqual(sp._read_shell_json()["defaultApps"], chosen)
        exported = Path(sp.export_profile("Apps", include_assets=False)["path"])
        self.assertNotIn("defaultApps", exported.read_text())
        self.assertNotIn("helium.desktop", exported.read_text())
        portable = self.root / "portable-apps.json"
        portable.write_text(json.dumps({
            "format": sp.PROFILE_FORMAT, "version": 1,
            "shell": {"barHeight": 50, "defaultApps": {"terminal": "xterm"}},
        }))
        sp.apply_profile(str(portable))
        self.assertEqual(sp._read_shell_json()["defaultApps"], chosen)

    def test_export_identifies_the_base_without_exposing_local_names(self):
        self._seed_shell({"lookId":"system:windows"})
        path = Path(sp.export_profile("Tema", include_assets=False)["path"])
        self.assertEqual(tomllib.loads(path.read_text())["meta"]["base"], "system:windows")
        old = "custom:pessoal"
        self._seed_shell({"lookId":old, "barTheme":"material"})
        custom = Path(sp.export_profile("Novo", include_assets=False)["path"])
        self.assertNotIn(old, custom.read_text())
        self.assertEqual(tomllib.loads(custom.read_text())["meta"]["base"], "profile")
        plan = sp.inspect_profile(str(path))
        self.assertNotIn(old, json.dumps(plan["diff"]))
        sp.apply_profile(str(path), plan_token=plan["planToken"])
        self.assertEqual(json.loads(sp.shell_json_path().read_text())["lookId"], "system:windows")
        sp.undo_profile()
        self.assertEqual(json.loads(sp.shell_json_path().read_text())["lookId"], old)

    def test_excluding_backdrop_detects_presence_without_reading_image(self) -> None:
        self._seed_shell()
        bundle = self.root / "only-image"
        bundle.mkdir()
        _make_png(bundle / "background.png")
        profile = bundle / "profile.json"
        profile.write_text(json.dumps({
            "format": sp.PROFILE_FORMAT, "version": 1,
            "shell": {"barHeight": 55}, "backdrop": {"wallpaper": "background.png"},
        }))
        with patch.object(sp, "_asset_bytes", side_effect=AssertionError("asset read")):
            plan = sp.inspect_profile(str(profile), include_backdrop=False)
            self.assertTrue(plan["hasBackdrop"])
            self.assertEqual(plan["effectiveBackdrop"], {})
            sp.apply_profile(str(profile), include_backdrop=False, plan_token=plan["planToken"])
        state = json.loads(sp.shell_json_path().read_text())
        self.assertEqual(state["wallpaper"], str(self.wall1))

    def test_import_ignores_local_paths_missing_references_and_invalid_image(self) -> None:
        self._seed_shell({"portraitPath": str(self.avatar1)})
        bundle = self.root / "bundle"
        bundle.mkdir()
        (bundle / "fake.png").write_text("not an image")
        profile = bundle / "profile.json"
        profile.write_text(json.dumps({
            "format": sp.PROFILE_FORMAT, "version": 1,
            "shell": {"barHeight": 55},
            "backdrop": {"wallpaper": str(self.wall2), "avatar": "missing.png", "portrait": "fake.png"},
        }))
        preview = sp.inspect_profile(str(profile))
        self.assertEqual(len(preview["warnings"]), 3)
        sp.apply_profile(str(profile))
        state = json.loads(sp.shell_json_path().read_text())
        self.assertEqual(state["avatarPath"], str(self.avatar1))
        self.assertEqual(state["portraitPath"], str(self.avatar1))
        self.assertEqual(state["wallpaper"], str(self.wall1))

    def test_undo_preserves_later_personal_shell_changes_and_ignores_legacy_jay(self) -> None:
        before = self._seed_shell()
        profile = self.root / "profile.json"
        profile.write_text(json.dumps({
            "format": sp.PROFILE_FORMAT, "version": 1,
            "shell": {"barHeight": 55, "barEdge": "left"},
            "jay": {"theme_border_width": 9},
        }))
        applied = sp.apply_profile(str(profile), connector="VO-Lab")
        self.assertTrue(applied["ok"])
        self.assertFalse(applied["appliedJay"])
        self.assertTrue(any("Ajustes do Jay" in w and "ignorados" in w
                            for w in applied["warnings"]))
        self.assertNotIn("Minha nota secreta", sp.undo_path().read_text())
        self.assertEqual(json.loads(sp.undo_path().read_text())["jay"], {})
        self.assertNotIn("theme_border_width", sp.undo_path().read_text())
        current = json.loads(sp.shell_json_path().read_text())
        updated = dict(current, notes=["Nota nova"], slots=["app:nova"],
                       todos=[{"name": "Tarefa nova"}], barHeight=57)
        sp.shell_json_path().write_text(json.dumps(updated))
        sp.undo_profile()
        restored = json.loads(sp.shell_json_path().read_text())
        self.assertEqual(restored["notes"], ["Nota nova"])
        self.assertEqual(restored["slots"], ["app:nova"])
        self.assertEqual(restored["todos"], [{"name": "Tarefa nova"}])
        self.assertEqual(restored["barEdge"], before["barEdge"])
        self.assertEqual(restored["barHeight"], 57)

    def test_welcome_is_local_only_even_if_first_launch_uses_a_profile(self):
        profile = self.root / "appearance.json"
        profile.write_text(json.dumps({
            "format": sp.PROFILE_FORMAT, "version": 1,
            "shell": {"barHeight": 55, "welcomeSeen": True},
        }))
        sp.apply_profile(str(profile))
        self.assertIs(sp._read_shell_json()["welcomeSeen"], False)
        self.assertNotIn("welcomeSeen", sp.undo_path().read_text())
        def mark(value):
            return sp.save_local({"welcomeSeen": {
                "before": {"present": True, "value": False},
                "after": {"present": True, "value": value},
            }})
        with self.assertRaises(sp.ProfileError):
            mark(1)
        self.assertTrue(mark(True)["ok"])
        sp.undo_profile()
        self.assertIs(sp._read_shell_json()["welcomeSeen"], True)
        self.assertNotIn("welcomeSeen", sp._clean_shell_section(sp._read_shell_json()))

    def test_city_requires_trimmed_name_and_in_range_finite_coordinates(self):
        self._seed_shell()
        for valid in (
            {"name": "Recife", "lat": -8.05, "lon": -34.9},
            {"name": "  Cabedelo  ", "lat": 90, "lon": -180},
            {"name": "Polo", "lat": -90, "lon": 180},
        ):
            self.assertTrue(sp._valid_local_value("city", valid), valid)
        for invalid in (
            None, {}, "Recife", [],
            {"name": "", "lat": 0, "lon": 0},
            {"name": "   ", "lat": 0, "lon": 0},
            {"name": 3, "lat": 0, "lon": 0},
            {"name": "Recife", "lat": 90.01, "lon": 0},
            {"name": "Recife", "lat": -90.01, "lon": 0},
            {"name": "Recife", "lat": 0, "lon": 180.01},
            {"name": "Recife", "lat": 0, "lon": -180.01},
            {"name": "Recife", "lat": float("nan"), "lon": 0},
            {"name": "Recife", "lat": 0, "lon": float("inf")},
            {"name": "Recife", "lat": True, "lon": 0},
            {"name": "Recife", "lat": "0", "lon": 0},
        ):
            self.assertFalse(sp._valid_local_value("city", invalid), invalid)
            with self.assertRaises(sp.ProfileError, msg=str(invalid)):
                sp.save_local({"city": {
                    "before": {"present": True, "value": {"name": "Recife", "lat": -8.05, "lon": -34.9}},
                    "after": {"present": True, "value": invalid},
                }})
        updated = sp.save_local({"city": {
            "before": {"present": True, "value": {"name": "Recife", "lat": -8.05, "lon": -34.9}},
            "after": {"present": True, "value": {"name": "Olinda", "lat": -8.01, "lon": -34.85}},
        }})
        self.assertTrue(updated["ok"])
        self.assertEqual(sp._read_shell_json()["city"], {"name": "Olinda", "lat": -8.01, "lon": -34.85})

    def test_new_widgets_keep_layout_but_not_file_authorizations(self):
        document=sp._clean_shell_section({
            "positions":{"metricCpu":{"x":0.45,"y":0.42,"zoom":1.2},
                         "metricRam":{"x":0.1,"y":-1},"unlisted":{"x":1,"y":0}},
            "tuning":{"metricCpu":"minimal","metricTemp":"ring","searchFolder1":"/private",
                      "metricDisk":"invalid","metricRam":"graph","searchFiles":True},
            "deviceOptions":{"searchFolder1":"/private"},"trailBest":55})
        self.assertNotIn("trailBest",document)
        self.assertTrue(sp._valid_local_value("trailBest",55))
        for invalid in (-1,False,"55",10001):
            self.assertFalse(sp._valid_local_value("trailBest",invalid))
        self.assertEqual(document["positions"],{"metricCpu":{"x":.45,"y":.42,"zoom":1.2},
                                                  "metricRam":{"x":.1,"y":0,"zoom":1}})
        self.assertEqual(document["tuning"],{"metricCpu":"minimal","metricTemp":"ring","metricRam":"graph"})
        self.assertNotIn("deviceOptions",document)
        self.assertNotIn("/private",json.dumps(document))

    def test_update_panel_is_optional_and_roundtrips_as_a_layout_only(self):
        defaults = sp._preference_index()["controlActions"]
        self.assertEqual(defaults["value"], ["capture","clipboard","display"])
        groups = [["updates"], ["menu"], ["controls", "agenda"]]
        shortcuts = ["capture", "updates", "display"]
        self._seed_shell({"groups": groups, "tuning": {"controlActions": shortcuts},
                          "updateResults": [{"name": "private-package"}]})
        exported = Path(sp.export_profile("Leitura local", include_assets=False)["path"])
        self.assertNotIn("private-package", exported.read_text())
        doc = tomllib.loads(exported.read_text())["shell"]
        self.assertEqual(doc["groups"], groups)
        self.assertEqual(doc["tuning"]["controlActions"], shortcuts)
        self.assertFalse(sp._valid_groups([["updates"],["updates"],[]]))

    def test_application_icon_theme_is_local_bounded_and_absent_from_exports(self):
        self._seed_shell()
        field = sp._preference_index()["appIconTheme"]
        self.assertTrue(field["local"])
        self.assertEqual(field["value"], "")
        for bad in (None, True, "x"*129, "unix:/tmp", "A/B", ".", "../x", "A..B",
                    "A\\B", "a\n", "o que", "<style>", "$HOME", "file:///a"):
            self.assertFalse(sp._valid_preference(field,bad), bad)
        for good in ("", "Adwaita", "Breeze.dusk+1", "X"*128):
            self.assertTrue(sp._valid_preference(field,good), good)
        choice = {"appIconTheme":"private-test-theme"}
        self.assertTrue(sp.save_local({"deviceOptions":{"before":{"present":False},
                                              "after":{"present":True,"value":choice}}})["ok"])
        exported = Path(sp.export_profile("Ícones", include_assets=False)["path"])
        self.assertNotIn("private-test-theme", exported.read_text())
        self.assertEqual(sp._read_shell_json()["deviceOptions"],choice)

    def test_tuning_roundtrip_and_local_device_options(self):
        self._seed_shell()
        local = {"trayEnabled": True, "volumeLimit": 140, "trayHidden": "confidential.id",
                 "videoWallpaperSound": True, "videoWallpaperVolume": 37}
        tweaks = {"clockSeconds": True, "controlActions": ["clipboard", "notices", "display"]}
        def set_options(key, value):
            return sp.save_local({key: {"before": {"present": False},
                                        "after": {"present": True, "value": value}}})
        for key, raw in (("tuning", local), ("deviceOptions", tweaks), ("tuning", {"barOutline": True}),
                         ("tuning", {"controlActions": ["menu"]*3}), ("deviceOptions", {"volumeLimit": 126})):
            with self.assertRaises(sp.ProfileError):
                set_options(key, raw)
        self.assertTrue(set_options("deviceOptions", local)["ok"])
        self.assertTrue(set_options("tuning", tweaks)["ok"])
        exported = Path(sp.export_profile("Detalhes", include_assets=False)["path"])
        self.assertNotIn("confidential", exported.read_text())
        self.assertEqual(tomllib.loads(exported.read_text())["shell"]["tuning"], tweaks)
        profile = self.root / "layout.json"
        profile.write_text(json.dumps({"format": sp.PROFILE_FORMAT, "version": 1,
                           "shell": {"tuning": {"trayLimit": 7, "clockSeconds": False, **local},
                                     "deviceOptions": {"volumeLimit": 40}}}))
        sp.apply_profile(str(profile))
        self.assertEqual(sp._read_shell_json()["deviceOptions"], local)
        self.assertEqual(sp._read_shell_json()["tuning"], {"trayLimit": 7})
        self.assertNotIn("confidential", sp.undo_path().read_text())
        sp.undo_profile()
        self.assertEqual(sp._read_shell_json()["tuning"], tweaks)
        self.assertEqual(sp._read_shell_json()["deviceOptions"], local)

    def test_wellbeing_is_private_and_bounded(self):
        self._seed_shell()
        day = {"day": "2026-12-15", "apps": [{"id": "example.confidential", "seconds": 132}]}
        log = [day]
        def persist(value):
            return sp.save_local({"wellnessLog": {"before": {"present": False},
                                                 "after": {"present": True, "value": value}}})
        for bad in (None, {}, "log", [day, day], [day] * 8, [dict(day, day="2026-02-30")],
                    [dict(day, title="Private")], [dict(day, apps=day["apps"]*2)],
                    [dict(day, apps=[{"id": "example.A", "seconds": 5, "title": "file"}])],
                    [dict(day, apps=[{"id": "a"+str(i), "seconds": 1} for i in range(81)])],
                    *([dict(day, apps=[{"id": key, "seconds": value}])] for key, value in
                      (("a", False), ("a", 86401), ("a", -1), ("a", 12.1), ("a", "1"),
                       (None, 10), ("x\nx", 1), ("z"*101, 1)))):
            with self.assertRaises(sp.ProfileError, msg=str(bad)[:100]):
                persist(bad)
        self.assertTrue(persist(log)["ok"])
        self.assertEqual(sp._read_shell_json()["wellnessLog"], log)
        exported = Path(sp.export_profile("Atividade", include_assets=False)["path"])
        self.assertNotIn("confidential", exported.read_text())
        profile = self.root / "portable.json"
        profile.write_text(json.dumps({"format": sp.PROFILE_FORMAT, "version": 1,
                           "shell": {"barHeight": 57, "wellnessLog": [],
                                     "deviceOptions": {"wellbeingEnabled": True}}}))
        sp.apply_profile(str(profile))
        self.assertEqual(sp._read_shell_json()["wellnessLog"], log)
        self.assertNotIn("wellbeingEnabled", sp._read_shell_json().get("deviceOptions", {}))
        self.assertNotIn("confidential", sp.undo_path().read_text())
        sp.undo_profile()
        self.assertEqual(sp._read_shell_json()["wellnessLog"], log)

    def test_button_slots(self):
        options = {"button3File": "/tmp/private.png", "button4Left": "timer", "button1Middle": "volume-up",
                   "button4Right": "exec", "button6Text": "Anotar", "button7Text": "fora"}
        self.assertEqual(sp._clean_preferences(options, False),
                         {"button4Left": "timer", "button1Middle": "volume-up", "button6Text": "Anotar"})
        self.assertEqual(sp._clean_preferences(options, True), {"button3File": "/tmp/private.png"})
        for slot in range(1, 7):
            for key in ("Left", "Middle", "Right", "Up", "Down"):
                spec = sp._preference_index()[f"button{slot}{key}"]
                self.assertFalse(sp._valid_preference(spec, "exec /bin/true"))
                self.assertTrue(sp._valid_preference(spec, "dashboard"))

    def test_preference_types(self):
        for spec in sp._preference_index().values():
            self.assertTrue(sp._valid_preference(spec, spec["value"]),spec["id"])
            self.assertFalse(sp._valid_preference(spec, None),spec["id"])
            self.assertFalse(sp._valid_preference(spec, {}),spec["id"])
        for raw in ({"volumeLimit": False}, {"trayHidden": "folder/secret"}, {"barHide": 0},
                    {"clockTime": "\0"}, {"clockSeconds": 1}, {"barSpacing": 2.2}):
            self.assertEqual(sp._clean_preferences(raw, True), {})
            self.assertEqual(sp._clean_preferences(raw, False), {})

    def test_language_is_local_and_not_replaced_by_import_or_undo(self):
        before = self._seed_shell()
        self.assertNotIn("language", before)
        def choose(code):
            return sp.save_local({"language": {
                "before": {"present": False},
                "after": {"present": True, "value": code},
            }})
        for invalid in (None, True, ["en"], "en_US", "pt", "../en"):
            with self.assertRaises(sp.ProfileError):
                choose(invalid)
        self.assertEqual(sp._read_shell_json(), before)
        self.assertTrue(choose("en")["ok"])
        self.assertEqual(sp._read_shell_json(), dict(before, language="en"))
        profile = self.root / "theme.json"
        profile.write_text(json.dumps({
            "format": sp.PROFILE_FORMAT, "version": 1,
            "shell": {"barHeight": 57, "language": "pt-BR"},
        }))
        sp.apply_profile(str(profile))
        self.assertEqual(sp._read_shell_json()["language"], "en")
        self.assertNotIn("language", sp.undo_path().read_text())
        self.assertNotIn("language", sp._clean_shell_section(sp._read_shell_json()))
        sp.undo_profile()
        self.assertEqual(sp._read_shell_json()["language"], "en")

    def test_first_save_without_an_editor_marks_a_fresh_profile(self):
        sp.save_local({"barHeight": {
            "before": {"present": False}, "after": {"present": True, "value": 41},
        }})
        self.assertIs(sp._read_shell_json()["welcomeSeen"], False)

    def test_first_undo_uses_snapshot_and_noop_does_not_replace_journal(self) -> None:
        profile = self.root / "profile.json"
        profile.write_text(json.dumps({
            "format": sp.PROFILE_FORMAT, "version": 1, "shell": {"barHeight": 55},
        }))
        original = {"barHeight": 42, "notes": ["private"]}
        plan = sp.inspect_profile(str(profile), snapshot=original)
        sp.apply_profile(str(profile), snapshot=original, plan_token=plan["planToken"])
        old_undo = sp.undo_path().read_bytes()
        unchanged = sp.apply_profile(str(profile))
        self.assertFalse(unchanged["changed"])
        self.assertEqual(sp.undo_path().read_bytes(), old_undo)
        sp.undo_profile()
        restored = json.loads(sp.shell_json_path().read_text())
        self.assertEqual(restored["barHeight"], 42)
        self.assertNotIn("notes", restored)

    def test_legacy_jay_toml_is_ignored_with_warning_and_undo_restores_shell(self) -> None:
        self._seed_shell()
        profile = self.root / "legacy-jay.toml"
        profile.write_text(
            'format = "mafu-shell-profile"\n'
            'version = 1\n'
            '[meta]\n'
            'name = "Legado"\n'
            '[shell]\n'
            'barHeight = 55\n'
            '[jay]\n'
            'theme_border_width = 9\n',
            encoding="utf-8",
        )
        inspected = sp.inspect_profile(str(profile))
        self.assertTrue(inspected["ok"])
        self.assertFalse(inspected["hasJay"])
        self.assertTrue(any("Ajustes do Jay" in w and "ignorados" in w
                            for w in inspected["warnings"]))
        result = sp.apply_profile(str(profile))
        self.assertTrue(result["ok"])
        self.assertFalse(result["appliedJay"])
        self.assertTrue(any("Ajustes do Jay" in w and "ignorados" in w
                            for w in result["warnings"]))
        journal = json.loads(sp.undo_path().read_text())
        self.assertEqual(journal["jay"], {})
        self.assertNotIn("theme_border_width", sp.undo_path().read_text())
        self.assertEqual(json.loads(sp.shell_json_path().read_text())["barHeight"], 55)
        sp.undo_profile()
        self.assertEqual(json.loads(sp.shell_json_path().read_text())["barHeight"], 48)

    def test_colliding_names_do_not_overwrite_and_delete_preserves_neighbors(self) -> None:
        self._seed_shell()
        first = Path(sp.export_profile("Perfil Órbita", include_assets=False)["path"])
        second = Path(sp.export_profile("Perfil orbita", include_assets=False)["path"])
        self.assertNotEqual(first, second)
        other = first.parent / "documento.txt"
        other.write_text("não pertence ao perfil")
        sp.delete_profile(str(first))
        self.assertFalse(first.exists())
        self.assertTrue(other.is_file())
        self.assertTrue(second.is_file())
        with self.assertRaises(sp.ProfileError):
            sp.delete_profile(str(other))

    def test_stdin_cli_preserves_legacy_response(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "-"], input='{"op":"list"}\n',
            capture_output=True, text=True, env=os.environ.copy(), timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(json.loads(proc.stdout)["ok"])

    def test_legacy_profile_cannot_toggle_personal_surfaces(self) -> None:
        original = {key: False for key in sp.PRIVATE_VISIBILITY_FLAGS}
        self._seed_shell(original)
        profile = self.root / "legacy.json"
        profile.write_text(json.dumps({
            "format": sp.PROFILE_FORMAT, "version": 1,
            "shell": {"barHeight": 54, **dict.fromkeys(original, True)},
        }))
        inspected = sp.inspect_profile(str(profile), include_backdrop=False)
        self.assertEqual([item["key"] for item in inspected["diff"]], ["barHeight"])
        self.assertTrue(any("privacidade" in warning for warning in inspected["warnings"]))
        sp.apply_profile(str(profile), include_backdrop=False, plan_token=inspected["planToken"])
        after = json.loads(sp.shell_json_path().read_text())
        self.assertEqual(after["barHeight"], 54)
        self.assertTrue(all(after[key] is False for key in original))
        exported = Path(sp.export_profile("Portável", include_assets=False)["path"])
        portable = tomllib.loads(exported.read_text())["shell"]
        self.assertTrue(original.keys().isdisjoint(portable))

    def test_legacy_privacy_only_profile_is_a_safe_noop(self) -> None:
        self._seed_shell({"lockMedia": False})
        profile = self.root / "private.toml"
        profile.write_text(f'format = "{sp.PROFILE_FORMAT}"\nversion = 1\n[shell]\nlockMedia = true\n')
        self.assertEqual(sp.inspect_profile(str(profile))["diff"], [])
        self.assertFalse(sp.apply_profile(str(profile))["changed"])
        self.assertFalse(sp.undo_path().exists())

    def test_spacing_and_photo_ownership_stay_local(self):
        values = {"barGapBeforeConcave": 20, "presetPhotos": {"avatar": "/a.jpg", "portrait": ""}}
        self._seed_shell()
        result = sp.save_local({key: {"before": {"present": False}, "after": {"present": True, "value": value}}
                                for key, value in values.items()})
        self.assertTrue(result["ok"])
        saved = json.loads(sp.shell_json_path().read_text())
        for key, value in values.items():
            self.assertEqual(saved[key], value)
            self.assertNotIn(key, sp._clean_shell_section(saved))
        for bad in (-2, 65, False, "1"):
            self.assertFalse(sp._valid_local_value("barGapBeforeConcave", bad))
        for bad in ([], {"file": "/a"}, {"avatar": 42}, {"portrait": "file"}, {"avatar": "/a\0b"}):
            self.assertFalse(sp._valid_local_value("presetPhotos", bad))

    def test_local_three_way_merge_rejects_entire_conflicting_patch(self) -> None:
        old = self._seed_shell()
        self._seed_shell({"barHeight": 54, "notes": ["anotação feita no outro painel"]})
        previous_bytes = sp.shell_json_path().read_bytes()
        update = lambda before, after: {"before": {"present": True, "value": before},
                                         "after": {"present": True, "value": after}}
        result = sp.save_local({"barEdge": update(old["barEdge"], "top")})
        self.assertTrue(result["changed"])
        self.assertEqual(result["previousRevision"], hashlib.md5(previous_bytes, usedforsecurity=False).hexdigest())
        self.assertEqual(result["revision"], hashlib.md5(sp.shell_json_path().read_bytes(), usedforsecurity=False).hexdigest())
        state = json.loads(sp.shell_json_path().read_text())
        self.assertEqual(state["barHeight"], 54)
        self.assertEqual(state["notes"], ["anotação feita no outro painel"])
        expected = sp.shell_json_path().read_bytes()
        rejected = sp.save_local({"barHeight": update(48, 55), "barEdge": update("top", "left")})
        self.assertFalse(rejected["ok"])
        self.assertTrue(rejected["conflict"])
        self.assertEqual(rejected["conflictKeys"], ["barHeight"])
        self.assertEqual(sp.shell_json_path().read_bytes(), expected)
        self.assertFalse(sp.save_local({"barEdge": update(old["barEdge"], "top")})["changed"])

    def test_local_stdin_persists_note_without_echoing_it(self) -> None:
        self._seed_shell()
        new_note = "nota privada da UI"
        patch_data = {"op": "saveLocal", "changes": {
            "notes": {"before": {"present": True, "value": ["Minha nota secreta"]},
                      "after": {"present": True, "value": [new_note]}},
        }}
        proc = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "-"], input=json.dumps(patch_data) + "\n",
            capture_output=True, text=True, env=os.environ.copy(), timeout=30,
        )
        self.assertTrue(json.loads(proc.stdout)["changed"])
        self.assertNotIn(new_note, proc.stdout + proc.stderr)
        self.assertNotIn("Minha nota secreta", proc.stdout + proc.stderr)
        self.assertEqual(json.loads(sp.shell_json_path().read_text())["notes"], [new_note])

    def test_partial_deck_switch_preserves_layouts_and_undo(self) -> None:
        before = self._seed_shell({"deckStyle": 0})
        profile = self.root / "deck.json"
        profile.write_text(json.dumps({
            "format": sp.PROFILE_FORMAT, "version": 1, "shell": {"deckStyle": 1},
        }))
        self.assertEqual(sp.inspect_profile(str(profile))["effectiveShell"]["groups"], before["bars"][1])
        sp.apply_profile(str(profile))
        after = json.loads(sp.shell_json_path().read_text())
        self.assertEqual(after["groups"], before["bars"][1])
        self.assertEqual(after["bars"], before["bars"])
        sp.undo_profile()
        undo = json.loads(sp.shell_json_path().read_text())
        self.assertEqual(undo["groups"], before["groups"])
        self.assertEqual(undo["bars"], before["bars"])
        self.assertEqual(undo["deckStyle"], 0)

    def test_undo_palette_ignores_matugen_refresh_but_respects_manual_palette(self) -> None:
        before = self._seed_shell({"dynamicColors": False})
        profile = self.root / "dynamic.json"
        profile.write_text(json.dumps({
            "format": sp.PROFILE_FORMAT, "version": 1, "shell": {"dynamicColors": True},
        }))
        new_colors = dict(before["colors"], primary="#ff00aa")
        for manual in (False, True):
            with self.subTest(manual=manual):
                self._seed_shell({"dynamicColors": False})
                sp.apply_profile(str(profile))
                after = json.loads(sp.shell_json_path().read_text())
                self.assertTrue(after["follow"])
                after["colors"] = new_colors
                if manual:
                    after["dynamicColors"], after["follow"] = False, False
                sp.shell_json_path().write_text(json.dumps(after))
                sp.undo_profile()
                undo = json.loads(sp.shell_json_path().read_text())
                self.assertFalse(undo["follow"])
                self.assertFalse(undo["dynamicColors"])
                self.assertEqual(undo["colors"], new_colors if manual else before["colors"])

    def test_oled_backdrop_roundtrip_and_widget_glass_label(self) -> None:
        self.assertEqual(sp.SHELL_LABELS["widgetGlass"], "Vidro nos widgets")
        self.assertIn("oled", sp.BACKDROP_KEYS)
        self._seed_shell({"follow": True, "oled": True, "widgetGlass": True})
        exported = Path(sp.export_profile("OLED Dinâmico", include_assets=False)["path"])
        spec = tomllib.loads(exported.read_text(encoding="utf-8"))
        self.assertIs(spec["backdrop"]["oled"], True)
        self.assertIs(spec["shell"]["widgetGlass"], True)

        self._seed_shell({"follow": True, "oled": False, "widgetGlass": False})
        plan = sp.inspect_profile(str(exported))
        self.assertIs(plan["effectiveBackdrop"]["oled"], True)
        self.assertTrue(any(item["key"] == "widgetGlass" and item["label"] == "Vidro nos widgets" for item in plan["diff"]))
        self.assertTrue(any(item["key"] == "oled" for item in plan["diff"]))

        sp.apply_profile(str(exported), plan_token=plan["planToken"])
        applied = json.loads(sp.shell_json_path().read_text(encoding="utf-8"))
        self.assertIs(applied["oled"], True)
        self.assertIs(applied["widgetGlass"], True)

        sp.undo_profile()
        restored = json.loads(sp.shell_json_path().read_text(encoding="utf-8"))
        self.assertIs(restored["oled"], False)
        self.assertIs(restored["widgetGlass"], False)

        self._seed_shell({"follow": True, "oled": False})
        plain = Path(sp.export_profile("Sem OLED", include_assets=False)["path"])
        plain_spec = tomllib.loads(plain.read_text(encoding="utf-8"))
        self.assertIs(plain_spec["backdrop"]["oled"], False)
        self._seed_shell({"follow": True, "oled": True})
        clear_plan = sp.inspect_profile(str(plain))
        self.assertIs(clear_plan["effectiveBackdrop"]["oled"], False)
        self.assertTrue(any(item["key"] == "oled" for item in clear_plan["diff"]))
        sp.apply_profile(str(plain), plan_token=clear_plan["planToken"])
        cleared = json.loads(sp.shell_json_path().read_text(encoding="utf-8"))
        self.assertIs(cleared["oled"], False)
        sp.undo_profile()
        back = json.loads(sp.shell_json_path().read_text(encoding="utf-8"))
        self.assertIs(back["oled"], True)


if __name__ == "__main__":
    unittest.main()
