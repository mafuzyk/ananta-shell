"""Testes de unidade de export_preview.py, sem Matugen real, GUI ou rede."""
from __future__ import annotations

import base64
import contextlib
import hashlib
import importlib.util
import io
import itertools
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

LAB = Path(__file__).resolve().parents[1]
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))
import binaries as real_binaries
import export_preview

STYLES = ["tonal-spot", "expressive", "vibrant", "fidelity", "content", "rainbow", "neutral", "fruit-salad", "monochrome"]
KEYS = ["primary", "secondary", "tertiary", "primary_container", "on_primary", "on_surface",
        "surface", "surface_container_highest", "source_color"]
PNG = bytes.fromhex("89504e470d0a1a0a") + b"previa-local"
JPEG = bytes.fromhex("ffd8ffe0") + b"previa-local"
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"previa-local"
HOLD = {key: "#" + f"{index + 1:02x}" * 3 for index, key in enumerate(KEYS)}
ORIGINAL_RESOLVE = real_binaries.resolve
_COUNTER = itertools.count()

FAKE_MATUGEN = f"""#!{sys.executable}
import hashlib, json, os, sys
args = sys.argv[1:]
log = os.environ.get("FAKE_MATUGEN_LOG")
if log:
    with open(log, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(args) + "\\n")
def value(flag):
    i = args.index(flag) if flag in args else -1
    return args[i + 1] if i >= 0 and i + 1 < len(args) else ""
mode = value("--mode")
style = value("--type").removeprefix("scheme-")
keys = {KEYS!r}
colors = {{}}
for key in keys:
    def make(tone):
        return {{"color": "#" + hashlib.sha256("|".join([style, key, tone]).encode()).hexdigest()[:6]}}
    colors[key] = {{"light": make("light"), "dark": make("dark"), "default": make("default")}}
sys.stdout.write(json.dumps({{"mode": mode, "colors": colors}}))
"""


def expected_palette(style: str, tone: str) -> dict[str, str]:
    return {
        key: "#" + hashlib.sha256("|".join([style, key, tone]).encode()).hexdigest()[:6]
        for key in KEYS
    }


def load_module(path: Path):
    name = f"export_preview_sandbox_{next(_COUNTER)}"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CliResult:
    def __init__(self, code: int, stdout: str, stderr: str, resolve):
        self.code = code
        self.stdout = stdout
        self.stderr = stderr
        self.resolve = resolve


class ExportPreviewTests(unittest.TestCase):
    def make_sandbox(self, *, base=None, template=True, image: bytes = PNG):
        tmp = tempfile.TemporaryDirectory(prefix="ananta-export-preview-")
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        lab = root / "laboratorio"
        bin_dir = root / "bin"
        cache = root / "cache"
        rogue = root / "rogue"
        for folder in (lab, bin_dir, cache, rogue):
            folder.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(LAB / "export_preview.py", lab / "export_preview.py")
        shutil.copyfile(LAB / "binaries.py", lab / "binaries.py")
        shutil.copyfile(LAB / "matugen.toml", lab / "matugen.toml")
        if template is True:
            shutil.copyfile(LAB / "preview_template.html", lab / "preview_template.html")
        elif isinstance(template, str):
            (lab / "preview_template.html").write_text(template, encoding="utf-8")
        if base is not None:
            (root / "dashboard.html").write_text(base, encoding="utf-8")
        matugen = bin_dir / "matugen"
        matugen.write_text(FAKE_MATUGEN, encoding="utf-8")
        matugen.chmod(0o755)
        rogue_matugen = rogue / "matugen"
        rogue_matugen.write_text(
            '#!/bin/sh\necho rogue >> "$ROGUE_MATUGEN_LOG"\nexit 99\n', encoding="utf-8"
        )
        rogue_matugen.chmod(0o755)
        image_path = root / "wall.img"
        image_path.write_bytes(image)
        module = load_module(lab / "export_preview.py")
        return {
            "root": root, "lab": lab, "bin": bin_dir, "cache": cache, "rogue": rogue,
            "matugen": matugen, "image": image_path, "module": module,
            "log": root / "matugen.log", "rogue_log": root / "rogue.log",
            "destination": cache / "ananta" / "preview" / "dashboard.html",
        }

    def run_cli(self, sb, args, *, matugen="default", resolve=None, env=None) -> CliResult:
        module = sb["module"]
        if resolve is None:
            path = str(sb["matugen"]) if matugen == "default" else matugen
            patcher = mock.patch.object(module.binaries, "resolve", return_value=path)
        else:
            patcher = mock.patch.object(module.binaries, "resolve", side_effect=resolve)
        merged = {
            "XDG_CACHE_HOME": str(sb["cache"]),
            "FAKE_MATUGEN_LOG": str(sb["log"]),
            "ROGUE_MATUGEN_LOG": str(sb["rogue_log"]),
            "PATH": str(sb["rogue"]) + os.pathsep + os.environ.get("PATH", ""),
        }
        if env:
            merged.update(env)
        out, err = io.StringIO(), io.StringIO()
        with patcher as resolve_mock, mock.patch.dict(os.environ, merged):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = module.main([str(item) for item in args])
        return CliResult(code, out.getvalue(), err.getvalue(), resolve_mock)

    def read_log(self, sb):
        if not sb["log"].exists():
            return []
        return [
            json.loads(line)
            for line in sb["log"].read_text(encoding="utf-8").splitlines()
            if line
        ]

    def seed_from_html(self, html: str):
        line = next((item for item in html.splitlines() if item.startswith("const nativeSeed=")), None)
        self.assertIsNotNone(line, "linha const nativeSeed presente")
        self.assertTrue(line.endswith("};"), "declaração nativeSeed termina com };")
        return json.loads(line[len("const nativeSeed="):-1])

    def assert_matugen_args(self, calls, *, tone, config, image):
        self.assertEqual(len(calls), len(STYLES))
        for index, args in enumerate(calls):
            self.assertEqual(args[0], "--dry-run")
            self.assertEqual(args[1:5], ["-c", str(config), "--source-color-index", "0"])
            self.assertEqual(args[5:11], ["--mode", tone, "--type", "scheme-" + STYLES[index], "--json", "hex"])
            self.assertEqual(args[11:], ["image", str(Path(image).resolve())])

    def test_preview_template_is_self_contained_and_has_markers(self):
        template = (LAB / "preview_template.html").read_text(encoding="utf-8")
        size = len(template.encode("utf-8"))
        self.assertGreaterEqual(size, 5000)
        self.assertLessEqual(size, 9 * 1024)
        self.assertIn("<!-- wallpaper-slot -->", template)
        self.assertIn("const nativeSeed=null;", template)
        self.assertIn("GPL-3.0-or-later", template)
        self.assertIn("Mafu", template)
        for forbidden in ("http://", "https://", "@import", "url(", "//cdn"):
            self.assertNotIn(forbidden, template)
        self.assertIsNone(re.search(r"\b(ai|openai|chatgpt|claude|copilot|gemini|llm)\b", template.lower()))
        self.assertIn("prefers-color-scheme", template)
        self.assertIn("nativeSeed.follow", template)
        self.assertIn("nativeSeed.hold", template)
        for scheme in STYLES:
            self.assertIn(scheme, template)
        for key in KEYS:
            self.assertIn(key, template)

    def test_styles_and_keys_match_exportar_contract(self):
        self.assertEqual(list(export_preview.STYLES), STYLES)
        self.assertEqual(list(export_preview.KEYS), KEYS)

    def test_tone_of_precedence(self):
        tone_of = export_preview.tone_of
        self.assertEqual(tone_of("light", "{}"), "light")
        self.assertEqual(tone_of("dark", '{"settingsTone":"light"}'), "dark")
        self.assertEqual(tone_of("light", "not json"), "light")
        self.assertEqual(tone_of("", '{"settingsTone":"light"}'), "light")
        self.assertEqual(tone_of(None, '{"settingsTone":"dark"}'), "dark")
        self.assertEqual(tone_of("auto", '{"settingsTone":"light"}'), "light")
        self.assertEqual(tone_of("invalid", '{"settingsTone":"dark"}'), "dark")
        for tone, settings in [
            ("", "{}"), ("auto", "{}"), ("", '{"settingsTone":"auto"}'), ("", '{"settingsTone":"blue"}'),
            ("", '{"settingsTone":true}'), ("", "null"), ("", "[]"), ("", "5"), ("", "not json"),
            (None, "{}"), (None, "not json"), (None, None), ("", None),
        ]:
            self.assertEqual(tone_of(tone, settings), "dark", ([tone, settings]))
        self.assertEqual(tone_of(None, '{"settingsTone":"light"}'), "light")
        self.assertEqual(tone_of("auto", '{"settingsTone":"light"}'), "light")
        self.assertEqual(tone_of("", {"settingsTone": "light"}), "light")
        self.assertEqual(tone_of("auto", {"settingsTone": "dark"}), "dark")
        self.assertEqual(tone_of("light", {"settingsTone": "dark"}), "light")
        self.assertEqual(tone_of("", {"settingsTone": "auto"}), "dark")

    def test_extract_helper_runs_the_resolved_binary_with_exact_arguments(self):
        sb = self.make_sandbox()
        module = sb["module"]
        config = sb["lab"] / "matugen.toml"
        with mock.patch.dict(os.environ, {"FAKE_MATUGEN_LOG": str(sb["log"])}):
            colors = module.extract(
                str(sb["image"]), "fruit-salad", "light", str(sb["matugen"]), config
            )
        self.assertEqual(colors, expected_palette("fruit-salad", "light"))
        calls = self.read_log(sb)
        self.assertEqual(
            calls,
            [[
                "--dry-run", "-c", str(config), "--source-color-index", "0",
                "--mode", "light", "--type", "scheme-fruit-salad",
                "--json", "hex", "image", str(sb["image"].resolve()),
            ]],
        )
        with mock.patch.object(module.binaries, "resolve", return_value=None) as resolve:
            with self.assertRaises(module.ExportError) as caught:
                module.extract(str(sb["image"]), "fruit-salad", "light")
        resolve.assert_called_once_with("matugen")
        self.assertIn("Matugen não encontrado ou não confiável.", str(caught.exception))
        self.assertEqual(len(self.read_log(sb)), 1)

    def test_all_nine_schemes_use_preview_template_fallback(self):
        sb = self.make_sandbox()
        settings = {"settingsTone": "light", "keep": True}
        result = self.run_cli(sb, [sb["image"], "expressive", "auto", json.dumps(HOLD), json.dumps(settings)])
        self.assertEqual(result.code, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(result.stdout, str(sb["destination"]) + "\n")
        result.resolve.assert_called_once_with("matugen")
        html = sb["destination"].read_text(encoding="utf-8")
        self.assertNotIn("<!-- wallpaper-slot -->", html)
        self.assertNotIn("const nativeSeed=null;", html)
        self.assertIn("data:image/png;base64," + base64.b64encode(PNG).decode("ascii"), html)
        self.assertIn("Prévia do papel de parede", html)
        seed = self.seed_from_html(html)
        self.assertEqual(sorted(seed), ["follow", "hold", "id", "jay", "schemes", "style"])
        self.assertEqual(seed["style"], "expressive")
        self.assertIs(seed["follow"], True)
        self.assertEqual(seed["hold"], HOLD)
        self.assertEqual(seed["jay"], settings)
        self.assertRegex(seed["id"], r"^[0-9a-f]{16}$")
        self.assertEqual(list(seed["schemes"]), STYLES)
        for style in STYLES:
            self.assertEqual(seed["schemes"][style], expected_palette(style, "light"), style)
        self.assert_matugen_args(
            self.read_log(sb), tone="light", config=sb["lab"] / "matugen.toml", image=sb["image"]
        )
        self.assertFalse(sb["rogue_log"].exists(), "matugen do PATH não pode ser usado")

    def test_image_magic_accepts_png_jpeg_and_webp(self):
        for data, mime in [(PNG, "png"), (JPEG, "jpeg"), (WEBP, "webp")]:
            with self.subTest(mime=mime):
                sb = self.make_sandbox(image=data)
                result = self.run_cli(sb, [sb["image"], "tonal-spot", "auto", json.dumps(HOLD)])
                self.assertEqual(result.code, 0, result.stderr)
                html = sb["destination"].read_text(encoding="utf-8")
                expected = "data:image/" + mime + ";base64," + base64.b64encode(data).decode("ascii")
                self.assertIn(expected, html)

    def test_automatic_and_fixed_modes_replace_output_atomically(self):
        sb = self.make_sandbox()
        first = self.run_cli(sb, [sb["image"], "monochrome", "fixa", json.dumps(HOLD), "{}", "light"])
        self.assertEqual(first.code, 0, first.stderr)
        folder = sb["cache"] / "ananta" / "preview"
        self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(sb["destination"].stat().st_mode), 0o600)
        self.assertEqual([item.name for item in folder.iterdir()], ["dashboard.html"])
        seed = self.seed_from_html(sb["destination"].read_text(encoding="utf-8"))
        self.assertEqual(seed["style"], "monochrome")
        self.assertIs(seed["follow"], False)
        self.assertEqual(seed["hold"], HOLD)
        self.assertEqual(seed["schemes"]["monochrome"], expected_palette("monochrome", "light"))
        sb["log"].unlink(missing_ok=True)
        second = self.run_cli(sb, [sb["image"], "neutral", "auto", json.dumps(HOLD), "{}", "dark"])
        self.assertEqual(second.code, 0, second.stderr)
        self.assertEqual([item.name for item in folder.iterdir()], ["dashboard.html"])
        self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(sb["destination"].stat().st_mode), 0o600)
        replaced = self.seed_from_html(sb["destination"].read_text(encoding="utf-8"))
        self.assertEqual(replaced["style"], "neutral")
        self.assertIs(replaced["follow"], True)
        self.assert_matugen_args(
            self.read_log(sb), tone="dark", config=sb["lab"] / "matugen.toml", image=sb["image"]
        )

    def test_tone_precedence_through_cli_and_four_argument_compatibility(self):
        sb = self.make_sandbox()
        cases = [
            (None, {"settingsTone": "light"}, "light"),
            (None, {"settingsTone": "dark"}, "dark"),
            (None, {}, "dark"),
            (None, {"settingsTone": "auto"}, "dark"),
            ("light", {}, "light"),
            ("light", {"settingsTone": "dark"}, "light"),
            ("dark", {"settingsTone": "light"}, "dark"),
            ("auto", {"settingsTone": "light"}, "light"),
            ("blue", {"settingsTone": "dark"}, "dark"),
        ]
        for tone, settings, expected in cases:
            with self.subTest(tone=tone, settings=settings):
                sb["log"].unlink(missing_ok=True)
                args = [sb["image"], "vibrant", "auto", json.dumps(HOLD), json.dumps(settings)]
                if tone is not None:
                    args.append(tone)
                result = self.run_cli(sb, args)
                self.assertEqual(result.code, 0, result.stderr)
                calls = self.read_log(sb)
                self.assertEqual(len(calls), len(STYLES))
                self.assertTrue(all(call[6] == expected for call in calls), calls)
                seed = self.seed_from_html(sb["destination"].read_text(encoding="utf-8"))
                self.assertEqual(list(seed["schemes"]), STYLES)
                for style in STYLES:
                    self.assertEqual(seed["schemes"][style], expected_palette(style, expected), style)
                self.assertIs(seed["follow"], True)
                self.assertEqual(seed["jay"], settings)
        sb["log"].unlink(missing_ok=True)
        compat = self.run_cli(sb, [sb["image"], "tonal-spot", "auto", json.dumps(HOLD)])
        self.assertEqual(compat.code, 0, compat.stderr)
        self.assertTrue(all(call[6] == "dark" for call in self.read_log(sb)))
        seed = self.seed_from_html(sb["destination"].read_text(encoding="utf-8"))
        self.assertEqual(seed["jay"], {})
        self.assertEqual(seed["schemes"]["tonal-spot"], expected_palette("tonal-spot", "dark"))

    def test_dashboard_html_override_takes_precedence_and_missing_markers_fail(self):
        custom = (
            "<!doctype html>\n<html><body>\n<!-- wallpaper-slot -->\n<script>\n"
            "const nativeSeed=null;\n</script>\n<p>BASE PERSONALIZADA</p>\n</body></html>\n"
        )
        sb = self.make_sandbox(base=custom)
        result = self.run_cli(sb, [sb["image"], "vibrant", "fixa", json.dumps(HOLD)])
        self.assertEqual(result.code, 0, result.stderr)
        html = sb["destination"].read_text(encoding="utf-8")
        self.assertIn("BASE PERSONALIZADA", html)
        self.assertNotIn("Prévia do papel de parede", html)
        self.assertNotIn("<!-- wallpaper-slot -->", html)
        self.assertNotIn("const nativeSeed=null;", html)
        seed = self.seed_from_html(html)
        self.assertEqual(seed["style"], "vibrant")
        self.assertIs(seed["follow"], False)
        self.assertEqual(seed["hold"], HOLD)
        self.assertEqual(seed["jay"], {})
        self.assertEqual(seed["schemes"], {style: expected_palette(style, "dark") for style in STYLES})

        broken = self.make_sandbox(base="<html>sem marcadores</html>\n")
        failed = self.run_cli(broken, [broken["image"], "tonal-spot", "auto", json.dumps(HOLD)])
        self.assertEqual(failed.code, 1)
        self.assertEqual(failed.stdout, "")
        self.assertIn("Falta a base do Dashboard.", failed.stderr)
        self.assertEqual(list(broken["cache"].iterdir()), [])
        self.assertEqual(self.read_log(broken), [])

    def test_missing_template_and_incomplete_markers_fail(self):
        sandboxes = [
            self.make_sandbox(template=False),
            self.make_sandbox(template="<html>sem marcadores</html>\n"),
            self.make_sandbox(base="<html>sem marcadores</html>\n"),
            self.make_sandbox(base="<!-- wallpaper-slot -->\n"),
            self.make_sandbox(template="<!-- wallpaper-slot -->\n"),
        ]
        for sb in sandboxes:
            with self.subTest(root=sb["root"].name):
                result = self.run_cli(sb, [sb["image"], "tonal-spot", "auto", json.dumps(HOLD)])
                self.assertEqual(result.code, 1)
                self.assertEqual(result.stdout, "")
                self.assertTrue(result.stderr.startswith("Falha ao gerar o Dashboard."), result.stderr)
                self.assertIn("Falta a base do Dashboard.", result.stderr)
                result.resolve.assert_not_called()
                self.assertEqual(list(sb["cache"].iterdir()), [])
                self.assertEqual(self.read_log(sb), [])

    def test_temp_directory_is_cleaned_and_previous_preview_survives_errors(self):
        sb = self.make_sandbox()
        first = self.run_cli(sb, [sb["image"], "neutral", "auto", json.dumps(HOLD)])
        self.assertEqual(first.code, 0, first.stderr)
        folder = sb["cache"] / "ananta" / "preview"
        before = sb["destination"].read_text(encoding="utf-8")
        module = sb["module"]
        with mock.patch.object(module.os, "replace", side_effect=OSError("falha simulada")):
            failed = self.run_cli(sb, [sb["image"], "rainbow", "auto", json.dumps(HOLD)])
        self.assertEqual(failed.code, 1)
        self.assertEqual(failed.stdout, "")
        self.assertTrue(failed.stderr.startswith("Falha ao gerar o Dashboard."), failed.stderr)
        self.assertIn("Não foi possível gravar a prévia.", failed.stderr)
        self.assertEqual(sb["destination"].read_text(encoding="utf-8"), before)
        self.assertEqual([item.name for item in folder.iterdir()], ["dashboard.html"])

    def test_relative_xdg_cache_home_falls_back_to_home_cache(self):
        sb = self.make_sandbox()
        home = sb["root"] / "home"
        home.mkdir()
        result = self.run_cli(
            sb, [sb["image"], "tonal-spot", "auto", json.dumps(HOLD)],
            env={"XDG_CACHE_HOME": "relativo", "HOME": str(home)},
        )
        self.assertEqual(result.code, 0, result.stderr)
        destination = home / ".cache" / "ananta" / "preview" / "dashboard.html"
        self.assertEqual(result.stdout, str(destination) + "\n")
        self.assertTrue(destination.is_file())
        self.assertEqual(stat.S_IMODE(destination.parent.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(destination.stat().st_mode), 0o600)

    def test_matugen_resolution_fails_closed_when_missing(self):
        sb = self.make_sandbox()
        result = self.run_cli(sb, [sb["image"], "tonal-spot", "auto", json.dumps(HOLD)], matugen=None)
        self.assertEqual(result.code, 1)
        self.assertEqual(result.stdout, "")
        self.assertTrue(result.stderr.startswith("Falha ao gerar o Dashboard."), result.stderr)
        self.assertIn("Matugen não encontrado ou não confiável.", result.stderr)
        result.resolve.assert_called_once_with("matugen")
        self.assertEqual(self.read_log(sb), [])
        self.assertFalse(sb["rogue_log"].exists())
        self.assertEqual(list(sb["cache"].iterdir()), [])

    def test_untrusted_matugen_is_rejected_without_path_lookup(self):
        sb = self.make_sandbox()
        sb["matugen"].chmod(0o775)  # grupo pode escrever: rejeitado mesmo se uid for 0

        def resolver(name):
            self.assertEqual(name, "matugen")
            return ORIGINAL_RESOLVE(name, roots=(sb["bin"],), trusted_uid=0)

        self.assertIsNone(ORIGINAL_RESOLVE("matugen", roots=(sb["bin"],), trusted_uid=0))
        result = self.run_cli(
            sb, [sb["image"], "tonal-spot", "auto", json.dumps(HOLD)], resolve=resolver
        )
        self.assertEqual(result.code, 1)
        self.assertEqual(result.stdout, "")
        self.assertTrue(result.stderr.startswith("Falha ao gerar o Dashboard."), result.stderr)
        self.assertIn("Matugen não encontrado ou não confiável.", result.stderr)
        self.assertEqual(self.read_log(sb), [])
        self.assertFalse(sb["rogue_log"].exists())
        self.assertEqual(list(sb["cache"].iterdir()), [])

    def test_invalid_inputs_fail_cleanly_without_matugen_calls(self):
        sb = self.make_sandbox()
        bad_image = sb["root"] / "not-image.txt"
        bad_image.write_text("texto", encoding="utf-8")
        wave = sb["root"] / "wave.bin"
        wave.write_bytes(b"RIFF\x24\x00\x00\x00WAVEfmt ")
        cases = [
            ([sb["image"], "bogus", "auto", json.dumps(HOLD), "{}"], "Confira a imagem e o estilo."),
            ([sb["image"], "tonal-spot", "invalido", json.dumps(HOLD), "{}"], "Confira a imagem e o estilo."),
            (["", "tonal-spot", "auto", json.dumps(HOLD), "{}"], "Confira a imagem e o estilo."),
            ([], "Confira a imagem e o estilo."),
            ([sb["image"], "tonal-spot"], "Confira a imagem e o estilo."),
            ([sb["image"], "light", "auto", json.dumps(HOLD), "{}"], "Confira a imagem e o estilo."),
            ([sb["image"], "tonal-spot", "auto", "{}", "{}"], "Paleta incompleta."),
            ([sb["image"], "tonal-spot", "auto", json.dumps({**HOLD, "primary": "red"}), "{}"], "Paleta incompleta."),
            ([sb["image"], "tonal-spot", "auto", json.dumps({k: v for k, v in HOLD.items() if k != "surface"}), "{}"],
             "Paleta incompleta."),
            ([sb["image"], "tonal-spot", "auto", "not json", "{}"], "Paleta incompleta."),
            ([sb["image"], "tonal-spot", "auto", "null", "{}"], "Paleta incompleta."),
            ([sb["image"], "tonal-spot", "auto", json.dumps(HOLD), "{bad"], "Ajustes inválidos."),
            ([bad_image, "tonal-spot", "auto", json.dumps(HOLD), "{}"], "Formato de imagem inválido."),
            ([wave, "tonal-spot", "auto", json.dumps(HOLD), "{}"], "Formato de imagem inválido."),
            ([sb["root"] / "missing.png", "tonal-spot", "auto", json.dumps(HOLD), "{}"], "Não foi possível ler a imagem."),
        ]
        for args, message in cases:
            with self.subTest(args=args):
                result = self.run_cli(sb, args)
                self.assertEqual(result.code, 1)
                self.assertEqual(result.stdout, "")
                self.assertTrue(result.stderr.startswith("Falha ao gerar o Dashboard."), result.stderr)
                self.assertIn(message, result.stderr)
                self.assertEqual(len(result.stderr.strip().splitlines()), 1)
                result.resolve.assert_not_called()
                self.assertEqual(list(sb["cache"].iterdir()), [])
                self.assertEqual(self.read_log(sb), [])
                self.assertFalse(sb["rogue_log"].exists())

    def test_matugen_failures_are_reported_without_partial_cache(self):
        scripts = [
            (f"#!{sys.executable}\nprint('not json')\n", "Resposta inválida do Matugen."),
            (f"#!{sys.executable}\nimport sys\nsys.stderr.write('erro')\nsys.exit(3)\n",
             "O Matugen não extraiu as cores"),
            (f"#!{sys.executable}\nimport json\nprint(json.dumps({{'colors': {{'primary': {{'dark': {{'color': '#112233'}}}}}}}}))\n",
             "Paleta incompleta."),
        ]
        for script, expected in scripts:
            with self.subTest(expected=expected):
                sb = self.make_sandbox()
                sb["matugen"].write_text(script, encoding="utf-8")
                sb["matugen"].chmod(0o755)
                result = self.run_cli(sb, [sb["image"], "tonal-spot", "auto", json.dumps(HOLD)])
                self.assertEqual(result.code, 1)
                self.assertEqual(result.stdout, "")
                self.assertTrue(result.stderr.startswith("Falha ao gerar o Dashboard."), result.stderr)
                self.assertIn(expected, result.stderr)
                self.assertEqual(list(sb["cache"].iterdir()), [])

    def test_injected_json_escapes_less_than_sign(self):
        sb = self.make_sandbox()
        settings = {"note": "</script><script>alert(1)</script>", "símbolo": "ação"}
        result = self.run_cli(
            sb,
            [sb["image"], "vibrant", "auto", json.dumps(HOLD), json.dumps(settings, ensure_ascii=False)],
        )
        self.assertEqual(result.code, 0, result.stderr)
        html = sb["destination"].read_text(encoding="utf-8")
        line = next(item for item in html.splitlines() if item.startswith("const nativeSeed="))
        self.assertNotIn("</script>", line)
        self.assertIn("\\u003c/script>", line)
        seed = self.seed_from_html(html)
        self.assertEqual(seed["jay"], settings)
        self.assertRegex(seed["id"], r"^[0-9a-f]{16}$")

    def test_isolated_mode_cli_starts_without_import_errors(self):
        script = LAB / "export_preview.py"
        completed = subprocess.run(
            [sys.executable, "-ISB", str(script), "", "tonal-spot", "auto", json.dumps(HOLD)],
            capture_output=True, text=True, timeout=20, env={"PATH": "/usr/bin:/bin", "HOME": "/tmp"},
            cwd=str(LAB.parent),
        )
        self.assertEqual(completed.returncode, 1)
        self.assertEqual(completed.stdout, "")
        self.assertTrue(completed.stderr.startswith("Falha ao gerar o Dashboard."), completed.stderr)
        self.assertIn("Confira a imagem e o estilo.", completed.stderr)

    def test_shell_uses_python_export_and_translation_is_registered(self):
        shell = (LAB / "shell.qml").read_text(encoding="utf-8")
        start = shell.index("Process {\n        id: exportPage")
        end = shell.index("\n    IpcHandler", start)
        block = shell[start:end]
        self.assertIn('Quickshell.shellPath("export_preview.py")', block)
        self.assertIn('Quickshell.env("ANANTA_PYTHON") || "python3"', block)
        self.assertIn('"-ISB"', block)
        self.assertIn('"Falha ao gerar a prévia. Confira o Matugen."', block)
        self.assertNotIn("exportar.mjs", block)
        self.assertNotIn('"node"', block)
        self.assertNotIn("Node.js", block)
        translations = (LAB / "Translations.js").read_text(encoding="utf-8")
        self.assertIn(
            '"Falha ao gerar a prévia. Confira o Matugen.": "Couldn’t generate the preview. Check Matugen.",',
            translations,
        )
        self.assertNotIn("Confira Node.js e Matugen", translations)


if __name__ == "__main__":
    unittest.main()
