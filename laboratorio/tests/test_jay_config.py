#!/usr/bin/env python3
"""Testes do backend local de preferências do laboratório do Jay.

Execute de qualquer lugar com:

    python3 -m unittest discover -s laboratorio/tests -v

Se o ``tomlkit`` ainda não estiver em ``laboratorio/vendor``, use:

    uv run --with tomlkit python3 -m unittest discover -s laboratorio/tests -v

Os testes nunca tocam ``~/.config/jay``: cada caso cria um ``XDG_STATE_HOME``
temporário e um ``jay.json`` temporário.
"""

from __future__ import annotations

import fcntl
import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
SCRIPT = LAB / "jay_config.py"
CONNECTOR = "VO-Lab"


# ---------------------------------------------------------------------------
# Esquema de teste (mesmo contrato do laboratorio/jay.json, menor)
# ---------------------------------------------------------------------------

SCHEMA = {
    "groups": [
        {
            "id": "windows",
            "title": "Janelas",
            "icon": "web_asset",
            "fields": [
                {
                    "id": "theme_border_width",
                    "kind": "range",
                    "label": "Espessura da borda",
                    "default": 2,
                    "path": "theme.border-width",
                    "min": 0,
                    "max": 12,
                    "step": 1,
                },
                {
                    "id": "theme_title_height",
                    "kind": "range",
                    "label": "Altura das abas",
                    "default": 26,
                    "path": "theme.title-height",
                    "min": 14,
                    "max": 50,
                    "step": 1,
                },
                {
                    "id": "theme_show_window_icons",
                    "kind": "bool",
                    "label": "Ícones nos títulos",
                    "default": True,
                    "path": "theme.show-window-icons",
                },
                {
                    "id": "theme_bg_color",
                    "kind": "color",
                    "label": "Fundo",
                    "default": "#131318",
                    "path": "theme.bg-color",
                },
                {
                    "id": "window_management_key",
                    "kind": "choice",
                    "label": "Mover e redimensionar",
                    "default": "Super_L",
                    "path": "window-management-key",
                    "choices": [
                        {"value": "Super_L", "label": "Super"},
                        {"value": "Alt_L", "label": "Alt"},
                    ],
                },
            ],
        },
        {
            "id": "monitors",
            "title": "Monitores",
            "icon": "desktop_windows",
            "fields": [
                {
                    "id": "monitor_scale",
                    "kind": "choice",
                    "label": "Escala",
                    "default": 1,
                    "path": "monitor.scale",
                    "choices": [
                        {"value": 1, "label": "100%"},
                        {"value": 1.25, "label": "125%"},
                        {"value": 1.5, "label": "150%"},
                        {"value": 2, "label": "200%"},
                    ],
                },
                {
                    "id": "monitor_transform",
                    "kind": "choice",
                    "label": "Rotação",
                    "default": "none",
                    "path": "monitor.transform",
                    "choices": [
                        {"value": "none", "label": "0°"},
                        {"value": "rotate-90", "label": "90°"},
                    ],
                },
                {
                    "id": "monitor_vrr_mode",
                    "kind": "choice",
                    "label": "VRR",
                    "default": "never",
                    "path": "monitor.vrr.mode",
                    "choices": [
                        {"value": "never", "label": "Desligada"},
                        {"value": "always", "label": "Sempre"},
                    ],
                },
            ],
        },
        {
            "id": "input",
            "title": "Mouse",
            "icon": "mouse",
            "fields": [
                {
                    "id": "pointer_accel_speed",
                    "kind": "range",
                    "label": "Velocidade do ponteiro",
                    "default": 0,
                    "path": "pointer.accel-speed",
                    "min": -1,
                    "max": 1,
                    "step": 0.05,
                },
                {
                    "id": "pointer_natural_scrolling",
                    "kind": "bool",
                    "label": "Rolagem natural",
                    "default": False,
                    "path": "pointer.natural-scrolling",
                },
                {
                    "id": "pointer_left_handed",
                    "kind": "bool",
                    "label": "Inverter botões",
                    "default": False,
                    "path": "pointer.left-handed",
                },
            ],
        },
        {
            "id": "shortcuts",
            "title": "Atalhos",
            "icon": "keyboard",
            "fields": [
                {
                    "id": "toggle_fullscreen",
                    "kind": "key",
                    "label": "Tela cheia",
                    "default": "alt-u",
                    "action": "toggle-fullscreen",
                },
                {
                    "id": "toggle_floating",
                    "kind": "key",
                    "label": "Alternar flutuante",
                    "default": "alt-shift-f",
                    "action": "toggle-floating",
                },
                {
                    "id": "close",
                    "kind": "key",
                    "label": "Fechar janela",
                    "default": "alt-shift-c",
                    "action": "close",
                },
            ],
        },
        {
            "id": "typing",
            "title": "Digitação",
            "icon": "keyboard",
            "fields": [
                {
                    "id": "repeat_rate_rate",
                    "kind": "range",
                    "label": "Repetições por segundo",
                    "default": 25,
                    "path": "repeat-rate.rate",
                    "min": 1,
                    "max": 75,
                    "step": 1,
                },
                {
                    "id": "repeat_rate_delay",
                    "kind": "range",
                    "label": "Espera antes de repetir",
                    "default": 250,
                    "path": "repeat-rate.delay",
                    "min": 100,
                    "max": 1000,
                    "step": 25,
                },
            ],
        },
        {
            "id": "system",
            "title": "Sistema",
            "icon": "tune",
            "fields": [
                {
                    "id": "idle_minutes",
                    "kind": "range",
                    "label": "Desligar a tela após",
                    "default": 10,
                    "path": "idle.minutes",
                    "min": 0,
                    "max": 120,
                    "step": 5,
                },
                {
                    "id": "idle_grace_seconds",
                    "kind": "range",
                    "label": "Aviso antes de apagar",
                    "default": 5,
                    "path": "idle.grace-period.seconds",
                    "min": 0,
                    "max": 60,
                    "step": 1,
                },
                {
                    "id": "xwayland_enabled",
                    "kind": "bool",
                    "label": "Ativar XWayland",
                    "default": True,
                    "path": "xwayland.enabled",
                },
            ],
        },
    ]
}


def _defaults() -> dict:
    return {
        field["id"]: field["default"]
        for group in SCHEMA["groups"]
        for field in group["fields"]
    }


def _tomlkit_available() -> bool:
    env = os.environ.copy()
    vendor = LAB / "vendor"
    if vendor.is_dir():
        existing = env.get("PYTHONPATH")
        env["PYTHONPATH"] = str(vendor) + (os.pathsep + existing if existing else "")
    try:
        probe = subprocess.run(
            [sys.executable, "-c", "import tomlkit"],
            capture_output=True,
            env=env,
            timeout=30,
        )
    except OSError:
        return False
    return probe.returncode == 0


TOMLKIT = _tomlkit_available()


@unittest.skipUnless(
    TOMLKIT,
    "tomlkit indisponível; use 'uv run --with tomlkit python3 -m unittest ...'",
)
class JayConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

        root = Path(self._tmp.name)
        self.state = root / "state"
        self.home = root / "home"
        self.home.mkdir()
        self.schema_path = root / "jay.json"
        self.schema_path.write_text(json.dumps(SCHEMA), encoding="utf-8")

        self.config = self.state / "jay-preview" / "config.toml"
        self.backup = self.config.with_name("config.toml.bak")

        self.env = os.environ.copy()
        self.env.pop("JAY_CONFIG_DEBUG", None)
        self.env.update(
            {
                "XDG_STATE_HOME": str(self.state),
                "HOME": str(self.home),
                "JAY_CONFIG_SCHEMA": str(self.schema_path),
            }
        )

    # -- utilitários --------------------------------------------------------

    def invoke(self, request):
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), json.dumps(request)],
            capture_output=True,
            text=True,
            env=self.env,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = proc.stdout.splitlines()
        self.assertEqual(len(lines), 1, "stdout deve ter exatamente uma linha")
        self.assertEqual(proc.stdout.count("\n"), 1)
        return json.loads(lines[0])

    def invoke_raw(self, argument: str):
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), argument],
            capture_output=True,
            text=True,
            env=self.env,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = proc.stdout.splitlines()
        self.assertEqual(len(lines), 1)
        return json.loads(lines[0]), proc

    def read(self, connector: str = CONNECTOR):
        result = self.invoke({"op": "read", "connector": connector})
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["error"], "")
        self.assertEqual(result["connector"], connector)
        return result

    def values(self, base=None, **changes):
        values = dict(base or self.read()["values"])
        values.update(changes)
        return values

    def save(self, revision: str, values: dict, connector: str = CONNECTOR):
        return self.invoke(
            {
                "op": "save",
                "connector": connector,
                "revision": revision,
                "values": values,
            }
        )

    def save_ok(self, revision: str, values: dict, connector: str = CONNECTOR):
        result = self.save(revision, values, connector)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["error"], "")
        return result

    def save_error(self, revision: str, values: dict, connector: str = CONNECTOR):
        result = self.save(revision, values, connector)
        self.assertFalse(result["ok"], result)
        self.assertEqual(set(result), {"ok", "error"})
        self.assertIsInstance(result["error"], str)
        self.assertTrue(result["error"])
        return result

    def undo(self, revision: str, connector: str = CONNECTOR):
        return self.invoke(
            {"op": "undo", "connector": connector, "revision": revision}
        )

    def toml(self, path=None) -> dict:
        return tomllib.loads((path or self.config).read_text(encoding="utf-8"))

    def text(self) -> str:
        return self.config.read_text(encoding="utf-8")

    def seed(self, content: str) -> None:
        self.config.parent.mkdir(parents=True, exist_ok=True)
        self.config.write_text(content, encoding="utf-8")

    # -- leitura ------------------------------------------------------------

    def test_read_missing_returns_defaults_without_creating_anything(self):
        result = self.read()

        self.assertEqual(result["revision"], "new")
        self.assertFalse(result["exists"])
        self.assertFalse(result["backup"])
        self.assertEqual(result["values"], _defaults())
        self.assertFalse(self.config.exists())
        self.assertFalse(self.config.parent.exists())

    def test_read_returns_sanitized_state_for_existing_file(self):
        self.seed(
            """
[theme]
border-width = "isto não é número"
"""

        )
        result = self.read()
        self.assertTrue(result["exists"])
        self.assertFalse(result["backup"])
        self.assertEqual(result["values"]["theme_border_width"], 2)
        self.assertEqual(result["revision"], result["revision"].strip())
        self.assertNotEqual(result["revision"], "new")

    # -- gravação e releitura ----------------------------------------------

    def test_save_creates_file_with_all_fields_and_read_round_trips(self):
        desired = self.values(
            theme_border_width=5,
            theme_show_window_icons=False,
            theme_bg_color="#AAbbCC",
            window_management_key="Alt_L",
            monitor_scale=1.25,
            monitor_transform="rotate-90",
            monitor_vrr_mode="always",
            pointer_accel_speed=-0.2,
            pointer_natural_scrolling=True,
            repeat_rate_rate=30,
            repeat_rate_delay=300,
            idle_minutes=20,
            idle_grace_seconds=15,
            toggle_fullscreen="logo-f",
            toggle_floating="ctrl-F1",
            close="",
        )

        saved = self.save_ok("new", desired)

        self.assertTrue(saved["exists"])
        self.assertFalse(saved["backup"])
        self.assertNotEqual(saved["revision"], "new")
        self.assertEqual(saved["connector"], CONNECTOR)
        self.assertEqual(saved["values"], desired)
        self.assertTrue(self.config.is_file())
        self.assertFalse(self.backup.exists())

        data = self.toml()
        self.assertEqual(data["theme"]["border-width"], 5)
        self.assertIs(data["theme"]["show-window-icons"], False)
        self.assertEqual(data["theme"]["bg-color"], "#AAbbCC")
        self.assertEqual(data["window-management-key"], "Alt_L")

        outputs = data["outputs"]
        self.assertEqual(len(outputs), 1)
        self.assertEqual(outputs[0]["match"]["connector"], CONNECTOR)
        self.assertEqual(outputs[0]["scale"], 1.25)
        self.assertEqual(outputs[0]["transform"], "rotate-90")
        self.assertEqual(outputs[0]["vrr"]["mode"], "always")

        inputs = data["inputs"]
        self.assertEqual(len(inputs), 1)
        self.assertEqual(inputs[0]["match"], {"is-pointer": True})
        self.assertEqual(inputs[0]["accel-speed"], -0.2)
        self.assertIs(inputs[0]["natural-scrolling"], True)

        self.assertEqual(data["repeat-rate"], {"rate": 30, "delay": 300})
        self.assertEqual(data["idle"]["minutes"], 20)
        self.assertEqual(data["idle"]["grace-period"]["seconds"], 15)
        self.assertIs(data["xwayland"]["enabled"], True)

        shortcuts = data["shortcuts"]
        self.assertEqual(shortcuts["logo-f"], "toggle-fullscreen")
        self.assertEqual(shortcuts["ctrl-F1"], "toggle-floating")
        self.assertNotIn("close", shortcuts.values())

        again = self.read()
        self.assertEqual(again["revision"], saved["revision"])
        self.assertEqual(again["values"], desired)
        self.assertTrue(again["exists"])
        self.assertFalse(again["backup"])

    def test_active_profile_transaction_blocks_save_and_undo_before_writing(self):
        self.seed("[theme]\nborder-width = 4\n")
        initial = self.read()
        saved = self.save_ok(initial["revision"], {**initial["values"], "theme_border_width": 6})
        before = self.config.read_bytes(), self.backup.read_bytes()
        with (self.config.parent / "profile.lock").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            failure = self.save_error(saved["revision"], initial["values"])
            self.assertIn("em andamento", failure["error"])
            self.assertIn("em andamento", self.undo(saved["revision"])["error"])
            self.assertEqual(before, (self.config.read_bytes(), self.backup.read_bytes()))
        self.assertTrue(self.undo(saved["revision"])["ok"])

    def test_noop_save_does_not_rewrite_the_file(self):
        self.seed("# comentário\n[theme]\nborder-width = 4\n")
        first = self.read()
        before = self.config.read_bytes()

        result = self.save_ok(first["revision"], first["values"])

        self.assertEqual(result["revision"], first["revision"])
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual(result["values"], first["values"])

    def test_repeat_rate_group_is_always_complete(self):
        self.seed("[repeat-rate]\nrate = 25\n")

        first = self.read()
        self.assertEqual(first["values"]["repeat_rate_delay"], 250)

        saved = self.save_ok(
            first["revision"], self.values(first["values"], repeat_rate_rate=30)
        )
        self.assertEqual(self.toml()["repeat-rate"], {"rate": 30, "delay": 250})
        self.assertEqual(saved["values"]["repeat_rate_rate"], 30)
        self.assertEqual(saved["values"]["repeat_rate_delay"], 250)

    # -- preservação --------------------------------------------------------

    def test_existing_file_preserves_comments_unknown_keys_and_only_changes_dirty_ones(
        self,
    ):
        original = """# keep me
[theme]
border-width = 3 # border note
font = "Custom"
custom-key = 1

[shortcuts]
alt-x = "quit"
alt-u = "toggle-fullscreen"
alt-shift-f = "toggle-floating"
alt-shift-c = "close"
alt-z = [ "quit" ]

[[outputs]]
match.connector = "VO-Lab"
scale = 1.5
custom = "keep"

[[outputs]]
match.connector = "OTHER"
scale = 2.0

[[inputs]]
match.is-pointer = true
accel-speed = 0.5
custom = "keep"

[[inputs]]
match = { name = "mouse", "is-pointer" = true }
accel-speed = 0.1

[env]
FOO = "bar"
"""
        self.seed(original)

        first = self.read()
        self.assertEqual(first["values"]["theme_border_width"], 3)
        self.assertEqual(first["values"]["monitor_scale"], 1.5)
        self.assertEqual(first["values"]["pointer_accel_speed"], 0.5)
        self.assertEqual(first["values"]["toggle_fullscreen"], "alt-u")
        self.assertEqual(first["values"]["close"], "alt-shift-c")
        # Ausente no arquivo: usa o default do esquema, mas não é materializado.
        self.assertEqual(first["values"]["theme_bg_color"], "#131318")

        saved = self.save_ok(
            first["revision"], self.values(first["values"], theme_border_width=5)
        )
        self.assertEqual(saved["values"]["theme_border_width"], 5)
        # O arquivo já existia: a primeira gravação guarda a versão anterior.
        self.assertTrue(saved["backup"])
        self.assertEqual(self.backup.read_bytes(), original.encode())

        raw = self.text()
        for fragment in ("# keep me", "# border note", "[env]", "alt-z =", 'FOO = "bar"'):
            self.assertIn(fragment, raw)

        data = self.toml()
        self.assertEqual(data["theme"]["border-width"], 5)
        self.assertEqual(data["theme"]["font"], "Custom")
        self.assertEqual(data["theme"]["custom-key"], 1)
        self.assertNotIn("show-window-icons", data["theme"])
        self.assertNotIn("title-height", data["theme"])
        self.assertNotIn("bg-color", data["theme"])
        self.assertEqual(data["env"], {"FOO": "bar"})
        self.assertEqual(data["shortcuts"]["alt-x"], "quit")
        self.assertEqual(data["shortcuts"]["alt-z"], ["quit"])
        self.assertEqual(data["shortcuts"]["alt-u"], "toggle-fullscreen")
        self.assertEqual(data["shortcuts"]["alt-shift-c"], "close")
        self.assertEqual(len(data["outputs"]), 2)
        self.assertEqual(data["outputs"][0]["scale"], 1.5)
        self.assertEqual(data["outputs"][0]["custom"], "keep")
        self.assertEqual(data["outputs"][1]["scale"], 2.0)
        self.assertEqual(len(data["inputs"]), 2)
        self.assertEqual(data["inputs"][0]["accel-speed"], 0.5)
        self.assertEqual(data["inputs"][0]["custom"], "keep")
        self.assertEqual(data["inputs"][1]["accel-speed"], 0.1)

        # A segunda gravação guarda a versão anterior fielmente.
        before_second = self.config.read_bytes()
        second = self.save_ok(
            saved["revision"], self.values(saved["values"], theme_border_width=6)
        )
        self.assertTrue(second["backup"])
        self.assertEqual(self.backup.read_bytes(), before_second)

    def test_inline_tables_are_preserved_and_extended(self):
        self.seed(
            'theme = { border-width = 2, font = "Custom" }\n'
            "idle = { minutes = 10 }\n"
            'shortcuts = { alt-u = "toggle-fullscreen", alt-x = "quit" }\n'
        )

        first = self.read()
        self.assertEqual(first["values"]["theme_border_width"], 2)
        self.assertEqual(first["values"]["idle_minutes"], 10)
        self.assertEqual(first["values"]["toggle_fullscreen"], "alt-u")

        saved = self.save_ok(
            first["revision"],
            self.values(
                first["values"],
                theme_border_width=4,
                idle_grace_seconds=15,
                toggle_fullscreen="logo-f",
            ),
        )
        self.assertEqual(saved["values"]["idle_grace_seconds"], 15)

        data = self.toml()
        self.assertEqual(data["theme"], {"border-width": 4, "font": "Custom"})
        self.assertEqual(
            data["idle"], {"minutes": 10, "grace-period": {"seconds": 15}}
        )
        self.assertEqual(
            data["shortcuts"],
            {"alt-x": "quit", "logo-f": "toggle-fullscreen"},
        )

    # -- atalhos ------------------------------------------------------------

    def test_shortcuts_swap_disable_preserve_unknown_and_reject_conflicts(self):
        self.seed(
            """[shortcuts]
alt-x = "quit"
alt-u = "toggle-fullscreen"
alt-shift-f = "toggle-floating"
alt-shift-c = "close"
alt-z = [ "quit" ]
"""
        )
        first = self.read()

        swapped = self.save_ok(
            first["revision"],
            self.values(
                first["values"],
                toggle_fullscreen="alt-shift-f",
                toggle_floating="alt-u",
            ),
        )
        shortcuts = self.toml()["shortcuts"]
        self.assertEqual(shortcuts["alt-u"], "toggle-floating")
        self.assertEqual(shortcuts["alt-shift-f"], "toggle-fullscreen")
        self.assertEqual(shortcuts["alt-x"], "quit")
        self.assertEqual(shortcuts["alt-shift-c"], "close")
        self.assertEqual(shortcuts["alt-z"], ["quit"])

        disabled = self.save_ok(
            swapped["revision"], self.values(swapped["values"], close="")
        )
        self.assertEqual(disabled["values"]["close"], "")
        shortcuts = self.toml()["shortcuts"]
        self.assertNotIn("alt-shift-c", shortcuts)
        self.assertEqual(shortcuts["alt-x"], "quit")
        self.assertEqual(shortcuts["alt-z"], ["quit"])

        before = self.config.read_bytes()

        # Conflito com um atalho desconhecido do esquema.
        conflict = self.save_error(
            disabled["revision"],
            self.values(disabled["values"], toggle_fullscreen="alt-x"),
        )
        self.assertIn("conflito", conflict["error"])
        self.assertIn("alt-x", conflict["error"])
        self.assertEqual(self.config.read_bytes(), before)

        # Conflito com outro comando gerenciado, sem permuta.
        conflict = self.save_error(
            disabled["revision"],
            self.values(disabled["values"], toggle_fullscreen="alt-u"),
        )
        self.assertIn("conflito", conflict["error"])
        self.assertEqual(self.config.read_bytes(), before)

        for bad in ("hyper-q", "alt--q", "alt-", "alt shift q", 123):
            result = self.save_error(
                disabled["revision"],
                self.values(disabled["values"], toggle_floating=bad),
            )
            self.assertIn("atalho", result["error"])
            self.assertEqual(self.config.read_bytes(), before)

        # Um campo/ação inventado pela interface não é executado nem gravado.
        injected = self.values(
            disabled["values"], acao_do_usuario="exec rm -rf /", path="theme.border-width"
        )
        injected["values"] = {"nao": "existe"}
        injected["action"] = "quit"
        saved = self.save_ok(disabled["revision"], injected)
        self.assertNotIn("acao_do_usuario", self.text())
        self.assertNotIn("exec rm", self.text())
        self.assertNotIn("nao", self.toml())
        self.assertEqual(saved["values"]["toggle_fullscreen"], "alt-shift-f")

    # -- revisão e undo -----------------------------------------------------

    def test_revision_conflicts_and_undo_restore_the_previous_bytes(self):
        original = "# inicial\n[theme]\nborder-width = 3\nfont = \"Custom\"\n"
        self.seed(original)

        first = self.read()
        self.assertEqual(first["revision"], self.read()["revision"])

        saved = self.save_ok(
            first["revision"], self.values(first["values"], theme_border_width=5)
        )
        self.assertTrue(saved["backup"])
        self.assertEqual(self.backup.read_bytes(), original.encode())
        current = self.config.read_bytes()

        # Revisão antiga não grava nada.
        stale = self.save_error(first["revision"], saved["values"])
        self.assertIn("revis", stale["error"].lower())
        self.assertEqual(self.config.read_bytes(), current)

        # Revisão "new" também conflita quando o arquivo já existe.
        stale = self.save_error("new", saved["values"])
        self.assertIn("revis", stale["error"].lower())
        self.assertEqual(self.config.read_bytes(), current)

        # Undo com revisão antiga é recusado.
        refused = self.undo(first["revision"])
        self.assertFalse(refused["ok"])
        self.assertEqual(set(refused), {"ok", "error"})
        self.assertIn("revis", refused["error"].lower())
        self.assertEqual(self.config.read_bytes(), current)

        undone = self.undo(saved["revision"])
        self.assertTrue(undone["ok"], undone)
        self.assertEqual(undone["revision"], first["revision"])
        self.assertFalse(undone["backup"])
        self.assertTrue(undone["exists"])
        self.assertEqual(self.config.read_bytes(), original.encode())
        self.assertFalse(self.backup.exists())
        self.assertEqual(undone["values"], first["values"])

        again = self.undo(undone["revision"])
        self.assertFalse(again["ok"])
        self.assertEqual(set(again), {"ok", "error"})
        self.assertIn("desfazer", again["error"])

    def test_undo_without_backup_is_rejected(self):
        result = self.undo("new")
        self.assertFalse(result["ok"])
        self.assertEqual(set(result), {"ok", "error"})
        self.assertIn("desfazer", result["error"])

    # -- validação ----------------------------------------------------------

    def test_validation_rejects_bad_values_without_creating_or_touching(self):
        base = self.read()

        cases = [
            ("theme_show_window_icons", 1),
            ("theme_show_window_icons", "sim"),
            ("theme_border_width", 13),
            ("theme_border_width", -1),
            ("theme_border_width", 2.5),
            ("theme_border_width", "4"),
            ("theme_bg_color", "red"),
            ("theme_bg_color", "#abc"),
            ("theme_bg_color", 123),
            ("window_management_key", "Hyper_L"),
            ("monitor_scale", 3),
            ("monitor_transform", "girado"),
            ("pointer_accel_speed", 1.2),
            ("pointer_accel_speed", 0.03),
            ("pointer_accel_speed", float("nan")),
            ("theme_border_width", float("inf")),
            ("idle_grace_seconds", 3.5),
            ("toggle_fullscreen", 42),
        ]

        for field_id, bad in cases:
            with self.subTest(field=field_id, value=bad):
                result = self.save_error(
                    base["revision"], self.values(base["values"], **{field_id: bad})
                )
                self.assertNotIn("Traceback", result["error"])
                self.assertFalse(self.config.exists())

        # Depois de todos os erros um save válido ainda funciona.
        saved = self.save_ok(base["revision"], base["values"])
        self.assertTrue(saved["ok"])
        self.assertTrue(self.config.exists())

    def test_invalid_save_on_existing_file_keeps_it_untouched(self):
        self.seed("# preserve\n[theme]\nborder-width = 3\n")
        first = self.read()
        before = self.config.read_bytes()

        self.save_error(
            first["revision"],
            self.values(first["values"], theme_border_width=99),
        )
        self.assertEqual(self.config.read_bytes(), before)

    # -- cenas especiais ----------------------------------------------------

    def test_monitor_fields_use_last_matching_output_and_create_when_missing(self):
        self.seed(
            """[[outputs]]
match.connector = "VO-Lab"
scale = 1.0

[[outputs]]
match.connector = "OTHER"
scale = 2.0

[[outputs]]
match.connector = "VO-Lab"
scale = 1.5
"""
        )

        first = self.read()
        self.assertEqual(first["values"]["monitor_scale"], 1.5)

        saved = self.save_ok(
            first["revision"],
            self.values(
                first["values"],
                monitor_scale=2,
                monitor_transform="rotate-90",
                monitor_vrr_mode="always",
            ),
        )
        self.assertEqual(saved["values"]["monitor_scale"], 2)

        outputs = self.toml()["outputs"]
        self.assertEqual(len(outputs), 3)
        self.assertEqual(outputs[0]["scale"], 1.0)
        self.assertNotIn("transform", outputs[0])
        self.assertEqual(outputs[1]["scale"], 2.0)
        self.assertEqual(outputs[2]["scale"], 2)
        self.assertEqual(outputs[2]["transform"], "rotate-90")
        self.assertEqual(outputs[2]["vrr"]["mode"], "always")

        other = self.read("OTHER")
        self.assertEqual(other["values"]["monitor_scale"], 2.0)
        changed = self.save_ok(
            other["revision"],
            self.values(other["values"], monitor_scale=1.25),
            connector="OTHER",
        )
        self.assertEqual(changed["values"]["monitor_scale"], 1.25)
        outputs = self.toml()["outputs"]
        self.assertEqual(outputs[2]["scale"], 2)
        self.assertEqual(outputs[1]["scale"], 1.25)

        # Conector ainda ausente: lê o default e cria um novo output.
        novel = self.read("NEW-1")
        self.assertEqual(novel["values"]["monitor_scale"], 1)
        created = self.save_ok(
            novel["revision"],
            self.values(novel["values"], monitor_scale=1.25),
            connector="NEW-1",
        )
        self.assertEqual(created["values"]["monitor_scale"], 1.25)
        outputs = self.toml()["outputs"]
        self.assertEqual(len(outputs), 4)
        self.assertEqual(outputs[3]["match"]["connector"], "NEW-1")
        self.assertEqual(outputs[3]["scale"], 1.25)

    def test_pointer_fields_use_last_unconditional_pointer_input(self):
        self.seed(
            """[[inputs]]
match.is-pointer = true
accel-speed = 0.2

[[inputs]]
match = { name = "mouse", "is-pointer" = true }
accel-speed = 0.1

[[inputs]]
match.is-pointer = true
accel-speed = 0.3
left-handed = false
"""
        )

        first = self.read()
        self.assertEqual(first["values"]["pointer_accel_speed"], 0.3)

        saved = self.save_ok(
            first["revision"],
            self.values(
                first["values"],
                pointer_accel_speed=0.45,
                pointer_natural_scrolling=True,
            ),
        )
        self.assertEqual(saved["values"]["pointer_accel_speed"], 0.45)

        inputs = self.toml()["inputs"]
        self.assertEqual(len(inputs), 3)
        self.assertEqual(inputs[0]["accel-speed"], 0.2)
        self.assertEqual(inputs[1]["accel-speed"], 0.1)
        self.assertEqual(inputs[2]["accel-speed"], 0.45)
        self.assertIs(inputs[2]["natural-scrolling"], True)

    def test_pointer_creates_new_input_when_existing_matches_are_conditional(self):
        self.seed(
            """[[inputs]]
match = { name = "mouse", "is-pointer" = true }
accel-speed = 0.1
"""
        )
        first = self.read()
        self.assertEqual(first["values"]["pointer_accel_speed"], 0)

        self.save_ok(
            first["revision"],
            self.values(first["values"], pointer_accel_speed=-0.3),
        )

        inputs = self.toml()["inputs"]
        self.assertEqual(len(inputs), 2)
        self.assertEqual(inputs[0]["accel-speed"], 0.1)
        self.assertEqual(inputs[1]["match"], {"is-pointer": True})
        self.assertEqual(inputs[1]["accel-speed"], -0.3)

    # -- ambiente e erros de protocolo -------------------------------------

    def test_home_fallback_when_xdg_state_home_is_absent(self):
        env = dict(self.env)
        env.pop("XDG_STATE_HOME", None)
        env["HOME"] = str(self.home)

        request = {"op": "read", "connector": CONNECTOR}
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), json.dumps(request)],
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        first = json.loads(proc.stdout)
        self.assertTrue(first["ok"], first)
        self.assertEqual(first["revision"], "new")

        values = dict(first["values"])
        values["theme_border_width"] = 4
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                json.dumps(
                    {
                        "op": "save",
                        "connector": CONNECTOR,
                        "revision": "new",
                        "values": values,
                    }
                ),
            ],
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        saved = json.loads(proc.stdout)
        self.assertTrue(saved["ok"], saved)

        expected = self.home / ".local" / "state" / "jay-preview" / "config.toml"
        self.assertTrue(expected.is_file())
        self.assertFalse((self.home / ".config" / "jay").exists())

    def test_protocol_errors_are_single_line_with_ok_and_error_only(self):
        cases = [
            "{isto não é json",
            json.dumps({"op": "read"}),
            json.dumps({"op": "read", "connector": ""}),
            json.dumps({"op": "voar", "connector": CONNECTOR}),
            json.dumps({"op": "save", "connector": CONNECTOR}),
            json.dumps(
                {
                    "op": "save",
                    "connector": CONNECTOR,
                    "revision": "new",
                }
            ),
            json.dumps(
                {
                    "op": "save",
                    "connector": CONNECTOR,
                    "revision": "new",
                    "values": [],
                }
            ),
            json.dumps({"op": "undo", "connector": CONNECTOR}),
            "[]",
        ]

        for argument in cases:
            with self.subTest(argument=argument):
                result, proc = self.invoke_raw(argument)
                self.assertEqual(proc.stdout.count("\n"), 1)
                self.assertFalse(result["ok"])
                self.assertEqual(set(result), {"ok", "error"})
                self.assertIsInstance(result["error"], str)
                self.assertTrue(result["error"])
                self.assertNotIn("Traceback", result["error"])

    def test_missing_or_invalid_schema_is_reported_in_portuguese(self):
        self.env["JAY_CONFIG_SCHEMA"] = str(self.schema_path.with_name("nao-existe.json"))
        result = self.invoke({"op": "read", "connector": CONNECTOR})
        self.assertFalse(result["ok"])
        self.assertEqual(set(result), {"ok", "error"})
        self.assertIn("esquema", result["error"])

        broken = self.schema_path.with_name("quebrado.json")
        broken.write_text("{", encoding="utf-8")
        self.env["JAY_CONFIG_SCHEMA"] = str(broken)
        result = self.invoke({"op": "read", "connector": CONNECTOR})
        self.assertFalse(result["ok"])
        self.assertIn("esquema", result["error"])

        without_fields = self.schema_path.with_name("sem-campos.json")
        without_fields.write_text(json.dumps({"groups": [{"id": "x"}]}), encoding="utf-8")
        self.env["JAY_CONFIG_SCHEMA"] = str(without_fields)
        result = self.invoke({"op": "read", "connector": CONNECTOR})
        self.assertFalse(result["ok"])
        self.assertIn("esquema", result["error"])


if __name__ == "__main__":
    unittest.main()
