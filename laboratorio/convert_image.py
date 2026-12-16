#!/usr/bin/env python3
"""Converte imagens raster locais para WEBP, PNG, JPG ou AVIF usando o ffmpeg.

Uso:
    python3 -B convert_image.py webp|png|jpg|avif /caminho/absoluto [...]

Saída: exatamente uma linha JSON
    {"ok": bool, "files": ["/caminho/absoluto/convertido", ...], "error": "..."}

"ok" é verdadeiro somente quando todas as imagens pedidas foram convertidas.
"files" lista os arquivos gerados na pasta "Convertidas" ao lado de cada
original. Nada é sobrescrito: em caso de nome repetido, acrescenta -2, -3...
"""

from __future__ import annotations

import errno
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import uuid

MAX_ARQUIVOS = 12
MAX_BYTES = 64 * 1024 * 1024
MAX_LADO = 20_000
MAX_PIXELS = 80_000_000
TEMPO_CONVERSAO = 90
TEMPO_LEITURA = 20
PASTA_SAIDA = "Convertidas"
USO = (
    "uso: convert_image.py webp|png|jpg|avif "
    "/caminho/absoluto [mais arquivos, até 12]"
)

FORMATOS = {
    "webp": {
        "ext": "webp",
        "rotulo": "WEBP",
        "opcoes": ("-c:v", "libwebp", "-quality", "90", "-compression_level", "6"),
    },
    "png": {
        "ext": "png",
        "rotulo": "PNG",
        "opcoes": ("-c:v", "png", "-compression_level", "6"),
    },
    "jpg": {
        "ext": "jpg",
        "rotulo": "JPEG",
        "opcoes": ("-c:v", "mjpeg", "-q:v", "2", "-pix_fmt", "yuvj444p"),
    },
    "avif": {
        "ext": "avif",
        "rotulo": "AVIF",
        "opcoes": (
            "-c:v", "libaom-av1", "-crf", "20", "-cpu-used", "4",
            "-still-picture", "1", "-pix_fmt", "yuv444p",
        ),
    },
}

CODECS_ACEITOS = {"png", "apng", "mjpeg", "webp", "webp_anim", "av1", "bmp"}

ASSINATURA_PNG = b"\x89PNG\r\n\x1a\n"


class FalhaConversao(Exception):
    """Erro esperado, já descrito em português para o usuário."""


def resposta(ok: bool, arquivos=None, erro: str = "") -> dict:
    return {"ok": bool(ok), "files": list(arquivos or ()), "error": erro}


def ambiente() -> dict:
    env = {"LC_ALL": "C", "LANG": "C", "AV_LOG_FORCE_NOCOLOR": "1"}
    for chave in ("PATH", "TMPDIR", "HOME"):
        valor = os.environ.get(chave)
        if valor:
            env[chave] = valor
    return env


def executar(comando, tempo, mensagem_tempo):
    try:
        return subprocess.run(
            comando,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=tempo,
            env=ambiente(),
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise FalhaConversao(mensagem_tempo) from None
    except OSError:
        raise FalhaConversao("não foi possível executar o ffmpeg") from None


def programa(nome: str) -> str:
    caminho = shutil.which(nome)
    if not caminho:
        raise FalhaConversao(
            f"o {nome} não está instalado ou não foi encontrado no sistema"
        )
    return caminho


def ler_cabecalho(caminho: Path) -> bytes:
    try:
        with caminho.open("rb") as arquivo:
            return arquivo.read(64)
    except OSError:
        raise FalhaConversao("não foi possível ler o arquivo") from None


def eh_avif(cabecalho: bytes) -> bool:
    if len(cabecalho) < 16 or cabecalho[4:8] != b"ftyp":
        return False
    tamanho = int.from_bytes(cabecalho[:4], "big")
    fim = min(max(tamanho, 16), len(cabecalho))
    marcas = [cabecalho[8:12]]
    marcas.extend(cabecalho[i:i + 4] for i in range(16, fim - 3, 4))
    return any(marca in (b"avif", b"avis") for marca in marcas)


def tipo_do_cabecalho(cabecalho: bytes):
    if cabecalho.startswith(ASSINATURA_PNG):
        return "PNG"
    if cabecalho.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if len(cabecalho) >= 12 and cabecalho[:4] == b"RIFF" and cabecalho[8:12] == b"WEBP":
        return "WEBP"
    if cabecalho[:2] == b"BM":
        return "BMP"
    if eh_avif(cabecalho):
        return "AVIF"
    return None


def validar_entrada(texto: str) -> Path:
    if not isinstance(texto, str) or not texto:
        raise FalhaConversao("nenhuma imagem informada")
    if "\x00" in texto:
        raise FalhaConversao("o caminho contém caracteres inválidos")
    if "://" in texto:
        raise FalhaConversao("endereços remotos não são aceitos; use um arquivo local")
    if not os.path.isabs(texto):
        raise FalhaConversao(f"informe um caminho absoluto: {texto}")

    caminho = Path(os.path.abspath(texto))
    if caminho.is_symlink():
        raise FalhaConversao(
            "links simbólicos não são aceitos; escolha o arquivo original"
        )
    try:
        info = caminho.lstat()
    except FileNotFoundError:
        raise FalhaConversao(f"arquivo não encontrado: {caminho}") from None
    except OSError:
        raise FalhaConversao("não foi possível acessar o arquivo") from None

    if not stat.S_ISREG(info.st_mode):
        raise FalhaConversao("não é um arquivo de imagem comum")
    if info.st_size <= 0:
        raise FalhaConversao("o arquivo está vazio")
    if info.st_size > MAX_BYTES:
        raise FalhaConversao("o arquivo é grande demais (limite de 64 MB)")
    return caminho


def conferir_imagem(caminho: Path) -> None:
    ffprobe = programa("ffprobe")
    comando = [
        ffprobe,
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=codec_name,width,height",
        "-of", "json",
        str(caminho),
    ]
    saida = executar(
        comando, TEMPO_LEITURA, "a leitura da imagem demorou demais e foi cancelada"
    )
    if saida.returncode != 0:
        raise FalhaConversao("a imagem parece estar corrompida ou incompleta")
    try:
        dados = json.loads(saida.stdout.decode("utf-8", "replace") or "{}")
        fluxos = dados.get("streams") or []
        fluxo = fluxos[0]
        codec = str(fluxo.get("codec_name") or "")
        largura = int(fluxo.get("width") or 0)
        altura = int(fluxo.get("height") or 0)
    except (ValueError, TypeError, KeyError, IndexError, json.JSONDecodeError):
        raise FalhaConversao("a imagem parece estar corrompida ou incompleta") from None

    if codec not in CODECS_ACEITOS:
        raise FalhaConversao("formato de imagem não suportado")
    if largura <= 0 or altura <= 0:
        raise FalhaConversao("a imagem parece estar corrompida ou incompleta")
    if largura > MAX_LADO or altura > MAX_LADO:
        raise FalhaConversao(
            "a imagem é grande demais (limite de 20.000 pixels por lado)"
        )
    if largura * altura > MAX_PIXELS:
        raise FalhaConversao(
            "a imagem é grande demais para converter (limite de 80 megapixels)"
        )

def preparar_saida(origem: Path) -> Path:
    pasta = origem.parent / PASTA_SAIDA
    if pasta.is_symlink():
        raise FalhaConversao(
            "a pasta Convertidas é um link simbólico; use uma pasta real"
        )
    try:
        pasta.mkdir(mode=0o755, exist_ok=True)
    except FileExistsError:
        raise FalhaConversao(
            "existe um arquivo chamado Convertidas no lugar da pasta de saída"
        ) from None
    except OSError:
        raise FalhaConversao("não foi possível criar a pasta Convertidas") from None

    try:
        info = pasta.lstat()
    except OSError:
        raise FalhaConversao("não foi possível acessar a pasta Convertidas") from None
    if not stat.S_ISDIR(info.st_mode):
        raise FalhaConversao(
            "existe um arquivo chamado Convertidas no lugar da pasta de saída"
        )
    if pasta.is_symlink():
        raise FalhaConversao(
            "a pasta Convertidas é um link simbólico; use uma pasta real"
        )
    return pasta


def base_do_nome(origem: Path) -> str:
    base = origem.stem.strip() or "imagem"
    base = base[:120]
    return base.encode("utf-8")[:180].decode("utf-8", "ignore") or "imagem"


def publicar(temporario: Path, pasta: Path, base: str, extensao: str) -> Path:
    for numero in range(1, 10_000):
        nome = f"{base}.{extensao}" if numero == 1 else f"{base}-{numero}.{extensao}"
        destino = pasta / nome
        try:
            os.link(temporario, destino)
            return destino
        except FileExistsError:
            continue
        except OSError as erro:
            if erro.errno == errno.EEXIST:
                continue
            raise FalhaConversao(
                "não foi possível salvar o arquivo convertido na pasta Convertidas"
            ) from None
    raise FalhaConversao("não foi possível escolher um nome livre na pasta Convertidas")


def mensagem_do_ffmpeg(saida) -> str:
    texto = (saida.stderr or b"").decode("utf-8", "replace").lower()
    if "no space left" in texto:
        return "não há espaço em disco suficiente para salvar a imagem"
    if "permission denied" in texto:
        return "sem permissão para gravar na pasta Convertidas"
    if "unknown encoder" in texto or "encoder not found" in texto:
        return "o ffmpeg instalado não tem suporte a este formato de saída"
    if "invalid data" in texto or "error while decoding" in texto:
        return "a imagem parece estar corrompida ou incompleta"
    return "o ffmpeg não conseguiu converter a imagem"


def converter(origem: Path, formato: dict, pasta: Path) -> Path:
    ffmpeg = programa("ffmpeg")
    temporario = pasta / f".convertendo-{uuid.uuid4().hex}.{formato['ext']}"
    comando = [
        ffmpeg,
        "-nostdin",
        "-hide_banner",
        "-loglevel", "error",
        "-nostats",
        "-n",
        "-autorotate",
        "-i", str(origem),
        "-map", "0:v:0",
        "-frames:v", "1",
        "-an", "-sn", "-dn",
        "-map_metadata", "-1",
        *formato["opcoes"],
        "-update", "1",
        str(temporario),
    ]
    try:
        saida = executar(
            comando,
            TEMPO_CONVERSAO,
            "a conversão demorou demais e foi cancelada",
        )
        if saida.returncode != 0:
            raise FalhaConversao(mensagem_do_ffmpeg(saida))
        try:
            if not temporario.is_file() or temporario.stat().st_size <= 0:
                raise FalhaConversao("o ffmpeg não gerou um arquivo de imagem")
        except OSError:
            raise FalhaConversao("não foi possível conferir a imagem convertida") from None

        tipo = tipo_do_cabecalho(ler_cabecalho(temporario))
        if tipo != formato["rotulo"]:
            raise FalhaConversao("o ffmpeg gerou um arquivo de imagem inválido")
        return publicar(temporario, pasta, base_do_nome(origem), formato["ext"])
    finally:
        try:
            temporario.unlink()
        except OSError:
            pass


def processar(texto: str, formato: dict) -> Path:
    origem = validar_entrada(texto)
    tipo = tipo_do_cabecalho(ler_cabecalho(origem))
    if tipo is None:
        raise FalhaConversao(
            "formato não suportado; use PNG, JPG, JPEG, WEBP, AVIF ou BMP"
        )
    conferir_imagem(origem)
    pasta = preparar_saida(origem)
    return converter(origem, formato, pasta)


def nome_curto(texto: str) -> str:
    try:
        nome = Path(texto).name
    except (TypeError, ValueError):
        nome = ""
    return nome or texto


def principal(argumentos) -> dict:
    if len(argumentos) < 2:
        return resposta(False, erro=USO)

    chave = str(argumentos[0]).strip().lower()
    formato = FORMATOS.get(chave)
    if formato is None:
        return resposta(
            False,
            erro=f"formato de saída inválido: {argumentos[0]}; use webp, png, jpg ou avif",
        )

    entradas = list(argumentos[1:])
    if not entradas:
        return resposta(False, erro=USO)
    if len(entradas) > MAX_ARQUIVOS:
        return resposta(
            False,
            erro=f"selecione no máximo {MAX_ARQUIVOS} imagens por vez",
        )

    try:
        programa("ffmpeg")
        programa("ffprobe")
    except FalhaConversao as falha:
        return resposta(False, erro=str(falha))

    arquivos = []
    falhas = []
    for texto in entradas:
        etiqueta = nome_curto(texto) if isinstance(texto, str) else str(texto)
        try:
            arquivos.append(str(processar(texto, formato)))
        except FalhaConversao as falha:
            falhas.append(f"{etiqueta}: {falha}")
        except Exception:
            falhas.append(f"{etiqueta}: não foi possível converter esta imagem")

    if not falhas:
        return resposta(True, arquivos)
    if not arquivos:
        prefixo = "nenhuma imagem foi convertida"
        return resposta(False, [], f"{prefixo}. " + "; ".join(falhas))
    return resposta(
        False,
        arquivos,
        f"{len(arquivos)} de {len(entradas)} imagens convertidas. Falhas: "
        + "; ".join(falhas),
    )


def main() -> int:
    try:
        resultado = principal(sys.argv[1:])
    except Exception:
        resultado = resposta(False, erro="falha inesperada ao converter as imagens")
    try:
        linha = json.dumps(resultado, ensure_ascii=False) + "\n"
        sys.stdout.buffer.write(linha.encode("utf-8"))
        sys.stdout.buffer.flush()
    except (BrokenPipeError, OSError):
        pass
    return 0 if resultado["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
