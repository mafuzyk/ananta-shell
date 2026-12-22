"""Only runs inside the disposable Bubblewrap namespace, never on a host display."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import socket
import struct
import subprocess as sp
import sys
import time


ROOT = Path("/tmp/mafu-g")  # Keep both Hyprland socket names within sockaddr_un.
BASE = Path("/opt/ananta")
LAB = BASE / "laboratorio"
PROOF = Path("/proof")
FHD = (1920, 1080)
UPDATE_GATES = ("MAFU_NESTED", "ANANTA_GUEST", "WAYLAND_SOCKET")
XDG_STUBS = ("xdg-mime", "xdg-settings")
SAFE_ACTIONS = frozenset(("menu", "search", "terminal", "files", "browser"))
SAFE_APP = re.compile(r"^[A-Za-z0-9._:@+-]{1,160}(?:\.desktop)?$")
WINDOWS81_LOOK = "system:windows81"
CONF = """
hl.monitor({output="WAYLAND-1",mode="1920x1080@60",position="0x0",scale=1})
hl.monitor({output="WAYLAND-2",mode="1920x1080@60",position="1920x0",scale=1.25})
hl.config({
    xwayland={enabled=false}, animations={enabled=false},
    misc={disable_hyprland_logo=true,disable_splash_rendering=true,disable_watchdog_warning=true},
    cursor={no_hardware_cursors=true}
})
hl.window_rule({name="to-second",match={initial_title="^Cerejeira$"},workspace="2"})
hl.window_rule({name="to-first",match={initial_title="^Entardecer$"},workspace="1"})
"""
EXTERNAL = 'hl.bind("CTRL + F12",hl.dsp.global("fixture:control"),{description="Fixture control"})\n'
BUS = """
<busconfig>
    <type>session</type><listen>unix:tmpdir=/tmp/mafu-g</listen><auth>EXTERNAL</auth>
    <policy context="default"><allow send_destination="*"/><allow own="*"/><allow receive_sender="*"/></policy>
</busconfig>
"""


def probe_scenarios():
    """Describe the guest-only probe cases without reading a host or session."""
    return {
        "windows81": {
            "lookId": WINDOWS81_LOOK, "barTheme": "fluent",
            "settingsTheme": "fluent", "verify": "metro",
        },
        "shortcuts": {"safeKinds": ("action", "app"), "lifecycle": ("add", "edit", "remove")},
        "default_apps": {"stubTools": XDG_STUBS, "state": "shell.json"},
        "updates": {"gates": UPDATE_GATES},
    }


def update_gate(env):
    """Return the first marker present in env, even when its value is empty."""
    return next((marker for marker in UPDATE_GATES if marker in env), None)


def safe_custom_shortcut(kind, target):
    """Build a non-shell custom shortcut fixture accepted by the editor."""
    if kind not in ("action", "app") or not isinstance(target, str) or not SAFE_APP.fullmatch(target):
        raise ValueError("atalho de convidado inválido")
    if kind == "action" and target not in SAFE_ACTIONS:
        raise ValueError("ação de convidado não permitida")
    if ".." in target:
        raise ValueError("atalho de convidado inválido")
    return {
        "id": "custom_guest", "label": "Guest shortcut", "key": "ctrl-alt-F8",
        "kind": kind, "target": target,
    }


def custom_shortcut_lifecycle(initial=()):
    """Model add/edit/remove; persisted holds the final saved value after edit."""
    added = [dict(item) for item in initial]
    if not added:
        added = [safe_custom_shortcut("action", "menu")]
    edited = [dict(added[0], label="Guest shortcut edited")]
    return {"added": added, "edited": edited, "removed": [], "persisted": edited}


def default_app_fixture(category, desktop):
    """Return one safe default-app selection for the disposable guest."""
    if category not in {"browser", "files", "editor", "images", "media"}:
        raise ValueError("categoria de aplicativo inválida")
    if not isinstance(desktop, str) or not SAFE_APP.fullmatch(desktop) or not desktop.endswith(".desktop"):
        raise ValueError("desktop de aplicativo inválido")
    return {category: desktop}


def default_app_persisted(shell, expected):
    """Accept either desktop-ID spelling in shell.json for the expected fixture."""
    return (shell.get("defaultApps", {}).get("browser") in
            ("guest-browser", "guest-browser.desktop") and
            expected == {"browser": "guest-browser.desktop"})


def default_apps_use_stubs(tools):
    """Accept only the two private XDG helper names, never host paths."""
    return tuple(tools) == XDG_STUBS


def _write_guest_xdg_stubs():
    """Create private XDG tools and a Python shim inside the disposable guest."""
    stub_dir = ROOT / "bin"
    stub_dir.mkdir()
    state = ROOT / "state" / "xdg-defaults.json"
    state.write_text("{}")
    mime = """#!/usr/bin/python3
import json, sys
from pathlib import Path
state=Path(%r)
mapping={"x-scheme-handler/http":"browser","x-scheme-handler/https":"browser","text/html":"browser","inode/directory":"files","text/plain":"editor","image/png":"images","audio/mpeg":"media"}
data=json.loads(state.read_text()) if state.exists() else {}
if sys.argv[1:3] == ["query", "default"] and len(sys.argv) == 4:
    print(data.get(mapping.get(sys.argv[3], ""), ""))
elif sys.argv[1:2] == ["default"] and len(sys.argv) == 4:
    data[mapping.get(sys.argv[3], "")] = sys.argv[2]
    state.write_text(json.dumps(data))
else:
    raise SystemExit(2)
""" % str(state)
    settings = """#!/usr/bin/python3
import json, sys
from pathlib import Path
state=Path(%r)
data=json.loads(state.read_text()) if state.exists() else {}
if sys.argv[1:3] == ["get", "default-web-browser"]:
    print(data.get("browser", ""))
elif sys.argv[1:3] == ["set", "default-web-browser"] and len(sys.argv) == 4:
    data["browser"] = sys.argv[3]
    state.write_text(json.dumps(data))
else:
    raise SystemExit(2)
""" % str(state)
    for name, script in (("xdg-mime", mime), ("xdg-settings", settings)):
        path = stub_dir / name
        path.write_text(script)
        path.chmod(0o700)
    python = stub_dir / "guest-python"
    python.write_text("\n".join((
        "#!/usr/bin/python3",
        "import json, os, subprocess, sys",
        "from pathlib import Path",
        "stub=Path(os.environ[\"ANANTA_XDG_STUB_DIR\"])",
        "def call(name, *args):",
        "    result=subprocess.run([str(stub/name), *args], text=True, capture_output=True, check=False)",
        "    if result.returncode: raise SystemExit(result.returncode)",
        "    return result.stdout.strip()",
        "if len(sys.argv) >= 4 and sys.argv[2].endswith(\"default_apps.py\"):",
        "    request=json.loads(sys.argv[3])",
        "    if request.get(\"op\") == \"read\":",
        "        xdg={}",
        "        browser=call(\"xdg-settings\", \"get\", \"default-web-browser\")",
        "        for category, mime in ((\"browser\", \"text/html\"), (\"files\", \"inode/directory\"), (\"editor\", \"text/plain\")):",
        "            value=browser if category == \"browser\" else call(\"xdg-mime\", \"query\", \"default\", mime)",
        "            if value: xdg[category]=value",
        "        print(json.dumps({\"ok\": True, \"available\": True, \"xdg\": xdg}))",
        "    elif request.get(\"op\") == \"set\":",
        "        category=request.get(\"category\"); desktop=request.get(\"desktop\")",
        "        if category == \"browser\": call(\"xdg-settings\", \"set\", \"default-web-browser\", desktop)",
        "        mime={\"browser\":(\"x-scheme-handler/http\", \"x-scheme-handler/https\", \"text/html\"), \"files\":(\"inode/directory\",), \"editor\":(\"text/plain\",), \"images\":(\"image/png\",), \"media\":(\"audio/mpeg\",)}.get(category, ())",
        "        for item in mime: call(\"xdg-mime\", \"default\", desktop, item)",
        "        print(json.dumps({\"ok\": True, \"available\": True, \"xdg\": {category: desktop}}))",
        "    else:",
        "        print(json.dumps({\"ok\": False, \"error\": \"invalid\"}))",
        "else:",
        "    os.execv(\"/usr/bin/python3\", [\"/usr/bin/python3\", *sys.argv[1:]])",
        "",
    )))
    python.chmod(0o700)
    return stub_dir, python


def require(ok, why):
    if not ok:
        raise RuntimeError(why)


def environment(node):
    # The caller has cleared the complete environment and mapped only the test
    # copy. Do not even create directories when started from a source checkout.
    require(Path(__file__).resolve() == BASE/"guest.py" and Path.cwd() == Path("/tmp")
            and not Path("/home").exists() and not Path("/run/user").exists()
            and not Path("/dev/input").exists() and list(Path("/dev/dri").iterdir()) == [Path(node)]
            and not any(os.environ.get(k) for k in ("WAYLAND_DISPLAY","DISPLAY","WAYLAND_SOCKET",
                        "XDG_RUNTIME_DIR","DBUS_SESSION_BUS_ADDRESS","HYPRLAND_INSTANCE_SIGNATURE")),
            "Ambiente externo ao monitor virtual.")
    require(node == "/dev/dri/renderD128" and os.getuid() != 0 and
            Path(node).is_char_device() and Path(node).stat().st_rdev == os.makedev(226,128) and
            not any(os.isatty(fd) for fd in (0,1,2)) and
            all(not Path(p).exists() for p in ("/dev/tty","/dev/pts","/dev/console","/dev/input",
                "/run/user","/run/dbus","/home","/tmp/.X11-unix","/run/udev")) and
            not any(Path("/dev/dri").glob("card*")) and
            len([x for x in Path("/proc").iterdir() if x.name.isnumeric()]) <= 3,
            "Isolamento de dispositivos, processos ou runtime não confirmado.")
    print("[ok] Namespaces privados: nenhum card, TTY, input, runtime, sessão ou pasta pessoal. Render 226:128.")
    os.umask(0o077)
    # Bound Qt, Mesa and KWin worker pools too, independently of CPUQuota.
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    ROOT.mkdir()
    os.chdir(ROOT)
    home = ROOT/"home"
    uid, gid = os.getuid(), os.getgid()
    Path("/etc/passwd").write_text(f"sample:x:{uid}:{gid}::{home}:/bin/sh\n")
    Path("/etc/group").write_text(f"sample:x:{gid}:\n")
    Path("/etc/machine-id").write_text(os.urandom(16).hex()+"\n")
    Path("/etc/fonts/fonts.conf").write_text(
        "<fontconfig><dir>/usr/share/fonts/truetype/noto</dir><cachedir>/tmp/fonts</cachedir></fontconfig>")
    Path("/etc/dbus.conf").write_text(BUS)
    for folder in ("home","state","data","cache","config"):
        (ROOT/folder).mkdir()
    applications = ROOT/"data"/"applications"
    applications.mkdir()
    (applications/"guest-browser.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=Guest Browser\nExec=true\nCategories=Network;WebBrowser;\n"
    )
    xdg_stub_dir, guest_python = _write_guest_xdg_stubs()
    os.environ.update(USER="sample", LOGNAME="sample", HOME=str(home), XDG_RUNTIME_DIR=str(ROOT),
        XDG_DATA_HOME=str(ROOT/"data"), XDG_CONFIG_HOME=str(ROOT/"config"), XDG_CACHE_HOME=str(ROOT/"cache"),
        XDG_STATE_HOME=str(ROOT/"state"), XDG_SESSION_TYPE="wayland", LANG="C.UTF-8", LC_ALL="C.UTF-8",
        QT_QPA_PLATFORM="wayland", QT_QUICK_CONTROLS_STYLE="Basic", GSETTINGS_BACKEND="memory",
        NO_AT_BRIDGE="1", QML_DISABLE_DISK_CACHE="1", LP_NUM_THREADS="1", DBUS_SYSTEM_BUS_ADDRESS="unix:path=/run/no-system",
        KWIN_RENDER_NODES=node, KWIN_DRM_NO_DIRECT_SCANOUT="1", XKB_CONFIG_ROOT="/usr/share/X11/xkb",
        ANANTA_XDG_STUB_DIR=str(xdg_stub_dir), ANANTA_PYTHON=str(guest_python),
        PATH=str(xdg_stub_dir)+":/usr/bin:/bin")
    os.environ["DBUS_SESSION_BUS_ADDRESS"] = sp.check_output(
        ["dbus-daemon","--fork","--config-file=/etc/dbus.conf","--print-address=1"],text=True,timeout=4).strip()


def launch(stack, name, command, *, env=None):
    log = stack.enter_context(Path(name+".log").open("wb"))
    proc = sp.Popen(command, stdin=sp.DEVNULL, stdout=log, stderr=log, env=env)
    def stop():
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except sp.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2)
    stack.callback(stop)
    return proc


def until(label, proc, condition, seconds=7):
    stop = time.monotonic()+seconds
    while time.monotonic()<stop and proc.poll() is None:
        if condition():
            return
        time.sleep(.075)
    raise RuntimeError(f"Não confirmado no ensaio privado: {label}")


def peer(display, proc):
    path = ROOT/display
    if not path.is_socket():
        return False
    with socket.socket(socket.AF_UNIX) as stream:
        stream.settimeout(.5)
        stream.connect(str(path))
        pid, uid, _ = struct.unpack("3i",stream.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
        require(uid==os.getuid() and pid==proc.pid, "Servidor Wayland alheio.")
    return True


def pointer(stack, child):
    """Use a virtual pointer only on this guest's verified Hyprland socket."""
    display = ROOT/"wayland-1"
    require(Path(__file__).resolve() == BASE/"guest.py" and Path.cwd() == ROOT and
            not any(Path(p).exists() for p in ("/home","/run/user","/dev/input")) and
            os.environ.get("ANANTA_GUEST") == "1" and os.environ.get("MAFU_NESTED") == "1" and
            os.environ.get("WAYLAND_DISPLAY") == display.name and peer(display.name, child),
            "Ponteiro fora do convidado.")
    stream = stack.enter_context(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
    stream.settimeout(2)
    stream.connect(str(display))
    owner, uid, _ = struct.unpack("3i", stream.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    require(owner == child.pid and uid == os.getuid(), "Compositor privado divergente.")

    def send(obj, opcode, *fields):
        data = b"".join(x if isinstance(x, bytes) else struct.pack("=I",x) for x in fields)
        stream.sendall(struct.pack("=II",obj,(len(data)+8) << 16 | opcode)+data)

    def read(n):
        data = stream.recv(n, socket.MSG_WAITALL)
        while data and len(data)<n:
            part=stream.recv(n-len(data))
            if not part: break
            data+=part
        require(len(data)==n,"O ponteiro de teste desconectou.")
        return data

    name = b"zwlr_virtual_pointer_manager_v1\0"
    send(1,1,2)  # get_registry
    send(1,0,3)  # sync
    manager = None
    while True:
        obj, header = struct.unpack("=II", read(8))
        payload = read((header>>16)-8)
        if obj==3: break
        if obj==2 and (header & 0xffff)==0 and payload[8:8+len(name)]==name:
            manager = struct.unpack_from("=I", payload)[0]
    require(manager is not None,"Falta o ponteiro virtual no Hyprland privado.")
    send(2,0,manager,len(name),name.ljust((len(name)+3)&~3,b"\0"),1,4)
    send(4,0,0,5)  # create_virtual_pointer, default seat
    time.sleep(.2)
    def stamp():
        return int(time.monotonic()*1000)&0xffffffff

    def click(x,y,button):
        send(5,1,stamp(),round(x)-1,round(y),1920,1080)
        send(5,4)
        time.sleep(.08)
        send(5,1,stamp(),round(x),round(y),1920,1080)
        send(5,4)
        time.sleep(.10)
        for pressed in (1,0):
            send(5,2,stamp(),button,pressed)
            send(5,4)
            time.sleep(.06)

    return click


def observe(command):
    require(command in {"monitors", "layers", "clients", "devices", "binds", "activewindow", "descriptions"}, "Consulta inesperada.")
    return json.loads(sp.check_output(["hyprctl","-j",command],timeout=3))


def compositor(stack, delta=False):
    parent = launch(stack,"kwin",["kwin_wayland","--virtual","--output-count","1","--width","1920",
                 "--height","1080","--no-lockscreen","--no-global-shortcuts","--socket","wayland-0"])
    until("KWin virtual",parent,lambda:peer("wayland-0",parent))
    os.environ.update(WAYLAND_DISPLAY="wayland-0", HYPRLAND_NO_SD_NOTIFY="1", HYPRLAND_NO_RT="1",
                      HYPRLAND_NO_SD_VARS="1", HYPRLAND_NO_PRELOAD="1", XDG_CURRENT_DESKTOP="Hyprland")
    path = ROOT/"config/hyprland.lua"
    path.write_text(CONF + (EXTERNAL if delta else ""))
    child = launch(stack,"hypr",["Hyprland","--config",str(path)])
    until("Hyprland aninhado",child,lambda:peer("wayland-1",child))
    [instance] = (ROOT/"hypr").iterdir()
    until("IPC do Hyprland",child,lambda:all((instance/name).is_socket() for name in (".socket.sock",".socket2.sock")))
    os.environ.update(HYPRLAND_INSTANCE_SIGNATURE=instance.name, WAYLAND_DISPLAY="wayland-1",
        ANANTA_SESSION_ROLE="lab", ANANTA_SESSION_BACKEND="hyprland", MAFU_NESTED="1", ANANTA_GUEST="1",
        ANANTA_COMPOSITOR_EXE="/usr/bin/Hyprland", ANANTA_DESKTOP="1",
        ANANTA_HARDWARE="1", ANANTA_GRIM="/unavailable", JAY_WINDOW_PREVIEWS="1",
        ANANTA_CLIPBOARD_HELPER="/unavailable", QSG_RHI_BACKEND="opengl", QSG_RENDER_LOOP="basic")
    identity = json.loads(sp.check_output(["python3","-ISB",str(LAB/"session_identity.py")],timeout=3))
    require(identity["identityValid"] and identity["backend"]=="hyprland" and identity["role"]=="lab",
            "Falha ao verificar o peer da sessão de teste.")
    until("monitor lógico",child,lambda:len(observe("monitors"))==1)
    [output] = observe("monitors")
    require(output["name"]=="WAYLAND-1" and (output["width"],output["height"])==FHD and output["scale"]==1 and not output["disabled"],
            "Monitor diferente de 1920×1080 a 1×.")
    require(not sp.check_output(["hyprctl","configerrors"],timeout=3).strip(), "Erros no perfil Lua temporário.")
    print("[ok] Hyprland stock aninhado, 1920×1080. Display e dois canais IPC validados.")
    return instance, output["name"], child


def ipc(path, target, *args):
    result = sp.run(["qs","-p",str(path),"ipc","call",target,*args],
                    stderr=sp.DEVNULL, stdout=sp.PIPE, text=True, timeout=3)
    return result.stdout.strip() if result.returncode==0 else ""


def frame(output):
    raw = sp.check_output(["grim","-o",output,"-t","ppm","-"],timeout=5)
    size = FHD[0]*FHD[1]*3
    require(raw[:-size].split()==[b"P6",b"1920",b"1080",b"255"],"Quadro fora da resolução esperada.")
    return memoryview(raw)[-size:]


def pair_painted(pixels):
    # Sample the red gradient above and below the overlay on both halves
    # of each tiled landscape. A flat strip indicates a stale resize buffer.
    for x in (200,650,1270,1690):
        red=[pixels[3*(y*FHD[0]+x)] for y in (160,340,770,890)]
        if max(red)-min(red)<12:
            return False
    return True


def check_bar(output, scale):
    # The layer and even Qt's hit targets can have the right geometry while
    # the previous buffer is still being displayed. Sample the private fixture.
    marks = json.loads(ipc(LAB,"lab","marks",output))
    pixels = frame(output)

    def ink(x, y):
        require(10<=x<1910 and 10<=y<1070,"Botão da barra fora do quadro.")
        count = 0
        for yy in range(y-10,y+11):
            for xx in range(x-10,x+11):
                i = 3*(yy*FHD[0]+xx)
                count += min(pixels[i:i+3])>115
        return count

    counts = [ink(*p) if p else 0 for p in marks["points"]]
    require(len(counts)==3 and min(counts)>40,"Barra fora dos alvos de clique: "+str(counts))
    require(marks["scale"]==scale,"Escala desatualizada no adaptador.")
    print("[ok] Barra, ícone e espaços:",output,scale,counts)


def shot(name, output=None, *, pair=False):
    time.sleep(.36)
    if pair:
        require(pair_painted(frame(output)), "Quadro incompleto nas janelas de teste lado a lado.")
        print("[ok] Duas janelas desenhadas por inteiro na amostra de",name)
    path = PROOF/(name+".png")
    args = ["-o",output] if output else []
    sp.run(["grim","-l","1",*args,str(path)],check=True,timeout=5)
    with path.open("rb") as file:
        header = file.read(24)
    require(header.startswith(b"\x89PNG\r\n\x1a\n") and struct.unpack(">II",header[16:24])==FHD
            and path.stat().st_size>32_768, "Quadro ausente ou incompleto.")


def ui_pid(proc):
    # The synthetic app also uses QS. Count only children of this supervisor,
    # not the app or the short-lived IPC clients of the test harness.
    path=Path(f"/proc/{proc.pid}/task/{proc.pid}/children")
    children=[]
    for pid in path.read_text().split():
        try:
            if (Path("/proc")/pid/"exe").samefile("/usr/bin/qs"):
                children.append(int(pid))
        except FileNotFoundError:
            pass
    require(len(children)<=1,"Mais de uma shell ativa.")
    return children[0] if children else None


def check_fields(wait, step):
    """Use the stock peer's supported subset. Log schema IDs only, never IPC values."""
    spec=json.loads((LAB/"adapters/hyprland/settings.json").read_bytes())
    expected={f["id"] for g in spec["groups"] for f in g["fields"]}
    state=json.loads(ipc(LAB,"lab","state"))
    missing=set(state["hiddenFields"])
    require(missing<=expected and len(expected)-len(missing)==state["fields"],
            "O catálogo divergiu da leitura do compositor.")
    print(f"[campos] {state['fields']}/{len(expected)} | ocultos: "+", ".join(sorted(missing)),flush=True)
    required={"general_layout","keyboard_layout","animations_enabled","master_new_status",
              "dwindle_force_split","scrolling_direction","groupbar_middle_click_close",
              "input_accel_profile","input_scroll_method","touchpad_tap_button_map",
              "decoration_blur_variant","decoration_blur_aurora_intensity","decoration_blur_aurora_speed"}
    require(required<=expected-missing and state["fields"]>=109,"Faltam ajustes do compositor stock.")
    step("native-group-effects")
    wait(group="effects",dirty=0)
    before=json.loads(ipc(LAB,"lab","state"))
    require(before["variant"]!="aurora","Variante de teste já aplicada.")
    step("draft-aurora")
    wait(dirty=1,variant="aurora",blurFields=["decoration_blur_aurora_intensity","decoration_blur_aurora_speed"])
    step("undo-aurora")
    wait(dirty=0,variant=before["variant"],blurFields=before["blurFields"])
    step("native-group-windows")
    wait(group="windows",dirty=0)
    print("[ok] Desfoque Aurora, campos contextuais e desfazer sem aplicar o rascunho.")


def restore_guest_theme(wait, step):
    step("guest-safe-theme")
    wait(lookId="lilas", barTheme="material", settingsTheme="material", metro=False)


def new_guest_scenarios(shell_proc, wait, step):
    """Run the new guest-only scenarios against disposable state and helpers."""
    scenarios = probe_scenarios()
    require(update_gate(os.environ) == "MAFU_NESTED" and os.environ.get("ANANTA_GUEST") == "1",
            "Gate de atualização ausente no convidado.")
    shortcut = safe_custom_shortcut(scenarios["shortcuts"]["safeKinds"][0], "menu")
    shortcut_states = custom_shortcut_lifecycle([shortcut])
    default_app = default_app_fixture("browser", "guest-browser.desktop")
    require(default_apps_use_stubs(scenarios["default_apps"]["stubTools"]),
            "Ferramentas XDG não são stubs privados.")
    step(scenarios["windows81"]["verify"])
    wait(metro=True, updateBlocked=True)
    restore_guest_theme(wait, step)
    step("gear")
    wait(expanded=True, overlay=True)
    step("hyprland-tab")
    wait(native=True, failed=False)
    step("custom-shortcut-group")
    wait(native=True, group="shortcuts")
    step("custom-shortcut-add")
    wait(customShortcut=True, customShortcutState="added")
    step("native-save")
    wait(native=True, last="save", customShortcut=True, failed=False)
    bound = next((row for row in observe("binds")
                  if row.get("description") == "Ananta · custom_guest" and
                  row.get("dispatcher") == "HL.Dispatcher(global)" and row.get("key") == "F8"), None)
    require(bound is not None, "Atalho personalizado não gerou bind no compositor privado.")
    step("custom-shortcut-edit")
    wait(customShortcut=True, customShortcutState="edited")
    step("native-save")
    wait(native=True, last="save", customShortcut=True, failed=False)
    saved = json.loads((ROOT/"state/ananta/hyprland.json").read_text())
    require(saved["customShortcuts"] == shortcut_states["edited"],
            "Atalho personalizado não persistiu no estado descartável.")
    step("custom-shortcut-remove")
    wait(customShortcut=False, customShortcutState="removed")
    step("native-save")
    wait(native=True, last="save", customShortcut=False, failed=False)
    removed = json.loads((ROOT/"state/ananta/hyprland.json").read_text())
    require("customShortcuts" not in removed, "Remoção do atalho não persistiu.")
    step("default-apps")
    wait(native=True, group="apps")
    step("default-apps-select")
    step("default-apps-picker-select")
    wait(defaultAppSelected=True, defaultAppState="selected")
    shell_file = ROOT/"state/ananta/editor/shell.json"

    def persisted_default_app():
        try:
            return default_app_persisted(json.loads(shell_file.read_text()), default_app)
        except (OSError, ValueError):
            return False

    until("app padrão persistido em shell.json", shell_proc, persisted_default_app)
    profile_state = json.loads(shell_file.read_text())
    require(default_app_persisted(profile_state, default_app),
            "Aplicativo padrão não persistiu no shell.json descartável.")
    xdg_file = ROOT/"state/xdg-defaults.json"
    until("XDG stub privado", shell_proc, lambda: json.loads(xdg_file.read_text()).get("browser") ==
          "guest-browser.desktop")
    step("close")
    wait(expanded=False)
    print("[ok] Metro/Fluent, atalho personalizado e app padrão passaram no convidado isolado.")


def differential(stack, output, hypr, shell, owner, wait, step):
    """Synthetic QTest gestures, real Ananta routes and compositor readback; no physical key claim."""
    native = ROOT/"state/ananta/hyprland.json"
    lua = ROOT/"config/hyprland.lua"
    require(lua.read_text()==CONF+EXTERNAL and output=="WAYLAND-1", "Perfil divergente.")
    wait(native=True,failed=False,optOut=True,blocked=False,dirty=0,cleared=True)
    [sentinel] = observe("binds")
    require(sentinel["description"]=="Fixture control" and sentinel["modmask"]==4
            and sentinel["key"]=="F12" and not native.exists(), "Estado inicial de atalhos inesperado.")
    print("[ok] Sem opt-in: zero binds Ananta, um Ctrl+F12 externo e nenhum perfil nativo gravado.")
    client_dir=BASE/"client"
    # Only the disposable image client paints in software. The shell and
    # nested compositors retain their real render path and Wayland events.
    client=launch(stack,"client",["qs","-n","-p",str(client_dir)],
                  env=dict(os.environ,QT_QUICK_BACKEND="software"))
    wait(windows=1,first=True,active=True,matched=True,stable=True)
    def addresses():
        rows=observe("clients")
        result={w["address"] for w in rows if w["pid"]==client.pid}
        require(len(result)==len(rows) and client.poll() is None,"Cliente inesperado no laboratório.")
        return result
    def focused(expected):
        w=observe("activewindow")
        return w.get("address")==expected and w.get("pid")==client.pid
    def current():
        [monitor]=observe("monitors")
        require(monitor["name"]==output,"Monitor inesperado.")
        return monitor["activeWorkspace"]["name"]
    def same_ui():
        require(hypr.poll() is None and peer("wayland-1",hypr) and ui_pid(shell)==owner,
                "Compositor ou UI mudou durante a prova.")
    def dispatch(name):
        same_ui()
        require(name in ("shell_next","shell_previous"), "Gatilho fora do protocolo.")
        sp.run(["hyprctl","dispatch",'hl.dsp.global("ananta:'+name+'")'],check=True,stdout=sp.DEVNULL,timeout=3)
    [a]=addresses()
    until("foco inicial",client,lambda:focused(a))
    ipc(client_dir,"client","twin","true")
    wait(windows=2,paired=True,stable=True)
    pair=addresses()
    [b]=pair-{a}
    until("foco na homônima",client,lambda:focused(b))
    print("[ok] Duas janelas homônimas, PID único e endereços distintos; foco confirmado na segunda.")
    # Keep each verdict independent. Workspaces are not prerequisites for
    # opting in, and closing the only window on a workspace need not leave it.
    errors=[]
    def sample(stage):
        same_ui()
        stats=json.loads(ipc(LAB,"lab","actions"))
        rows=observe("clients")
        complete=sum(bool(w.get("address")) and w.get("mapped") is True and
                     w.get("hidden") is False and w.get("pid")==client.pid for w in rows)
        print(f"[diag] {stage}: IPC completo {complete}/{len(rows)}, área {current()}, "
              f"Snapshot.js {json.dumps(stats,sort_keys=True)}",flush=True)
        return stats

    def failed(stage,exc):
        errors.append(stage)
        print("[falha]",stage,str(exc)[:192],flush=True)
        sample(stage)
        data=json.loads(ipc(LAB,"lab","state"))
        if data["choosing"] and data["keysReady"]:
            step("esc")
        if data["recording"]:
            step("esc")
        if data["expanded"]:
            step("close")
        wait(cleared=True,free=True,verified=True,expanded=False,recording=False)

    sample("duas janelas")
    saved=None
    try:
        step("gear")
        wait(expanded=True,overlay=True,page="colors")
        step("hyprland-tab")
        wait(native=True,page="hyprland",failed=False,optOut=True)
        check_fields(wait,step)
        step("native-group-shortcuts")
        wait(group="shortcuts")
        def record(key,gesture):
            step("bind-"+key)
            wait(recording=True,blocked=True)
            step(gesture)
            wait(recording=False,blocked=False)
        record("shell_next","conflict")
        wait(dirty=1,draftConflict=True)
        step("native-save")
        wait(last="save",native=True,failed=True,conflict=True,dirty=1,optOut=True)
        require(observe("binds")==[sentinel] and not native.exists(),"Conflito alterou o compositor ou o perfil.")
        print("[ok] Ctrl+F12 ocupado: aplicar recusado, atalho externo e disco intactos.")
        record("shell_next","next")
        record("shell_previous","previous")
        wait(chords=True,dirty=2,failed=False)
        step("native-save")
        wait(last="save",native=True,failed=False,dirty=0,optIn=True,backup=True,blocked=False)
        rows=observe("binds")
        require(len(rows)==3 and sentinel in rows,"Conjunto de atalhos adulterado.")
        for field,mask in (("shell_next",8),("shell_previous",9)):
            require(any(row["description"]=="Ananta · "+field and row["key"]=="Tab"
                        and row["modmask"]==mask and row["dispatcher"]=="HL.Dispatcher(global)"
                        and not row.get("release") and not row.get("submap") for row in rows),
                    "Atalho opt-in divergente no compositor.")
        saved=native.read_bytes()
        require(json.loads(saved)["overrides"]=={"shell_next":"alt-Tab","shell_previous":"alt-shift-Tab"},
                "Preferências não solicitadas foram acrescentadas.")
        print("[ok] Ajustes → Hyprland: Alt+Tab e Alt+Shift+Tab gravados pelo editor; dois globais lidos no Lua stock.")
        step("close")
        wait(expanded=False,cleared=True,free=True)
        # Use independent focus readback, never infer which homonym is active.
        until("retorno de foco da camada",client,lambda:focused(a) or focused(b))
        initial=a if focused(a) else b
        other=b if initial==a else a
        wait(choices=2,active=initial==a,stable=True)
        require(sample("antes de Alt+Tab")["eligible"]==2,"Modelo de alvos divergente.")
        dispatch("shell_next")
        wait(choosing=True,keysReady=True,size=2,index=1,chosenFirst=other==a)
        # Release just Tab. Simulating Alt as a Qt modifier here would also
        # synthesize its release, which is a separate confirmation gesture.
        step("release-tab")
        wait(choosing=True,keysReady=True,size=2,index=1,chosenFirst=other==a,focusReplies=0,free=True)
        shot("ananta-alt-tab-1920x1080",output,pair=True)
        step("esc")
        wait(cleared=True,focusReplies=0,free=True,active=initial==a)
        until("Esc preservou o foco",client,lambda:focused(initial))
        print("[ok] Soltar só Tab manteve a seleção. Esc cancelou sem requisição nem troca de foco.")
        for i,(key,gesture,target) in enumerate((("shell_next","selected-card",other),
                                                 ("shell_previous","release-alt",initial)),start=1):
            dispatch(key)
            wait(choosing=True,keysReady=True,size=2,index=1,chosenFirst=target==a)
            step(gesture)
            wait(cleared=True,free=True,focusReplies=i,reached="confirmed",active=target==a)
            until("foco após "+gesture,client,lambda:focused(target))
            require(addresses()==pair,"A identidade de uma janela mudou.")
            print("[ok] Global",key,"→",gesture,"→ foco confirmado na homônima correta e nenhuma janela trocada.")
    except RuntimeError as exc:
        failed("alternador",exc)

    ipc(client_dir,"client","extra","true")
    wait(windows=3,spaces=2,count=2,second=True,settled=True)
    [extra]=addresses()-pair
    until("terceiro alvo na área 2",client,lambda:current()=="2" and focused(extra))
    sample("terceira janela")
    if not errors:
        try:
            wait(choices=3,stable=True)
            require(sample("antes de inverter")["eligible"]==3,"Terceiro alvo não identificado.")
            dispatch("shell_next")
            wait(choosing=True,size=3,index=1,keysReady=True)
            for index in (0,2):
                dispatch("shell_previous")
                wait(choosing=True,size=3,index=index,keysReady=True)
            step("esc")
            wait(cleared=True,free=True,focusReplies=2)
            until("cancelamento com três alvos",client,lambda:focused(extra))
            print("[ok] Três alvos, globais em ambos os sentidos, índices 1 → 0 → 2, Esc sem nova solicitação.")
        except RuntimeError as exc:
            failed("três alvos",exc)
    try:
        wait(areas=2,free=True)
        step("motion")
        wait(motion=True,settled=True)
        slots = json.loads(ipc(LAB,"lab","state"))["slots"]
        # Leave the third client active before closing it. A compositor may
        # retain the empty current workspace instead of returning to the pair.
        for i,target in enumerate(("1","2","1","2"),start=1):
            step("watch-pill")
            step("area-"+target)
            try:
                wait(workspaceReplies=i,free=True)
            finally:
                sample("clique "+str(i))
            wait(switched="confirmed",primary=target=="1",second=target=="2",
                 settled=True,travelled=True,slots=slots)
            require(current()==target and addresses()==pair|{extra},"A área real ou as janelas divergiram.")
            if i==1:
                same_ui()
                shot("ananta-area-1920x1080",output,pair=True)
        step("quiet")
        wait(motion=False,settled=True)
        print("[ok] Indicador deslizou nos dois sentidos e os botões mantiveram a mesma posição após cada troca.")
        for i,target in enumerate(("1","2"),start=5):
            wait(boardClosed=True,free=True)
            step("open-board")
            wait(board=True)
            step("board-"+target)
            wait(boardClosed=True,workspaceReplies=i,free=True,switched="confirmed",primary=target=="1")
            require(current()==target and addresses()==pair|{extra},"A grade trocou a área errada.")
        print("[ok] Clique no título de cada espaço na grade. As três janelas foram mantidas.")
        until("terceira ativa antes de fechar",client,lambda:focused(extra))
        print("[ok] Cliques na barra 2 → 1 → 2 → 1 → 2, com confirmação do helper, modelo e monitor e os mesmos clientes.")
    except RuntimeError as exc:
        failed("áreas",exc)

    ipc(client_dir,"client","extra","false")
    wait(windows=2,cleared=True,free=True,verified=True,settled=True)
    area=current()
    require(area in ("1","2") and addresses()==pair,"Área ou cliente inesperado após o fechamento.")
    wait(primary=area=="1",second=area=="2")
    print("[ok] Fechada a terceira janela, área ativa lida no monitor e na barra:",area)
    if not errors:
        try:
            wait(choices=2,stable=True)
            require(sample("após fechar a terceira")["eligible"]==2,"Alvo encerrado ainda no alternador.")
            if area=="2":
                # The other two windows live on 1. Ask the real switcher to focus
                # its selection, without assuming a particular MRU order.
                dispatch("shell_next")
                wait(choosing=True,keysReady=True,size=2)
                state=json.loads(ipc(LAB,"lab","state"))
                selected=a if state["chosenFirst"] else b
                step("release-alt")
                wait(cleared=True,free=True,focusReplies=3,reached="confirmed",primary=True,active=selected==a)
                until("foco após área vazia",client,lambda:current()=="1" and focused(selected))
                require(addresses()==pair,"Janela diferente após saída da área vazia.")
                print("[ok] Alt+Tab a partir da área 2 vazia trouxe a janela selecionada na área 1.")
            step("dock-show")
            wait(dockReady=True,choices=2,stable=True,free=True)
            print("[dock]",json.loads(ipc(LAB,"lab","state"))["dockReport"],flush=True)
            for index in range(2):
                state=json.loads(ipc(LAB,"lab","state"))
                target=b if state["active"] else a
                require(focused(a if target==b else b),"Divergência de foco antes do clique no dock.")
                step("dock-other")
                wait(focusReplies=state["focusReplies"]+1,free=True,reached="confirmed",active=target==a)
                until("foco pelo dock",client,lambda:focused(target))
                require(addresses()==pair,"Dock iniciou ou fechou cliente em vez de focar.")
            step("dock-hide")
            wait(dockReady=False)
            print("[ok] Dock, dois cliques, duas janelas homônimas e foco confirmado sem relançar o aplicativo.")
            for index in range(2):
                wait(boardClosed=True,free=True)
                state=json.loads(ipc(LAB,"lab","state"))
                target=b if state["active"] else a
                step("open-board")
                wait(board=True)
                step("board-other")
                wait(focusReplies=state["focusReplies"]+1,free=True,reached="confirmed",
                     boardClosed=True,active=target==a)
                until("foco pela grade",client,lambda:focused(target))
                require(addresses()==pair,"A grade alterou os clientes.")
            print("[ok] Grade de espaços, dois cliques em janelas homônimas com foco confirmado pelo compositor.")
        except RuntimeError as exc:
            failed("alternador ou dock após fechar",exc)
    if saved is not None:
        require(native.read_bytes()==saved and observe("binds")==rows and addresses()==pair,
                "Uso da interface mudou o perfil, os binds ou as janelas.")
        step("gear")
        wait(expanded=True,overlay=True)
        step("hyprland-tab")
        wait(native=True,page="hyprland",failed=False,optIn=True,backup=True)
        step("native-undo")
        wait(native=True,last="undo",dirty=0,optOut=True,backup=False,failed=False,blocked=False)
        require(observe("binds")==[sentinel] and not json.loads(native.read_bytes())["overrides"],
                "Desfazer deixou atalhos ou apagou a combinação externa.")
        print("[ok] Desfazer removeu os dois globais, Ctrl+F12 externo preservado.")
        def native_choices():
            keys=("decoration:blur:variant", "input:accel_profile", "input:scroll_method", "input:touchpad:tap_button_map")
            raw={row["name"]:row for row in observe("descriptions") if row["name"] in keys}
            values=[raw[k]["current"] for k in keys]
            values[0]=next(name for pair in raw[keys[0]]["map"] for name,value in pair.items() if value==values[0])
            return [v if v!="[[EMPTY]]" else "" for v in values]
        original=native_choices()
        require(original==["kawase","","",""],"A fixture deve começar sem opções do libinput.")
        wait(lockedDefaults=3)
        step("test-protected-default")
        wait(dirty=0,lockedDefaults=3)
        # Simulate an explicit configuration in this disposable compositor.
        sp.run(["hyprctl","eval",'hl.config({["input.accel_profile"]="adaptive",'
                '["input.scroll_method"]="2fg",["input.touchpad.tap_button_map"]="lrm"})'],
               check=True, stdout=sp.DEVNULL,timeout=3)
        step("native-read")
        wait(native=True,last="read",dirty=0,failed=False,lockedDefaults=0)
        original=native_choices()
        require(original==["kawase","adaptive","2fg","lrm"],"A fixture não definiu as opções explícitas.")
        step("draft-mapped-choices")
        wait(dirty=4,variant="aurora")
        step("native-save")
        wait(native=True,last="save",dirty=0,optOut=True,backup=True,failed=False,blocked=False)
        require(native_choices()==["aurora","flat","edge","lmr"],"Valores não aplicados no compositor.")
        step("native-undo")
        wait(native=True,last="undo",dirty=0,optOut=True,backup=False,failed=False,blocked=False)
        require(native_choices()==original and observe("binds")==[sentinel],"Desfazer não restaurou desfoque e entrada.")
        print("[ok] Aurora, aceleração, rolagem e botões de toque aplicados e restaurados no compositor.")
        step("close")
        wait(expanded=False,cleared=True)
    same_ui()
    ipc(LAB,"lab","step","quit-ui")
    require(shell.wait(timeout=4)==0 and not Path(f"/proc/{owner}").exists() and not ipc(LAB,"lab","state"),
            "A saída normal da UI deixou um processo ou reiniciou a shell.")
    require(hypr.poll() is None and peer("wayland-1",hypr) and addresses()==pair,
            "O cliente ou o compositor foi afetado ao sair apenas da UI.")
    require(lua.read_text()==CONF+EXTERNAL and not (ROOT/"state/jay-preview/config.toml").exists() and
            not sp.check_output(["hyprctl","configerrors"],timeout=3).strip(),"Alteração indevida no laboratório.")
    ipc(client_dir,"client","done")
    require(client.wait(timeout=3)==0,"Falha ao fechar o cliente sintético.")
    print("[ok] Uma UI antes da saída, nenhuma depois, mesmo compositor, app e duas janelas.")
    require(not errors, "Pendências do ensaio: "+", ".join(errors))


def validate(stack, instance, output, hypr, delta=False, video=False):
    state = ROOT/"state/ananta/editor"
    state.mkdir(parents=True)
    profile = state/"shell.json"
    profile.write_text(json.dumps(dict(version=1, language="pt-BR", barEdge="top",
        settingsTheme="material", welcomeSeen=True, reduceMotion=True, includeBackdrop=False,
        city={"name":"Sample","lat":0,"lon":0})))
    (ROOT/"home/fixture.json").write_text(json.dumps(dict(version=1,format="mafu-shell-profile",
        shell={"barEdge":"bottom"},jay={"theme_border_width":5})))
    # Exercise exactly the same explicit desktop entrance as an attached session.
    shell = launch(stack,"qs",["/bin/bash",str(BASE/"abrir.sh"),"--hyprland"])

    until("UI inicial",shell,lambda:ui_pid(shell))
    owner=ui_pid(shell)

    def wait(**expected):
        def valid():
            response = ipc(LAB,"lab","state")
            if not response:
                return False
            if not response.startswith("{"):
                raise RuntimeError("Sonda da cópia do Quickshell sem dados.")
            data = json.loads(response)
            require(not data["error"] and data["restricted"], "Serviço do Jay ou erro de perfil no Hyprland.")
            return all(data.get(k)==v for k,v in expected.items())
        try:
            until(str(expected),shell,valid)
        except RuntimeError:
            for line in Path("qs.log").read_text(errors="replace").splitlines()[-12:]:
                print(line[:260])
            print("Última amostra do ensaio:",ipc(LAB,"lab","state"), flush=True)
            raise

    def step(name):
        try:
            until("botão "+name,shell,lambda:ipc(LAB,"lab","step",name)=="true",3)
        except RuntimeError:
            print("Estado do ensaio:",ipc(LAB,"lab","state"),flush=True)
            print(Path("qs.log").read_text(errors="replace")[-1800:])
            raise

    # layer-shell reserves [left,top,right,bottom] independently of the
    # actual surface and its input region. Inspect the guest compositor too.
    expected_depth, expected_reservation = 53, 64
    def geometry(edge):
        layers = observe("layers")[output]["levels"]
        panels = [p for layer in layers.values() for p in layer if p["pid"]==owner]
        bars = [p for p in panels if p["namespace"]=="mafu-barra"]
        if not edge:
            return not panels
        if len(bars)!=1 or not any(p["namespace"]=="mafu-desktop" for p in panels):
            return False
        bar = bars[0]
        x,y,w,h = (bar[k] for k in ("x","y","w","h"))
        axis = 0 if edge in ("left","right") else 1
        head = next((m for m in observe("monitors") if m["name"] == output), None)
        if not head or (w,h)[axis] != expected_depth:
            return False
        if head["reserved"][("left","top","right","bottom").index(edge)] != expected_reservation:
            return False
        return {"top":w==1920 and y==0 and 0<h<180, "bottom":w==1920 and y+h==1080 and 0<h<180,
                "left":h==1080 and x==0 and 0<w<180, "right":h==1080 and x+w==1920 and 0<w<180}[edge]

    def position(edge):
        wait(edge=edge,ready=True)
        until("geometria "+edge,shell,lambda:geometry(edge))

    wait(verified=True,phase="ready",outputs=1,spaces=1,windows=0,live=True,editor=False,
         expanded=False,seen=True,focused=True,barReady=True,ready=True,count=1,settled=True,palette=True)
    require(not observe("clients"), "O editor não deveria ter criado uma janela.")
    position("top")
    if delta:
        differential(stack,output,hypr,shell,owner,wait,step)
        check_log()
        return
    shot("desktop")
    check_bar(output,1)
    if video:
        wallpaper.run(sys.modules[__name__], stack, output, hypr, shell, owner)
        # No capture of a real workspace. Check the actual scene graph in the
        # render-node-only guest, including URI encoding and motion fallback.
        def green():
            pixels=frame(output)
            hits=0
            for x in range(580,1341,65):
                for y in range(320,770,55):
                    i=3*(y*FHD[0]+x)
                    r,g,b=pixels[i:i+3]
                    hits+=abs(g-190)<18 and abs(r-20)<18 and abs(b-91)<18
            return hits>40
        require(not green(), "O fundo da fixture já tem a cor de teste.")
        step("test-film")
        try:
            until("vídeo no fundo",shell,green)
        except RuntimeError:
            print("WebM:",ipc(LAB,"film","state"),"cache",list(wallpaper.cache(sys.modules[__name__])))
            print(Path("qs.log").read_text(errors="replace")[-1100:])
            shot("video")
            raise
        shot("video")
        step("stop-film")
        until("imagem após vídeo",shell,lambda:not green())
        print("[ok] Vídeo local no wallpaper, pixels conferidos em 1080p e volta ao fundo estático.")
        check_log()
        return

    client_dir = BASE/"client"
    client = launch(stack,"client",["qs","-n","-p",str(client_dir)])
    wait(windows=1,first=True,active=True,matched=True,stable=True)
    ipc(client_dir,"client","rename")
    wait(windows=1,renamed=True,active=True,matched=True,stable=True)
    ipc(client_dir,"client","twin","true")
    wait(windows=2,paired=True,stable=True)
    shot("dupla")
    ipc(client_dir,"client","twin","false")
    wait(windows=1,renamed=True,active=True,matched=True,stable=True)
    # Trigger collection of old wrappers before the next add/remove cycle.
    step("collect")
    wait(retained=True,arrivals=0,motion=False,stable=True)
    for enabled in (True,False):
        step("motion" if enabled else "quiet")
        wait(motion=enabled)
        ipc(client_dir,"client","extra","true")
        wait(windows=2,spaces=2,count=2,retained=True,second=True,settled=True,arrivals=1)
        slots = json.loads(ipc(LAB,"lab","state"))["slots"]
        if enabled:
            shot("espacos")
        step("watch-pill")
        ipc(client_dir,"client","twin","true")
        wait(windows=3,spaces=2,count=2,retained=True,matched=True,second=False,arrivals=1,
             slots=slots, settled=True, travelled=enabled)
        if not enabled:
            step("gear")
            wait(expanded=True,overlay=True,page="colors")
            step("session")
            wait(overview=True,listed=3)
            shot("sessao")
            step("filter")
            wait(overview=True,listed=2,spaces=2,second=False)
            step("all")
            wait(overview=True,listed=3)
            for skin in ("fluent","yaru","breeze","apple","material",WINDOWS81_LOOK):
                step(skin)
                wait(overview=True,listed=3,skin="fluent" if skin==WINDOWS81_LOOK else skin,
                     metro=skin==WINDOWS81_LOOK)
                if skin!="material":
                    shot(skin)
            restore_guest_theme(wait, step)
            step("close")
            wait(expanded=False,overview=False)
            print("[ok] Sessão nos cinco estilos e filtro local sem mudar de espaço.")
        step("collect")
        ipc(client_dir,"client","extra","false")
        wait(windows=2,spaces=1,count=1,retained=True,paired=True)
        ipc(client_dir,"client","twin","false")
        wait(windows=1,stable=True,active=True)
    print("[ok] Espaço 1 → 2 → 1. Alvos fixos, destaque alinhado, entrada e transição só com movimento ligado.")
    ipc(client_dir,"client","done")
    require(client.wait(timeout=3)==0,"Erro no cliente.")
    wait(windows=0,empty=True)
    print("[ok] Painéis reais. Duas janelas homônimas do mesmo app, renomeação, foco e remoção.")
    step("gear")
    wait(expanded=True,overlay=True,page="colors")
    shot("ajustes")
    step("hyprland-tab")
    wait(native=True, failed=False, page="hyprland", group="windows")
    check_fields(wait,step)
    step("option-general_layout-master")
    wait(dirty=1)
    shot("hyprland")
    step("native-group-keyboard")
    wait(group="keyboard")
    step("option-keyboard_layout-br")
    wait(dirty=2,retainedDraft=True)
    shot("teclado")
    for skin in ("fluent","yaru","breeze","apple","material",WINDOWS81_LOOK):
        step(skin)
        wait(native=True,group="keyboard",dirty=2,retainedDraft=True,
             skin="fluent" if skin==WINDOWS81_LOOK else skin, other=True,
             metro=skin==WINDOWS81_LOOK)
        if skin!="material":
            shot("hypr-"+skin)
    restore_guest_theme(wait, step)
    step("native-group-effects")
    step("toggle-animations_enabled")
    wait(dirty=3)
    step("native-group-shortcuts")
    step("bind-shell_settings")
    wait(recording=True)
    shot("atalhos")
    step("bind-test")
    wait(dirty=4,recording=False)
    step("native-save")
    wait(last="save",native=True,dirty=0,backup=True,saved=True,bound=True,failed=False)
    def get(option):
        return json.loads(sp.check_output(["hyprctl","-j","getoption",option],timeout=3))
    require(get("general:layout")["str"]=="master" and get("input:kb_layout")["str"]=="br" and
            get("input:kb_variant")["str"]=="abnt2" and get("animations:enabled")["bool"] is True,
            "O compositor não aplicou todas as opções.")
    require([k["active_keymap"] for k in observe("devices")["keyboards"] if k["main"]][0].startswith("Portuguese"),
            "ABNT2 não chegou ao teclado virtual.")
    require(any(b["key"]=="P" and b["modmask"]==5 and b["dispatcher"]=="HL.Dispatcher(global)"
                and b["description"]=="Ananta · shell_settings" for b in observe("binds")),
            "Atalho da Ananta ausente.")
    step("close")
    wait(expanded=False)
    sp.run(["hyprctl","reload"],check=True,stdout=sp.DEVNULL,timeout=3)
    wait(last="restore",native=True,failed=False,saved=True,bound=True,dirty=0,backup=True)
    require(get("general:layout")["str"]=="master" and get("input:kb_layout")["str"]=="br" and
            len(observe("binds"))==1,"Reaplicação ausente ou atalhos duplicados.")
    print("[ok] Recarga da configuração Lua restaura só as preferências declaradas, sem duplicar o atalho.")
    sp.run(["hyprctl","dispatch",'hl.dsp.global("ananta:shell_settings")'],check=True,stdout=sp.DEVNULL,timeout=3)
    wait(expanded=True,page="colors")
    step("hyprland-tab")
    step("native-undo")
    wait(native=True,last="undo",failed=False,dirty=0,saved=False,bound=False,backup=False)
    require(get("general:layout")["str"]=="dwindle" and get("input:kb_layout")["str"]=="us" and
            get("animations:enabled")["bool"] is False and not observe("binds"),"Restauração incompleta.")
    print("[ok] Aba Hyprland nos cinco temas, rascunho preservado, Master, ABNT2, animações, atalho global e restauração.")
    step("native-group-monitors")
    step("option-monitor_scale-1.25")
    wait(dirty=1)
    step("native-save")
    wait(confirm=True,recording=True,blocked=True)
    require(observe("monitors")[0]["scale"]==1.25,"Escala pendente não aplicada.")
    shot("confirmar")
    check_bar(output,1.25)
    step("display-revert")
    wait(native=True,failed=False,confirm=False,dirty=1)
    require(observe("monitors")[0]["scale"]==1,"Escala anterior não voltou.")
    step("native-save")
    wait(confirm=True,recording=True)
    step("display-keep")
    wait(native=True,failed=False,backup=True,confirm=False,dirty=0)
    require(observe("monitors")[0]["scale"]==1.25,"Escala confirmada não permaneceu.")
    shot("mantida")
    check_bar(output,1.25)
    step("close")
    wait(expanded=False,overlay=False)
    step("gear")
    wait(expanded=True,overlay=True,page="colors")
    step("hyprland-tab")
    wait(native=True,failed=False,backup=True,dirty=0)
    step("native-undo")
    wait(confirm=True,recording=True)
    step("display-keep")
    wait(native=True,failed=False,backup=False,confirm=False,dirty=0)
    require(observe("monitors")[0]["scale"]==1,"Backup não restaurou 100%.")
    shot("restaurada")
    check_bar(output,1)
    print("[ok] Escala de 100% para 125% no diálogo. Reverter, confirmar e desfazer passaram.")
    step("bar")
    wait(expanded=True,page="bar",screenGap=11,windowGap=11)
    step("bar-shape")
    step("screen-gap")
    wait(screenGap=4,windowGap=11,depth=46,reservation=57)
    step("window-gap")
    expected_depth, expected_reservation = 46, 65
    wait(screenGap=4,windowGap=19,depth=46,reservation=65)
    for edge in ("right","bottom","top","left"):
        step(edge)
        position(edge)
        wait(settled=True)
    shot("barra")
    step("profiles")
    wait(page="profiles",editable=True,ready=True)
    step("load")
    wait(mixed=True)
    step("apply")
    wait(undo=True)
    position("bottom")
    shot("perfil")
    step("undo")
    wait(undo=False,lang="pt-BR")
    position("left")
    shot("desfeito")
    step("close")
    wait(overlay=False,expanded=False)
    shot("lateral")
    saved=json.loads(profile.read_text())
    require(saved["barEdge"]=="left" and saved["language"]=="pt-BR","Undo não persistiu.")
    require(saved["barScreenGap"]==4 and saved["barWindowGap"]==19,"Distâncias independentes não persistiram.")
    print("[ok] Controles de distância, superfície 46 px, reserva 65 px nas quatro bordas, persistência e undo.")
    print("[ok] Engrenagem → Ajustes → quatro geometrias → perfil visual → desfazer. PT-BR preservado.")
    # Hotplug only on the already verified guest. The adapter never issues
    # these setup commands, and the fixture cannot address another compositor.
    require(os.environ["WAYLAND_DISPLAY"]=="wayland-1" and
            instance==ROOT/"hypr"/os.environ["HYPRLAND_INSTANCE_SIGNATURE"], "Sessão alheia.")
    sp.run(["hyprctl","output","create","wayland"],check=True,stdout=sp.DEVNULL,timeout=4)
    wait(verified=True,outputs=2,spaces=2,separate=True,dual=True,editor=False)

    def pair():
        heads = {head["name"]:head for head in observe("monitors")}
        layers = observe("layers")
        for target,x,h,ratio in [("WAYLAND-1",0,1080,1),("WAYLAND-2",1920,864,1.25)]:
            head=heads.get(target)
            if not head or head["x"]!=x or head["scale"]!=ratio:
                return False
            items = [p for layer in layers.get(target,{}).get("levels",{}).values() for p in layer
                     if p["pid"]==owner and p["namespace"]=="mafu-barra"]
            if (len(items)!=1 or items[0]["x"]!=x or items[0]["h"]!=h or
                    items[0]["w"]!=expected_depth or head["reserved"][0]!=expected_reservation):
                return False
        return True

    until("barras independentes em 100% e 125%",shell,pair)
    step("secondary")
    wait(expanded=True,overlay=True)
    step("session")
    wait(overview=True)
    shot("escala","WAYLAND-2")
    check_bar(output,1)
    check_bar("WAYLAND-2",1.25)
    sp.run(["hyprctl","output","remove","WAYLAND-2"],check=True,stdout=sp.DEVNULL,timeout=4)
    wait(verified=True,outputs=1,spaces=1,separate=True,barReady=True,editor=False)
    position("left")
    check_bar(output,1)
    step("close")
    print("[ok] Dois monitores virtuais em 100% e 125%, barras independentes e remoção com Ajustes abertos.")

    # A real fixture window survives loss of IPC, return and explicit UI exit.
    client_dir=BASE/"client"
    sentinel=launch(stack,"persistent",["qs","-n","-p",str(client_dir)])
    wait(windows=1,verified=True,native=True,failed=False)
    def window_key():
        [window]=[w for w in observe("clients") if w["pid"]==sentinel.pid]
        return window["pid"],window["address"]
    original=window_key()
    def same_app():
        require(hypr.poll() is None and peer("wayland-1",hypr) and sentinel.poll() is None
                and window_key()==original,"O compositor, cliente ou janela mudou.")
    step("gear")
    wait(overlay=True,expanded=True)
    step("hyprland-tab")
    step("native-group-windows")
    step("option-general_layout-master")
    step("native-group-shortcuts")
    step("bind-shell_settings")
    wait(recording=True,blocked=True)
    step("bind-test")
    wait(dirty=2,recording=False)
    step("native-save")
    wait(last="save",native=True,dirty=0,bound=True,failed=False)
    native=ROOT/"state/ananta/hyprland.json"
    settings=native.read_bytes()
    step("native-group-keyboard")
    step("option-keyboard_layout-br")
    wait(dirty=1,retainedDraft=True)
    generation=json.loads(ipc(LAB,"lab","state"))["generation"]
    events=instance/".socket2.sock"
    events.rename(instance/"retired")
    wait(verified=False,live=False,editor=True,expanded=True,outputs=0,windows=0,spaces=0)
    until("remoção das layers",shell,lambda:geometry(None))
    step("bar")
    step("top")
    wait(edge="top",ready=True)
    shot("editor")

    wait(ready=True,editor=True,draft=True,retainedDraft=True)
    step("session")
    wait(overview=True,checkIdle=True,draft=True,retry=True,dirty=1)
    step("retry")  # Undo is local: not permission to reconnect.
    wait(draft=False,retry=True,dirty=0,editor=True)
    require(ui_pid(shell)==owner,"Desfazer uma edição não pode reabrir a shell.")
    step("timer")
    wait(retry=False,checkIdle=False)
    time.sleep(.15)
    step("timer")
    wait(retry=False,checkIdle=False)
    require(ipc(LAB,"lab","step","retry")=="false" and ui_pid(shell)==owner,
            "O cronômetro pausado não permitia sair.")
    step("reset-timer")
    wait(retry=True,checkIdle=True)
    with socket.socket(socket.AF_UNIX) as other:
        other.bind(str(events))
        other.listen(2)
        other.settimeout(1)
        step("retry")
        wait(refused=True,checking=False,retry=True,editor=True,verified=False)
        with other.accept()[0] as conn:
            conn.settimeout(1)
            require(conn.recv(1)==b"","Sonda enviou dados ao peer alheio.")
        require(ui_pid(shell)==owner and native.read_bytes()==settings,
                "A recusa deve preservar o editor e o arquivo.")
        same_app()
        shot("retirada")
        events.unlink() # only this fixture's own synthetic endpoint
    (instance/"retired").rename(events)
    print("[ok] Rascunho retido e desfeito, cronômetro rodando e pausado bloquearam, peer alheio recusado sem payload.")
    wait(retry=True,editor=True,ready=True)
    require(ui_pid(shell)==owner,"Reconexão sem pedido explícito.")
    before=profile.read_bytes()
    old=owner
    step("retry")
    until("troca individual da UI",shell,lambda:ui_pid(shell) not in (None,old))
    owner=ui_pid(shell)
    require(owner and not Path(f"/proc/{old}").exists(),"Processo anterior ainda ativo.")
    wait(verified=True,phase="ready",outputs=1,spaces=1,windows=1,live=True,editor=False,
         expanded=False,ready=True,barReady=True,seen=True,first=True,matched=True,stable=True,
         native=True,bound=True,failed=False,dirty=0,edge="top",palette=True)
    position("top")
    check_bar(output,1)
    require(json.loads(ipc(LAB,"lab","state"))["generation"]!=generation,
            "Geração antiga reaproveitada.")
    same_app()
    require(len(observe("binds"))==1 and native.read_bytes()==settings and profile.read_bytes()==before,
            "Perfil alterado ou atalho duplicado ao reconectar.")
    sp.run(["hyprctl","dispatch",'hl.dsp.global("ananta:shell_settings")'],check=True,stdout=sp.DEVNULL,timeout=3)
    wait(expanded=True,overlay=True,page="colors")
    step("session")
    wait(overview=True,listed=1,windows=1)
    shot("recuperada")
    step("close")
    wait(expanded=False)
    step("gear")
    wait(overlay=True)
    step("close")
    wait(expanded=False)
    require(ui_pid(shell)==owner,"Mais de uma troca de UI.")
    new_guest_scenarios(shell, wait, step)
    check_log()
    ipc(LAB,"lab","step","quit-ui")
    require(shell.wait(timeout=4)==0,"Saída explícita da UI não foi normal.")
    same_app()
    require(not Path(f"/proc/{owner}").exists() and not ipc(LAB,"lab","state"),
            "A saída normal não pode reabrir a UI.")
    print("[ok] Mesmos PID de compositor e cliente, endereço da janela preservado, geração nova, um QS da shell.")
    print("[ok] Dois perfis byte a byte, um atalho, Ajustes pelo bind e engrenagem; saída sem reinício automático.")

    require(not (state/"config.toml").exists(), "Gravação nativa indevida.")
    require(not sp.check_output(["hyprctl","configerrors"],timeout=3).strip(), "Erro no compositor.")
    require((ROOT/"config/hyprland.lua").read_text()==CONF, "Configuração base foi modificada.")
    check_log()
    print("[ok] Canal retirado → modelos vazios, editor local utilizável. Nenhum TOML gravado.")


def check_log():
    log=Path("qs.log").read_text(errors="replace")
    for error in ("TypeError", "ReferenceError", "Binding loop", "Cannot assign", "Could not load",
                  "QML IpcHandler", "Cannot set activeFocusOnTab", "Cannot open: file:",
                  "Unable to assign", "is not a function", "is not defined", "Failed to load configuration"):
        if error in log:
            lines = (line[-240:] for line in log.splitlines() if error in line)
            raise RuntimeError("Falha no Quickshell: "+next(lines, error))


if __name__=="__main__":
    environment(sys.argv[1])
    if sys.argv[2:]==["--ux"]:
        sys.path.insert(0,str(BASE))
        import ux
        with ExitStack() as stack:
            ux.run(sys.modules[__name__],stack,*compositor(stack))
        sys.exit(0)
    if sys.argv[2:]==["--daily"]:
        sys.path.insert(0,str(BASE))
        import daily
        CONF+=daily.PRESET
        with ExitStack() as stack:
            daily.run(sys.modules[__name__],stack,*compositor(stack))
        sys.exit(0)
    require(sys.argv[2:] in ([],["--delta"],["--video"]), "Modo de ensaio desconhecido.")
    delta=sys.argv[2:]==["--delta"]
    video=sys.argv[2:]==["--video"]
    if video:
        sys.path.insert(0,str(BASE))
        import wallpaper
        CONF += 'hl.config({decoration={blur={enabled=false}}})\n'
        CONF += 'hl.window_rule({name="video-client",match={initial_title="^Rascunho$"},float=true,center=true,size={"640","420"}})\n'
        wallpaper.make_clip(sys.modules[__name__])
        movie = ROOT/"home/Vídeo de teste #1.webm"
        sp.run(["ffmpeg","-v","error","-filter_threads","1","-f","lavfi",
                "-i","color=c=0x14be5b:size=320x180:rate=10","-t","1","-an","-c:v","libvpx",
                "-threads","1","-deadline","realtime",str(movie)],check=True,timeout=6)
    with ExitStack() as processes:
        validate(processes,*compositor(processes,delta),delta=delta,video=video)

