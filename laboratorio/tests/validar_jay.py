#!/usr/bin/env python3
"""Smoke test headless real de Jay + Quickshell para a shell do laboratório.

Uso:
    python3 laboratorio/tests/validar_jay.py
    python3 laboratorio/tests/validar_jay.py --pequeno
    python3 laboratorio/tests/validar_jay.py --interacoes --miniaturas --limite 237
    python3 laboratorio/tests/validar_jay.py --so-ferramentas
    python3 laboratorio/tests/validar_jay.py --so-concorrencia
    python3 laboratorio/tests/validar_jay.py --medir --miniaturas
    python3 laboratorio/tests/validar_jay.py --capturas /tmp/capturas-jay
    python3 laboratorio/tests/validar_jay.py --papel-parede /caminho/fundo.jpg

O teste cria uma sessão Jay privada em /tmp, sobe o Quickshell com uma cópia
do laboratório e conversa por IPC. Com --interacoes ou --so-ferramentas,
também testa eventos QtTest dentro da cópia. As janelas são fictícias e só
existem no VO-Lab. Não inicia a shell na sessão atual e não usa a rede.  Fora do diretório temporário, só o destino
de --capturas é escrito.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
import traceback
import zlib
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))

import session  # noqa: E402

PADRAO_PAPEL = Path("/usr/share/backgrounds/aerynos/AuroraBorealis.jpg")
TAMANHO_PADRAO = (1920, 1080)
TAMANHO_PEQUENO = (800, 600)
CHAVES_PALETA = (
    "primary", "secondary", "tertiary", "primary_container", "on_primary",
    "surface", "on_surface", "surface_container_highest", "source_color",
)

# O que cada estilo de sistema deve aplicar em DesktopProfile/Looks.js.
ESTILOS = {
    "plasma": {
        "barTheme": "breeze", "controlsTheme": "breeze", "launcherMode": "kickoff",
        "barStyle": "floating", "barEdge": "bottom", "barHeight": 44,
        "barAlpha": 94, "barMargin": 6, "barRadius": 9, "barBorder": True,
        "dockMode": "off", "dockStyle": "cards", "dockEdge": "auto",
        "dockSize": 48, "desktopIcon": "off", "panelPlace": "top",
    },
    "windows": {
        "barTheme": "fluent", "controlsTheme": "fluent", "launcherMode": "start",
        "barStyle": "flush", "barEdge": "bottom", "barHeight": 48,
        "barAlpha": 96, "barMargin": 0, "barRadius": 0,
        "dockMode": "off", "dockStyle": "cards", "dockEdge": "auto",
        "dockSize": 48, "desktopIcon": "trash", "panelPlace": "top",
    },
    "macos": {
        "barTheme": "apple", "controlsTheme": "apple", "launcherMode": "launchpad",
        "barStyle": "flush", "barEdge": "top", "barHeight": 29,
        "barAlpha": 20, "barMargin": 0, "barRadius": 0,
        "dockMode": "fixed", "dockStyle": "glass", "dockEdge": "bottom",
        "dockSize": 53, "desktopIcon": "off", "panelPlace": "center",
    },
    "ubuntu": {
        "barTheme": "yaru", "controlsTheme": "yaru", "launcherMode": "overview",
        "barStyle": "flush", "barEdge": "top", "barHeight": 32,
        "barAlpha": 100, "barMargin": 0, "barRadius": 0,
        "dockMode": "fixed", "dockStyle": "rail", "dockEdge": "left",
        "dockSize": 48, "desktopIcon": "home", "panelPlace": "top",
    },
}
COMUM_ESTILO = {
    "widgetsVisible": False, "colorful": True, "fontMode": "system",
    # Fixtures start with lock panels on. A preset must not override privacy choices.
    "panelTone": "tinted", "lockPanels": True, "lockClock": "slim",
    "use24Hour": True, "barBorder": False,
}
SUPERFICIES = (
    {"nome": "menu", "tipo": "menu", "pagina": "menu"},
    {"nome": "controles", "tipo": "acao", "alvo": "controls", "pagina": "controls"},
    {"nome": "calendario", "tipo": "acao", "alvo": "calendar", "pagina": "calendar"},
    {"nome": "notificacoes", "tipo": "acao", "alvo": "notices", "pagina": "notices"},
    {"nome": "bloqueio", "tipo": "acao", "alvo": "lock-preview", "pagina": "lock-preview"},
    {"nome": "ajustes", "tipo": "acao", "alvo": "settings", "pagina": None},
)

_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_ERRO_QML = re.compile(
    r"(?:\b(?:ReferenceError|TypeError|SyntaxError|RangeError)\b"
    r"|is not defined|is not a function|Cannot read propert|Cannot call method"
    r"|Unable to assign|Cannot assign to|Non-existent attached object"
    r"|Cannot instantiate|Cannot create delegate|Cannot anchor to"
    r'|module ".*" is not installed|Cannot find module|is not a type|Type .* unavailable'
    r"|QQmlApplicationEngine failed|Failed to load component|Binding loop detected|QML .*: Cannot anchor)"
)
_ESPERADO = re.compile(
    r"(?:QML (?:Image|AnimatedImage): Cannot open"
    r"|Failed to register with host portal"
    r"|pipewire|pulseaudio|audio (?:sink|source|device)|sink unavailable|source unavailable"
    r"|networkmanager|could not connect to dbus|network will not work"
    r"|bluetooth|bluez|upower"
    r"|mesa|libegl|egl|vulkan|rhi|opengl|glx|swapchain"
    r"|qfontdatabase|fontconfig|qstandardpaths"
    r"|xdg-desktop-portal)", re.I)
_DIA = re.compile(r"\d{4}-\d{2}-\d{2}")


class Falha(Exception):
    """Falha esperada do teste; ``permanente`` evita repetir uma espera."""

    def __init__(self, mensagem: str, permanente: bool = False) -> None:
        super().__init__(mensagem)
        self.permanente = permanente


# ---------------------------------------------------------------------------
# Contrato puro (testável sem GUI)
# ---------------------------------------------------------------------------


def interpretar_tamanho(texto: str) -> tuple[int, int]:
    casamento = re.fullmatch(r"\s*(\d{2,5})[xX](\d{2,5})\s*", texto)
    if not casamento:
        raise ValueError("tamanho inválido; use LARGURAxALTURA, por exemplo 1920x1080")
    largura, altura = (int(valor) for valor in casamento.groups())
    if not (320 <= largura <= 16384 and 240 <= altura <= 16384):
        raise ValueError("tamanho fora do intervalo aceito (320x240 a 16384x16384)")
    return largura, altura


def _texto_toml(valor: str) -> str:
    return '"' + valor.replace("\\", "\\\\").replace('"', '\\"') + '"'


def texto_config(qs_bin: str) -> str:
    """Configuração mínima do Jay: sem barra, sem Xwayland e saída virtual Lab."""
    return (
        "show-bar = false\n"
        "show-titles = false\n"
        "xwayland.enabled = false\n"
        'on-graphics-initialized = { type = "create-virtual-output", name = "Lab" }\n'
        "\n"
        "[[clients]]\n"
        f"match.exe = {_texto_toml(qs_bin)}\n"
        'capabilities = ["layer-shell", "workspace-manager", "foreign-toplevel-manager"]\n'
    )


def perfil_inicial(papel: Path | None) -> dict:
    """shell.json inicial: versão 1 e sem fundo de sistema (nada de download)."""
    dados = {"version": 1, "includeBackdrop": False,
             "city": {"name": "Cidade", "lat": 0, "lon": 0}}
    if papel is not None:
        dados["wallpaper"] = str(papel)
    return dados


def linhas_qml_reais(texto: str) -> list[str]:
    """Separa erros de QML de avisos esperados de hardware/portal/asset ausente."""
    achados: list[str] = []
    for bruta in texto.splitlines():
        linha = _ANSI.sub("", bruta).strip()
        if not linha:
            continue
        if _ERRO_QML.search(linha) or (linha.startswith("qml:") and not _ESPERADO.search(linha)):
            achados.append(linha[:260])
    return list(dict.fromkeys(achados))


def conferir_estado_base(estado: dict) -> None:
    if not isinstance(estado, dict):
        raise Falha("resposta de estado não é um objeto")
    if estado.get("ready") is not True:
        raise Falha("Quickshell ainda não está pronto")
    if estado.get("screen") != "VO-Lab":
        raise Falha(f"tela inesperada: {estado.get('screen')!r} (esperado 'VO-Lab')")
    erro = estado.get("error")
    if erro:
        raise Falha(f"Quickshell relata erro: {erro}")
    apps = estado.get("apps")
    if not isinstance(apps, int) or apps < 0:
        raise Falha(f"campo apps inválido: {apps!r}")
    slots = estado.get("slotCount")
    if slots is None and isinstance(estado.get("slots"), list):
        slots = len(estado["slots"])
    if slots != 8:
        raise Falha(f"campo slots inválido: {slots!r}")
    if estado.get("count") not in (4, 6, 8):
        raise Falha(f"campo count inválido: {estado.get('count')!r}")


def conferir_pagina(nome: str, estado: dict) -> None:
    conferir_estado_base(estado)
    if nome == "menu":
        if estado.get("page") != "menu":
            raise Falha(f"menu não abriu (page={estado.get('page')!r})")
        if not isinstance(estado.get("selected"), int):
            raise Falha(f"campo selected inválido: {estado.get('selected')!r}")
    elif nome == "controles":
        if estado.get("page") != "controls":
            raise Falha(f"controles não abriu (page={estado.get('page')!r})")
    elif nome == "calendario":
        if estado.get("page") != "calendar":
            raise Falha(f"calendário não abriu (page={estado.get('page')!r})")
        dia = estado.get("day")
        if not isinstance(dia, str) or not _DIA.fullmatch(dia):
            raise Falha(f"campo day inválido: {dia!r}")
    elif nome == "notificacoes":
        if estado.get("page") != "notices":
            raise Falha(f"notificações não abriu (page={estado.get('page')!r})")
        notices = estado.get("notices")
        if not isinstance(notices, dict) or notices.get("banner") is not False:
            raise Falha(f"estado de notificações inválido: {notices!r}")
    elif nome == "bloqueio":
        if estado.get("page") != "lock-preview":
            raise Falha(f"prévia de bloqueio não abriu (page={estado.get('page')!r})")
    elif nome in {"painel", "agenda", "fundo"}:
        if estado.get("page") != {"painel": "dashboard", "agenda": "dashboard", "fundo": "wallpaper"}[nome]:
            raise Falha(f"superfície incorreta: {nome}")
    elif nome == "ajustes":
        if estado.get("page") != "":
            raise Falha(f"ajustes deixou página aberta: {estado.get('page')!r}")
        if estado.get("expanded") is not True:
            raise Falha("ajustes não marcou expanded=true")
        if estado.get("dashboard") != "colors":
            raise Falha(f"ajustes não abriu a página colors (dashboard={estado.get('dashboard')!r})")
    else:
        raise ValueError(f"superfície desconhecida: {nome}")


def conferir_estilo(chave: str, aparencia: dict) -> None:
    esperado = ESTILOS.get(chave)
    if esperado is None:
        raise ValueError(f"estilo desconhecido: {chave}")
    if not isinstance(aparencia, dict):
        raise Falha("resposta de aparência não é um objeto")
    if aparencia.get("id") != f"system:{chave}":
        raise Falha(f"estilo aplicado {aparencia.get('id')!r}, esperado system:{chave}")
    look = aparencia.get("look")
    if not isinstance(look, dict):
        raise Falha("resposta de aparência sem o objeto look")
    for campo, valor in {**COMUM_ESTILO, **esperado}.items():
        if look.get(campo) != valor:
            raise Falha(
                f"estilo system:{chave}: campo {campo}={look.get(campo)!r}, "
                f"esperado {valor!r}"
            )


def nome_captura(superficie: str, estilo: str, tamanho: tuple[int, int]) -> str:
    return f"{superficie}-{estilo}-{tamanho[0]}x{tamanho[1]}.png"


# ---------------------------------------------------------------------------
# Processos, IPC e limpeza
# ---------------------------------------------------------------------------


def rodar(cmd: list[str], env: dict, timeout: float = 8.0) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            cmd, env=env, stdin=subprocess.DEVNULL, capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise Falha(f"tempo esgotado ao executar: {' '.join(map(str, cmd))}") from exc
    except OSError as exc:
        raise Falha(f"não consegui executar {cmd[0]}: {exc}") from exc


def iniciar_processo(cmd: list[str], env: dict, log: Path, cwd: Path):
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "wb") as saida:
            return subprocess.Popen(
                cmd, env=env, cwd=str(cwd), stdin=subprocess.DEVNULL,
                stdout=saida, stderr=subprocess.STDOUT, start_new_session=True,
            )
    except OSError as exc:
        raise Falha(f"não consegui iniciar {cmd[0]}: {exc}") from exc


def _texto_argumento(valor) -> str:
    if isinstance(valor, bool):
        return "true" if valor else "false"
    return str(valor)


def ipc(env: dict, qs: Path, pid: int, alvo: str, funcao: str, *argumentos) -> str:
    cmd = [str(qs), "ipc", "--pid", str(pid), "call", alvo, funcao]
    cmd.extend(_texto_argumento(valor) for valor in argumentos)
    resultado = rodar(cmd, env, timeout=10)
    if resultado.returncode != 0:
        detalhe = (resultado.stderr or resultado.stdout).strip()
        raise Falha(f"IPC {alvo}.{funcao} falhou: {detalhe or 'sem resposta'}")
    return resultado.stdout.strip()


def ipc_json(env: dict, qs: Path, pid: int, alvo: str, funcao: str, *argumentos) -> dict:
    saida = ipc(env, qs, pid, alvo, funcao, *argumentos)
    try:
        dados = json.loads(saida)
    except json.JSONDecodeError as exc:
        raise Falha(f"resposta inválida de {alvo}.{funcao}: {saida[:200]!r}") from exc
    if not isinstance(dados, dict):
        raise Falha(f"{alvo}.{funcao} não devolveu um objeto JSON")
    return dados


def esperar(descricao: str, condicao, timeout: float, processo=None):
    prazo = time.monotonic() + timeout
    ultimo = None
    while time.monotonic() < prazo:
        if processo is not None and processo.poll() is not None:
            raise Falha(
                f"{descricao}: processo terminou (código {processo.returncode})",
                permanente=True,
            )
        try:
            valor = condicao()
        except Falha as exc:
            if exc.permanente:
                raise
            ultimo = exc
        else:
            if valor:
                return valor
        time.sleep(0.08)
    detalhe = f" ({ultimo})" if ultimo else ""
    raise Falha(f"tempo esgotado esperando {descricao}{detalhe}")


def encerrar_descendentes(processo) -> None:
    """On timeout only: signal verified children, never processes found by cwd."""
    if processo is None or processo.poll() is not None:
        return
    if not hasattr(os, "pidfd_open") or not hasattr(signal, "pidfd_send_signal"):
        return
    pendentes = [processo.pid]
    guardados = {}
    try:
        while pendentes:
            pai = pendentes.pop()
            if processo.poll() is not None:
                break
            try:
                filhos = Path(f"/proc/{pai}/task/{pai}/children").read_text().split()
            except OSError:
                continue
            for valor in filhos:
                if not valor.isdigit():
                    continue
                pid = int(valor)
                if pid in guardados or pid in (processo.pid,os.getpid()):
                    continue
                try:
                    fd = os.pidfd_open(pid)
                except OSError:
                    continue
                try:
                    # Verify ancestry after pinning the process identity.
                    campos = Path(f"/proc/{pid}/stat").read_bytes().rsplit(b")",1)[1].split()
                    if int(campos[1]) == pai:
                        guardados[pid] = fd
                        pendentes.append(pid)
                except (OSError, IndexError, ValueError):
                    pass
                finally:
                    if pid not in guardados:
                        os.close(fd)
        for sinal in (signal.SIGTERM, signal.SIGKILL):
            for fd in reversed(tuple(guardados.values())):
                try:
                    signal.pidfd_send_signal(fd,sinal)
                except OSError:
                    pass
            if sinal == signal.SIGTERM and guardados:
                time.sleep(.3)
    finally:
        for fd in guardados.values():
            os.close(fd)


def encerrar_processo(processo) -> None:
    if processo is None or processo.poll() is not None:
        return
    try:
        os.killpg(processo.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        processo.wait(5)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(processo.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            processo.wait(3)
        except subprocess.TimeoutExpired:
            pass


# ---------------------------------------------------------------------------
# Entrada e ambiente
# ---------------------------------------------------------------------------


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Smoke test headless de Jay + Quickshell (sem abrir interface).",
    )
    parser.add_argument(
        "--papel-parede", metavar="ARQUIVO",
        help="imagem local; padrão: /usr/share/backgrounds/aerynos/AuroraBorealis.jpg",
    )
    parser.add_argument(
        "--capturas", metavar="DIR",
        help="cria um diretório novo e salva menu/controles/calendário/ajustes dos 4 estilos",
    )
    parser.add_argument(
        "--tamanho", default=f"{TAMANHO_PADRAO[0]}x{TAMANHO_PADRAO[1]}", metavar="LxA",
        help="resolução inicial do VO-Lab (padrão: 1920x1080)",
    )
    parser.add_argument(
        "--pequeno", action="store_true",
        help="repete a verificação em 800x600 depois do tamanho principal",
    )
    parser.add_argument(
        "--limite", type=float, default=180.0, metavar="SEGUNDOS",
        help="limite total de segurança (padrão: 180)",
    )
    parser.add_argument(
        "--manter", action="store_true",
        help="mantém o perfil temporário com logs (o runtime privado sempre é removido)",
    )
    parser.add_argument("--interacoes", action="store_true",
                        help="inclui testes QtTest de perfis, temas, avisos e foco em janelas privadas")
    parser.add_argument("--so-concorrencia", action="store_true",
                        help="teste com dois gravadores independentes no mesmo perfil privado")
    parser.add_argument("--so-interacoes", action="store_true",
                        help="executa apenas a rodada de interação (requer QtTest)")
    parser.add_argument("--so-ferramentas", action="store_true",
                        help="editores, menus, grades longas, busca, seletores locais e controles")
    parser.add_argument("--so-estilos", action="store_true",
                        help="só Dashboard, fundos, mistura de peças e Alt+Tab")
    parser.add_argument("--idiomas", action="store_true",
                        help="pt-BR e en por clique, teclado e reinício no Jay privado")
    parser.add_argument("--boas-vindas", action="store_true",
                        help="primeiro uso da Ananta Shell em perfil descartável e reinício")
    parser.add_argument("--editor", action="store_true",
                        help="abre o editor sem adaptador no display privado em 1920x1080")
    parser.add_argument("--atalhos", action="store_true",
                        help="teclado libei exclusivamente no Jay headless privado em 1920x1080")
    parser.add_argument("--bandeja", action="store_true",
                        help="menu SNI e teclado libei no VO-Lab privado")
    parser.add_argument("--utilitarios", action="store_true",
                        help="testa as ferramentas em um Jay privado com área de transferência sintética")
    parser.add_argument("--lancador", action="store_true",
                        help="testa a grade de espaços, a busca e o seletor de ícone no Jay virtual")
    parser.add_argument("--medir", action="store_true",
                        help="mede repouso e abertura de painéis em 1080p com --miniaturas, sem capturas")
    parser.add_argument("--miniaturas", action="store_true",
                        help="testa também miniaturas reais no Jay virtual; requer cc e wayland-scanner")
    return parser


def montar_ambiente(raiz: Path, jay: str, qs: str) -> dict:
    runtime = raiz / "runtime"
    for pasta in (
        runtime, raiz / "home", raiz / "home" / ".local" / "share",
        raiz / "config", raiz / "state", raiz / "cache", raiz / "tmp",
    ):
        pasta.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Nenhum dado da conta local deve aparecer nas capturas de teste.
    usuario = "visitante"
    caminhos = []
    for item in (Path(jay).parent, Path(qs).parent, Path("/usr/local/bin"), Path("/usr/bin"), Path("/bin")):
        if str(item) not in caminhos:
            caminhos.append(str(item))
    proxy = "http://127.0.0.1:9"
    return {
        "HOME": str(raiz / "home"),
        "USER": usuario,
        "LOGNAME": usuario,
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PATH": os.pathsep.join(caminhos),
        "TMPDIR": str(raiz / "tmp"),
        "XDG_RUNTIME_DIR": str(runtime),
        "XDG_CONFIG_HOME": str(raiz / "config"),
        "XDG_STATE_HOME": str(raiz / "state"),
        "XDG_CACHE_HOME": str(raiz / "cache"),
        "XDG_DATA_HOME": str(raiz / "home" / ".local" / "share"),
        "XDG_SESSION_TYPE": "wayland",
        "XDG_CURRENT_DESKTOP": "Jay",
        "QT_QPA_PLATFORM": "wayland",
        "QSG_RHI_BACKEND": "opengl",
        "QSG_RENDER_LOOP": "basic",
        "QT_QUICK_CONTROLS_STYLE": "Basic",
        "QML_DISABLE_DISK_CACHE": "1",
        "LP_NUM_THREADS": "1",
        # The virtual output renders on a single CPU with a fixed memory cap.
        # Return unused scratch allocations between successive Wayland views.
        "MALLOC_ARENA_MAX": "2",
        "MALLOC_TRIM_THRESHOLD_": "131072",
        "NO_COLOR": "1",
        "NO_AT_BRIDGE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "MAFU_NESTED": "1",
        "JAY_SHELL_SESSION": "1",
        "DBUS_SYSTEM_BUS_ADDRESS": f"unix:path={runtime}/sem-bus-sistema",
        "PIPEWIRE_RUNTIME_DIR": str(runtime),
        "PULSE_SERVER": f"unix:{runtime}/sem-audio",
        "http_proxy": proxy,
        "https_proxy": proxy,
        "all_proxy": proxy,
        "HTTP_PROXY": proxy,
        "HTTPS_PROXY": proxy,
        "ALL_PROXY": proxy,
        "NO_PROXY": "127.0.0.1,localhost",
    }


def executar_externo(args) -> int:
    try:
        jay = session.compositor()
    except Exception as exc:  # JayError com mensagem em português
        print(f"erro: {exc}", file=sys.stderr)
        return 2
    qs = shutil.which("qs")
    dbus = shutil.which("dbus-run-session")
    if not qs:
        print("erro: Quickshell (qs) não encontrado no PATH.", file=sys.stderr)
        return 2
    if not dbus:
        print("erro: dbus-run-session não encontrado no PATH.", file=sys.stderr)
        return 2
    try:
        principal = interpretar_tamanho(args.tamanho)
    except ValueError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2
    tamanhos = [principal]
    if args.pequeno and TAMANHO_PEQUENO not in tamanhos:
        tamanhos.append(TAMANHO_PEQUENO)
    if args.limite <= 0:
        print("erro: --limite precisa ser maior que zero.", file=sys.stderr)
        return 2

    papel = None
    if args.papel_parede:
        papel = Path(args.papel_parede).expanduser().resolve()
        if not papel.is_file() or not os.access(papel, os.R_OK):
            print(f"erro: papel de parede não encontrado ou ilegível: {papel}", file=sys.stderr)
            return 2
    elif PADRAO_PAPEL.is_file() and os.access(PADRAO_PAPEL, os.R_OK):
        papel = PADRAO_PAPEL.resolve()
    if papel is None:
        print("[aviso] papel de parede padrão ausente; a paleta padrão será usada.")

    capturas = None
    if args.capturas:
        capturas = Path(args.capturas).expanduser().resolve()
        if capturas.exists():
            print(f"erro: {capturas} já existe; escolha um diretório novo.", file=sys.stderr)
            return 2
        try:
            capturas.mkdir(parents=True, mode=0o700)
        except OSError as exc:
            print(f"erro: não consegui criar {capturas}: {exc}", file=sys.stderr)
            return 2

    os.umask(0o077)
    try:
        raiz = Path(tempfile.mkdtemp(prefix="validar-jay-", dir="/tmp"))
    except OSError as exc:
        print(f"erro: não consegui criar o perfil temporário: {exc}", file=sys.stderr)
        return 2
    runtime = raiz / "runtime"
    processo = None
    try:
        env = montar_ambiente(raiz, jay, qs)
        env.update({
            "VALIDAR_JAY_INTERNO": "1",
            "VALIDAR_JAY_RAIZ": str(raiz),
            "VALIDAR_JAY_BIN": str(Path(jay).resolve()),
            "VALIDAR_QS_BIN": str(Path(qs).resolve()),
        })
        if papel is not None:
            env["VALIDAR_JAY_PAPEL"] = str(papel)
        if capturas is not None:
            env["VALIDAR_JAY_CAPTURAS"] = str(capturas)

        print(f"Jay: {Path(jay).resolve()}")
        print(f"Quickshell: {Path(qs).resolve()}")
        print("Tamanhos: " + ", ".join(f"{w}x{h}" for w, h in tamanhos))
        if papel is not None:
            print(f"Papel de parede: {papel}")

        # Use a private bus without activation directories. A plain session bus
        # can spawn the desktop portal, document store and their desktop agents.
        bus = raiz / "test-bus.conf"
        bus.write_text(f"""<busconfig>
          <type>session</type><listen>unix:tmpdir={runtime}</listen><auth>EXTERNAL</auth>
          <policy context="default"><allow send_destination="*"/><allow own="*"/>
            <allow receive_sender="*"/></policy>
        </busconfig>""", encoding="utf-8")
        cmd = [
            str(Path(dbus).resolve()), "--config-file=" + str(bus), "--",
            sys.executable, "-u", "-B", str(Path(__file__).resolve()), *sys.argv[1:],
        ]
        with session.private_children():
            processo = subprocess.Popen(
                cmd, env=env, cwd=str(raiz), stdin=subprocess.DEVNULL,
                start_new_session=True,
            )
            try:
                codigo = processo.wait(timeout=args.limite)
            except subprocess.TimeoutExpired:
                print(f"[erro] limite total de {args.limite:g}s esgotado", file=sys.stderr)
                encerrar_descendentes(processo)
                codigo = 124
            finally:
                encerrar_processo(processo)
        return codigo
    except Falha as exc:
        print(f"[erro] {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # pragma: no cover - erro de ambiente
        print(f"[erro] {exc}", file=sys.stderr)
        return 1
    finally:
        try:
            session.retire_preview(runtime)
        except Exception as exc:  # pragma: no cover - melhor esforço
            print(f"[aviso] falha ao retirar o runtime: {exc}", file=sys.stderr)
        if runtime.exists():
            print(f"[aviso] runtime privado mantido em {runtime}", file=sys.stderr)
        elif args.manter:
            print(f"[info] perfil e logs mantidos em {raiz}")
        else:
            shutil.rmtree(raiz, ignore_errors=True)


# ---------------------------------------------------------------------------
# Execução dentro do dbus-run-session
# ---------------------------------------------------------------------------


def conferir_exe(pid: int, esperado: Path, nome: str) -> None:
    try:
        alvo = Path(f"/proc/{pid}/exe").resolve()
    except OSError as exc:
        raise Falha(f"não consegui ler o executável de {nome} (pid {pid}): {exc}") from exc
    if alvo != esperado.resolve():
        raise Falha(f"{nome} não é o binário privado: {alvo} (esperado {esperado.resolve()})")


def jay_ok(env: dict, jay: Path, argumentos: list[str], descricao: str) -> str:
    resultado = rodar([str(jay), *argumentos], env, timeout=8)
    if resultado.returncode != 0:
        detalhe = (resultado.stderr or resultado.stdout).strip().splitlines()
        raise Falha(f"{descricao}: {detalhe[-1] if detalhe else 'falhou'}")
    return resultado.stdout


def verificar_modo(env: dict, jay: Path, largura: int, altura: int) -> None:
    def condicao():
        resultado = rodar([str(jay), "randr"], env, timeout=6)
        if resultado.returncode != 0:
            return None
        texto = _ANSI.sub("", resultado.stdout)
        if "VO-Lab" not in texto:
            return None
        if f"logical size: {largura} x {altura}" not in texto:
            return None
        if f"mode: {largura} x {altura}" not in texto:
            return None
        return texto

    texto = esperar(f"VO-Lab em {largura}x{altura}", condicao, 6)
    for linha in texto.splitlines():
        if "VO-Lab" in linha or "logical size" in linha or "mode:" in linha:
            print(f"    {linha.strip()}")


def mudar_modo(env: dict, jay: Path, largura: int, altura: int) -> None:
    print(f"  [..] VO-Lab em {largura}x{altura}")
    jay_ok(env, jay, ["randr", "output", "VO-Lab", "enable"], "habilitar VO-Lab")
    jay_ok(
        env, jay,
        ["randr", "output", "VO-Lab", "mode", str(largura), str(altura), "60"],
        "definir modo do VO-Lab",
    )
    verificar_modo(env, jay, largura, altura)
    time.sleep(0.4)


def conferir_perfil(caminho: Path) -> None:
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise Falha(f"não consegui ler o shell.json temporário: {exc}") from exc
    if dados.get("version") != 1:
        raise Falha(f"shell.json com version={dados.get('version')!r}, esperado 1")
    if dados.get("includeBackdrop") is not False:
        raise Falha("shell.json precisa ter includeBackdrop=false para não baixar fundos")


def conferir_paleta(env: dict, qs: Path, pid: int, processo, papel: Path | None, tem_matugen: bool) -> None:
    def condicao():
        dados = ipc_json(env, qs, pid, "cores", "estado")
        if papel is not None and tem_matugen and dados.get("error"):
            raise Falha(f"paleta: {dados['error']}", permanente=True)
        if dados.get("busy"):
            return None
        if papel is not None and dados.get("wallpaper") != str(papel):
            return None
        if papel is not None and tem_matugen and dados.get("applied") != str(papel):
            return None
        return dados

    dados = esperar("paleta do papel de parede", condicao, 30, processo)
    paleta = dados.get("palette")
    if not isinstance(paleta, dict):
        raise Falha("cores.estado não devolveu palette")
    for chave in CHAVES_PALETA:
        valor = paleta.get(chave)
        if not isinstance(valor, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", valor):
            raise Falha(f"paleta inválida em {chave}: {valor!r}")


def _aparencia_do_estilo(env: dict, qs: Path, pid: int, chave: str) -> dict | None:
    dados = ipc_json(env, qs, pid, "shell", "aparencia")
    return dados if dados.get("id") == f"system:{chave}" else None


def _estado_pagina(env: dict, qs: Path, pid: int, pagina: str) -> dict | None:
    dados = ipc_json(env, qs, pid, "shell", "estado")
    if dados.get("error"):
        raise Falha(f"Quickshell relata erro: {dados['error']}", permanente=True)
    return dados if dados.get("page") == pagina else None


def _estado_vo(env: dict, qs: Path, pid: int) -> dict | None:
    dados = ipc_json(env, qs, pid, "shell", "estado")
    if dados.get("error"):
        raise Falha(f"Quickshell relata erro: {dados['error']}", permanente=True)
    if dados.get("ready") is True and dados.get("screen") == "VO-Lab":
        return dados
    return None


def _estado_calendario(env: dict, qs: Path, pid: int) -> dict | None:
    dados = ipc_json(env, qs, pid, "shell", "estado")
    if dados.get("error"):
        raise Falha(f"Quickshell relata erro: {dados['error']}", permanente=True)
    dia = dados.get("day")
    if dados.get("page") != "calendar" or not isinstance(dia, str) or not _DIA.fullmatch(dia):
        return None
    return dados


def _estado_ajustes(env: dict, qs: Path, pid: int) -> dict | None:
    dados = ipc_json(env, qs, pid, "shell", "estado")
    if dados.get("error"):
        raise Falha(f"Quickshell relata erro: {dados['error']}", permanente=True)
    if dados.get("expanded") is True and dados.get("dashboard") == "colors":
        return dados
    return None


def _estado_fechado(env: dict, qs: Path, pid: int) -> dict | None:
    dados = ipc_json(env, qs, pid, "shell", "estado")
    if dados.get("error"):
        raise Falha(f"Quickshell relata erro: {dados['error']}", permanente=True)
    if dados.get("page") == "" and dados.get("expanded") is False:
        return dados
    return None


def capturar(env: dict, jay: Path, destino: Path) -> None:
    time.sleep(0.55)
    resultado = rodar([str(jay), "screenshot", str(destino)], env, timeout=10)
    if resultado.returncode != 0 or not destino.is_file() or destino.stat().st_size == 0:
        detalhe = (resultado.stderr or resultado.stdout).strip()
        raise Falha(f"jay screenshot falhou em {destino}: {detalhe or 'arquivo vazio'}")


def _estado_banner(env: dict, qs: Path, pid: int) -> dict | None:
    dados = ipc_json(env, qs, pid, "shell", "estado")
    if dados.get("error"):
        raise Falha(f"Quickshell relata erro: {dados['error']}", permanente=True)
    notices = dados.get("notices")
    if isinstance(notices, dict) and notices.get("banner") is True and (notices.get("count") or 0) >= 1:
        return dados
    return None


def abrir_superficie(env, qs, pid, processo, jay, superficie, estilo, tamanho, capturas) -> None:
    nome = superficie["nome"]
    if nome == "notificacoes":
        ipc(env, qs, pid, "shell", "acao", "notice-test")
        esperar("banner de notificação", lambda: _estado_banner(env, qs, pid), 6, processo)
        if capturas is not None:
            capturar(env, jay, capturas / nome_captura("banner", estilo, tamanho))
    if superficie["tipo"] == "menu":
        ipc(env, qs, pid, "shell", "menu")
    else:
        ipc(env, qs, pid, "shell", "acao", superficie["alvo"])

    if nome == "ajustes":
        estado = esperar("ajustes abertos", lambda: _estado_ajustes(env, qs, pid), 6, processo)
    elif nome == "calendario":
        estado = esperar("calendário aberto", lambda: _estado_calendario(env, qs, pid), 6, processo)
    else:
        estado = esperar(
            f"{nome} aberto",
            lambda: _estado_pagina(env, qs, pid, superficie["pagina"]), 6, processo,
        )
    conferir_pagina(nome, estado)

    if capturas is not None:
        capturar(env, jay, capturas / nome_captura(nome, estilo, tamanho))

    if nome == "ajustes":
        ipc(env, qs, pid, "cores", "painel", False)
    else:
        ipc(env, qs, pid, "shell", "fechar")
    esperar(f"{nome} fechado", lambda: _estado_fechado(env, qs, pid), 6, processo)


def executar_suite(env, qs, pid, processo, jay, tamanho, capturas) -> None:
    largura, altura = tamanho
    print(f"  [..] páginas em {largura}x{altura}")
    estado = esperar("shell em VO-Lab", lambda: _estado_vo(env, qs, pid), 6, processo)
    conferir_estado_base(estado)
    for chave in ESTILOS:
        ipc(env, qs, pid, "shell", "estilo", f"system:{chave}")
        aparencia = esperar(
            f"estilo system:{chave}",
            lambda chave=chave: _aparencia_do_estilo(env, qs, pid, chave), 6, processo,
        )
        conferir_estilo(chave, aparencia)
        for superficie in SUPERFICIES:
            abrir_superficie(env, qs, pid, processo, jay, superficie, chave, tamanho, capturas)
        estado = ipc_json(env, qs, pid, "shell", "estado")
        conferir_estado_base(estado)
        if estado.get("page") != "" or estado.get("expanded") is not False:
            raise Falha(f"system:{chave} deixou uma sobreposição aberta")
        print(f"    [ok] system:{chave}")
    print(f"    [ok] {len(ESTILOS)} estilos e {len(ESTILOS) * len(SUPERFICIES)} sobreposições")


def _estado_dinamico(env: dict, qs: Path, pid: int) -> dict | None:
    dados = ipc_json(env, qs, pid, "shell", "estado")
    if dados.get("error"):
        raise Falha(f"Quickshell relata erro: {dados['error']}", permanente=True)
    if dados.get("dynamicColors") is not True:
        return None
    cores = ipc_json(env, qs, pid, "cores", "estado")
    if cores.get("follow") is True and not cores.get("busy"):
        return dados
    return None


def verificar_dinamico_e_perfis(env, qs, pid, processo, jay, capturas) -> None:
    print("  [..] cores dinâmicas em preset + aba de perfis")
    ipc(env, qs, pid, "shell", "estilo", "system:windows")
    esperar("estilo system:windows", lambda: _aparencia_do_estilo(env, qs, pid, "windows"), 6, processo)
    if not ipc_json(env, qs, pid, "shell", "estado").get("dynamicColors"):
        ipc(env, qs, pid, "shell", "acao", "dynamic")
    esperar("cores dinâmicas ativas", lambda: _estado_dinamico(env, qs, pid), 15, processo)
    ipc(env, qs, pid, "shell", "acao", "controls")
    esperar("controles dinâmicos", lambda: _estado_pagina(env, qs, pid, "controls"), 6, processo)
    if capturas is not None:
        capturar(env, jay, capturas / "dinamico-windows.png")
    ipc(env, qs, pid, "shell", "fechar")
    esperar("controles fechados", lambda: _estado_fechado(env, qs, pid), 6, processo)

    ipc(env, qs, pid, "cores", "perfis", True)
    esperar(
        "aba de perfis nos Ajustes",
        lambda: (lambda d: d if d.get("expanded") and d.get("settingsPage") == "profiles" else None)(
            ipc_json(env, qs, pid, "shell", "estado")
        ),
        6, processo,
    )
    if capturas is not None:
        capturar(env, jay, capturas / "perfis-ajustes-windows.png")
    ipc(env, qs, pid, "cores", "perfis", False)
    esperar("perfis fechados", lambda: _estado_fechado(env, qs, pid), 6, processo)

    ipc(env, qs, pid, "shell", "estilo", "lilas")
    esperar(
        "estilo lilas",
        lambda: (lambda d: d if d.get("id") == "lilas" else None)(ipc_json(env, qs, pid, "shell", "aparencia")),
        6, processo,
    )
    ipc(env, qs, pid, "cores", "perfis", True)
    esperar(
        "aba de perfis Material",
        lambda: (lambda d: d if d.get("expanded") and d.get("dashboard") == "profiles" else None)(
            ipc_json(env, qs, pid, "shell", "estado")
        ),
        6, processo,
    )
    if capturas is not None:
        capturar(env, jay, capturas / "perfis-ajustes-material.png")
    ipc(env, qs, pid, "cores", "perfis", False)
    esperar("perfis Material fechados", lambda: _estado_fechado(env, qs, pid), 6, processo)
    ipc(env, qs, pid, "shell", "acao", "dynamic")
    print("    [ok] modo dinâmico em preset e aba de perfis nos Ajustes")


def instrumentar(copia: Path, raiz: Path, grades: bool = False) -> None:
    """Injeta QtTest apenas na cópia descartável, nunca na shell instalada."""
    if (not raiz.name.startswith("validar-jay-") or raiz.parent != Path("/tmp") or
            copia.resolve() != raiz / "copia/laboratorio" or copia.resolve() == LAB):
        raise Falha("a instrumentação exige uma cópia isolada em /tmp")
    arquivo = copia / ("DesktopRuntime.qml" if (copia / "DesktopRuntime.qml").is_file() else "shell.qml")
    marcador = "            id: lab\n"
    texto = arquivo.read_text(encoding="utf-8")
    if texto.count(marcador) != 1:
        raise Falha("ponto de inserção do teste ausente")
    shutil.copyfile(copia / "tests/Fluxos.qml", copia / "Fluxos.qml")
    shutil.copyfile(copia / "tests/StatePeer.qml", copia / "StatePeer.qml")
    texto = texto.replace("    id: root\n", "    id: root\n    readonly property var testToast: bannerToast\n"
                          "    readonly property bool testSaving: saveLater.running || engine.busy\n")
    texto = texto.replace("    id: root\n", "    id: root\n    property var testTopBar: null\n")
    texto = texto.replace("id:topBar; anchors.fill:", "id:topBar; Component.onCompleted: root.testTopBar=topBar; anchors.fill:")
    arquivo.write_text(texto.replace(marcador, marcador +
        "            Fluxos { host: root; theme: lab }\n"), encoding="utf-8")
    tema = copia / "ThemeLab.qml"
    tema.write_text(tema.read_text(encoding="utf-8").replace(
        "            LocalImages {", '            LocalImages { objectName:"local-images-lab"').replace("    id: ui\n",
        "    id: ui\n    readonly property string pagesLoaded: [colorPage,barPage,menuPage]"
        ".map(loader=>loader.item && loader.item.visible && loader.item.width>0 ? '1' : '0').join('')\n"), encoding="utf-8")
    ferramentas = copia / "DesktopTools.qml"
    texto = ferramentas.read_text(encoding="utf-8")
    # Window titles are never exposed through the shipped diagnostics.
    texto = texto.replace("                selected:controller.currentMenu?.selected ?? -1,",
        "                order:controller.sequence.map(w => w?.title), active:controller.active?.title,\n"
        "                selected:controller.currentMenu?.selected ?? -1,")
    if grades:
        perfil = copia / "DesktopProfile.qml"
        perfil.write_text(perfil.read_text(encoding="utf-8").replace(
            "    readonly property var apps: entries.filter",
            '    readonly property var apps:Array.from({length:120}, (_,i)=>'
            '({id:"app:lab-"+i, name:"Aplicativo "+(i+1), symbol:"apps"}))\n'
            "    readonly property var realApps: entries.filter"),encoding="utf-8")
        for nome in ("ClassicLauncher", "AppBrowser"):
            app = copia / (nome+".qml")
            linha = "    component AppTile: Controls.AbstractButton {"
            app.write_text(app.read_text(encoding="utf-8").replace(linha,linha+
                '\n        objectName:active?"selected-grid-tile":""'),encoding="utf-8")
    ferramentas.write_text(texto.replace("    id: controller\n",
        "    id: controller\n    readonly property var testWindow:overlayKeys.Window.window\n"
        "    readonly property var testWelcome:welcome.item\n"
        "    readonly property var testOverlay:overlayKeys\n"
        "    readonly property var testUtility:utilityPanel.item\n"
        "    readonly property bool testSwitching: stale.running || !!held || sequence.length>0\n"
        "    readonly property var testPanel: noticesPanel.item\n"
        "    readonly property var testGallery: gallery\n    readonly property var testDash: dashboard\n"), encoding="utf-8")


def ativar_miniaturas(config: Path, copia: Path, raiz: Path, *, utilitarios=False, lancador=False) -> None:
    """Generate ephemeral, tag-scoped rules and start QS via the compositor itself."""
    import bindings
    import window_preview
    from jay_config import tomlkit

    doc = tomlkit.parse(config.read_text(encoding="utf-8"))
    output = doc["on-graphics-initialized"]
    origin = bindings.HERE
    try:
        bindings.HERE = copia
        bindings.configure(doc, {"shell_launcher": "Super_L", "window_management_key": "Super_L",
                                 "shell_next": "alt-Tab", "shell_previous": "alt-shift-Tab"}, True)
        doc["clients"][0]["capabilities"].remove("session-lock")
        if lancador or not utilitarios:
            window_preview.enable(doc, raiz / "runtime")
        if lancador or utilitarios:
            import session_tools
            session_tools.enable(doc, raiz / "runtime")
            for name in (("wl-paste",) if lancador else ("wl-copy", "wl-paste")):
                tool = shutil.which(name)
                if not tool:
                    raise Falha("instale wl-clipboard para verificar os utilitários")
                rule = tomlkit.table()
                rule["match"] = bindings.inline({"exe":str(Path(tool).resolve())})
                rule["capabilities"] = ["data-control"]
                doc["clients"].append(rule)
    finally:
        bindings.HERE = origin
    doc["on-graphics-initialized"] = [output, doc["on-graphics-initialized"]]
    config.write_text(tomlkit.dumps(doc), encoding="utf-8")


def criar_preset_end4(raiz: Path) -> None:
    """Exercise the real importer without reading the user's collection."""
    if not PADRAO_PAPEL.is_file():
        return
    presets = raiz / "cache" / "quickshell" / "presets"
    destino = presets / "assets" / "aurora-lab" / "aurora.jpg"
    destino.parent.mkdir(parents=True, mode=0o700)
    shutil.copyfile(PADRAO_PAPEL, destino)
    (presets / "aurora-lab.json").write_text(json.dumps({
        "background": {"wallpaperPath": str(destino),
                       "widgets": {"clock": {"enable": True, "x": 83, "y": 115, "style": "digital"}}},
        "bar": {"vertical": True, "showBackground": True, "layouts": {
            "leftLayout": ["launcher", "workspaces"], "rightLayout": ["clock", "systemTray"]}},
        "appearance": {"palette": {"type": "scheme-tonal-spot"}},
    }), encoding="utf-8")


def conferir_miniatura(imagem: str, titulo: str) -> None:
    """Check the first RGB pixel of a synthetic window, without writing a PNG."""
    cores = {"Aurora": (64,36,51), "Íris": (18,58,70), "Órbita": (49,35,77)}
    inicio = "data:image/png;base64,"
    if titulo not in cores or not imagem.startswith(inicio) or len(imagem) > 350000:
        raise Falha("miniatura de teste ausente ou fora do limite")
    png = base64.b64decode(imagem[len(inicio):], validate=True)
    if png[:8] != b"\x89PNG\r\n\x1a\n" or png[12:16] != b"IHDR" or png[24:26] != b"\x08\x02":
        raise Falha("formato imprevisto para o PNG RGB de teste")
    largura, altura = struct.unpack(">II", png[16:24])
    if not (1 <= largura <= 292 and 1 <= altura <= 176):
        raise Falha(f"miniatura excedeu o limite: {largura}x{altura}")
    dados = bytearray()
    pos = 8
    while pos + 12 <= len(png):
        n = int.from_bytes(png[pos:pos+4], "big")
        if png[pos+4:pos+8] == b"IDAT":
            dados.extend(png[pos+8:pos+8+n])
        pos += 12+n
    # All PNG filters have a zero predictor at the upper-left corner.
    pixel = zlib.decompressobj().decompress(dados, 4)[1:]
    if len(pixel) != 3 or max(abs(x-y) for x,y in zip(pixel, cores[titulo])) > 2:
        raise Falha(f"miniatura não corresponde a {titulo}: {tuple(pixel)}")


def verificar_idiomas(env, qs, pid, monitor, jay, capturas, tamanho, perfil, reinicio=False):
    """Clicks only in the private copy; the shipped shell exposes no test IPC."""
    def acao(nome):
        ipc(env, qs, pid, "laboratorio", "passo", nome)

    def exigir(**expected):
        def comparar():
            atual = ipc_json(env, qs, pid, "laboratorio", "idioma")
            if atual.get("error"):
                raise Falha(atual["error"], permanente=True)
            for key, val in expected.items():
                if atual.get(key) != val:
                    raise Falha(f"{key}: {atual.get(key)!r} ≠ {val!r}")
            return atual
        return esperar("idioma: " + str(expected), comparar, 6, monitor)

    def foto(nome):
        if capturas is not None:
            capturar(env, jay, capturas / f"{nome}-{tamanho[0]}x{tamanho[1]}.png")

    def lingua(code, **props):
        english = code == "en"
        return exigir(code=code, active=code, replayMark=True, fallback="⟪literal⟫",
                      title="Interface language" if english else "Idioma da interface",
                      number="1.5" if english else "1,5", first="M" if english else "S",
                      single="1 task" if english else "1 tarefa",
                      example="2 tasks" if english else "2 tarefas", fits=True, inView=True, busy=False, **props)

    def fechar():
        ipc(env, qs, pid, "cores", "painel", False)
        esperar("ajustes fechados", lambda: _estado_fechado(env, qs, pid), 5, monitor)

    def aba(sistema):
        acao("settings-colors")
        if sistema:
            exigir(nav=True)
            acao("language-scroll")
        exigir(tab=True)
        acao("languages-tab")

    def estado():
        return json.loads(perfil.read_text(encoding="utf-8"))

    if reinicio:
        exigir(code="en", busy=False)
        aba(True)
        lingua("en")
        foto("idiomas-reinicio-en")
        acao("language-pt-BR")
        lingua("pt-BR")
        if estado().get("language") != "pt-BR":
            raise Falha("idioma não voltou para português no disco")
        fechar()
        print("    [ok] en persistiu no reinício e voltou para pt-BR pelo seletor")
        return

    exigir(code="pt-BR", busy=False)
    aba(False)
    lingua("pt-BR")
    foto("idiomas-material-pt-BR")
    antes = estado()
    if "language" in antes:
        raise Falha("perfil legado sofreu migração ao abrir Idiomas")
    ipc(env, qs, pid, "shell", "acao", "notice-test")
    exigir(demo="Notificação de teste")
    acao("language-en")
    lingua("en", demo="Test notification")
    depois, esperado = estado(), {**antes, "language": "en"}
    if depois != esperado:
        mudaram = [key for key in set(depois) | set(esperado) if depois.get(key) != esperado.get(key)]
        raise Falha(f"a troca alterou outros campos do perfil: {mudaram}")
    acao("clear")
    foto("idiomas-material-en")
    acao("language-keys")
    lingua("pt-BR")
    acao("language-en")
    lingua("en")
    acao("welcome-replay")
    esperar("rever em inglês", lambda: ipc_json(env, qs, pid, "laboratorio", "estado")["revealed"], 6, monitor)
    foto("welcome-en")
    acao("intro-enter")
    exigir(step=1, sample="Lilac: Split bar, clock and music player")
    foto("looks-en")
    acao("intro-style-1")
    exigir(sample="Plasma: Taskbar at the bottom")
    acao("intro-style-2")
    exigir(sample="Ubuntu: Top bar and dock on the left")
    acao("intro-style-0")
    acao("intro-next")
    exigir(step=2, sample="Lilac: Launcher")
    foto("keys-en")
    acao("intro-next")
    exigir(code="en")
    esperar("fechar apresentação", lambda: _estado_fechado(env, qs, pid), 6, monitor)
    print("    [ok] perfil legado, teclado, formatos, singular/plural, aviso reativo e reapresentação")
    for item in (*SUPERFICIES[:2], *SUPERFICIES[3:-1],
                 {"nome":"agenda", "tipo":"acao", "alvo":"calendar", "pagina":"dashboard"},
                 {"nome":"painel", "tipo":"acao", "alvo":"dashboard", "pagina":"dashboard"},
                 {"nome":"fundo", "tipo":"acao", "alvo":"wallpaper", "pagina":"wallpaper"}):
        abrir_superficie(env, qs, pid, monitor, jay, item, "en", tamanho, capturas)
    for key in ("perfis", "jay"):
        ipc(env, qs, pid, "cores", key, True)
        exigir(busy=False)
        foto(key + "-en")
        fechar()
    print("    [ok] menu, controles, calendário, avisos, prévia de bloqueio, painel, fundos, perfis e Jay")
    for nome in ESTILOS:
        ipc(env, qs, pid, "shell", "estilo", "system:" + nome)
        esperar(nome, lambda: ipc_json(env, qs, pid, "shell", "aparencia").get("id") == "system:"+nome, 6, monitor)
        aba(True)
        lingua("en")
        foto("idiomas-" + nome + "-en")
        acao("language-pt-BR")
        lingua("pt-BR")
        foto("idiomas-" + nome + "-pt-BR")
        acao("language-en")
        lingua("en")
        fechar()
        print(f"    [ok] {nome}: aba nativa en → pt-BR → en")


def verificar_boas_vindas(env, qs, pid, monitor, jay, capturas, tamanho, perfil):
    """A fresh local profile, no previews of actual user windows or actions."""
    def acao(nome):
        ipc(env, qs, pid, "laboratorio", "passo", nome)

    def exigir(**expected):
        def comparar():
            atual = ipc_json(env, qs, pid, "laboratorio", "estado")
            if atual.get("error"):
                raise Falha(atual["error"], permanente=True)
            if not atual["iconsFit"]:
                raise Falha("ligatura ausente na apresentação")
            for key, val in expected.items():
                if atual.get(key) != val:
                    raise Falha(f"{key}: {atual.get(key)!r} ≠ {val!r}")
            return atual
        return esperar("apresentação: " + str(expected), comparar, 5, monitor)

    def foto(nome):
        if capturas is not None:
            capturar(env, jay, capturas / f"{nome}-{tamanho[0]}x{tamanho[1]}.png")

    def saved(seen):
        def verify():
            if not perfil.exists():
                return False
            raw = json.loads(perfil.read_text(encoding="utf-8"))
            return raw if raw.get("welcomeSeen") is seen else False
        return esperar("estado local da apresentação", verify, 5, monitor)

    exigir(intro=0, presented="welcome", shown=True, welcomeSeen=False, revealed=True, introMark=True)
    antes = saved(False)
    foto("01-boas-vindas")
    acao("intro-enter")
    exigir(intro=1, introStyle=0)
    foto("02-aparencia")
    acao("next")
    exigir(introStyle=1)
    foto("03-plasma")
    acao("intro-style-2")
    exigir(introStyle=2)
    foto("04-ubuntu")
    for index, title in [(3,"windows"),(4,"macos"),(2,"ubuntu")]:
        acao(f"intro-style-{index}")
        exigir(intro=1, introStyle=index, introCommit=False)
        foto("04-" + title + "-barra")
    acao("intro-tint")
    exigir(introTint=True)
    foto("05-cor-do-fundo")
    acao("intro-next")
    exigir(intro=2, introDemo=0)
    for d in range(4):
        if d:
            acao("next")
        exigir(introDemo=d, presented="welcome", frames=0)
        foto(f"0{d+6}-atalho-{d}")
    acao("intro-back")
    exigir(intro=1, introTint=True, introStyle=2)
    acao("intro-next")
    exigir(intro=2)
    acao("intro-next")
    exigir(intro=-1, welcomeSeen=True, presented="", frames=0)
    depois = saved(True)
    if {**antes, "welcomeSeen": True} != depois:
        raise Falha("apresentação alterou preferências além do marcador local")
    print("    [ok] perfil novo, 5 estilos, cor dinâmica, 4 atalhos e somente welcomeSeen persistido")

    acao("settings-colors")
    exigir(pagesLoaded="100")
    acao("welcome-replay")
    exigir(intro=0, presented="welcome", welcomeSeen=True)
    acao("intro-tab")
    exigir(intro=0, introFocus=True)
    acao("intro-esc")
    exigir(intro=-1, presented="")
    acao("settings-colors")
    exigir(pagesLoaded="100")
    acao("welcome-replay")
    exigir(intro=0, presented="welcome", shown=True)
    acao("intro-enter")
    exigir(intro=1, introStyle=0)
    acao("intro-enter")
    exigir(intro=2, introDemo=0)
    foto("10-radial")
    acao("intro-settings")
    exigir(intro=-1, presented="")
    if ipc_json(env, qs, pid, "shell", "estado")["settingsPage"]!="looks":
        raise Falha("Abrir Ajustes não levou à escolha de estilos")
    ipc(env, qs, pid, "cores", "painel", False)
    if saved(True) != depois:
        raise Falha("rever a apresentação modificou preferências")
    acao("reduce")
    acao("settings-colors")
    exigir(pagesLoaded="100")
    acao("welcome-replay")
    exigir(intro=0, revealed=True, introMotion=False, shown=True, introMark=True)
    acao("intro-skip")
    exigir(intro=-1, presented="")
    acao("reduce")
    # Esc always cancels. Changing the layout requires opt-in AND Finish.
    for accepted in (False, True):
        acao("settings-colors")
        acao("welcome-replay")
        exigir(intro=0, revealed=True)
        acao("intro-enter")
        exigir(intro=1, introCommit=False)
        acao("intro-style-3")
        acao("intro-apply")
        exigir(intro=1, introStyle=3, introCommit=True)
        acao("intro-tint")
        acao("intro-next")
        exigir(intro=2, introCommit=True)
        acao("intro-next" if accepted else "intro-esc")
        exigir(intro=-1, presented="", busy=False)
        wanted = "system:windows" if accepted else "lilas"
        esperar("aplicação explícita", lambda: ipc_json(env, qs, pid, "shell", "aparencia").get("id")==wanted, 6, monitor)
        if accepted:
            applied = saved(True)
            if not applied["dynamicColors"] or applied.get("wallpaper")!=antes.get("wallpaper"):
                raise Falha("Aplicação perdeu a cor dinâmica ou trocou o fundo")
            acao("layout-undo")
            exigir(busy=False)
            esperar("desfazer layout", lambda: ipc_json(env, qs, pid, "shell", "aparencia").get("id")=="lilas", 6, monitor)
            if saved(True).get("dynamicColors"):
                raise Falha("Desfazer não restaurou o estado da paleta")
    print("    [ok] aplicar, cancelar e desfazer o estilo com Matugen")
    # Each installed family can reopen the scene.
    for nome in ESTILOS:
        ipc(env, qs, pid, "shell", "estilo", "system:" + nome)
        esperar(nome, lambda: ipc_json(env, qs, pid, "shell", "aparencia").get("id") == "system:"+nome, 6, monitor)
        acao("settings-colors")
        exigir(replayAvailable=True)
        acao("welcome-replay")
        exigir(intro=0, presented="welcome", shown=True)
        acao("intro-skip")
        exigir(intro=-1, presented="")
    print("    [ok] reabertura nas 5 interfaces, teclado, Esc, pular e movimento reduzido")


def medir_sessao(env, qs, pid, processo):
    """Private Quickshell measures, no recording, shell IPC outside the timed path."""
    import statistics

    proc = Path("/proc") / str(pid)
    hz = os.sysconf("SC_CLK_TCK")

    def amostra():
        conferir_exe(pid, qs, "Quickshell do teste")
        stat = (proc / "stat").read_text().rsplit(")", 1)[1].split()
        # utime + stime for this QS; cutime + cstime for reaped children only.
        mem = {}
        for line in (proc / "smaps_rollup").read_text().splitlines():
            key, _, val = line.partition(":")
            if key in ("Rss", "Pss", "Private_Dirty"):
                mem[key] = int(val.split()[0])
        return dict(t=time.monotonic(), cpu=sum(map(int, stat[11:13])),
                    filhos=sum(map(int, stat[13:15])), **mem)

    def perfil(pontos):
        ini, fim = pontos[0], pontos[-1]
        sec = fim["t"] - ini["t"]
        dados = {k: round((fim[k]-ini[k])/hz, 3) for k in ("cpu", "filhos")}
        dados["s"] = round(sec, 3)
        for k in ("Rss", "Pss", "Private_Dirty"):
            dados[k] = round(statistics.median(p[k] for p in pontos) / 1024, 2)
        dados["PssMax"] = round(max(p["Pss"] for p in pontos) / 1024, 2)
        return dados

    def repouso():
        # No IPC or timer inside the shell during a quiet interval.
        time.sleep(2)
        pontos = [amostra()]
        for _ in range(12):
            time.sleep(1)
            pontos.append(amostra())
        return perfil(pontos)

    def passo(op):
        ipc(env, qs, pid, "laboratorio", "passo", op)

    def estado():
        return ipc_json(env, qs, pid, "laboratorio", "amostra")

    def aberto(nome, mini):
        atual = estado()
        return atual if (atual["page"] == nome and atual["first"] >= 0 and
                         atual["shown"] and atual["frames"] == mini) else None

    def fechado():
        atual = estado()
        return not (atual["presented"] or atual["loaded"] or atual["frames"])

    def ciclo(nome, mini):
        antes = amostra()
        ipc(env, qs, pid, "laboratorio", "medir", nome)
        time.sleep(.43)
        try:
            leitura = esperar("quadro de " + nome, lambda: aberto(nome, mini), 3, processo)
        except Falha:
            print("    Estado ao falhar (esperadas", mini, "miniaturas):", estado(), flush=True)
            raise
        pico = amostra()
        ipc(env, qs, pid, "shell", "fechar")
        time.sleep(.21)
        esperar("fechamento de " + nome, fechado, 3, processo)
        fim = amostra()
        return dict(ms=leitura["first"], aberto=round(pico["Pss"]/1024, 2),
                    fechado=round(fim["Pss"]/1024, 2), base64=leitura["encoded"],
                    **perfil([antes, pico, fim]))

    info = ipc_json(env, qs, pid, "shell", "estado")
    if not info["motion"] or info["windows"] or not fechado():
        raise Falha("estado inicial inesperado para as medições")
    saida = {"hz": hz, "apps": info["apps"], "inicial": repouso(), "ciclos": {}}
    print("    repouso inicial:", saida["inicial"], flush=True)
    for nome in ("menu", "dashboard", "wallpaper", "icons", "photos"):
        if nome == "icons":
            passo("open-windows")
            esperar("três janelas", lambda: ipc_json(env, qs, pid, "shell", "estado")["windows"] == 3, 4, processo)
        alternador = nome in ("icons", "photos")
        if alternador:
            passo(nome)
            time.sleep(.65)
        ciclos = [ciclo("windows" if alternador else nome, 3 if nome == "photos" else 0) for _ in range(8)]
        saida["ciclos"][nome] = ciclos
        print("   ", nome, "ms 1º quadro:", [c["ms"] for c in ciclos],
              "PSS aberto/fechado:", ciclos[-1]["aberto"], ciclos[-1]["fechado"], flush=True)
    passo("close-windows")
    esperar("sem janelas", lambda: ipc_json(env, qs, pid, "shell", "estado")["windows"] == 0, 4, processo)
    saida["final"] = repouso()
    print("MEDIDAS " + json.dumps(saida, separators=(",", ":")), flush=True)


def verificar_estilos(env, qs, pid, processo, jay, capturas, tamanho, miniaturas, ferramentas=False):
    """Automatic and explicit skins, keyboard navigation and one-shot previews."""
    sufixo = f"{tamanho[0]}x{tamanho[1]}"

    def acao(metodo, *args):
        ipc(env, qs, pid, "shell", metodo, *args)

    def passo(nome):
        ipc(env, qs, pid, "laboratorio", "passo", nome)

    def estado(alvo="laboratorio"):
        return ipc_json(env, qs, pid, alvo, "estado")

    def conferir(alvo="laboratorio", **expected):
        def verificar():
            data = estado(alvo)
            if data.get("error"):
                raise Falha(data["error"], permanente=True)
            if data.get("busy"):
                return None
            for key, value in expected.items():
                if data.get(key) != value:
                    raise Falha(f"{key}: {data.get(key)!r} ≠ {value!r}")
            return data
        return esperar("estado de " + alvo + ": " + str(expected), verificar, 5, processo)

    def foto(nome):
        if capturas is not None:
            capturar(env, jay, capturas / f"{nome}-{sufixo}.png")

    def fechar():
        acao("fechar")
        conferir("shell", page="", expanded=False)
        time.sleep(.16)

    def estilo(nome):
        acao("estilo", nome)
        esperar("aparência " + nome, lambda: ipc_json(env, qs, pid, "shell", "aparencia").get("id") == nome, 7, processo)
        conferir()
        time.sleep(.38)

    def par(nome, dashboard, wallpaper):
        inicio = conferir(wallpaperSkin=wallpaper, dashboardSkin=dashboard)
        acao("acao","dashboard")
        conferir("shell",page="dashboard",expanded=False,view="home")
        if nome=="material":
            esperar("primeira amostra local", lambda: estado()["sampleAt"]>0, 4, processo)
            conferir(telemetryActive=True)
        foto("painel-" + nome)
        passo("next")
        conferir("shell",page="dashboard",view="agenda")
        if nome == "material":
            foto("detalhe-agenda")
        for pagina in ("music","system","weather","home"):
            passo("next")
            conferir("shell",view=pagina)
        if tamanho[0] < 1000:
            passo("scroll")
            if nome in ("material", "windows"):
                foto("rolagem-" + nome)
        fechar()
        acao("fundos")
        aberta = conferir("shell",page="wallpaper")
        if nome=="material" and not inicio["telemetryActive"]:
            fim = conferir(telemetryActive=False)
            time.sleep(.16)
            conferir(telemetryActive=False, sampleAt=fim["sampleAt"])
        galeria = conferir(wallReady=True, deck=True)
        reutilizar = galeria["canReuse"] and galeria["wallCurrent"]
        if reutilizar:
            conferir(wallReuse=True, wallSample=False)
        foto("fundos-" + nome)
        if inicio["choices"] > 1:
            passo("next")
            conferir("shell",index=(aberta["index"]+1) % inicio["choices"])
            conferir(wallReady=True)
            if reutilizar:
                conferir(wallReuse=False, wallSample=True)
            passo("prev")
            conferir("shell",index=aberta["index"])
            conferir(wallReady=True)
            if reutilizar:
                conferir(wallReuse=True, wallSample=False)
        passo("space")
        conferir(deck=False)
        passo("space")
        conferir(deck=True)
        fechar()
        conferir(path=inicio["path"])

    def outras(nome):
        for chave in ("search","menubar","layout","notes","zones","controls","calendar"):
            acao("acao",chave)
            pagina = "desktop-menu" if chave=="menubar" else "dashboard" if nome=="material" and chave=="calendar" else chave
            conferir("shell",page=pagina)
            if chave=="search":
                time.sleep(.18)
                passo("search-a")
                conferir(searchValue="a")
            foto(chave+"-"+nome)
            fechar()
        acao("fundos")
        conferir("shell",page="wallpaper")
        conferir(wallReady=True)
        time.sleep(.15)
        passo("open-folder")
        conferir(picker=True,pickerMode="folder")
        foto("pastas-"+nome)
        passo("picker-close")
        conferir(picker=False)
        conferir("shell",page="wallpaper")
        fechar()
        for seletor in ("profile","avatar"):
            passo("open-"+seletor)
            conferir(picker=True,pickerMode=seletor)
            foto(seletor+"-"+nome)
            passo("picker-close")
            conferir(picker=False)
        if nome in ("material","windows","plasma"):
            if nome=="material":
                passo("grid")
            acao("acao","apps")
            conferir("shell",page="menu",apps=120)
            time.sleep(.25)
            passo("end")
            conferir("shell",selected=119)
            conferir(gridFits=True)
            foto("fim-"+nome)
            passo("home")
            conferir("shell",selected=0)
            conferir(gridFits=True)
            fechar()
        print(f"    [ok] editores, atalhos e seletores em {nome}: {sufixo}")

    if not estado("shell").get("dynamicColors"):
        acao("acao", "dynamic")
    perfis = [("material", "lilas", "material")]
    perfis.extend((nome, "system:"+nome, spec["barTheme"]) for nome, spec in ESTILOS.items())
    if ferramentas:
        estilo("lilas")
        for pagina, mask in (("colors","100"), ("bar","010"), ("menu","001"), ("bar","010")):
            passo("settings-"+pagina)
            conferir(pagesLoaded=mask)
            foto("ajustes-"+pagina)
            if pagina == "bar":
                passo("bar-end")
                conferir(barFocus="bar-option-wave", waveGroup=-1)
                foto("modulos-fim")
                passo("bar-drag")
                conferir(waveGroup=0)
                passo("bar-undo")
                passo("bar-home")
                conferir(barFocus="bar-option-dashboard", waveGroup=-1)
        ipc(env, qs, pid, "cores", "painel", False)
        conferir(pagesLoaded="000")
        print("    [ok] editores sob demanda: cores, barra, menu e retorno")
        for nome, key, _ in perfis:
            estilo(key)
            outras(nome)
        estilo("lilas")
        return
    passo("motion-watch")
    acao("acao", "dashboard")
    conferir(entered=True, presented="dashboard", shown=True)
    passo("motion-reverse")
    conferir(exited=True, resumed=True, presented="dashboard", shown=True)
    passo("motion-end")
    # Count intermediate QML values, not frames or composition latency. The
    # compact/stacked dashboard intentionally has no shared record transition.
    home = conferir()
    if home["vinylReady"]:
        acao("acao", "now")
        music = conferir(vinylPosition=1)
        acao("acao", "dashboard")
        back = conferir(vinylPosition=0)
        if not home["vinyl"] < music["vinyl"] < back["vinyl"]:
            raise Falha("O disco não percorreu os dois sentidos da transição")
        print("    [ok] disco compartilhado entre Hoje e Música, ida e volta")
    passo("reduce")
    conferir("shell", motion=False)
    still = conferir(vinylReady=False)
    for action, tab in (("now", "music"), ("dashboard", "home")):
        acao("acao", action)
        conferir("shell", page="dashboard", view=tab)
        conferir(vinylReady=False, vinyl=still["vinyl"])
    acao("fechar")
    conferir(presented="", shown=False)
    acao("fundos")
    conferir(presented="wallpaper", shown=True, wallReady=True)
    acao("fechar")
    conferir(presented="")
    passo("reduce")
    conferir("shell", motion=True)
    print("    [ok] movimento: estados intermediários, reversão e movimento reduzido")

    if PADRAO_PAPEL.is_file():
        perfis.append(("end4", "end4:aurora-lab", "material"))
    for nome, key, skin in perfis:
        estilo(key)
        esperar("Matugen em " + nome, lambda: _estado_dinamico(env, qs, pid), 10, processo)
        if nome not in ("material", "end4"):
            passo("tone-auto")
            atual=conferir(mode="auto")
            conferir(dashDark=atual["barDark"],wallDark=atual["barDark"])
        par(nome,skin,skin)
        if nome not in ("material", "end4"):
            for tom in ("light","dark"):
                passo("tone-"+tom)
                conferir(mode=tom,dashDark=tom=="dark",wallDark=tom=="dark")
                if nome=="ubuntu":
                    acao("acao","dashboard")
                    conferir("shell",page="dashboard")
                    foto("painel-ubuntu-"+tom)
                    fechar()
            passo("tone-auto")
        print(f"    [ok] Dashboard e Super+C em {nome}: {sufixo}")
    passo("private")
    for nome, key, _ in perfis:
        estilo(key)
        conferir(private=True)
    passo("defaults")
    conferir(private=False)
    print("    [ok] presets mantiveram banners, avatar, painéis e miniaturas desativados")
    passo("mix")
    passo("dark")
    par("mistura", "yaru", "breeze")
    passo("tone-auto")
    estilo("lilas")
    passo("open-windows")
    def confirmar_janela(dados):
        alvo = dados["order"][dados["current"]]
        acao("confirmar", "alt")
        conferir("shell", page="", active=alvo)
        # Jay used to restore the previous toplevel at the end of the fade.
        conferir(presented="", previewOpen=False, frames=0)
        conferir("shell", page="", active=alvo)

    inicio = conferir("shell",windows=3)
    if not inicio.get("active"):
        acao("proxima","alt")
        confirmar_janela(conferir("shell",page="windows"))
    for indice, skin in enumerate(("material","fluent","breeze","apple","yaru")):
        passo("switch-" + skin)
        conferir(currentSkin=skin,previewReady=miniaturas)
        anterior = indice % 2 == 1
        acao("anterior" if anterior else "proxima", "alt")
        dados = conferir("shell",page="windows",current=2 if anterior else 1)
        conferir(previewOpen=miniaturas, frames=3 if miniaturas else 0, distinctFrames=3 if miniaturas else 0)
        if miniaturas:
            for idx, titulo in enumerate(dados["order"]):
                conferir_miniatura(ipc(env, qs, pid, "laboratorio", "miniatura", idx), titulo)
        foto("janelas-" + skin)
        confirmar_janela(dados)
    passo("groups-on")
    fila = conferir(groupMounted=True)["groupOrder"]
    if set(fila) != {"Aurora","Íris","Órbita"}:
        raise Falha("janelas de teste indisponíveis para agrupamento")
    for botao in ("strip","dock"):
        anterior = conferir("shell", windows=3)["active"]
        if anterior not in fila:
            raise Falha("grupo sem janela ativa")
        for i in range(3):
            proximo = fila[(fila.index(anterior)+1) % 3]
            passo("group-"+botao)
            conferir()
            conferir("shell",windows=3,active=proximo)
            anterior = proximo
    passo("groups-off")
    conferir(groupMounted=False)
    print("    [ok] barra e dock: cliques reais percorreram 3 janelas do mesmo app")
    for metodo, indice in (("proxima",1),("anterior",2)):
        acao(metodo,"enter")
        conferir("shell",page="windows",current=indice)
        fechar()
    acao("acao","windows")
    conferir("shell",page="windows",current=0)
    fechar()
    if miniaturas:
        passo("switch-material")
        for modo in ("icons","compact"):
            passo(modo)
            acao("proxima","alt")
            conferir("shell",page="windows")
            conferir(previewOpen=False,frames=0)
            foto("janelas-" + modo)
            fechar()
            passo("photos")
        passo("normal")
        acao("proxima","alt")
        conferir(previewOpen=True,frames=3)
        passo("duplicate")
        conferir(previewOpen=True,frames=1)
        passo("unique")
        time.sleep(.2)
        conferir(previewOpen=True,frames=1)
        acao("acao","notes")
        conferir("shell",page="notes",current=-1)
        conferir(switching=False,previewOpen=False,frames=0)
        fechar()
        acao("proxima","alt")
        conferir(previewOpen=True,frames=3)
        acao("acao","lock-preview")
        conferir("shell",page="lock-preview")
        conferir(previewOpen=False,frames=0)
        fechar()
        passo("duplicate")
        time.sleep(.2)
        acao("proxima","alt")
        conferir(previewOpen=True,frames=1)
        foto("janelas-ambiguas")
        fechar()
    passo("close-windows")
    conferir("shell",windows=0)
    conferir(previewOpen=False,frames=0)
    estilo("lilas")
    print("    [ok] cinco alternadores, descarte e foco; miniaturas:", miniaturas)


def verificar_concorrencia(env, qs, pid, processo, raiz, copia, perfil):
    """Two independent Quickshell clients agree on disjoint writes, not on conflicts."""
    log = raiz / "vizinho.log"
    peer = iniciar_processo([str(qs), "--no-color", "-p", str(copia / "StatePeer.qml")],
                          env, log, raiz)
    try:
        def conferir(outro=False, conflito=False, **valores):
            alvo = "vizinho" if outro else "laboratorio"
            def pronto():
                estado = ipc_json(env, qs, peer.pid if outro else pid, alvo, "estado")
                if estado["busy"]:
                    return False
                if estado["conflict"] != conflito or bool(estado["error"]) != conflito:
                    raise Falha(f'{alvo}: conflito={estado["conflict"]}, erro={estado["error"]}')
                for k, v in valores.items():
                    if estado[k] != v:
                        raise Falha(f"{alvo}: {k}={estado[k]!r}, esperado {v!r}")
                return True
            esperar(f"sincronização de {alvo}", pronto, 7, peer if outro else processo)

        def disco(nota):
            data = json.loads(perfil.read_text(encoding="utf-8"))
            if data.get("notes") != [nota] or data.get("settingsDensity") != "compact":
                raise Falha("perdeu gravação concluída de outra janela", permanente=True)

        def vizinho(modo):
            ipc(env, qs, peer.pid, "vizinho", "editar", modo)

        def shell(modo):
            ipc(env, qs, pid, "laboratorio", "passo", modo)

        conferir(True)
        conferir()
        shell("note-a")
        conferir(sample="Nota A")
        vizinho("density")
        conferir(True, sample="Nota A", density="compact")
        disco("Nota A")
        shell("note-b")
        conferir(sample="Nota B", density="compact")
        disco("Nota B")
        vizinho("note")
        conferir(True, True, sample="Nota C")
        disco("Nota B")
        vizinho("reload")
        conferir(True, sample="Nota B")
        vizinho("note")
        conferir(True, sample="Nota C")
        disco("Nota C")
        shell("note-a")
        conferir(conflito=True, sample="Nota A")
        disco("Nota C")
        shell("discard-state")
        conferir(sample="Nota C", density="compact")
        shell("reset-state")
        conferir(sample="", density="normal")
        conferir_log(log)
        print("    [ok] duas instâncias: mescla, conflito nos dois sentidos, rascunhos e recarga")
    except Falha:
        print(_cauda(log), file=sys.stderr)
        raise
    finally:
        encerrar_processo(peer)


def verificar_fluxos(env, qs, pid, processo, jay, capturas, tamanho):
    """Exercita controles reais por QtTest e compara o resultado no disco privado."""
    sufixo = f"{tamanho[0]}x{tamanho[1]}"
    print(f"  [..] interação e persistência em {sufixo}")

    def acao(alvo, metodo, *args):
        ipc(env, qs, pid, alvo, metodo, *args)

    def passo(nome):
        acao("laboratorio", "passo", nome)

    def estado(alvo="laboratorio"):
        return ipc_json(env, qs, pid, alvo, "estado")

    def verificar(nome, alvo="laboratorio", **esperado):
        def checar():
            atual = estado(alvo)
            if atual.get("error"):
                raise Falha(f"{nome}: {atual['error']}", permanente=True)
            if atual.get("busy"):
                return None
            for key, value in esperado.items():
                if atual.get(key) != value:
                    raise Falha(f"{key} = {atual.get(key)!r} (esperado {value!r})")
            return atual
        return esperar(nome, checar, 10, processo)

    def foto(nome):
        if capturas is not None:
            capturar(env, jay, capturas / f"{nome}-{sufixo}.png")

    def estilo(nome):
        acao("shell", "estilo", nome)
        esperar("estilo " + nome, lambda: ipc_json(env, qs, pid, "shell", "aparencia").get("id") == nome, 8, processo)
        verificar("aparência aplicada")
        time.sleep(.48)

    def perfis():
        acao("cores", "perfis", True)
        verificar("aba de perfis pronta", active=True, visible=True, jayReady=True)
        time.sleep(.32)

    def fechar():
        acao("cores", "perfis", False)
        verificar("Ajustes fechados", active=False)
        time.sleep(.18)

    def tela(tipo, pagina):
        acao("shell", "acao", tipo)
        verificar("sobreposição " + tipo, "shell", page=pagina)
        foto(tipo)
        acao("shell", "fechar")
        verificar("fechar " + tipo, "shell", page="")
        time.sleep(.16)

    estilo("system:windows")
    if not estado("shell").get("dynamicColors"):
        acao("shell", "acao", "dynamic")
    esperar("cores dinâmicas", lambda: _estado_dinamico(env, qs, pid), 12, processo)
    perfis()
    verificar("imagens pessoais desligadas", personal=False, count=0)
    foto("biblioteca-windows")
    passo("profile-browse")
    verificar("seletor local", picker=True)
    foto("abrir-perfil")
    passo("picker-close")
    verificar("fechar seletor", picker=False)
    passo("name")
    verificar("nome pelo teclado", name="aurora", nameFocused=True)
    passo("profile-include-jay")
    passo("profile-save")
    verificar("perfil salvo e inspecionado", count=1, ready=True, selectedTheme="fluent")
    monitor = Path(env["XDG_STATE_HOME"]) / "ananta/editor"
    arquivos = list((monitor / "perfis").glob("*/perfil.toml"))
    if len(arquivos) != 1:
        raise Falha("a GUI não gravou exatamente um perfil TOML")
    texto = arquivos[0].read_text(encoding="utf-8")
    if "[jay]" not in texto or 'barTheme = "fluent"' not in texto or "/tmp/" in texto:
        raise Falha("o TOML salvo não é portável ou falta estado")
    fechar()

    estilo("lilas")
    perfis()
    passo("profile-select-0")
    antes = verificar("prévia antes de aplicar", ready=True, reviewing=True, apply=True, jay=False)
    if antes["changes"] < 4:
        raise Falha("comparação vazia ou parcial entre Windows e Material")
    foto("comparar-material")
    passo("profile-code")
    verificar("prévia TOML", raw=True)
    foto("codigo-material")
    passo("profile-diff")
    verificar("diff restaurado", raw=False)
    passo("profile-backdrop")
    depois = verificar("prévia sem fundo", backdrop=False, apply=True)
    if depois["changes"] >= antes["changes"]:
        raise Falha("o diff não foi recalculado após retirar o fundo")
    passo("profile-jay")
    verificar("incluir Jay", jay=True)
    passo("profile-jay")
    verificar("não aplicar Jay", jay=False)
    passo("profile-apply")
    verificar("remoção da prévia após aplicar", ready=False, undo=True)
    verificar("Windows aplicado sem trocar a página", "shell", settingsSkin="fluent", settingsPage="profiles")
    if ipc_json(env, qs, pid, "shell", "aparencia").get("id") != "system:windows":
        raise Falha("Estilos manteve o preset anterior após aplicar o perfil")
    foto("aplicado-windows")
    passo("notes")
    time.sleep(.25)
    passo("profile-undo")
    verificar("desfazer sem perder a nota nova", undo=False, notes=1)
    verificar("retorno ao Material", "shell", settingsSkin="material", settingsPage="profiles")
    if json.loads((monitor / "shell.json").read_text(encoding="utf-8")).get("notes") != ["Anotação feita depois de aplicar"]:
        raise Falha("desfazer apagou a nota criada após aplicar")
    if ipc_json(env, qs, pid, "shell", "aparencia").get("id") != "lilas":
        raise Falha("o desfazer não restaurou a seleção de Estilos")
    foto("restaurado-material")
    fechar()

    for nome in ESTILOS:
        estilo("system:" + nome)
        esperar("dinâmico em " + nome, lambda: _estado_dinamico(env, qs, pid), 10, processo)
        perfis()
        atual = verificar("estado de Perfis em " + nome)
        if not (atual["reviewing"] and atual["ready"]):
            passo("profile-select-0")
        verificar("comparação em " + nome, ready=True, reviewing=True)
        foto("perfil-" + nome)
        fechar()
    estilo("lilas")
    perfis()
    passo("profile-delete-0")
    verificar("primeiro clique não exclui", confirm=True, count=1)
    foto("confirmar-exclusao")
    passo("profile-delete-0")
    verificar("exclusão confirmada", confirm=False, count=0, ready=False)
    if arquivos[0].exists():
        raise Falha("perfil confirmado para exclusão ainda existe")
    fechar()
    perfis()
    verificar("mensagem de exclusão não reaparece ao retornar a Perfis", warning="", count=0)
    foto("perfil-vazio")
    fechar()
    print("    [ok] exportar, comparar, alternar opções, aplicar, preservar nota, desfazer e excluir")

    # The Material gear used to open Estilos instead of the requested controls.
    passo("clear")
    passo("alerts")
    verificar("página de avisos", "shell", settingsPage="alerts", settingsSkin="material", expanded=True)
    verificar("página Material interativa", alertPage=True)
    time.sleep(.28)
    foto("ajustes-avisos")
    passo("alerts-notificationsTheme-apple")
    passo("alerts-notificationPlace-bottomLeft")
    verificar("combinação de avisos salva", alertTheme="apple", alertPlace="bottomLeft")
    foto("avisos-personalizados")
    passo("alerts-dnd")
    passo("alerts-test")
    verificar("teste retido na central", quiet=True, sent=False, feedCount=1)
    passo("alerts-dnd")
    passo("alerts-banners")
    passo("alerts-test")
    verificar("banners desativados", quiet=False, sent=False, feedCount=1, banners=False)
    passo("alerts-banners")
    passo("alerts-test")
    verificar("teste de banner na base esquerda", quiet=False, banners=True, sent=True, atLeft=True, atBottom=True)
    passo("alerts-open")
    verificar("central pela página de notificações", "shell", page="notices", expanded=False)
    verificar("banner ausente depois de abrir", sent=False, boardReady=True)
    time.sleep(.26)
    passo("notice-clear")
    verificar("limpeza reversível", asking=True, feedCount=1)
    foto("confirmar-limpeza")
    passo("notice-cancel")
    verificar("cancelar preserva itens", asking=False, feedCount=1)
    passo("notice-settings")
    verificar("engrenagem volta à página correta", "shell", settingsPage="alerts", page="", expanded=True)
    verificar("controles disponíveis", alertPage=True)
    time.sleep(.24)
    passo("alerts-notificationsTheme-auto")
    passo("alerts-notificationPlace-auto")
    verificar("voltar à posição automática", alertTheme="auto", alertPlace="auto")
    fechar()
    passo("clear")
    print("    [ok] aviso Material, posicionamento, central, silenciar, cancelar e reabrir ajustes")

    tela("dashboard", "dashboard")
    tela("menu", "menu")
    tela("layout", "layout")
    tela("wallpaper", "wallpaper")
    passo("mix")
    olhar = ipc_json(env, qs, pid, "shell", "aparencia")["look"]
    for campo, valor in {"barEdge":"left", "barTheme":"apple", "launcherMode":"start",
                         "dockStyle":"rail", "controlsTheme":"yaru", "settingsTheme":"breeze",
                         "notificationsTheme":"apple", "switcherTheme":"fluent"}.items():
        if olhar.get(campo) != valor:
            raise Falha(f"mistura não preservada: {campo}")
    foto("mistura")
    tela("controls", "controls")
    passo("reduce")
    verificar("reduzir movimento", "shell", motion=False)
    passo("reduce")
    acao("cores", "grupo", "shortcuts")
    verificar("editor Jay carregado", jayReady=True)
    passo("draft")
    verificar("rascunho do Jay", jayDraft=True)
    perfis()
    verificar("rascunho persistiu na navegação", jayDraft=True)
    foto("rascunho-jay")
    passo("discard")
    verificar("desfazer rascunho", jayDraft=False)
    fechar()
    print("    [ok] Dashboard, radial, widgets, fundos, mistura de estilos, rascunho do Jay")

    passo("clear")
    passo("quiet")
    acao("shell", "acao", "notice-test")
    notificacoes = estado("shell")["notices"]
    if notificacoes["banner"] or not notificacoes["count"] or not notificacoes["quiet"]:
        raise Falha("Não perturbe não reteve o aviso em silêncio")
    passo("quiet")
    passo("clear")
    if shutil.which("notify-send", path=env["PATH"]):
        for n in (1, 2, 3):
            r = rodar(["notify-send", "-a", "Laboratório", "-t", "7000", f"Relatório {n}",
                       "A sessão virtual terminou uma etapa de validação."], env)
            if r.returncode:
                raise Falha("falha no envio de aviso ao barramento privado")
        esperar("três notificações reais", lambda: estado("shell")["notices"]["count"] == 3, 5, processo)
        foto("banner-real")
        acao("shell", "acao", "notices")
        verificar("central em tema misto", "shell", page="notices")
        central = verificar("central agrupada", boardReady=True, feedCount=3, sent=False, groupCount=1)
        if central["boardX"] < central["leftLimit"] or central["boardEnd"] > central["rightLimit"]:
            raise Falha("a central sobrepõe a barra ou o dock lateral")
        foto("notices")
        if estado("shell")["notices"]["unread"]:
            raise Falha("a central não marcou os avisos lidos")
        passo("notice-quiet")
        verificar("silenciar pela central", quiet=True)
        passo("notice-quiet")
        verificar("desligar silêncio", quiet=False)
        passo("notice-clear")
        verificar("limpeza pede confirmação", asking=True, feedCount=3)
        passo("notice-clear")
        verificar("limpeza confirmada", asking=False, feedCount=0)
        foto("central-vazia")
        acao("shell", "fechar")
        verificar("central fechada", "shell", page="")
        time.sleep(.2)
        print("    [ok] Não perturbe e três notificações Freedesktop no D-Bus privado")
    passo("clear")
    passo("open-windows")
    inicial = verificar("três clientes virtuais", "shell", windows=3)
    if not inicial.get("active"):
        # No backend headless a primeira janela pode aguardar ativação explícita.
        acao("shell", "proxima", "alt")
        primeira = verificar("primeira janela", "shell", page="windows")
        alvo = primeira["order"][primeira["current"]]
        acao("shell", "confirmar", "alt")
        verificar("primeiro foco", "shell", page="", active=alvo)
    for sentido in ("proxima", "anterior"):
        # A superfície da shell toma o foco enquanto o alternador está visível.
        origem = esperar("foco de uma janela Wayland", lambda: estado("shell").get("active"), 6, processo)
        acao("shell", sentido, "alt")
        alternador = verificar("alternador de janelas", "shell", page="windows")
        destino = alternador["order"][alternador["current"]]
        if alternador["order"][0] != origem or origem == destino:
            raise Falha("alternador não escolheu uma janela diferente")
        foto("alternador-" + sentido)
        acao("shell", "confirmar", "alt")
        verificar("foco após confirmar", "shell", page="", active=destino)
    passo("close-windows")
    verificar("janelas de teste encerradas", "shell", windows=0)
    print("    [ok] troca de foco entre três janelas Wayland nos dois sentidos via IPC")
    estilo("lilas")


def _cauda(caminho: Path, linhas: int = 25) -> str:
    try:
        texto = caminho.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(_ANSI.sub("", linha) for linha in texto[-linhas:])


def conferir_log(caminho: Path) -> None:
    try:
        texto = caminho.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise Falha(f"não consegui ler o log do Quickshell: {exc}") from exc
    erros = linhas_qml_reais(texto)
    if erros:
        raise Falha(
            "log do Quickshell tem erro(s) de QML:\n"
            + "\n".join(f"  {linha}" for linha in erros[:10])
        )


def executar_interno(args) -> int:
    original = dict(os.environ)
    try:
        raiz = Path(original["VALIDAR_JAY_RAIZ"]).resolve()
        jay = Path(original["VALIDAR_JAY_BIN"]).resolve()
        qs = Path(original["VALIDAR_QS_BIN"]).resolve()
        papel = Path(original["VALIDAR_JAY_PAPEL"]).resolve() if original.get("VALIDAR_JAY_PAPEL") else None
        capturas = Path(original["VALIDAR_JAY_CAPTURAS"]).resolve() if original.get("VALIDAR_JAY_CAPTURAS") else None
    except KeyError as exc:
        print(f"[erro] ambiente interno incompleto: {exc}", file=sys.stderr)
        return 1
    env = {chave: valor for chave, valor in original.items() if not chave.startswith("VALIDAR_")}
    if args.idiomas:
        env["USER"] = env["LOGNAME"] = "Nova"
    if papel is not None:
        env["JAY_PREVIEW_WALLPAPER"] = str(papel)

    try:
        tamanhos = [interpretar_tamanho(args.tamanho)]
        if args.pequeno and TAMANHO_PEQUENO not in tamanhos:
            tamanhos.append(TAMANHO_PEQUENO)
    except ValueError as exc:
        print(f"[erro] {exc}", file=sys.stderr)
        return 1

    log_jay = raiz / "jay.log"
    log_qs = raiz / "qs.log"
    jay_proc = None
    qs_proc = None

    try:
        print("[1/5] Preparando perfil temporário…")
        config_dir = raiz / "jay-config"
        config_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        config = config_dir / "config.toml"
        prefix = "libei.enable-socket = true\n" if args.bandeja else ""
        config.write_text(prefix + texto_config(str(qs)), encoding="utf-8")
        os.chmod(config, 0o600)

        estado_dir = raiz / "state" / "ananta" / "editor"
        estado_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        perfil = estado_dir / "shell.json"
        if not args.boas_vindas:
            inicial = perfil_inicial(papel)
            if args.idiomas:
                inicial["city"]["name"] = "Aurora"
            perfil.write_text(
                json.dumps(inicial, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            os.chmod(perfil, 0o600)
            conferir_perfil(perfil)

        copia = raiz / "copia" / "laboratorio"
        shutil.copytree(
            LAB, copia, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )

        if args.boas_vindas:
            # Same anonymous fixture as the ordinary harness but without a shell.json.
            prefs = copia / "DesktopProfile.qml"
            code = re.sub(r"(?m)^    property var city: .*?$",
                          '    property var city: ({name:"Cidade",lat:0,lon:0})', prefs.read_text())
            prefs.write_text(code.replace("property bool includeBackdrop:true", "property bool includeBackdrop:false"))
        if args.atalhos or args.lancador or args.utilitarios or args.idiomas or args.boas_vindas or args.interacoes or args.so_interacoes or args.so_estilos or args.miniaturas or args.so_ferramentas or args.so_concorrencia:
            instrumentar(copia, raiz, args.so_ferramentas)
            criar_preset_end4(raiz)
        if args.atalhos:
            from atalhos_jay import preparar
            from portable_fixture import stage_private_binaries
            stage_private_binaries(copia, ("qs",))
            copia = preparar(config, copia, raiz, env)
        elif args.miniaturas or args.utilitarios or args.lancador:
            ativar_miniaturas(config, copia, raiz, utilitarios=args.utilitarios, lancador=args.lancador)
        if args.lancador:
            from lancador_jay import criar_aplicativo
            criar_aplicativo(raiz)

        print("[2/5] Iniciando Jay headless…")
        jay_proc = iniciar_processo(
            [str(jay), "--config-dir", str(config_dir), "run", "--backends", "headless"],
            env, log_jay, raiz,
        )

        def achar_vo():
            try:
                soquetes = sorted(
                    item for item in (raiz / "runtime").iterdir()
                    if item.is_socket() and re.fullmatch(r"wayland-\d+", item.name)
                )
            except OSError:
                return None
            if not soquetes:
                return None
            env["WAYLAND_DISPLAY"] = soquetes[0].name
            try:
                resultado = rodar([str(jay), "randr"], env, timeout=5)
            except Falha:
                return None
            if resultado.returncode == 0 and "VO-Lab" in _ANSI.sub("", resultado.stdout):
                return soquetes[0]
            return None

        try:
            soquete = esperar("socket do Jay e VO-Lab", achar_vo, 20, jay_proc)
        except Falha:
            # This log was created here in the private headless fixture.
            print(_cauda(log_jay, 14), file=sys.stderr)
            for diag in (raiz/"state/jay").glob("*.txt"):
                if diag.is_file() and not diag.is_symlink():
                    print(_cauda(diag, 10), file=sys.stderr)
            if env.get("WAYLAND_DISPLAY"):
                last = rodar([str(jay), "randr"], env, timeout=2)
                print("VO-Lab:", last.returncode, last.stdout[:300], last.stderr[:300], file=sys.stderr)
            raise
        conferir_exe(jay_proc.pid, jay, "Jay")
        resultado = rodar([str(jay), "pid"], env, timeout=5)
        if resultado.returncode != 0:
            raise Falha(f"jay pid falhou: {(resultado.stderr or resultado.stdout).strip()}")
        casamento = re.search(r"\d+", resultado.stdout)
        if not casamento:
            raise Falha(f"jay pid devolveu algo inesperado: {resultado.stdout!r}")
        conferir_exe(int(casamento.group()), jay, "Jay (jay pid)")
        print(f"    socket: {soquete.name}")

        largura, altura = tamanhos[0]
        mudar_modo(env, jay, largura, altura)

        print("[3/5] Iniciando Quickshell…")
        if args.bandeja:
            from bandeja_jay import verify
            verify(raiz, copia, env, qs, jay, jay_proc)
            return 0
        if args.editor:
            from validar_editor import verify
            verify(raiz,copia,env)
            return 0
        if args.atalhos or args.miniaturas or args.utilitarios or args.lancador:
            # Jay launches this particular QS over a tagged socket. The live
            # process is watched through its private compositor, never killed by PID.
            def localizar():
                result = rodar([str(qs), "-p", str(copia), "list", "-aj"], env)
                if not result.stdout.strip().startswith("["):
                    return None
                for item in json.loads(result.stdout):
                    if Path(item["config_path"]) == copia / "shell.qml":
                        return int(item["pid"])
                return None
            try:
                pid = esperar("shell de teste com tag", localizar, 9, jay_proc)
            except Falha:
                # A compilation error can make QS disappear before IPC starts.
                # Only inspect the tagged client's own private startup log.
                logs = list((raiz / "runtime" / "quickshell" / "by-id").glob("*/log.log"))
                if len(logs) == 1 and logs[0].resolve().is_relative_to(raiz):
                    log_qs = logs[0]
                else:
                    log_qs = log_jay
                raise
            conferir_exe(pid, qs, "Quickshell do teste")
            logs = list((raiz / "runtime" / "quickshell" / "by-id").glob("*/log.log"))
            if len(logs) != 1 or not logs[0].resolve().is_relative_to(raiz):
                raise Falha("não identifiquei o log privado da shell")
            log_qs = logs[0]
            monitor = jay_proc
        else:
            qs_proc = iniciar_processo([str(qs), "--no-color", "-p", str(copia)], env, log_qs, raiz)
            pid = qs_proc.pid
            monitor = qs_proc

        def pronto():
            if args.atalhos and "Failed to load configuration" in _cauda(log_qs):
                raise Falha("a cópia da shell falhou ao iniciar",permanente=True)
            dados = ipc_json(env, qs, pid, "shell", "estado")
            if dados.get("error"):
                raise Falha(f"Quickshell relata erro: {dados['error']}", permanente=True)
            if dados.get("ready") is True and dados.get("screen") == "VO-Lab":
                return dados
            return None

        estado = esperar("Quickshell ficar pronto", pronto, 30, monitor)
        conferir_estado_base(estado)
        if not args.boas_vindas:
            if estado.get("page") != "" or estado.get("expanded") is not False:
                raise Falha("Quickshell iniciou com uma sobreposição aberta")
            conferir_perfil(perfil)

        tem_matugen = shutil.which("matugen", path=env.get("PATH")) is not None
        if not tem_matugen:
            print("[aviso] matugen ausente; a paleta padrão será aceita")
        conferir_paleta(env, qs, pid, monitor, papel, tem_matugen)

        print("[4/5] Verificando páginas e campos…")
        for indice, tamanho in enumerate(tamanhos):
            if indice:
                mudar_modo(env, jay, *tamanho)
            if args.atalhos:
                from atalhos_jay import verificar
                verificar(env, qs, pid, monitor, jay, capturas, raiz, config)
                continue
            if args.lancador:
                from lancador_jay import verificar_lancador
                verificar_lancador(env, qs, pid, monitor, jay, capturas, tamanho, raiz, perfil)
                continue
            if args.utilitarios:
                from utilitarios_jay import verificar_utilitarios
                verificar_utilitarios(env, qs, pid, monitor, jay, capturas, tamanho, raiz, perfil)
                continue
            if args.idiomas or args.boas_vindas:
                verificar = verificar_idiomas if args.idiomas else verificar_boas_vindas
                verificar(env, qs, pid, monitor, jay, capturas, tamanho, perfil)
                conferir_log(log_qs)
                encerrar_processo(qs_proc)
                log_qs = raiz / "qs-reinicio.log"
                qs_proc = iniciar_processo([str(qs), "--no-color", "-p", str(copia)], env, log_qs, raiz)
                pid = qs_proc.pid
                esperar("perfil reaberto", pronto, 15, qs_proc)
                esperar("primeira abertura já vista", lambda: ipc_json(
                    env, qs, pid, "laboratorio", "estado")["startupChecked"], 5, qs_proc)
                if ipc_json(env, qs, pid, "shell", "estado")["page"]:
                    raise Falha("apresentação abriu novamente ao reiniciar o perfil")
                if args.idiomas:
                    verificar_idiomas(env, qs, pid, qs_proc, jay, capturas, tamanho, perfil, reinicio=True)
                print("    [ok] reinício sem apresentação duplicada")
                break
            if args.medir:
                medir_sessao(env, qs, pid, monitor)
                break
            if args.so_concorrencia:
                break
            if args.so_ferramentas:
                verificar_estilos(env, qs, pid, monitor, jay, capturas, tamanho, False, True)
                continue
            if not (args.so_interacoes or args.so_estilos):
                executar_suite(env, qs, pid, monitor, jay, tamanho, capturas)
            if args.interacoes or args.so_interacoes:
                verificar_fluxos(env, qs, pid, monitor, jay, capturas, tamanho)
            if args.interacoes or args.so_estilos or args.miniaturas:
                verificar_estilos(env, qs, pid, monitor, jay, capturas, tamanho, args.miniaturas)
        if not (args.atalhos or args.lancador or args.utilitarios or args.idiomas or args.boas_vindas or args.medir or args.so_interacoes or args.so_estilos or args.so_ferramentas or args.so_concorrencia):
            verificar_dinamico_e_perfis(env, qs, pid, monitor, jay, capturas)

        if args.so_concorrencia or args.interacoes:
            verificar_concorrencia(env, qs, pid, monitor, raiz, copia, perfil)

        print("[5/5] Conferindo o log do Quickshell…")
        if qs_proc is not None and qs_proc.poll() is not None:
            raise Falha(
                f"Quickshell terminou (código {qs_proc.returncode})\n{_cauda(log_qs)}"
            )
        if jay_proc.poll() is not None:
            raise Falha(
                f"Jay terminou (código {jay_proc.returncode})\n{_cauda(log_jay)}"
            )
        time.sleep(0.3)
        conferir_log(log_qs)

        if capturas is not None:
            print(f"[ok] capturas em {capturas}")
        print("[ok] smoke test concluído")
        return 0
    except Falha as exc:
        print(f"[erro] {exc}", file=sys.stderr)
        cauda = _cauda(log_qs)
        if cauda:
            print("--- últimas linhas do Quickshell ---", file=sys.stderr)
            print(cauda, file=sys.stderr)
        return 1
    except Exception:  # pragma: no cover - erro inesperado
        traceback.print_exc()
        return 1
    finally:
        encerrar_processo(qs_proc)
        if jay_proc is not None and jay_proc.poll() is None:
            try:
                rodar([str(jay), "quit"], env, timeout=4)
            except Falha:
                pass
        encerrar_processo(jay_proc)


def main(argv=None) -> int:
    args = criar_parser().parse_args(argv)
    if args.bandeja and (args.editor or args.atalhos or args.tamanho != "1920x1080" or args.pequeno or
                         args.lancador or args.utilitarios or args.idiomas or args.boas_vindas or args.medir or
                         args.miniaturas or args.interacoes or args.so_interacoes or args.so_estilos or
                         args.so_ferramentas or args.so_concorrencia):
        print("Use --bandeja em 1920x1080 sem outra suíte.", file=sys.stderr)
        return 2
    if args.editor and (args.atalhos or args.tamanho != "1920x1080" or args.pequeno or args.lancador or
                        args.utilitarios or args.idiomas or args.boas_vindas or args.medir or args.miniaturas or
                        args.interacoes or args.so_interacoes or args.so_estilos or args.so_ferramentas or args.so_concorrencia):
        print("Use --editor em 1920x1080 sem outra suíte.", file=sys.stderr)
        return 2
    if args.atalhos and (args.tamanho != "1920x1080" or args.pequeno or args.lancador or args.utilitarios or
                         args.idiomas or args.boas_vindas or args.medir or args.miniaturas or args.interacoes or
                         args.so_interacoes or args.so_estilos or args.so_ferramentas or args.so_concorrencia):
        print("Use --atalhos em 1920x1080 sem outra suíte.", file=sys.stderr)
        return 2
    if args.lancador and (args.pequeno or args.utilitarios or args.idiomas or args.boas_vindas or args.medir or
                         args.miniaturas or args.interacoes or args.so_interacoes or args.so_estilos or
                         args.so_ferramentas or args.so_concorrencia):
        print("Use --lancador separadamente por resolução.", file=sys.stderr)
        return 2
    if args.utilitarios and (args.idiomas or args.boas_vindas or args.medir or args.miniaturas or
                             args.interacoes or args.so_interacoes or args.so_estilos or
                             args.so_ferramentas or args.so_concorrencia):
        print("Use --utilitarios sem outra suíte.", file=sys.stderr)
        return 2
    if args.idiomas and (args.boas_vindas or args.pequeno or args.medir or args.miniaturas or
                         args.interacoes or args.so_interacoes or args.so_estilos or
                         args.so_ferramentas or args.so_concorrencia):
        print("Use --idiomas sem outra suíte.", file=sys.stderr)
        return 2
    if args.boas_vindas and (args.pequeno or args.medir or args.miniaturas or args.interacoes or
                             args.so_interacoes or args.so_estilos or args.so_ferramentas or args.so_concorrencia):
        print("Use --boas-vindas sem outra suíte.", file=sys.stderr)
        return 2
    if args.medir and (not args.miniaturas or args.tamanho != "1920x1080" or args.capturas or
                       args.pequeno or args.interacoes or args.so_interacoes or args.so_estilos or
                       args.so_ferramentas or args.so_concorrencia):
        print("Use --medir --miniaturas em 1920x1080 sem outra suíte ou gravação.", file=sys.stderr)
        return 2
    if os.environ.get("VALIDAR_JAY_INTERNO") == "1":
        try:
            return executar_interno(args)
        except KeyboardInterrupt:
            return 130
    try:
        return executar_externo(args)
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
