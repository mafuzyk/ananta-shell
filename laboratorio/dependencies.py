#!/usr/bin/env python3
"""Diagnóstico local de dependências da Ananta Shell.

Somente leitura: consulta metadados de arquivos e o resolvedor confiável de
binários (binaries.py). Não executa programas, não acessa D-Bus, sockets,
rede, sessões ou configurações pessoais.

CLI:
    python3 -ISB laboratorio/dependencies.py [--backend hyprland] [--json]

Códigos de saída:
    0  todos os requisitos essenciais do backend estão presentes
    1  falta algum requisito essencial
    2  argumentos inválidos
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import os
from pathlib import Path
import stat
import sys

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import binaries

VERSION = 1
COMPOSITOR_BIN = {"hyprland": "Hyprland", "niri": "niri", "mangowc": "mango", "labwc": "labwc"}
BACKENDS = tuple(COMPOSITOR_BIN)
MIN_PYTHON = (3, 11)
DEFAULT_DATA_DIRS = "/usr/local/share:/usr/share"
NATIVE_SOURCES = (
    "display_gamma.c",
    "clipboard_agent.c",
    "protocols/wlr-gamma-control-unstable-v1.xml",
)
UPDATE_MANAGERS = ("pacman", "apt", "dnf", "dnf5", "moss", "zypper", "apk", "xbps-install")

_SESSION_PORTAL_PATHS = (
    "/usr/lib/xdg-desktop-portal",
    "/usr/libexec/xdg-desktop-portal",
    "/usr/lib/xdg-desktop-portal-hyprland",
    "/usr/libexec/xdg-desktop-portal-hyprland",
)
_POLKIT_AGENT_PATHS = (
    "/usr/lib/polkit-kde-authentication-agent-1",
    "/usr/lib/kf6/polkit-kde-authentication-agent-1",
    "/usr/libexec/kf6/polkit-kde-authentication-agent-1",
    "/usr/lib/x86_64-linux-gnu/libexec/polkit-kde-authentication-agent-1",
    "/usr/lib/hyprpolkitagent",
    "/usr/libexec/hyprpolkitagent",
)
_KWALLET_INIT_PATHS = (
    "/usr/lib/kf6/pam_kwallet_init",
    "/usr/lib/pam_kwallet_init",
    "/usr/libexec/kf6/pam_kwallet_init",
    "/usr/libexec/pam_kwallet_init",
    "/usr/lib/x86_64-linux-gnu/libexec/pam_kwallet_init",
)

FEATURE_ORDER = (
    "interface", "captura", "gravacao", "video", "audio", "ajudantes",
    "telas", "apps", "cores", "clima", "relogio",
    "bloqueio", "compartilhamento", "atualizacoes", "supervisor", "sessao",
)
FEATURE_LABELS = {
    "interface": "Interface e módulos Qt/Quickshell",
    "captura": "Captura de tela",
    "gravacao": "Gravação de tela",
    "video": "Papel de parede em vídeo",
    "audio": "Som e mixer",
    "ajudantes": "Ajudantes nativos (compilação)",
    "telas": "Brilho, gamma e luz noturna",
    "apps": "Aplicativos e ícones",
    "cores": "Cores dinâmicas",
    "clima": "Previsão do tempo",
    "relogio": "Relógio e fuso horário",
    "bloqueio": "Autenticação da tela de bloqueio",
    "compartilhamento": "QR code",
    "atualizacoes": "Atualizações",
    "supervisor": "Supervisor em escopo systemd",
    "sessao": "Serviços de sessão e área de trabalho",
}


@dataclasses.dataclass(frozen=True)
class _Found:
    status: str
    path: str = ""
    detail: str = ""


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def _ok(path="", detail="") -> _Found:
    return _Found("ok", path, detail)


def _missing(detail="") -> _Found:
    return _Found("missing", "", detail)


def _unknown(detail="") -> _Found:
    return _Found("unknown", "", detail)


def _regular_file(path: Path) -> bool:
    try:
        return stat.S_ISREG(path.lstat().st_mode)
    except OSError:
        return False


def _is_dir(path: Path) -> bool:
    try:
        return stat.S_ISDIR(path.stat().st_mode)
    except OSError:
        return False


def _python() -> _Found:
    version = tuple(sys.version_info[:3])
    label = "%d.%d.%d" % version
    if version < MIN_PYTHON:
        return _missing("Python %s; requer 3.11 ou posterior" % label)
    return _ok(str(Path(sys.executable)) if sys.executable else "", "Python " + label)


def _bundled(project_dir: Path, relative: str) -> _Found:
    path = project_dir / relative
    return _ok(str(path)) if _regular_file(path) else _missing("ausente: " + relative)


def _sources(project_dir: Path) -> _Found:
    absent = [name for name in NATIVE_SOURCES if not _regular_file(project_dir / name)]
    if absent:
        return _missing("faltam: " + ", ".join(absent))
    return _ok(str(project_dir))


def _directory(candidates) -> _Found:
    for path in candidates:
        if _is_dir(path):
            return _ok(str(path))
    return _missing()


def _system_data_dirs(env):
    raw = env.get("XDG_DATA_DIRS") or DEFAULT_DATA_DIRS
    result = []
    for item in raw.split(":"):
        if item and item.startswith("/") and "\x00" not in item:
            path = Path(item)
            if path not in result:
                result.append(path)
    return result


def _trusted_exec_paths(names, extra_paths, *, roots, trusted_uid) -> _Found:
    roots = tuple(roots)
    for name in names:
        path = binaries.resolve(name, roots=roots, trusted_uid=trusted_uid)
        if path:
            return _ok(path)
    if roots == tuple(binaries.DEFAULT_ROOTS):
        for raw in extra_paths:
            if not isinstance(raw, str) or not raw or "\0" in raw:
                continue
            p = Path(raw)
            if not p.is_absolute():
                continue
            try:
                info = p.lstat()
                resolved = p.resolve(strict=True)
            except OSError:
                continue
            if (
                resolved != p
                or not stat.S_ISREG(info.st_mode)
                or info.st_uid != trusted_uid
                or (info.st_mode & 0o022)
                or not os.access(p, os.X_OK)
            ):
                continue
            return _ok(str(p))
    return _missing()


def _entry(rid, group, essential, kind, name, found: _Found, effect, detail=""):
    notes = " ".join(part for part in (found.detail, detail) if part)
    return {
        "id": rid,
        "group": group,
        "essential": bool(essential),
        "kind": kind,
        "name": name,
        "status": found.status,
        "path": found.path,
        "effect": effect,
        "detail": notes,
    }


def check(backend="hyprland", *, env=None, roots=None, trusted_uid=0,
          project_dir=None, data_dirs=None):
    """Return a read-only dependency report for one backend."""
    if backend not in BACKENDS:
        raise ValueError("backend desconhecido: %r" % (backend,))
    env = os.environ if env is None else env
    roots = binaries.DEFAULT_ROOTS if roots is None else roots
    project_dir = HERE if project_dir is None else Path(project_dir)
    if data_dirs is None:
        data_dirs = _system_data_dirs(env)
    data_dirs = [Path(item) for item in data_dirs]

    def binary(name):
        path = binaries.resolve(name, roots=roots, trusted_uid=trusted_uid)
        return _ok(path) if path else _missing()

    records = []
    add = records.append

    add(_entry("python", "base", True, "python", "Python 3.11+", _python(),
               "Os auxiliares Python e o perfil TOML não funcionam em versão anterior a 3.11."))
    add(_entry("tomlkit", "base", True, "bundled", "tomlkit (embutido)",
               _bundled(project_dir, "vendor/tomlkit/__init__.py"),
               "Perfis, atalhos e o editor não conseguem ler ou gravar o perfil TOML; o pacote está incompleto.",
               "biblioteca em laboratorio/vendor/tomlkit"))
    add(_entry("qs", "base", True, "executable", "Quickshell (qs)", binary("qs"),
               "A interface da Ananta não inicia."))

    executable = COMPOSITOR_BIN[backend]
    locker = "hyprlock" if backend == "hyprland" else "swaylock"
    path = binaries.resolve(executable, roots=roots, trusted_uid=trusted_uid)
    if not path:
        candidate = env.get("ANANTA_COMPOSITOR_EXE", "")
        if isinstance(candidate, str) and candidate and binaries.is_trusted(
                candidate, executable, roots=roots, trusted_uid=trusted_uid):
            path = candidate
    found = _ok(path) if path else _missing()
    base = (
        (executable, executable, f"A sessão diária no backend {executable} não inicia.", found),
        ("busctl", "busctl", "A conferência dos serviços, da sessão, do bloqueio e das ações de energia falha.", binary("busctl")),
        ("systemctl", "systemctl", "Os serviços de usuário não podem ser conferidos.", binary("systemctl")),
        ("loginctl", "loginctl", "O bloqueio não confirma a sessão local; a sessão diária recusa iniciar.", binary("loginctl")),
        (locker, locker, "O bloqueador externo fica indisponível.", binary(locker)),
        ("systemd-inhibit", "systemd-inhibit",
         "Sem PyGObject, o monitor do logind não inibe a suspensão; o bloqueio da sessão diária não inicia.",
         binary("systemd-inhibit")),
    )
    for rid, name, effect, found_item in base:
        detail = ("Alternativa opcional: PyGObject (gi.repository.Gio/GLib), não verificada sem importar."
                  if rid == "systemd-inhibit" else "")
        add(_entry(rid, "base", True, "executable", name, found_item, effect, detail))

    add(_entry("qt-quick", "interface", False, "module", "QtQuick e módulos Qt QML",
               _unknown("QtQuick, Controls, Layouts, Shapes, Effects e QtQml; exige executar a interface, "
                        "não é presumido por existir qs nem ausente por plugin embutido."),
               "Sem os módulos Qt necessários, a interface não carrega."))
    add(_entry("quickshell-core", "interface", False, "module", "Módulos Quickshell da interface",
               _unknown("Quickshell, Io, Wayland, Notifications, SystemTray e Mpris; exige teste em sessão."),
               "A interface e os serviços da shell não carregam."))
    module = "Quickshell.Hyprland / WindowManager" if backend == "hyprland" else "Quickshell.Wayland / ToplevelManager"
    add(_entry("quickshell-" + backend, "interface", False, "module", module,
               _unknown("Módulo QML do Quickshell; disponibilidade não presumida por existir o binário qs "
                        "nem descartada por ser plugin embutido."),
               "A integração de janelas e espaços na interface falha."))

    add(_entry("grim", "captura", False, "executable", "Grim", binary("grim"),
               "Capturas via screencopy ficam indisponíveis."))
    add(_entry("wl-copy", "captura", False, "executable", "wl-copy", binary("wl-copy"),
               "Copiar imagens para a área de transferência e o histórico de imagens ficam indisponíveis; salvar arquivos continua."))
    magick_path = (binaries.resolve("magick", roots=roots, trusted_uid=trusted_uid)
                   or binaries.resolve("convert", roots=roots, trusted_uid=trusted_uid))
    add(_entry("magick", "captura", False, "executable", "ImageMagick (magick/convert)",
               _ok(magick_path) if magick_path else _missing(),
               "A captura fica restrita a PNG; JPG e WebP não são convertidos."))
    add(_entry("libcairo", "captura", False, "library", "libcairo.so.2",
               _unknown("Biblioteca dinâmica carregada por capture_ink.py em ctypes; não é carregada nem testada por este diagnóstico."),
               "O recorte no quadro congelado e a edição com marcações falham."))
    add(_entry("ffmpeg-libwebp", "captura", False, "capability", "FFmpeg com codec libwebp",
               _unknown("Capacidade do FFmpeg; exige executar ffmpeg para confirmar, o que este diagnóstico não faz."),
               "A conversão de capturas para WebP e o histórico de imagens WebP ficam indisponíveis."))

    add(_entry("wf-recorder", "gravacao", False, "executable", "wf-recorder", binary("wf-recorder"),
               "A gravação de tela pelo painel e pelo atalho fica indisponível."))

    add(_entry("ffmpeg", "video", False, "executable", "FFmpeg (ffmpeg)", binary("ffmpeg"),
               "O preparo de vídeos incompatíveis e a conversão de imagens ficam indisponíveis; "
               "MP4/M4V compatíveis ainda podem tocar direto."))
    add(_entry("ffprobe", "video", False, "executable", "FFprobe (ffprobe)", binary("ffprobe"),
               "A leitura de duração e faixas de vídeo e o histórico de imagens ficam indisponíveis; "
               "MP4/M4V pequenos ainda podem tocar direto."))
    add(_entry("ffmpeg-libx264", "video", False, "capability", "FFmpeg com codec libx264 e AAC",
               _unknown("Capacidades do FFmpeg; exigem executar ffmpeg para confirmar, o que este diagnóstico não faz."),
               "O preparo em CPU de vídeos incompatíveis não converte; a Ananta tenta tocar o arquivo original."))
    add(_entry("qt-multimedia", "video", False, "module", "Qt Multimedia",
               _unknown("Módulo Qt carregado pelo Quickshell; não é presumido disponível por existir qs nem ausente "
                        "por ser plugin embutido; exige teste em sessão."),
               "O vídeo e o som do papel de parede não iniciam."))

    add(_entry("pw-play", "audio", False, "executable", "pw-play", binary("pw-play"),
               "Os efeitos sonoros da sessão ficam indisponíveis; o restante da shell continua."))
    add(_entry("quickshell-pipewire", "audio", False, "module", "Quickshell.Services.Pipewire",
               _unknown("Módulo QML do Quickshell e serviço PipeWire em execução; exige teste em sessão."),
               "O mixer, as rotas e os volumes do PipeWire ficam indisponíveis."))

    add(_entry("cc", "ajudantes", False, "executable", "Compilador C (cc)", binary("cc"),
               "Os auxiliares nativos (gamma e área de transferência) não podem ser compilados; "
               "os recursos correspondentes ficam indisponíveis."))
    add(_entry("pkg-config", "ajudantes", False, "executable", "pkg-config", binary("pkg-config"),
               "Os auxiliares nativos não podem ser compilados; os recursos correspondentes ficam indisponíveis."))
    add(_entry("wayland-scanner", "ajudantes", False, "executable", "wayland-scanner", binary("wayland-scanner"),
               "Sem gerar os cabeçalhos dos protocolos Wayland, os auxiliares nativos não compilam."))
    add(_entry("wayland-client", "ajudantes", False, "library", "wayland-client (pkg-config)",
               _unknown("Resolvido por pkg-config wayland-client na compilação; o diagnóstico não executa pkg-config."),
               "Sem os cabeçalhos e a biblioteca wayland-client, os auxiliares nativos não compilam."))
    add(_entry("wayland-protocols", "ajudantes", False, "protocol", "wayland-protocols (XMLs staging)",
               _unknown("Resolvido por pkg-config wayland-protocols na compilação; não verificado sem executar programas."),
               "Sem os XMLs de ext-data-control, a captura e a área de transferência não compilam."))
    add(_entry("native-sources", "ajudantes", False, "bundled", "Fontes e protocolo dos auxiliares nativos",
               _sources(project_dir),
               "O pacote está incompleto: faltam fontes C ou o protocolo incluído de um auxiliar nativo."))

    add(_entry("ddcutil", "telas", False, "executable", "ddcutil", binary("ddcutil"),
               "O brilho DDC/CI de monitores externos fica indisponível; gamma e brilho interno continuam."))
    add(_entry("brightnessctl", "telas", False, "executable", "brightnessctl", binary("brightnessctl"),
               "O brilho interno depende apenas de sysfs gravável; onde sysfs não permitir ajuste, o brilho do painel fica indisponível."))

    entries_dirs = [item / "applications" for item in data_dirs]
    icon_dirs = [item / sub for item in data_dirs for sub in ("icons", "pixmaps")]
    add(_entry("desktop-entries", "apps", False, "directory", "Entradas .desktop do sistema",
               _directory(entries_dirs),
               "O lançador não lista os aplicativos instalados; as ações internas continuam.",
               "Apenas existência de diretórios do sistema; nenhum arquivo pessoal é lido."))
    add(_entry("icon-themes", "apps", False, "directory", "Temas de ícones do sistema",
               _directory(icon_dirs),
               "Os aplicativos usam glifos genéricos no lugar dos ícones.",
               "Apenas diretórios do sistema; temas do usuário não são inspecionados."))
    add(_entry("ffmpeg-librsvg", "apps", False, "capability", "FFmpeg com codec librsvg",
               _unknown("Capacidade do FFmpeg; exige executar ffmpeg para confirmar, o que este diagnóstico não faz."),
               "A conversão de ícone SVG para PNG ao escolher um ícone do lançador fica indisponível."))
    add(_entry("xdg-open", "apps", False, "executable", "xdg-open", binary("xdg-open"),
               "O atalho da lixeira no desktop não abre o gerenciador padrão."))

    add(_entry("matugen", "cores", False, "executable", "Matugen", binary("matugen"),
               "As cores dinâmicas extraídas do papel de parede ficam indisponíveis; paletas manuais continuam.",
               "O QML chama matugen pelo PATH; aqui só raízes confiáveis contam."))
    add(_entry("curl", "clima", False, "executable", "curl", binary("curl"),
               "A previsão do tempo não é buscada; o widget mostra indisponibilidade.",
               "O QML usa ANANTA_CURL ou curl do PATH; aqui só raízes confiáveis contam."))
    add(_entry("timedatectl", "relogio", False, "executable", "timedatectl", binary("timedatectl"),
               "Ajustar fuso horário, NTP e hora do sistema fica indisponível; o relógio local continua."))

    add(_entry("quickshell-pam", "bloqueio", False, "module", "Quickshell.Services.Pam",
               _unknown("Módulo QML do Quickshell e configuração PAM do sistema; não presumido por existir qs; exige teste em sessão."),
               "A autenticação PAM da tela de bloqueio própria fica indisponível."))
    add(_entry("qrencode", "compartilhamento", False, "executable", "qrencode", binary("qrencode"),
               "O compartilhamento por QR code fica indisponível."))

    managers = []
    for name in UPDATE_MANAGERS:
        found_path = binaries.resolve(name, roots=roots, trusted_uid=trusted_uid)
        if found_path:
            managers.append((name, found_path))
    if managers:
        update = _ok(managers[0][1], "encontrados: " + ", ".join(name for name, _ in managers))
    else:
        update = _missing()
    add(_entry("git", "atualizacoes", False, "executable", "Git", binary("git"),
               "A verificação e o download de versões da Ananta pelos Ajustes ficam indisponíveis."))
    add(_entry("update-manager", "atualizacoes", False, "executable",
               "Gerenciador de pacotes local (pacman, apt, dnf, dnf5, moss, zypper, apk ou xbps-install)",
               update, "A lista local de atualizações fica vazia; a shell continua."))

    add(_entry("systemd-run", "supervisor", False, "executable", "systemd-run", binary("systemd-run"),
               "O supervisor roda fora de um escopo systemd próprio, sem o isolamento padrão em .scope.",
               "Opcional: usado quando o socket do systemd do usuário está disponível."))

    add(_entry("xdg-desktop-portal", "sessao", False, "executable", "xdg-desktop-portal",
               _trusted_exec_paths(
                   ("xdg-desktop-portal",),
                   tuple(p for p in _SESSION_PORTAL_PATHS
                         if Path(p).name == "xdg-desktop-portal"),
                   roots=roots, trusted_uid=trusted_uid,
               ),
               "Captura de tela e diálogos do portal Wayland ficam indisponíveis nos aplicativos.",
               "Também procurado em /usr/lib e /usr/libexec quando as raízes padrão são usadas."))
    portal = "xdg-desktop-portal-" + {"hyprland":"hyprland", "niri":"gnome"}.get(backend,"wlr")
    add(_entry(portal, "sessao", False, "executable", portal,
               _trusted_exec_paths(
                   (portal,), tuple(str(Path(p).with_name(portal)) for p in _SESSION_PORTAL_PATHS
                                   if Path(p).name == "xdg-desktop-portal-hyprland"),
                   roots=roots, trusted_uid=trusted_uid,
               ),
               "O portal do compositor fica indisponível; capturas e compartilhamento de tela podem falhar.",
               "Também procurado em /usr/lib e /usr/libexec quando as raízes padrão são usadas."))
    add(_entry("xdg-user-dirs-update", "sessao", False, "executable", "xdg-user-dirs-update",
               binary("xdg-user-dirs-update"),
               "As pastas pessoais padrão (Downloads, Documentos etc.) não são inicializadas automaticamente."))
    add(_entry("xdg-mime", "sessao", False, "executable", "xdg-mime", binary("xdg-mime"),
               "A escolha de aplicativos padrão por tipo de arquivo fica indisponível."))
    add(_entry("polkit-agent", "sessao", False, "executable",
               "Agente Polkit (polkit-kde-authentication-agent-1 ou hyprpolkitagent)",
               _trusted_exec_paths(
                   ("polkit-kde-authentication-agent-1", "hyprpolkitagent"),
                   _POLKIT_AGENT_PATHS,
                   roots=roots, trusted_uid=trusted_uid,
               ),
               "Os aplicativos não conseguem pedir autorização administrativa na sessão gráfica."))
    add(_entry("kwallet-pam", "sessao", False, "executable",
               "KWallet PAM (pam_kwallet_init)",
               _trusted_exec_paths(
                   ("pam_kwallet_init",),
                   _KWALLET_INIT_PATHS,
                   roots=roots, trusted_uid=trusted_uid,
               ),
               "O KWallet pode não abrir automaticamente no login; segredos pedem desbloqueio manual."))

    essential_missing = [item["id"] for item in records
                         if item["essential"] and item["status"] != "ok"]
    counts = {name: sum(item["status"] == name for item in records)
              for name in ("ok", "missing", "unknown")}
    return {
        "version": VERSION,
        "backend": backend,
        "ok": not essential_missing,
        "missingEssential": essential_missing,
        "counts": counts,
        "requirements": records,
    }


def _format_requirement(item) -> list[str]:
    marks = {"ok": "[ok]   ", "missing": "[falta]", "unknown": "[?]    "}
    line = "  %s %s" % (marks[item["status"]], item["name"])
    if item["status"] == "ok":
        if item["path"]:
            line += " — " + item["path"]
    elif item["status"] == "missing":
        line += " — ausente"
    else:
        line += " — não verificável offline"
    if item["detail"]:
        line += " (" + item["detail"] + ")"
    return [line, "          Ausência: " + item["effect"]]


def render_text(report) -> str:
    lines = ["Ananta · dependências locais (backend %s)" % report["backend"]]
    base = [item for item in report["requirements"] if item["group"] == "base"]
    lines += ["", "Base (essenciais)"]
    for item in base:
        lines += _format_requirement(item)
    for group in FEATURE_ORDER:
        items = [item for item in report["requirements"] if item["group"] == group]
        if not items:
            continue
        lines += ["", "%s (opcional)" % FEATURE_LABELS.get(group, group)]
        for item in items:
            lines += _format_requirement(item)
    lines.append("")
    if report["ok"]:
        lines.append("Resultado: requisitos essenciais presentes.")
    else:
        lines.append("Resultado: faltam requisitos essenciais: " +
                     ", ".join(report["missingEssential"]))
    lines.append("Itens [?] não são presumidos disponíveis nem ausentes; exigem teste em sessão ou compilação.")
    if report["backend"] != "hyprland":
        name = report["backend"]
        lines.extend(["", f"Configuração: ./install --compositor {name} --repair",
                      f"Manutenção: ananta-{name} status, update, rollback, repair, disable, uninstall"])
        return "\n".join(lines)
    lines += [
        "",
        "Configuração inicial e manutenção",
        "  Layout de teclado (ex.: ABNT2): ananta-hyprland settings -> Hyprland -> Teclado "
        "(ou ./install --keyboard br-abnt2)",
        "  Apps padrões (XDG): ananta-hyprland settings -> Hyprland -> Apps padrões",
        "  Serviços de sessão (portal Wayland, Polkit, KWallet): confira o grupo "
        "Serviços de sessão e área de trabalho acima (opcional: ./install --no-session-services)",
        "  Manutenção: ananta-hyprland update, rollback, repair, uninstall",
    ]
    return "\n".join(lines) + "\n"


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="dependencies.py",
        description="Diagnóstico local de dependências da Ananta Shell (somente leitura).",
    )
    parser.add_argument("--backend", choices=BACKENDS, default="hyprland",
                        help="backend verificado (padrão: hyprland)")
    parser.add_argument("--json", action="store_true", help="imprime o relatório em JSON")
    return parser


def main(argv=None) -> int:
    parser = _parser()
    try:
        args = parser.parse_args(argv)
    except ValueError as error:
        parser.print_usage(sys.stderr)
        print("%s: erro: %s" % (parser.prog, error), file=sys.stderr)
        return 2
    report = check(args.backend)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        sys.stdout.write(render_text(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
