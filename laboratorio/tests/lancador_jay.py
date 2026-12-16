"""Exercise the actual launcher and controls with synthetic windows on VO-Lab."""
import __main__ as suite
import json
import re
import shutil
import subprocess
import time


def criar_aplicativo(raiz):
    """Tiny local .desktop entry. No GUI, system launcher or network required."""
    if not re.fullmatch(r"/tmp/validar-jay-[\w-]+", str(raiz)) or raiz.is_symlink():
        raise suite.Falha("o aplicativo de teste exige um perfil temporário")
    apps = raiz / "home/.local/share/applications"
    apps.mkdir(mode=0o700, exist_ok=True)
    app = apps / "org.ananta.WorkspaceTest.desktop"
    app.write_text("[Desktop Entry]\nType=Application\nName=Quasarênia\n"
                   f"Exec=/usr/bin/touch {raiz}/home/abriu\nTerminal=false\n", encoding="utf-8")


def verificar_lancador(env, qs, pid, monitor, jay, capturas, tamanho, raiz, perfil):
    runtime = raiz / "runtime"
    if not (env.get("MAFU_NESTED") == "1" and env.get("XDG_RUNTIME_DIR") == str(runtime)
            and re.fullmatch(r"/tmp/validar-jay-[\w-]+/runtime", str(runtime)) and not runtime.is_symlink()
            and re.fullmatch(r"wayland-\d+", env.get("WAYLAND_DISPLAY", ""))
            and (runtime / env["WAYLAND_DISPLAY"]).is_socket() and "WAYLAND_SOCKET" not in env
            and env["HOME"] == str(raiz / "home") and not env.get("ANANTA_HARDWARE")
            and suite.ipc_json(env, qs, pid, "shell", "estado")["screen"] == "VO-Lab"):
        raise suite.Falha("o teste do lançador exige uma sessão virtual privada")

    def state():
        data = suite.ipc_json(env, qs, pid, "laboratorio", "lancador")
        if data.get("issue"):
            raise suite.Falha(data["issue"], permanente=True)
        return data

    def verify(**expect):
        last = {}

        def check():
            last.update(state())
            return all(last.get(k) == v for k, v in expect.items())
        try:
            suite.esperar(str(expect), check, 6, monitor)
        except suite.Falha as exc:
            raise suite.Falha(f"{exc} · último estado {last}") from exc
        return last

    def step(action, **expect):
        suite.ipc(env, qs, pid, "laboratorio", "passo", action)
        time.sleep(.085)
        return verify(**expect)

    def foto(name):
        if capturas:
            time.sleep(.29)
            suite.capturar(env, jay, capturas / f"{name}-{tamanho[0]}x{tamanho[1]}.png")

    def close():
        suite.ipc(env, qs, pid, "shell", "fechar")
        verify(page="", showing=True)

    def open_view(**expect):
        return step("bar-launcher", page="menu", field=True, showing=True, **expect)

    step("settings-menu", expanded=True)
    step("menu-mode-spaces", mode="spaces", grid="5x2", remember=False)
    for columns, lines in ((10, 1), (2, 5), (5, 2)):
        key = f"{columns}x{lines}"
        step("menu-layout-" + key, grid=key)
        data = step("menu-test", page="menu", field=True, showing=True,
                    columns=columns, lines=lines, cols=10, selected=0)
        x, y, w, h = data["bounds"]
        if not (x >= 0 and y >= 0 and x+w <= tamanho[0] and y+h <= tamanho[1]):
            raise suite.Falha(f"grade {key} fora da tela {data['bounds']}")
        step("launcher-down", selected=1 if lines == 1 else columns)
        if key != "5x2":
            foto("00-grade-"+key)
        step("intro-esc", page="", showing=True, expanded=True)
    step("menu-remember", remember=True)
    foto("01-menus")
    step("menu-test", page="menu", field=True, cols=10, showing=True)
    foto("02-vazio")
    step("intro-esc", page="", showing=True)
    step("intro-esc", expanded=False)
    step("open-windows")
    time.sleep(.45)
    data = open_view(tiles=3, frames=3, workspace="1", selected=0)
    x, y, w, h = data["bounds"]
    if not (x >= 0 and y >= 0 and x+w <= tamanho[0] and y+h <= tamanho[1]):
        raise suite.Falha(f"grade fora da tela {data['bounds']}")
    foto("03-janelas")
    step("next", selected=1)
    step("launcher-down", selected=6)
    step("prev", selected=5)
    step("launcher-end", selected=9)
    step("launcher-start", selected=0)
    step("next", selected=1)
    step("intro-enter", page="", showing=True)
    open_view(workspace="2", selected=1, tiles=3)
    verify(kept=3)
    foto("04-espacos")
    # The first two window titles collide. Restoring their original titles
    # must not bring back old pixels of either window.
    step("duplicate", kept=1)
    step("unique", kept=1)
    step("workspace-1", page="", showing=True)
    open_view(workspace="1", tiles=3, frames=3)
    step("next", selected=1)
    step("intro-enter", page="", showing=True)
    open_view(workspace="2", kept=3)
    step("icons", kept=0)
    step("photos", kept=0)
    step("launcher-first", page="", showing=True)
    open_view(workspace="1", tiles=3, frames=3)
    step("launcher-math", query="120/4", answer="30")
    foto("05-calculo")
    step("intro-enter", page="", showing=True)
    copied = subprocess.run(["/usr/bin/wl-paste", "-n", "--type", "text/plain"], env=env,
                            capture_output=True, timeout=4)
    if copied.returncode or copied.stdout != b"30":
        raise suite.Falha("a conta não foi copiada na área de transferência do Jay privado")
    open_view(workspace="1")
    step("launcher-find", query="quasarenia", count=1, testApp=True)
    step("intro-enter", page="", showing=True)
    suite.esperar("executar o aplicativo encontrado sem acentos",
                  lambda: (raiz / "home/abriu").is_file(), 4, monitor)
    open_view(workspace="1")
    step("launcher-chars", query="dash")
    step("intro-esc", query="", page="menu")
    step("launcher-chars", query="dash")
    foto("06-busca")
    step("intro-enter", page="dashboard", showing=True)
    close()
    step("icons")
    open_view(tiles=3, frames=0, kept=0)
    foto("07-icones")
    step("space-apps")
    if not state()["count"]:
        raise suite.Falha("lista de aplicativos vazia")
    step("intro-esc", field=True, page="menu")
    step("space-wallpaper", page="wallpaper", showing=True)
    close()
    step("photos")
    open_view()
    step("space-music", page="dashboard", showing=True)
    close()
    step("close-windows")
    step("bar-button-dashboard", page="dashboard", showing=True)
    close()
    step("settings-menu", expanded=True)
    step("menu-icon", iconTab=True)
    foto("08-emblemas")
    for kind in ("plasma", "windows", "macos", "ubuntu", "ananta", "grid", "distro", "auto"):
        step("icon-option-"+kind, kind=kind)
        if kind=="windows":
            step("icon-tint", tinted=False)
            foto("09-windows")
            step("icon-tint", tinted=True)
    image_dir = raiz / "home/Emblemas"
    image_dir.mkdir(mode=0o700)
    custom = image_dir / "ícone #1.svg"
    shutil.copyfile(suite.LAB / "icons/ubuntu.svg", custom)
    step("launcher-folder")
    step("icon-file", folder=True, imageReady=True)
    foto("10-arquivo")
    step("intro-enter", folder=False, kind="custom", file=custom.name, tinted=False)
    step("icon-tint", tinted=True)
    foto("11-personalizado")
    step("launcher-saved")
    step("icon-option-grid", kind="grid")
    step("launcher-restored", kind="custom", tinted=True, ready=True)
    step("launcher-undo", kind="grid", ready=True)
    step("icon-file", kind="custom", ready=True)
    if custom.read_bytes() != (suite.LAB / "icons/ubuntu.svg").read_bytes():
        raise suite.Falha("o ícone original mudou")
    saved = json.loads(perfil.read_text())
    if saved.get("launcherIconPath") != str(custom) or saved.get("launcherMode") != "spaces":
        raise suite.Falha("o ícone ou a grade não foram salvos")
    step("discard-state", kind="custom", file=custom.name, ready=True)
    step("icon-try", page="menu", field=True, showing=True)
    close()
    print(f"    [ok] três grades, espaços, miniaturas, abrir app, copiar conta, ícones e estilo salvo em {tamanho}")
