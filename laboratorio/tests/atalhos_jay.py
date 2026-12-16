"""Opt-in guest-only test. No input loop, global device or compositor from the host."""
import ctypes as C
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import select
import shutil
import socket
import stat
import struct
import subprocess
import sys
import time

import jay_config as config
import bindings
import __main__ as lab
if not hasattr(lab, "Falha"):
    import validar_jay as lab
sys.path.insert(0, str(lab.LAB.parent / "sessao"))
import instalar as release


def require(ok, why):
    if not ok:
        raise lab.Falha(why, permanente=True)


def isolated(root, env):
    runtime = root / "runtime"
    require(root.parent == Path("/tmp") and re.fullmatch(r"validar-jay-[\w-]+", root.name) and
            runtime.resolve() == runtime and runtime.stat().st_uid == os.getuid() and
            stat.S_IMODE(root.stat().st_mode) == 0o700 and stat.S_IMODE(runtime.stat().st_mode) == 0o700 and
            env.get("XDG_RUNTIME_DIR") == str(runtime) and env.get("HOME") == str(root / "home") and
            env.get("XDG_STATE_HOME") == str(root / "state") and env.get("MAFU_NESTED") == "1" and
            not env.get("WAYLAND_SOCKET") and not env.get("DISPLAY"), "ambiente não é o VO-Lab privado")
    return runtime


def preparar(dest, copy, root, env):
    runtime = isolated(root, env)
    require(copy.resolve() == root / "copia/laboratorio" and dest.resolve() == root / "jay-config/config.toml",
            "caminhos externos ao teste")
    controls = copy / "QuickControls.qml"
    controls.write_text(controls.read_text().replace('symbol:"settings";title:', 'objectName:"quick-gear";symbol:"settings";title:'))
    tools = copy / "DesktopTools.qml"
    before = tools.read_text()
    start, end = before.index("    readonly property bool canLogout:"), before.index("    readonly property var clip:")
    tools.write_text(before[:start] + "    readonly property bool canLogout:true\n" + before[end:])

    # Prepare two immutable, test-only releases. Their only difference is a
    # visibly observable control ID in the quick panel; neither is distributed.
    base = root/"private-ui"
    (base/"releases").mkdir(mode=0o700,parents=True)
    bundle = base/"new"
    jay = Path(env["PATH"].split(os.pathsep)[0])/"jay"
    require(jay.resolve()==Path(os.environ["VALIDAR_JAY_BIN"]).resolve(),"Jay diverge do binário do teste")
    original = release.HERE
    try:
        release.HERE = copy.parent/"sessao"
        panel=controls.read_text()
        for marker in (("A","B") if (copy/"DesktopRuntime.qml").exists() else ("A",)):
            controls.write_text(panel.replace("    id: quick\n", f'    id: quick\n    objectName:"quick-revision-{marker}"\n', 1))
            digest=release.stage(bundle,jay)
            (base/marker).write_text(digest)
            bundle.rename(base/"releases"/digest[:16])
    finally:
        release.HERE = original
    A=(base/"A").read_text()
    (base/"current").symlink_to("releases/"+A[:16])
    copy=base/"releases"/A[:16]/"laboratorio"
    # Use the actual --preparar entry point to build the data, not a reduced list of bindings.
    entry = root / "copia/abrir.sh"
    # Use the canonical wrapper next to the private source; regenerate the
    # actual native routes against A before the Jay launch.
    shutil.copyfile(lab.LAB.parent / "abrir.sh", entry)
    subprocess.run(["/usr/bin/bash", entry, "--preparar"], env=env, cwd=root, check=True, timeout=10)
    file = root / "state/jay-preview/config.toml"
    doc = config._parse(file.read_bytes())
    import session_tools
    original=bindings.HERE
    try:
        bindings.HERE=copy
        session_tools._relocate(doc)
    finally:
        bindings.HERE=original
    require(bindings.launch_path(doc) == str(copy), "inicialização fora da cópia")
    require(doc["shortcuts"]["alt-c"] == "open-control-center", "falta a ação nativa de controle")
    # No lock, logout, screenshot helper, real terminal or window system outside the test.
    doc["clients"][0]["capabilities"].remove("session-lock")
    doc["xwayland"] = bindings.inline({"enabled":False})
    # Only this ephemeral VO-Lab document, never the shell profile, opts into EI.
    doc["libei"] = bindings.inline({"enable-socket":True})
    doc["keymap"]=bindings.inline({"rmlvo":{"layout":"us","model":"pc105"}})
    doc["actions"]["mafu-recovery"] = bindings.inline({"type":"exec","exec":{
        "prog":"/usr/bin/touch", "args":[str(runtime / "recovery.seen")]}})
    shell = doc["on-graphics-initialized"]
    shell["exec"]["env"]["ANANTA_GRIM"] = "/usr/bin/false"
    doc["on-graphics-initialized"] = [bindings.inline({"type":"create-virtual-output","name":"Lab"}), shell]
    dest.write_text(config.tomlkit.dumps(doc))
    test = root / "home/.local/bin/koral"
    test.parent.mkdir(parents=True, exist_ok=True)
    test.write_text('#!/bin/sh\n: > "$XDG_RUNTIME_DIR/terminal.seen"\n')
    test.chmod(0o700)
    return copy


@contextmanager
def keyboard(root, env, monitor, jay):
    """Use a single authenticated socketpair peer, never a default EI backend."""
    runtime = isolated(root, env)
    require(monitor.poll() is None and monitor.args[-2:] == ["--backends","headless"] and
            Path(monitor.args[0]).resolve() == jay.resolve() and Path(monitor.args[2]) == root / "jay-config",
            "não é o processo headless criado por este teste")
    lab.conferir_exe(monitor.pid, jay, "Jay headless")
    lab.verificar_modo(env, jay, 1920, 1080)
    live = int(lab.rodar([str(jay),"pid"],env).stdout.strip())
    children = Path(f"/proc/{monitor.pid}/task/{monitor.pid}/children").read_text().split()
    require(live==monitor.pid or str(live) in children, "compositor do teste não é filho do supervisor isolado")
    lab.conferir_exe(live,jay,"Jay headless (compositor)")
    candidates = [p for p in runtime.glob("eis-*") if re.fullmatch(r"eis-[1-9][0-9]{0,2}",p.name)
                  and p.is_socket() and p.resolve()==p]
    require(len(candidates)==1, f"número de sockets EIS privados: {len(candidates)}")
    ei = C.CDLL("libei.so.1")
    P, U, T, B, I = C.c_void_p, C.c_uint32, C.c_uint64, C.c_bool, C.c_int
    for name, result, args in [
        ("new_sender",P,[P]), ("configure_name",None,[P,C.c_char_p]), ("setup_backend_fd",I,[P,I]),
        ("get_fd",I,[P]), ("get_event",P,[P]), ("dispatch",None,[P]), ("event_get_type",I,[P]),
        ("event_get_seat",P,[P]), ("event_get_device",P,[P]), ("seat_bind_capabilities",None,[P]),
        ("device_has_capability",B,[P,I]), ("device_ref",P,[P]), ("device_unref",P,[P]),
        ("device_start_emulating",None,[P,U]), ("device_stop_emulating",None,[P]),
        ("device_keyboard_key",None,[P,U,B]), ("device_frame",None,[P,T]), ("now",T,[P]),
        ("event_unref",P,[P]), ("unref",P,[P])]:
        fun = getattr(ei, "ei_"+name)
        fun.restype, fun.argtypes = result,args
    ctx = ei.ei_new_sender(None)
    require(ctx, "libei sem contexto")
    dev = None
    try:
        ei.ei_configure_name(ctx,b"Ananta/VO-Lab")
        with socket.socket(socket.AF_UNIX) as sock:
            sock.connect(str(candidates[0]))
            owner, uid, _ = struct.unpack("3i",sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
            require(owner == live and uid==os.getuid(), "EIS fora do processo privado")
            require(ei.ei_setup_backend_fd(ctx,sock.detach())==0,"backend EIS não disponível")
        # Stable enum values, libei 1.x: disconnect=2, seat-added=3, device-resumed=8, keyboard=4.
        until = time.monotonic()+3
        while not dev and time.monotonic()<until:
            ei.ei_dispatch(ctx)
            while event:=ei.ei_get_event(ctx):
                kind = ei.ei_event_get_type(event)
                if kind == 2:
                    raise lab.Falha("EIS recusou o teclado isolado")
                if kind == 3:
                    ei.ei_seat_bind_capabilities(ei.ei_event_get_seat(event), I(4), P())
                elif kind == 8 and not dev:
                    device = ei.ei_event_get_device(event)
                    if ei.ei_device_has_capability(device,4):
                        dev = ei.ei_device_ref(device)
                ei.ei_event_unref(event)
            if not dev:
                select.select([ei.ei_get_fd(ctx)],[],[],.08)
        require(dev,"VO-Lab não forneceu teclado")
        ei.ei_device_start_emulating(dev,1)

        def send(*keys):
            require(monitor.poll() is None,"o Jay privado terminou")
            for key in (*keys,*(-k for k in reversed(keys))):
                ei.ei_device_keyboard_key(dev,abs(key),key>0)
                ei.ei_device_frame(dev,ei.ei_now(ctx))
                ei.ei_dispatch(ctx)
                time.sleep(.035)
            time.sleep(.09)
        yield send
    finally:
        if dev:
            ei.ei_device_stop_emulating(dev)
            ei.ei_dispatch(ctx)
            ei.ei_device_unref(dev)
        ei.ei_unref(ctx)


def verificar(env, qs, pid, monitor, jay, captures, root, file):
    runtime = isolated(root, env)
    def probe():
        result=lab.ipc_json(env,qs,pid,"laboratorio","atalhos")
        require(result and not result.get("problem"),result.get("problem","fixture isolada inválida"))
        return result
    def expect(**values):
        def check():
            state = probe()
            return state if all(state.get(k)==v for k,v in values.items()) else None
        try:
            return lab.esperar(str(values),check,8 if "ready" in values else 3,monitor)
        except Exception:
            print("estado da fixture:",probe())
            raise
    def step(name):
        lab.ipc(env,qs,pid,"laboratorio","passo",name)
    def shell(name,*args):
        lab.ipc(env,qs,pid,"shell",name,*args)
    def shot(name):
        if captures:
            lab.capturar(env,jay,captures/(name+"-1920x1080.png"))
    def dismiss():
        shell("fechar")
        expect(page="",shown=True)
    expect(ready=True,shown=True,page="",expanded=False,
           observer="jay",verified=True,role="lab",phase="ready",outputs=1)
    SUPER,CTRL,ALT,ALTGR,SHIFT,ENTER,ESC,S,T,V,PRINT,C_KEY=125,29,56,100,42,28,1,31,20,47,99,46
    def keymap():
        return lab.jay_ok(env,jay,["input","seat","default","keymap"],"mapa do VO-Lab")
    initial=keymap()
    require("Portuguese (Brazil)" not in initial and "English (US)" in initial,"mapa US não confirmado")
    for layout in ("us","br"):
        print("[jay] teclado", layout, flush=True)
        if layout=="br":
            d=config._parse(file.read_bytes())
            d["keymap"]=bindings.inline({"rmlvo":{"layout":"br","model":"abnt2"}})
            config._atomic_write(file,config.tomlkit.dumps(d).encode())
            def changed():
                km=keymap()
                return km!=initial and "Portuguese (Brazil)" in km and "ccedilla" in km
            lab.esperar("recarga ABNT2",changed,5,monitor)
        # Jay replaces the EI keyboard when it loads a keymap. Never reuse a stale device.
        with keyboard(root,env,monitor,jay) as send:
            if layout=="br":
                send(CTRL,ALTGR,ENTER)
                require(not (runtime/"recovery.seen").exists(),"AltGr interpretado como Alt")
            for key,workspace in ((3,"2"),(2,"1")):
                send(SUPER,key)
                expect(work=workspace,current=True)
            for key, marker in (((CTRL,ALT,ENTER),"recovery.seen"),((SUPER,T),"terminal.seen")):
                ready=runtime/marker
                require(not ready.exists(),"marcador anterior à nova ação")
                send(*key)
                lab.esperar(marker,ready.exists,3,monitor)
                ready.unlink()
            send(SUPER)
            expect(page="menu",shown=True)
            dismiss()
            send(SUPER,ESC)
            expect(expanded=True,panel=True)
            send(SUPER,ESC)
            expect(expanded=False)
            send(CTRL,SHIFT,S)
            time.sleep(.18)
            expect(page="",expanded=False)
            for key,page in (((SUPER,V),"clipboard"),((SUPER,SHIFT,V),"notices"),
                             ((SUPER,SHIFT,S),"region"),((PRINT,),"capture")):
                send(*key)
                expect(page=page,shown=True)
                dismiss()
            print("[ok]",layout,"espaços nativos 2/1, terminal direto e IPC, menu, Ajustes, clipboard, avisos, região, captura; Ctrl+Shift+S não abriu painel")
    with keyboard(root,env,monitor,jay) as send:
        for kind in ("key","color"):
            step("show-jay")
            expect(expanded=True,panel=True,ready=True)
            step("show-"+kind)
            expect(expanded=True,recording=True,**{kind:True})
            shell("acao","clipboard")
            expect(page="",recording=True)
            step("hide-jay")
            expect(expanded=False,recording=False,clear=True)
            send(SUPER,ESC)
            expect(expanded=True,panel=True)
            step("hide-jay")
        step("stale-key")
        expect(clear=False,recording=False)
        shell("acao","controls")
        expect(page="controls",visible=True,fit=True,shown=True)
        shot("saida-pt")
        step("quick-gear")
        expect(page="",expanded=True,panel=True,shown=True)
        step("hide-jay")
        expect(clear=True)
        print("[ok] gravador e cor só capturam durante edição visível, engrenagem reabre Ajustes")
        for lang in ("pt-BR","en"):
            print("[jay] controles",lang,flush=True)
            step("edge-lang:"+lang)
            # The fixture has neither a session-lock permission nor a system
            # authentication bus. A request for protection must never open a demo.
            expect(limited=True,language=lang)
            step("request-without-provider")
            expect(limited=True,page="",expanded=True,report=True)
            step("hide-jay")
            expect(expanded=False)
            step("bar-edge-panel")
            expect(open=True,language=lang)
            for side in ("left","right","bottom","top"):
                step("bar-edge-"+side)
                expect(side=side,vertical=side in ("left","right"),open=True)
                if side==("left" if lang=="pt-BR" else "bottom"):
                    shot("barra-"+lang)
            for key,side in (("right","bottom"),("left","top"),("end","right"),("home","top")):
                step("edge-key:"+key)
                expect(side=side,open=True)
            step("hide-jay")
            for skin in ("breeze","fluent","apple","yaru","material"):
                step("edge-skin:"+skin)
                shell("acao","controls")
                expect(page="controls",skin=skin,visible=True,fit=True,shown=True,language=lang,
                       demoButton=True,noDevices=True,limited=True)
                if lang=="en" and skin=="material":
                    shot("saida-en")
                step("quick-lock")
                expect(page="lock-preview",demo=True,limited=True,shown=True)
                dismiss()
            shell("acao","mute")
            expect(noAudio=True)
            shell("acao","mic")
            expect(noMic=True)
            print("[ok] sem lock, áudio, Bluetooth ou Wi-Fi; prévia explícita e nomeada nas cinco interfaces",lang)
            print("[ok] quatro bordas, teclado e saída nas cinco famílias",lang)
    verify_ui(root,env,qs,pid,jay,monitor,probe,expect,step,shell,dismiss,shot,file)
    with keyboard(root,env,monitor,jay) as send:
        send(ALT,C_KEY)
        time.sleep(.4)
        shot("controle-jay")
        send(ESC)
        print("[info] Alt+C nativo foi enviado; conferir a captura de controle separadamente.")


def verify_ui(root,env,qs,pid,jay,monitor,probe,expect,step,shell,dismiss,shot,file):
    base=root/"private-ui"
    A=(base/"A").read_text()
    require(release.current(base)==A,"release privada inicial inválida")
    def control(method):
        return lab.ipc(env,qs,pid,"ananta",method).strip()
    def version():
        return lab.ipc_json(env,qs,pid,"ananta","versao")
    def identity():
        ids=[s for s in (root/"runtime/quickshell/by-pid").glob("*") if s.name.isdecimal() and s.exists()]
        require(len(ids)==1 and ids[0].name==str(pid),"não há uma instância única de Quickshell")
        return int(lab.rodar([str(jay),"pid"],env).stdout.strip())
    def turn(method,expected,mark):
        lab.esperar("UI desocupada",lambda:probe().get("idle"),5,monitor)
        require(control(method)=="checking","troca não iniciou")
        def done():
            state=version()
            require(state["phase"] in ("checking","starting","ready"),"troca interrompida: "+str(state["phase"]))
            return state.get("healthy") and state.get("sha")==expected and state["phase"]=="ready"
        lab.esperar("interface "+mark,done,15,monitor)
        expect(language="en",side="top",expanded=False,page="")
        require(identity()==compositor and app.poll() is None,"Jay ou o app mudou durante a troca")
        lab.esperar("app de prova mapeado",lambda:lab.ipc_json(env,qs,pid,"shell","estado")["windows"]>=1,4,monitor)
        shell("acao","controls")
        expect(page="controls",mark=mark,shown=True,fit=True)
        dismiss()
        print("[ok] UI",mark,"saudável, mesmos Jay, Quickshell e app; uma instância, idioma e borda preservados")
    compositor=identity()
    app=lab.iniciar_processo(["/usr/bin/zenity","--info","--title=Ananta · Documento de teste",
                              "--text=Janela de controle","--no-wrap"],dict(env,GDK_BACKEND="wayland",GSK_RENDERER="cairo"),
                             root/"app.log",root)
    try:
        lab.esperar("app de prova",lambda:lab.ipc_json(env,qs,pid,"shell","estado")["windows"]>=1,8,app)
        expect(hasWindow=True)
        print("[ok] observador Jay: sessão privada, 1 saída, espaços ativos 2→1, janela de controle")
        step("bar-edge-panel")
        expect(open=True)
        step("session-tab")
        expect(expanded=True,overview=True,hasWindow=True)
        shot("sessao-jay")
        step("hide-jay")
        expect(expanded=False,hasWindow=True)
        print("[ok] Sessão no Jay mostra a janela real sem inventar seu espaço")
        shot("titulo-jay")
        content=config._parse(file.read_bytes())
        content["theme"]["title-font"]="Sans 10"
        config._atomic_write(file,config.tomlkit.dumps(content).encode())
        shot("titulo-jay-sans")
        if not (base/"releases"/A[:16]/"laboratorio/DesktopRuntime.qml").exists():
            print("[ok] hotfix sem troca experimental de UI")
            return
        # Only the isolated private selector changes; all launched routes remain pinned to A.
        B=(base/"B").read_text()
        release.select_release(base,B,A,candidates=_candidate_copy(root,base,B))
        step("bar-edge-panel")
        expect(expanded=True)
        require(control("atualizar")=="blocked","trocou com Ajustes em curso")
        step("hide-jay")
        turn("atualizar",B,"B")
        turn("voltar",A,"A")
        release.select_release(base,A,B)
        require(release.current(base)==A,"rollback privado não preservou A")
    finally:
        lab.encerrar_processo(app)
        if sys.exc_info()[0] is None:
            expect(hasWindow=False)
            print("[ok] modelo libera a janela de controle após encerramento")


def _candidate_copy(root,base,digest):
    store=root/"store"
    store.mkdir()
    shutil.copytree(base/"releases"/digest[:16],store/digest)
    return store
