#!/usr/bin/env python3
"""Open the editor, an existing Hyprland desktop, nested Wayland or dedicated Jay."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import ctypes
import errno
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import binaries
import ananta_state
from installer_i18n import detect
import jay_config as config
import shell_profile as profiles
import session_tools
import session_identity

HERE = Path(__file__).resolve().parent


def compositor() -> str:
    selected = os.environ.get("MAFU_JAY") or binaries.resolve_jay() or "jay"
    found = shutil.which(selected)
    if not found:
        raise config.JayError("Jay não encontrado. Instale o Jay ou defina MAFU_JAY com o caminho do binário.")
    return str(Path(found).resolve())


def prepare() -> Path:
    """Keep all session configuration in the same profile edited by the GUI."""
    path = config.config_path()
    if not path.exists():
        # New machines have no known connectors until layer-shell is mapped.
        config.save_state("", config.NEW_REVISION, {})
    else:
        config.read_state("")
    return path.parent


@contextmanager
def private_children():
    """Reap helpers that detach from a disposable Jay (notably jay portal).

    Only used by the single-threaded launchers around their private D-Bus.
    A process group alone misses daemons which create their own sessions.
    """
    get_subreaper, set_subreaper = 37, 36  # linux/prctl.h
    prctl = ctypes.CDLL(None, use_errno=True).prctl
    original = ctypes.c_int()
    children = Path(f"/proc/self/task/{os.getpid()}/children")

    def active():
        return {int(pid) for pid in children.read_text().split()}

    def interrupt(_signum, _frame):
        raise KeyboardInterrupt

    existing = active()
    if (prctl(get_subreaper, ctypes.byref(original), 0, 0, 0) or
            prctl(set_subreaper, 1, 0, 0, 0)):
        raise OSError(ctypes.get_errno(), "Não consegui isolar os processos da prévia.")
    previous = signal.signal(signal.SIGTERM, interrupt)
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, previous)
        try:
            # Give bus clients time to exit. Descendants may in turn be
            # adopted while their parents exit, so refresh the list each pass.
            for sig, delay in ((None, .12), (signal.SIGTERM, .5), (signal.SIGKILL, .35)):
                until = time.monotonic() + delay
                sent = set()
                while True:
                    remaining = active() - existing
                    if not remaining:
                        break
                    for pid in remaining:
                        try:
                            # Unreaped children keep their PID until waitpid.
                            if os.waitpid(pid, os.WNOHANG)[0] or not sig or pid in sent:
                                continue
                            os.kill(pid, sig)
                            sent.add(pid)
                        except (ChildProcessError, ProcessLookupError):
                            continue
                    if time.monotonic() >= until:
                        break
                    time.sleep(.02)
                if not remaining:
                    break
        finally:
            prctl(set_subreaper, original.value, 0, 0, 0)


def retire_preview(runtime: Path) -> None:
    """Do not traverse the temporary document portal while FUSE is unmounting."""
    portal = runtime / "doc"
    for _ in range(40):
        try:
            # Removing an empty mount point with rmdir fails while it is
            # mounted. Never walk through a live or disconnected document tree.
            try:
                portal.rmdir()
            except FileNotFoundError:
                pass
            shutil.rmtree(runtime)
            return
        except FileNotFoundError:
            if not runtime.exists():
                return
        except OSError as error:
            if error.errno not in (errno.ECONNABORTED, errno.ENOTCONN, errno.EBUSY, errno.ENOTEMPTY):
                raise
        time.sleep(.05)
    print(f"O portal ainda está em uso. Diretório temporário mantido em {runtime}.", file=sys.stderr)


def preview_profile(runtime: Path, env: dict, *, previews: bool = False,
                    nested_jay: Path | None = None) -> Path:
    """Generate the only profile a nested Jay may load, inside its private runtime."""
    for name, directory in {
        "HOME": "home", "XDG_STATE_HOME": "state", "XDG_CONFIG_HOME": "config",
        "XDG_CACHE_HOME": "cache", "XDG_DATA_HOME": "data", "TMPDIR": "tmp",
    }.items():
        folder = runtime / directory
        folder.mkdir(mode=0o700)
        env[name] = str(folder)
    env["TMP"] = env["TEMP"] = env["TMPDIR"]
    # Overrides that could pull in the real profile, caches or user directories.
    for name in (*session_tools.ENV, "JAY_SHELL_SESSION", "JAY_WINDOW_PREVIEWS", "JAY_CONFIG_SCHEMA", "JAY_SCHEMA",
                 "JAY_PREVIEW_ASSETS", "JAY_PREVIEW_WALLPAPER", "JAY_PREVIEW_GALLERY",
                 "XDG_CONFIG_DIRS", "XDG_PICTURES_DIR", "XDG_DOWNLOAD_DIR", "XDG_DOCUMENTS_DIR",
                 "GTK2_RC_FILES", "GTK_RC_FILES", "PULSE_CLIENTCONFIG", "PIPEWIRE_CONFIG_DIR"):
        env.pop(name, None)
    subprocess.run([sys.executable, "-B", str(HERE / "session.py"), "--preparar"],
                   env=env, stdout=subprocess.DEVNULL, check=True, timeout=15)
    path = runtime / "state" / config.APP_DIR / config.CONFIG_NAME
    doc = config.tomlkit.parse(path.read_text(encoding="utf-8"))
    if not doc.get("clients"):
        raise config.JayError("A prévia do Jay exige o Quickshell em um diretório de sistema confiável.")
    doc["clients"][0]["capabilities"].remove("session-lock")
    contents = config.tomlkit.dumps(doc)
    if previews:
        import window_preview

        try:
            window_preview.enable(doc, runtime)
            contents = config.tomlkit.dumps(doc)
        except (ValueError, OSError, subprocess.SubprocessError):
            print("Miniaturas indisponíveis. Continuando com ícones e títulos.", file=sys.stderr)
    doc = config.tomlkit.parse(contents)
    session_tools.enable(doc, runtime, nested_jay=nested_jay)
    path.write_text(config.tomlkit.dumps(doc), encoding="utf-8")
    return path.parent


def wayland_window(command: list[str], env: dict, previews: bool = False) -> int:
    env = env.copy()
    parent = env.get("WAYLAND_DISPLAY")
    runtime = env.get("XDG_RUNTIME_DIR")
    if not parent or not runtime or not (Path(runtime) / parent).is_socket():
        raise config.JayError("Abra a janela dentro de uma sessão Wayland.")
    # Jay can connect to the parent by absolute path. Its own clients get a
    # private socket tree and a new session bus, including the QS IPC registry.
    env["WAYLAND_DISPLAY"] = str(Path(runtime) / parent)
    for key in ("WAYLAND_SOCKET", "DISPLAY", "SWAYSOCK", "HYPRLAND_INSTANCE_SIGNATURE",
                "DBUS_SESSION_BUS_ADDRESS", "DBUS_STARTER_ADDRESS", "DBUS_STARTER_BUS_TYPE"):
        env.pop(key, None)
    private = tempfile.mkdtemp(prefix="mafu-", dir=runtime)
    try:
        env["XDG_RUNTIME_DIR"] = private
        # The nested preview must never change Wi-Fi, Bluetooth or host audio.
        env["DBUS_SYSTEM_BUS_ADDRESS"]="unix:path="+private+"/isolated-system"
        env["PIPEWIRE_RUNTIME_DIR"] = private
        env["PULSE_SERVER"]="unix:"+private+"/isolated-audio"
        env["MAFU_NESTED"]="1"
        folder = preview_profile(Path(private), env, previews=previews, nested_jay=Path(command[0]))
        with private_children():
            return subprocess.call(["dbus-run-session", "--", command[0], "--config-dir", str(folder),
                                    "run", "--backends", "wayland"], env=env)
    finally:
        retire_preview(Path(private))


def preview_child(env):
    """Wait for this child only. Never signal the compositor or sibling apps."""
    qs = env.get("ANANTA_QS") or binaries.resolve("qs") or "/usr/bin/qs"
    with subprocess.Popen([qs,"-n","-p",str(HERE)],env=env) as ui:
        def stop_child(signum, _frame):
            ui.send_signal(signum)
        previous=signal.signal(signal.SIGTERM,stop_child)
        try:
            return ui.wait()
        finally:
            signal.signal(signal.SIGTERM,previous)


def recovery_preview(env):
    """Qt.exit(75) is the isolated editor's explicit reconnect request.

    Normal exit, failure or a signal never start a second process. A lost API
    after the UI's preflight may open a local editor on the same display only.
    """
    import fcntl
    import select
    from contextlib import ExitStack

    if not session_identity.recovery_lab(env) or not session_identity.identify(env)["identityValid"]:
        raise ValueError("not-preview")
    pin=session_identity.display_pin(env)
    with ExitStack() as stack:
        runtime=os.open(env["XDG_RUNTIME_DIR"],os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        stack.callback(os.close,runtime)
        fcntl.flock(runtime,fcntl.LOCK_EX|fcntl.LOCK_NB)
        owner=os.pidfd_open(int(pin.split(":")[0]))
        stack.callback(os.close,owner)
        env={**env,"ANANTA_LAB_PIN":pin}
        if not session_identity.can_retry(env):
            raise ValueError("stale-preview")
        while True:
            code=preview_child(env)
            if code!=75:
                return code
            if select.select([owner],[],[],0)[0] or session_identity.display_pin(env)!=pin:
                raise ValueError("display-replaced")
            if not session_identity.can_retry(env):
                editor={key:value for key,value in env.items() if key not in
                        ("ANANTA_LAB_PIN","ANANTA_SESSION_BACKEND","ANANTA_SESSION_ROLE","ANANTA_DESKTOP",
                         "ANANTA_COMPOSITOR_EXE","HYPRLAND_INSTANCE_SIGNATURE")}
                return preview_child(editor)


def options(argv=None):
    pt = detect() == "pt"
    parser = argparse.ArgumentParser(
        prog="./open.sh", allow_abbrev=False,
        description=("Ananta Shell para Hyprland. Modos do Jay são legado em remoção. Sem argumentos, abre os ajustes." if pt else
                     "Ananta Shell for Hyprland. Jay modes are legacy and deprecated. Run without arguments to open Settings."))
    mode = parser.add_mutually_exclusive_group()
    images = parser.add_mutually_exclusive_group()

    def flag(group, name, legacy, en, br, value=None):
        # Keep the original namespace for internal launchers and old shortcuts.
        params = dict(metavar=value, default="") if value else dict(action="store_true")
        names = ["--" + name] if name == legacy else ["--" + name, "--" + legacy]
        group.add_argument(*names, dest=legacy.replace("-", "_"), help=br if pt else en, **params)

    file = "ARQUIVO" if pt else "FILE"
    flag(mode, "hyprland", "hyprland", "Open on the current Hyprland desktop.", "Abre no Hyprland atual.")
    flag(mode, "window", "janela", "[legacy] Try Jay in a disposable Wayland window.", "[legado] Abre o Jay em uma janela descartável.")
    flag(mode, "session", "sessao", "[legacy] Start Jay from a TTY.", "[legado] Inicia o Jay em um TTY.")
    flag(mode, "doctor", "diagnostico", "Check tools without starting a session.", "Verifica as ferramentas sem iniciar a sessão.")
    flag(mode, "prepare", "preparar", "Prepare the session profile.", "Prepara o perfil da sessão.")
    flag(mode, "export", "exportar", "Export the current profile as TOML.", "Exporta o perfil atual em TOML.", "NOME" if pt else "NAME")
    flag(mode, "inspect", "inspecionar", "Inspect a TOML or JSON profile.", "Inspeciona um perfil TOML ou JSON.", file)
    flag(mode, "apply", "aplicar", "Apply a profile and keep personal data.", "Aplica um perfil e preserva os dados pessoais.", file)
    flag(mode, "undo-profile", "desfazer-perfil", "Undo the last profile change.", "Desfaz o último perfil aplicado.")
    flag(mode, "list-profiles", "listar-perfis", "List saved profiles.", "Lista os perfis salvos.")
    flag(parser, "file", "arquivo", "Set the output file for --export.", "Escolhe o destino de --export.", file)
    flag(images, "no-images", "sem-imagens", "Skip images on export.", "Exporta sem copiar imagens.")
    flag(images, "with-personal-images", "com-imagens-pessoais", "Include the avatar and artwork.", "Inclui o avatar e a ilustração.")
    flag(parser, "with-jay", "com-jay", "[legacy] Export Jay settings too.", "[legado] Inclui ajustes do Jay na exportação.")
    flag(parser, "keep-background", "sem-fundo", "Keep your wallpaper and palette.", "Mantém o fundo e a paleta atuais.")
    flag(parser, "skip-jay", "sem-jay", "[legacy] Skip Jay settings when applying.", "[legado] Ignora ajustes do Jay ao aplicar.")
    flag(parser, "thumbnails", "miniaturas", "Enable window thumbnails with --window.", "Ativa miniaturas com --window.")
    args = parser.parse_args(argv)
    if args.miniaturas and not args.janela:
        parser.error("--thumbnails exige --window" if pt else "--thumbnails requires --window")
    return args


def _warn_jay_deprecated() -> None:
    message = ("Aviso: o suporte ao Jay está descontinuado e será removido em versões futuras."
               if detect() == "pt" else
               "Warning: Jay support is deprecated and will be removed in future releases.")
    print(message, file=sys.stderr)


def main() -> int:
    args = options()
    if args.janela or args.sessao or args.preparar or (args.exportar and args.com_jay):
        _warn_jay_deprecated()
    if args.diagnostico:
        try:
            binary = compositor()
        except config.JayError:
            binary = None
        return 0 if session_tools.diagnose(binary) else 1
    if args.exportar:
        res = profiles.export_profile(args.exportar, include_assets=not args.sem_imagens,
                                      include_personal_assets=args.com_imagens_pessoais,
                                      include_jay=args.com_jay, target_path=args.arquivo)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.inspecionar:
        res = profiles.inspect_profile(args.inspecionar, include_backdrop=not args.sem_fundo,
                                       include_jay=not args.sem_jay)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.aplicar:
        res = profiles.apply_profile(args.aplicar, include_backdrop=not args.sem_fundo, include_jay=not args.sem_jay)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.desfazer_perfil:
        res = profiles.undo_profile()
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.listar_perfis:
        res = profiles.list_profiles()
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    qs_bin = binaries.resolve("qs") or shutil.which("qs")
    if not qs_bin:
        raise config.JayError("Instale o Quickshell para abrir a shell.")
    env = session_identity.desktop_environment(os.environ)
    for key in session_tools.ENV:
        env.pop(key, None)
    env.pop("JAY_SHELL_SESSION",None)
    env.pop("JAY_WINDOW_PREVIEWS", None)
    for key in ("ANANTA_DAILY", "ANANTA_DAILY_EVENTS", "ANANTA_DAILY_LOCK", "ANANTA_DAILY_PERSISTENT", "ANANTA_LAB_PIN", "ANANTA_SESSION_PID", "ANANTA_DESKTOP", "ANANTA_SESSION_BACKEND", "ANANTA_SESSION_ROLE", "ANANTA_COMPOSITOR_EXE"):
        env.pop(key, None)
    env["PYTHONDONTWRITEBYTECODE"]="1"
    env.update(binaries.resolve_env_map())
    env.setdefault("ANANTA_QS", qs_bin)
    if args.hyprland:
        try:
            if os.environ.get("JAY_SHELL_SESSION"):
                raise ValueError("jay")
            hypr_exe = binaries.resolve("Hyprland") or shutil.which("Hyprland") or session_identity.resolve_hyprland_exe(env)
            env = session_identity.hyprland_desktop(env, hypr_exe)
            if env["ANANTA_SESSION_ROLE"] == "attached" and "MAFU_NESTED" not in env:
                for key,name in (("ANANTA_GRIM","grim"),("ANANTA_WL_COPY","wl-copy"),("ANANTA_RECORDER","wf-recorder")):
                    resolved=binaries.resolve(name)
                    if resolved:
                        env[key]=resolved
                if "ANANTA_WL_COPY" in env and all(binaries.resolve(p) for p in ("ffmpeg","ffprobe")):
                    env["ANANTA_CLIP_IMAGES"]="1"
            if session_identity.recovery_lab(env):
                return recovery_preview(env)
        except (OSError, ValueError, RuntimeError) as error:
            raise config.JayError("Não foi possível verificar a sessão atual do Hyprland.") from error
    if not (args.janela or args.sessao or args.preparar):
        if not args.hyprland:
            try:
                ananta_state.migrate_legacy_state(env)
            except OSError:
                pass
        os.execvpe(qs_bin,[qs_bin,"-n","-p",str(HERE)],env)
    if args.preparar:
        print(prepare())
        return 0
    binary=compositor()
    if args.sessao and (env.get("WAYLAND_DISPLAY") or env.get("DISPLAY")):
        raise config.JayError("Abra a sessão completa em um TTY. No desktop atual, use --window.")
    # Keep tree queries on the selected compositor even for a renamed binary.
    env["MAFU_JAY"]=binary
    env["PATH"]=str(Path(binary).parent)+os.pathsep+env.get("PATH",os.defpath)
    env["XDG_SESSION_TYPE"]="wayland"
    env["XDG_CURRENT_DESKTOP"]="jay"
    env["QT_QPA_PLATFORM"]="wayland"
    if args.janela:
        return wayland_window([binary], env, previews=args.miniaturas)
    if not env.get("DBUS_SESSION_BUS_ADDRESS"):
        # The PID retained across exec identifies this exact compositor when
        # the shell later requests logout from its own tagged display.
        if env.get("ANANTA_PRIVATE_BUS"):
            raise config.JayError("O D-Bus da sessão não iniciou.")
        env["ANANTA_PRIVATE_BUS"] = "1"
        os.execvpe("dbus-run-session", ["dbus-run-session", "--", sys.executable, "-B",
                                         str(HERE / "session.py"), "--sessao"], env)
    env.pop("ANANTA_PRIVATE_BUS", None)
    env["ANANTA_SESSION_PID"] = str(os.getpid())
    directory = prepare()
    session_tools.prepare_session(directory)
    env["ANANTA_HARDWARE"] = "1"
    command=[binary,"--config-dir",str(directory),"run","--backends","metal"]
    os.execvpe(command[0],command,env)


if __name__ == "__main__":
    try:
        # Keep the installed files available to the editor and nested Jay.
        # The inherited lock expires when this process (or its exec) exits.
        import fcntl
        release_fd = os.open(HERE.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
        fcntl.flock(release_fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        os.set_inheritable(release_fd, True)
        sys.exit(main())
    except (config.JayError, profiles.ProfileError, OSError, subprocess.SubprocessError) as exc:
        print(str(exc),file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
