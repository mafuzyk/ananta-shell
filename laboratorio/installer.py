"""Ananta's terminal installer. Uses only the Python standard library."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import select
import signal
import sys
import termios
import textwrap
import tty

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import installer_i18n as i18n
from installer_i18n import tr
import install_packages as packages
from install_packages import FEATURES, DEFAULT, InstallError, command_text
import daily_install
import user_install

VERSION = (HERE.parent / "VERSION").read_text().strip()
ESC = "\x1b["
PALETTE = {
    "paper": "191822", "panel": "252333", "line": "655d79", "ink": "f4f0ff",
    "muted": "c1bbd2", "violet": "ccb4ff", "rose": "ffb4c8", "green": "9ee6cd",
    "warn": "ffce94", "selected": "241936",
}
MARK = ("▄▀▄  █▄ █  ▄▀▄  █▄ █  ▀█▀  ▄▀▄", "█▀█  █ ▀█  █▀█  █ ▀█   █   █▀█")


def _rgb(name):
    code = bytes.fromhex(PALETTE[name])
    return ";".join(map(str, code))


def _safe(value):
    return "".join(c if c.isprintable() and ord(c) < 0x3000 else "?" for c in str(value))


def _fit(value, width):
    if width < 1:
        return ""
    return value.ljust(width) if len(value) <= width else value[:width - 1] + "…"


def _package_lines(names, width):
    """Keep package names intact and separators between names on the same line."""
    line = ""
    for name in names:
        joined = line + "  ·  " + name if line else name
        if line and len(joined) > width:
            yield line
            line = name
        else:
            line = joined
    if line:
        yield line


class Canvas:
    """Layout uses only single-cell glyphs. Styling never participates in wrapping."""

    def __init__(self, width, height, color):
        self.width = min(108, width)
        self.height = min(27 if width >= 80 else 24, height)
        self.color = color
        self.lines = []

    def paint(self, text, fg="ink", bg="paper", strong=False):
        if not self.color:
            return text
        return f"{ESC}0;{'1;' if strong else ''}38;2;{_rgb(fg)};48;2;{_rgb(bg)}m{text}"

    def line(self, *spans):
        s = "".join(spans)
        size = len(re.sub(r"\x1b\[[0-9;]*m", "", s))
        self.lines.append(s + self.paint(" " * (self.width - size)))

    def text(self, value, fg="ink", *, bg="paper", bold=False):
        self.line(self.paint(_fit("  " + value, self.width), fg, bg, bold))

    def blank(self):
        self.line()

    def header(self, system, review, action, picking=False):
        wide = self.width >= 68 and self.height >= 22
        if wide:
            self.blank()
            for i, name in enumerate((tr(action) + "  /  " + VERSION, system)):
                pad = self.width - len(MARK[i]) - len(name) - 4
                self.line(self.paint("  " + MARK[i], ("rose", "violet")[i], strong=True),
                          self.paint(" " * pad + name + "  ", ("ink", "muted")[i]))
            self.blank()
        else:
            self.text(f"ANANTA   /   {system}   /   {tr(action)}", "violet", bold=True)
        switch = "F2 English" if i18n.language == "pt" else "F2 Português"
        if picking:
            title = '  ' + tr('Escolha o compositor')
            self.line(self.paint(title, 'violet', strong=True),
                      self.paint(switch.rjust(self.width - len(title) - 2) + '  ', 'green', strong=True))
            self.text('─' * (self.width - 4), 'line')
            return
        first = "  01  " + tr("Recursos")
        second = "02  " + tr("Revisão")
        third = "  ──  03  " + tr(action)
        space = self.width - len(first + second + switch) - 2
        separator = "  ──  " if space >= 8 else " · "
        space -= len(separator)
        if space < len(third) + 2:
            third = ""
        self.line(self.paint(first, "green" if review else "violet", strong=not review),
                  self.paint(separator, "line"),
                  self.paint(second, "violet" if review else "muted", strong=review),
                  self.paint(third, "muted"),
                  self.paint(" " * (space - len(third)) + switch + "  ", "green", strong=True))
        self.text("─" * (self.width - 4), "line")

    def footer(self, text):
        while len(self.lines) < self.height - 1:
            self.blank()
        self.text(text, "violet", bg="panel", bold=True)


def feature_status(inv, key, compositor="hyprland"):
    items = inv.packages({key}, compositor=compositor)
    if not items or inv.os_id == "nixos":
        return ""
    if any(p in inv.unavailable for p in items):
        return tr("ver aviso")
    count = sum(p not in inv.present for p in items)
    return f"+{count}" if count else tr("pronto")


def feature_name(key, compositor):
    if key == 'base' and compositor != 'hyprland':
        return 'Ananta' if compositor == 'none' else 'Ananta + ' + packages.COMPOSITORS[compositor]['name']
    return tr(FEATURES[key][0])


def components(c, inv, selected, focus, compositor):
    key = tuple(FEATURES)[focus]
    package_list = inv.packages({key}, compositor=compositor)
    plan = inv.plan(selected, compositor=compositor)
    side = c.width >= 80 and c.height >= 19
    spacious = side and c.height >= 25
    left = c.width // 2 if side else c.width
    hint = tr(FEATURES[key][1])
    detail = []
    if c.height >= 19:
        count = tr("{n} de {total}").format(n=len(selected), total=len(FEATURES))
        c.line(c.paint("  " + _fit(tr("Escolha os recursos"), left - len(count) - 5), "ink", strong=True),
               c.paint(count + "   ", "muted"),
               c.paint("  " + feature_name(key, compositor) if side else "", "violet", strong=True))
        c.blank()
    if side:
        width = c.width - left - 5
        detail = [(line, "ink") for line in textwrap.wrap(hint, width)]
        detail.append(("", "muted"))
        if inv.os_id == "nixos":
            detail.append((tr("Módulo do NixOS"), "green"))
            if package_list:
                detail += [(line, "muted") for line in _package_lines(package_list, width)]
        elif not package_list:
            detail.append((tr("Dependências manuais"), "warn"))
        else:
            ready = sum(p in inv.present for p in package_list)
            detail.append((tr("{n} de {total} pacotes detectados").format(n=ready, total=len(package_list)),
                           "green" if ready == len(package_list) else "warn"))
            groups = (("warn", [p for p in package_list if p not in inv.present]),
                      ("muted", [p for p in package_list if p in inv.present]))
            for tone, names in groups:
                if names:
                    detail += [(line, tone) for line in _package_lines(names, width)]
    n = 0
    for index, (item, (name, _)) in enumerate(FEATURES.items()):
        active = index == focus
        fg, bg = ("selected", "violet") if active and c.color else ("ink", "panel")
        state = "◆" if item == "base" else "●" if item in selected else "○"
        label = (" › " if active else "   ") + state + "  " + feature_name(item, compositor)
        right = (tr('C  Trocar') if item == 'base' and compositor != 'none'
                 else feature_status(inv, item, compositor))
        for gap in range(2 if spacious and index < len(FEATURES) - 1 else 1):
            width = left - 5
            if gap:
                row = c.paint(" " * (width + 1))
            else:
                suffix = fg if active else "green" if right == tr("pronto") else "muted"
                row = c.paint(_fit(label, width - len(right) - 1), fg, bg, active)
                row += c.paint(" " + right + " ", suffix, bg, active)
            spans = [c.paint("  "), row]
            if side and n < len(detail):
                value, tone = detail[n]
                spans.append(c.paint("    " + value, tone, strong=tone in ("green", "warn")))
            c.line(*spans)
            n += 1
    if not side and len(c.lines) + 3 < c.height:
        c.blank()
        for line in textwrap.wrap(hint, c.width - 4)[:c.height - len(c.lines) - 3]:
            c.text(line, "muted")
    if len(c.lines) + 3 < c.height:
        c.blank()
    if len(c.lines) + 1 < c.height:
        count = len(plan["missing"])
        status = tr("1 pacote para baixar") if count == 1 else tr("{n} pacotes para baixar").format(n=count)
        if inv.os_id == "nixos":
            status = tr("NixOS usa um módulo de configuração")
        elif not plan["packages"]:
            status = tr("Instalação manual das dependências")
        elif plan["blockers"]:
            status = tr("Fora do catálogo") + "  ·  " + ", ".join(plan["blockers"])
        elif plan["unavailable"] and count == 0:
            status = tr("Indisponível") + "  ·  " + ", ".join(plan["unavailable"])
        elif count == 0:
            status = tr("Pacotes selecionados já disponíveis")
        if len(c.lines) + 3 < c.height:
            c.text("─" * (c.width - 4), "line")
        c.text(status, "warn" if plan["unavailable"] else "green", bold=True)
        if count and len(c.lines) + 1 < c.height and not plan["blockers"]:
            c.text("  ·  ".join(plan["missing"]), "muted")
    c.footer(tr("↑↓  Mover    Espaço  Alternar    Enter  Revisar    Esc  Sair") if c.width >= 62
             else tr("↑↓ Mover   Espaço Marcar   Enter →   Esc"))


def _info_value(info, *keys, default=None):
    if info is None:
        return default
    if isinstance(info, dict):
        for key in keys:
            value = info.get(key)
            if value not in (None, ""):
                return value
        return default
    for key in keys:
        value = getattr(info, key, None)
        if value not in (None, ""):
            return value
    return default


def _target_rows(target_info):
    if not target_info:
        return []
    compositor = _info_value(target_info, "compositor_name", "compositor", "compositor_id",
                             "name", "label", "display", "kind", "id")
    config = _info_value(target_info, "config", "config_file", "config_path", "target",
                         "target_file", "target_path", "file", "path", "mode")
    compositor_label = ""
    if compositor:
        value = str(compositor)
        low = value.lower()
        if low == "hyprland":
            compositor_label = "Hyprland"
        elif low in ("end4-pc", "end4_pc", "end4pc", "end4"):
            compositor_label = "end4-pC"
        elif low != "none":
            compositor_label = value
    config_label = ""
    if config:
        value = str(config)
        base = value.rstrip("/").rsplit("/", 1)[-1] if "/" in value else value
        if base.lower() in ("end4-pc", "end4_pc", "end4pc"):
            base = "end4-pC"
        config_label = base
    target_text = compositor_label
    if config_label:
        if compositor_label and compositor_label.lower() != config_label.lower():
            target_text = f"{compositor_label} · {config_label}"
        else:
            target_text = config_label
    rows = []
    if target_text:
        rows.extend([("", "ink"), (tr("Sessão detectada"), "violet"), (target_text, "ink")])
    if _info_value(target_info, "backup_supported", default=False):
        rows.append((tr("A configuração existente será salva em backup antes de qualquer alteração."), "muted"))
    count = _info_value(target_info, "preserved_shortcuts", default=0)
    try:
        count = int(count)
    except (TypeError, ValueError):
        count = 0
    if count > 0:
        key = "{n} atalho personalizado será preservado." if count == 1 else "{n} atalhos personalizados serão preservados."
        rows.append((tr(key).format(n=count), "muted"))
    return rows


def summary(plan, action, *, target_info=None, keyboard=None, enable_session_services=True, autostart=True):
    rows = [(tr("Recursos selecionados"), "violet"),
            ("  ·  ".join(feature_name(k, plan.get('compositor', 'hyprland')) for k in plan["features"]), "ink"),
            ("", "ink"), (tr("Atualizar nesta conta") if action == "Atualizar" else tr("Instalar nesta conta"), "violet"),
            (tr("Comando em ~/.local/bin/ananta-hyprland e dois atalhos no menu de aplicativos."), "muted"),
            (tr("Configura o início automático no Hyprland (use --no-autostart para pular); a sessão atual não muda."), "muted")]
    name = plan.get("compositor", "hyprland")
    if name in user_install.PORTABLE:
        rows[-2] = (tr("Comando: ~/.local/bin/ananta-{name}").format(name=name), "muted")
        rows[-1] = (tr("Configura atalhos e início automático em {name} sem reiniciar a sessão.").format(name=name), "muted")
    if not autostart or name == "none":
        rows[-1] = (tr("O início automático não será alterado."), "muted")
    if keyboard:
        rows.append((tr("Teclado: {keyboard}").format(keyboard=keyboard), "muted"))
    if not enable_session_services:
        rows.append((tr("Serviços opcionais da sessão serão pulados (--no-session-services)."), "muted"))
    rows.extend(_target_rows(target_info))
    if plan["unavailable"]:
        rows.extend([("", "ink"), (tr("Fora do catálogo local"), "warn"),
                     (", ".join(plan["unavailable"]), "warn")])
    if plan["blockers"]:
        rows.append((tr("Disponibilize os pacotes indicados e tente de novo. Nenhum pacote será instalado."), "warn"))
    elif plan["command"]:
        rows.extend([("", "ink"), (tr("O gerenciador vai pedir confirmação"), "green"), (command_text(plan), "ink")])
    elif plan["distribution"] == "NixOS":
        rows.append((tr("Use ./install --nix para gerar o módulo. Aplique-o antes de continuar."), "warn"))
    elif plan["packages"] and not plan["unavailable"]:
        rows.append((tr("Nenhum pacote para baixar."), "green"))
    elif not plan["packages"]:
        rows.append((tr("Sem gerenciador compatível. Confira as dependências com ./ananta-hyprland doctor."), "warn"))
    show_nixos = plan["distribution"] == "NixOS" and not plan["blockers"] and not plan["command"]
    show_no_manager = (plan["distribution"] != "NixOS" and not plan["blockers"]
                       and not plan["command"] and not plan["packages"])
    hints = []
    for hint in plan.get("hints") or []:
        if plan.get("os_id") == "nixos" and show_nixos:
            continue
        if plan.get("os_id") not in packages.MANAGERS and show_no_manager:
            continue
        hints.append(tr(hint))
    if hints:
        rows.append(("", "ink"))
        rows.extend((hint, "warn" if (plan["unavailable"] or plan["blockers"]) else "muted") for hint in hints)
    return rows


def compositor_menu(c, choice, target):
    automatic = compositor_option('auto')
    if c.height >= 18:
        c.blank()
        c.text(tr('Em qual sessão você quer usar a Ananta?'), bold=True)
        c.blank()
    for index, key in enumerate(packages.SUPPORTED_COMPOSITORS):
        info = packages.COMPOSITORS[key]
        active = index == choice
        label = ('› ' if active else '  ') + info['name']
        if c.width >= 68 and not target.sem_inicio:
            label = label.ljust(18) + '  ·  '.join(info['configs'])
        if key == automatic:
            label += '   ' + tr('(automático)')
        c.text(label, 'selected' if active and c.color else 'ink',
               bg='violet' if active else 'panel', bold=active)
        if c.height >= 23:
            c.blank()
    if len(c.lines) + 3 < c.height:
        c.blank()
        hint = (tr('O início automático não será alterado.') if target.sem_inicio else
                tr('O plano inclui pacotes, atalhos e início automático para a sessão escolhida.'))
        for line in textwrap.wrap(hint, c.width - 4)[:c.height - len(c.lines) - 1]:
            c.text(line, 'muted')
    c.footer(tr('↑↓  Mover   Enter  Avançar   Esc  Sair'))


def draw(width, height, inv, selected, focus, review, scroll, action, color, target=None, choice=None):
    compositor = target.compositor if target else "hyprland"
    c = Canvas(width, height, color)
    if width < 42 or height < 13:
        for row in ("Ananta", tr("Amplie para 42 × 13."), tr("Esc para sair."))[:height]:
            c.text(row, "violet")
        return c.lines, 0
    c.header(inv.name, review, action, picking=choice is not None)
    if choice is not None:
        compositor_menu(c, choice, target)
        return c.lines, 0
    maximum = 0
    if review:
        plan = inv.plan(selected, compositor=compositor)
        lines = [(line, tone) for value, tone in summary(plan, action, autostart=not target or not target.sem_inicio,
                 keyboard=target.keyboard if target else None, enable_session_services=not target or not target.sem_servicos)
                 for line in textwrap.wrap(value, c.width - 5, break_on_hyphens=False) or [""]]
        room = c.height - len(c.lines) - 2
        maximum = max(0, len(lines) - room)
        pos = min(scroll, maximum)
        for line, tone in lines[pos:pos + room]:
            c.text(line, tone)
        if maximum:
            c.text(f"↑↓  {tr('Rolar')}    {pos+1}–{min(len(lines),pos+room)} / {len(lines)}", "muted")
        if plan["blockers"]:
            c.footer(tr("←  Voltar    Esc  Sair"))
        elif pos < maximum:
            c.footer(tr("↓  Ver todo o plano    ←  Voltar    Esc"))
        else:
            c.footer("I  " + tr(action) + "    " + tr("←  Voltar    Esc  Sair"))
    else:
        components(c, inv, selected, focus, compositor)
    return c.lines, maximum


@contextmanager
def terminal():
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)

    def interrupt(*_):
        raise KeyboardInterrupt

    previous = signal.signal(signal.SIGTERM, interrupt)
    try:
        tty.setcbreak(fd)
        sys.stdout.write(ESC + "?1049h" + ESC + "?25l" + ESC + "?7l")
        sys.stdout.flush()
        yield fd
    finally:
        signal.signal(signal.SIGTERM, previous)
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        sys.stdout.write(ESC + "0m" + ESC + "?7h" + ESC + "?25h" + ESC + "?1049l")
        sys.stdout.flush()


def _key(fd):
    if not select.select([fd], [], [], .25)[0]:
        return None
    raw = os.read(fd, 1)
    if not raw or raw in (b"\x03", b"\x04"):
        return "q"
    if raw != b"\x1b":
        return raw.decode("ascii", errors="ignore").lower()
    if not select.select([fd], [], [], .045)[0]:
        return "q"
    seq = os.read(fd, 1)
    if seq not in (b"[", b"O") or not select.select([fd], [], [], .045)[0]:
        return ""
    seq += os.read(fd, 1)
    # F2 is SS3 Q on xterm, CSI 12~ on some terminals and CSI [B on the Linux console.
    while seq in (b"[1", b"[12", b"[["):
        if not select.select([fd], [], [], .045)[0]:
            return ""
        seq += os.read(fd, 1)
    return {b"OQ": "language", b"[12~": "language", b"[[B": "language",
            b"[A": "k", b"[B": "j", b"[C": "right", b"[D": "left",
            b"OA": "k", b"OB": "j", b"OC": "right", b"OD": "left"}.get(seq, "")


def choose(inv, selected, action, color, target=None):
    selected = set(selected)
    focus, review, scroll = 1, False, 0
    choices = packages.SUPPORTED_COMPOSITORS
    selectable = target is not None and target.compositor in choices
    choice = choices.index(target.compositor) if selectable else None
    with terminal() as fd:
        previous = None
        while True:
            width, height = os.get_terminal_size(fd)
            state = (width, height, focus, review, scroll, frozenset(selected), i18n.language, choice)
            if state != previous:
                lines, maximum = draw(width, height, inv, selected, focus, review, scroll, action, color, target, choice)
                scroll = min(scroll, maximum)
                x, y = max(1, (width - 108) // 2 + 1), max(1, (height - len(lines)) // 2 + 1)
                frame = "".join(f"{ESC}{y+i};{x}H{line}" for i, line in enumerate(lines))
                backdrop = f"{ESC}48;2;{_rgb('paper')}m" if color else ""
                sys.stdout.write(ESC + "0m" + backdrop + ESC + "2J" + frame + ESC + "0m")
                sys.stdout.flush()
                previous = state
            key = _key(fd)
            if key == "q":
                return None
            if key == "language":
                i18n.language = "en" if i18n.language == "pt" else "pt"
                # A different language may wrap the command onto different lines.
                scroll = 0
                continue
            if key is None or width < 42 or height < 13:
                continue
            if choice is not None:
                if key in ('j', 'k', '\t', 'c'):
                    choice = (choice + (-1 if key == 'k' else 1)) % len(choices)
                elif key in ('\r', '\n', 'right', 'l', ' '):
                    if target.compositor != choices[choice]:
                        target.compositor = choices[choice]
                        inv = packages.Inventory.scan(target.compositor)
                    choice = None
            elif review:
                if key in ("left", "h", "\x7f"):
                    review, scroll = False, 0
                elif key in ("j", "\r", "\n", " "):
                    scroll = min(maximum, scroll + (1 if key == "j" else 5))
                elif key == "k":
                    scroll = max(0, scroll - 1)
                elif key == "i" and scroll == maximum and not inv.plan(selected, compositor=target.compositor if target else "hyprland")["blockers"]:
                    return selected
            elif selectable and key in ('c', 'left', 'h', '\x7f'):
                choice = choices.index(target.compositor)
            elif key in ("j", "\t", "k"):
                focus = (focus + (-1 if key == "k" else 1)) % len(FEATURES)
            elif key == " " and focus:
                selected.symmetric_difference_update({tuple(FEATURES)[focus]})
            elif key in ("\r", "\n", "right", "l"):
                review = True


def nix_module(groups, compositor="hyprland"):
    inv = packages.Inventory("nixos", frozenset(), frozenset(), frozenset())
    names = inv.packages(groups, compositor=compositor)
    return ("{ pkgs, ... }:\n{\n  environment.systemPackages = with pkgs; [\n    "
            + "\n    ".join(names) + "\n  ];\n}")


def _post_install_autostart(source, *, repair_flag: bool, keyboard=None, enable_session_services=True, hardware=None):
    if repair_flag:
        if keyboard is None and enable_session_services is True and hardware is None:
            print(user_install.repair(os.environ))
        else:
            kwargs = {}
            if hardware is not None:
                kwargs['hardware'] = hardware
            if keyboard is not None:
                kwargs["keyboard"] = keyboard
            if not enable_session_services:
                kwargs["enable_session_services"] = False
            print(user_install.configure_session(os.environ, **kwargs))
        return
    try:
        expected = daily_install.version(source)
    except (OSError, ValueError, daily_install.Conflict):
        return
    status = daily_install.standalone_autostart_status(os.environ, expected)
    if status in ("lua", "conf", "pin"):
        reasons = {
            "lua": tr("hyprland.lua sem bloco da Ananta"),
            "conf": tr("atalho Super ausente em hyprland.conf"),
            "pin": tr("serviço apontando para versão antiga"),
        }
        print(tr("Início automático de versão anterior detectado ({reason}). Rode ~/.local/bin/ananta-hyprland repair (ou ./install --local --repair) para atualizar.").format(reason=reasons[status]))


def perform(inv, groups, command, source=user_install.ROOT, repair=False, autostart=True,
            compositor=packages.DEFAULT_COMPOSITOR, keyboard=None, enable_session_services=True):
    """The package manager owns its own transaction. Change the local pin only afterwards."""
    if compositor == "none":
        autostart = False
    if compositor in user_install.PORTABLE and (autostart or repair):
        import portable_config
        portable_config.configure(os.environ, compositor, keyboard=keyboard, dry_run=True)
    plan = inv.plan(groups) if compositor == packages.DEFAULT_COMPOSITOR else inv.plan(groups, compositor=compositor)
    steps = 4 if (autostart or repair) else 3
    print(f"  1/{steps}  " + tr("Dependências do sistema"), flush=True)
    if inv.os_id == "nixos":
        print("       " + tr("No NixOS, gere e aplique o módulo com ./install --nix antes de continuar."), flush=True)
    elif plan["command"] and not plan["blockers"]:
        print("       " + command_text(plan), flush=True)
    packages.run_packages(plan)
    print(f"  2/{steps}  " + tr("Conferindo a instalação"), flush=True)
    portable = compositor in user_install.PORTABLE
    warnings = (packages.verify_runtime(groups, compositor=compositor) if compositor != 'hyprland' else packages.verify_runtime(groups)) or []
    print(f"  3/{steps}  " + tr("Preparando os atalhos e a versão local"), flush=True)
    print(user_install.install(command, os.environ, source=source, **({"compositor": compositor} if portable else {})))
    if portable:
        if autostart or repair:
            print(f"  4/{steps}  " + tr("Configurando a sessão {name}").format(name=compositor), flush=True)
            print(user_install.configure_portable(os.environ, compositor, keyboard=keyboard,
                                                  enable_session_services=enable_session_services))
    elif autostart or repair:
        print(f"  4/{steps}  " + tr("Configurando a sessão Hyprland"), flush=True)
        kwargs = {"hardware": "display" in groups}
        if keyboard is not None:
            kwargs["keyboard"] = keyboard
        if not enable_session_services:
            kwargs["enable_session_services"] = False
        print(user_install.configure_session(os.environ, **kwargs))
    else:
        _post_install_autostart(source, repair_flag=False)
    if warnings:
        print(tr("Recursos selecionados ainda sem ferramenta detectada") + ": " + ", ".join(warnings))
    if plan["unavailable"]:
        print(tr("Recursos sem pacote disponível nesta distribuição") + ": " + ", ".join(plan["unavailable"]))
    if portable:
        print(tr("Na sessão {name}, use ~/.local/bin/ananta-{name} start ou doctor.").format(name=compositor))
        return
    if autostart or repair:
        print(tr("Entre na sessão Hyprland para usar a Ananta, ou rode ~/.local/bin/ananta-hyprland start agora."))
    else:
        print("\n" + tr("Para iniciar a Ananta no Hyprland, execute ~/.local/bin/ananta-hyprland start"))
        if daily_install.has_end4_startup(os.environ):
            print(tr("Se você já usa end4-pC, comece por ~/.local/bin/ananta-hyprland check"))
    print(tr("Próximos passos: rode ~/.local/bin/ananta-hyprland doctor; ajuste teclado/ABNT2 e aplicativos padrão em Settings; use update, rollback ou uninstall para manter a instalação."))


def language_option(value):
    if value.lower() == "auto":
        return i18n.detect()
    if not re.fullmatch(r"(en|pt)([-_][a-z]{2})?(\.[a-z0-9-]+)?", value, re.I | re.ASCII):
        raise argparse.ArgumentTypeError(tr("Escolha en, pt ou auto."))
    return i18n.normalize(value)


def compositor_option(value):
    normalized = value.strip().lower()
    if normalized == "mango":
        normalized = "mangowc"
    if normalized == "auto":
        for key in ("XDG_CURRENT_DESKTOP", "XDG_SESSION_DESKTOP", "DESKTOP_SESSION"):
            for part in os.environ.get(key, "").lower().split(":"):
                name = "mangowc" if part == "mango" else part
                if name in packages.SUPPORTED_COMPOSITORS:
                    return name
        if os.environ.get("NIRI_SOCKET") and not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
            return "niri"
        return packages.DEFAULT_COMPOSITOR
    if normalized in (*packages.SUPPORTED_COMPOSITORS, "none"):
        return normalized
    raise argparse.ArgumentTypeError(
        tr("Compositor inválido: {value}. Use auto, hyprland, none, niri, mangowc ou labwc.").format(value=value))


def keyboard_option(value):
    normalized = value.strip().lower()
    if normalized in packages.KEYBOARD_PRESETS:
        return normalized
    raise argparse.ArgumentTypeError(
        tr("Teclado inválido: {value}. Exemplos: {examples}.").format(
            value=value, examples="br-abnt2, us, pt, es"))


class InstallerHelp(argparse.HelpFormatter):
    def add_usage(self, usage, actions, groups, prefix=None):
        super().add_usage(usage, actions, groups, prefix or tr("uso: "))


class InstallerParser(argparse.ArgumentParser):
    def __init__(self, **kwargs):
        if sys.version_info >= (3, 14):
            kwargs.setdefault("color", False)
        super().__init__(prog="./install", allow_abbrev=False, add_help=False,
                         formatter_class=InstallerHelp, **kwargs)

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: {tr('erro')}: {_safe(i18n.parser_message(message))}\n")


def _parser(argv):
    # Apply each override as it is read, so even a later malformed flag uses it.
    def select_language(value):
        i18n.language = language_option(value)

    i18n.language = i18n.detect()
    lang = InstallerParser()
    lang.add_argument("--lang", "--idioma", type=select_language)
    lang.parse_known_args(argv)

    def flags(pt, en):
        # Canonical English names come first in both languages; PT aliases stay accepted.
        return (en, pt)

    parser = InstallerParser(description=tr("Instala a Ananta para a sua conta."),
                             epilog=tr("Troque o idioma com F2 sem perder a seleção.") + "\n"
                                    + tr("Comandos: install | update (aliases: instalar | atualizar). "
                                         "Exemplo: ./install --plan"))
    parser.add_argument("command", choices=("install", "update", "instalar", "atualizar"),
                        nargs="?", default="install", help=argparse.SUPPRESS)
    options = parser.add_argument_group(tr("opções"))
    options.add_argument("-h", "--help", action="help", help=tr("mostra esta ajuda e sai"))
    options.add_argument(*flags("--idioma", "--lang"), metavar="{en,pt,auto}", type=language_option,
                         help=tr("idioma do instalador (padrão: sistema)"))
    action = options.add_mutually_exclusive_group()
    action.add_argument(*flags("--plano", "--plan"), dest="plano", action="store_true",
                        help=tr("mostra as mudanças sem instalar"))
    action.add_argument("--json", action="store_true", help=tr("imprime o plano em JSON, sem instalar"))
    action.add_argument("--nix", action="store_true", help=tr("imprime o módulo de pacotes para NixOS"))
    action.add_argument(*flags("--sim", "--yes"), dest="sim", action="store_true",
                        help=tr("pula a TUI e mantém a confirmação do gerenciador"))
    options.add_argument(*flags("--brilho", "--brightness"), dest="brilho", action="store_true",
                         help=tr("habilita brilho e gama no Hyprland com --local --repair"))
    action.add_argument("--local", action="store_true",
                        help=tr("copia só a Ananta e os atalhos, sem instalar pacotes"))
    options.add_argument(*flags("--minimo", "--minimal"), dest="minimo", action="store_true",
                         help=tr("seleciona apenas os componentes básicos"))
    options.add_argument(*flags("--sem-cor", "--no-color"), dest="sem_cor", action="store_true",
                         help=tr("usa o tema monocromático"))
    options.add_argument(*flags("--origem", "--source"), dest="origem", metavar=tr("PASTA"),
                         help=tr("usa PASTA como origem ao instalar ou atualizar"))
    options.add_argument(*flags("--reparar", "--repair"), dest="reparar", action="store_true",
                         help=tr("atualiza um início automático já configurado para a nova versão"))
    options.add_argument(*flags("--sem-inicio", "--no-autostart"), dest="sem_inicio", action="store_true",
                         help=tr("não configura o início automático da sessão"))
    options.add_argument("--compositor", type=compositor_option, default="auto",
                         metavar="{auto,hyprland,niri,mangowc,labwc,none}",
                         help=tr("escolhe o compositor (C para abrir a lista no instalador)"))
    options.add_argument(*flags("--teclado", "--keyboard"), dest="keyboard", type=keyboard_option,
                         metavar="LAYOUT", default=None,
                         help=tr("define o layout do teclado (ex.: br-abnt2, us, pt)"))
    options.add_argument(*flags("--sem-servicos-sessao", "--no-session-services"),
                         dest="sem_servicos", action="store_true",
                         help=tr("pula a configuração opcional dos serviços da sessão (portal, Polkit, KWallet)"))
    return parser


def main(argv):
    previous = i18n.language
    try:
        return _run(argv)
    except user_install.Conflict as error:
        raise user_install.Conflict(tr(str(error))) from error
    except KeyboardInterrupt:
        print("\n" + tr("Instalação interrompida."), file=sys.stderr)
        return 130
    finally:
        i18n.language = previous


def _run(argv):
    os.umask(0o077)
    parser = _parser(argv)
    args = parser.parse_args(argv)
    if args.brilho and (not args.local or not args.reparar or args.compositor != 'hyprland'):
        parser.error(tr("--brightness exige --local --repair --compositor hyprland"))
    if args.sem_inicio and args.reparar:
        parser.error(tr("--no-autostart não pode ser usada com --repair"))
    if args.compositor == "none" and args.reparar:
        parser.error(tr("--compositor none não pode ser usado com --repair"))
    groups = {"base"} if args.minimo else set(DEFAULT)
    if args.nix:
        print(nix_module(groups, args.compositor))
        return 0

    source = Path(args.origem) if args.origem else user_install.ROOT
    # Keep internal commands in Portuguese for user_install and the TUI labels.
    command = "atualizar" if args.command in ("update", "atualizar") else "instalar"
    installed_now = user_install.has_installation(os.environ)
    if command == "atualizar" and not installed_now:
        raise user_install.Conflict("Instale a Ananta antes de usar esse comando.")
    if installed_now:
        command = "atualizar"
    label = "Atualizar" if command == "atualizar" else "Instalar"
    if args.local:
        if args.minimo:
            parser.error(tr("--local não altera os pacotes do sistema"))
        if args.compositor in user_install.PORTABLE:
            if args.reparar:
                import portable_config
                portable_config.configure(os.environ, args.compositor, dry_run=True, keyboard=args.keyboard)
            print(user_install.install(command, os.environ, source=source, compositor=args.compositor))
            if args.reparar:
                print(user_install.configure_portable(os.environ, args.compositor, keyboard=args.keyboard,
                                                      enable_session_services=not args.sem_servicos))
            return 0
        local_argv = [command] + (["--origem", str(source)] if args.origem else [])
        status = user_install.main(local_argv)
        if status == 0:
            _post_install_autostart(source, repair_flag=args.reparar, keyboard=args.keyboard,
                                    enable_session_services=not args.sem_servicos, hardware=True if args.brilho else None)
        return status
    initial = args.compositor
    inv = packages.Inventory.scan(initial) if initial != 'hyprland' else packages.Inventory.scan()
    if args.plano or args.json:
        plan = inv.plan(groups) if args.compositor == packages.DEFAULT_COMPOSITOR else inv.plan(groups, compositor=args.compositor)
        if args.json:
            print(json.dumps(plan, ensure_ascii=False, indent=2))
        else:
            inspect_target = getattr(daily_install, "inspect_compositor_target", None)
            target_info = None
            if args.compositor in user_install.PORTABLE:
                info = packages.COMPOSITORS[args.compositor]
                target_info = {"compositor": info["name"], "config": ", ".join(info["configs"])}
            elif callable(inspect_target) and args.compositor != "none":
                try:
                    target_info = inspect_target(os.environ)
                except (OSError, ValueError, KeyError, TypeError):
                    target_info = None
            print(f"Ananta {VERSION}  /  {inv.name}\n")
            for key in plan["features"]:
                print(f"  {feature_name(key, args.compositor):<25} {feature_status(inv, key, args.compositor)}")
            print()
            print("\n".join(text for text, _ in summary(
                plan, label, target_info=target_info, keyboard=args.keyboard,
                enable_session_services=not args.sem_servicos, autostart=not args.sem_inicio)))
        return 0
    if os.getuid() == 0:
        raise InstallError(tr("Abra o instalador na sua conta, sem sudo."))
    if not args.sim:
        if not sys.stdin.isatty() or not sys.stdout.isatty() or os.environ.get("TERM") == "dumb":
            raise InstallError(tr("Abra ./install em um terminal ou use --plan para ver os pacotes."))
        groups = choose(inv, groups, label, not (args.sem_cor or "NO_COLOR" in os.environ), args)
        if groups is None:
            print(tr("Instalação cancelada. Nenhuma alteração."))
            return 0
    if args.compositor != initial:
        inv = packages.Inventory.scan(args.compositor)
    perform(inv, groups, command, source=source, repair=args.reparar,
            autostart=not args.sem_inicio, compositor=args.compositor,
            keyboard=args.keyboard, enable_session_services=not args.sem_servicos)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (InstallError, user_install.Conflict, OSError, ValueError) as error:
        print("Ananta  ·  " + _safe(error), file=sys.stderr)
        sys.exit(1)
