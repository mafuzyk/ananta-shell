"""Expande só as ações da shell. O Jay resolve os atalhos e o Quickshell recebe IPC."""
from pathlib import Path
import string

import tomlkit

import binaries

HERE = Path(__file__).resolve().parent
PREFIX = "mafu-"
MODE_MENU = "mafu-menu"
MODE_SWITCH = "mafu-janelas"
TAG = "mafu-shell"
UTILITY_ACTIONS = {
    "logout": "logout",
    "capture": "capture", "region": "region", "clipboard": "clipboard",
    "brighter": "brightness-up", "darker": "brightness-down", "display": "display",
}
MOD_KEYS = {
    "alt": ("Alt_L", "Alt_R"),
    "ctrl": ("Control_L", "Control_R"),
    "logo": ("Super_L", "Super_R"),
    "shift": ("Shift_L", "Shift_R")
}
# Saída do modo de toque mesmo quando o app usa uma combinação sem atalho no Jay.
PASSTHROUGH = (list(string.ascii_lowercase + string.digits) +
    "Left Right Up Down Escape Return BackSpace Tab space Delete Home End Page_Up Page_Down Print Insert comma period slash semicolon grave apostrophe minus equal bracketleft bracketright backslash Control_L Control_R Shift_L Shift_R Alt_L Alt_R Super_R".split() +
    ["F" + str(i) for i in range(1, 25)])

def canonical(chord):
    *modifiers, key = chord.split("-")
    alias = {"mod1":"alt", "mod4":"logo", "mod2":"num", "lock":"caps"}
    return tuple(sorted(alias.get(m, m) for m in modifiers)), key

def inline(values):
    obj = tomlkit.inline_table()
    for k, v in values.items():
        obj.add(k, inline(v) if isinstance(v, dict) else v)
    return obj

def recovery():
    # No IPC, tag or shell needed, even when Quickshell cannot start.
    for name in ("konsole", "foot", "kitty", "alacritty", "xterm"):
        terminal = binaries.resolve(name)
        if terminal:
            return inline({"type": "exec", "exec": {"prog": terminal,
                           "args": ["--separate"] if name == "konsole" else []}})
    return inline({"type": "exec", "exec": {"prog": "x-terminal-emulator"}})

def launch_path(doc):
    init = doc.get("on-graphics-initialized")
    launch = init.get("exec") if isinstance(init, dict) and init.get("type") == "exec" else None
    if not isinstance(launch, dict) or launch.get("tag") != TAG or launch.get("prog") != "qs":
        return None
    args = launch.get("args")
    env = launch.get("env")
    if (not isinstance(args, list) or len(args) != 3 or args[:2] != ["-n", "-p"]
            or not isinstance(args[2], str) or not Path(args[2]).is_absolute()
            or not isinstance(env, dict) or env.get("JAY_SHELL_SESSION") != "1"):
        return None
    return str(args[2])

def command(method, *arguments, root=None):
    # Jay cria um socket por tag. O IPC precisa enxergar a mesma conexão de
    # display da instância que abriu a barra, mesmo com a prévia em outra tela.
    return inline({"type":"exec", "exec":{"prog":"qs", "tag":TAG,
                   "args":["-p", root or str(HERE), "ipc", "call", "shell", method, *arguments]}})

def latch(name):
    return inline({"type":"latch-mode", "name":name})

def configure(doc, keys, initial=False):
    """Cada modo herda os atalhos gerais. A próxima ação desarma o toque isolado."""
    if "shell_launcher" not in keys:
        return
    if "actions" not in doc:
        doc["actions"] = tomlkit.table()
    if "modes" not in doc:
        doc["modes"] = tomlkit.table()
    actions, modes = doc["actions"], doc["modes"]
    # The editor and the running desktop may be different releases.
    root = None if initial else launch_path(doc)
    def ipc(*args):
        return command(*args, root=root)
    if PREFIX+"recovery" not in actions:
        actions[PREFIX+"recovery"] = recovery()
    for name in (MODE_MENU, MODE_SWITCH):
        modes.pop(name, None)
    launcher = keys.get("shell_launcher", "")
    management = keys.get("window_management_key", "")
    combine = launcher == management and launcher in ("Super_L","Super_R")
    # A opção avulsa do Jay registra um segundo bind e sobrescreve o toque do menu.
    # Se as teclas coincidirem, mantenha a ação de arrastar e a soltura no mesmo modo.
    for sym in ("Super_L", "Super_R"):
        name = "release-logo-" + sym
        existing = doc.get("complex-shortcuts", {}).get(name)
        if isinstance(existing, dict) and existing.get("action") == "$mafu-stop-moving":
            del doc["complex-shortcuts"][name]
    if management:
        if combine:
            doc.pop("window-management-key",None)
            if "complex-shortcuts" not in doc:
                doc["complex-shortcuts"] = tomlkit.table()
            name = "release-logo-" + launcher
            if name in doc["complex-shortcuts"] or name in doc.get("shortcuts",{}):
                raise ValueError("o gesto escolhido já está reservado")
            actions[PREFIX+"stop-moving"] = "disable-window-management"
            doc["complex-shortcuts"][name] = inline({"mod-mask":"logo","action":"$mafu-stop-moving"})
        else:
            doc["window-management-key"] = management
    if launcher in ("Super_L", "Super_R"):
        start = ["enable-window-management"] if combine else []
        actions[PREFIX+"launcher"] = start + ["forward", latch(MODE_MENU)]
        mode = tomlkit.table()
        shortcuts = tomlkit.table()
        stop = ["disable-window-management"] if combine else []
        shortcuts["release-logo-" + launcher] = stop + [ipc("menu")]
        occupied = {canonical(k) for table in ("shortcuts", "complex-shortcuts") for k in doc.get(table,{})}
        for sym in PASSTHROUGH:
            name = "logo-" + sym
            if sym != launcher and canonical(name) not in occupied:
                shortcuts[name] = "forward"
        mode["shortcuts"] = shortcuts
        modes[MODE_MENU] = mode
    else:
        actions[PREFIX+"launcher"] = ipc("menu")
    actions[PREFIX+"wallpaper"] = ipc("fundos")
    actions[PREFIX+"settings"] = ipc("painel")
    for action, target in {
        "lock":"lock","dashboard":"dashboard","controls":"controls","notices":"notices","keys":"keys", "overview":"windows", "widgets":"widgets", "bar":"bar",
        "media":"now", "terminal":"terminal", "term-alt":"terminal", "files":"files",
        "browser":"browser", "code":"code", "editor":"editor", "colors":"settings",
        "music-next":"next", "music-prev":"prev", "music-toggle":"toggle",
        "mute":"mute", "mic":"mic", **UTILITY_ACTIONS
    }.items():
        actions[PREFIX+action] = ipc("acao", target)
    actions[PREFIX+"wall-alt"] = ipc("fundos")
    actions[PREFIX+"close-alt"] = "close"
    for number in range(1,11):
        i = str(number)
        show = inline({"type":"show-workspace","name":i})
        move = inline({"type":"move-to-workspace","name":i})
        actions[PREFIX+"space-"+i] = show
        actions[PREFIX+"send-"+i] = move
        actions[PREFIX+"follow-"+i] = [move,show]
    end = tomlkit.table()
    for direction, name in (("next","proxima"), ("previous","anterior")):
        chord = keys.get("shell_"+direction, "")
        mods = canonical(chord)[0]
        hold = next((m for m in MOD_KEYS if m in mods), "")
        if hold:
            actions[PREFIX+direction] = [latch(MODE_SWITCH), ipc(name, hold)]
            for sym in MOD_KEYS[hold]:
                end["release-"+hold+"-"+sym] = inline({"mod-mask":hold, "action":ipc("confirmar", hold)})
        else:
            actions[PREFIX+direction] = ipc(name, "enter")
    if end:
        mode = tomlkit.table()
        mode["complex-shortcuts"] = end
        modes[MODE_SWITCH] = mode
    for i in range(1,9):
        name = PREFIX+"slot-"+str(i)
        if keys.get("slot_"+str(i)):
            actions[name] = ipc("favorito",str(i))
        else:
            actions.pop(name, None)
    if initial:
        # The minimal built-in Jay map omits the common evdev Print (99)
        # and brightness keys. Resolve the full system XKB map, including
        # any XKB_DEFAULT_* overrides, without choosing a layout for the user.
        if "keymap" not in doc:
            doc["keymap"] = inline({"rmlvo": {}})
        # Permissões só para o processo da shell iniciado pelo perfil.
        launch = inline({"type":"exec","exec":{"prog":"qs","args":["-n","-p",str(HERE)],
                         "env":{"JAY_SHELL_SESSION":"1","ANANTA_KEYS_REV":"2"},"tag":TAG}})
        doc["on-graphics-initialized"] = launch
        qs_bin = binaries.resolve("qs")
        if qs_bin:
            client = tomlkit.table()
            client["match"] = inline({"tag":TAG,"exe":str(Path(qs_bin).resolve())})
            client["capabilities"] = ["layer-shell","workspace-manager","foreign-toplevel-manager","session-lock"]
            clients = tomlkit.aot()
            clients.append(client)
            doc["clients"] = clients
