"""Editor gráfico da configuração do MangoWC, sem I/O.

O módulo lê e escreve a sintaxe nativa de ``config.conf`` e ``config.toml`` do
MangoWC. Blocos gerenciados da Ananta (``# >>> ananta-mangowc >>>``) são
preservados e apenas os atalhos/opções específicos solicitados são alterados.
"""
from __future__ import annotations

import json
import math
import re
import shlex

from compositor_motion import PRESET_IDS, mango_motion

LAYOUTS = (
    "tile", "scroller", "grid", "monocle", "deck", "center_tile",
    "right_tile", "vertical_scroller", "vertical_tile", "vertical_grid",
    "vertical_deck", "dwindle", "fair", "vertical_fair",
)
ANIMATION_TYPES = ("none", "fade", "slide", "zoom")
ACTIONS = ("menu", "controls", "notices", "settings", "power-menu")
MANGO_START = "# >>> ananta-mangowc >>>"
MANGO_END = "# <<< ananta-mangowc <<<"
FILENAMES = {"config.conf": "conf", "config.toml": "toml"}
MOTION_PRESET_LABELS = {
    "ananta": "Ananta (equilibrado)",
    "snappy": "Ágil",
    "gentle": "Suave",
    "reduced": "Movimento reduzido",
}
MOTION_PRESET_BY_LABEL = {label: preset for preset, label in MOTION_PRESET_LABELS.items()}
MOTION_PRESET_KEY = "ananta_motion_preset"
MOTION_PRESET_CUSTOM = "Personalizado"
RULE_TYPES = ("monitor_rule", "tag_rule", "layer_rule", "window_rule",
              "window_rule_once", "device_rule")

EASING_NAMES = {
    "linear", "easeinsine", "easeoutsine", "easeinoutsine",
    "easeinquad", "easeoutquad", "easeinoutquad", "quad",
    "easeincubic", "easeoutcubic", "easeinoutcubic", "cubic", "ease",
    "easein", "easeout", "easeinout", "easeinquart", "easeoutquart",
    "easeinoutquart", "quart", "easeinquint", "easeoutquint",
    "easeinoutquint", "quint", "easeinexpo", "easeoutexpo",
    "easeinoutexpo", "expo", "easeincirc", "easeoutcirc", "easeinoutcirc",
    "circ", "easeinback", "easeoutback", "easeinoutback", "back",
    "overshoot", "easeinelastic", "easeoutelastic", "easeinoutelastic",
    "elastic", "easeinbounce", "easeoutbounce", "easeinoutbounce",
    "bounce", "snappy", "default",
}

COLOR_RE = re.compile(r"0[xX][0-9a-fA-F]{8}$")
XKB_RE = re.compile(r"[A-Za-z0-9_,+-]{0,128}$")
KEY_RE = re.compile(r"(?:[A-Za-z0-9_]{1,64}|code:[0-9]{1,3})$")
MOD_RE = re.compile(r"[A-Za-z0-9_]{1,32}$")


def _field(key, group, label, kind, default, *, minimum=None, maximum=None,
           options=None, hint=None, fmt=None):
    return {
        "key": key, "group": group, "label": label, "type": kind,
        "default": default, "min": minimum, "max": maximum,
        "options": options, "hint": hint, "fmt": fmt,
    }


SCHEMA = [
    # Tags
    _field("tag_num", "Tags", "Quantidade de tags", "int", 9,
           minimum=1, maximum=31, hint="De 1 a 31 áreas de trabalho."),
    _field("tag_gather", "Tags", "Agrupar tags vazias", "bool", False,
           hint="Compacta tags sem janelas quando habilitado."),

    # Layouts e geometria
    _field("circle_layout", "Layouts", "Layouts do ciclo de troca", "text", "",
           hint="Lista de layouts separada por vírgulas; vazio usa todos.",
           fmt="layout_list"),
    _field("new_is_master", "Layouts", "Novas janelas viram mestras", "bool", True),
    _field("default_master_factor", "Layouts", "Proporção da área mestra",
           "float", 0.55, minimum=0.1, maximum=0.9),
    _field("default_master_count", "Layouts", "Quantidade de janelas mestras",
           "int", 1, minimum=1, maximum=1000),
    _field("smart_gaps", "Layouts", "Remover espaços com janela única", "bool", False),
    _field("center_master_overspread", "Layouts",
           "Expandir mestra no centro sem pilha", "bool", False),
    _field("center_when_single_stack", "Layouts",
           "Centralizar mestra com pilha única", "bool", True),
    _field("scroller_structs", "Layouts", "Estruturas do scroller", "int", 20,
           minimum=0, maximum=1000),
    _field("scroller_default_proportion", "Layouts",
           "Proporção padrão do scroller", "float", 0.9,
           minimum=0.1, maximum=1.0),
    _field("scroller_default_proportion_single", "Layouts",
           "Proporção do scroller com janela única", "float", 1.0,
           minimum=0.1, maximum=1.0),
    _field("scroller_ignore_proportion_single", "Layouts",
           "Ignorar proporção única no scroller", "bool", True),
    _field("scroller_focus_center", "Layouts", "Centralizar janela focada",
           "bool", False),
    _field("scroller_prefer_center", "Layouts",
           "Centralizar apenas fora da vista", "bool", False),
    _field("scroller_prefer_overspread", "Layouts",
           "Permitir sobreposição no scroller", "bool", True),
    _field("edge_scroller_pointer_focus", "Layouts",
           "Foco por ponteiro na borda", "bool", True),
    _field("edge_scroller_focus_allow_speed", "Layouts",
           "Velocidade mínima do ponteiro na borda", "float", 0.0,
           minimum=0.0, maximum=1000.0),
    _field("scroller_proportion_preset", "Layouts",
           "Presets de proporção do scroller", "text", "0.5,0.8,1.0",
           hint="Valores entre 0.1 e 1.0 separados por vírgula.",
           fmt="float_list"),
    _field("dwindle_split_ratio", "Layouts", "Proporção base do dwindle",
           "float", 0.5, minimum=0.05, maximum=0.95),
    _field("dwindle_smart_split", "Layouts", "Divisão inteligente do dwindle",
           "bool", False),
    _field("dwindle_drop_simple_split", "Layouts",
           "Prévia simples ao soltar no dwindle", "bool", True),
    _field("dwindle_manual_split", "Layouts", "Divisão manual no dwindle",
           "bool", False),
    _field("dwindle_horizontal_split", "Layouts",
           "Lado da divisão horizontal", "int", 1, minimum=0, maximum=2,
           hint="0 segue o cursor, 1 à direita, 2 à esquerda."),
    _field("dwindle_vertical_split", "Layouts",
           "Lado da divisão vertical", "int", 1, minimum=0, maximum=2,
           hint="0 segue o cursor, 1 abaixo, 2 acima."),
    _field("dwindle_preserve_split", "Layouts",
           "Preservar orientação ao fechar", "bool", False),
    _field("monocle_tab_mode", "Layouts", "Abas no modo monóculo", "bool", True),
    _field("monocle_right_button_close", "Layouts",
           "Fechar aba com botão direito", "bool", False),
    _field("monocle_no_border", "Layouts", "Sem borda no monóculo", "bool", False),
    _field("monocle_no_gap", "Layouts", "Sem espaços no monóculo", "bool", False),
    _field("monocle_no_radius", "Layouts", "Sem cantos arredondados no monóculo",
           "bool", False),
    _field("deck_tab_mode", "Layouts", "Abas no layout deck", "bool", True),
    _field("gap_inner_horizontal", "Layouts", "Espaço interno horizontal",
           "int", 5, minimum=0, maximum=1000),
    _field("gap_inner_vertical", "Layouts", "Espaço interno vertical",
           "int", 5, minimum=0, maximum=1000),
    _field("gap_outer_horizontal", "Layouts", "Margem externa horizontal",
           "int", 10, minimum=0, maximum=1000),
    _field("gap_outer_vertical", "Layouts", "Margem externa vertical",
           "int", 10, minimum=0, maximum=1000),
    _field("no_border_when_single", "Layouts", "Sem borda com janela única",
           "bool", False),
    _field("no_radius_when_single", "Layouts",
           "Sem cantos arredondados com janela única", "bool", False),

    # Efeitos
    _field("animations", "Efeitos", "Animações de janelas", "bool", True),
    _field("layer_animations", "Efeitos", "Animações de camadas", "bool", False),
    _field("animation_type_open", "Efeitos", "Animação ao abrir", "choice",
           "slide", options=list(ANIMATION_TYPES)),
    _field("animation_type_close", "Efeitos", "Animação ao fechar", "choice",
           "slide", options=list(ANIMATION_TYPES)),
    _field("layer_animation_type_open", "Efeitos",
           "Animação de camada ao abrir", "choice", "slide",
           options=list(ANIMATION_TYPES)),
    _field("layer_animation_type_close", "Efeitos",
           "Animação de camada ao fechar", "choice", "slide",
           options=list(ANIMATION_TYPES)),
    _field("animation_fade_in", "Efeitos", "Fade ao abrir", "bool", True),
    _field("animation_fade_out", "Efeitos", "Fade ao fechar", "bool", True),
    _field("tag_animation_direction", "Efeitos",
           "Direção horizontal da animação de tags", "bool", True,
           hint="Desmarque para direção vertical."),
    _field("zoom_initial_ratio", "Efeitos", "Zoom inicial", "float", 0.4,
           minimum=0.1, maximum=1.0),
    _field("zoom_end_ratio", "Efeitos", "Zoom final", "float", 0.8,
           minimum=0.1, maximum=1.0),
    _field("fade_in_begin_opacity", "Efeitos", "Opacidade inicial do fade in",
           "float", 0.5, minimum=0.0, maximum=1.0),
    _field("fade_out_begin_opacity", "Efeitos", "Opacidade inicial do fade out",
           "float", 0.5, minimum=0.0, maximum=1.0),
    _field("animation_duration_move", "Efeitos", "Duração ao mover (ms)",
           "int", 500, minimum=0, maximum=50000),
    _field("animation_duration_open", "Efeitos", "Duração ao abrir (ms)",
           "int", 400, minimum=0, maximum=50000),
    _field("animation_duration_tag", "Efeitos", "Duração da troca de tag (ms)",
           "int", 300, minimum=0, maximum=50000),
    _field("animation_duration_close", "Efeitos", "Duração ao fechar (ms)",
           "int", 300, minimum=0, maximum=50000),
    _field("animation_duration_focus", "Efeitos", "Duração do foco (ms)",
           "int", 0, minimum=0, maximum=50000),
    _field("animation_duration_workspace_overview_open", "Efeitos",
           "Duração ao abrir a visão de workspaces (ms)", "int", 260,
           minimum=1, maximum=50000),
    _field("animation_duration_workspace_overview_close", "Efeitos",
           "Duração ao fechar a visão de workspaces (ms)", "int", 260,
           minimum=1, maximum=50000),
    _field("animation_duration_workspace_overview_move", "Efeitos",
           "Duração ao mover na visão de workspaces (ms)", "int", 382,
           minimum=1, maximum=50000),
]
for _curve, _default in (
    ("animation_curve_open", "0.46,1.0,0.29,0.99"),
    ("animation_curve_move", "0.46,1.0,0.29,0.99"),
    ("animation_curve_tag", "0.46,1.0,0.29,0.99"),
    ("animation_curve_close", "0.46,1.0,0.29,0.99"),
    ("animation_curve_focus", "0.46,1.0,0.29,0.99"),
    ("animation_curve_opacity_fade_in", "0.46,1.0,0.29,0.99"),
    ("animation_curve_opacity_fade_out", "0.5,0.5,0.5,0.5"),
    ("animation_curve_workspace_overview_open", "0.333333,1.0,0.666667,1.0"),
    ("animation_curve_workspace_overview_close", "0.333333,1.0,0.666667,1.0"),
    ("animation_curve_workspace_overview_move", "0.26,0.99,0.26,1.0"),
):
    SCHEMA.append(_field(
        _curve, "Efeitos", "Curva " + _curve.replace("animation_curve_", "")
        .replace("_", " "), "text", _default,
        hint="Curva Bézier x1,y1,x2,y2 ou nome de easing.", fmt="curve"))
SCHEMA.extend([
    _field("blur", "Efeitos", "Desfoque nas janelas", "bool", False),
    _field("blur_layer", "Efeitos", "Desfoque nas camadas", "bool", False),
    _field("blur_optimized", "Efeitos", "Desfoque otimizado", "bool", True),
    _field("blur_params_num_passes", "Efeitos", "Passadas do desfoque",
           "int", 1, minimum=0, maximum=10),
    _field("blur_params_radius", "Efeitos", "Raio do desfoque",
           "int", 5, minimum=0, maximum=100),
    _field("blur_params_noise", "Efeitos", "Ruído do desfoque",
           "float", 0.02, minimum=0.0, maximum=1.0),
    _field("blur_params_brightness", "Efeitos", "Brilho do desfoque",
           "float", 0.9, minimum=0.0, maximum=2.0),
    _field("blur_params_contrast", "Efeitos", "Contraste do desfoque",
           "float", 0.9, minimum=0.0, maximum=2.0),
    _field("blur_params_saturation", "Efeitos", "Saturação do desfoque",
           "float", 1.2, minimum=0.0, maximum=2.0),
    _field("shadows", "Efeitos", "Sombras nas janelas", "bool", False),
    _field("layer_shadows", "Efeitos", "Sombras nas camadas", "bool", False),
    _field("shadow_only_floating", "Efeitos",
           "Sombras apenas em janelas flutuantes", "bool", True),
    _field("shadows_size", "Efeitos", "Tamanho da sombra",
           "int", 10, minimum=0, maximum=100),
    _field("shadows_blur", "Efeitos", "Desfoque da sombra",
           "int", 15, minimum=0, maximum=100),
    _field("shadows_position_x", "Efeitos", "Deslocamento X da sombra",
           "int", 0, minimum=-1000, maximum=1000),
    _field("shadows_position_y", "Efeitos", "Deslocamento Y da sombra",
           "int", 0, minimum=-1000, maximum=1000),
    _field("shadows_color", "Efeitos", "Cor da sombra", "text", "0x000000ff",
           hint="Cor hexadecimal 0xRRGGBBAA.", fmt="color"),
    _field("border_radius", "Efeitos", "Raio dos cantos",
           "int", 0, minimum=0, maximum=100),
    _field("focused_opacity", "Efeitos", "Opacidade da janela focada",
           "float", 1.0, minimum=0.0, maximum=1.0),
    _field("unfocused_opacity", "Efeitos", "Opacidade da janela sem foco",
           "float", 1.0, minimum=0.0, maximum=1.0),
    _field("dim_enable", "Efeitos", "Escurecer janelas sem foco",
           "bool", False),
    _field("dim_focused_color", "Efeitos", "Cor do escurecimento focado",
           "text", "0x00000000", fmt="color"),
    _field("dim_unfocused_color", "Efeitos", "Cor do escurecimento sem foco",
           "text", "0x00000055", fmt="color"),
    _field("border_px", "Efeitos", "Espessura da borda",
           "int", 4, minimum=0, maximum=200),
])
for _key, _label, _default in (
    ("root_color", "Cor de fundo raiz", "0x323232ff"),
    ("border_color", "Cor da borda", "0x444444ff"),
    ("drop_color", "Cor de soltura", "0x8FBA7C55"),
    ("split_color", "Cor da divisão", "0xEB441EFF"),
    ("focus_color", "Cor do foco", "0xC66B25FF"),
    ("maximized_screen_color", "Cor da tela maximizada", "0x89aa61ff"),
    ("urgent_color", "Cor de urgência", "0xad401fff"),
    ("scratchpad_color", "Cor do bloco de notas", "0x516c93ff"),
    ("global_color", "Cor de janela global", "0xb153a7ff"),
    ("overlay_color", "Cor de sobreposição", "0x14a57cff"),
):
    SCHEMA.append(_field(_key, "Efeitos", _label, "text", _default,
                         hint="Cor hexadecimal 0xRRGGBBAA.", fmt="color"))

SCHEMA.extend([
    # Teclado
    _field("repeat_rate", "Layouts", "Taxa de repetição (Hz)", "int", 25,
           minimum=1, maximum=1000),
    _field("repeat_delay", "Layouts", "Atraso de repetição (ms)", "int", 600,
           minimum=1, maximum=20000),
    _field("numlock_on", "Layouts", "Num Lock ativado", "bool", False),
    _field("xkb_rules_layout", "Layouts", "Layout do teclado", "text", "us",
           hint="Ex.: us, br ou us,ru.", fmt="xkb"),
    _field("xkb_rules_variant", "Layouts", "Variante do teclado", "text", "",
           hint="Ex.: abnt2 ou intl.", fmt="xkb"),
    _field("xkb_rules_model", "Layouts", "Modelo do teclado", "text", "pc105",
           hint="Ex.: pc105 ou pc104.", fmt="xkb"),
    _field("xkb_rules_rules", "Layouts", "Regras do XKB", "text", "",
           hint="Regras opcionais do XKB.", fmt="xkb"),
    _field("xkb_rules_options", "Layouts", "Opções do XKB", "text", "",
           hint="Opções do XKB separadas por vírgula.", fmt="xkb"),
])
SCHEMA_MAP = {item["key"]: item for item in SCHEMA}

_TEXT = str


def _fail(message):
    raise ValueError(message)


def _check_filename(filename):
    if not isinstance(filename, str) or filename not in FILENAMES:
        _fail("Nome de arquivo do MangoWC inválido; use config.conf ou config.toml.")
    return FILENAMES[filename]


def _check_outputs(outputs):
    if not isinstance(outputs, (list, tuple)) or any(
            not isinstance(item, str) for item in outputs):
        _fail("A lista de saídas do MangoWC deve conter apenas nomes de telas.")
    if len(outputs) > 256:
        _fail("Lista de saídas do MangoWC inválida.")
    if len(set(outputs)) != len(outputs):
        _fail("Lista de saídas do MangoWC contém uma tela repetida.")
    for item in outputs:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", item):
            _fail("Nome de saída do MangoWC inválido.")
    return list(outputs)


def _check_text(text):
    if not isinstance(text, str):
        _fail("O texto da configuração do MangoWC deve ser uma string.")
    if len(text) > 4_000_000 or "\x00" in text:
        _fail("Configuração do MangoWC inválida ou grande demais.")
    return text


def _body(line):
    return line[:-2] if line.endswith("\r\n") else (
        line[:-1] if line.endswith(("\n", "\r")) else line)


def _ending(line):
    if line.endswith("\r\n"):
        return "\r\n"
    if line.endswith("\n"):
        return "\n"
    if line.endswith("\r"):
        return "\r"
    return ""


def _newline(text):
    return "\r\n" if "\r\n" in text else "\n"


def _managed_ranges(lines):
    ranges = []
    opened = None
    for index, line in enumerate(lines):
        marker = _body(line).strip()
        if marker == MANGO_START:
            if opened is not None:
                _fail("Bloco gerenciado da Ananta incompleto ou aninhado no MangoWC.")
            opened = index
        elif marker == MANGO_END:
            if opened is None:
                _fail("Marcador final do bloco gerenciado da Ananta sem início.")
            ranges.append((opened, index))
            opened = None
    if opened is not None:
        _fail("Bloco gerenciado da Ananta sem marcador final.")
    return ranges


def _in_ranges(index, ranges):
    return any(start < index < end for start, end in ranges)


def _strip_conf_comment(line):
    result = []
    quote = ""
    index = 0
    while index < len(line):
        char = line[index]
        if quote:
            result.append(char)
            if char == "\\" and quote == '"' and index + 1 < len(line):
                result.append(line[index + 1])
                index += 2
                continue
            if char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
            result.append(char)
        elif char == "#":
            break
        else:
            result.append(char)
        index += 1
    return "".join(result)


def _strip_quotes(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _strip_toml_comment(line):
    result = []
    quote = ""
    index = 0
    while index < len(line):
        char = line[index]
        if quote:
            result.append(char)
            if quote == '"' and char == "\\" and index + 1 < len(line):
                result.append(line[index + 1])
                index += 2
                continue
            if char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
            result.append(char)
        elif char == "#":
            break
        else:
            result.append(char)
        index += 1
    return "".join(result)


def _comment_start(body, toml=False):
    quote = ""
    index = 0
    while index < len(body):
        char = body[index]
        if quote:
            if quote == '"' and char == "\\" and index + 1 < len(body):
                index += 2
                continue
            if char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
        elif char == "#" and (toml or (index > 0 and body[index - 1].isspace())):
            return index
        index += 1
    return None


def _comment_suffix(body, toml=False):
    index = _comment_start(body, toml)
    if index is None:
        return ""
    space = " " if index > 0 and body[index - 1].isspace() else ""
    return space + body[index:]


def _find_unquoted(text, wanted):
    quote = ""
    index = 0
    while index < len(text):
        char = text[index]
        if quote:
            if quote == '"' and char == "\\" and index + 1 < len(text):
                index += 2
                continue
            if char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
        elif char == wanted:
            return index
        index += 1
    return -1


def _toml_unquote(token):
    token = token.strip()
    if len(token) >= 2 and token[0] == token[-1] and token[0] in "\"'":
        if token[0] == '"':
            try:
                value = json.loads(token)
                if isinstance(value, str):
                    return value
            except ValueError:
                pass
        return token[1:-1]
    return token


def _split_toml_value(text):
    """Split a TOML array/list body into raw element strings."""
    parts = []
    depth = 0
    quote = ""
    start = 0
    index = 0
    while index < len(text):
        char = text[index]
        if quote:
            if quote == '"' and char == "\\" and index + 1 < len(text):
                index += 2
                continue
            if char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
        elif char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
        elif char == "," and depth == 0:
            parts.append(text[start:index])
            start = index + 1
        index += 1
    tail = text[start:]
    if tail.strip():
        parts.append(tail)
    return [part.strip() for part in parts if part.strip()]


def _toml_parse_value(raw):
    value = raw.strip()
    if value.startswith("["):
        end = value.rfind("]")
        if end < 0:
            _fail("Lista TOML incompleta no MangoWC.")
        return [_toml_parse_value(item) for item in _split_toml_value(value[1:end])]
    if len(value) >= 2 and value[0] == value[-1] == '"':
        try:
            decoded = json.loads(value)
        except ValueError:
            decoded = value[1:-1]
        return decoded
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1]
    lowered = value.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if re.fullmatch(r"[+-]?[0-9]+", value):
        try:
            return int(value)
        except ValueError:
            return value
    if re.fullmatch(r"[+-]?(?:[0-9]+\.[0-9]*|\.[0-9]+|[0-9]+[eE][+-]?[0-9]+|[0-9]+\.[0-9]*[eE][+-]?[0-9]+)", value):
        try:
            number = float(value)
            return number if math.isfinite(number) else value
        except ValueError:
            return value
    return value


def _toml_value_complete(raw):
    depth = 0
    quote = ""
    index = 0
    while index < len(raw):
        char = raw[index]
        if quote:
            if quote == '"' and char == "\\" and index + 1 < len(raw):
                index += 2
                continue
            if char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
        elif char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth < 0:
                return True
        index += 1
    return depth <= 0 and not quote


def _split_conf_bind_value(value):
    value = _strip_quotes(value)
    parts = value.split(",", 2)
    if len(parts) < 3:
        return None
    return parts[0].strip(), parts[1].strip(), parts[2]


def _ananta_action(args):
    if not isinstance(args, str):
        return None
    try:
        tokens = shlex.split(args)
    except ValueError:
        return None
    for index, token in enumerate(tokens):
        if token.rsplit("/", 1)[-1] == "ananta-mangowc":
            if (index + 2 < len(tokens) and tokens[index + 1] == "action"
                    and tokens[index + 2] in ACTIONS and index + 3 == len(tokens)):
                return tokens[index + 2]
            return None
    return None


def _parse_rule_pairs(value):
    pairs = []
    if not isinstance(value, str):
        value = _scalar_text(value)
    for token in value.split(","):
        token = token.strip()
        if not token:
            continue
        colon = token.find(":")
        if colon < 0:
            continue
        key = token[:colon].strip()
        val = token[colon + 1:].strip()
        if key:
            pairs.append((key, val))
    return pairs


def _scalar_text(value):
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, float):
        if not math.isfinite(value):
            return ""
        return str(value)
    if isinstance(value, list):
        return ",".join(_scalar_text(item) for item in value)
    return str(value)


def _parse_conf(lines, managed):
    doc = {
        "format": "conf", "values": {}, "bind_lines": [], "rules": [],
        "sections": [], "starts": {}, "ends": {},
    }
    keymode = "default"
    for index, line in enumerate(lines):
        body = _body(line)
        stripped = body.strip()
        if not stripped or stripped.startswith("#"):
            continue
        cleaned = _strip_conf_comment(body)
        if "=" not in cleaned:
            continue
        eq = cleaned.find("=")
        key = cleaned[:eq].strip()
        raw_value = cleaned[eq + 1:].strip()
        if not key or any(ord(c) < 32 for c in key):
            continue
        value = _strip_quotes(raw_value)
        if key == "key_mode":
            keymode = value or "default"
            continue
        bind_match = re.fullmatch(r"bind([slrpcn]*)", key, re.I)
        if bind_match:
            split = _split_conf_bind_value(raw_value)
            if split:
                mods, pressed, rest = split
                func, _, args = rest.partition(",")
                action = None
                if func.strip() in ("spawn", "spawn_shell"):
                    action = _ananta_action(args)
                doc["bind_lines"].append({
                    "style": "conf", "line": index, "keyword": key.lower(),
                    "mode": keymode, "mods": mods, "key": pressed,
                    "rest": rest, "func": func.strip(), "args": args,
                    "action": action, "managed": _in_ranges(index, managed),
                    "eq": eq,
                })
            continue
        if key in RULE_TYPES:
            doc["rules"].append({
                "style": "conf", "type": key, "start": index, "end": index,
                "pairs": _parse_rule_pairs(value), "raw": value,
            })
            continue
        if key == "env" or key == "var" or key.startswith("bind") or key.startswith("mousebind") \
                or key.startswith("axisbind") or key.startswith("gesturebind") \
                or key.startswith("switchbind") or key in ("source", "source_optional"):
            continue
        doc["values"].setdefault(key, []).append({
            "start": index, "end": index, "value": value, "raw": raw_value,
            "style": "conf", "key": key,
        })
    return doc


def _toml_header(line):
    stripped = line.strip()
    if stripped.startswith("[[") and stripped.endswith("]]"):
        return stripped[2:-2].strip(), True
    if stripped.startswith("[") and stripped.endswith("]"):
        return stripped[1:-1].strip(), False
    return None, False


_FLAG_CHARS = {
    "sym": "s", "lock": "l", "release": "r", "pass": "p",
    "conflict": "c", "norepeat": "n",
}


def _toml_bind_section(name):
    bases = ("keybind", "bind", "mousebind", "axisbind", "gesturebind", "switchbind")
    base = None
    suffix = ""
    for prefix in bases:
        if name == prefix:
            base = "bind" if prefix == "keybind" else prefix
            suffix = ""
            break
        if name.startswith(prefix + "."):
            base = "bind" if prefix == "keybind" else prefix
            suffix = name[len(prefix) + 1:]
            break
    if base is None:
        return None
    segments = [part.strip() for part in suffix.split(".") if part.strip()]
    mode = segments[0] if segments else "default"
    flags = ""
    for segment in segments[1:]:
        if segment not in _FLAG_CHARS:
            return None
        flags += _FLAG_CHARS[segment]
    return base + flags, mode


def _parse_toml(lines, managed):
    doc = {
        "format": "toml", "values": {}, "bind_lines": [], "rules": [],
        "sections": [], "starts": {}, "ends": {},
    }
    section = {"kind": "none", "mode": "default", "keyword": "bind"}
    current_rule = None
    global_sections = []

    def flush_rule():
        nonlocal current_rule
        if current_rule is not None:
            if current_rule["entries"] or current_rule["header"] is not None:
                doc["rules"].append(current_rule)
            current_rule = None

    index = 0
    while index < len(lines):
        body = _body(lines[index])
        cleaned_line = _strip_toml_comment(body)
        stripped = cleaned_line.strip()
        if not stripped:
            index += 1
            continue
        if stripped.startswith("["):
            flush_rule()
            name, _is_array = _toml_header(stripped)
            if name is None:
                _fail("Cabeçalho TOML inválido na configuração do MangoWC.")
            lower = name.lower()
            doc["sections"].append({"name": lower, "line": index})
            if lower == "global":
                section = {"kind": "global", "mode": "default", "keyword": "bind"}
                global_sections.append(index)
            elif lower == "env":
                section = {"kind": "env", "mode": "default", "keyword": "bind"}
            elif lower == "var":
                section = {"kind": "var", "mode": "default", "keyword": "bind"}
            elif lower.startswith("rule."):
                rule_type = lower[5:]
                if rule_type not in RULE_TYPES:
                    _fail("Tipo de regra TOML desconhecido no MangoWC.")
                section = {"kind": "rule", "mode": "default", "keyword": "bind"}
                current_rule = {
                    "style": "toml", "type": rule_type, "header": index,
                    "start": index, "end": index, "entries": [],
                }
            elif lower in RULE_TYPES:
                section = {"kind": "rule", "mode": "default", "keyword": "bind"}
                current_rule = {
                    "style": "toml", "type": lower, "header": index,
                    "start": index, "end": index, "entries": [],
                }
            else:
                bind = _toml_bind_section(lower)
                if bind is not None:
                    keyword, mode = bind
                    section = {"kind": "bind", "mode": mode, "keyword": keyword}
                else:
                    section = {"kind": "other", "mode": "default", "keyword": "bind"}
            index += 1
            continue

        eq = _find_unquoted(body, "=")
        if eq < 0:
            index += 1
            continue
        start = index
        combined = cleaned_line[eq + 1:]
        end = index
        while not _toml_value_complete(combined) and end + 1 < len(lines):
            end += 1
            next_line = _strip_toml_comment(_body(lines[end]))
            combined += "\n" + next_line
        key_raw = cleaned_line[:eq].strip()
        key = _toml_unquote(key_raw)
        value_text = combined.strip()
        value = _toml_parse_value(value_text)
        index = end + 1

        if section["kind"] == "rule" and current_rule is not None:
            current_rule["entries"].append({
                "key": key, "value": value, "raw": value_text,
                "start": start, "end": end,
            })
            current_rule["end"] = end
            continue
        if section["kind"] == "bind":
            combo_key = key
            values = value if isinstance(value, list) else [value]
            action = None
            for item in values:
                if isinstance(item, str):
                    rest = item
                    func, _, args = rest.partition(",")
                    if func.strip() in ("spawn", "spawn_shell"):
                        action = _ananta_action(args)
                        if action:
                            break
            leading = len(body) - len(body.lstrip())
            key_end = leading + len(body[leading:eq].rstrip())
            doc["bind_lines"].append({
                "style": "toml", "line": start, "line_end": end,
                "keyword": section["keyword"], "mode": section["mode"],
                "combo": combo_key, "value": value, "values": values,
                "action": action, "managed": _in_ranges(start, managed),
                "key_start": leading, "key_end": key_end,
            })
            continue
        if section["kind"] in ("none", "global") and current_rule is None:
            doc["values"].setdefault(key, []).append({
                "start": start, "end": end, "value": value, "raw": value_text,
                "style": "toml", "key": key,
            })
            continue
        # env/var/outros: preservados, não editados pelo editor.

    flush_rule()
    doc["global_sections"] = global_sections
    return doc


def _parse(text, fmt):
    lines = text.splitlines(keepends=True)
    managed = _managed_ranges(lines)
    doc = _parse_conf(lines, managed) if fmt == "conf" else _parse_toml(lines, managed)
    doc["lines"] = lines
    doc["managed"] = managed
    return doc


def _current_value(doc, key):
    occurrences = doc["values"].get(key)
    if not occurrences:
        missing = True
        return missing, None
    raw = occurrences[-1]["value"]
    if isinstance(raw, list):
        # Listas nativas (curvas, presets, circle_layout) são expostas como
        # texto separado por vírgula, igual ao formato .conf.
        raw = ",".join(_scalar_text(item) for item in raw)
    return False, raw


def _coerce_read(spec, raw):
    kind = spec["type"]
    try:
        if kind == "bool":
            if isinstance(raw, bool):
                return raw
            if isinstance(raw, (int, float)) and not isinstance(raw, bool):
                return bool(raw) if raw in (0, 1) else spec["default"]
            text = str(raw).strip().strip("\"'").lower()
            if text in ("1", "true", "yes", "on"):
                return True
            if text in ("0", "false", "no", "off"):
                return False
            return spec["default"]
        if kind == "int":
            if isinstance(raw, bool):
                return spec["default"]
            if isinstance(raw, int):
                value = raw
            elif isinstance(raw, float) and raw.is_integer():
                value = int(raw)
            else:
                text = str(raw).strip().strip("\"'")
                if not re.fullmatch(r"[+-]?[0-9]+", text):
                    return spec["default"]
                value = int(text)
            if spec["min"] is not None:
                value = max(spec["min"], value)
            if spec["max"] is not None:
                value = min(spec["max"], value)
            return value
        if kind == "float":
            if isinstance(raw, bool):
                return spec["default"]
            if isinstance(raw, (int, float)):
                value = float(raw)
            else:
                text = str(raw).strip().strip("\"'")
                if not text:
                    return spec["default"]
                value = float(text)
            if not math.isfinite(value):
                return spec["default"]
            if spec["min"] is not None:
                value = max(spec["min"], value)
            if spec["max"] is not None:
                value = min(spec["max"], value)
            return value
        if kind == "choice":
            text = str(raw).strip().strip("\"'")
            return text if text in spec["options"] else spec["default"]
        # text
        if isinstance(raw, list):
            if spec["fmt"] == "layout_list":
                return ",".join(str(item) for item in raw)
            return ",".join(_scalar_text(item) for item in raw)
        text = str(raw).strip().strip("\"'")
        if spec["fmt"] == "xkb":
            return text if XKB_RE.fullmatch(text) else spec["default"]
        return text
    except (TypeError, ValueError, OverflowError):
        return spec["default"]


def _validate_value(spec, value):
    kind = spec["type"]
    if kind == "bool":
        if type(value) is not bool:
            _fail(f"Valor inválido para {spec['label']}; use verdadeiro ou falso.")
        return value
    if kind == "int":
        if type(value) is not int:
            _fail(f"Valor inválido para {spec['label']}; use um número inteiro.")
        if spec["min"] is not None and value < spec["min"] or \
                spec["max"] is not None and value > spec["max"]:
            _fail(f"Valor fora do intervalo permitido para {spec['label']}.")
        return value
    if kind == "float":
        if type(value) not in (int, float) or isinstance(value, bool):
            _fail(f"Valor inválido para {spec['label']}; use um número.")
        number = float(value)
        if not math.isfinite(number):
            _fail(f"Valor inválido para {spec['label']}.")
        if spec["min"] is not None and number < spec["min"] - 1e-12 or \
                spec["max"] is not None and number > spec["max"] + 1e-12:
            _fail(f"Valor fora do intervalo permitido para {spec['label']}.")
        return number
    if kind == "choice":
        if not isinstance(value, str) or value not in spec["options"]:
            _fail(f"Escolha inválida para {spec['label']}.")
        return value
    if not isinstance(value, str):
        _fail(f"Valor de texto inválido para {spec['label']}.")
    if len(value) > 512 or any(ord(char) < 32 or char == "\x7f" for char in value):
        _fail(f"Texto inválido para {spec['label']}.")
    fmt = spec["fmt"]
    if fmt == "color":
        if not COLOR_RE.fullmatch(value):
            _fail(f"Cor inválida para {spec['label']}; use 0xRRGGBBAA.")
    elif fmt == "layout_list":
        if value == "":
            return value
        items = [item.strip() for item in value.split(",")]
        if any(not item for item in items) or any(item not in LAYOUTS for item in items):
            _fail(f"Lista de layouts inválida para {spec['label']}.")
        if len(set(items)) != len(items):
            _fail(f"Layout repetido em {spec['label']}.")
    elif fmt == "float_list":
        if value == "":
            return value
        items = [item.strip() for item in value.split(",")]
        numbers = []
        for item in items:
            if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?|\.[0-9]+", item):
                _fail(f"Lista numérica inválida para {spec['label']}.")
            number = float(item)
            if not (0.0 < number <= 1.0):
                _fail(f"Proporção inválida para {spec['label']}; use valores entre 0 e 1.")
            numbers.append(number)
        return ",".join(str(number) for number in numbers)
    elif fmt == "curve":
        text = value.strip()
        if text.lower() in EASING_NAMES:
            return text.lower()
        tokens = [item.strip() for item in text.split(",")]
        if len(tokens) != 4:
            _fail(f"Curva de animação inválida para {spec['label']}.")
        for token in tokens:
            if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", token):
                _fail(f"Curva de animação inválida para {spec['label']}.")
            number = float(token)
            if not math.isfinite(number) or number < 0:
                _fail(f"Curva de animação inválida para {spec['label']}.")
        return ",".join(tokens)
    elif fmt == "xkb":
        if "#" in value or ";" in value or "\\" in value or "\"" in value or "'" in value:
            _fail(f"Valor inválido para {spec['label']}.")
        if not XKB_RE.fullmatch(value):
            _fail(f"Valor inválido para {spec['label']}.")
    else:
        if any(char in value for char in "\r\n\0"):
            _fail(f"Texto inválido para {spec['label']}.")
    return value


def _format_toml_string(value):
    return json.dumps(value, ensure_ascii=False)


def _format_value(spec, value, fmt):
    kind = spec["type"]
    if kind == "bool":
        return ("true" if value else "false") if fmt == "toml" else ("1" if value else "0")
    if kind == "int":
        return str(value)
    if kind == "float":
        return format(value, ".12g") if not value.is_integer() else f"{value:.1f}"
    if kind == "choice":
        return _format_toml_string(value) if fmt == "toml" else value
    fmt_name = spec["fmt"]
    if fmt == "toml":
        if fmt_name == "layout_list":
            if value == "":
                return "[]"
            return "[" + ", ".join(_format_toml_string(item.strip())
                                   for item in value.split(",")) + "]"
        if fmt_name == "float_list":
            if value == "":
                return "[]"
            return "[" + ", ".join(item.strip() for item in value.split(",")) + "]"
        if fmt_name == "curve":
            if value in EASING_NAMES:
                return _format_toml_string(value)
            return "[" + ", ".join(item.strip() for item in value.split(",")) + "]"
        return _format_toml_string(value)
    return value


def _render_line_ending(old_line):
    return _ending(old_line)


def _replace_or_insert_global(lines, fmt, key, rendered, doc):
    doc = _parse("".join(lines), fmt)
    occurrences = doc["values"].get(key, [])
    if occurrences:
        first = occurrences[0]
        old_line = lines[first["start"]]
        ending = _ending(old_line)
        old_last = lines[first["end"]]
        suffix = _comment_suffix(_body(old_last), fmt == "toml")
        if fmt == "conf":
            leading = old_line[:len(old_line) - len(old_line.lstrip())]
            new_line = f"{leading}{key}={rendered}{suffix}{ending}"
        else:
            leading = old_line[:len(old_line) - len(old_line.lstrip())]
            new_line = f"{leading}{key} = {rendered}{suffix}{ending}"
        lines[first["start"]:first["end"] + 1] = [new_line]
        # Remove duplicatas restantes com base em uma nova leitura.
        current = _parse("".join(lines), fmt)
        duplicates = current["values"].get(key, [])
        for occurrence in reversed(duplicates[1:]):
            del lines[occurrence["start"]:occurrence["end"] + 1]
        return lines

    newline = _newline("".join(lines))
    if fmt == "conf":
        inserted = f"{key}={rendered}{newline}"
        managed = doc["managed"]
        insert_at = managed[0][0] if managed else len(lines)
        _insert_line(lines, insert_at, inserted, newline)
        return lines

    # TOML: usa uma tabela [global] externa se existir; caso contrário cria
    # uma nova seção antes da primeira tabela/bloco gerenciado.
    external_global = None
    for section in doc["sections"]:
        if section["name"] == "global" and not _in_ranges(section["line"], doc["managed"]):
            external_global = section
            break
    if external_global is not None:
        start = external_global["line"]
        insert_at = len(lines)
        for section in doc["sections"]:
            if section["line"] > start:
                insert_at = section["line"]
                break
        if doc["managed"]:
            for block_start, _block_end in doc["managed"]:
                if block_start > start and block_start < insert_at:
                    insert_at = block_start
        _insert_line(lines, insert_at, f"{key} = {rendered}{newline}", newline)
        return lines
    sections = [section for section in doc["sections"]]
    insert_at = sections[0]["line"] if sections else len(lines)
    if doc["managed"]:
        insert_at = min(insert_at, doc["managed"][0][0])
    block = [f"[global]{newline}", f"{key} = {rendered}{newline}"]
    _insert_lines(lines, insert_at, block, newline)
    return lines


def _insert_line(lines, index, line, newline):
    _insert_lines(lines, index, [line], newline)


def _insert_lines(lines, index, new_lines, newline):
    if index == len(lines) and lines and not lines[-1].endswith(("\n", "\r")):
        lines[-1] = lines[-1] + newline
    for offset, line in enumerate(new_lines):
        lines.insert(index + offset, line)


def _render_global(text, fmt, key, value):
    doc = _parse(text, fmt)
    occurrences = doc["values"].get(key)
    spec = SCHEMA_MAP[key]
    missing, raw = _current_value(doc, key)
    coerced = spec["default"] if missing else _coerce_read(spec, raw)
    unchanged = (coerced == value or
                 (isinstance(value, float) and isinstance(coerced, (int, float))
                  and not isinstance(coerced, bool)
                  and abs(coerced - value) < 1e-12))
    if unchanged and not occurrences:
        return text
    if occurrences and len(occurrences) == 1 and unchanged:
        return text
    lines = doc["lines"][:]
    rendered = _format_value(spec, value, fmt)
    _replace_or_insert_global(lines, fmt, key, rendered, doc)
    return "".join(lines)


def _applicable_rules(doc, rule_type, outputs=()):
    result = []
    for rule in doc["rules"]:
        if rule["type"] != rule_type:
            continue
        rule["_map"] = _rule_map(rule)
        result.append(rule)
    return result


def _rule_map(rule):
    if rule["style"] == "conf":
        return list(rule.get("pairs", []))
    return [(entry["key"], _scalar_text(entry["value"]))
            for entry in rule.get("entries", [])]


def _rule_pairs_dict(rule):
    mapping = {}
    for key, value in _rule_map(rule):
        mapping[key] = value
    return mapping


def _rule_effective_tag_layouts(doc, outputs=()):
    layouts = {index: "tile" for index in range(1, 32)}
    for rule in _applicable_rules(doc, "tag_rule", outputs):
        mapping = _rule_pairs_dict(rule)
        rule_id = mapping.get("id")
        if rule_id is None:
            continue
        if rule_id == "*":
            targets = range(1, 32)
        else:
            try:
                target = int(rule_id)
            except ValueError:
                continue
            if not 1 <= target <= 31:
                continue
            targets = (target,)
        monitor_keys = ("monitor_name", "monitor_make", "monitor_model",
                        "monitor_serial")
        if any(key in mapping for key in monitor_keys):
            monitor = mapping.get("monitor_name", "")
            if not outputs or not any(
                    output == monitor or (monitor and re.search(monitor, output))
                    for output in outputs):
                continue
        layout = mapping.get("layout_name")
        if layout in LAYOUTS:
            for target in targets:
                layouts[target] = layout
    return layouts


def _rule_normalized(rule):
    return ",".join(f"{key}:{value}" for key, value in _rule_map(rule))


_MOD_ALIASES = {
    "super": "SUPER", "mod4": "SUPER", "logo": "SUPER", "win": "SUPER",
    "ctrl": "CTRL", "control": "CTRL",
    "alt": "ALT", "mod1": "ALT",
    "shift": "SHIFT", "hyper": "HYPER", "none": "NONE",
}


def _parse_shortcut(combo):
    if not isinstance(combo, str):
        _fail("Atalho inválido: informe uma combinação de teclas.")
    if len(combo) > 128 or any(ord(char) < 32 or char == "\x7f" for char in combo):
        _fail("Atalho inválido: contém caracteres não permitidos.")
    if "," in combo or ";" in combo or "#" in combo or "=" in combo:
        _fail("Atalho inválido: informe no formato SUPER+tecla.")
    parts = [part.strip() for part in combo.split("+")]
    if len(parts) < 1 or any(not part for part in parts):
        _fail("Atalho inválido: informe no formato SUPER+tecla.")
    key = parts[-1]
    if not KEY_RE.fullmatch(key):
        _fail("Atalho inválido: tecla não reconhecida.")
    mods = []
    seen = set()
    none_seen = False
    for token in parts[:-1]:
        if not MOD_RE.fullmatch(token):
            _fail("Atalho inválido: modificador não reconhecido.")
        mod = _MOD_ALIASES.get(token.lower())
        if mod is None:
            _fail("Atalho inválido: modificador não reconhecido.")
        if mod == "NONE":
            if seen or none_seen:
                _fail("Atalho inválido: NONE não pode ser combinado com outros modificadores.")
            none_seen = True
            continue
        if none_seen:
            _fail("Atalho inválido: NONE não pode ser combinado com outros modificadores.")
        if mod in seen:
            _fail("Atalho inválido: modificador repetido.")
        seen.add(mod)
        mods.append(token)
    if not mods and _MOD_ALIASES.get(key.lower()) in (
            "SUPER", "CTRL", "ALT", "SHIFT", "HYPER", "NONE"):
        _fail("Atalho inválido: informe uma tecla além do modificador.")
    return tuple(mods), key


def _parse_conf_combo(mods, key):
    mod_tokens = [token.strip() for token in re.split(r"\+", mods or "")
                  if token.strip() and token.strip().lower() != "none"]
    combo = "+".join([*mod_tokens, key.strip()]) if mod_tokens else key.strip()
    return _parse_shortcut(combo)


def _combo_from_record(record):
    if record["style"] == "conf":
        return _parse_conf_combo(record["mods"], record["key"])
    return _parse_shortcut(record["combo"])


def _combo_text(parsed):
    mods, key = parsed
    return "+".join([*mods, key]) if mods else key


def _combo_identity(parsed):
    mods, key = parsed
    return frozenset(_MOD_ALIASES.get(mod.lower(), mod.upper()) for mod in mods), key.lower()


def _bind_identity(record):
    try:
        if record["style"] == "conf":
            return _combo_identity(_parse_conf_combo(record["mods"], record["key"]))
        return _combo_identity(_parse_shortcut(record["combo"]))
    except ValueError:
        return None


def _slot(doc):
    """Mapa de atalhos gerados pela Ananta presentes no bloco gerenciado."""
    slots = {}
    for record in doc["bind_lines"]:
        action = record.get("action")
        if not action:
            continue
        try:
            parsed = _combo_from_record(record)
        except ValueError:
            continue
        if action in slots:
            # Mantém a primeira ocorrência; duplicatas não geram campos extras.
            continue
        slots[action] = (record, parsed)
    return slots


def _global_fields(doc):
    result = []
    for spec in SCHEMA:
        missing, raw = _current_value(doc, spec["key"])
        value = spec["default"] if missing else _coerce_read(spec, raw)
        item = {
            "key": spec["key"], "group": spec["group"],
            "label": spec["label"], "type": spec["type"], "value": value,
        }
        if spec["type"] in ("int", "float"):
            item["min"] = spec["min"]
            item["max"] = spec["max"]
        if spec["type"] == "choice":
            item["options"] = list(spec["options"])
        if spec["hint"]:
            item["hint"] = spec["hint"]
        result.append(item)
    return result


def _motion_preset(doc):
    values = {field["key"]: field["value"] for field in _global_fields(doc)}
    if values["animations"] is False:
        return None
    for preset in PRESET_IDS:
        if all(values[key] == _coerce_read(SCHEMA_MAP[key], value)
               for key, value in mango_motion(preset).items()):
            return preset
    return None


def _motion_preset_field(doc):
    preset = _motion_preset(doc)
    return {
        "key": MOTION_PRESET_KEY,
        "group": "Efeitos",
        "label": "Perfil de movimento da Ananta",
        "type": "choice",
        "value": MOTION_PRESET_LABELS[preset] if preset else MOTION_PRESET_CUSTOM,
        "options": ([MOTION_PRESET_CUSTOM] if preset is None else [])
        + list(MOTION_PRESET_LABELS.values()),
        "hint": "Curvas e durações nativas do MangoWC alinhadas ao movimento da shell.",
    }


def _tag_layout_fields(doc, outputs):
    layouts = _rule_effective_tag_layouts(doc, outputs)
    tag_num = 9
    occurrences = doc["values"].get("tag_num")
    if occurrences:
        tag_num = _coerce_read(SCHEMA_MAP["tag_num"],
                               _current_value(doc, "tag_num")[1])
    result = []
    for tag in range(1, tag_num + 1):
        result.append({
            "key": f"tag_layout_{tag}", "group": "Tags",
            "label": f"Layout da tag {tag}", "type": "choice",
            "value": layouts.get(tag, "tile"), "options": list(LAYOUTS),
            "hint": "Aplicado por tag_rule sem alterar as demais opções da regra.",
        })
    return result


_RULE_SHORT = {
    "tag_rule": "tag", "layer_rule": "layer", "window_rule": "window",
    "window_rule_once": "window_once", "monitor_rule": "monitor",
    "device_rule": "device",
}
_RULE_LABEL = {
    "tag_rule": "Regra de tag", "layer_rule": "Regra de camada",
    "window_rule": "Regra de janela",
    "window_rule_once": "Regra de janela única",
    "monitor_rule": "Regra de monitor", "device_rule": "Regra de dispositivo",
}


def _rule_fields(doc):
    result = []
    counters = {}
    for rule in doc["rules"]:
        rule_type = rule["type"]
        short = _RULE_SHORT[rule_type]
        counters[short] = counters.get(short, 0) + 1
        index = counters[short]
        result.append({
            "key": f"rule_{short}_{index}", "group": "Regras",
            "label": f"{_RULE_LABEL[rule_type]} {index}", "type": "text",
            "value": _rule_normalized(rule),
            "hint": "Pares chave:valor separados por vírgula; vazio remove a regra.",
        })
    for short, label, hint in (
        ("tag", "Nova regra de tag", "Ex.: id:1,layout_name:scroller"),
        ("layer", "Nova regra de camada", "Ex.: layer_name:rofi,animation_type_open:zoom"),
        ("window", "Nova regra de janela", "Ex.: app_id:firefox,is_floating:1"),
        ("window_once", "Nova regra de janela única", "Ex.: title:mpv,is_floating:1"),
        ("monitor", "Nova regra de monitor", "Ex.: name:eDP-1,scale:1"),
    ):
        result.append({
            "key": f"new_rule_{short}", "group": "Regras",
            "label": label, "type": "text", "value": "", "hint": hint,
        })
    return result


def _shortcut_fields(doc):
    result = []
    slots = _slot(doc)
    labels = {
        "menu": "Abrir menu", "controls": "Abrir controles",
        "notices": "Abrir notificações", "settings": "Abrir ajustes",
        "power-menu": "Abrir menu de energia",
    }
    for action in ACTIONS:
        value = _combo_text(slots[action][1]) if action in slots else ""
        result.append({
            "key": "shortcut_" + action.replace("-", "_"),
            "group": "Atalhos",
            "label": f"Atalho para {labels[action].lower()}",
            "type": "text", "value": value,
            "hint": "Combinação no formato SUPER+tecla; conflitos são recusados.",
        })
    return result


def fields(text, *, filename, outputs):
    """Lê a configuração e devolve os campos editáveis do editor MangoWC."""
    fmt = _check_filename(filename)
    _check_outputs(outputs)
    text = _check_text(text)
    doc = _parse(text, fmt)
    result = _global_fields(doc)
    result.insert(next(index for index, field in enumerate(result)
                       if field["key"] == "animations"), _motion_preset_field(doc))
    result.extend(_tag_layout_fields(doc, outputs))
    result.extend(_rule_fields(doc))
    result.extend(_shortcut_fields(doc))
    return result


# ----- Validação de regras -------------------------------------------------

_RULE_STRING_KEYS = {
    "tag_rule": {"layout_name": "layout", "monitor_name": "text",
                 "monitor_make": "text", "monitor_model": "text",
                 "monitor_serial": "text"},
    "layer_rule": {"layer_name": "text"},
    "window_rule": {"app_id": "text", "title": "text", "monitor": "text",
                    "global_key_binding": "text"},
    "window_rule_once": {"app_id": "text", "title": "text", "monitor": "text",
                         "global_key_binding": "text"},
    "monitor_rule": {"name": "text", "make": "text", "model": "text",
                     "serial": "text", "icc": "text"},
    "device_rule": {"type": "text", "name": "text", "vendor": "text",
                    "product": "text", "monitor": "text"},
}
_RULE_BOOL_KEYS = {
    "tag_rule": {"no_render_border", "open_as_floating", "no_hide",
                 "scroller_ignore_proportion_single"},
    "layer_rule": {"shield_when_capture", "no_blur", "no_animation", "no_shadow"},
    "window_rule": {
        "is_floating", "stay_focused", "is_fullscreen", "is_maximized",
        "is_fake_fullscreen", "is_global", "is_overlay", "is_open_silent",
        "is_tag_silent", "no_border", "no_shadow", "no_radius", "no_animation",
        "no_focus", "no_fade_in", "no_fade_out", "no_force_center", "no_blur",
        "is_named_scratchpad", "is_unmanaged_global", "is_term", "no_swallow",
        "allow_csd", "confine_pointer", "force_tearing", "ignore_maximize",
        "ignore_minimize", "force_fakemaximize", "force_tiled_state",
        "idle_inhibit_when_focus", "vrr_only_fullscreen", "force_render",
        "activation_bypass", "allow_shortcuts_inhibit", "no_size_hint",
        "shield_when_capture",
    },
    "monitor_rule": {"vrr", "hdr", "hdr_force", "disable", "primary", "custom"},
    "device_rule": {
        "tap_to_click", "tap_and_drag", "drag_lock", "left_handed",
        "middle_button_emulation", "disable_while_typing", "natural_scrolling",
        "map_focus_monitor", "accel_profile", "scroll_method",
        "send_events_mode", "button_map", "click_method", "scroll_button",
        "disable_trackpad", "tap_and_drag",
    },
}
_RULE_INT_RULES = {
    "tag_rule": {"id": (0, 31), "master_count": (1, 99)},
    "window_rule": {"offset_x": (-999, 999), "offset_y": (-999, 999),
                    "repeat_rate": (1, 1000), "repeat_delay": (1, 20000)},
    "window_rule_once": {"offset_x": (-999, 999), "offset_y": (-999, 999),
                         "repeat_rate": (1, 1000), "repeat_delay": (1, 20000)},
    "monitor_rule": {"x": (-100000, 100000), "y": (-100000, 100000),
                     "width": (1, 100000), "height": (1, 100000),
                     "rr": (0, 7)},
    "device_rule": {"accel_profile": (0, 2), "scroll_method": (0, 4),
                    "send_events_mode": (0, 2), "button_map": (0, 1),
                    "click_method": (0, 2), "scroll_button": (272, 279)},
}
_RULE_FLOAT_RULES = {
    "tag_rule": {"master_factor": (0.1, 0.9),
                 "scroller_default_proportion": (0.0, 1.0),
                 "scroller_default_proportion_single": (0.0, 1.0)},
    "window_rule": {"width": (0.0, 9999.0), "height": (0.0, 9999.0),
                    "focused_opacity": (0.0, 1.0),
                    "unfocused_opacity": (0.0, 1.0),
                    "scroller_proportion": (0.1, 1.0),
                    "scroller_proportion_single": (0.1, 1.0)},
    "window_rule_once": {"width": (0.0, 9999.0), "height": (0.0, 9999.0),
                         "focused_opacity": (0.0, 1.0),
                         "unfocused_opacity": (0.0, 1.0),
                         "scroller_proportion": (0.1, 1.0),
                         "scroller_proportion_single": (0.1, 1.0)},
    "monitor_rule": {"scale": (0.001, 1000.0), "refresh": (0.001, 1000.0),
                     "hdr_min_lum": (0.0, 10000.0),
                     "hdr_max_lum": (0.0, 10000.0),
                     "hdr_max_avg_lum": (0.0, 10000.0)},
    "device_rule": {"accel_speed": (-1.0, 1.0)},
}
_RULE_TAG_MASK_KEYS = {"tags": "window"}
_RULE_ANIMATION_KEYS = {
    "window_rule": "window", "window_rule_once": "window",
    "layer_rule": "layer",
}
_RULE_REQUIRED = {
    "monitor_rule": ("name", "make", "model", "serial"),
}


def _validate_rule_value(rule_type, key, raw_value):
    if not isinstance(raw_value, str) or len(raw_value) > 256:
        _fail("Valor de regra inválido no MangoWC.")
    if any(ord(char) < 32 or char == "\x7f" for char in raw_value):
        _fail("Valor de regra contém caracteres proibidos.")
    if raw_value == "":
        _fail("Valor de regra vazio no MangoWC.")
    known = (set(_RULE_STRING_KEYS.get(rule_type, {}))
             | _RULE_BOOL_KEYS.get(rule_type, set())
             | set(_RULE_INT_RULES.get(rule_type, {}))
             | set(_RULE_FLOAT_RULES.get(rule_type, {}))
             | ({"tags"} if rule_type in ("window_rule", "window_rule_once") else set())
             | ({"animation_type_open", "animation_type_close"}
                if rule_type in ("window_rule", "window_rule_once", "layer_rule")
                else set()))
    if key not in known:
        _fail(f"Chave de regra desconhecida no MangoWC: {key}")
    if key in _RULE_STRING_KEYS.get(rule_type, {}):
        spec = _RULE_STRING_KEYS[rule_type][key]
        if spec == "layout":
            if raw_value not in LAYOUTS:
                _fail("Layout inválido em tag_rule do MangoWC.")
        elif key == "global_key_binding":
            if not re.fullmatch(r"[A-Za-z0-9+_-]{1,128}", raw_value) or "#" in raw_value:
                _fail("Atalho global inválido em regra do MangoWC.")
        elif "#" in raw_value or ";" in raw_value or "\\" in raw_value:
            _fail("Valor de regra inválido no MangoWC.")
        return raw_value
    if key in _RULE_BOOL_KEYS.get(rule_type, set()):
        lowered = raw_value.lower()
        if lowered in ("1", "true"):
            return "1"
        if lowered in ("0", "false"):
            return "0"
        _fail("Valor booleano inválido em regra do MangoWC.")
    if key in _RULE_INT_RULES.get(rule_type, {}):
        minimum, maximum = _RULE_INT_RULES[rule_type][key]
        if not re.fullmatch(r"[+-]?[0-9]+", raw_value):
            _fail("Valor inteiro inválido em regra do MangoWC.")
        number = int(raw_value)
        if not minimum <= number <= maximum:
            _fail("Valor fora do intervalo em regra do MangoWC.")
        return str(number)
    if key in _RULE_FLOAT_RULES.get(rule_type, {}):
        minimum, maximum = _RULE_FLOAT_RULES[rule_type][key]
        if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", raw_value):
            _fail("Valor numérico inválido em regra do MangoWC.")
        number = float(raw_value)
        if not math.isfinite(number) or not minimum <= number <= maximum:
            _fail("Valor fora do intervalo em regra do MangoWC.")
        return format(number, ".12g")
    if key == "tags":
        if not re.fullmatch(r"[0-9]+(?:\|[0-9]+)*", raw_value):
            _fail("Máscara de tags inválida em regra do MangoWC.")
        for part in raw_value.split("|"):
            if int(part) > 31:
                _fail("Máscara de tags inválida em regra do MangoWC.")
        return raw_value
    if key in ("animation_type_open", "animation_type_close"):
        if raw_value not in ANIMATION_TYPES:
            _fail("Tipo de animação inválido em regra do MangoWC.")
        return raw_value
    return raw_value


def _parse_rule_text(rule_type, value):
    if not isinstance(value, str):
        _fail("Texto de regra inválido no MangoWC.")
    if any(ord(char) < 32 or char == "\x7f" for char in value):
        _fail("Texto de regra inválido no MangoWC.")
    if value.strip() == "":
        return []
    pairs = []
    seen = set()
    for token in value.split(","):
        token = token.strip()
        if not token:
            _fail("Regra do MangoWC contém um par vazio.")
        colon = token.find(":")
        if colon < 0:
            _fail("Regra do MangoWC deve usar pares chave:valor.")
        key = token[:colon].strip()
        raw_value = token[colon + 1:].strip()
        if not key or key in seen:
            _fail("Regra do MangoWC contém chave vazia ou repetida.")
        seen.add(key)
        if key == "id" and rule_type == "tag_rule" and raw_value == "*":
            pairs.append((key, "*"))
            continue
        normalized = _validate_rule_value(rule_type, key, raw_value)
        pairs.append((key, normalized))
    if not pairs:
        _fail("Regra do MangoWC vazia.")
    if rule_type == "monitor_rule" and not any(
            key in {"name", "make", "model", "serial"} for key, _ in pairs):
        _fail("Regra de monitor precisa de name, make, model ou serial.")
    return pairs


def _format_toml_rule_value(rule_type, key, value):
    if key in _RULE_BOOL_KEYS.get(rule_type, set()):
        return "1" if value in ("1", "true") else "0"
    if key in _RULE_INT_RULES.get(rule_type, {}) or key == "id":
        if key == "id" and value == "*":
            return _format_toml_string(value)
        return value
    if key in _RULE_FLOAT_RULES.get(rule_type, {}):
        return value
    if key == "tags":
        return _format_toml_string(value)
    if key in _RULE_ANIMATION_KEYS.get(rule_type, {}) or key in (
            "animation_type_open", "animation_type_close"):
        return _format_toml_string(value)
    return _format_toml_string(value)


def _toml_rule_entry_line(key, value_text):
    return f"{key} = {value_text}"


def _render_raw_rule_replace(lines, fmt, rule, pairs):
    if fmt == "conf":
        old = lines[rule["start"]]
        ending = _ending(old)
        normalized = ",".join(f"{key}:{value}" for key, value in pairs)
        lines[rule["start"]:rule["end"] + 1] = [
            f"{rule['type']}={normalized}{ending}"
        ]
        return
    old = lines[rule["end"]]
    ending = _ending(old) or _newline("".join(lines))
    block = [f"[[rule.{rule['type']}]]{ending}"]
    for key, value in pairs:
        block.append(_toml_rule_entry_line(
            key, _format_toml_rule_value(rule["type"], key, value)) + ending)
    lines[rule["start"]:rule["end"] + 1] = block


def _render_raw_rule_remove(lines, rule):
    start, end = rule["start"], rule["end"]
    # Remove apenas o cabeçalho e as entradas da regra; linhas em branco e
    # comentários adjacentes fora da regra são preservados.
    del lines[start:end + 1]


def _append_rule(text, fmt, rule_type, pairs):
    lines = text.splitlines(keepends=True)
    doc = _parse(text, fmt)
    newline = _newline(text)
    if fmt == "conf":
        line = f"{rule_type}=" + ",".join(f"{key}:{value}" for key, value in pairs)
        insert_at = doc["managed"][0][0] if doc["managed"] else len(lines)
        if insert_at == len(lines) and lines and not lines[-1].endswith(("\n", "\r")):
            lines[-1] += newline
        lines.insert(insert_at, line + newline)
        return "".join(lines)
    block = [f"[[rule.{rule_type}]]{newline}"]
    for key, value in pairs:
        block.append(_toml_rule_entry_line(
            key, _format_toml_rule_value(rule_type, key, value)) + newline)
    block.append(newline)
    insert_at = doc["managed"][0][0] if doc["managed"] else len(lines)
    if insert_at == len(lines) and lines and not lines[-1].endswith(("\n", "\r")):
        lines[-1] += newline
    for offset, line in enumerate(block):
        lines.insert(insert_at + offset, line)
    return "".join(lines)


def _rule_field_locations(doc):
    locations = {}
    counters = {}
    for rule in doc["rules"]:
        short = _RULE_SHORT[rule["type"]]
        counters[short] = counters.get(short, 0) + 1
        locations[f"rule_{short}_{counters[short]}"] = rule
    return locations


def _apply_raw_rule_changes(text, fmt, changes):
    doc = _parse(text, fmt)
    locations = _rule_field_locations(doc)
    edits = []
    for key, value in changes.items():
        rule = locations.get(key)
        if rule is None:
            _fail("Regra inexistente na configuração do MangoWC.")
        if not isinstance(value, str):
            _fail("Texto de regra inválido no MangoWC.")
        if any(ord(char) < 32 or char == "\x7f" for char in value):
            _fail("Texto de regra inválido no MangoWC.")
        if value.strip() == _rule_normalized(rule):
            continue
        pairs = _parse_rule_text(rule["type"], value)
        edits.append((rule["start"], rule["end"], rule, pairs))
    if not edits:
        return text
    lines = text.splitlines(keepends=True)
    for _start, _end, rule, pairs in sorted(edits, key=lambda item: item[0], reverse=True):
        if pairs:
            _render_raw_rule_replace(lines, fmt, rule, pairs)
        else:
            _render_raw_rule_remove(lines, rule)
    return "".join(lines)


def _apply_new_rule_changes(text, fmt, changes):
    for short, rule_type in (
        ("tag", "tag_rule"), ("layer", "layer_rule"),
        ("window", "window_rule"), ("window_once", "window_rule_once"),
        ("monitor", "monitor_rule"),
    ):
        key = f"new_rule_{short}"
        if key not in changes:
            continue
        value = changes[key]
        if not isinstance(value, str):
            _fail("Texto de regra inválido no MangoWC.")
        if value.strip() == "":
            continue
        pairs = _parse_rule_text(rule_type, value)
        text = _append_rule(text, fmt, rule_type, pairs)
    return text


def _apply_tag_layout_change(text, fmt, tag, layout):
    doc = _parse(text, fmt)
    generic = []
    for rule in _applicable_rules(doc, "tag_rule"):
        mapping = _rule_pairs_dict(rule)
        if mapping.get("id") == str(tag):
            if any(key in mapping for key in (
                    "monitor_name", "monitor_make", "monitor_model",
                    "monitor_serial")):
                continue
            generic.append(rule)
    effective = _rule_effective_tag_layouts(doc).get(tag, "tile")
    if not generic:
        if effective == layout:
            return text
        pairs = [("id", str(tag)), ("layout_name", layout)]
        return _append_rule(text, fmt, "tag_rule", pairs)
    lines = doc["lines"][:]
    # Remove regras genéricas duplicadas primeiro, de trás para frente, para
    # manter válidos os índices da primeira regra.
    for duplicate in sorted(generic[1:], key=lambda rule: rule["start"], reverse=True):
        if set(_rule_pairs_dict(duplicate)) - {"id", "layout_name"}:
            _fail("Há várias regras para esta tag. Edite as regras individualmente.")
        _render_raw_rule_remove(lines, duplicate)
    first = generic[0]
    current_layout = _rule_pairs_dict(first).get("layout_name")
    if current_layout == layout and len(generic) == 1:
        return text
    # Atualiza a primeira regra genérica da tag e remove duplicatas genéricas
    # da mesma tag para não criar regras concorrentes.
    if fmt == "conf":
        old = lines[first["start"]]
        ending = _ending(old)
        suffix = _comment_suffix(_body(old), False)
        pairs = list(first["pairs"])
        for index, (key, _value) in enumerate(pairs):
            if key == "layout_name":
                pairs[index] = (key, layout)
                break
        else:
            pairs.append(("layout_name", layout))
        lines[first["start"]:first["end"] + 1] = [
            "tag_rule=" + ",".join(f"{key}:{value}" for key, value in pairs)
            + suffix + ending
        ]
    else:
        entries = first["entries"]
        replaced = False
        for entry in entries:
            if entry["key"] == "layout_name":
                old_line = lines[entry["start"]]
                ending = _ending(old_line) or _newline(text)
                leading = old_line[:len(old_line) - len(old_line.lstrip())]
                suffix = _comment_suffix(_body(old_line), True)
                lines[entry["start"]:entry["end"] + 1] = [
                    f"{leading}layout_name = {_format_toml_string(layout)}"
                    f"{suffix}{ending}"
                ]
                replaced = True
                break
        if not replaced:
            ended = first["end"]
            ending = _ending(lines[ended]) or _newline(text)
            lines.insert(ended + 1,
                         f"layout_name = {_format_toml_string(layout)}{ending}")
    return "".join(lines)


def _append_managed_shortcuts(lines, fmt, additions):
    """Acrescenta atalhos gerados sem roubar linhas existentes do usuário."""
    newline = _newline("".join(lines))
    doc = _parse("".join(lines), fmt)
    managed = doc["managed"]
    if fmt == "conf":
        bind_lines = []
        for action, parsed in additions:
            mods, key = parsed
            mods_text = "+".join(mods) if mods else "NONE"
            bind_lines.append(
                f"bind={mods_text},{key},spawn,ananta-mangowc action {action}{newline}")
        if managed:
            end = managed[-1][1]
            # Garante que o modo de teclas atual seja default sem duplicar.
            mode_line = None
            for index in range(managed[-1][0] + 1, end):
                stripped = _body(lines[index]).strip()
                if stripped.startswith("key_mode="):
                    mode_line = index
            prefix = []
            if mode_line is None or _strip_quotes(
                    _body(lines[mode_line]).split("=", 1)[1]) != "default":
                prefix = [f"key_mode=default{newline}"]
            _insert_lines(lines, end, prefix + bind_lines, newline)
            return lines
        if lines and not lines[-1].endswith(("\n", "\r")):
            lines[-1] += newline
        block = [MANGO_START + newline, f"key_mode=default{newline}", *bind_lines,
                 MANGO_END + newline]
        lines.extend(block)
        return lines

    bind_lines = []
    for action, parsed in additions:
        combo = _combo_text(parsed)
        bind_lines.append(
            _format_toml_string(combo) + " = " +
            _format_toml_string(f"spawn,ananta-mangowc action {action}") + newline)
    if managed:
        start_block, end_block = managed[-1]
        keep = None
        for index in range(start_block + 1, end_block):
            stripped = _strip_toml_comment(_body(lines[index])).strip()
            if not stripped.startswith("["):
                continue
            name, _is_array = _toml_header(stripped)
            if name and name.lower() in ("bind.default", "keybind.default"):
                keep = index
        insert_at = end_block
        prefix = []
        if keep is None:
            prefix = [f"[bind.default]{newline}"]
        else:
            # Insere antes do próximo cabeçalho após a tabela, se houver.
            for section in doc["sections"]:
                if keep < section["line"] < insert_at:
                    insert_at = section["line"]
                    break
        _insert_lines(lines, insert_at, prefix + bind_lines, newline)
        return lines
    # Sem bloco gerenciado: usa [bind.default] externo se existir, senão cria
    # um bloco gerenciado com a tabela nativa de binds.
    existing = None
    for section in doc["sections"]:
        if section["name"] in ("bind.default", "keybind.default") and not _in_ranges(
                section["line"], managed):
            existing = section
    if existing is not None:
        insert_at = len(lines)
        for section in doc["sections"]:
            if section["line"] > existing["line"]:
                insert_at = section["line"]
                break
        _insert_lines(lines, insert_at, bind_lines, newline)
        return lines
    if lines and not lines[-1].endswith(("\n", "\r")):
        lines[-1] += newline
    block = [MANGO_START + newline, f"[bind.default]{newline}", *bind_lines,
             MANGO_END + newline]
    lines.extend(block)
    return lines


def _apply_shortcut_changes(text, fmt, changes):
    if not changes:
        return text
    doc = _parse(text, fmt)
    slots = _slot(doc)
    requested = {}
    for key, value in changes.items():
        action = None
        for candidate in ACTIONS:
            canonical_key = "shortcut_" + candidate.replace("-", "_")
            aliases = {
                canonical_key,
                "shortcut." + candidate,
                "shortcut." + candidate.replace("-", "_"),
                "ananta_shortcut_" + candidate.replace("-", "_"),
                "ananta_shortcut." + candidate,
                "ananta." + candidate,
                "ananta_" + candidate.replace("-", "_"),
            }
            if key in aliases:
                action = candidate
                break
        if action is None:
            _fail("Atalho desconhecido no editor do MangoWC.")
        if not isinstance(value, str):
            _fail("Atalho inválido: informe uma combinação de teclas.")
        if action not in slots:
            if value == "":
                continue
            requested[action] = _parse_shortcut(value)
            continue
        if value == "":
            _fail("Atalho inválido: informe uma combinação de teclas.")
        requested[action] = _parse_shortcut(value)
    if not requested:
        return text

    final = {}
    for action, (record, parsed) in slots.items():
        final[action] = requested.get(action, parsed)
    for action, parsed in requested.items():
        if action not in slots:
            final[action] = parsed

    # Duplicatas entre os próprios atalhos da Ananta.
    seen = {}
    for action in ACTIONS:
        if action not in final:
            continue
        ident = _combo_identity(final[action])
        if ident in seen:
            _fail("Conflito entre atalhos da Ananta: a mesma combinação foi usada duas vezes.")
        seen[ident] = action

    # Conflito com qualquer atalho do usuário no mesmo modo ou no modo comum.
    for action, parsed in requested.items():
        record = slots[action][0] if action in slots else None
        mode = record["mode"] if record is not None else "default"
        target = _combo_identity(parsed)
        for other in doc["bind_lines"]:
            if other.get("action"):
                continue
            if other.get("style") == "conf" and not other.get("keyword", "").startswith("bind"):
                continue
            if other.get("style") == "toml" and not other.get("keyword", "").startswith("bind"):
                continue
            ident = _bind_identity(other)
            if ident != target:
                continue
            other_mode = other.get("mode", "default")
            if other_mode == mode or other_mode == "common" or mode == "common":
                _fail(f"Atalho em uso no MangoWC: {_combo_text(parsed)}")

    # Atualiza apenas as linhas dos atalhos existentes e adiciona os ausentes.
    lines = doc["lines"][:]
    replacements = []
    additions = []
    for action, parsed in requested.items():
        if action not in slots:
            additions.append((action, parsed))
            continue
        record, old_parsed = slots[action]
        if _combo_identity(parsed) == _combo_identity(old_parsed):
            continue
        mods, key = parsed
        if record["style"] == "conf":
            old_line = lines[record["line"]]
            ending = _ending(old_line)
            body = _body(old_line)
            eq = body.find("=")
            if eq < 0:
                _fail("Linha de atalho inválida no MangoWC.")
            mods_text = "+".join(mods) if mods else "NONE"
            new_value = f"{mods_text},{key},{record['rest']}"
            suffix = _comment_suffix(body, False)
            replacements.append((record["line"], record["line"],
                                 body[:eq + 1] + new_value + suffix + ending))
        else:
            old_line = lines[record["line"]]
            ending = _ending(old_line)
            body = old_line[:-len(ending)] if ending else old_line
            combo = _combo_text(parsed)
            new_body = (body[:record["key_start"]] + _format_toml_string(combo)
                        + body[record["key_end"]:])
            replacements.append((record["line"], record["line_end"],
                                 new_body + ending))
    for start, end, new_line in sorted(replacements, reverse=True):
        lines[start:end + 1] = [new_line]
    if additions:
        lines = _append_managed_shortcuts(lines, fmt, additions)
    return "".join(lines)

def render(text, changes, *, filename, outputs):
    """Aplica alterações validadas e devolve o texto nativo preservado."""
    fmt = _check_filename(filename)
    _check_outputs(outputs)
    text = _check_text(text)
    if not isinstance(changes, dict):
        _fail("As alterações do MangoWC devem ser um dicionário.")
    if any(not isinstance(key, str) for key in changes):
        _fail("As chaves de alteração do MangoWC devem ser texto.")
    if not changes:
        _parse(text, fmt)
        return text

    # Primeiro valida o formato e os blocos existentes sem alterar nada.
    doc = _parse(text, fmt)
    schema_changes = {}
    tag_changes = {}
    raw_rule_changes = {}
    new_rule_changes = {}
    shortcut_changes = {}
    motion_preset = None

    for key, value in changes.items():
        if key == MOTION_PRESET_KEY:
            if not isinstance(value, str) or (
                    value != MOTION_PRESET_CUSTOM and value not in MOTION_PRESET_BY_LABEL):
                _fail("Escolha inválida para Perfil de movimento da Ananta.")
            if value != MOTION_PRESET_CUSTOM:
                motion_preset = MOTION_PRESET_BY_LABEL[value]
            continue
        if key in SCHEMA_MAP:
            spec = SCHEMA_MAP[key]
            schema_changes[key] = _validate_value(spec, value)
            continue
        tag_match = re.fullmatch(
            r"(?:tag_layout_|tag_layout\.|layout_tag_|tag_)([0-9]{1,2})(?:_layout)?",
            key)
        if tag_match:
            tag = int(tag_match.group(1))
            if not 1 <= tag <= 31:
                _fail("Identificador de tag inválido no MangoWC.")
            if not isinstance(value, str) or value not in LAYOUTS:
                _fail("Layout de tag inválido no MangoWC.")
            tag_changes[tag] = value
            continue
        raw_match = re.fullmatch(r"rule_(tag|layer|window|window_once|monitor|device)_([1-9][0-9]*)", key)
        if raw_match:
            raw_rule_changes[key] = value
            continue
        if re.fullmatch(r"new_rule_(tag|layer|window|window_once|monitor)", key):
            new_rule_changes[key] = value
            continue
        if (key in ("shortcut_" + action.replace("-", "_") for action in ACTIONS)
                or key.startswith(("shortcut.", "ananta_shortcut_", "ananta.",
                                   "ananta_shortcut."))):
            shortcut_changes[key] = value
            continue
        _fail(f"Opção desconhecida no editor do MangoWC: {key}")

    # Valida regras antes de qualquer escrita em memória.
    locations = _rule_field_locations(doc)
    for key, value in raw_rule_changes.items():
        if key not in locations:
            _fail("Regra inexistente na configuração do MangoWC.")
        if not isinstance(value, str):
            _fail("Texto de regra inválido no MangoWC.")
        if any(ord(char) < 32 or char == "\x7f" for char in value):
            _fail("Texto de regra inválido no MangoWC.")
        _parse_rule_text(locations[key]["type"], value)
    for key, value in new_rule_changes.items():
        if not isinstance(value, str):
            _fail("Texto de regra inválido no MangoWC.")
        if any(ord(char) < 32 or char == "\x7f" for char in value):
            _fail("Texto de regra inválido no MangoWC.")

    # Presets alteram apenas valores nativos de movimento; campos individuais vêm depois.
    current = text
    if motion_preset is not None:
        motion_values = mango_motion(motion_preset)
        current_fields = {field["key"]: field["value"] for field in _global_fields(doc)}
        if current_fields["animations"] is False:
            motion_values.pop("animations", None)
        for key, value in motion_values.items():
            spec = SCHEMA_MAP[key]
            current = _render_global(current, fmt, key,
                                     _coerce_read(spec, value))

    # Aplica opções globais em ordem estável.
    for key in SCHEMA_MAP:
        if key in schema_changes:
            current = _render_global(current, fmt, key, schema_changes[key])

    # Confere o novo tag_num antes de aceitar layouts por tag além do limite.
    if tag_changes:
        new_doc = _parse(current, fmt)
        missing, raw = _current_value(new_doc, "tag_num")
        tag_num = 9 if missing else _coerce_read(SCHEMA_MAP["tag_num"], raw)
        for tag in tag_changes:
            if tag > tag_num:
                _fail("Layout de tag fora da quantidade de tags configurada.")

    if raw_rule_changes:
        current = _apply_raw_rule_changes(current, fmt, raw_rule_changes)
    if new_rule_changes:
        current = _apply_new_rule_changes(current, fmt, new_rule_changes)
    for tag in sorted(tag_changes):
        current = _apply_tag_layout_change(current, fmt, tag, tag_changes[tag])
    if shortcut_changes:
        current = _apply_shortcut_changes(current, fmt, shortcut_changes)
    return current
