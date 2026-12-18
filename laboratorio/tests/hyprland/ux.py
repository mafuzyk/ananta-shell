"""Test pointer interactions end to end inside guest.py's isolated compositor."""
import json
import os
from pathlib import Path
import struct
import subprocess as sp
import sys
import time


def tray_click(g, stack, child, pos):
    g.require(0 < pos[0] < 1920 and 0 < pos[1] < 100, "Bandeja fora da barra.")
    click = g.pointer(stack, child)
    click(*pos,273)
    return click


def preset_tray(g, shell, output, event, state):
    for theme in ("material","plasma","windows","macos","ubuntu"):
        event("preset-"+theme)
        g.until("bandeja em "+theme, shell, lambda:state()["hasMenu"])
        event("right/tray-item-0")
        g.until("menu em "+theme, shell, lambda:state()["trayRows"] == 8)
        event("escape")
    event("disable-tray")
    g.require(not state()["tray"], "A bandeja permanece ativa")
    event("enable-tray")
    g.until("bandeja após reativação",shell,lambda:state()["hasMenu"])
    print("[ok] Bandeja SNI em cinco temas, menu, desativação e reativação.")
    event("right/dock-item-pin:settings")
    event("left/dock-toggle-pin")
    event("dock-unpinned")
    event("right/dock-item-menu")
    event("left/dock-add-pin")
    event("search-pin")
    event("left/dock-pick-settings")
    event("dock-restored")
    if state()["hasApps"]:
        event("right/dock-item-menu")
        event("left/dock-add-pin")
        event("search-app")
        event("dock-accept")
        event("dock-added")
        print("[ok] Fixar aplicativo por busca e Enter.")
    print("[ok] Clique direito, desafixar e restaurar na dock Ubuntu.")


def frame_layout(g, stack, shell, output, state, event, select, calls):
    """Check actual exclusive zones, client geometry and both levels of the flyout."""
    def dock_layer():
        levels = g.observe("layers")[output]["levels"]
        boxes = [p for layer in levels.values() for p in layer
                 if p["pid"] == shell.pid and p["namespace"] == "mafu-dock"]
        return boxes[0] if len(boxes) == 1 else None

    def dock_icons():
        # A rotated layer can report the right rectangle but keep a stretched
        # previous buffer. Sample the icons at the centre of the real hit strip.
        box = dock_layer()
        if not box:
            return False
        x, y, w, h = (box[key] for key in ("x", "y", "w", "h"))
        length, depth = max(w,h), min(w,h)
        if depth != dock_depth or length < 3*depth or min(x, y, 1920-x-w, 1080-y-h) < 0:
            return False
        image = g.frame(output)
        counts = [0, 0, 0]
        for along in range(length):
            for across in range(depth//3, 2*depth//3):
                dx, dy = (along, across) if w > h else (across, along)
                i = ((y+dy)*1920+x+dx)*3
                if min(image[i:i+3]) > 155:
                    counts[3*along//length] += 1
        return min(counts) > 15

    app = g.launch(stack, "boxed", ["qs", "-n", "-p", str(g.BASE/"client")])
    sides = ("left", "top", "right", "bottom")
    g.until("janela de teste", app, lambda: any(w["pid"] == app.pid for w in g.observe("clients")))
    cases = (("top", 7, "off"), ("top", 24, "bottom"), ("top", 24, "left"),
             ("left", 24, "top"), ("right", 24, "right"), ("bottom", 24, "bottom"),
             ("top", 24, "top"), ("hidden", 13, "left"), ("hidden", 0, "left"),
             ("top", 0, "top"), ("hidden", 13, "bottom"), ("hidden", 7, "off"))
    for edge, thickness, dock in cases:
        label = f"frame-{edge}-{thickness}-{dock}"
        event(label)
        s = state()
        bar_depth, dock_depth = s["barDepth"], s["dockDepth"]
        g.require((edge == "hidden" or bar_depth > 0) and (dock == "off" or dock_depth > 0), label)
        want = [thickness + (bar_depth if edge == e else 0) + (dock_depth if dock == e else 0)
                for e in sides]

        def fitted():
            if g.observe("monitors")[0]["reserved"] != want:
                return False
            window, = (w for w in g.observe("clients") if w["pid"] == app.pid)
            x, y = window["at"]
            w, h = window["size"]
            if min(x-want[0], y-want[1], 1920-x-w-want[2], 1080-y-h-want[3]) < 0:
                return False
            if dock == "off":
                return True
            box = dock_layer()
            if not box:
                return False
            offset = (box["x"], box["y"], 1920-box["x"]-box["w"], 1080-box["y"]-box["h"])
            return offset[sides.index(dock)] == thickness + (bar_depth if edge == dock else 0)

        g.until(label, shell, fitted, seconds=2)
        if edge != "hidden":
            # Verify the bar's actual visual bounds, including the trailing
            # controls. A correct reservation alone can still hide the clock.
            bx, by, bw, bh = state()["barBox"]
            layers = g.observe("layers")[output]["levels"]
            bar, = (p for level in layers.values() for p in level
                    if p["pid"] == shell.pid and p["namespace"] == "mafu-barra")
            x, y = bar["x"] + bx, bar["y"] + by
            g.require(min(x, y, 1920-x-bw, 1080-y-bh) >= thickness and min(bw, bh) > 0,
                      "A moldura cobriu a barra em " + label)
        if dock != "off":
            g.until("ícones centrais do dock em " + label, shell, dock_icons, seconds=1.25)
        if (edge, dock) == ("top", "bottom"):
            g.shot("ux-frame", output)
            # Geometry alone cannot prove a frame was painted above a client.
            image = g.frame(output)
            def pixel(x, y):
                i = (y*1920 + x)*3
                return image[i:i+3]
            ink = pixel(12, 540)
            g.require(max(ink) > 100 and all(pixel(x,y) == ink for x,y in
                      ((1908,540),(960,12),(960,1068),(12,1075),(1908,1075))),
                      "A moldura foi encoberta pela janela ou pelo dock.")
            # After closing the SNI menu the bar may regain mouse focus.
            # A keyboard hint must not reappear over the frame or the app.
            g.require(not state()["trayTip"] and all(pixel(x,12) == ink for x in range(1680,1825)),
                      "A dica da bandeja ficou sobre a moldura depois de fechar o menu.")
            del image
        if (edge, dock) in (("top", "bottom"), ("right", "right"), ("bottom", "bottom"), ("left", "top")):
            # Open the real popup on every edge. The check also covers the
            # bottom/right conversion from output to layer-local coordinates.
            event("right/tray-item-0")
            g.until("menu em " + label, shell, lambda: state()["trayRows"] == 8 and state()["trayAction"])
            menu = state()
            x, y, w, h = menu["trayBox"]
            g.require(min(x-want[0], y-want[1], 1920-x-w-want[2], 1080-y-h-want[3]) >= 5,
                      "A bandeja invadiu a moldura em " + label)
            count = calls().count("click-2")
            select(*menu["trayAction"], 272)
            g.until("ação da bandeja em " + label, shell,
                    lambda: calls().count("click-2") == count + 1 and not state()["opened"])
            event("preview-volume")
            def osd_fits():
                levels = g.observe("layers")[output]["levels"]
                return any(p["pid"] == shell.pid and p["namespace"] == "ananta-osd"
                           and [p["x"], p["y"], 1920-p["x"]-p["w"], 1080-p["y"]-p["h"]] == want
                           for layer in levels.values() for p in layer)
            g.until("indicador dentro da moldura em " + label, shell, osd_fits, seconds=2)
            event("controls" if edge in ("top","right") else "timer")
            x, y, r, b = state()["card"]
            g.require(min(x-want[0], y-want[1], 1920-r-want[2], 1080-b-want[3]) >= 0 and
                      r > x and b > y, "Painel invadiu a moldura em " + label)
            if edge == "right":
                g.shot("ux-controls", output)
            event("dismiss")
    event("frame-top-0-off")
    print("[ok] 12 posições de barra, moldura e dock, com janela real, pixels dos ícones, menu da bandeja, volume e controles nas quatro bordas.")
    event("rail-on")
    for edge, thickness, requested in (("top",0,"left"), ("top",0,"right"), ("left",7,"top"),
                                       ("bottom",12,"bottom"), ("top",0,"auto"), ("hidden",0,"left")):
        dock = "bottom" if requested == "auto" else requested
        label = f"frame-{edge}-{thickness}-{requested}"
        event(label)
        s = state()
        bar_depth, dock_depth = s["barDepth"], s["dockDepth"]
        want = [thickness + (bar_depth if edge == e else 0) + (dock_depth if dock == e else 0)
                for e in sides]
        def full_length():
            if not fitted():
                return False
            box = dock_layer()
            if not box:
                return False
            x, y, w, h = (box[key] for key in ("x","y","w","h"))
            if dock in ("left", "right"):
                return w == dock_depth and y == want[1] and h == 1080-want[1]-want[3]
            return h == dock_depth and x == want[0] and w == 1920-want[0]-want[2]
        g.until("dock inteira "+label, shell, full_length, seconds=3)
        if (edge, dock) == ("top", "left"):
            def joined():
                image = g.frame(output)
                def rgb(x, y):
                    i = (y*1920+x)*3
                    return image[i:i+3]
                black = bytes.fromhex("131313")
                return (all(rgb(x,y) == black for x,y in ((320,14),(1,29),(1,30),(1,700),(1,1079))) and
                        any(min(rgb(x,y))>160 for x in range(9,dock_depth-9) for y in range(1033,1064)))
            g.until("junção #131313 e lançador no rodapé", shell, joined, seconds=3)
            g.shot("ux-ubuntu", output)
            for hidden in (True,False):
                g.require(g.observe("activewindow")["pid"] == app.pid, "Janela de teste sem foco")
                sp.run(["hyprctl","dispatch",'hl.dsp.window.fullscreen({mode="fullscreen",action="toggle"})'],
                       check=True,stdout=sp.DEVNULL,timeout=3)
                def hidden_edges():
                    layers = g.observe("layers")[output]["levels"]
                    return (g.observe("monitors")[0]["reserved"] == [0,0,0,0] and
                            not any(p["pid"] == shell.pid and p["namespace"] in ("mafu-dock","mafu-barra")
                                    for layer in layers.values() for p in layer))
                g.until("tela cheia e retorno", shell, hidden_edges if hidden else full_length)
    event("rail-off")
    print("[ok] Ubuntu com ícones de 39 px, junção #131313, lançador, tela cheia e quatro bordas.")


def frozen_selection(g, stack, shell, output, state, event, folder):
    # Change an independent Wayland client's content after pressing the mouse.
    # The selection and the published PNG must both retain the original pixels.
    client = g.BASE/"client"
    app = g.launch(stack, "moving", ["qs", "-n", "-p", str(client)])
    g.until("janela para recortar", app, lambda: any(w["pid"] == app.pid for w in g.observe("clients")))
    g.require(g.ipc(client,"client","frame","true")=="true", "Primeiro quadro")
    def frame_color():
        i = (540*1920+1100)*3  # avoid the virtual pointer at 960,540
        return bytes(g.frame(output)[i:i+3])
    g.until("primeiro quadro desenhado",app,lambda: frame_color()==bytes.fromhex("2876b8"))
    before = g.frame(output)
    existing = set(folder.glob("*.png"))
    event("capture")
    event("region-key")
    g.until("imagem congelada", shell, lambda: state().get("frozen"))
    event("region-start")
    g.require(g.ipc(client,"client","frame","false")=="true", "Segundo quadro")
    time.sleep(.3)
    during = g.frame(output)
    event("region-finish")
    g.until("publicação do recorte", shell, lambda: not state().get("taking",True))
    saved, = set(folder.glob("*.png")) - existing
    raw = sp.check_output(["ffmpeg","-v","error","-threads","1","-i",str(saved),
        "-threads","1","-f","rawvideo","-pix_fmt","rgb24","-"], timeout=5)
    g.require(len(raw)==760*480*3, "Tamanho do recorte congelado")
    g.until("segundo quadro visível",app,lambda: frame_color()==bytes.fromhex("c05849"))
    after = g.frame(output)
    def center(data, stride, left, top):
        return b"".join(data[(y*stride+left)*3:(y*stride+left+520)*3] for y in range(top,top+160))
    reference = center(before,1920,700,460)
    changed = sum(abs(a-b)>8 for a,b in zip(reference,center(after,1920,700,460)))
    # QTest moves the logical pointer. The virtual compositor can still paint
    # its software cursor in the middle of the selection while the button is held.
    shown = center(during,1920,700,460)
    outside_cursor = sum(a!=b for n,(a,b) in enumerate(zip(reference,shown))
                         if abs(n//3%520-260)>32 or abs(n//3//520-80)>32)
    expected = b"".join(before[(y*1920+580)*3:(y*1920+1340)*3] for y in range(300,780))
    g.require(changed>300 and outside_cursor==0 and expected==raw,
              f"Quadro original divergente: mudança={changed}, tela={outside_cursor}, PNG={sum(a!=b for a,b in zip(expected,raw))}")
    g.ipc(client, "client", "done")
    g.require(app.wait(timeout=4)==0, "Cliente de teste não saiu.")
    print("[ok] Conteúdo mudou durante o arraste.",changed,"canais mudaram. Seleção preservada fora do cursor e PNG 760×480 idêntico ao quadro inicial.")


def run(g, stack, instance, output, child):
    root, base = g.ROOT, g.BASE
    g.require(Path(__file__).resolve() == Path("/opt/ananta/ux.py")
              and root == Path("/tmp/mafu-g") and Path.cwd() == root
              and os.environ.get("ANANTA_GUEST") == "1" and os.environ.get("MAFU_NESTED") == "1"
              and os.environ.get("WAYLAND_DISPLAY") == "wayland-1"
              and os.environ.get("XDG_RUNTIME_DIR") == str(root)
              and not any(Path(p).exists() for p in ("/run/user", "/run/dbus", "/dev/input", "/home"))
              and g.peer("wayland-1", child), "Ensaio de interação fora do convidado.")
    # The power helper intentionally clears the caller's bus variables. Route
    # its default system bus to the guest's disposable bus, never to the host.
    address = os.environ["DBUS_SESSION_BUS_ADDRESS"].split(",")[0]
    g.require(address.startswith("unix:path=/tmp/mafu-g/"), "Barramento inválido.")
    socket = Path(address.removeprefix("unix:path="))
    g.require(socket.is_socket() and socket.resolve() == socket and socket.parent == root, "Barramento alheio.")
    Path("/run/dbus").mkdir()
    Path("/run/dbus/system_bus_socket").symlink_to(socket)
    service = g.launch(stack, "ux-service", ["python3", "-IB", str(base/"ux_services.py")])
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ANANTA_", "MAFU_", "JAY_"))}
    env.update(XDG_PICTURES_DIR=str(root/"home/Imagens"),
               ANANTA_SESSION_PID=str(child.pid), ANANTA_DAILY="1", ANANTA_SESSION_ROLE="attached",
               ANANTA_SESSION_BACKEND="hyprland", ANANTA_DESKTOP="1", ANANTA_COMPOSITOR_EXE="/usr/bin/Hyprland",
               ANANTA_GRIM="/usr/bin/grim", ANANTA_WL_COPY="/usr/bin/wl-copy")
    sys.path.insert(0, str(g.LAB))
    from adapters.hyprland.settings import Connection
    peer = Connection(env)
    g.require(peer.pid == child.pid and peer.request == instance/".socket.sock", "Compositor alheio.")
    shell = g.launch(stack, "qs", ["qs", "-n", "-p", str(g.LAB)], env=env)

    def state():
        # A quick-settings page can briefly use the guest's last process
        # slot while querying services. Retry only the read-only probe.
        for attempt in range(11):
            try:
                return json.loads(g.ipc(g.LAB, "ux", "report") or "{}")
            except BlockingIOError:
                if attempt == 10:
                    raise
                time.sleep(.1)

    def event(key):
        g.require(g.ipc(g.LAB, "ux", "event", key) == "true", "Sem alvo para " + key)
        time.sleep(.27)

    def calls():
        path = root/"service-events"
        return path.read_text().splitlines() if path.is_file() else []

    def system_calls():
        return [c for c in calls() if c in ("Suspend", "Hibernate", "Reboot", "PowerOff")]

    def energy_ready():
        s = state()
        return s.get("page") == "power-menu" and not s["probing"] and s["states"]["poweroff"] == "yes"

    try:
        g.until("cliente SNI", shell, lambda: state().get("hasMenu"), 10)
        s = state()
        g.require(s["daily"] and s["logout"] and not s["expanded"], "Fora da shell diária.")
        event("left/tray-item-0")
        event("middle/tray-item-0")
        pos = state()["pos"]
        select = tray_click(g, stack, child, pos)
        g.until("menu da bandeja", shell, lambda: state()["trayRows"] == 8 and state()["traySettled"] and "GetLayout" in calls())
        s = state()
        g.require(not s["page"] and not s["expanded"] and calls().count("Activate") == 1
                  and calls().count("SecondaryActivate") == 1, "Clique da bandeja vazou para a barra.")
        g.shot("ux-tray", output)
        light, ink, accent, check = s["trayColors"]
        g.require(light < .5 and min(ink, accent, check) >= 4.5, "Contraste da bandeja escura.")
        g.require(min(s["barContrast"]) >= 4.5, "Contraste da barra com a paleta escura.")
        # Pick the second action with a real pointer in the nested compositor.
        select(*s["trayAction"], 272)
        g.until("Preferências do SNI", service,
                lambda: "click-2" in calls() and not state().get("opened", True))
        g.require([c for c in calls() if c.startswith("click-")] == ["click-2"], "Item de menu indevido.")
        select(*pos, 273)
        g.until("reabrir a bandeja", shell, lambda: state()["trayRows"] == 8)
        event("tray-home")
        for _ in range(3):
            event("tray-down")
        g.require(state()["trayIndex"] == 5, "A seleção parou em separador ou item indisponível.")
        event("tray-right")
        g.until("submenu de perfis", shell, lambda: state()["trayRows"] == 36)
        event("tray-end")
        s = state()
        g.shot("ux-tray-end", output)
        g.require(s["trayFocus"] and s["trayInView"] and s["trayIndex"] == 35 and 0 < s["trayHeight"] <= 1080-s["barDepth"],
                  "A última ação não cabe na tela.")
        event("tray-left")
        s = state()
        g.require(s["trayFocus"] and s["trayDepth"] == 0 and s["trayIndex"] == 5,
                  "A volta ao menu perdeu a seleção.")
        event("tray-right")
        g.until("reabrir submenu", shell, lambda: state()["trayRows"] == 36)
        event("tray-end")
        event("enter")
        g.until("ativar a última ação", service, lambda: "click-135" in calls() and not state()["opened"])
        event("tray-light")
        select(*pos, 273)
        g.until("menu para cancelar", shell, lambda: state()["trayRows"] == 8)
        event("tray-home")
        light, ink, accent, check = state()["trayColors"]
        g.require(light > .5 and min(ink, accent, check) >= 4.5, "Contraste da bandeja clara.")
        g.require(min(state()["barContrast"]) >= 4.5, "Contraste da barra com a paleta clara.")
        g.shot("ux-tray-light", output)
        event("escape")
        g.until("Escape na bandeja", shell, lambda: not state()["opened"])
        event("tray-restore")
        select(*pos, 273)
        g.until("menu para clique externo", shell, lambda: state()["trayRows"] == 8)
        event("tray-hide")
        s = state()
        g.require(s["opened"] and s["trayPinned"] and s["barExpanded"],
                  "Ocultar automaticamente fechou a barra enquanto o menu estava aberto.")
        select(850, 440, 272)
        g.until("clique externo e recolhimento da barra", shell, lambda: not state()["opened"] and not state()["barExpanded"])
        event("tray-show")
        g.require(state()["barExpanded"], "A barra não voltou depois de desligar a ocultação automática.")
        g.require([c for c in calls() if c.startswith("click-")] == ["click-2","click-135"],
                  "Uma ação da bandeja disparou ao navegar ou cancelar.")
        print("[ok] Bandeja SNI clara e escura, três botões, submenu com 36 itens, teclado, Escape, clique externo e barra automática.")

        event("motion-enter")
        g.until("abertura animada", shell, lambda: state()["settled"])
        g.require(state()["moving"], "Controles não cresceram durante a abertura.")
        settled = state()["card"]
        event("motion-reverse")
        g.until("reversão no mesmo cartão", shell, lambda: state()["resumed"] and state()["settled"])
        event("motion-snap")
        g.require(state()["card"] == settled, "Menos movimento mudou a posição final do cartão.")
        print("[ok] Controles a 50%, saída revertida sem salto e Menos movimento durante a saída.")
        # Cover both system fallbacks and restore Material for the remaining checks.
        for skin in ("yaru", "apple", "material"):
            event("controls-theme/" + skin)
            if not state()["page"]:
                event("controls")
            g.until("painel " + skin, shell, lambda: state()["settled"])
            event("focus-detail-audio")
            event("enter")
            g.until("detalhe de áudio por teclado", shell, lambda: state()["detail"] == "audio")
            event("escape")
            g.require(state()["focusName"] == "quick-detail-audio" and state()["focusOk"],
                      "Escape não voltou ao atalho de áudio.")
            event("enter")
            g.until("reabrir detalhe", shell, lambda: state()["detail"] == "audio")
            event("hide-detail-links")
            event("escape")
            s = state()
            g.require(s["page"] == "controls" and s["detail"] == "" and s["focusOk"] and s["focusSafe"] and s["focusName"],
                      "Escape no detalhe sem sender visível perdeu o foco seguro.")
            event("show-detail-links")
            event("escape")
            g.until("fechar antes do atalho direto", shell, lambda: not state()["page"])
            event("detail-audio-direct")
            g.until("detalhe de áudio direto", shell, lambda: state()["detail"] == "audio"
                    and state()["focusName"] == "mixer-back" and state()["settled"])
            event("escape")
            s = state()
            g.require(s["page"] == "controls" and s["detail"] == "" and s["focusOk"] and s["focusSafe"] and s["focusName"],
                      "Escape no detalhe aberto diretamente perdeu o foco seguro.")
            event("tab")
            g.require(state()["focusOk"] and state()["focusName"] != s["focusName"], "Tab não avançou.")
            event("backtab")
            g.require(state()["focusOk"] and state()["focusName"] == s["focusName"], "Shift+Tab não voltou.")
            event("escape")
            g.until("Escape na raiz dos controles", shell, lambda: state()["page"] == "")
            print("[ok] Escape em detalhes dos controles devolve foco seguro sem sender e fecha na raiz.")
        event("controls")
        g.until("reabrir controles para energia", shell, lambda: state()["page"] == "controls" and state()["settled"])
        event("left/quick-power")
        g.until("menu de energia", shell, energy_ready)
        s = state()
        g.require(s["states"]["lock"] == s["states"]["suspend"] == "no-lock"
                  and s["states"]["logout"] == s["states"]["reboot"] == "yes"
                  and s["states"]["hibernate"] == "na" and s["failed"],
                  "Falha parcial ocultou outras capacidades do login simulado.")
        g.require(state()["reasons"], "Ação de energia indisponível sem motivo legível.")
        g.shot("ux-power", output)
        event("left/power-poweroff")
        event("left/power-confirm")
        s = state()
        g.require(s["shortPress"] and s["confirm"] == "poweroff" and not system_calls(),
                  "Clique curto sem orientação ou com efeito indevido.")
        g.require(s["actionsAligned"], "Botões de confirmação de energia desalinhados.")
        g.shot("ux-confirm", output)
        event("press/power-confirm")
        g.until("progresso da confirmação", shell, lambda: state().get("hold") == 1, 3)
        g.require(not system_calls(), "Energia acionada antes de soltar.")
        event("release/power-confirm")
        g.until("pedido confirmado", shell, lambda: state().get("page") == "" and bool(system_calls()))
        g.require(system_calls() == ["PowerOff"] and calls().count("CanPowerOff") == 2,
                  "Pedido de desligamento duplicado ou sem revalidação.")
        print("[ok] logind simulado, hibernação indisponível, dica após clique curto e uma confirmação.")

        event("enable")
        g.require(state()["available"], "Não habilitou captura no convidado.")
        event("controls")
        # Let the panel finish its entrance before taking the reference.
        time.sleep(.45)
        g.shot("ux-before", output)
        desktop = g.frame(output)
        event("left/quick-capture")
        g.require(state()["backdrop"] == "controls", "Abrir captura descartou os controles.")
        event("escape")
        g.require(state()["page"] == "controls", "Esc da captura fechou os controles.")
        event("left/quick-capture")
        event("enter")
        g.until("captura do painel", shell, lambda: state().get("saved") and not state()["taking"])
        g.require(state()["page"] == "controls", "A captura não devolveu os controles.")
        [picture] = (root/"home/Imagens/Capturas de tela").glob("*.png")
        g.require(picture.is_file() and not picture.is_symlink(), "Arquivo de captura inválido.")
        saved = sp.check_output(["ffmpeg", "-v", "error", "-threads", "1", "-i", str(picture),
                                 "-threads", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], timeout=5)
        g.require(len(saved) == len(desktop), "Captura sem a resolução da saída.")
        (g.PROOF/"ux-captured.png").write_bytes(picture.read_bytes())
        changed = sum(abs(saved[i]-desktop[i]) > 8 for i in range(0, len(saved), 51))
        print("Amostras alteradas",changed)
        g.require(changed < len(saved) / 51 * .02, f"Painel alterado na captura ({changed} amostras).")
        g.require(not state()["leakedTip"], "Uma dica reapareceu durante a captura.")
        del saved, desktop
        print("[ok] Controles rápidos visíveis no PNG, sem diálogo de captura.")
        event("dismiss")
        event("timer")
        event("region")
        g.until("quadro sobre o temporizador",shell,lambda:state().get("frozen"))
        s = state()
        g.require(s["backdrop"] == "controls" and s["hintY"] > s["inset"], "Legenda sobre a barra.")
        g.shot("ux-region",output)
        event("cancel-region")
        g.require(state()["page"]=="controls" and state()["detail"]=="timer", "Perdeu o detalhe do painel.")
        event("dismiss")
        event("dashboard")
        event("capture")
        event("escape")
        g.require(state()["page"]=="dashboard", "Esc descartou o Dashboard.")
        event("dismiss")
        event("settings")
        event("region")
        g.require(state()["settings"], "Ajustes ocultos na seleção.")
        event("escape")
        g.require(state()["settings"] and not state()["page"], "Não devolveu os Ajustes.")
        event("dismiss")
        event("search")
        event("set-query")
        before = state()
        g.require(before["query"] and before["selected"] >= 0, "Busca sem seleção.")
        event("region")
        event("escape")
        after = state()
        g.require(after["page"] == "search" and after["query"] and after["selected"] == before["selected"],
                  "Captura perdeu o filtro ou a seleção do lançador.")
        event("dismiss")
        event("clipboard")
        event("filter")
        event("capture")
        event("enter")
        g.until("captura do filtro",shell,lambda: not state().get("taking",True))
        s = state()
        g.require(s["page"] == "clipboard" and s["filter"] and s["filterFocus"]
                  and len(list(picture.parent.glob("*.png"))) == 2, "Busca ou foco perdidos no histórico.")
        event("dismiss")
        event("delayed")
        event("controls")
        event("capture")
        event("enter")
        g.require(state()["taking"] and state()["page"] == "controls", "Temporizador inativo.")
        event("dismiss")
        g.require(not state()["taking"], "Temporizador sobreviveu ao fechamento do painel.")
        event("immediate")
        event("settings")
        time.sleep(.38)
        reference = g.frame(output)
        existing = set(picture.parent.glob("*.png"))
        event("region")
        g.until("seleção sobre os Ajustes",shell,lambda:state().get("frozen"))
        event("drag-region")
        g.until("captura regional dos Ajustes",shell,lambda: not state().get("taking",True))
        g.require(state()["settings"] and not state()["page"], "Perdeu Ajustes ao arrastar região.")
        region, = set(picture.parent.glob("*.png")) - existing
        with region.open("rb") as stream:
            g.require(struct.unpack(">II",stream.read(24)[16:]) == (760, 480), "Dimensões da região.")
        saved = sp.check_output(["ffmpeg","-v","error","-threads","1","-i",str(region),
                                 "-threads","1","-f","rawvideo","-pix_fmt","rgb24","-"], timeout=5)
        changed = sum(abs(saved[(y*760+x)*3]-reference[((300+y)*1920+580+x)*3]) > 8
                      for y in range(0,480,4) for x in range(0,760,4))
        g.require(changed < 760*480/16*.02, f"A região não contém os Ajustes ({changed} amostras).")
        del saved, reference
        print("[ok] Fechar cancelou o temporizador. Recorte dos Ajustes conferido em 760×480.")
        event("dismiss")
        event("review")
        event("notepad")
        event("note")
        event("capture")
        event("enter")
        g.until("editor de anotação",shell,lambda:state().get("annotationReady"))
        event("left/capture-tool-text")
        event("left/capture-canvas")
        event("typing")
        event("paste")
        g.require(state()["edited"], "O texto não aceitou edição e colagem no meio da frase.")
        event("enter")
        g.require(state()["annotated"] and not state()["writing"], "Enter não confirmou a anotação.")
        event("left/capture-canvas")
        event("escape")
        g.require(state()["annotated"] and not state()["writing"], "Esc deveria cancelar só o texto.")
        event("escape")
        s = state()
        g.require(s["page"]=="notepad" and s["note"] and s["caret"]==3, "Anotação alterou o rascunho.")
        g.require(len(list(picture.parent.glob("*.png"))) == 3, "Cancelar gerou outra captura.")
        event("dismiss")
        event("enable")
        frozen_selection(g, stack, shell, output, state, event, picture.parent)
        existing = set(picture.parent.glob("*.png"))
        event("delayed")
        event("review")
        event("region")
        g.require(state()["taking"] and not state()["frozen"], "Congelou antes do temporizador.")
        g.until("quadro após o temporizador",shell,lambda:state().get("frozen"))
        event("drag-region")
        g.until("anotar região",shell,lambda:state().get("annotationReady"))
        event("escape")
        g.require(not state()["taking"] and set(picture.parent.glob("*.png"))==existing,
                  "Cancelar a revisão publicou a captura.")
        event("immediate")
        print("[ok] Temporizador antes da seleção, recorte enviado ao editor e descarte sem salvar.")
        print("[ok] Esc e clique direito, detalhe, Ajustes, histórico filtrado e cursor do rascunho.")

        for theme in ("tuning","tuning-breeze"):
            event(theme)
            g.until("atrasos desativados",shell,lambda:state().get("delay") is False)
            event("toggle-hide")
            g.require(state()["delay"] is True, "Ocultar automaticamente não ativou os atrasos.")
            event("toggle-hide")
            event("tune-filter")
            g.require(state()["tuningQuery"] and not state()["tuningFocus"], "Tab na busca de ajustes.")
            event("escape")
            g.require(state()["tuning"] and not state()["tuningQuery"], "Esc não limpou o filtro.")
            event("dismiss")
        print("[ok] Edição e colagem de texto, busca do lançador, atrasos e Esc no Material e Breeze.")
        event("rail-on")
        preset_tray(g,shell,output,event,state)
        event("rail-off")
        frame_layout(g, stack, shell, output, state, event, select, calls)
        for skin in ("yaru","fluent","apple","breeze","material"):
            for tone in ("dark","light"):
                event(f"studio-{skin}-{tone}")
                event("open-workbench")
                event("inspect-workbench")
                if tone == "light" or skin == "yaru":
                    g.shot(f"ux-editor-{skin}-{tone}",output)
                if skin == "yaru" and tone == "light":
                    for page in ("colors","bar","menu","lock","alerts","profiles","languages","session","shellUpdates","tuning"):
                        event("workpage-"+page)
                if skin != "material":
                    event("back-workbench")
                event("dismiss")
        event("studio-breeze-auto")
        event("dismiss")
        print("[ok] Editor nos cinco temas, claro e escuro, navegação e retorno.")
        event("power")
        event("region")
        g.require(state()["backdrop"] == "power-menu", "Energia sumiu ao capturar.")
        event("escape")
        g.require(state()["page"] == "power-menu", "Perdeu a página de energia.")
        event("left/power-logout")
        event("region")
        g.require(state()["backdrop"] == "logout", "Sair sumiu ao capturar.")
        event("cancel-region")
        g.require(state()["page"] == "logout", "Faltou a confirmação de saída.")
        g.shot("ux-logout", output)
        event("left/logout-cancel")
        g.require(child.poll() is None and state()["page"] == "", "Cancelar encerrou a sessão.")
        g.check_log()
        event("power")
        event("left/power-logout")
        g.require(state()["page"] == "logout" and g.peer("wayland-1",child), "Peer inesperado.")
        g.ipc(g.LAB,"ux","event","left/logout-confirm")
        g.require(child.wait(timeout=5) == 0, "O compositor privado não saiu normalmente.")
        print("[ok] Cancelar preservou o convidado. Sair encerrou apenas o Hyprland privado.")
    except Exception:
        print("Eventos sintéticos", calls()[-24:])
        if shell.poll() is None:
            print("UI de teste", state())
        g.check_log()
        raise
