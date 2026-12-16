#!/usr/bin/env python3
"""Testes sem GUI do contrato do smoke test ``validar_jay.py``.

Execute com:

    python3 -B -m unittest discover -s laboratorio/tests -p 'test_validar_jay.py' -v
"""

from __future__ import annotations

import base64
import json
import struct
import zlib
import sys
import tomllib
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
LAB = TESTS.parent
for caminho in (str(LAB), str(TESTS)):
    if caminho not in sys.path:
        sys.path.insert(0, caminho)

import validar_jay  # noqa: E402


def estado_base() -> dict:
    return {
        "ready": True,
        "screen": "VO-Lab",
        "error": "",
        "apps": 12,
        "slots": ["apps", "files", "terminal", "media", "wallpaper", "games", "editor", "dashboard"],
        "count": 8,
        "page": "",
        "expanded": False,
    }


class ContratoTest(unittest.TestCase):
    def test_tamanho(self):
        self.assertEqual(validar_jay.interpretar_tamanho("1920x1080"), (1920, 1080))
        self.assertEqual(validar_jay.interpretar_tamanho(" 800X600 "), (800, 600))
        for invalido in ("1920", "0x600", "1920x", "1920x1080x60", "abc"):
            with self.subTest(invalido=invalido), self.assertRaises(ValueError):
                validar_jay.interpretar_tamanho(invalido)

    def test_config_toml(self):
        texto = validar_jay.texto_config('/opt/qs"x\\y')
        dados = tomllib.loads(texto)
        self.assertIs(dados["show-bar"], False)
        self.assertIs(dados["xwayland"]["enabled"], False)
        self.assertEqual(
            dados["on-graphics-initialized"],
            {"type": "create-virtual-output", "name": "Lab"},
        )
        self.assertEqual(len(dados["clients"]), 1)
        self.assertEqual(dados["clients"][0]["match"]["exe"], '/opt/qs"x\\y')
        self.assertEqual(
            dados["clients"][0]["capabilities"],
            ["layer-shell", "workspace-manager", "foreign-toplevel-manager"],
        )

    def test_perfil_inicial(self):
        sem = validar_jay.perfil_inicial(None)
        self.assertEqual(sem, {"version": 1, "includeBackdrop": False,
                               "city": {"name": "Cidade", "lat": 0, "lon": 0}})
        with_papel = validar_jay.perfil_inicial(Path("/tmp/fundo.jpg"))
        self.assertEqual(with_papel["wallpaper"], "/tmp/fundo.jpg")
        self.assertIs(with_papel["includeBackdrop"], False)
        self.assertEqual(json.loads(json.dumps(with_papel)), with_papel)

    def test_linhas_qml_reais(self):
        texto = (
            "\x1b[31mfile:///x/shell.qml:10:5: TypeError: Cannot read property 'x' of undefined\x1b[0m\n"
            "quickshell.service.pipewire.loop: Failed to connect pipewire context\n"
            "QML Image: Cannot open: file:///tmp/asset-ausente.png\n"
            "qml: Invalid application icon list\n"
            "qml: audio sink indisponível\n"
            "file:///x/shell.qml:11:2: ReferenceError: foo is not defined\n"
        )
        linhas = validar_jay.linhas_qml_reais(texto)
        self.assertEqual(len(linhas), 3)
        self.assertIn("TypeError", linhas[0])
        self.assertIn("Invalid application icon list", linhas[1])
        self.assertIn("ReferenceError", linhas[2])
        self.assertNotIn("\x1b", linhas[0])

    def test_erros_qml_nao_sao_mascarados_por_nome_de_servico(self):
        for servico in ("Pipewire", "Bluetooth", "Mesa", "NetworkManager"):
            texto = f"@Foo.qml[5:7]: TypeError: {servico} is not defined"
            self.assertEqual(validar_jay.linhas_qml_reais(texto), [texto])

    def test_linhas_qml_deduplica(self):
        texto = "file:///x.qml:1: TypeError: x is not a function\n" * 3
        self.assertEqual(len(validar_jay.linhas_qml_reais(texto)), 1)

    def test_estado_base(self):
        validar_jay.conferir_estado_base(estado_base())
        quebrados = (
            ("ready", False),
            ("screen", "HDMI-1"),
            ("error", "falhou"),
            ("apps", -1),
            ("slots", ["apps"]),
            ("count", 5),
        )
        for campo, valor in quebrados:
            with self.subTest(campo=campo):
                estado = estado_base()
                estado[campo] = valor
                with self.assertRaises(validar_jay.Falha):
                    validar_jay.conferir_estado_base(estado)

    def test_paginas(self):
        menu = {**estado_base(), "page": "menu", "selected": -1}
        validar_jay.conferir_pagina("menu", menu)
        controles = {**estado_base(), "page": "controls"}
        validar_jay.conferir_pagina("controles", controles)
        calendario = {**estado_base(), "page": "calendar", "day": "2026-12-14"}
        validar_jay.conferir_pagina("calendario", calendario)
        notificacoes = {**estado_base(), "page": "notices", "notices": {"banner": False, "unread": 0, "count": 1}}
        validar_jay.conferir_pagina("notificacoes", notificacoes)
        bloqueio = {**estado_base(), "page": "lock-preview"}
        validar_jay.conferir_pagina("bloqueio", bloqueio)
        ajustes = {**estado_base(), "expanded": True, "dashboard": "colors"}
        validar_jay.conferir_pagina("ajustes", ajustes)

        with self.assertRaises(validar_jay.Falha):
            validar_jay.conferir_pagina("calendario", {**calendario, "day": ""})
        with self.assertRaises(validar_jay.Falha):
            validar_jay.conferir_pagina("ajustes", {**ajustes, "expanded": False})

    def test_estilos(self):
        for chave in validar_jay.ESTILOS:
            with self.subTest(estilo=chave):
                look = {
                    **validar_jay.COMUM_ESTILO,
                    **validar_jay.ESTILOS[chave],
                }
                validar_jay.conferir_estilo(
                    chave, {"id": f"system:{chave}", "look": look},
                )
        look = {**validar_jay.COMUM_ESTILO, **validar_jay.ESTILOS["plasma"]}
        look["barTheme"] = "material"
        with self.assertRaises(validar_jay.Falha):
            validar_jay.conferir_estilo("plasma", {"id": "system:plasma", "look": look})
        with self.assertRaises(validar_jay.Falha):
            validar_jay.conferir_estilo("plasma", {"id": "system:ubuntu", "look": look})

    def test_miniaturas_ligadas_ao_titulo_e_limitadas(self):
        def png(largura=1, altura=1, cor=(64, 36, 51)):
            def trecho(tag, dados):
                return (struct.pack(">I", len(dados)) + tag + dados +
                        struct.pack(">I", zlib.crc32(tag + dados)))
            cabecalho = struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0)
            pixels = (b"\x00" + bytes(cor) * largura) * altura
            dados = (b"\x89PNG\r\n\x1a\n" + trecho(b"IHDR", cabecalho) +
                     trecho(b"IDAT", zlib.compress(pixels)) + trecho(b"IEND", b""))
            return "data:image/png;base64," + base64.b64encode(dados).decode("ascii")

        validar_jay.conferir_miniatura(png(292,176), "Aurora")
        validar_jay.conferir_miniatura(png(cor=(18,58,70)), "Íris")
        validar_jay.conferir_miniatura(png(cor=(49,35,77)), "Órbita")
        for imagem, titulo in [(png(), "Órbita"), (png(), "Outra"), (png(293), "Aurora"),
                               (png(1,177), "Aurora"), ("", "Aurora")]:
            with self.subTest(titulo=titulo), self.assertRaises(validar_jay.Falha):
                validar_jay.conferir_miniatura(imagem, titulo)

    def test_log_detecta_lacos_mesmo_apos_trocas_de_preset(self):
        texto = 'WARN scene: QML QQuickRectangle at @Dashboard.qml[1:1]: Binding loop detected for property "height"'
        self.assertEqual(validar_jay.linhas_qml_reais(texto), [texto])

    def test_nome_captura(self):
        self.assertEqual(
            validar_jay.nome_captura("menu", "plasma", (1920, 1080)),
            "menu-plasma-1920x1080.png",
        )


if __name__ == "__main__":
    unittest.main()
