#!/usr/bin/env python3
"""Open the editor or an existing Hyprland desktop."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import ananta_state
import binaries
import dependencies
import shell_profile as profiles
import session_identity
import session_tools
from installer_i18n import detect

HERE = Path(__file__).resolve().parent


class SessionError(RuntimeError):
    pass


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
        description=("Ananta Shell para Hyprland. Sem argumentos, abre os ajustes." if pt else
                     "Ananta Shell for Hyprland. Run without arguments to open Settings."))
    mode = parser.add_mutually_exclusive_group()
    images = parser.add_mutually_exclusive_group()

    def flag(group, name, legacy, en, br, value=None):
        # Keep the original namespace for internal launchers and old shortcuts.
        params = dict(metavar=value, default="") if value else dict(action="store_true")
        names = ["--" + name] if name == legacy else ["--" + name, "--" + legacy]
        group.add_argument(*names, dest=legacy.replace("-", "_"), help=br if pt else en, **params)

    file = "ARQUIVO" if pt else "FILE"
    flag(mode, "hyprland", "hyprland", "Open on the current Hyprland desktop.", "Abre no Hyprland atual.")
    flag(mode, "doctor", "diagnostico", "Check tools without starting a session.", "Verifica as ferramentas sem iniciar a sessão.")
    flag(mode, "export", "exportar", "Export the current profile as TOML.", "Exporta o perfil atual em TOML.", "NOME" if pt else "NAME")
    flag(mode, "inspect", "inspecionar", "Inspect a TOML or JSON profile.", "Inspeciona um perfil TOML ou JSON.", file)
    flag(mode, "apply", "aplicar", "Apply a profile and keep personal data.", "Aplica um perfil e preserva os dados pessoais.", file)
    flag(mode, "undo-profile", "desfazer-perfil", "Undo the last profile change.", "Desfaz o último perfil aplicado.")
    flag(mode, "list-profiles", "listar-perfis", "List saved profiles.", "Lista os perfis salvos.")
    flag(parser, "file", "arquivo", "Set the output file for --export.", "Escolhe o destino de --export.", file)
    flag(images, "no-images", "sem-imagens", "Skip images on export.", "Exporta sem copiar imagens.")
    flag(images, "with-personal-images", "com-imagens-pessoais", "Include the avatar and artwork.", "Inclui o avatar e a ilustração.")
    flag(parser, "keep-background", "sem-fundo", "Keep your wallpaper and palette.", "Mantém o fundo e a paleta atuais.")
    return parser.parse_args(argv)


def main() -> int:
    args = options()
    if args.diagnostico:
        return dependencies.main([])
    if args.exportar:
        res = profiles.export_profile(args.exportar, include_assets=not args.sem_imagens,
                                      include_personal_assets=args.com_imagens_pessoais,
                                      target_path=args.arquivo)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.inspecionar:
        res = profiles.inspect_profile(args.inspecionar, include_backdrop=not args.sem_fundo)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.aplicar:
        res = profiles.apply_profile(args.aplicar, include_backdrop=not args.sem_fundo)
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
        raise SessionError("Instale o Quickshell para abrir a shell.")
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
            raise SessionError("Não foi possível verificar a sessão atual do Hyprland.") from error
    if not args.hyprland:
        try:
            ananta_state.migrate_legacy_state(env)
        except OSError:
            pass
    os.execvpe(qs_bin,[qs_bin,"-n","-p",str(HERE)],env)


if __name__ == "__main__":
    try:
        # Keep the installed files available to the editor.
        # The inherited lock expires when this process (or its exec) exits.
        import fcntl
        release_fd = os.open(HERE.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
        fcntl.flock(release_fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        os.set_inheritable(release_fd, True)
        sys.exit(main())
    except (SessionError, profiles.ProfileError, OSError, subprocess.SubprocessError) as exc:
        print(str(exc),file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
