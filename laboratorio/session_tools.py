"""Tools scoped to the Ananta launch tag in the project's private Jay profile.

No extra capabilities are granted to Quickshell. An unavailable optional
dependency leaves its control disabled, without preventing the session.
"""
from __future__ import annotations

import os
from pathlib import Path
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile

import jay_config as config
from jay_config import tomlkit
import binaries
import bindings

HERE = Path(__file__).resolve().parent
ENV = ("ANANTA_WORKSPACE_HELPER", "ANANTA_CLIPBOARD_HELPER", "ANANTA_GAMMA_HELPER", "ANANTA_GRIM",
       "ANANTA_RECORDER", "ANANTA_WL_COPY", "ANANTA_CLIP_IMAGES", "ANANTA_HARDWARE", "ANANTA_PREVIEW_JAY", "ANANTA_PREVIEW_CROP")
NATIVE = {
    "workspace": ("workspace.c", "ext-workspace-v1", "workspace-manager"),
    "clipboard": ("clipboard_agent.c", "ext-data-control-v1", "data-control"),
    "gamma": ("display_gamma.c", "wlr-gamma-control-unstable-v1", "gamma-control-manager"),
}
SYSTEM = {"ANANTA_GRIM": ("grim", "screencopy"), "ANANTA_WL_COPY": ("wl-copy", "data-control")}


def build(kind: str, directory: Path) -> Path:
    """Only publish a complete helper, at a stable path for Jay's exact exe match."""
    source, stem, _ = NATIVE[kind]
    directory = directory / "ananta-tools"
    directory.mkdir(mode=0o700, exist_ok=True)
    info = directory.lstat()
    if (not directory.is_absolute() or not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700):
        raise ValueError("a pasta de ferramentas deve ser particular")
    dest = directory.resolve() / ("ananta-" + kind)
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        work = Path(temp)
        env = {"PATH": binaries.trusted_path() or "/usr/bin:/bin", "TMPDIR": temp, "LC_ALL": "C"}

        def run(*args):
            proc = subprocess.run(args, cwd=work, env=env, check=True, stdin=subprocess.DEVNULL,
                                  capture_output=True, text=True, timeout=20)
            return proc.stdout.strip()

        xml = HERE / "protocols" / (stem + ".xml")
        if kind in ("clipboard", "workspace"):
            base = Path(run("pkg-config", "--variable=pkgdatadir", "wayland-protocols"))
            xml = base / "staging" / stem.removesuffix("-v1") / (stem + ".xml")
        flags = shlex.split(run("pkg-config", "--cflags", "--libs", "wayland-client"))
        run("wayland-scanner", "client-header", xml, stem + "-client-protocol.h")
        run("wayland-scanner", "private-code", xml, "protocol.c")
        run("cc", "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror", "-D_FORTIFY_SOURCE=2",
            "-fstack-protector-strong", "-I.", HERE / source, "protocol.c", *flags, "-lm", "-o", "agent")
        (work / "agent").chmod(0o500)
        os.replace(work / "agent", dest)
    return dest


def _launcher(doc):
    if bindings.launch_path(doc) == str(bindings.HERE):
        return doc["on-graphics-initialized"]["exec"]
    return None


def _relocate(doc):
    """Retarget this editor's own tagged IPC. Leave other launch commands alone."""
    old = bindings.launch_path(doc)
    root = str(bindings.HERE)
    actions = doc.get("actions", {})
    if (not old or old == root or Path(old).name != "laboratorio"
            or "mafu-launcher" not in actions or "mafu-settings" not in actions):
        return

    def rewrite(node):
        if isinstance(node, list):
            for item in node:
                rewrite(item)
        elif isinstance(node, dict):
            spec = node.get("exec")
            if (node.get("type") == "exec" and isinstance(spec, dict)
                    and spec.get("prog") == "qs" and spec.get("tag") == bindings.TAG):
                args = spec.get("args")
                if isinstance(args, list) and args[:5] == ["-p", old, "ipc", "call", "shell"]:
                    args[1] = root
            for value in node.values():
                rewrite(value)

    for section in (actions, doc.get("modes", {})):
        for key, node in section.items():
            if key.startswith(bindings.PREFIX):
                rewrite(node)
    doc["on-graphics-initialized"]["exec"]["args"][2] = root


def enable(doc, directory: Path, *, hardware: bool = False, nested_jay: Path | None = None) -> None:
    """Attach narrow rules for utilities. Only the launcher sets the opt-in paths."""
    launch = _launcher(doc)
    if launch is None or not doc.get("clients"):
        raise ValueError("perfil externo")
    clients, env = doc["clients"], launch["env"]
    # Replace our own rules only. Never elevate another program based on stale env.
    old = {env.get(name) for name in ENV if name in env}
    for index in reversed(range(len(clients))):
        rule = clients[index]
        match = rule.get("match", {})
        if (match.get("tag") == bindings.TAG and match.get("exe") in old
                and set(match) == {"tag", "exe"} and set(rule) == {"match", "capabilities"}
                and list(rule["capabilities"]) in (["screencopy"], ["data-control"], ["gamma-control-manager"], ["workspace-manager"])):
            del clients[index]
    env = bindings.inline({key: value for key, value in env.items() if key not in ENV})
    launch["env"] = env

    def add(key: str, binary: Path, capability: str):
        path = str(binary.resolve())
        # A user-supplied rule for this exact program takes precedence.
        if any(c.get("match", {}).get("exe") == path for c in clients):
            return
        rule = tomlkit.table()
        rule["match"] = bindings.inline({"tag": bindings.TAG, "exe": path})
        rule["capabilities"] = [capability]
        clients.append(rule)
        env[key] = path

    for kind, (_, _, capability) in NATIVE.items():
        if kind == "gamma" and not hardware:
            continue
        try:
            binary = build(kind, directory)
        except (OSError, ValueError, subprocess.SubprocessError):
            print(f"Ferramenta {kind} indisponível. Confira cc, wayland-scanner e os protocolos Wayland.",
                  file=sys.stderr)
            continue
        add("ANANTA_" + kind.upper() + "_HELPER", binary, capability)
    if nested_jay is not None:
        # Jay's embedded Wayland output does not complete wlr-screencopy
        # requests. Its own screenshot command renders the private desktop.
        env["ANANTA_PREVIEW_JAY"] = str(nested_jay.resolve())
        if binaries.resolve("ffmpeg"):
            env["ANANTA_PREVIEW_CROP"] = "1"
    recorder = binaries.resolve("wf-recorder")
    if nested_jay is None and recorder:
        add("ANANTA_RECORDER", Path(recorder), "screencopy")
    for key, (name, capability) in SYSTEM.items():
        if nested_jay is not None and key == "ANANTA_GRIM":
            continue
        binary = binaries.resolve(name)
        if binary:
            add(key, Path(binary), capability)
    if ("ANANTA_WL_COPY" in env and "ANANTA_CLIPBOARD_HELPER" in env and
            all(binaries.resolve(tool) for tool in ("ffmpeg", "ffprobe"))):
        env["ANANTA_CLIP_IMAGES"] = "1"


def _migrate_clipboard(doc):
    # A first login is the only migration point. Never "fix" a user's later remap.
    launch = _launcher(doc)
    if not launch or "ANANTA_KEYS_REV" in launch["env"]:
        return
    launch["env"]["ANANTA_KEYS_REV"] = "2"
    old = {"logo-v": "$mafu-notices", "logo-shift-v": "$mafu-clipboard"}
    table = doc.get("shortcuts", {})
    if any(table.get(key) != value for key, value in old.items()):
        return
    for action in ("clipboard", "notices"):
        if doc["actions"].get("mafu-" + action) != bindings.command("acao", action):
            return
    # Preserve duplicate and complex assignments, including alternate modifier names.
    reserved = {bindings.canonical(key) for key in old}
    for section in ("shortcuts", "complex-shortcuts"):
        for key, value in doc.get(section, {}).items():
            if section == "shortcuts" and key in old:
                continue
            if bindings.canonical(key) in reserved or any(name in str(value) for name in old.values()):
                return
    table["logo-v"], table["logo-shift-v"] = old["logo-shift-v"], old["logo-v"]


def _upgrade_keys(doc):
    """Populate only newly introduced keys, once; preserve user remaps and disabled bindings."""
    actions = doc.get("actions", {})
    if "mafu-launcher" not in actions:
        return
    _migrate_clipboard(doc)
    missing = {"$mafu-" + name for name in bindings.UTILITY_ACTIONS if "mafu-" + name not in actions}
    if "mafu-recovery" not in actions:
        actions["mafu-recovery"] = bindings.recovery()
        missing.add("$mafu-recovery")
    if not missing:
        return
    for name, target in bindings.UTILITY_ACTIONS.items():
        if "$mafu-" + name in missing:
            actions["mafu-" + name] = bindings.command("acao", target)
    fields = config.load_schema()
    plain = doc.unwrap()
    values = config._effective_values(plain, fields, "", True)
    occupied = {bindings.canonical(key) for name in ("shortcuts", "complex-shortcuts")
                for key in plain.get(name, {})}
    if "shortcuts" not in doc:
        doc["shortcuts"] = tomlkit.table()
    for field in fields:
        key = field.get("default")
        if (field.get("action") in missing and key and not values.get(field["id"])
                and bindings.canonical(key) not in occupied):
            doc["shortcuts"][key] = field["action"]
            occupied.add(bindings.canonical(key))
            values[field["id"]] = key


def prepare_session(directory: Path) -> None:
    # Keep auto-reload working on the same document edited by the GUI. Preserve
    # the normal undo buffer and keep one original copy for the first upgrade.
    with config.profile_lock():
        path = directory / config.CONFIG_NAME
        original = path.read_bytes()
        doc = config._parse(original)
        _relocate(doc)
        if _launcher(doc) is None or not doc.get("clients"):
            print("Inicialização personalizada do Jay preservada. Ferramentas extras desativadas.", file=sys.stderr)
            return
        enable(doc, directory, hardware=True)
        if "keymap" not in doc:
            doc["keymap"] = bindings.inline({"rmlvo": {}})
        _upgrade_keys(doc)
        data = tomlkit.dumps(doc).encode()
        config._parse(data)
        if data != original:
            if path.read_bytes() != original:
                raise config.JayError("o perfil foi alterado durante a preparação")
            backup = path.with_name("config.pre-tools.toml")
            if not backup.exists():
                config._atomic_write(backup, original)
            config._atomic_write(path, data, mode=config._existing_mode(path))

def diagnose(jay: str | None) -> bool:
    """Check executables and build dependencies without joining a session."""
    import window_preview

    def report(feature: str, present: bool, yes: str, no: str):
        print(f"{'OK' if present else '— ':2}  {feature} · {yes if present else no}")

    print("Ananta · ferramentas locais")
    qs = binaries.resolve("qs") or shutil.which("qs")
    dbus = binaries.resolve("dbus-run-session") or shutil.which("dbus-run-session")
    report("Editor", bool(qs), qs, "instale o Quickshell")
    report("Compositor", bool(jay), jay, "instale o Jay ou defina MAFU_JAY")
    report("D-Bus da prévia", bool(dbus), dbus, "instale dbus-run-session")
    report("Cores do fundo", bool(shutil.which("matugen")), "Matugen", "instale o Matugen para extrair a paleta")

    def buildable(make, *args):
        try:
            return make(*args).is_file()
        except (OSError, ValueError, subprocess.SubprocessError):
            return False

    with tempfile.TemporaryDirectory(prefix="ananta-diagnostico-") as tmp:
        work = Path(tmp).resolve()
        history = buildable(build, "clipboard", work)
        gamma = buildable(build, "gamma", work)
        workspace = buildable(build, "workspace", work)
        switcher = buildable(window_preview.build, work)
    report("Criação de espaços na Visão geral", workspace, "componente compilado",
           "verifique cc, wayland-scanner e ext-workspace")
    report("Histórico de texto", history, "leitor compilado", "verifique cc, Wayland e ext-data-control")
    copy = bool(binaries.resolve("wl-copy"))
    codec = all(binaries.resolve(tool) for tool in ("ffmpeg", "ffprobe"))
    report("Histórico de imagens", history and copy and codec, "leitor, wl-copy e FFmpeg",
           "requer o leitor de texto, wl-copy, ffmpeg e ffprobe")
    report("Captura na sessão dedicada", bool(binaries.resolve("grim")),
           "grim" + (" e wl-copy" if copy else " disponível, instale wl-copy para copiar"),
           "instale grim")
    report("Recorte na janela", bool(binaries.resolve("ffmpeg")),
           "FFmpeg", "instale ffmpeg para recortar a captura do Jay")
    report("Miniaturas no Alt+Tab e na Visão geral", switcher, "componente de prévia compilado",
           "verifique os protocolos Wayland e libpng")
    report("Gamma e luz noturna", gamma, "componente compilado", "verifique cc, wayland-scanner e wayland-client")
    report("Brilho externo", bool(binaries.resolve("ddcutil")),
           "ddcutil", "instale ddcutil para monitores DDC/CI")
    fallback = binaries.resolve("brightnessctl")
    report("Brilho interno", bool(fallback), "sysfs e brightnessctl",
           "sysfs direto. O auxiliar opcional brightnessctl está ausente")
    print("Verificação local concluída. A sessão, as permissões e o monitor precisam de teste em uso.")
    return bool(qs and jay and dbus)
