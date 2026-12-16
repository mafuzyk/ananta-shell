#!/usr/bin/env python3
# Ananta Shell · gera uma prévia privada do Dashboard sem exigir Node.js.
# Copyright (C) 2026 Mafu
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exporta papel de parede e paletas Matugen para uma página local privada.

Interface de linha de comando equivalente a ``exportar.mjs``:
``[arquivo, estilo, modo, paleta_atual, ajustes='{}', tom='']``.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import binaries  # noqa: E402

STYLES = (
    "tonal-spot",
    "expressive",
    "vibrant",
    "fidelity",
    "content",
    "rainbow",
    "neutral",
    "fruit-salad",
    "monochrome",
)
KEYS = (
    "primary",
    "secondary",
    "tertiary",
    "primary_container",
    "on_primary",
    "on_surface",
    "surface",
    "surface_container_highest",
    "source_color",
)
WALLPAPER_MARKER = "<!-- wallpaper-slot -->"
SEED_MARKER = "const nativeSeed=null;"
_HEX = re.compile(r"^#[a-fA-F0-9]{6}$")
_CONFIG = _HERE / "matugen.toml"
_TIMEOUT = 15


class ExportError(Exception):
    """Erro previsto, com mensagem curta em português."""


def palette(colors: object) -> dict[str, str]:
    if not isinstance(colors, dict):
        raise ExportError("Paleta incompleta.")
    result: dict[str, str] = {}
    for key in KEYS:
        value = colors.get(key)
        if not isinstance(value, str) or not _HEX.fullmatch(value):
            raise ExportError("Paleta incompleta.")
        result[key] = value.lower()
    return result


def tone_of(tone: object, settings: object) -> str:
    """Sexto argumento válido vence; depois settingsTone; por fim dark."""
    if tone in ("light", "dark"):
        return tone
    parsed: object = None
    if isinstance(settings, dict):
        parsed = settings
    elif isinstance(settings, str):
        try:
            parsed = json.loads(settings)
        except (ValueError, TypeError):
            parsed = None
    if isinstance(parsed, dict) and parsed.get("settingsTone") in ("light", "dark"):
        return parsed["settingsTone"]
    return "dark"


def mime_of(data: bytes) -> str:
    if data[:8] == bytes.fromhex("89504e470d0a1a0a"):
        return "png"
    if data[:3] == bytes.fromhex("ffd8ff"):
        return "jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    raise ExportError("Formato de imagem inválido.")


def extract(
    file: str,
    style: str,
    tone: str,
    matugen: str | None = None,
    config: Path = _CONFIG,
) -> dict[str, str]:
    if tone not in ("light", "dark"):
        tone = "dark"
    binary = matugen or binaries.resolve("matugen")
    if not binary:
        raise ExportError("Matugen não encontrado ou não confiável.")
    command = [
        binary,
        "--dry-run",
        "-c",
        str(config),
        "--source-color-index",
        "0",
        "--mode",
        tone,
        "--type",
        "scheme-" + style,
        "--json",
        "hex",
        "image",
        file,
    ]
    try:
        completed = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=_TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise ExportError("O Matugen excedeu o tempo limite.") from error
    except (OSError, subprocess.SubprocessError) as error:
        raise ExportError("Não foi possível executar o Matugen.") from error
    if completed.returncode != 0:
        raise ExportError(f"O Matugen não extraiu as cores (código {completed.returncode}).")
    try:
        raw = json.loads(completed.stdout)
    except (ValueError, TypeError) as error:
        raise ExportError("Resposta inválida do Matugen.") from error
    colors = raw.get("colors") if isinstance(raw, dict) else None
    if not isinstance(colors, dict):
        raise ExportError("Paleta incompleta.")
    picked: dict[str, object] = {}
    for key in KEYS:
        entry = colors.get(key)
        tone_entry = entry.get(tone) if isinstance(entry, dict) else None
        picked[key] = tone_entry.get("color") if isinstance(tone_entry, dict) else None
    return palette(picked)


def load_template(lab_dir: Path | None = None) -> str:
    """Usa ../dashboard.html quando for um arquivo regular; senão, o modelo local."""
    lab = lab_dir or _HERE
    override = lab.parent / "dashboard.html"
    source = override if override.is_file() else lab / "preview_template.html"
    if not source.is_file():
        raise ExportError("Falta a base do Dashboard.")
    try:
        base = source.read_text(encoding="utf-8")
    except OSError as error:
        raise ExportError("Falta a base do Dashboard.") from error
    if WALLPAPER_MARKER not in base or SEED_MARKER not in base:
        raise ExportError("Falta a base do Dashboard.")
    return base


load_base = load_template


def cache_folder(env: dict[str, str] | None = None) -> Path:
    source = os.environ if env is None else env
    home = source.get("XDG_CACHE_HOME") or ""
    if home and os.path.isabs(home):
        base = Path(home)
    else:
        home_dir = source.get("HOME") or ""
        if home_dir:
            base = Path(home_dir) / ".cache"
        else:
            try:
                base = Path.home() / ".cache"
            except RuntimeError:
                base = Path(tempfile.gettempdir()) / ".cache"
    return base / "jay-preview"


def render(base: str, data: bytes, mime: str, style: str, follow: bool,
           hold: dict[str, str], schemes: dict[str, dict[str, str]], jay: object) -> str:
    seed: dict[str, object] = {
        "style": style,
        "follow": follow,
        "hold": hold,
        "schemes": schemes,
        "jay": jay,
    }
    compact = json.dumps(seed, separators=(",", ":"), ensure_ascii=False)
    seed["id"] = hashlib.sha256(data + compact.encode("utf-8")).hexdigest()[:16]
    injected = json.dumps(seed, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c")
    source = (
        '<img id="mine" alt="" hidden src="data:image/'
        + mime
        + ";base64,"
        + base64.b64encode(data).decode("ascii")
        + '">'
    )
    return base.replace(WALLPAPER_MARKER, source, 1).replace(
        SEED_MARKER, "const nativeSeed=" + injected + ";", 1
    )


def write_atomic(folder: Path, html: str) -> Path:
    try:
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(folder, 0o700)
    except OSError as error:
        raise ExportError("Não foi possível preparar a pasta de prévia.") from error
    destination = folder / "dashboard.html"
    next_dir: Path | None = None
    try:
        next_dir = Path(tempfile.mkdtemp(prefix=".export-", dir=str(folder)))
        staged = next_dir / "dashboard.html"
        staged.write_bytes(html.encode("utf-8"))
        os.chmod(staged, 0o600)
        os.replace(staged, destination)
    except OSError as error:
        raise ExportError("Não foi possível gravar a prévia.") from error
    finally:
        if next_dir is not None:
            shutil.rmtree(next_dir, ignore_errors=True)
    return destination


def build(args: list[str], env: dict[str, str] | None = None, lab_dir: Path | None = None) -> str:
    values = list(args)
    file = values[0] if len(values) > 0 else ""
    style = values[1] if len(values) > 1 else ""
    mode = values[2] if len(values) > 2 else ""
    current = values[3] if len(values) > 3 else ""
    settings = values[4] if len(values) > 4 and values[4] is not None else "{}"
    tone = values[5] if len(values) > 5 and values[5] is not None else ""
    if (
        not isinstance(file, str)
        or not file
        or style not in STYLES
        or mode not in ("auto", "fixa")
    ):
        raise ExportError("Confira a imagem e o estilo.")

    try:
        path = Path(file).resolve(strict=True)
        if not path.is_file():
            raise OSError("não é arquivo")
        data = path.read_bytes()
    except OSError as error:
        raise ExportError("Não foi possível ler a imagem.") from error
    mime = mime_of(data)

    base = load_template(lab_dir or _HERE)
    try:
        hold = palette(json.loads(current))
    except (ValueError, TypeError) as error:
        raise ExportError("Paleta incompleta.") from error
    if not isinstance(settings, str):
        raise ExportError("Ajustes inválidos.")
    try:
        jay = json.loads(settings)
    except (ValueError, TypeError) as error:
        raise ExportError("Ajustes inválidos.") from error
    palette_tone = tone_of(tone, settings)

    matugen = binaries.resolve("matugen")
    if not matugen:
        raise ExportError("Matugen não encontrado ou não confiável.")
    config = (lab_dir or _HERE) / "matugen.toml"
    schemes = {
        name: extract(str(path), name, palette_tone, matugen=matugen, config=config)
        for name in STYLES
    }

    html = render(base, data, mime, style, mode == "auto", hold, schemes, jay)
    destination = write_atomic(cache_folder(env), html)
    return str(destination)


def main(argv: list[str] | None = None) -> int:
    try:
        destination = build(sys.argv[1:] if argv is None else list(argv))
    except ExportError as error:
        print(f"Falha ao gerar o Dashboard. {error}", file=sys.stderr)
        return 1
    except Exception as error:  # pragma: no cover - rede de segurança para erros inesperados
        detail = (str(error).splitlines() or [type(error).__name__])[0][:180]
        print(f"Falha ao gerar o Dashboard. {detail}", file=sys.stderr)
        return 1
    print(destination)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
