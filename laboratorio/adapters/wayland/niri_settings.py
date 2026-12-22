"""Pure Niri settings editor helpers.

This module only reads and returns strings: no file, process or socket access.
It parses the native KDL configuration surgically so user settings, comments
and Ananta's managed blocks stay untouched. Values are validated strictly.
"""
from __future__ import annotations

import math
import re

from compositor_motion import NIRI_PRESETS, PRESET_IDS, niri_motion

MAX_TEXT = 1024 * 1024

ACTIONS = ("menu", "controls", "notices", "settings", "power-menu")
ACTION_LABELS = {
    "menu": "Atalho do menu",
    "controls": "Atalho dos controles",
    "notices": "Atalho das notificações",
    "settings": "Atalho dos ajustes",
    "power-menu": "Atalho do menu de energia",
}
CENTER_NATIVE = ("never", "always", "on-overflow")
CENTER_LABELS = ("Nunca", "Sempre", "Quando exceder")
CENTER_BY_LABEL = dict(zip(CENTER_LABELS, CENTER_NATIVE))
CENTER_BY_NATIVE = dict(zip(CENTER_NATIVE, CENTER_LABELS))
TRANSFORM_NATIVE = (
    "normal", "90", "180", "270",
    "flipped", "flipped-90", "flipped-180", "flipped-270",
)
TRANSFORM_LABELS = (
    "Normal", "90°", "180°", "270°",
    "Invertido", "Invertido 90°", "Invertido 180°", "Invertido 270°",
)
TRANSFORM_BY_LABEL = dict(zip(TRANSFORM_LABELS, TRANSFORM_NATIVE))
TRANSFORM_BY_NATIVE = dict(zip(TRANSFORM_NATIVE, TRANSFORM_LABELS))
COLUMN_MODES = ("Automático", "Proporção", "Fixo")
ANIMATION_NODES = (
    ("animations_workspace_switch_ms", "workspace-switch", 340,
     "Duração ao alternar área de trabalho (ms)"),
    ("animations_window_open_ms", "window-open", 240,
     "Duração ao abrir janelas (ms)"),
    ("animations_window_close_ms", "window-close", 180,
     "Duração ao fechar janelas (ms)"),
    ("animations_overview_open_close_ms", "overview-open-close", 300,
     "Duração da visão geral (ms)"),
)
ANIMATION_KEYS = {key: (node, label) for key, node, _default, label in ANIMATION_NODES}
DEFAULT_PRESETS = "0.33333, 0.5, 0.66667"
MOTION_PRESET_LABELS = {
    "ananta": "Ananta (equilibrado)",
    "snappy": "Ágil",
    "gentle": "Suave",
    "reduced": "Movimento reduzido",
}
MOTION_PRESET_BY_LABEL = {label: preset for preset, label in MOTION_PRESET_LABELS.items()}
MOTION_PRESET_KEY = "ananta_motion_preset"
MOTION_PRESET_CUSTOM = "Personalizado"
SHORTCUT_KEYS = {f"shortcut_{action.replace('-', '_')}": action for action in ACTIONS}
_MODIFIERS = {
    "mod": "super", "super": "super", "logo": "super", "win": "super", "mod4": "super",
    "ctrl": "ctrl", "control": "ctrl", "alt": "alt", "mod1": "alt", "shift": "shift",
}


class _Tok:
    __slots__ = ("kind", "value", "start", "end")

    def __init__(self, kind, value, start, end):
        self.kind = kind
        self.value = value
        self.start = start
        self.end = end


class _Node:
    __slots__ = ("name", "name_tok", "args", "children", "open_tok", "close_tok",
                 "start", "end", "parent")

    def __init__(self, name, name_tok, parent):
        self.name = name
        self.name_tok = name_tok
        self.args = []
        self.children = None
        self.open_tok = None
        self.close_tok = None
        self.start = name_tok.start
        self.end = name_tok.end
        self.parent = parent


def _invalid(message):
    return ValueError(message)


def _read_quoted(text, index):
    out = []
    pos = index + 1
    while pos < len(text):
        char = text[pos]
        if char == '"':
            return "".join(out), pos + 1
        if char in "\r\n":
            raise _invalid("String KDL incompleta.")
        if char == "\\":
            if pos + 1 >= len(text):
                raise _invalid("String KDL incompleta.")
            nxt = text[pos + 1]
            simple = {"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\", "/": "/",
                      "b": "\b", "f": "\f"}
            if nxt in simple:
                out.append(simple[nxt])
                pos += 2
                continue
            if nxt == "u" and pos + 2 < len(text) and text[pos + 2] == "{":
                end = text.find("}", pos + 3)
                if end < 0:
                    raise _invalid("Escape KDL inválido.")
                try:
                    out.append(chr(int(text[pos + 3:end], 16)))
                except (ValueError, OverflowError) as error:
                    raise _invalid("Escape KDL inválido.") from error
                pos = end + 1
                continue
            out.append(nxt)
            pos += 2
            continue
        out.append(char)
        pos += 1
    raise _invalid("String KDL incompleta.")


_RAW_START = re.compile(r'r(#*)"')


def _lex(text):
    tokens = []
    index = 0
    size = len(text)
    while index < size:
        char = text[index]
        if char in " \t":
            index += 1
            continue
        if char == "\r":
            if index + 1 < size and text[index + 1] == "\n":
                index += 1
                continue
            tokens.append(_Tok("nl", "\n", index, index + 1))
            index += 1
            continue
        if char == "\n":
            tokens.append(_Tok("nl", "\n", index, index + 1))
            index += 1
            continue
        if text.startswith("//", index):
            end = text.find("\n", index)
            index = size if end < 0 else end
            continue
        if text.startswith("/*", index):
            depth = 1
            end = index + 2
            while end < size and depth:
                if text.startswith("/*", end):
                    depth += 1
                    end += 2
                elif text.startswith("*/", end):
                    depth -= 1
                    end += 2
                else:
                    end += 1
            if depth:
                raise _invalid("Comentário KDL incompleto.")
            index = end
            continue
        if text.startswith("/-", index):
            tokens.append(_Tok("skip", "/-", index, index + 2))
            index += 2
            continue
        if char == "r":
            match = _RAW_START.match(text, index)
            if match:
                hashes = match.group(1)
                start = match.end()
                terminator = '"' + hashes
                end = text.find(terminator, start)
                if end < 0:
                    raise _invalid("String crua KDL incompleta.")
                tokens.append(_Tok("string", text[start:end], index, end + len(terminator)))
                index = end + len(terminator)
                continue
        if char == '"':
            value, end = _read_quoted(text, index)
            tokens.append(_Tok("string", value, index, end))
            index = end
            continue
        if char in "{};=":
            kinds = {"{": "lbrace", "}": "rbrace", ";": "semi", "=": "eq"}
            tokens.append(_Tok(kinds[char], char, index, index + 1))
            index += 1
            continue
        start = index
        while index < size:
            current = text[index]
            if current in " \t\r\n{};=\"":
                break
            if (text.startswith("//", index) or text.startswith("/*", index)
                    or text.startswith("/-", index)):
                break
            index += 1
        if index == start:
            raise _invalid("Token KDL inválido.")
        tokens.append(_Tok("word", text[start:index], start, index))
    return tokens


def _parse_node(tokens, pos, parent):
    token = tokens[pos]
    if token.kind not in ("word", "string"):
        raise _invalid("Nó KDL inválido.")
    node = _Node(token.value, token, parent)
    node.end = token.end
    pos += 1
    last_end = token.end
    while pos < len(tokens):
        token = tokens[pos]
        if token.kind == "nl":
            node.end = last_end
            return node, pos + 1
        if token.kind == "semi":
            node.end = token.end
            return node, pos + 1
        if token.kind == "lbrace":
            node.open_tok = token
            children, next_pos, close = _parse_block(tokens, pos + 1, node)
            node.children = children
            node.close_tok = close
            node.end = close.end
            return node, next_pos
        if token.kind == "rbrace":
            node.end = last_end
            return node, pos
        if token.kind in ("word", "string"):
            if pos + 1 < len(tokens) and tokens[pos + 1].kind == "eq":
                if (pos + 2 >= len(tokens)
                        or tokens[pos + 2].kind not in ("word", "string")):
                    raise _invalid("Propriedade KDL inválida.")
                last_end = tokens[pos + 2].end
                pos += 3
                continue
            node.args.append(token)
            last_end = token.end
            pos += 1
            continue
        if token.kind == "skip":
            return node, pos
        raise _invalid("Token KDL inesperado.")
    node.end = last_end
    return node, pos


def _parse_block(tokens, pos, parent):
    nodes = []
    while pos < len(tokens):
        token = tokens[pos]
        if token.kind == "rbrace":
            return nodes, pos + 1, token
        if token.kind in ("nl", "semi"):
            pos += 1
            continue
        if token.kind == "skip":
            pos += 1
            while pos < len(tokens) and tokens[pos].kind == "nl":
                pos += 1
            if pos < len(tokens) and tokens[pos].kind == "rbrace":
                continue
            if pos >= len(tokens):
                raise _invalid("Bloco KDL sem fechamento.")
            _skipped, pos = _parse_node(tokens, pos, parent)
            continue
        if token.kind == "lbrace":
            raise _invalid("Chave KDL inesperada.")
        node, pos = _parse_node(tokens, pos, parent)
        nodes.append(node)
    raise _invalid("Bloco KDL sem fechamento.")


def _parse_document(text):
    tokens = _lex(text)
    nodes = []
    pos = 0
    while pos < len(tokens):
        token = tokens[pos]
        if token.kind in ("nl", "semi"):
            pos += 1
            continue
        if token.kind == "rbrace":
            raise _invalid("Chave KDL desbalanceada.")
        if token.kind == "skip":
            pos += 1
            while pos < len(tokens) and tokens[pos].kind == "nl":
                pos += 1
            if pos >= len(tokens) or tokens[pos].kind == "rbrace":
                raise _invalid("Nó KDL comentado incompleto.")
            _skipped, pos = _parse_node(tokens, pos, None)
            continue
        if token.kind == "lbrace":
            raise _invalid("Chave KDL inesperada.")
        node, pos = _parse_node(tokens, pos, None)
        nodes.append(node)
    return nodes


def _single_root(nodes, name, label):
    found = [node for node in nodes if node.name == name]
    if len(found) > 1:
        raise _invalid(f"{label} duplicado na configuração do Niri.")
    return found[0] if found else None


def _single_child(nodes, name, label):
    found = [node for node in nodes if node.name == name]
    if len(found) > 1:
        raise _invalid(f"{label} duplicado na configuração do Niri.")
    return found[0] if found else None


def _need_children(node, label):
    if node.children is None:
        raise _invalid(f"{label} precisa de um bloco KDL.")
    return node.children


def _string_arg(node, label):
    if node.children is not None or len(node.args) != 1 or node.args[0].kind != "string":
        raise _invalid(f"{label} inválido na configuração do Niri.")
    return node.args[0].value


def _int_arg(node, low, high, label):
    if node.children is not None or len(node.args) != 1 or node.args[0].kind != "word":
        raise _invalid(f"{label} inválido na configuração do Niri.")
    raw = node.args[0].value
    if not re.fullmatch(r"[+-]?\d+", raw):
        raise _invalid(f"{label} inválido na configuração do Niri.")
    value = int(raw)
    if not low <= value <= high:
        raise _invalid(f"{label} fora do intervalo permitido.")
    return value


def _float_arg(node, low, high, label):
    if node.children is not None or len(node.args) != 1 or node.args[0].kind != "word":
        raise _invalid(f"{label} inválido na configuração do Niri.")
    raw = node.args[0].value
    if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", raw):
        raise _invalid(f"{label} inválido na configuração do Niri.")
    value = float(raw)
    if not math.isfinite(value) or not low <= value <= high:
        raise _invalid(f"{label} fora do intervalo permitido.")
    return value


def _motion_preset(text, animations):
    if animations is None:
        return None
    children = _need_children(animations, "Seção animations")
    if _single_child(children, "off", "Opção off das animações") is not None:
        return None
    nodes = {name: _single_child(children, name, "Animação " + name)
             for name, _body in NIRI_PRESETS["ananta"]}
    if any(node is None for node in nodes.values()):
        return None
    tokens = _lex(text)
    actual = {
        name: tuple((token.kind, token.value) for token in tokens
                    if node.start <= token.start and token.end <= node.end
                    and token.kind != "nl")
        for name, node in nodes.items()
    }
    for preset in PRESET_IDS:
        expected = {}
        for name, body in niri_motion(preset):
            source = "\n".join([f"{name} {{", *("    " + line for line in body), "}"])
            expected[name] = tuple((token.kind, token.value) for token in _lex(source)
                                   if token.kind != "nl")
        if actual == expected:
            return preset
    return None


def _flag_node(node, label):
    if node.args or node.children is not None:
        raise _invalid(f"{label} inválido na configuração do Niri.")


def _validate_request(text, filename, outputs):
    if not isinstance(filename, str) or filename != "config.kdl":
        raise _invalid("Arquivo incompatível com o editor do Niri.")
    if not isinstance(text, str):
        raise _invalid("Configuração do Niri inválida.")
    if len(text) > MAX_TEXT or "\x00" in text:
        raise _invalid("Configuração do Niri inválida ou muito grande.")
    if not isinstance(outputs, list):
        raise _invalid("Lista de monitores inválida.")
    clean = []
    for name in outputs:
        if (not isinstance(name, str) or not name or len(name) > 128
                or not re.fullmatch(r"[A-Za-z0-9._:-]+", name)):
            raise _invalid("Nome de monitor inválido.")
        if name not in clean:
            clean.append(name)
    return clean


def _kdl_string(value):
    out = ['"']
    for char in value:
        if char == "\\":
            out.append("\\\\")
        elif char == '"':
            out.append('\\"')
        elif char == "\n":
            out.append("\\n")
        elif char == "\r":
            out.append("\\r")
        elif char == "\t":
            out.append("\\t")
        elif ord(char) < 32 or ord(char) == 0x7F:
            out.append(f"\\u{{{ord(char):x}}}")
        else:
            out.append(char)
    out.append('"')
    return "".join(out)


def _fmt_float(value):
    return str(float(value))


def _combo_parts(combo):
    parts = combo.split("+")
    key = parts[-1].strip().lower()
    mods = frozenset(_MODIFIERS.get(part.strip().lower(), part.strip().lower())
                     for part in parts[:-1] if part.strip())
    return mods, key


def _valid_combo(combo):
    if (not isinstance(combo, str) or not combo or len(combo) > 64
            or any(ord(char) < 32 or ord(char) == 127 for char in combo)
            or not re.fullmatch(r"[A-Za-z0-9_]+(?:\+[A-Za-z0-9_]+)*", combo)):
        raise _invalid("Atalho inválido. Use modificadores e uma tecla XKB, como Mod+Space.")
    parts = combo.split("+")
    mods, key = _combo_parts(combo)
    if not key or key in _MODIFIERS:
        raise _invalid("Atalho inválido. Informe uma tecla depois dos modificadores.")
    normalized = [_MODIFIERS.get(part.lower(), part.lower()) for part in parts[:-1]]
    if len(set(normalized)) != len(normalized):
        raise _invalid("Atalho inválido. Modificador repetido.")
    return mods, key


def _binding_action(node):
    if not node.children:
        return None
    for child in node.children:
        if child.name != "spawn" or len(child.args) < 3:
            continue
        if any(arg.kind != "string" for arg in child.args):
            continue
        if child.args[-2].value == "action" and child.args[-1].value in ACTIONS:
            return child.args[-1].value
    return None


def _parse_binds(root):
    binds = _single_root(root, "binds", "Seção binds")
    bind_nodes = []
    action_nodes = {}
    combos = {}
    if binds is None:
        return bind_nodes, action_nodes, combos
    children = _need_children(binds, "Seção binds")
    for node in children:
        _need_children(node, "Atalho")
        combo = node.name
        # Existing combos can use valid Niri key names; only normalize here.
        if not combo or len(combo) > 128:
            raise _invalid("Atalho inválido na configuração do Niri.")
        normalized = _combo_parts(combo)
        if normalized in combos:
            raise _invalid(f"Atalho duplicado na configuração do Niri: {combo}.")
        combos[normalized] = node
        bind_nodes.append(node)
        action = _binding_action(node)
        if action is not None:
            if action in action_nodes:
                raise _invalid("Atalho da Ananta duplicado para " + action + ".")
            action_nodes[action] = node
    return bind_nodes, action_nodes, combos


def _extract_fields(text, outputs):
    root = _parse_document(text)
    layout = _single_root(root, "layout", "Seção layout")
    center = "never"
    gaps = 16
    mode = "Proporção"
    proportion = 0.5
    fixed = 800
    presets = DEFAULT_PRESETS
    focus_enabled = True
    focus_width = 4
    border_enabled = False
    border_width = 4
    if layout is not None:
        children = _need_children(layout, "Seção layout")
        node = _single_child(children, "gaps", "Espaçamento do layout")
        if node is not None:
            gaps = _int_arg(node, 0, 512, "Espaçamento do layout")
        node = _single_child(children, "center-focused-column", "Centralização da coluna")
        if node is not None:
            center = _string_arg(node, "Centralização da coluna")
            if center not in CENTER_NATIVE:
                raise _invalid("Centralização da coluna inválida na configuração do Niri.")
        node = _single_child(children, "default-column-width", "Largura padrão da coluna")
        if node is not None:
            if node.args:
                raise _invalid("Largura padrão da coluna inválida na configuração do Niri.")
            inner = _need_children(node, "Largura padrão da coluna")
            if not inner:
                mode = "Automático"
            if len(inner) > 1:
                raise _invalid("Largura padrão da coluna inválida na configuração do Niri.")
            if inner:
                item = inner[0]
                if item.name == "proportion":
                    proportion = _float_arg(item, 0.05, 1.0, "Proporção da coluna")
                    mode = "Proporção"
                elif item.name == "fixed":
                    fixed = _int_arg(item, 100, 10000, "Largura fixa da coluna")
                    mode = "Fixo"
                else:
                    raise _invalid("Largura padrão da coluna inválida na configuração do Niri.")
        node = _single_child(children, "preset-column-widths", "Larguras predefinidas")
        if node is not None:
            if node.args:
                raise _invalid("Larguras predefinidas inválidas na configuração do Niri.")
            items = []
            for item in _need_children(node, "Larguras predefinidas"):
                if item.name == "proportion":
                    value = _float_arg(item, 0.01, 1.0, "Proporção predefinida")
                    items.append(str(value))
                elif item.name == "fixed":
                    value = _int_arg(item, 1, 10000, "Largura fixa predefinida")
                    items.append(f"fixed:{value}")
                else:
                    raise _invalid("Largura predefinida inválida na configuração do Niri.")
            presets = ", ".join(items)
        node = _single_child(children, "focus-ring", "Anel de foco")
        if node is not None:
            if node.args:
                raise _invalid("Anel de foco inválido na configuração do Niri.")
            inner = _need_children(node, "Anel de foco")
            off = _single_child(inner, "off", "Opção off do anel de foco")
            if off is not None:
                _flag_node(off, "Opção off do anel de foco")
                focus_enabled = False
            width_node = _single_child(inner, "width", "Espessura do anel de foco")
            if width_node is not None:
                focus_width = _int_arg(width_node, 0, 64, "Espessura do anel de foco")
        node = _single_child(children, "border", "Borda das janelas")
        if node is not None:
            if node.args:
                raise _invalid("Borda das janelas inválida na configuração do Niri.")
            inner = _need_children(node, "Borda das janelas")
            off = _single_child(inner, "off", "Opção off da borda")
            if off is not None:
                _flag_node(off, "Opção off da borda")
                border_enabled = False
            else:
                border_enabled = True
            width_node = _single_child(inner, "width", "Espessura da borda")
            if width_node is not None:
                border_width = _int_arg(width_node, 0, 64, "Espessura da borda")

    animations = _single_root(root, "animations", "Seção animations")
    anim_enabled = True
    slowdown = 1.0
    durations = {key: default for key, _node_name, default, _label in ANIMATION_NODES}
    if animations is not None:
        children = _need_children(animations, "Seção animations")
        off = _single_child(children, "off", "Opção off das animações")
        if off is not None:
            _flag_node(off, "Opção off das animações")
            anim_enabled = False
        node = _single_child(children, "slowdown", "Desaceleração das animações")
        if node is not None:
            slowdown = _float_arg(node, 0.1, 10.0, "Desaceleração das animações")
        for key, node_name, _default, label in ANIMATION_NODES:
            anim_node = _single_child(children, node_name, label)
            if anim_node is None:
                continue
            inner = _need_children(anim_node, label)
            duration_node = _single_child(inner, "duration-ms", label)
            if duration_node is not None:
                durations[key] = _int_arg(duration_node, 0, 5000, label)

    output_nodes = {}
    for node in root:
        if node.name != "output":
            continue
        if len(node.args) != 1 or node.args[0].kind != "string":
            raise _invalid("Monitor inválido na configuração do Niri.")
        name = node.args[0].value
        if not re.fullmatch(r"[A-Za-z0-9._:-]+", name or "") or len(name) > 128:
            raise _invalid("Nome de monitor inválido na configuração do Niri.")
        if name in output_nodes:
            raise _invalid(f"Monitor {name} duplicado na configuração do Niri.")
        _need_children(node, f"Monitor {name}")
        output_nodes[name] = node

    bind_nodes, action_nodes, _combos = _parse_binds(root)

    fields = [
        dict(key="column_default_width_mode", group="Colunas",
             label="Modo de largura padrão", type="choice", value=mode,
             options=list(COLUMN_MODES),
             hint="Automático deixa a janela escolher; proporção usa a largura útil da tela; fixo usa pixels lógicos."),
        dict(key="column_default_proportion", group="Colunas",
             label="Proporção da coluna", type="float", value=float(proportion),
             min=0.05, max=1.0,
             hint="Fração da largura útil da tela entre 0,05 e 1,0."),
        dict(key="column_default_fixed", group="Colunas",
             label="Largura fixa da coluna", type="int", value=int(fixed),
             min=100, max=10000,
             hint="Largura em pixels lógicos entre 100 e 10000."),
        dict(key="column_preset_widths", group="Colunas",
             label="Larguras predefinidas", type="text", value=presets,
             hint="Proporções (ex.: 0.33333, 0.5, 0.66667) ou fixed:1920, separadas por vírgula."),
        dict(key="layout_center_focused", group="Layout",
             label="Centralizar coluna em foco", type="choice", value=CENTER_BY_NATIVE[center],
             options=list(CENTER_LABELS),
             hint="Escolha quando a coluna ativa deve ficar centralizada."),
        dict(key="layout_gaps", group="Layout",
             label="Espaçamento entre janelas", type="int", value=int(gaps),
             min=0, max=512,
             hint="Espaço em pixels lógicos entre janelas e bordas (0 a 512)."),
        dict(key="layout_focus_ring", group="Layout",
             label="Anel de foco", type="bool", value=bool(focus_enabled),
             hint="Contorno ao redor da janela ativa."),
        dict(key="layout_focus_ring_width", group="Layout",
             label="Espessura do anel de foco", type="int", value=int(focus_width),
             min=0, max=64,
             hint="Espessura em pixels lógicos (0 a 64)."),
        dict(key="layout_border", group="Layout",
             label="Borda das janelas", type="bool", value=bool(border_enabled),
             hint="Borda permanente ao redor das janelas."),
        dict(key="layout_border_width", group="Layout",
             label="Espessura da borda", type="int", value=int(border_width),
             min=0, max=64,
             hint="Espessura em pixels lógicos (0 a 64)."),
        dict(key="animations_enabled", group="Animações",
             label="Animações", type="bool", value=bool(anim_enabled),
             hint="Desative para reduzir o movimento na área de trabalho."),
        dict(key="animations_slowdown", group="Animações",
             label="Desaceleração das animações", type="float", value=float(slowdown),
             min=0.1, max=10.0,
             hint="Valores acima de 1 deixam as transições mais lentas."),
    ]
    for key, _node_name, _default, label in ANIMATION_NODES:
        fields.append(dict(key=key, group="Animações", label=label, type="int",
                           value=int(durations[key]), min=0, max=5000,
                           hint="Duração em milissegundos (0 a 5000)."))
    motion_preset = _motion_preset(text, animations)
    fields.insert(next(index for index, field in enumerate(fields)
                       if field["key"] == "animations_enabled"), dict(
        key=MOTION_PRESET_KEY, group="Animações",
        label="Perfil de movimento da Ananta", type="choice",
        value=MOTION_PRESET_LABELS[motion_preset] if motion_preset else MOTION_PRESET_CUSTOM,
        options=([MOTION_PRESET_CUSTOM] if motion_preset is None else [])
        + list(MOTION_PRESET_LABELS.values()),
        hint="Curvas e durações nativas do Niri alinhadas ao movimento da shell."))

    for name in outputs:
        scale = 1.0
        transform = "normal"
        node = output_nodes.get(name)
        if node is not None:
            children = _need_children(node, f"Monitor {name}")
            scale_node = _single_child(children, "scale", f"Escala de {name}")
            if scale_node is not None:
                scale = _float_arg(scale_node, 0.25, 4.0, f"Escala de {name}")
            transform_node = _single_child(children, "transform", f"Transformação de {name}")
            if transform_node is not None:
                transform = _string_arg(transform_node, f"Transformação de {name}")
                if transform not in TRANSFORM_NATIVE:
                    raise _invalid(f"Transformação de {name} inválida na configuração do Niri.")
        fields.extend([
            dict(key=f"monitor_{name}_scale", group="Monitores",
                 label=f"Escala de {name}", type="float", value=float(scale),
                 min=0.25, max=4.0,
                 hint="Escala fracionária. A tela permanece ligada."),
            dict(key=f"monitor_{name}_transform", group="Monitores",
                 label=f"Rotação de {name}", type="choice",
                 value=TRANSFORM_BY_NATIVE[transform], options=list(TRANSFORM_LABELS),
                 hint="Orientação da tela."),
        ])

    for action in ACTIONS:
        node = action_nodes.get(action)
        fields.append(dict(
            key=f"shortcut_{action.replace('-', '_')}", group="Atalhos",
            label=ACTION_LABELS[action], type="text",
            value=node.name if node is not None else "",
            hint="Modificadores + tecla XKB (ex.: Mod+Space). Atalhos em conflito são recusados."))
    return fields


def fields(text, *, filename, outputs):
    """Return the editable Niri fields without touching the filesystem."""
    clean_outputs = _validate_request(text, filename, outputs)
    return _extract_fields(text, clean_outputs)


def _newline(text):
    return "\r\n" if "\r\n" in text else "\n"


def _append_top(text, lines):
    nl = _newline(text)
    prefix = text
    if prefix and not prefix.endswith(("\n", "\r")):
        prefix += nl
    return prefix + nl.join(lines) + nl


def _line_start(text, pos):
    index = text.rfind("\n", 0, pos)
    return 0 if index < 0 else index + 1


def _line_indent(text, pos):
    start = _line_start(text, pos)
    end = start
    while end < pos and text[end] in " \t":
        end += 1
    return text[start:end]


def _insert_child(text, parent, lines):
    if parent.close_tok is None:
        raise _invalid("Bloco KDL sem fechamento.")
    nl = _newline(text)
    if parent.children:
        indent = _line_indent(text, parent.children[0].name_tok.start)
    else:
        indent = _line_indent(text, parent.name_tok.start) + "    "
    close_pos = parent.close_tok.start
    start = _line_start(text, close_pos)
    before = text[start:close_pos]
    if before.strip() == "":
        addition = "".join(indent + line + nl for line in lines)
        return text[:start] + addition + text[start:]
    indent_parent = _line_indent(text, parent.name_tok.start)
    addition = nl + "".join(indent + line + nl for line in lines) + indent_parent
    return text[:close_pos] + addition + text[close_pos:]


def _replace_node_args(text, node, args):
    if node.args:
        return text[:node.args[0].start] + args + text[node.args[-1].end:]
    pos = node.name_tok.end
    return text[:pos] + " " + args + text[pos:]


def _remove_node(text, node):
    start = _line_start(text, node.start)
    before = text[start:node.start]
    end = node.end
    newline = text.find("\n", end)
    line_end = len(text) if newline < 0 else newline
    after = text[end:line_end]
    if before.strip() == "" and after.strip() == "":
        cut = len(text) if newline < 0 else newline + 1
        return text[:start] + text[cut:]
    return text[:node.start] + text[node.end:]


def _root_section(text, name, label):
    root = _parse_document(text)
    return root, _single_root(root, name, label)


def _apply_layout_scalar(text, child_name, args, label):
    root = _parse_document(text)
    layout = _single_root(root, "layout", "Seção layout")
    if layout is None:
        return _append_top(text, ["layout {", f"    {child_name} {args}", "}"])
    children = _need_children(layout, "Seção layout")
    child = _single_child(children, child_name, label)
    if child is None:
        return _insert_child(text, layout, [f"{child_name} {args}"])
    if child.children is not None:
        raise _invalid(f"{label} inválido na configuração do Niri.")
    return _replace_node_args(text, child, args)


def _replace_node_block(text, node, name, child_lines):
    indent = _line_indent(text, node.start)
    nl = _newline(text)
    lines = [f"{name} {{"] + [indent + "    " + line for line in child_lines] + [f"{indent}}}"]
    block = nl.join(lines)
    return text[:node.start] + block + text[node.end:]


def _format_presets(tokens):
    return ", ".join(tokens)


def _parse_presets(value):
    if not value.strip():
        raise _invalid("Informe ao menos uma largura predefinida.")
    tokens = []
    for item in re.split(r"\s*,\s*|\s+", value.strip()):
        if not item:
            continue
        if item.startswith("fixed:"):
            raw = item[6:]
            if not re.fullmatch(r"\d+", raw) or not 1 <= int(raw) <= 10000:
                raise _invalid("Largura fixa predefinida inválida.")
            tokens.append(f"fixed:{int(raw)}")
        else:
            if not re.fullmatch(r"(?:\d+(?:\.\d*)?|\.\d+)", item):
                raise _invalid("Largura predefinida inválida.")
            number = float(item)
            if not math.isfinite(number) or not 0.01 <= number <= 1.0:
                raise _invalid("Largura predefinida fora do intervalo permitido.")
            tokens.append(str(number))
    if not tokens:
        raise _invalid("Informe ao menos uma largura predefinida.")
    return tokens


def _apply_presets(text, value):
    tokens = _parse_presets(value)
    root = _parse_document(text)
    layout = _single_root(root, "layout", "Seção layout")
    child_lines = []
    for token in tokens:
        if token.startswith("fixed:"):
            child_lines.append(f"fixed {token[6:]}")
        else:
            child_lines.append(f"proportion {token}")
    if layout is None:
        lines = ["layout {", "    preset-column-widths {"]
        lines += ["        " + line for line in child_lines]
        lines += ["    }", "}"]
        return _append_top(text, lines)
    children = _need_children(layout, "Seção layout")
    node = _single_child(children, "preset-column-widths", "Larguras predefinidas")
    if node is None:
        block = ["preset-column-widths {"] + ["    " + line for line in child_lines] + ["}"]
        return _insert_child(text, layout, block)
    if node.args:
        raise _invalid("Larguras predefinidas inválidas na configuração do Niri.")
    return _replace_node_block(text, node, "preset-column-widths", child_lines)


def _apply_default_width(text, mode, proportion, fixed):
    root = _parse_document(text)
    layout = _single_root(root, "layout", "Seção layout")
    node = None
    if layout is not None:
        children = _need_children(layout, "Seção layout")
        node = _single_child(children, "default-column-width", "Largura padrão da coluna")
    if mode == "Automático":
        if node is None:
            if layout is None:
                return _append_top(text, ["layout {", "    default-column-width {}", "}"])
            return _insert_child(text, layout, ["default-column-width {}"])
        if node.children is not None and not node.children:
            return text
        if node.args:
            raise _invalid("Largura padrão da coluna inválida na configuração do Niri.")
        return text[:node.start] + "default-column-width {}" + text[node.end:]
    line = (f"proportion {_fmt_float(proportion)}" if mode == "Proporção"
            else f"fixed {int(fixed)}")
    if node is not None:
        if node.args:
            raise _invalid("Largura padrão da coluna inválida na configuração do Niri.")
        inner = _need_children(node, "Largura padrão da coluna")
        if len(inner) == 1 and inner[0].name == ("proportion" if mode == "Proporção" else "fixed"):
            return _replace_node_args(text, inner[0], line.split(" ", 1)[1])
        return _replace_node_block(text, node, "default-column-width", [line + ";"])
    if layout is None:
        return _append_top(text, ["layout {", "    default-column-width {",
                                  f"        {line};", "    }", "}"])
    block = ["default-column-width {", f"    {line};", "}"]
    return _insert_child(text, layout, block)


def _apply_focus_or_border(text, name, label, enabled, width):
    root = _parse_document(text)
    layout = _single_root(root, "layout", "Seção layout")
    node = None
    if layout is not None:
        children = _need_children(layout, "Seção layout")
        node = _single_child(children, name, label)
    if node is None:
        lines = [f"{name} {{"]
        if not enabled:
            lines.append("    off")
        lines.append(f"    width {int(width)}")
        lines.append("}")
        if layout is None:
            return _append_top(text, ["layout {"] + ["    " + line for line in lines] + ["}"])
        return _insert_child(text, layout, lines)
    if node.args:
        raise _invalid(f"{label} inválido na configuração do Niri.")
    inner = _need_children(node, label)
    off = _single_child(inner, "off", f"Opção off de {label}")
    if enabled and off is not None:
        text = _remove_node(text, off)
    elif not enabled and off is None:
        text = _insert_child(text, node, ["off"])
    root = _parse_document(text)
    layout = _single_root(root, "layout", "Seção layout")
    node = _single_child(_need_children(layout, "Seção layout"), name, label)
    inner = _need_children(node, label)
    width_node = _single_child(inner, "width", f"Espessura de {label}")
    if width_node is None:
        return _insert_child(text, node, [f"width {int(width)}"])
    if width_node.children is not None:
        raise _invalid(f"Espessura de {label} inválida na configuração do Niri.")
    return _replace_node_args(text, width_node, str(int(width)))


def _apply_animations_enabled(text, enabled):
    root = _parse_document(text)
    animations = _single_root(root, "animations", "Seção animations")
    if animations is None:
        if enabled:
            return text
        return _append_top(text, ["animations {", "    off", "}"])
    children = _need_children(animations, "Seção animations")
    off = _single_child(children, "off", "Opção off das animações")
    if enabled:
        return _remove_node(text, off) if off is not None else text
    if off is not None:
        return text
    return _insert_child(text, animations, ["off"])


def _apply_motion_preset(text, preset):
    motion = niri_motion(preset)
    root = _parse_document(text)
    animations = _single_root(root, "animations", "Seção animations")
    if animations is None:
        lines = ["animations {"]
        for name, body in motion:
            lines.append(f"    {name} {{")
            lines.extend("        " + line for line in body)
            lines.append("    }")
        lines.append("}")
        return _append_top(text, lines)

    for name, body in motion:
        root = _parse_document(text)
        animations = _single_root(root, "animations", "Seção animations")
        children = _need_children(animations, "Seção animations")
        node = _single_child(children, name, "Animação " + name)
        if node is None:
            text = _insert_child(
                text, animations,
                [f"{name} {{", *("    " + line for line in body), "}"])
            continue
        for child_name in ("duration-ms", "curve", "spring"):
            root = _parse_document(text)
            animations = _single_root(root, "animations", "Seção animations")
            node = _single_child(_need_children(animations, "Seção animations"),
                                 name, "Animação " + name)
            if node is None:
                break
            child = _single_child(_need_children(node, "Animação " + name),
                                  child_name, "Valor de movimento " + name)
            if child is not None:
                text = _remove_node(text, child)
        root = _parse_document(text)
        animations = _single_root(root, "animations", "Seção animations")
        node = _single_child(_need_children(animations, "Seção animations"),
                             name, "Animação " + name)
        text = _insert_child(text, node, body)
    return text


def _apply_animations_slowdown(text, value):
    root = _parse_document(text)
    animations = _single_root(root, "animations", "Seção animations")
    if animations is None:
        return _append_top(text, ["animations {", f"    slowdown {_fmt_float(value)}", "}"])
    children = _need_children(animations, "Seção animations")
    node = _single_child(children, "slowdown", "Desaceleração das animações")
    if node is None:
        return _insert_child(text, animations, [f"slowdown {_fmt_float(value)}"])
    if node.children is not None:
        raise _invalid("Desaceleração das animações inválida na configuração do Niri.")
    return _replace_node_args(text, node, _fmt_float(value))


def _apply_animation_duration(text, node_name, label, value):
    root = _parse_document(text)
    animations = _single_root(root, "animations", "Seção animations")
    if animations is None:
        return _append_top(text, ["animations {", f"    {node_name} {{",
                                  f"        duration-ms {int(value)}", "    }", "}"])
    children = _need_children(animations, "Seção animations")
    node = _single_child(children, node_name, label)
    if node is None:
        block = [f"{node_name} {{", f"    duration-ms {int(value)}", "}"]
        return _insert_child(text, animations, block)
    inner = _need_children(node, label)
    if any(child.name == "spring" for child in inner):
        raise _invalid(f"{label} usa mola na configuração do Niri; edite o arquivo manualmente.")
    duration = _single_child(inner, "duration-ms", label)
    if duration is None:
        return _insert_child(text, node, [f"duration-ms {int(value)}"])
    if duration.children is not None:
        raise _invalid(f"{label} inválido na configuração do Niri.")
    return _replace_node_args(text, duration, str(int(value)))


def _find_output(text, name, label):
    root = _parse_document(text)
    found = []
    seen = {}
    for node in root:
        if node.name != "output":
            continue
        if len(node.args) != 1 or node.args[0].kind != "string":
            raise _invalid("Monitor inválido na configuração do Niri.")
        output_name = node.args[0].value
        if not re.fullmatch(r"[A-Za-z0-9._:-]+", output_name or "") or len(output_name) > 128:
            raise _invalid("Nome de monitor inválido na configuração do Niri.")
        if output_name in seen:
            raise _invalid(f"Monitor {output_name} duplicado na configuração do Niri.")
        seen[output_name] = node
        if output_name == name:
            found.append(node)
    if len(found) > 1:
        raise _invalid(f"Monitor {name} duplicado na configuração do Niri.")
    return root, (found[0] if found else None)


def _apply_monitor_scalar(text, name, child_name, args, label):
    root, node = _find_output(text, name, label)
    if node is None:
        block = [f"output {_kdl_string(name)} {{", f"    {child_name} {args}", "}"]
        return _append_top(text, block)
    children = _need_children(node, label)
    child = _single_child(children, child_name, label)
    if child is None:
        return _insert_child(text, node, [f"{child_name} {args}"])
    if child.children is not None:
        raise _invalid(f"{label} inválido na configuração do Niri.")
    return _replace_node_args(text, child, args)


def _launcher_for_binds(root):
    for node in root:
        if node.name not in ("spawn-at-startup", "spawn-sh-at-startup"):
            continue
        if len(node.args) >= 2 and node.args[0].kind == "string":
            if node.args[0].value.rsplit("/", 1)[-1] == "ananta-niri":
                return node.args[0].value
    for node in root:
        if node.name != "binds" or not node.children:
            continue
        for bind in node.children:
            for child in bind.children or []:
                if child.name == "spawn" and child.args and child.args[0].kind == "string":
                    if child.args[0].value.rsplit("/", 1)[-1] == "ananta-niri":
                        return child.args[0].value
    return "ananta-niri"


def _add_shortcut(text, action, combo, launcher):
    root = _parse_document(text)
    binds = _single_root(root, "binds", "Seção binds")
    line = (f'{combo} {{ spawn {_kdl_string(launcher)} "action" '
            f'{_kdl_string(action)}; }}')
    if binds is None:
        return _append_top(text, ["binds {", f"    {line}", "}"])
    _need_children(binds, "Seção binds")
    return _insert_child(text, binds, [line])


def _apply_shortcuts(text, changes):
    root = _parse_document(text)
    _bind_nodes, action_nodes, combos = _parse_binds(root)
    launcher = _launcher_for_binds(root)
    targets = {}
    missing = {}
    for key, action in SHORTCUT_KEYS.items():
        if key not in changes:
            continue
        new_combo = changes[key]
        normalized = _valid_combo(new_combo)
        node = action_nodes.get(action)
        if node is None:
            missing[action] = (new_combo, normalized)
            continue
        if _combo_parts(node.name) == normalized:
            continue
        targets[action] = (node, new_combo, normalized)
    if not targets and not missing:
        return text
    old_combo_norms = {_combo_parts(node.name) for node, _new, _norm in targets.values()}
    final_norms = set()
    for new_combo, normalized in (
        [(new_combo, normalized) for _node, new_combo, normalized in targets.values()]
        + list(missing.values())
    ):
        if normalized in final_norms:
            raise _invalid(f"Conflito entre atalhos: {new_combo} foi usado mais de uma vez.")
        final_norms.add(normalized)
    reserved = {norm: node for norm, node in combos.items() if norm not in old_combo_norms}
    for norm in final_norms:
        if norm in reserved:
            owner = reserved[norm]
            action = _binding_action(owner)
            name = f" ({action})" if action else ""
            raise _invalid(f"Conflito de atalho: a combinação já está em uso{name}.")
    edits = [(node.name_tok.start, node.name_tok.end, new_combo)
             for node, new_combo, _norm in targets.values()]
    result = text
    for start, end, replacement in sorted(edits, reverse=True):
        result = result[:start] + replacement + result[end:]
    for action, (new_combo, _norm) in missing.items():
        result = _add_shortcut(result, action, new_combo, launcher)
    return result


def _valid_value(field, value):
    kind = field["type"]
    if kind == "bool":
        return type(value) is bool
    if kind == "int":
        return (type(value) is int and field["min"] <= value <= field["max"])
    if kind == "float":
        return (type(value) in (int, float) and math.isfinite(value)
                and field["min"] <= value <= field["max"])
    if not isinstance(value, str) or len(value) > 512:
        return False
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        return False
    if kind == "choice":
        if field["key"] == MOTION_PRESET_KEY and value == MOTION_PRESET_CUSTOM:
            return True
        return value in field["options"]
    return kind == "text"


def render(text, changes, *, filename, outputs):
    """Return the updated KDL text for a partial mapping of field changes."""
    clean_outputs = _validate_request(text, filename, outputs)
    if not isinstance(changes, dict):
        raise _invalid("Alterações inválidas.")
    current = _extract_fields(text, clean_outputs)
    index = {field["key"]: field for field in current}
    normalized = {}
    for key, value in changes.items():
        if not isinstance(key, str) or key not in index:
            raise _invalid("Campo desconhecido na configuração do Niri.")
        field = index[key]
        if not _valid_value(field, value):
            raise _invalid(f"Valor inválido para {field['label']}.")
        target = float(value) if field["type"] == "float" else value
        normalized[key] = target
    if not normalized:
        return text
    effective = {}
    for key, value in normalized.items():
        if value != index[key]["value"]:
            effective[key] = value
    if effective.get(MOTION_PRESET_KEY) == MOTION_PRESET_CUSTOM:
        del effective[MOTION_PRESET_KEY]
    if MOTION_PRESET_KEY in effective:
        for key in ("animations_enabled", "animations_slowdown",
                    *(item[0] for item in ANIMATION_NODES)):
            if key in normalized:
                effective[key] = normalized[key]
    if not effective:
        return text

    result = text
    shortcut_changes = {key: value for key, value in effective.items() if key in SHORTCUT_KEYS}
    if shortcut_changes:
        result = _apply_shortcuts(result, shortcut_changes)

    width_keys = {"column_default_width_mode", "column_default_proportion", "column_default_fixed"}
    if any(key in effective for key in width_keys):
        current_mode = index["column_default_width_mode"]["value"]
        requested_mode = effective.get("column_default_width_mode")
        if requested_mode is not None:
            mode = requested_mode
        elif "column_default_proportion" in effective and "column_default_fixed" in effective:
            mode = "Fixo" if current_mode == "Fixo" else "Proporção"
        elif "column_default_proportion" in effective:
            mode = "Proporção"
        elif "column_default_fixed" in effective:
            mode = "Fixo"
        else:
            mode = current_mode
        proportion = effective.get("column_default_proportion",
                                   index["column_default_proportion"]["value"])
        fixed = effective.get("column_default_fixed", index["column_default_fixed"]["value"])
        result = _apply_default_width(result, mode, float(proportion), int(fixed))

    if "column_preset_widths" in effective:
        result = _apply_presets(result, effective["column_preset_widths"])

    if "layout_gaps" in effective:
        result = _apply_layout_scalar(result, "gaps", str(int(effective["layout_gaps"])),
                                      "Espaçamento do layout")
    if "layout_center_focused" in effective:
        native = CENTER_BY_LABEL[effective["layout_center_focused"]]
        result = _apply_layout_scalar(result, "center-focused-column", _kdl_string(native),
                                      "Centralização da coluna")

    focus_keys = {"layout_focus_ring", "layout_focus_ring_width"}
    if any(key in effective for key in focus_keys):
        enabled = effective.get("layout_focus_ring", index["layout_focus_ring"]["value"])
        width = effective.get("layout_focus_ring_width",
                              index["layout_focus_ring_width"]["value"])
        result = _apply_focus_or_border(result, "focus-ring", "Anel de foco",
                                        bool(enabled), int(width))

    border_keys = {"layout_border", "layout_border_width"}
    if any(key in effective for key in border_keys):
        current_enabled = index["layout_border"]["value"]
        enabled = effective.get("layout_border", current_enabled)
        width = effective.get("layout_border_width", index["layout_border_width"]["value"])
        if "layout_border" not in effective and "layout_border_width" in effective and not current_enabled:
            result = _apply_focus_or_border(result, "border", "Borda das janelas",
                                            False, int(width))
        else:
            result = _apply_focus_or_border(result, "border", "Borda das janelas",
                                            bool(enabled), int(width))

    if MOTION_PRESET_KEY in effective:
        result = _apply_motion_preset(
            result, MOTION_PRESET_BY_LABEL[effective[MOTION_PRESET_KEY]])
    if "animations_enabled" in effective:
        result = _apply_animations_enabled(result, bool(effective["animations_enabled"]))
    if "animations_slowdown" in effective:
        result = _apply_animations_slowdown(result, float(effective["animations_slowdown"]))
    for key, node_name, _default, label in ANIMATION_NODES:
        if key in effective:
            result = _apply_animation_duration(result, node_name, label, int(effective[key]))

    for name in clean_outputs:
        scale_key = f"monitor_{name}_scale"
        transform_key = f"monitor_{name}_transform"
        if scale_key in effective:
            result = _apply_monitor_scalar(result, name, "scale",
                                           _fmt_float(effective[scale_key]), f"Escala de {name}")
        if transform_key in effective:
            native = TRANSFORM_BY_LABEL[effective[transform_key]]
            result = _apply_monitor_scalar(result, name, "transform", _kdl_string(native),
                                           f"Transformação de {name}")
    _parse_document(result)
    return result


__all__ = ["fields", "render"]
