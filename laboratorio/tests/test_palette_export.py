"""Exportador de temas local. Sem apps reais, rede, IPC ou dados pessoais."""
from __future__ import annotations

import base64
import configparser
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1]
SCRIPT = LAB / "palette_export.py"
sys.path.insert(0, str(LAB))
import palette_export as pe

PALETTE = {
    "primary": "#c1c1ff",
    "on_primary": "#292a60",
    "secondary": "#c6c4dd",
    "tertiary": "#e9b9d3",
    "primary_container": "#404178",
    "surface": "#131318",
    "on_surface": "#e5e1e9",
    "surface_container_highest": "#35343a",
    "source_color": "#25265c",
}
LIGHT_PALETTE = {
    "primary": "#6750a4",
    "on_primary": "#ffffff",
    "secondary": "#625b71",
    "tertiary": "#7d5260",
    "primary_container": "#eaddff",
    "surface": "#fef7ff",
    "on_surface": "#1d1b20",
    "surface_container_highest": "#e6e0e9",
}
BUILTIN_FORMATS = ["gtk", "qt", "kitty", "alacritty", "foot", "ghostty",
                   "hyprland", "waybar", "vscode", "css", "json", "terminal",
                   "emacs", "neovim", "wezterm", "zed", "firefox", "pywal",
                   "discord", "fcitx5", "qtct"]
NEW_FORMATS = ["emacs", "neovim", "wezterm", "zed", "firefox", "pywal",
               "discord", "fcitx5", "qtct"]
NEW_NAMES = ["ananta-theme.el", "ananta.lua", "wezterm.toml", "zed-theme.json",
             "firefox-userChrome.css", "pywal-colors.json", "discord.css",
             "fcitx5-theme.conf", "qtct-colors.conf"]
BUILTIN_NAMES = sorted([
    "gtk-3.0.css", "gtk-4.0.css", "kde.colors", "qt.qss", "kitty.conf",
    "alacritty.toml", "foot.ini", "ghostty.conf", "hyprland.conf", "waybar.css",
    "vscode-theme.json", "colors.css", "palette.json", "base16.yaml",
] + NEW_NAMES)
KEYS = {"ok", "files", "directory", "reason", "preview", "canUndo"}
REASONS = {"", "invalid", "unsafe", "missing", "conflict", "template",
           "permission", "failed", "backup", "limit"}
HEX = re.compile(r"#[0-9a-f]{6}")
ENV = {"HOME": "/nonexistent", "PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "MAFU_NESTED": "1"}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def tree(root: Path) -> dict:
    """Foto fiel de arquivos, modos, symlinks e diretorios (sem seguir links)."""
    root = Path(root)
    if not root.exists() and not root.is_symlink():
        return {}
    result = {}
    for base, dirs, files in os.walk(root, followlinks=False):
        for name in sorted(dirs):
            path = os.path.join(base, name)
            rel = os.path.relpath(path, root)
            info = os.lstat(path)
            if stat.S_ISLNK(info.st_mode):
                result[rel] = ("link", os.readlink(path))
            else:
                result[rel] = ("dir", stat.S_IMODE(info.st_mode))
        for name in sorted(files):
            path = os.path.join(base, name)
            rel = os.path.relpath(path, root)
            info = os.lstat(path)
            if stat.S_ISLNK(info.st_mode):
                result[rel] = ("link", os.readlink(path))
            else:
                result[rel] = ("file", stat.S_IMODE(info.st_mode), Path(path).read_bytes())
    return result


def visible(root: Path) -> dict:
    """Como tree(), mas ignora o manifesto interno .ananta-state.json."""
    return {k: v for k, v in tree(root).items() if Path(k).name != pe.STATE_NAME}


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="ananta-palette-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.dest = self.root / "dest"
        self.dest.mkdir()
        self.ananta = self.dest / "Ananta"
        self.templates = self.root / "templates"
        self.templates.mkdir()

    def assert_contract(self, response):
        self.assertIsInstance(response, dict)
        self.assertEqual(set(response), KEYS)
        self.assertIsInstance(response["ok"], bool)
        self.assertIsInstance(response["files"], list)
        self.assertTrue(all(isinstance(name, str) for name in response["files"]))
        self.assertEqual(response["files"], sorted(response["files"]))
        self.assertIsInstance(response["directory"], str)
        self.assertIsInstance(response["reason"], str)
        self.assertIn(response["reason"], REASONS)
        self.assertIsInstance(response["preview"], str)
        self.assertIsInstance(response["canUndo"], bool)
        if response["ok"]:
            self.assertEqual(response["reason"], "")
        else:
            self.assertEqual(response["files"], [])
            self.assertEqual(response["preview"], "")
            self.assertNotEqual(response["reason"], "")

    def call(self, **fields):
        payload = {"action": "preview", "colors": PALETTE, "dark": True,
                   "formats": ["kitty"], "directory": str(self.dest)}
        payload.update(fields)
        response = pe.handle(payload)
        self.assert_contract(response)
        return response

    def write(self, **fields):
        return self.call(action="write", **fields)

    def undo(self, directory=None):
        return self.call(action="undo", directory=str(self.dest) if directory is None else directory)

    def cli(self, payload=None, raw=None, cwd=None):
        data = raw if raw is not None else json.dumps(payload).encode("utf-8")
        workdir = Path(cwd) if cwd else self.root
        proc = subprocess.run([sys.executable, "-B", str(SCRIPT)], input=data,
                              cwd=str(workdir), env=ENV, capture_output=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        self.assertEqual(proc.stderr, b"")
        text = proc.stdout.decode("utf-8")
        lines = text.splitlines()
        self.assertEqual(len(lines), 1, text[:300])
        response = json.loads(lines[0])
        self.assert_contract(response)
        return response

    def put_template(self, name, content):
        path = self.templates / name
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
        return path

    def managed_files(self, ananta=None):
        folder = self.ananta if ananta is None else ananta
        return sorted(p.name for p in folder.iterdir()
                      if p.name != pe.STATE_NAME and not p.name.startswith(pe.TMP_PREFIX))


# ---------------------------------------------------------------------------
class PaletteTests(Base):
    def test_derived_roles_are_complete_and_valid(self):
        for dark in (True, False):
            roles = pe.derive_roles(pe.validate_colors({"primary": "#6750a4"}), dark)
            self.assertEqual(set(roles), set(pe.ROLE_ORDER))
            self.assertEqual(len(roles), 51)
            for name, value in roles.items():
                self.assertRegex(value, HEX, name)
        roles = pe.derive_roles(pe.validate_colors(PALETTE), True)
        for key, value in PALETTE.items():
            self.assertEqual(roles[key], value.lower())

    def test_derived_text_roles_have_contrast(self):
        for color in ("#c1c1ff", "#6750a4", "#ff0000", "#00ff00", "#ffffff", "#000000", "#808080"):
            for dark in (True, False):
                roles = pe.derive_roles(pe.validate_colors({"primary": color}), dark)
                for base in ("primary", "secondary", "tertiary", "primary_container",
                             "secondary_container", "tertiary_container", "error",
                             "error_container"):
                    self.assertGreaterEqual(pe._contrast(roles[base], roles["on_" + base]), 3.0,
                                            (color, dark, base))
                self.assertGreaterEqual(pe._contrast(roles["surface"], roles["on_surface"]), 3.0)
        # Quando o texto vem explicito, ele e preservado mesmo com contraste baixo.
        roles = pe.derive_roles(pe.validate_colors({"primary": "#c1c1ff", "on_primary": "#c1c1ff"}), True)
        self.assertEqual(roles["on_primary"], "#c1c1ff")

    def test_light_and_dark_differ(self):
        dark = pe.derive_roles(pe.validate_colors({"primary": "#6750a4"}), True)
        light = pe.derive_roles(pe.validate_colors({"primary": "#6750a4"}), False)
        self.assertNotEqual(dark["surface"], light["surface"])
        self.assertNotEqual(dark["surface_container_highest"], light["surface_container_highest"])

    def test_base16_and_ansi(self):
        roles = pe.derive_roles(pe.validate_colors(PALETTE), True)
        base16 = pe.base16_colors(roles)
        self.assertEqual(list(base16), list(pe.BASE16_KEYS))
        self.assertEqual(base16["base00"], roles["surface"])
        self.assertEqual(base16["base05"], roles["on_surface"])
        self.assertEqual(base16["base08"], roles["error"])
        self.assertEqual(base16["base0D"], roles["primary"])
        ansi = pe.ansi_colors(roles)
        self.assertEqual(len(ansi), 16)
        for value in ansi:
            self.assertRegex(value, HEX)

    def test_color_validation(self):
        pe.validate_colors({"primary": "#AABBCC"})
        bad_inputs = [
            None, [], {}, {"on_primary": "#ffffff"},
            {"primary": "red"}, {"primary": "#abc"}, {"primary": "#aabbccdd"},
            {"primary": "#aabbcg"}, {"primary": 123}, {"primary": None},
            {"primary": "#aabbcc", "desconhecido": "#ffffff"},
            {"primary": "#aabbcc", "PRIMARY": "#ffffff"},
        ]
        for colors in bad_inputs:
            with self.subTest(colors=colors):
                with self.assertRaises(pe.ExportError) as ctx:
                    pe.validate_colors(colors)
                self.assertEqual(ctx.exception.reason, "invalid")
        too_many = {f"k{i}": "#000000" for i in range(65)}
        with self.assertRaises(pe.ExportError) as ctx:
            pe.validate_colors(too_many)
        self.assertEqual(ctx.exception.reason, "limit")

    def test_template_engine_valid(self):
        roles = pe.derive_roles(pe.validate_colors(PALETTE), True)
        self.assertEqual(pe.render_template("{{primary}}", roles, "dark"), "#c1c1ff")
        self.assertEqual(pe.render_template("{{ primary.hex }}", roles, "dark"), "#c1c1ff")
        self.assertEqual(pe.render_template("{{primary.rgb}}", roles, "dark"), "rgb(193, 193, 255)")
        self.assertEqual(pe.render_template("{{mode}}|{{ mode }}", roles, "light"), "light|light")
        self.assertEqual(pe.render_template("{\"a\": {\"b\": 1}}", roles, "dark"),
                         "{\"a\": {\"b\": 1}}")
        self.assertEqual(pe.render_template("sem placeholders\n", roles, "dark"),
                         "sem placeholders\n")

    def test_template_engine_rejects_unsupported_syntax(self):
        roles = pe.derive_roles(pe.validate_colors(PALETTE), True)
        bad = [
            "{{primary", "{{primary {{mode}}", "{{}}", "{{ }}", "{{desconhecido}}",
            "{{mode.hex}}", "{{mode.rgb}}", "{{primary | upper}}", "{{primary.hex | upper}}",
            "{{primary + 1}}", "{{primary.hex.hex}}", "{{primary . hex}}", "{{ Primary }}",
            "{{primary\n}}", "{% include 'x' %}", "<* if {{ mode }} *>x<* endif *>",
            "{{#include segredo}}", "{{1primary}}", "{{primary!}}",
        ]
        for text in bad:
            with self.subTest(text=text):
                with self.assertRaises(pe.ExportError) as ctx:
                    pe.render_template(text, roles, "dark")
                self.assertEqual(ctx.exception.reason, "template")


# ---------------------------------------------------------------------------
class PreviewCliTests(Base):
    def test_preview_all_formats_does_not_write(self):
        self.put_template("sample.conf.tmpl",
                          "p={{primary}} h={{ primary.hex }} r={{primary.rgb}} m={{mode}}\n")
        formats = BUILTIN_FORMATS + ["custom"]
        before = tree(self.dest)
        response = self.call(formats=formats, directory=str(self.dest), templates=str(self.templates))
        self.assertTrue(response["ok"])
        self.assertEqual(response["files"], sorted(BUILTIN_NAMES + ["sample.conf"]))
        self.assertEqual(response["directory"], str(self.ananta))
        self.assertFalse(response["canUndo"])
        self.assertTrue(response["preview"].startswith("===== alacritty.toml ====="))
        self.assertIn("previa truncada", response["preview"])
        small = self.call(formats=["kitty", "custom"], templates=str(self.templates))
        self.assertTrue(small["ok"])
        self.assertIn("p=#c1c1ff h=#c1c1ff r=rgb(193, 193, 255) m=dark", small["preview"])
        self.assertIn("===== sample.conf =====", small["preview"])
        self.assertIn("===== kitty.conf =====", small["preview"])
        self.assertEqual(tree(self.dest), before)
        self.assertFalse(self.ananta.exists())

    def test_preview_works_with_unconfigured_or_missing_destination(self):
        dest = self.root / "ainda-nao-existe"
        response = self.call(formats=BUILTIN_FORMATS, directory=str(dest))
        self.assertTrue(response["ok"])
        self.assertEqual(response["directory"], str(dest / "Ananta"))
        self.assertEqual(response["files"], BUILTIN_NAMES)
        self.assertFalse(dest.exists())
        for missing in (None, ""):
            payload = {"action": "preview", "colors": PALETTE, "dark": True,
                       "formats": ["kitty", "css"]}
            if missing is not None:
                payload["directory"] = missing
            response = pe.handle(payload)
            self.assert_contract(response)
            self.assertTrue(response["ok"])
            self.assertEqual(response["directory"], "")
            self.assertEqual(response["files"], ["colors.css", "kitty.conf"])
            self.assertIn("background #131318", response["preview"])
            self.assertFalse(response["canUndo"])
        payload = {"action": "preview", "colors": PALETTE, "formats": ["kitty"]}
        self.assertTrue(pe.handle(payload)["ok"])

    def test_preview_is_deterministic_and_one_line_json_via_cli(self):
        payload = {"action": "preview", "colors": PALETTE, "dark": True,
                   "formats": BUILTIN_FORMATS, "directory": str(self.dest)}
        first = self.cli(payload, cwd=self.root)
        second = self.cli(payload, cwd=self.dest)
        self.assertEqual(first, second)
        self.assertEqual(first, pe.handle(payload))
        raw = subprocess.run([sys.executable, "-B", str(SCRIPT)], input=json.dumps(payload).encode(),
                             cwd=str(self.root), env=ENV, capture_output=True, timeout=30)
        self.assertEqual(raw.returncode, 0)
        self.assertEqual(raw.stdout.count(b"\n"), 1)
        self.assertTrue(raw.stdout.endswith(b"\n"))
        self.assertFalse(self.ananta.exists())

    def test_preview_truncation_limit(self):
        self.put_template("big.conf.tmpl", ("linha {{primary}} " + "x" * 40 + "\n") * 400)
        response = self.call(formats=["custom"], templates=str(self.templates),
                             directory=str(self.root / "nao-existe"))
        self.assertTrue(response["ok"])
        self.assertLessEqual(len(response["preview"]), pe.PREVIEW_MAX_CHARS + 40)
        self.assertIn("previa truncada", response["preview"])

    def test_cli_write_and_undo_round_trip(self):
        payload = {"action": "write", "colors": PALETTE, "dark": True,
                   "formats": ["kitty", "css"], "directory": str(self.dest)}
        response = self.cli(payload, cwd=self.dest)
        self.assertTrue(response["ok"])
        self.assertEqual(response["files"], ["colors.css", "kitty.conf"])
        self.assertEqual(response["directory"], str(self.ananta))
        self.assertTrue(response["canUndo"])
        self.assertEqual(self.managed_files(), ["colors.css", "kitty.conf"])
        undo_payload = {"action": "undo", "colors": LIGHT_PALETTE, "dark": False,
                        "formats": ["gtk"], "directory": str(self.dest)}
        response = self.cli(undo_payload, cwd=self.root)
        self.assertTrue(response["ok"])
        self.assertEqual(response["files"], ["colors.css", "kitty.conf"])
        self.assertFalse(response["canUndo"])
        self.assertFalse(self.ananta.exists())
        response = self.cli(undo_payload)
        self.assertFalse(response["ok"])
        self.assertEqual(response["reason"], "backup")
        # Caminho com acento nao quebra a saida de uma linha.
        accented = self.root / "destino-ç"
        accented.mkdir()
        response = self.cli({"action": "preview", "colors": PALETTE, "formats": ["kitty"],
                             "directory": str(accented)})
        self.assertTrue(response["ok"])
        self.assertEqual(response["directory"], str(accented / "Ananta"))

    def test_light_mode_preview_differs(self):
        dark = self.call(formats=["vscode", "css", "terminal"], dark=True)
        light = self.call(formats=["vscode", "css", "terminal"], colors=LIGHT_PALETTE, dark=False)
        self.assertNotEqual(dark["preview"], light["preview"])
        self.assertIn("color-scheme: light;", light["preview"])
        self.assertIn("variant: \"light\"", light["preview"])

    def test_cli_invalid_inputs_one_line_errors(self):
        cases = [
            (b"", "invalid"),
            (b"   ", "invalid"),
            (b"nao e json", "invalid"),
            (b"\xff\xfe", "invalid"),
            (b"[]", "invalid"),
            (b'"texto"', "invalid"),
            (b"null", "invalid"),
            (json.dumps({"action": "preview", "colors": PALETTE, "formats": ["kitty"],
                         "extra": 1}).encode(), "invalid"),
            (b" " * (pe.MAX_INPUT_BYTES + 5), "limit"),
        ]
        for raw, reason in cases:
            with self.subTest(raw=raw[:20]):
                response = self.cli(raw=raw)
                self.assertFalse(response["ok"])
                self.assertEqual(response["reason"], reason)

    def test_invalid_request_fields(self):
        bad = [
            {"action": "apply"}, {"action": None}, {"action": 1},
            {"formats": []}, {"formats": "gtk"}, {"formats": ["gtk", "gtk"]},
            {"formats": ["vim"]}, {"formats": [1]}, {"formats": BUILTIN_FORMATS + ["gtk"]},
            {"dark": "true"}, {"dark": 1}, {"dark": None},
            {"colors": None}, {"colors": []}, {"colors": {}}, {"colors": {"primary": "azul"}},
            {"directory": 123}, {"directory": "relativo/x"}, {"directory": "/tmp/../etc"},
            {"directory": "/tmp/./x"}, {"directory": "/tmp/a\x00b"},
            {"templates": "relativo", "formats": ["custom"]},
            {"templates": None, "formats": ["custom"]},
            {"templates": "", "formats": ["custom"]},
            {"templates": 5, "formats": ["custom"]},
        ]
        for extra in bad:
            with self.subTest(extra=extra):
                payload = {"action": "preview", "colors": PALETTE, "dark": True,
                           "formats": ["kitty"], "directory": str(self.dest)}
                payload.update(extra)
                response = pe.handle(payload)
                self.assert_contract(response)
                self.assertFalse(response["ok"])
                self.assertEqual(response["reason"], "invalid")
        # Para write/undo o destino e obrigatorio e nao pode ser vazio.
        for action in ("write", "undo"):
            for value in (None, "", 123, "relativo"):
                payload = {"action": action, "colors": PALETTE, "formats": ["kitty"]}
                if value is not None:
                    payload["directory"] = value
                response = pe.handle(payload)
                self.assert_contract(response)
                self.assertEqual(response["reason"], "invalid", (action, value))
        long_dir = "/" + "a" * (pe.MAX_PATH_CHARS + 1)
        response = self.call(directory=long_dir)
        self.assertFalse(response["ok"])
        self.assertEqual(response["reason"], "limit")
        response = self.call(colors={f"k{i}": "#000000" for i in range(65)})
        self.assertEqual(response["reason"], "limit")
        response = self.cli(raw=json.dumps({"action": "preview", "colors": PALETTE,
                                            "formats": ["kitty"], "directory": 7}).encode())
        self.assertEqual(response["reason"], "invalid")


# ---------------------------------------------------------------------------
class WriteFormatTests(Base):
    def test_write_rejects_duplicate_formats_and_writes_nothing(self):
        response = self.write(formats=BUILTIN_FORMATS + ["qt"])
        self.assertFalse(response["ok"])
        self.assertEqual(response["reason"], "invalid")
        self.assertFalse(self.ananta.exists())
        self.assertEqual(tree(self.dest), {})

    def test_write_all_builtin_formats_and_validate_fragments(self):
        response = self.write(formats=BUILTIN_FORMATS)
        self.assertTrue(response["ok"])
        self.assertEqual(response["files"], BUILTIN_NAMES)
        self.assertEqual(response["directory"], str(self.ananta))
        self.assertTrue(response["canUndo"])
        self.assertIn(f"{len(BUILTIN_NAMES)} arquivo(s) gravado(s) em {self.ananta}.", response["preview"])
        self.assertEqual(sorted(p.name for p in self.dest.iterdir()), ["Ananta"])
        self.assertEqual(sorted(p.name for p in self.ananta.iterdir()),
                         sorted(BUILTIN_NAMES + [pe.STATE_NAME]))
        self.assertFalse(any(name.startswith(pe.TMP_PREFIX) for name in os.listdir(self.ananta)))
        self.assertEqual(stat.S_IMODE(os.lstat(self.ananta).st_mode), 0o700)
        for name in BUILTIN_NAMES:
            self.assertEqual(stat.S_IMODE(os.lstat(self.ananta / name).st_mode), 0o644, name)
        self.assertEqual(stat.S_IMODE(os.lstat(self.ananta / pe.STATE_NAME).st_mode), 0o600)

        roles = pe.derive_roles(pe.validate_colors(PALETTE), True)
        # GTK 3 e 4: apenas @define-color com nomes e cores validos.
        for name in ("gtk-3.0.css", "gtk-4.0.css"):
            lines = (self.ananta / name).read_text(encoding="utf-8").splitlines()
            self.assertTrue(lines[0].startswith("/*"))
            defs = {}
            for line in lines[1:]:
                match = re.fullmatch(r"@define-color ([a-z_]+) (#[0-9a-f]{6});", line)
                self.assertIsNotNone(match, line)
                defs[match.group(1)] = match.group(2)
            self.assertEqual(defs["accent_bg_color"], roles["primary"])
            self.assertEqual(defs["window_bg_color"], roles["surface"])
            self.assertEqual(defs["theme_selected_bg_color"], roles["primary"])
            self.assertEqual(defs["destructive_bg_color"], roles["error"])
            self.assertGreaterEqual(len(defs), 20)
        # Qt QSS: chaves balanceadas e cores validas.
        qss = (self.ananta / "qt.qss").read_text(encoding="utf-8")
        self.assertEqual(qss.count("{"), qss.count("}"))
        self.assertIn("QWidget {", qss)
        self.assertIn(f"selection-background-color: {roles['primary']};", qss)
        self.assertNotIn("{{", qss)
        # KDE .colors: INI valido com secoes e trios RGB.
        parser = configparser.ConfigParser(interpolation=None)
        parser.read_string((self.ananta / "kde.colors").read_text(encoding="utf-8"))
        self.assertEqual(parser["General"]["ColorScheme"], "AnantaDark")
        self.assertEqual(parser["General"]["Name"], "Ananta Dark")
        sections = ["Colors:Window", "Colors:View", "Colors:Button", "Colors:Selection",
                    "Colors:Tooltip", "Colors:Complementary", "WM"]
        self.assertEqual(parser.sections(), ["General"] + sections)
        for section in sections[:6]:
            for key in ("BackgroundNormal", "BackgroundAlternate", "ForegroundNormal",
                        "ForegroundInactive", "ForegroundActive", "ForegroundLink",
                        "ForegroundVisited", "ForegroundNegative", "ForegroundNeutral",
                        "ForegroundPositive", "DecorationFocus", "DecorationHover"):
                value = parser[section][key]
                parts = value.split(",")
                self.assertEqual(len(parts), 3, (section, key, value))
                for part in parts:
                    self.assertRegex(part, r"^\d{1,3}$")
                    self.assertLessEqual(int(part), 255)
        self.assertEqual(parser["Colors:Window"]["BackgroundNormal"], "19,19,24")
        self.assertEqual(parser["Colors:View"]["BackgroundNormal"], "17,17,21")
        self.assertEqual(parser["Colors:Selection"]["BackgroundNormal"], "193,193,255")
        self.assertEqual(parser["WM"]["activeBackground"], "193,193,255")
        # O .colors tambem acompanha o modo claro.
        light = pe._kde_colors(pe.derive_roles(pe.validate_colors(LIGHT_PALETTE), False), "light")
        parser2 = configparser.ConfigParser(interpolation=None)
        parser2.read_string(light)
        self.assertEqual(parser2["General"]["ColorScheme"], "AnantaLight")
        self.assertEqual(parser2["General"]["Name"], "Ananta Light")
        light_files = pe._render_builtin("qt", pe.derive_roles(pe.validate_colors(LIGHT_PALETTE), False), "light")
        self.assertIn("ColorScheme=AnantaLight", light_files["kde.colors"])

    def test_every_generated_file_is_valid(self):
        self.put_template("sample.conf.tmpl",
                          "p={{primary}} h={{ primary.hex }} r={{primary.rgb}} m={{mode}} s={{surface}}\n")
        response = self.write(formats=BUILTIN_FORMATS + ["custom"], templates=str(self.templates))
        self.assertTrue(response["ok"])
        self.assertEqual(response["files"], sorted(BUILTIN_NAMES + ["sample.conf"]))
        roles = pe.derive_roles(pe.validate_colors(PALETTE), True)
        # Todo hex gerado nos arquivos textuais e valido.
        for name in BUILTIN_NAMES:
            text = (self.ananta / name).read_text(encoding="utf-8")
            self.assertNotIn("\x00", text)
            self.assertNotIn("{{", text)
            expected_hex = r"^#ff[0-9a-f]{6}$" if name == "qtct-colors.conf" else r"^#[0-9a-f]{6}$"
            for value in re.findall(r"#[0-9a-fA-F]+", text):
                self.assertRegex(value, expected_hex, (name, value))
        # JSONs e TOML parseiam.
        palette = json.loads((self.ananta / "palette.json").read_text(encoding="utf-8"))
        self.assertEqual(palette["mode"], "dark")
        vscode = json.loads((self.ananta / "vscode-theme.json").read_text(encoding="utf-8"))
        self.assertEqual(vscode["type"], "dark")
        tomllib.loads((self.ananta / "alacritty.toml").read_text(encoding="utf-8"))
        # O template custom recebeu os valores reais.
        self.assertEqual((self.ananta / "sample.conf").read_text(encoding="utf-8"),
                         f"p={roles['primary']} h={roles['primary']} r=rgb(193, 193, 255) m=dark s={roles['surface']}\n")

    def test_terminal_fragments(self):
        self.assertTrue(self.write(formats=["kitty", "alacritty", "foot", "ghostty", "terminal"])["ok"])
        roles = pe.derive_roles(pe.validate_colors(PALETTE), True)
        ansi = pe.ansi_colors(roles)
        # kitty
        kitty = {}
        for line in (self.ananta / "kitty.conf").read_text().splitlines():
            if line and not line.startswith("#"):
                key, value = line.split(" ", 1)
                kitty[key] = value
        self.assertEqual(kitty["background"], roles["surface"])
        self.assertEqual(kitty["foreground"], roles["on_surface"])
        self.assertEqual(kitty["cursor"], roles["primary"])
        for index, value in enumerate(ansi):
            self.assertEqual(kitty[f"color{index}"], value)
            self.assertRegex(value, HEX)
        # alacritty
        data = tomllib.loads((self.ananta / "alacritty.toml").read_text())
        colors = data["colors"]
        self.assertEqual(colors["primary"], {"background": roles["surface"], "foreground": roles["on_surface"]})
        self.assertEqual(colors["cursor"], {"text": roles["on_primary"], "cursor": roles["primary"]})
        names = ["black", "red", "green", "yellow", "blue", "magenta", "cyan", "white"]
        for index, name in enumerate(names):
            self.assertEqual(colors["normal"][name], ansi[index])
            self.assertEqual(colors["bright"][name], ansi[8 + index])
        # foot
        foot = configparser.ConfigParser(interpolation=None)
        foot.read_string((self.ananta / "foot.ini").read_text())
        self.assertEqual(foot["main"]["background"], roles["surface"])
        self.assertEqual(foot["main"]["foreground"], roles["on_surface"])
        for index in range(8):
            self.assertEqual(foot["colors"][f"regular{index}"], ansi[index])
            self.assertEqual(foot["colors"][f"bright{index}"], ansi[8 + index])
        # ghostty
        ghostty = {}
        palettes = {}
        for line in (self.ananta / "ghostty.conf").read_text().splitlines():
            if not line or line.startswith("#"):
                continue
            key, value = [part.strip() for part in line.split("=", 1)]
            if key == "palette":
                index, color = value.split("=", 1)
                palettes[int(index)] = color
            else:
                ghostty[key] = value
        self.assertEqual(ghostty["background"], roles["surface"])
        self.assertEqual(ghostty["foreground"], roles["on_surface"])
        self.assertEqual(len(palettes), 16)
        for index, value in enumerate(ansi):
            self.assertEqual(palettes[index], value)
        # base16.yaml
        yaml_text = (self.ananta / "base16.yaml").read_text()
        self.assertIn('system: "base16"', yaml_text)
        self.assertIn('name: "Ananta Dark"', yaml_text)
        self.assertIn('variant: "dark"', yaml_text)
        entries = dict(re.findall(r'^  (base0[0-9A-F]): "(#[0-9a-f]{6})"$', yaml_text, re.M))
        self.assertEqual(len(entries), 16)
        self.assertEqual(entries, pe.base16_colors(roles))

    def test_hyprland_waybar_css_json_vscode(self):
        self.assertTrue(self.write(formats=["hyprland", "waybar", "css", "json", "vscode"])["ok"])
        roles = pe.derive_roles(pe.validate_colors(PALETTE), True)
        hypr = (self.ananta / "hyprland.conf").read_text()
        self.assertEqual(hypr.count("{"), hypr.count("}"))
        self.assertIn(f"$ananta_primary = rgb({roles['primary'][1:]})", hypr)
        self.assertIn(f"$ananta_surface = rgb({roles['surface'][1:]})", hypr)
        self.assertIn("col.active_border = $ananta_primary $ananta_tertiary 45deg", hypr)
        self.assertIn(f"col.inactive_border = rgba({roles['primary'][1:]}33)", hypr)
        waybar = (self.ananta / "waybar.css").read_text()
        self.assertIn(f"@define-color background {roles['surface']};", waybar)
        self.assertIn(f"@define-color foreground {roles['on_surface']};", waybar)
        self.assertIn(f"@define-color accent {roles['primary']};", waybar)
        self.assertIn(f"@define-color primary {roles['primary']};", waybar)
        self.assertIn(f"@define-color on_primary {roles['on_primary']};", waybar)
        css = (self.ananta / "colors.css").read_text()
        self.assertTrue(css.rstrip().endswith("}"))
        self.assertEqual(css.count("{"), 1)
        self.assertIn("color-scheme: dark;", css)
        self.assertIn(f"--ananta-primary: {roles['primary']};", css)
        self.assertIn(f"--ananta-on-primary: {roles['on_primary']};", css)
        self.assertIn(f"--ananta-surface-container-highest: {roles['surface_container_highest']};", css)
        palette = json.loads((self.ananta / "palette.json").read_text())
        self.assertEqual(palette["mode"], "dark")
        self.assertEqual(palette["name"], "Ananta Dark")
        self.assertEqual(palette["colors"], roles)
        self.assertEqual(palette["ansi"], pe.ansi_colors(roles))
        self.assertEqual(palette["base16"], pe.base16_colors(roles))
        vscode = json.loads((self.ananta / "vscode-theme.json").read_text())
        self.assertEqual(vscode["type"], "dark")
        self.assertEqual(vscode["name"], "Ananta Dark")
        self.assertIs(vscode["semanticHighlighting"], True)
        self.assertEqual(vscode["colors"]["editor.background"], roles["surface"])
        self.assertEqual(vscode["colors"]["editor.foreground"], roles["on_surface"])
        self.assertEqual(vscode["colors"]["terminal.ansiBlue"], roles["primary"])
        ansi_keys = [k for k in vscode["colors"] if k.startswith("terminal.ansi")]
        self.assertEqual(len(ansi_keys), 16)
        self.assertTrue(vscode["tokenColors"])
        for rule in vscode["tokenColors"]:
            self.assertRegex(rule["settings"]["foreground"], HEX)
            self.assertIsInstance(rule["scope"], list)
        light = pe._vscode_theme(pe.derive_roles(pe.validate_colors(LIGHT_PALETTE), False), "light")
        self.assertEqual(json.loads(light)["type"], "light")

    def test_custom_template_rendering_and_modes(self):
        self.put_template("app.conf.tmpl",
                          "p={{primary}}|{{ primary.hex }}|{{primary.rgb}}|{{mode}}|"
                          "{{surface_container_highest}}|{{on_hover.rgb}}|{\"x\": {\"y\": 1}}\n")
        self.put_template("Upper_Name-1.txt.tmpl", "{{mode}} {{secondary}}\n")
        response = self.write(formats=["custom"], templates=str(self.templates))
        self.assertTrue(response["ok"])
        self.assertEqual(response["files"], ["Upper_Name-1.txt", "app.conf"])
        roles = pe.derive_roles(pe.validate_colors(PALETTE), True)
        expected = (f"p={roles['primary']}|{roles['primary']}|{pe._css_rgb(roles['primary'])}|dark|"
                    f"{roles['surface_container_highest']}|{pe._css_rgb(roles['on_hover'])}|"
                    "{\"x\": {\"y\": 1}}\n")
        self.assertEqual((self.ananta / "app.conf").read_text(), expected)
        self.assertEqual((self.ananta / "Upper_Name-1.txt").read_text(),
                         f"dark {roles['secondary']}\n")
        self.assertTrue(self.undo()["ok"])
        roles = pe.derive_roles(pe.validate_colors(LIGHT_PALETTE), False)
        response = self.write(formats=["custom"], templates=str(self.templates),
                              colors=LIGHT_PALETTE, dark=False)
        self.assertTrue(response["ok"])
        self.assertTrue((self.ananta / "Upper_Name-1.txt").read_text().startswith("light "))
        self.assertIn(f"p={roles['primary']}|", (self.ananta / "app.conf").read_text())

    def test_deterministic_across_runs_and_directories(self):
        self.put_template("z.conf.tmpl", "{{primary}} {{mode}}\n")
        self.put_template("a.conf.tmpl", "{{surface.rgb}}\n")
        self.assertTrue(self.write(formats=BUILTIN_FORMATS + ["custom"], templates=str(self.templates))["ok"])
        other = self.root / "outro"
        other.mkdir()
        response = pe.handle({"action": "write", "colors": PALETTE, "dark": True,
                              "formats": list(reversed(BUILTIN_FORMATS + ["custom"])),
                              "directory": str(other), "templates": str(self.templates)})
        self.assert_contract(response)
        self.assertTrue(response["ok"])
        left = tree(self.ananta)
        right = tree(other / "Ananta")
        self.assertEqual(left, right)
        # Preview nao inclui o manifesto e usa ordem estavel.
        preview = self.call(formats=["custom", "gtk", "kitty"], templates=str(self.templates),
                            directory=str(self.root / "nao-existe"))
        self.assertEqual(preview["files"], ["a.conf", "gtk-3.0.css", "gtk-4.0.css", "kitty.conf", "z.conf"])

    def test_templates_ignored_when_custom_not_selected(self):
        response = self.write(formats=["kitty"], templates="/caminho/relativo/ignorado")
        self.assertTrue(response["ok"])
        self.assertEqual(response["files"], ["kitty.conf"])


# ---------------------------------------------------------------------------
def css_vars(text: str) -> dict[str, str]:
    entries = re.findall(r"^\s*--([A-Za-z0-9-]+):\s*([^;]+);\s*$", text, re.M)
    names = [name for name, _ in entries]
    assert len(names) == len(set(names)), [name for name in names if names.count(name) > 1]
    return dict(entries)


def delimited(text: str, line_marker: str | None = None, block_comment: bool = False) -> bool:
    """Confere (), {} e [] fora de strings e comentarios do formato."""
    stack = []
    double_quote = False
    escape = False
    index = 0
    length = len(text)
    while index < length:
        if block_comment and text.startswith("/*", index):
            end = text.find("*/", index + 2)
            if end < 0:
                return False
            index = end + 2
            continue
        if line_marker and text.startswith(line_marker, index):
            end = text.find("\n", index)
            index = length if end < 0 else end + 1
            continue
        char = text[index]
        if double_quote:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                double_quote = False
        elif char == '"':
            double_quote = True
        elif char in "({[":
            stack.append(char)
        elif char in ")}]":
            if not stack or stack[-1] != {")": "(", "}": "{", "]": "["}[char]:
                return False
            stack.pop()
        index += 1
    return not stack and not double_quote


def elisp_balanced(text: str) -> bool:
    stack = []
    quote = None
    escape = False
    comment = False
    for char in text:
        if comment:
            if char == "\n":
                comment = False
            continue
        if quote:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == quote:
                quote = None
            continue
        if char == ";":
            comment = True
        elif char == '"':
            quote = char
        elif char == "(":
            stack.append("(")
        elif char == ")":
            if not stack:
                return False
            stack.pop()
    return not stack and not quote


class NewAppFormatTests(Base):
    def assert_clean_values(self, name: str, text: str, allow_argb: bool = False):
        self.assertNotIn("\x00", text)
        self.assertNotIn("{{", text)
        pattern = r"^#ff[0-9a-f]{6}$" if allow_argb else r"^#[0-9a-f]{6}$"
        for value in re.findall(r"#[0-9a-fA-F]+", text):
            self.assertRegex(value, pattern, (name, value))
        lowered = text.lower()
        for token in ("@import", "url(", "http://", "https://", "<script", "javascript:",
                      "load-file", "shell-command", "add-hook", "os.execute", "io.popen",
                      "vim.fn.system", "nvim_create_autocmd", "nvim_create_user_command",
                      "@theme", "dofile(", "loadfile(", "curl ", "wget ", "dbus", "subprocess"):
            self.assertNotIn(token, lowered, (name, token))

    def test_new_formats_preview_does_not_write_and_respects_mode(self):
        before = tree(self.dest)
        preview = self.call(formats=NEW_FORMATS, dark=True)
        self.assertTrue(preview["ok"])
        self.assertEqual(preview["files"], sorted(NEW_NAMES))
        self.assertEqual(preview["directory"], str(self.ananta))
        self.assertFalse(preview["canUndo"])
        self.assertEqual(tree(self.dest), before)
        self.assertFalse(self.ananta.exists())
        self.assertTrue(preview["preview"].startswith("===== ananta-theme.el ====="))
        self.assertIn("previa truncada", preview["preview"])
        for fmt, name in zip(NEW_FORMATS, NEW_NAMES):
            single = self.call(formats=[fmt], dark=True)
            self.assertTrue(single["ok"], fmt)
            self.assertEqual(single["files"], [name])
            self.assertTrue(single["preview"].startswith(f"===== {name} =====\n"), fmt)
            if fmt == "zed":
                self.assertIn("previa truncada", single["preview"])
            else:
                self.assertNotIn("previa truncada", single["preview"])
        self.assertEqual(tree(self.dest), before)
        self.assertFalse(self.ananta.exists())
        light = self.call(formats=NEW_FORMATS, colors=LIGHT_PALETTE, dark=False,
                          directory=str(self.root / "nao-existe"))
        self.assertTrue(light["ok"])
        self.assertEqual(light["files"], sorted(NEW_NAMES))
        self.assertNotEqual(preview["preview"], light["preview"])
        self.assertIn('vim.o.background = "dark"', preview["preview"])
        self.assertIn('vim.o.background = "light"', light["preview"])
        # Formatos com nome de tema, sem truncar a previa, tambem mudam de modo.
        dark_named = self.call(formats=["wezterm", "fcitx5"], dark=True)
        light_named = self.call(formats=["wezterm", "fcitx5"], colors=LIGHT_PALETTE, dark=False)
        self.assertIn("Ananta Dark", dark_named["preview"])
        self.assertIn("Ananta Light", light_named["preview"])
        self.assertNotIn("previa truncada", dark_named["preview"])
        self.assertNotIn("previa truncada", light_named["preview"])
        light_zed = self.call(formats=["zed"], colors=LIGHT_PALETTE, dark=False)
        self.assertIn('"appearance": "light"', light_zed["preview"])
        self.assertIn('"name": "Ananta Light"', light_zed["preview"])
        # Sem destino configurado o preview tambem funciona.
        payload = {"action": "preview", "colors": PALETTE, "dark": True, "formats": NEW_FORMATS}
        response = pe.handle(payload)
        self.assert_contract(response)
        self.assertTrue(response["ok"])
        self.assertEqual(response["files"], sorted(NEW_NAMES))

    def test_emacs_theme_structure(self):
        for dark, palette, mode in ((True, PALETTE, "dark"), (False, LIGHT_PALETTE, "light")):
            roles = pe.derive_roles(pe.validate_colors(palette), dark)
            b = pe.base16_colors(roles)
            ansi = pe.ansi_colors(roles)
            response = self.write(formats=["emacs"], colors=palette, dark=dark)
            self.assertTrue(response["ok"])
            text = (self.ananta / "ananta-theme.el").read_text(encoding="utf-8")
            self.assert_clean_values("ananta-theme.el", text)
            self.assertTrue(elisp_balanced(text), "parenteses desbalanceados")
            self.assertTrue(text.startswith(";;; ananta-theme.el ---"))
            self.assertIn("(deftheme ananta\n", text)
            self.assertIn(f'  "Ananta {mode} color theme, generated locally.")', text)
            self.assertIn("(custom-theme-set-faces\n 'ananta\n", text)
            self.assertIn("(custom-theme-set-variables\n 'ananta\n", text)
            self.assertTrue(text.rstrip().endswith("(provide-theme 'ananta)\n\n;;; ananta-theme.el ends here"))
            # Faces completas (com ou sem negrito/italico) e atributos validos.
            face_lines = re.findall(r"^ '\(([a-z0-9-]+) \(\(t \((.+)\)\)\)\)$", text, re.M)
            self.assertGreaterEqual(len(face_lines), 45)
            faces = {}
            for name, spec in face_lines:
                self.assertNotIn(name, faces)
                self.assertRegex(spec, r"^(?::(?:foreground|background) \"#[0-9a-f]{6}\"|:slant (?:italic|normal)|:weight (?:bold|normal)|:underline t)(?: (?::(?:foreground|background) \"#[0-9a-f]{6}\"|:slant (?:italic|normal)|:weight (?:bold|normal)|:underline t))*$")
                colors = dict(re.findall(r":(foreground|background) \"(#[0-9a-f]{6})\"", spec))
                faces[name] = colors
            self.assertEqual(faces["default"], {"foreground": roles["on_surface"], "background": roles["surface"]})
            self.assertEqual(faces["cursor"], {"foreground": roles["on_primary"], "background": roles["primary"]})
            self.assertEqual(faces["region"]["background"], roles["primary_container"])
            self.assertEqual(faces["mode-line"]["background"], roles["surface_container"])
            self.assertEqual(faces["font-lock-keyword-face"]["foreground"], b["base0E"])
            self.assertEqual(faces["font-lock-string-face"]["foreground"], b["base0B"])
            self.assertEqual(faces["font-lock-function-name-face"]["foreground"], roles["primary"])
            self.assertEqual(faces["font-lock-comment-face"]["foreground"], roles["outline"])
            self.assertEqual(faces["error"]["foreground"], roles["error"])
            self.assertIn(":slant italic", " ".join(spec for name, spec in face_lines if name == "font-lock-comment-face"))
            vector = re.search(r"'\(ansi-color-names-vector \[([^\]]+)\]\)", text)
            self.assertIsNotNone(vector)
            self.assertEqual(re.findall(r'"(#[0-9a-f]{6})"', vector.group(1)), ansi[:8])
            self.assertIn(f"'(frame-background-mode '{mode})", text)

    def test_neovim_colorscheme_structure(self):
        for dark, palette, mode in ((True, PALETTE, "dark"), (False, LIGHT_PALETTE, "light")):
            roles = pe.derive_roles(pe.validate_colors(palette), dark)
            b = pe.base16_colors(roles)
            ansi = pe.ansi_colors(roles)
            response = self.write(formats=["neovim"], colors=palette, dark=dark)
            self.assertTrue(response["ok"])
            text = (self.ananta / "ananta.lua").read_text(encoding="utf-8")
            self.assert_clean_values("ananta.lua", text)
            self.assertTrue(delimited(text, line_marker="--"), "delimitadores Lua desbalanceados")
            self.assertTrue(text.startswith("-- Ananta colorscheme"))
            self.assertIn('vim.cmd("hi clear")', text)
            self.assertIn(f'vim.o.background = "{mode}"', text)
            self.assertIn("vim.o.termguicolors = true", text)
            self.assertIn('vim.g.colors_name = "ananta"', text)
            self.assertIn("vim.api.nvim_set_hl(0, group, spec)", text)
            self.assertNotIn("require", text)
            for name in pe.ROLE_ORDER:
                self.assertIn(f'  {name} = "{roles[name]}",', text)
            for key in pe.BASE16_KEYS:
                self.assertIn(f'  {key} = "{b[key]}",', text)
            for index, value in enumerate(ansi):
                self.assertIn(f'vim.g.terminal_color_{index} = "{value}"', text)
            self.assertEqual(len(re.findall(r"^vim\.g\.terminal_color_\d+ = ", text, re.M)), 16)
            for group in ("Normal = { fg = c.on_surface, bg = c.surface }",
                          "Cursor = { fg = c.on_primary, bg = c.primary }",
                          "Visual = { fg = c.on_primary_container, bg = c.primary_container }",
                          "Search = { fg = c.on_primary, bg = c.primary }",
                          "Comment = { fg = c.outline, italic = true }",
                          "Function = { fg = c.primary, bold = true }",
                          '["@function"] = { fg = c.primary, bold = true }'):
                self.assertIn(group, text)
            # Toda cor literal no arquivo pertence a paleta derivada.
            allowed = set(roles.values()) | set(b.values()) | set(ansi)
            for value in re.findall(r'#[0-9a-f]{6}', text):
                self.assertIn(value, allowed)

    def test_wezterm_toml_structure(self):
        for dark, palette, mode in ((True, PALETTE, "dark"), (False, LIGHT_PALETTE, "light")):
            roles = pe.derive_roles(pe.validate_colors(palette), dark)
            ansi = pe.ansi_colors(roles)
            response = self.write(formats=["wezterm"], colors=palette, dark=dark)
            self.assertTrue(response["ok"])
            text = (self.ananta / "wezterm.toml").read_text(encoding="utf-8")
            self.assert_clean_values("wezterm.toml", text)
            data = tomllib.loads(text)
            self.assertEqual(data["metadata"]["name"], pe._theme_name(mode))
            colors = data["colors"]
            self.assertEqual(colors["foreground"], roles["on_surface"])
            self.assertEqual(colors["background"], roles["surface"])
            self.assertEqual(colors["cursor_bg"], roles["primary"])
            self.assertEqual(colors["cursor_fg"], roles["on_primary"])
            self.assertEqual(colors["cursor_border"], roles["primary"])
            self.assertEqual(colors["selection_bg"], roles["primary_container"])
            self.assertEqual(colors["selection_fg"], roles["on_primary_container"])
            self.assertEqual(colors["ansi"], ansi[:8])
            self.assertEqual(colors["brights"], ansi[8:])
            self.assertEqual(colors["scrollbar_thumb"], roles["outline_variant"])
            self.assertEqual(colors["split"], roles["outline_variant"])
            tab = colors["tab_bar"]
            self.assertEqual(tab["background"], roles["surface_container_low"])
            self.assertEqual(tab["active_tab"]["bg_color"], roles["surface_container"])
            self.assertEqual(tab["active_tab"]["fg_color"], roles["primary"])
            self.assertEqual(tab["inactive_tab"]["fg_color"], roles["on_surface_variant"])
            for group in ("foreground", "background", "cursor_bg", "cursor_fg", "cursor_border",
                          "selection_bg", "selection_fg", "scrollbar_thumb", "split"):
                self.assertRegex(colors[group], r"^#[0-9a-f]{6}$")
            for value in colors["ansi"] + colors["brights"]:
                self.assertRegex(value, r"^#[0-9a-f]{6}$")

    def test_zed_theme_json_structure(self):
        for dark, palette, mode in ((True, PALETTE, "dark"), (False, LIGHT_PALETTE, "light")):
            roles = pe.derive_roles(pe.validate_colors(palette), dark)
            ansi = pe.ansi_colors(roles)
            response = self.write(formats=["zed"], colors=palette, dark=dark)
            self.assertTrue(response["ok"])
            text = (self.ananta / "zed-theme.json").read_text(encoding="utf-8")
            self.assert_clean_values("zed-theme.json", text)
            data = json.loads(text)
            self.assertEqual(set(data), {"name", "author", "themes"})
            self.assertEqual(data["name"], "Ananta")
            self.assertEqual(len(data["themes"]), 1)
            theme = data["themes"][0]
            self.assertEqual(theme["name"], pe._theme_name(mode))
            self.assertEqual(theme["appearance"], mode)
            style = theme["style"]
            self.assertEqual(style["editor.background"], roles["surface"])
            self.assertEqual(style["editor.foreground"], roles["on_surface"])
            self.assertEqual(style["editor.active_line_number"], roles["primary"])
            self.assertEqual(style["terminal.background"], roles["surface"])
            self.assertEqual(style["terminal.foreground"], roles["on_surface"])
            self.assertEqual(style["panel.focused_border"], roles["primary"])
            names = ("black", "red", "green", "yellow", "blue", "magenta", "cyan", "white")
            for index, name in enumerate(names):
                self.assertEqual(style[f"terminal.ansi.{name}"], ansi[index])
                self.assertEqual(style[f"terminal.ansi.bright_{name}"], ansi[8 + index])
            self.assertEqual(len(re.findall(r'"terminal\.ansi\.', text)), 16)
            for name in ("conflict", "created", "deleted", "error", "hidden", "hint", "ignored",
                         "info", "modified", "predictive", "renamed", "success", "unreachable", "warning"):
                for suffix in ("", ".background", ".border"):
                    self.assertRegex(style[name + suffix], r"^#[0-9a-f]{6}$", name + suffix)
            self.assertIsInstance(style["players"], list)
            self.assertEqual(len(style["players"]), 8)
            for player in style["players"]:
                self.assertEqual(set(player), {"cursor", "background", "selection"})
                for value in player.values():
                    self.assertRegex(value, r"^#[0-9a-f]{6}$")
            syntax = style["syntax"]
            self.assertGreaterEqual(len(syntax), 35)
            for name, token in syntax.items():
                self.assertEqual(set(token), {"color", "font_style", "font_weight"}, name)
                self.assertRegex(token["color"], r"^#[0-9a-f]{6}$", name)
                self.assertIn(token["font_style"], (None, "italic", "oblique", "normal"), name)
                self.assertTrue(token["font_weight"] is None or isinstance(token["font_weight"], int), name)
            self.assertEqual(syntax["keyword"]["color"], pe.base16_colors(roles)["base0E"])
            self.assertEqual(syntax["string"]["color"], pe.base16_colors(roles)["base0B"])
            self.assertEqual(syntax["comment"]["font_style"], "italic")
            # Chaves escalares do estilo sao todas hexadecimais validas.
            for name, value in style.items():
                if isinstance(value, str):
                    self.assertRegex(value, r"^#[0-9a-f]{6}$", name)

    def test_firefox_userchrome_variables_firefox_and_zen(self):
        for dark, palette, mode in ((True, PALETTE, "dark"), (False, LIGHT_PALETTE, "light")):
            roles = pe.derive_roles(pe.validate_colors(palette), dark)
            response = self.write(formats=["firefox"], colors=palette, dark=dark)
            self.assertTrue(response["ok"])
            text = (self.ananta / "firefox-userChrome.css").read_text(encoding="utf-8")
            self.assert_clean_values("firefox-userChrome.css", text)
            self.assertTrue(delimited(text, block_comment=True))
            self.assertEqual(text.count("{"), 1)
            self.assertEqual(text.count("}"), 1)
            self.assertTrue(text.startswith("/* Ananta"))
            self.assertIn(":root {\n", text)
            self.assertIn(f"  color-scheme: {mode};\n", text)
            variables = css_vars(text)
            self.assertGreaterEqual(len(variables), 100)
            for name in pe.ROLE_ORDER:
                self.assertEqual(variables[f"ananta-{name.replace('_', '-')}"], roles[name])
            expected = {
                "toolbar-bgcolor": roles["surface_container"],
                "toolbar-color": roles["on_surface"],
                "lwt-accent-color": roles["surface"],
                "lwt-text-color": roles["on_surface"],
                "lwt-selected-tab-background-color": roles["surface_container_high"],
                "tab-selected-textcolor": roles["primary"],
                "arrowpanel-background": roles["surface_container_high"],
                "arrowpanel-color": roles["on_surface"],
                "sidebar-background-color": roles["surface_container_low"],
                "urlbarView-highlight-background": roles["primary_container"],
                "urlbarView-highlight-color": roles["on_primary_container"],
                "focus-outline-color": roles["primary"],
                "newtab-background-color": roles["surface"],
                "zen-primary-color": roles["primary"],
                "zen-main-browser-background": roles["surface"],
                "zen-main-browser-background-toolbar": roles["surface_container"],
                "zen-sidebar-background": roles["surface_container_low"],
                "zen-tab-background-selected": roles["surface_container_high"],
                "zen-urlbar-focus-border": roles["primary"],
            }
            for name, value in expected.items():
                self.assertEqual(variables[name], value, name)
            for value in variables.values():
                self.assertRegex(value, r"^#[0-9a-f]{6}$")

    def test_pywal_colors_json_structure(self):
        for dark, palette, mode in ((True, PALETTE, "dark"), (False, LIGHT_PALETTE, "light")):
            roles = pe.derive_roles(pe.validate_colors(palette), dark)
            ansi = pe.ansi_colors(roles)
            response = self.write(formats=["pywal"], colors=palette, dark=dark)
            self.assertTrue(response["ok"])
            text = (self.ananta / "pywal-colors.json").read_text(encoding="utf-8")
            self.assert_clean_values("pywal-colors.json", text)
            data = json.loads(text)
            self.assertEqual(set(data), {"alpha", "special", "colors"})
            self.assertEqual(data["alpha"], "100")
            self.assertEqual(data["special"], {
                "background": roles["surface"],
                "foreground": roles["on_surface"],
                "cursor": roles["primary"],
            })
            self.assertEqual(set(data["colors"]), {f"color{i}" for i in range(16)})
            for index, value in enumerate(ansi):
                self.assertEqual(data["colors"][f"color{index}"], value)
                self.assertRegex(value, r"^#[0-9a-f]{6}$")

    def test_discord_css_variables_local(self):
        for dark, palette, mode in ((True, PALETTE, "dark"), (False, LIGHT_PALETTE, "light")):
            roles = pe.derive_roles(pe.validate_colors(palette), dark)
            b = pe.base16_colors(roles)
            response = self.write(formats=["discord"], colors=palette, dark=dark)
            self.assertTrue(response["ok"])
            text = (self.ananta / "discord.css").read_text(encoding="utf-8")
            self.assert_clean_values("discord.css", text)
            self.assertTrue(delimited(text, block_comment=True))
            self.assertEqual(text.count("{"), 1)
            self.assertEqual(text.count("}"), 1)
            self.assertIn(":root,\n.theme-dark,\n.theme-light {\n", text)
            self.assertIn(f"  color-scheme: {mode};\n", text)
            variables = css_vars(text)
            self.assertGreaterEqual(len(variables), 100)
            expected = {
                "background-primary": roles["surface"],
                "background-secondary": roles["surface_container_low"],
                "background-secondary-alt": roles["surface_container"],
                "background-floating": roles["surface_container_high"],
                "background-modifier-hover": roles["surface_container_high"],
                "background-modifier-selected": roles["primary_container"],
                "chat-background": roles["surface"],
                "channeltextarea-background": roles["surface_container_low"],
                "text-normal": roles["on_surface"],
                "text-muted": roles["on_surface_variant"],
                "text-link": roles["primary"],
                "text-danger": roles["error"],
                "header-primary": roles["on_surface"],
                "header-secondary": roles["on_surface_variant"],
                "interactive-normal": roles["on_surface_variant"],
                "interactive-hover": roles["on_surface"],
                "interactive-active": roles["primary"],
                "brand-experiment": roles["primary"],
                "brand-500": roles["primary"],
                "control-primary": roles["primary"],
                "mention-background": roles["primary_container"],
                "mention-foreground": roles["on_primary_container"],
                "status-positive": b["base0B"],
                "status-warning": b["base09"],
                "status-danger": roles["error"],
                "scrollbar-thin-thumb": roles["outline"],
                "modal-background": roles["surface_container_high"],
                "bg-base-primary": roles["surface"],
            }
            for name, value in expected.items():
                self.assertEqual(variables[name], value, name)
            for name in pe.ROLE_ORDER:
                self.assertEqual(variables[f"ananta-{name.replace('_', '-')}"], roles[name])
            for value in variables.values():
                self.assertRegex(value, r"^#[0-9a-f]{6}$")

    def test_fcitx5_classic_theme_conf_structure(self):
        for dark, palette, mode in ((True, PALETTE, "dark"), (False, LIGHT_PALETTE, "light")):
            roles = pe.derive_roles(pe.validate_colors(palette), dark)
            response = self.write(formats=["fcitx5"], colors=palette, dark=dark)
            self.assertTrue(response["ok"])
            text = (self.ananta / "fcitx5-theme.conf").read_text(encoding="utf-8")
            self.assert_clean_values("fcitx5-theme.conf", text)
            parser = configparser.ConfigParser(interpolation=None, strict=True)
            parser.read_string(text)
            self.assertEqual(parser.sections(), [
                "Theme", "InputPanel", "InputPanel/Background", "InputPanel/Highlight",
                "Menu", "Menu/Background", "Menu/Highlight", "Menu/Separator",
            ])
            self.assertEqual(parser["Theme"]["Name"], pe._theme_name(mode))
            self.assertEqual(parser["Theme"]["Version"], "1")
            self.assertEqual(parser["Theme"]["Author"], "Ananta")
            self.assertEqual(parser["Theme"]["Gray"], roles["outline"])
            self.assertEqual(parser["Theme"]["White"], roles["on_surface"])
            self.assertEqual(parser["InputPanel"]["NormalColor"], roles["on_surface"])
            self.assertEqual(parser["InputPanel"]["HighlightColor"], roles["on_primary"])
            self.assertEqual(parser["InputPanel"]["HighlightBackgroundColor"], roles["primary"])
            self.assertEqual(parser["InputPanel/Background"]["Color"], roles["surface_container_high"])
            self.assertEqual(parser["InputPanel/Background"]["BorderColor"], roles["outline_variant"])
            self.assertEqual(parser["InputPanel/Background"]["BorderSize"], "1")
            self.assertEqual(parser["InputPanel/Highlight"]["Color"], roles["primary"])
            self.assertEqual(parser["Menu"]["NormalColor"], roles["on_surface"])
            self.assertEqual(parser["Menu"]["HighlightBackgroundColor"], roles["primary"])
            self.assertEqual(parser["Menu/Background"]["Color"], roles["surface_container_high"])
            self.assertEqual(parser["Menu/Highlight"]["Color"], roles["primary"])
            self.assertEqual(parser["Menu/Separator"]["Color"], roles["outline_variant"])
            for section in parser.sections():
                for key, value in parser[section].items():
                    if "Color" in key or key in ("Gray", "White", "Overlay"):
                        self.assertRegex(value, r"^#[0-9a-f]{6}$", (section, key))

    def test_qtct_qt5ct_qt6ct_palette_structure(self):
        for dark, palette, mode in ((True, PALETTE, "dark"), (False, LIGHT_PALETTE, "light")):
            roles = pe.derive_roles(pe.validate_colors(palette), dark)
            response = self.write(formats=["qtct"], colors=palette, dark=dark)
            self.assertTrue(response["ok"])
            text = (self.ananta / "qtct-colors.conf").read_text(encoding="utf-8")
            self.assert_clean_values("qtct-colors.conf", text, allow_argb=True)
            parser = configparser.ConfigParser(interpolation=None, strict=True)
            parser.read_string(text)
            self.assertEqual(parser.sections(), ["ColorScheme"])
            lists = {}
            for key in ("active_colors", "disabled_colors", "inactive_colors"):
                values = [part.strip() for part in parser["ColorScheme"][key].split(",")]
                self.assertEqual(len(values), 20, key)
                for value in values:
                    self.assertRegex(value, r"^#ff[0-9a-f]{6}$")
                lists[key] = values
            active = lists["active_colors"]
            argb = lambda value: "#ff" + value[1:]
            # Ordem QPalette: WindowText, Button, Light, Midlight, Dark, Mid, Text,
            # BrightText, ButtonText, Base, Window, Shadow, Highlight, HighlightedText,
            # Link, LinkVisited, AlternateBase, ToolTipBase, ToolTipText, PlaceholderText.
            expected = [
                roles["on_surface"], roles["surface_container"], roles["surface_container_highest"],
                roles["surface_container_high"], roles["outline"], roles["outline_variant"],
                roles["on_surface"], roles["on_primary"], roles["on_surface"],
                roles["surface_container_lowest"], roles["surface"], roles["shadow"],
                roles["primary"], roles["on_primary"], roles["primary"], roles["tertiary"],
                roles["surface_container_low"], roles["surface_container_highest"],
                roles["on_surface"], roles["on_surface_variant"],
            ]
            self.assertEqual(active, [argb(value) for value in expected])
            self.assertNotEqual(lists["disabled_colors"], active)
            self.assertNotEqual(lists["inactive_colors"], active)
            self.assertEqual(len(set(lists["disabled_colors"])), 8)
            # O mesmo arquivo serve para Qt5ct e Qt6ct (formato de paleta compartilhado).
            self.assertTrue(text.startswith("; Ananta - paleta para Qt5ct e Qt6ct"))
            self.assertNotIn("InactiveColor", text)

    def test_all_formats_write_and_undo_with_custom_template(self):
        self.put_template("sample.conf.tmpl", "p={{primary}} m={{mode}}\n")
        formats = BUILTIN_FORMATS + ["custom"]
        self.assertLessEqual(len(pe.ALL_FORMATS), pe.MAX_FILES)
        self.assertLessEqual(len(BUILTIN_NAMES) + pe.MAX_TEMPLATES, pe.MAX_FILES)
        preview = self.call(formats=formats, templates=str(self.templates))
        self.assertTrue(preview["ok"])
        self.assertEqual(preview["files"], sorted(BUILTIN_NAMES + ["sample.conf"]))
        self.assertFalse(self.ananta.exists())
        response = self.write(formats=formats, templates=str(self.templates))
        self.assertTrue(response["ok"])
        self.assertEqual(response["files"], sorted(BUILTIN_NAMES + ["sample.conf"]))
        self.assertEqual(self.managed_files(), sorted(BUILTIN_NAMES + ["sample.conf"]))
        # Tudo plano dentro de Ananta, sem subpastas, symlinks ou temporarios.
        entries = sorted(self.ananta.iterdir(), key=lambda path: path.name)
        self.assertEqual([entry.name for entry in entries],
                         sorted(BUILTIN_NAMES + ["sample.conf", pe.STATE_NAME]))
        for entry in entries:
            self.assertTrue(entry.is_file() and not entry.is_symlink(), entry.name)
            self.assertNotIn("/", entry.name)
            if entry.name != pe.STATE_NAME:
                self.assertRegex(entry.name, r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
            mode = 0o600 if entry.name == pe.STATE_NAME else 0o644
            self.assertEqual(stat.S_IMODE(os.lstat(entry).st_mode), mode, entry.name)
        self.assertTrue(response["canUndo"])
        undo = self.undo()
        self.assertTrue(undo["ok"])
        self.assertEqual(undo["files"], sorted(BUILTIN_NAMES + ["sample.conf"]))
        self.assertFalse(undo["canUndo"])
        self.assertFalse(self.ananta.exists())
        self.assertEqual([p.name for p in self.dest.iterdir()], [])

    def test_new_outputs_detected_as_external_and_collisions(self):
        # Nome novo ocupado por arquivo externo continua sendo conflito.
        self.ananta.mkdir()
        (self.ananta / "ananta.lua").write_text("-- externo\n")
        before = tree(self.dest)
        response = self.write(formats=["neovim"])
        self.assertEqual(response["reason"], "conflict")
        self.assertEqual(tree(self.dest), before)
        # Modelo customizado nao pode sequestrar saida nativa nova.
        for path in list(self.ananta.iterdir()):
            path.unlink()
        for name in NEW_NAMES:
            template = self.put_template(name + ".tmpl", "{{primary}}\n")
            with self.subTest(name=name):
                response = self.write(formats=["custom", "neovim"], templates=str(self.templates))
                self.assertEqual(response["reason"], "conflict")
                self.assertEqual([p.name for p in self.ananta.iterdir()], [])
            template.unlink()
        # Exportacao nova + undo remove somente o que a Ananta criou.
        self.assertTrue(self.write(formats=NEW_FORMATS)["ok"])
        self.assertEqual(self.managed_files(), sorted(NEW_NAMES))
        self.assertTrue(self.undo()["ok"])
        self.assertEqual([path.name for path in self.dest.iterdir()], ["Ananta"])
        self.assertFalse((self.ananta / pe.STATE_NAME).exists())

    def test_luciole_has_no_documented_schema_in_local_acervo(self):
        # O acervo local so documenta o comportamento do colors.toml da Noctalia,
        # sem esquema de chaves; o id nao e inventado.
        self.assertNotIn("luciole", pe.ALL_FORMATS)
        response = self.call(formats=["luciole"])
        self.assertFalse(response["ok"])
        self.assertEqual(response["reason"], "invalid")


# ---------------------------------------------------------------------------
class UndoTests(Base):
    def test_undo_single_generation_removes_everything(self):
        self.assertTrue(self.write(formats=["kitty", "css"])["ok"])
        self.assertTrue(self.ananta.exists())
        response = self.undo()
        self.assertTrue(response["ok"])
        self.assertEqual(response["files"], ["colors.css", "kitty.conf"])
        self.assertFalse(response["canUndo"])
        self.assertFalse(self.ananta.exists())
        self.assertEqual(list(self.dest.iterdir()), [])
        again = self.undo()
        self.assertFalse(again["ok"])
        self.assertEqual(again["reason"], "backup")

    def test_undo_restores_previous_generation_faithfully(self):
        self.assertTrue(self.write(formats=["gtk", "kitty"], colors=PALETTE)["ok"])
        os.chmod(self.ananta / "kitty.conf", 0o755)
        os.chmod(self.ananta / "gtk-3.0.css", 0o640)
        gen1 = {name: tree(self.ananta)[name] for name in self.managed_files()}
        gen1_modes = {name: stat.S_IMODE(os.lstat(self.ananta / name).st_mode)
                      for name in self.managed_files()}
        second = self.write(formats=["kitty", "css", "json"], colors=LIGHT_PALETTE, dark=False)
        self.assertTrue(second["ok"])
        self.assertTrue(second["canUndo"])
        self.assertEqual(self.managed_files(), ["colors.css", "kitty.conf", "palette.json"])
        self.assertNotEqual((self.ananta / "kitty.conf").read_text(), gen1["kitty.conf"][2].decode())
        response = self.undo()
        self.assertTrue(response["ok"])
        self.assertEqual(response["files"], sorted(["colors.css", "kitty.conf", "palette.json"] +
                                                   ["gtk-3.0.css", "gtk-4.0.css"]))
        self.assertFalse(response["canUndo"])
        self.assertEqual(self.managed_files(), ["gtk-3.0.css", "gtk-4.0.css", "kitty.conf"])
        after = tree(self.ananta)
        for name, entry in gen1.items():
            self.assertEqual(after[name], entry, name)
        for name, mode in gen1_modes.items():
            self.assertEqual(stat.S_IMODE(os.lstat(self.ananta / name).st_mode), mode)
        self.assertNotIn("colors.css", after)
        self.assertNotIn("palette.json", after)
        self.assertTrue((self.ananta / pe.STATE_NAME).exists())
        self.assertFalse(self.undo()["ok"])
        self.assertEqual(self.undo()["reason"], "backup")

    def test_reexport_after_undo_does_not_treat_restored_files_as_external(self):
        self.assertTrue(self.write(formats=["gtk", "kitty"], colors=PALETTE)["ok"])
        old_kitty = (self.ananta / "kitty.conf").read_bytes()
        old_gtk = (self.ananta / "gtk-3.0.css").read_bytes()
        self.assertTrue(self.write(formats=["kitty", "css"], colors=LIGHT_PALETTE, dark=False)["ok"])
        self.assertTrue(self.undo()["ok"])
        self.assertEqual((self.ananta / "kitty.conf").read_bytes(), old_kitty)
        self.assertEqual((self.ananta / "gtk-3.0.css").read_bytes(), old_gtk)
        # Nova exportacao sobre os arquivos restaurados deve funcionar.
        response = self.write(formats=["kitty", "css"], colors=LIGHT_PALETTE, dark=False)
        self.assertTrue(response["ok"])
        self.assertTrue(response["canUndo"])
        self.assertEqual(self.managed_files(), ["colors.css", "kitty.conf"])
        self.assertTrue(self.undo()["ok"])
        self.assertEqual((self.ananta / "kitty.conf").read_bytes(), old_kitty)
        self.assertEqual((self.ananta / "gtk-3.0.css").read_bytes(), old_gtk)

    def test_undo_refuses_modified_files_without_partial_changes(self):
        self.assertTrue(self.write(formats=["gtk", "kitty"])["ok"])
        self.assertTrue(self.write(formats=["gtk", "kitty", "css"], colors=LIGHT_PALETTE, dark=False)["ok"])
        target = self.ananta / "colors.css"
        target.write_text(target.read_text() + "/* alterado */\n")
        before = tree(self.ananta)
        response = self.undo()
        self.assertFalse(response["ok"])
        self.assertEqual(response["reason"], "conflict")
        self.assertEqual(tree(self.ananta), before)
        self.assertFalse(self.call(formats=["css"])["canUndo"])
        # Pode gravar por cima? Nao: alterado desde a ultima exportacao.
        self.assertEqual(self.write(formats=["gtk", "kitty", "css"], colors=LIGHT_PALETTE, dark=False)["reason"],
                         "conflict")
        self.assertEqual(tree(self.ananta), before)

    def test_undo_checks_missing_and_extra_files(self):
        self.assertTrue(self.write(formats=["gtk", "kitty"])["ok"])
        gen1_kitty = (self.ananta / "kitty.conf").read_bytes()
        self.assertTrue(self.write(formats=["kitty"], colors=LIGHT_PALETTE, dark=False)["ok"])
        extra = self.ananta / "gtk-3.0.css"
        extra.write_text("externo\n")
        before = tree(self.ananta)
        response = self.undo()
        self.assertEqual(response["reason"], "conflict")
        self.assertEqual(tree(self.ananta), before)
        extra.unlink()
        (self.ananta / "kitty.conf").write_text("mexido\n")
        self.assertEqual(self.undo()["reason"], "conflict")
        (self.ananta / "kitty.conf").write_bytes(
            (pe._kitty_conf(pe.derive_roles(pe.validate_colors(LIGHT_PALETTE), False))).encode())
        # O conteudo acima tem de ser exatamente o da ultima geracao.
        self.assertTrue(self.undo()["ok"])
        self.assertEqual((self.ananta / "kitty.conf").read_bytes(), gen1_kitty)
        self.assertTrue((self.ananta / "gtk-3.0.css").exists())

    def test_undo_detects_deleted_file_since_export(self):
        self.assertTrue(self.write(formats=["kitty", "css"])["ok"])
        (self.ananta / "colors.css").unlink()
        before = tree(self.ananta)
        response = self.undo()
        self.assertFalse(response["ok"])
        self.assertEqual(response["reason"], "conflict")
        self.assertEqual(tree(self.ananta), before)

    def test_undo_state_errors(self):
        fresh = self.root / "vazio"
        fresh.mkdir()
        response = pe.handle({"action": "undo", "directory": str(fresh)})
        self.assert_contract(response)
        self.assertEqual(response["reason"], "backup")
        self.assertEqual(pe.handle({"action": "undo", "directory": str(self.root / "some")})["reason"], "missing")
        self.assertEqual(pe.handle({"action": "undo", "directory": "relativo"})["reason"], "invalid")
        self.assertTrue(self.write(formats=["kitty"])["ok"])
        state = self.ananta / pe.STATE_NAME
        state.write_text("{corrompido")
        before = tree(self.ananta)
        self.assertEqual(self.undo()["reason"], "backup")
        self.assertEqual(tree(self.ananta), before)
        self.assertFalse(self.call()["canUndo"])
        self.assertEqual(self.write()["reason"], "backup")
        self.assertEqual(tree(self.ananta), before)
        state.unlink()
        state.symlink_to(self.root / "alvo-inexistente")
        before = tree(self.ananta)
        self.assertEqual(self.undo()["reason"], "unsafe")
        self.assertEqual(self.write()["reason"], "unsafe")
        self.assertEqual(tree(self.ananta), before)
        preview = self.call()
        self.assertTrue(preview["ok"])
        self.assertFalse(preview["canUndo"])

    def test_undo_ignores_state_with_corrupt_backup(self):
        self.assertTrue(self.write(formats=["kitty"])["ok"])
        self.assertTrue(self.write(formats=["kitty", "css"], colors=LIGHT_PALETTE, dark=False)["ok"])
        state_path = self.ananta / pe.STATE_NAME
        state = json.loads(state_path.read_text())
        name = sorted(state["undo"]["restore"])[0]
        state["undo"]["restore"][name]["content"] = base64.b64encode(b"conteudo errado").decode()
        state_path.write_text(json.dumps(state))
        before = tree(self.ananta)
        response = self.undo()
        self.assertFalse(response["ok"])
        self.assertEqual(response["reason"], "backup")
        self.assertEqual(tree(self.ananta), before)
        self.assertFalse(self.call()["canUndo"])

    def test_undo_removes_state_symlinked_to_target(self):
        self.assertTrue(self.write(formats=["kitty"])["ok"])
        outside = self.root / "fora.txt"
        outside.write_text("nao tocar\n")
        (self.ananta / "kitty.conf").unlink()
        (self.ananta / "kitty.conf").symlink_to(outside)
        response = self.undo()
        self.assertEqual(response["reason"], "unsafe")
        self.assertEqual(outside.read_text(), "nao tocar\n")


# ---------------------------------------------------------------------------
class ConflictSafetyTests(Base):
    def test_refuses_external_target_before_creating_ananta(self):
        self.ananta.mkdir()
        (self.ananta / "kitty.conf").write_text("externo\n")
        before = tree(self.dest)
        response = self.write(formats=["kitty", "css"])
        self.assertFalse(response["ok"])
        self.assertEqual(response["reason"], "conflict")
        self.assertEqual(tree(self.dest), before)
        # Sem Ananta previa, nada e criado.
        other = self.root / "outro"
        other.mkdir()
        dest2 = self.root / "dest2"
        dest2.mkdir()
        (dest2 / "Ananta").mkdir()
        (dest2 / "Ananta" / "kitty.conf").write_text("externo\n")
        response = pe.handle({"action": "write", "colors": PALETTE, "formats": ["kitty", "css"],
                              "directory": str(dest2)})
        self.assertEqual(response["reason"], "conflict")
        self.assertFalse((dest2 / "Ananta" / "colors.css").exists())
        self.assertFalse((dest2 / "Ananta" / pe.STATE_NAME).exists())
        self.assertEqual(tree(other), {})

    def test_refuses_modified_or_deleted_managed_file(self):
        self.assertTrue(self.write(formats=["kitty", "gtk"])["ok"])
        kitty = self.ananta / "kitty.conf"
        kitty.write_text(kitty.read_text() + "# mexido\n")
        before = tree(self.dest)
        response = self.write(formats=["kitty", "gtk", "css"], colors=LIGHT_PALETTE, dark=False)
        self.assertEqual(response["reason"], "conflict")
        self.assertEqual(tree(self.dest), before)
        kitty.unlink()
        before = tree(self.dest)
        response = self.write(formats=["kitty", "gtk"])
        self.assertEqual(response["reason"], "conflict")
        self.assertEqual(tree(self.dest), before)

    def test_refuses_external_file_occupying_new_target(self):
        self.assertTrue(self.write(formats=["kitty"])["ok"])
        external = self.ananta / "colors.css"
        external.write_text("externo\n")
        before = tree(self.dest)
        response = self.write(formats=["kitty", "css"], colors=LIGHT_PALETTE, dark=False)
        self.assertEqual(response["reason"], "conflict")
        self.assertEqual(tree(self.dest), before)
        self.assertEqual(external.read_text(), "externo\n")

    def test_external_unrelated_file_is_preserved(self):
        self.assertTrue(self.write(formats=["kitty"])["ok"])
        note = self.ananta / "LEIA-ME.txt"
        note.write_text("meu arquivo\n")
        self.assertTrue(self.write(formats=["kitty", "css"], colors=LIGHT_PALETTE, dark=False)["ok"])
        self.assertEqual(note.read_text(), "meu arquivo\n")
        self.assertTrue(self.undo()["ok"])
        self.assertEqual(note.read_text(), "meu arquivo\n")
        self.assertEqual(self.managed_files(), ["LEIA-ME.txt", "kitty.conf"])
        self.assertTrue(self.ananta.exists())
        self.assertTrue((self.ananta / pe.STATE_NAME).exists())
        self.assertFalse(self.call()["canUndo"])

    def test_symlinks_and_special_files_are_rejected(self):
        outside = self.root / "fora"
        outside.mkdir()
        (outside / "precioso.txt").write_text("nao tocar\n")
        # Destino e componente do caminho sao symlinks.
        link_dest = self.root / "atalho-dest"
        link_dest.symlink_to(self.dest)
        for action in ("preview", "write", "undo"):
            payload = {"action": action, "colors": PALETTE, "formats": ["kitty"],
                       "directory": str(link_dest)}
            response = pe.handle(payload)
            self.assert_contract(response)
            self.assertEqual(response["reason"], "unsafe", action)
        nested = self.root / "pai-link"
        nested.symlink_to(self.root)
        response = self.call(directory=str(nested / "dest"))
        self.assertEqual(response["reason"], "unsafe")
        self.assertEqual(self.write(directory=str(nested / "dest"))["reason"], "unsafe")
        # Ananta como symlink ou arquivo.
        self.ananta.symlink_to(outside)
        response = self.write()
        self.assertEqual(response["reason"], "unsafe")
        self.assertEqual(self.call()["reason"], "unsafe")
        self.assertEqual(self.undo()["reason"], "unsafe")
        self.ananta.unlink()
        self.ananta.write_text("arquivo\n")
        self.assertEqual(self.write()["reason"], "unsafe")
        self.assertEqual(self.call()["reason"], "unsafe")
        self.ananta.unlink()
        # Alvo como symlink antes da primeira exportacao.
        self.ananta.mkdir()
        (self.ananta / "kitty.conf").symlink_to(outside / "precioso.txt")
        response = self.write()
        self.assertEqual(response["reason"], "unsafe")
        self.assertEqual((outside / "precioso.txt").read_text(), "nao tocar\n")
        self.assertFalse((self.ananta / pe.STATE_NAME).exists())
        # Alvo como diretorio.
        (self.ananta / "kitty.conf").unlink()
        (self.ananta / "kitty.conf").mkdir()
        self.assertEqual(self.write()["reason"], "unsafe")
        (self.ananta / "kitty.conf").rmdir()
        # Alvo vira symlink depois da exportacao.
        self.assertTrue(self.write()["ok"])
        (self.ananta / "kitty.conf").unlink()
        (self.ananta / "kitty.conf").symlink_to(outside / "precioso.txt")
        self.assertEqual(self.write()["reason"], "unsafe")
        self.assertEqual(self.undo()["reason"], "unsafe")
        self.assertEqual((outside / "precioso.txt").read_text(), "nao tocar\n")

    def test_directory_path_validation(self):
        file_path = self.root / "arquivo"
        file_path.write_text("x")
        self.assertEqual(self.call(directory=str(file_path))["reason"], "unsafe")
        self.assertEqual(self.write(directory=str(file_path))["reason"], "unsafe")
        self.assertEqual(self.write(directory=str(self.root / "nao-existe"))["reason"], "missing")
        response = self.write(directory=str(self.root / "nao-existe"))
        self.assertEqual(response["directory"], str(self.root / "nao-existe" / "Ananta"))
        self.assertTrue(self.call(directory=str(self.dest) + "/")["ok"])
        slash = self.call(directory=str(self.dest) + "///")
        self.assertTrue(slash["ok"])
        self.assertEqual(slash["directory"], str(self.ananta))
        # Ananta nao existe mas o preview nao reclama nem cria.
        empty = self.root / "vazio"
        empty.mkdir()
        self.assertTrue(self.call(directory=str(empty))["ok"])
        self.assertEqual(list(empty.iterdir()), [])
        # Caminho relativo nao produz directory.
        relative = self.call(directory="dest")
        self.assertEqual(relative["directory"], "")


# ---------------------------------------------------------------------------
class TemplateErrorTests(Base):
    def test_templates_path_validation(self):
        # Destino valido, templates ausente/invalido.
        response = self.write(formats=["custom"])
        self.assertEqual(response["reason"], "invalid")
        response = self.write(formats=["custom"], templates=str(self.root / "nao-existe"))
        self.assertEqual(response["reason"], "missing")
        file_path = self.root / "arquivo.txt"
        file_path.write_text("x")
        response = self.write(formats=["custom"], templates=str(file_path))
        self.assertEqual(response["reason"], "invalid")
        link = self.root / "link-templates"
        link.symlink_to(self.templates)
        self.assertEqual(self.write(formats=["custom"], templates=str(link))["reason"], "unsafe")
        parent = self.root / "pai-templates"
        parent.symlink_to(self.root)
        self.assertEqual(self.write(formats=["custom"], templates=str(parent / "templates"))["reason"], "unsafe")
        # Preview com destino inexistente ainda valida templates.
        response = self.call(formats=["custom"], templates=str(self.root / "nao-existe"),
                             directory=str(self.root / "tambem-nao-existe"))
        self.assertEqual(response["reason"], "missing")

    def test_template_entries_safety(self):
        outside = self.root / "fora.txt"
        outside.write_text("{{primary}}\n")
        (self.templates / "a.conf.tmpl").symlink_to(outside)
        self.assertEqual(self.write(formats=["custom"], templates=str(self.templates))["reason"], "unsafe")
        (self.templates / "a.conf.tmpl").unlink()
        (self.templates / "sub").mkdir()
        self.assertEqual(self.write(formats=["custom"], templates=str(self.templates))["reason"], "unsafe")
        (self.templates / "sub").rmdir()
        self.put_template("notas.txt", "{{primary}}\n")
        self.assertEqual(self.write(formats=["custom"], templates=str(self.templates))["reason"], "template")
        (self.templates / "notas.txt").unlink()
        self.assertEqual(self.write(formats=["custom"], templates=str(self.templates))["reason"], "template")

    def test_template_name_collisions_and_invalid_names(self):
        for name in (["kitty.conf.tmpl", "colors.css.tmpl", "palette.json.tmpl", "vscode-theme.json.tmpl"]
                     + [output + ".tmpl" for output in NEW_NAMES]):
            with self.subTest(name=name):
                path = self.put_template(name, "{{primary}}\n")
                self.addCleanup(lambda p=path: p.unlink(missing_ok=True))
                response = self.write(formats=["custom", "kitty"], templates=str(self.templates))
                self.assertEqual(response["reason"], "conflict")
                self.assertEqual(self.managed_files() if self.ananta.exists() else [], [])
                path.unlink()
        for name in ("bad name.tmpl", "!.tmpl", ".oculto.tmpl", "..tmpl",
                     "x" * 70 + ".tmpl", "acentuação.tmpl"):
            with self.subTest(name=name):
                path = self.put_template(name, "x")
                response = self.write(formats=["custom"], templates=str(self.templates))
                self.assertEqual(response["reason"], "template")
                path.unlink()

    def test_invalid_template_syntax_via_cli(self):
        bad_contents = [
            "{{primary", "{{primary {{mode}}", "{{}}", "{{desconhecido}}",
            "{{primary | upper}}", "{{primary.hex | upper}}", "{{mode.hex}}",
            "{{primary + 1}}", "{{ primary.hex.hex }}", "{% include 'segredo' %}",
            "{% for x in y %}{{x}}{% endfor %}", "<* if {{ mode }} *>sim<* endif *>",
            "{{#include /etc/passwd}}", "{{ primary . hex }}", "{{primary!}}",
        ]
        for content in bad_contents:
            with self.subTest(content=content):
                path = self.put_template("t.conf.tmpl", content)
                response = self.cli({"action": "write", "colors": PALETTE, "dark": True,
                                     "formats": ["custom"], "directory": str(self.dest),
                                     "templates": str(self.templates)})
                self.assertFalse(response["ok"])
                self.assertEqual(response["reason"], "template")
                path.unlink()
                self.assertFalse(self.ananta.exists())

    def test_template_encoding_and_nul(self):
        for content in (b"\xff\xfe{{primary}}", b"ok\x00{{primary}}"):
            path = self.put_template("t.conf.tmpl", content)
            response = self.write(formats=["custom"], templates=str(self.templates))
            self.assertEqual(response["reason"], "template")
            path.unlink()

    def test_template_limits(self):
        # Template grande demais (> 64 KiB).
        big = self.put_template("big.conf.tmpl", "a" * (pe.MAX_TEMPLATE_BYTES + 1))
        response = self.write(formats=["custom"], templates=str(self.templates))
        self.assertEqual(response["reason"], "limit")
        big.unlink()
        # Saida maior que 64 KiB apos expandir {{role.rgb}}.
        body = "{{primary.rgb}}" * 4366
        self.assertLessEqual(len(body.encode()), pe.MAX_TEMPLATE_BYTES)
        path = self.put_template("expand.conf.tmpl", body)
        self.assertGreater(len(pe.render_template(body, pe.derive_roles(pe.validate_colors(PALETTE), True), "dark").encode()),
                           pe.MAX_OUTPUT_BYTES)
        response = self.write(formats=["custom"], templates=str(self.templates))
        self.assertEqual(response["reason"], "limit")
        path.unlink()
        # Muitos templates (> 32).
        for index in range(pe.MAX_TEMPLATES + 1):
            self.put_template(f"t{index:02d}.conf.tmpl", "{{primary}}\n")
        response = self.write(formats=["custom"], templates=str(self.templates))
        self.assertEqual(response["reason"], "limit")
        for index in range(pe.MAX_TEMPLATES + 1):
            (self.templates / f"t{index:02d}.conf.tmpl").unlink()
        # Total de saida (> 192 KiB): cada arquivo cabe, a soma nao.
        for index in range(4):
            self.put_template(f"big{index}.conf.tmpl", "x" * 50000 + "{{primary}}\n")
        response = self.write(formats=["custom"], templates=str(self.templates))
        self.assertEqual(response["reason"], "limit")
        for index in range(4):
            (self.templates / f"big{index}.conf.tmpl").unlink()
        # Tres templates do mesmo tamanho cabem.
        for index in range(3):
            self.put_template(f"ok{index}.conf.tmpl", "x" * 50000 + "{{primary}}\n")
        response = self.write(formats=["custom"], templates=str(self.templates))
        self.assertTrue(response["ok"])
        self.assertEqual(len(response["files"]), 3)


# ---------------------------------------------------------------------------
class RollbackAndPermissionTests(Base):
    def test_failure_writing_second_output_rolls_back_everything(self):
        original = pe._atomic_write

        def flaky(ananta, name, data, mode):
            if name == "colors.css":
                raise PermissionError("injetado")
            return original(ananta, name, data, mode)

        with patch.object(pe, "_atomic_write", side_effect=flaky):
            response = self.write(formats=["kitty", "css"])
        self.assertFalse(response["ok"])
        self.assertEqual(response["reason"], "permission")
        self.assertEqual(tree(self.dest), {})
        self.assertFalse(self.ananta.exists())
        self.assertTrue(self.write(formats=["kitty", "css"])["ok"])

    def test_failure_writing_state_rolls_back_to_previous_generation(self):
        self.assertTrue(self.write(formats=["kitty", "gtk"])["ok"])
        before = tree(self.dest)
        self.assertTrue(self.write(formats=["kitty", "css"], colors=LIGHT_PALETTE, dark=False)["ok"])
        self.assertTrue(self.undo()["ok"])  # deixa gtk+kitty restaurados (sem undo)
        self.assertTrue(self.write(formats=["kitty", "gtk"], colors=LIGHT_PALETTE, dark=False)["ok"])
        before = tree(self.dest)
        original = pe._atomic_write

        def flaky(ananta, name, data, mode):
            if name == pe.STATE_NAME:
                raise OSError("disco cheio")
            return original(ananta, name, data, mode)

        with patch.object(pe, "_atomic_write", side_effect=flaky):
            response = self.write(formats=["gtk", "css"], colors=PALETTE, dark=True)
        self.assertFalse(response["ok"])
        self.assertEqual(response["reason"], "failed")
        self.assertEqual(tree(self.dest), before)
        self.assertFalse(any(n.startswith(pe.TMP_PREFIX) for n in os.listdir(self.ananta)))

    def test_failure_when_removing_old_output_rolls_back(self):
        self.assertTrue(self.write(formats=["kitty", "gtk"])["ok"])
        gen1_kitty = (self.ananta / "kitty.conf").read_bytes()
        original_unlink = os.unlink

        def flaky_unlink(path, *args, **kwargs):
            if os.path.basename(os.fspath(path)) == "gtk-4.0.css":
                raise PermissionError("injetado")
            return original_unlink(path, *args, **kwargs)

        with patch.object(pe.os, "unlink", side_effect=flaky_unlink):
            response = self.write(formats=["kitty", "css"], colors=LIGHT_PALETTE, dark=False)
        self.assertFalse(response["ok"])
        self.assertEqual(response["reason"], "permission")
        self.assertEqual(self.managed_files(), ["gtk-3.0.css", "gtk-4.0.css", "kitty.conf"])
        self.assertEqual((self.ananta / "kitty.conf").read_bytes(), gen1_kitty)
        self.assertFalse((self.ananta / "colors.css").exists())
        self.assertFalse(any(n.startswith(pe.TMP_PREFIX) for n in os.listdir(self.ananta)))
        self.assertTrue(self.call()["canUndo"])

    def test_failure_during_undo_rolls_back_to_pre_undo_state(self):
        self.assertTrue(self.write(formats=["gtk", "kitty"])["ok"])
        self.assertTrue(self.write(formats=["kitty", "css"], colors=LIGHT_PALETTE, dark=False)["ok"])
        before = tree(self.dest)
        original = pe._atomic_write

        def flaky(ananta, name, data, mode):
            if name == "gtk-4.0.css":
                raise PermissionError("injetado")
            return original(ananta, name, data, mode)

        with patch.object(pe, "_atomic_write", side_effect=flaky):
            response = self.undo()
        self.assertFalse(response["ok"])
        self.assertEqual(response["reason"], "permission")
        self.assertEqual(tree(self.dest), before)
        self.assertTrue(self.call()["canUndo"])
        self.assertTrue(self.undo()["ok"])
        self.assertEqual(self.managed_files(), ["gtk-3.0.css", "gtk-4.0.css", "kitty.conf"])

    def test_failure_writing_managed_state_during_undo_rolls_back(self):
        self.assertTrue(self.write(formats=["kitty"])["ok"])
        self.assertTrue(self.write(formats=["kitty", "css"], colors=LIGHT_PALETTE, dark=False)["ok"])
        before = tree(self.dest)
        original = pe._atomic_write

        def flaky(ananta, name, data, mode):
            if name == pe.STATE_NAME:
                raise OSError("falha")
            return original(ananta, name, data, mode)

        with patch.object(pe, "_atomic_write", side_effect=flaky):
            response = self.undo()
        self.assertFalse(response["ok"])
        self.assertEqual(response["reason"], "failed")
        self.assertEqual(tree(self.dest), before)
        self.assertTrue(self.call()["canUndo"])
        self.assertTrue(self.undo()["ok"])
        self.assertEqual(self.managed_files(), ["kitty.conf"])

    @unittest.skipIf(os.geteuid() == 0, "root ignora permissoes de escrita")
    def test_permission_errors(self):
        # Diretorio de destino sem escrita.
        os.chmod(self.dest, 0o500)
        self.addCleanup(os.chmod, self.dest, 0o700)
        preview = self.call()
        self.assertTrue(preview["ok"])
        response = self.write()
        self.assertEqual(response["reason"], "permission")
        self.assertEqual(list(self.dest.iterdir()), [])
        os.chmod(self.dest, 0o700)
        # Template sem leitura.
        path = self.put_template("t.conf.tmpl", "{{primary}}")
        os.chmod(path, 0o000)
        self.addCleanup(os.chmod, path, 0o600)
        response = self.write(formats=["custom"], templates=str(self.templates))
        self.assertEqual(response["reason"], "permission")
        self.assertFalse(self.ananta.exists())
        os.chmod(path, 0o600)
        # Estado sem leitura.
        self.assertTrue(self.write(formats=["kitty"])["ok"])
        state = self.ananta / pe.STATE_NAME
        os.chmod(state, 0o000)
        self.addCleanup(os.chmod, state, 0o600)
        self.assertEqual(self.write()["reason"], "permission")
        self.assertEqual(self.undo()["reason"], "permission")
        preview = self.call()
        self.assertTrue(preview["ok"])
        self.assertFalse(preview["canUndo"])
        os.chmod(state, 0o600)
        self.assertTrue(self.call()["canUndo"])

    @unittest.skipIf(os.geteuid() == 0, "root ignora permissoes de escrita")
    def test_readonly_ananta_blocks_write_without_partial_files(self):
        self.ananta.mkdir()
        os.chmod(self.ananta, 0o500)
        self.addCleanup(os.chmod, self.ananta, 0o700)
        response = self.write(formats=["kitty", "css"])
        self.assertEqual(response["reason"], "permission")
        self.assertEqual([p.name for p in self.ananta.iterdir()], [])


if __name__ == "__main__":
    unittest.main()
