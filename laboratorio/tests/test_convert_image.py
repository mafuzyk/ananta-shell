#!/usr/bin/env python3
"""Testes do conversor de imagens local, com ffmpeg real e pastas temporárias."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

LAB = Path(__file__).resolve().parents[1]
SCRIPT = LAB / "convert_image.py"
sys.path.insert(0, str(LAB))

import convert_image as conv  # noqa: E402

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")


def tem_encoder(nome: str) -> bool:
    if not FFMPEG:
        return False
    saida = subprocess.run(
        [FFMPEG, "-hide_banner", "-encoders"],
        capture_output=True, text=True, timeout=60,
    )
    return nome in saida.stdout


def jpeg_com_orientacao(origem: Path, destino: Path, orientacao: int = 6) -> None:
    """Insere um APP1/EXIF mínimo com a tag Orientation no JPEG."""
    bruto = origem.read_bytes()
    tiff = (
        b"II*\x00"
        + struct.pack("<I", 8)
        + struct.pack("<H", 1)
        + struct.pack("<HHI", 0x0112, 3, 1)
        + struct.pack("<H", orientacao)
        + b"\x00\x00"
        + struct.pack("<I", 0)
    )
    payload = b"Exif\x00\x00" + tiff
    app1 = b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload
    destino.write_bytes(bruto[:2] + app1 + bruto[2:])


@unittest.skipUnless(FFMPEG and FFPROBE, "ffmpeg e ffprobe são necessários")
class ConversorTestes(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="convert-image-")
        self.root = Path(self.tmp.name)
        self.entrada = self.root / "entrada"
        self.entrada.mkdir()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    # --- utilidades -------------------------------------------------
    def ffmpeg(self, *argumentos) -> None:
        comando = [FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "error"]
        comando.extend(str(a) for a in argumentos)
        saida = subprocess.run(
            comando, capture_output=True, text=True,
            env={**os.environ, "LC_ALL": "C"}, timeout=180,
        )
        if saida.returncode != 0:
            self.fail(f"ffmpeg de apoio falhou: {saida.stderr}")

    def criar_png(self, nome: str = "foto.png", largura: int = 160,
                  altura: int = 100) -> Path:
        destino = self.entrada / nome
        destino.parent.mkdir(parents=True, exist_ok=True)
        self.ffmpeg(
            "-f", "lavfi", "-i", f"testsrc2=size={largura}x{altura}:rate=1",
            "-frames:v", "1", "-y", destino,
        )
        return destino

    def criar_entrada(self, nome: str, *opcoes) -> Path:
        destino = self.entrada / nome
        self.ffmpeg(
            "-f", "lavfi", "-i", "testsrc2=size=160x100:rate=1",
            "-frames:v", "1", *opcoes, "-y", destino,
        )
        return destino

    def executar_cli(self, *argumentos, env=None):
        return subprocess.run(
            [sys.executable, "-B", str(SCRIPT), *[str(a) for a in argumentos]],
            cwd=self.root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=240,
            env=env if env is not None else os.environ.copy(),
        )

    def ler_json(self, processo):
        self.assertNotIn("Traceback", processo.stderr)
        linhas = processo.stdout.strip().splitlines()
        self.assertEqual(len(linhas), 1, f"stdout inesperado: {processo.stdout!r}")
        return json.loads(linhas[0])

    def probe(self, caminho: Path) -> dict:
        saida = subprocess.run(
            [
                FFPROBE, "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=codec_name,width,height,pix_fmt",
                "-of", "json", str(caminho),
            ],
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(saida.returncode, 0, saida.stderr)
        return json.loads(saida.stdout)["streams"][0]

    def contar_frames(self, caminho: Path) -> int:
        saida = subprocess.run(
            [
                FFPROBE, "-v", "error", "-select_streams", "v:0",
                "-count_frames", "-show_entries", "stream=nb_read_frames",
                "-of", "json", str(caminho),
            ],
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(saida.returncode, 0, saida.stderr)
        return int(json.loads(saida.stdout)["streams"][0]["nb_read_frames"])

    def tipo(self, caminho: Path):
        return conv.tipo_do_cabecalho(caminho.read_bytes()[:64])

    # --- sucesso ----------------------------------------------------
    def test_webp_sucesso_preserva_original_e_pasta_vizinha(self) -> None:
        origem = self.criar_png("sub/foto.png")
        antes = origem.read_bytes()
        mtime = origem.stat().st_mtime_ns

        processo = self.executar_cli("webp", origem)
        dados = self.ler_json(processo)

        self.assertEqual(processo.returncode, 0)
        self.assertTrue(dados["ok"])
        self.assertEqual(dados["error"], "")
        self.assertEqual(len(dados["files"]), 1)
        destino = Path(dados["files"][0])
        self.assertTrue(destino.is_absolute())
        self.assertEqual(destino.parent, origem.parent / "Convertidas")
        self.assertEqual(destino.name, "foto.webp")
        self.assertEqual(self.tipo(destino), "WEBP")
        self.assertEqual(origem.read_bytes(), antes)
        self.assertEqual(origem.stat().st_mtime_ns, mtime)

    def test_formatos_de_saida(self) -> None:
        origem = self.criar_png()
        casos = [
            ("webp", "WEBP", "webp"),
            ("png", "PNG", "png"),
            ("jpg", "JPEG", "mjpeg"),
        ]
        if tem_encoder("libaom-av1"):
            casos.append(("avif", "AVIF", "av1"))

        for formato, rotulo, codec in casos:
            with self.subTest(formato=formato):
                processo = self.executar_cli(formato, origem)
                dados = self.ler_json(processo)
                self.assertTrue(dados["ok"], dados)
                destino = Path(dados["files"][0])
                self.assertEqual(destino.suffix, f".{formato}")
                self.assertEqual(self.tipo(destino), rotulo)
                fluxo = self.probe(destino)
                self.assertEqual(fluxo["codec_name"], codec)
                self.assertEqual((fluxo["width"], fluxo["height"]), (160, 100))

    def test_aceita_todas_as_entradas_raster(self) -> None:
        fontes = [
            self.criar_png("a.png"),
            self.criar_entrada("b.jpg", "-c:v", "mjpeg", "-q:v", "3"),
            self.criar_entrada("c.jpeg", "-c:v", "mjpeg", "-q:v", "3"),
            self.criar_entrada("d.webp", "-c:v", "libwebp"),
            self.criar_entrada("e.bmp", "-c:v", "bmp"),
        ]
        if tem_encoder("libaom-av1"):
            fontes.append(
                self.criar_entrada(
                    "f.avif", "-c:v", "libaom-av1", "-crf", "30",
                    "-still-picture", "1", "-pix_fmt", "yuv444p",
                )
            )

        processo = self.executar_cli("png", *fontes)
        dados = self.ler_json(processo)

        self.assertTrue(dados["ok"], dados)
        self.assertEqual(len(dados["files"]), len(fontes))
        self.assertEqual(len({Path(p).name for p in dados["files"]}), len(fontes))
        for caminho in dados["files"]:
            self.assertEqual(self.tipo(Path(caminho)), "PNG")

    def test_nao_substitui_arquivo_existente(self) -> None:
        origem = self.criar_png("foto.png")
        pasta = self.entrada / "Convertidas"
        pasta.mkdir()
        sentinela = pasta / "foto.webp"
        sentinela.write_bytes(b"NAO MEXER")

        primeiro = self.ler_json(self.executar_cli("webp", origem))
        self.assertTrue(primeiro["ok"], primeiro)
        self.assertEqual(Path(primeiro["files"][0]).name, "foto-2.webp")
        self.assertEqual(sentinela.read_bytes(), b"NAO MEXER")

        segundo = self.ler_json(self.executar_cli("webp", origem))
        self.assertTrue(segundo["ok"], segundo)
        self.assertEqual(Path(segundo["files"][0]).name, "foto-3.webp")
        self.assertEqual(sentinela.read_bytes(), b"NAO MEXER")

    def test_nome_com_espacos_e_acentos(self) -> None:
        origem = self.criar_png("foto ção 2026.png")
        dados = self.ler_json(self.executar_cli("webp", origem))
        self.assertTrue(dados["ok"], dados)
        self.assertEqual(Path(dados["files"][0]).name, "foto ção 2026.webp")

    def test_doze_arquivos_no_limite(self) -> None:
        fontes = [
            self.criar_png(f"{numero:02d}.png", largura=64, altura=48)
            for numero in range(1, 13)
        ]
        dados = self.ler_json(self.executar_cli("webp", *fontes))
        self.assertTrue(dados["ok"], dados)
        self.assertEqual(len(dados["files"]), 12)

    # --- falhas parciais e de entrada -------------------------------
    def test_sucesso_parcial_informa_falha(self) -> None:
        origem = self.criar_png("boa.png")
        ausente = self.entrada / "sumida.png"

        processo = self.executar_cli("png", origem, ausente)
        dados = self.ler_json(processo)

        self.assertEqual(processo.returncode, 1)
        self.assertFalse(dados["ok"])
        self.assertEqual(len(dados["files"]), 1)
        self.assertTrue(Path(dados["files"][0]).is_file())
        self.assertIn("1 de 2", dados["error"])
        self.assertIn("sumida.png", dados["error"])

    def test_rejeita_links_simbolicos_de_entrada(self) -> None:
        origem = self.criar_png("real.png")
        link = self.entrada / "atalho.png"
        link.symlink_to(origem)
        quebrado = self.entrada / "quebrado.png"
        quebrado.symlink_to(self.entrada / "nao-existe.png")

        for caminho in (link, quebrado):
            with self.subTest(caminho=caminho.name):
                dados = self.ler_json(self.executar_cli("webp", caminho))
                self.assertFalse(dados["ok"])
                self.assertEqual(dados["files"], [])
                self.assertIn("simbólicos", dados["error"])
        self.assertTrue(origem.is_file())
        self.assertFalse((self.entrada / "Convertidas").exists())

    def test_rejeita_pasta_convertidas_que_e_link(self) -> None:
        origem = self.criar_png()
        fora = self.root / "fora"
        fora.mkdir()
        (self.entrada / "Convertidas").symlink_to(fora)

        dados = self.ler_json(self.executar_cli("webp", origem))
        self.assertFalse(dados["ok"])
        self.assertIn("Convertidas", dados["error"])
        self.assertEqual(list(fora.iterdir()), [])
        self.assertTrue(origem.is_file())

    def test_pasta_convertidas_ocupada_por_arquivo(self) -> None:
        origem = self.criar_png()
        (self.entrada / "Convertidas").write_bytes(b"arquivo qualquer")

        dados = self.ler_json(self.executar_cli("webp", origem))
        self.assertFalse(dados["ok"])
        self.assertIn("Convertidas", dados["error"])

    def test_rejeita_conteudos_que_nao_sao_imagem(self) -> None:
        casos = {
            "texto.png": (b"isto nao e uma imagem", "não suportado"),
            "desenho.svg": (b"<svg xmlns='http://www.w3.org/2000/svg'/>", "não suportado"),
            "anim.gif": (b"GIF89a" + b"\x00" * 20, "não suportado"),
            "vazio.jpg": (b"", "vazio"),
            "falso.webp": (b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 32, "corrompida"),
        }
        for nome, (conteudo, esperado) in casos.items():
            with self.subTest(nome=nome):
                caminho = self.entrada / nome
                caminho.write_bytes(conteudo)
                processo = self.executar_cli("png", caminho)
                dados = self.ler_json(processo)
                self.assertFalse(dados["ok"])
                self.assertEqual(dados["files"], [])
                self.assertIn(esperado, dados["error"])
        self.assertFalse((self.entrada / "Convertidas").exists())

    def test_rejeita_caminhos_e_limites_invalidos(self) -> None:
        origem = self.criar_png()

        relativo = self.executar_cli("webp", "entrada/foto.png")
        dados = self.ler_json(relativo)
        self.assertFalse(dados["ok"])
        self.assertIn("absoluto", dados["error"])

        remoto = self.executar_cli("webp", "https://example.com/foto.png")
        dados = self.ler_json(remoto)
        self.assertFalse(dados["ok"])
        self.assertIn("remotos", dados["error"])

        muitos = self.executar_cli("webp", *([origem] * (conv.MAX_ARQUIVOS + 1)))
        dados = self.ler_json(muitos)
        self.assertFalse(dados["ok"])
        self.assertIn("no máximo 12", dados["error"])

        formato = self.executar_cli("gif", origem)
        dados = self.ler_json(formato)
        self.assertFalse(dados["ok"])
        self.assertIn("formato de saída inválido", dados["error"])

        sem_argumentos = self.executar_cli()
        dados = self.ler_json(sem_argumentos)
        self.assertFalse(dados["ok"])
        self.assertIn("uso:", dados["error"])

        diretorio = self.executar_cli("webp", self.entrada)
        dados = self.ler_json(diretorio)
        self.assertFalse(dados["ok"])
        self.assertIn("arquivo de imagem comum", dados["error"])

    def test_limite_de_tamanho_e_de_pixels(self) -> None:
        grande = self.entrada / "grande.png"
        with grande.open("wb") as arquivo:
            arquivo.write(conv.ASSINATURA_PNG)
            arquivo.truncate(conv.MAX_BYTES + 1)
        dados = self.ler_json(self.executar_cli("png", grande))
        self.assertFalse(dados["ok"])
        self.assertIn("64 MB", dados["error"])

        larga = self.entrada / "larga.png"
        try:
            self.ffmpeg(
                "-f", "lavfi", "-i", f"color=c=red:size={conv.MAX_LADO + 10}x10",
                "-frames:v", "1", "-y", larga,
            )
        except AssertionError:
            self.skipTest("ffmpeg não conseguiu gerar a imagem larga de teste")
        dados = self.ler_json(self.executar_cli("png", larga))
        self.assertFalse(dados["ok"])
        self.assertIn("20.000", dados["error"])

    def test_sem_ffmpeg_no_path(self) -> None:
        origem = self.criar_png()
        ambiente = {**os.environ, "PATH": ""}
        dados = self.ler_json(self.executar_cli("webp", origem, env=ambiente))
        self.assertFalse(dados["ok"])
        self.assertIn("ffmpeg", dados["error"])
        self.assertIn("não está instalado", dados["error"])

    # --- fidelidade -------------------------------------------------
    def test_autorotate_respeita_exif(self) -> None:
        base = self.criar_entrada(
            "paisagem.jpg", "-vf", "scale=200:100", "-c:v", "mjpeg", "-q:v", "2",
        )
        girada = self.entrada / "girada.jpg"
        jpeg_com_orientacao(base, girada)

        dados = self.ler_json(self.executar_cli("png", girada))
        self.assertTrue(dados["ok"], dados)
        fluxo = self.probe(Path(dados["files"][0]))
        self.assertEqual((fluxo["width"], fluxo["height"]), (100, 200))

    def test_usa_somente_o_primeiro_frame(self) -> None:
        animada = self.entrada / "animada.webp"
        self.ffmpeg(
            "-f", "lavfi", "-i", "testsrc2=size=160x100:rate=2",
            "-frames:v", "6", "-c:v", "libwebp", "-loop", "0", "-y", animada,
        )
        dados = self.ler_json(self.executar_cli("png", animada))
        self.assertTrue(dados["ok"], dados)
        destino = Path(dados["files"][0])
        self.assertEqual(self.contar_frames(destino), 1)
        self.assertEqual(self.probe(destino)["width"], 160)

    def test_nao_cria_pasta_quando_tudo_falha(self) -> None:
        invalido = self.entrada / "ruim.png"
        invalido.write_bytes(b"nada")
        dados = self.ler_json(self.executar_cli("webp", invalido))
        self.assertFalse(dados["ok"])
        self.assertFalse((self.entrada / "Convertidas").exists())
        self.assertTrue(invalido.is_file())


if __name__ == "__main__":
    unittest.main()
