"""Exercise a reversible named QS switch on the isolated stock compositor."""
from __future__ import annotations
from contextlib import ExitStack, contextmanager
import json
import math
import os
from pathlib import Path
import shutil
import select
import hashlib
import subprocess as sp
import sys
import time

BASE=Path("/opt/ananta")
ROOT=Path("/tmp/mafu-g")
LAB=BASE/"laboratorio"
PRESET="""
hl.env("qsConfig","end4-pC")
hl.bind("Super_L", hl.dsp.exec_cmd("qs -c $qsConfig ipc call search toggle || true"), {release=true})
hl.bind("SUPER + Tab", hl.dsp.global("quickshell:overviewWorkspacesToggle"))
hl.bind("SUPER + V", hl.dsp.global("quickshell:overviewClipboardToggle"))
hl.bind("SUPER + V", hl.dsp.exec_cmd("qs -c $qsConfig ipc call TEST_ALIVE || true"))
hl.bind("SUPER + N", hl.dsp.global("quickshell:sidebarRightToggle"))
hl.bind("SUPER + Escape", hl.dsp.global("quickshell:settingsToggle"))
hl.bind("SUPER + SHIFT + S", hl.dsp.global("quickshell:regionScreenshot"))
hl.bind("SUPER + T", hl.dsp.global("fixture:terminal"), {description="Keep this terminal"})
"""


def isolated(installed=False):
    if (Path(__file__).resolve()!=BASE/"daily.py" or Path.cwd()!=ROOT or
        os.environ.get("XDG_RUNTIME_DIR")!=str(ROOT) or os.environ.get("HOME")!=str(ROOT/"home") or
        os.environ.get("WAYLAND_DISPLAY")!="wayland-1" or os.getuid()==0 or
        any(Path(p).exists() for p in ("/home","/run/user","/run/dbus","/dev/input","/dev/tty"))):
        raise RuntimeError("Ensaio diário fora do convidado.")
    if installed:
        [release]=(ROOT/"home/.local/share/ananta/hyprland/releases").iterdir()
        sys.path.insert(0,str(release/"laboratorio"))
    else:
        sys.path.insert(0,str(LAB))
    import daily_session
    return daily_session


def watcher(fault,login=False):
    daily=isolated(login)
    class SyntheticLogin(daily.SessionLock):
        # Real loginctl and ext-session-lock with a private login1 stand-in.
        # The disposable surface disappears automatically, without PAM.
        def __init__(self,env):
            super().__init__(env)
            self.system["DBUS_SYSTEM_BUS_ADDRESS"]=env["DBUS_SESSION_BUS_ADDRESS"]
        def spawn_locker(self):
            env=dict(self.env,ANANTA_GUEST="1",MAFU_NESTED="1")
            with (ROOT/"test-lock.log").open("ab") as log:
                return sp.Popen(["qs","-n","-p",str(BASE/"TestLock.qml")],env=env,
                                stdin=sp.DEVNULL,stdout=log,stderr=log)
    daily.SessionLock=SyntheticLogin
    def launch(env,name):
        # A deterministic startup failure after the previous owner has exited.
        command=["/usr/bin/false"] if fault and name==daily.NAME else [daily.QS,"-n","-c",name]
        with (ROOT/(name+".log")).open("ab") as log:
            return sp.Popen(command,env=env,cwd=env["HOME"],stdin=sp.DEVNULL,
                            stdout=log,stderr=log,start_new_session=True)
    daily.ui_process=launch
    daily.Handoff(os.environ,login=login).watch()


def clipboard_roundtrip(g,env,output):
    # The synthetic login in this namespace has its own Wayland selection.
    daily=isolated()
    session=daily.desktop_env(env)
    # Stand-in for the Quickshell process that spawns the real clipboard agent
    # in production: publishes its own PID as a Quickshell IPC instance and
    # keeps the reader as its child, so holder authentication is exercised.
    fake_qs=ROOT/"clipboard-fake-qs"
    state=ROOT/"clipboard-fake-qs.pid"
    config=str(ROOT/"clipboard-fake-qs-config"/"shell.qml")
    fake_qs.write_text("\n".join([
        "#!/usr/bin/python3",
        "import json,os,subprocess,sys",
        "STATE="+repr(str(state)),"CONFIG="+repr(config),
        "if sys.argv[1:]==['list','--all','--json']:",
        "    try: pid=int(open(STATE).read())",
        "    except Exception: pid=0",
        "    print(json.dumps([{'pid':pid,'config_path':CONFIG}])); sys.exit(0)",
        "open(STATE,'w').write(str(os.getpid()))",
        "child=subprocess.Popen(sys.argv[1:])",
        "try: code=child.wait()",
        "except BaseException:",
        "    child.terminate(); code=child.wait()",
        "sys.exit(code)",
    ])+"\n")
    fake_qs.chmod(0o700)
    session["ANANTA_QS"]=str(fake_qs)
    @contextmanager
    def reader(expected_exit=0):
        pending=bytearray()
        helper=sp.Popen([str(fake_qs),"python3","-B",str(LAB/"clipboard.py"),"--images"],env=session,
                        stdin=sp.PIPE,stdout=sp.PIPE,bufsize=0)
        def read(event, *, exact=False):
            deadline=time.monotonic()+8
            while time.monotonic()<deadline:
                if b"\n" not in pending:
                    if not select.select([helper.stdout],[],[],.3)[0]: continue
                    data=os.read(helper.stdout.fileno(),65536)
                    g.require(data and len(pending)<1024*1024,"Leitor encerrado ou resposta inválida.")
                    pending.extend(data)
                    continue
                row,_,tail=pending.partition(b"\n")
                pending[:]=tail
                result=json.loads(row)
                if result["event"]==event: return result
                g.require(not exact,"Item inesperado após bloquear a tela.")
                g.require(result["event"] not in ("failed","invalid","too-large"),
                          "Leitor da seleção falhou: "+result["event"])
            raise RuntimeError("Leitor sem resposta: "+event)
        try:
            helper.stdin.write(b"resume\n")
            yield helper.stdin.write, read, helper
        finally:
            helper.stdin.close()
            try: helper.wait(timeout=4)
            except sp.TimeoutExpired: helper.kill();helper.wait()
            helper.stdout.close()
        g.require(helper.returncode==expected_exit,f"Saída inesperada do leitor: {helper.returncode}.")
    with reader() as (send,read,_):
        g.require(read("resumed")["volatile"],"A memória da sessão não foi aberta.")
        def text():
            sp.run(["wl-copy","--type","text/plain;charset=utf-8"],input="Ananta • çã".encode(),
                   stdout=sp.DEVNULL,stderr=sp.DEVNULL,check=True,env=session,timeout=3)
            result=read("text")
            g.require(result["text"]=="Ananta • çã","Texto divergente.")
            return result["token"]
        def png():
            return sp.check_output(["wl-paste","--no-newline","--type","image/png"],env=session,timeout=3)
        send(b"listen 1\n")
        g.require(read("ready")["images"],"Prévia de imagem não habilitada no ensaio.")
        text()
        pic=sp.run(["python3","-B",str(LAB/"screenshot.py"),output,"--destination","copy",
                    "--region","20","84","320","176"],env=session,timeout=14,stdout=sp.PIPE)
        result=json.loads(pic.stdout)
        g.require(not pic.returncode and result["copied"] and not result["path"],
                  "Captura sem confirmação: "+result["reason"])
        image=read("image")
        original=png()
        g.require((image["width"],image["height"])==(320,176) and
                  image["preview"].startswith("data:image/webp;base64,") and
                  image["key"]==hashlib.sha256(original).hexdigest(),"Miniatura ou PNG incorreto.")
        token=text()
        send(("copy "+image["key"]+"\n").encode())
        g.require(read("copied")["ok"] and png()==original,"A imagem perdeu dados na restauração.")
        now=int(time.time()*1000)
        send(("keep "+json.dumps([[[token,now,True],[image["token"],now,False]],True])+"\n").encode())
    with reader() as (send,read,_):
        line=read("text")
        restored=read("image")
        g.require(line["saved"] and line["pinned"] and line["text"]=="Ananta • çã" and
                  restored["key"]==image["key"] and read("resumed")["paused"],"Histórico perdido ao reiniciar.")
        send(("copy "+image["key"]+"\n").encode())
        g.require(read("copied")["ok"] and png()==original,"O PNG restaurado mudou.")
    print("[ok] Texto, favorito, pausa e imagem PNG original após reiniciar o leitor.")
    # No shell or reader needs to be present to revoke history on Hyprland.
    peer=daily.Connection(session)
    @contextmanager
    def locked():
        with sp.Popen(["qs","-n","-p",str(BASE/"TestLock.qml")],env=dict(session,MAFU_NESTED="1",ANANTA_GUEST="1"),
                      stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL) as locker:
            g.until("bloqueio externo",locker,lambda:peer.query("locked").get("locked") is True)
            yield
            g.require(locker.wait(timeout=8)==0,"Falha ao desbloquear o monitor virtual.")
    with locked():
        pass
    with reader(75) as (send,read,active):
        state=read("resumed",exact=True)
        g.require(not state["paused"] and state["volatile"],"O bloqueio externo não limpou o histórico.")
        print("[ok] Bloqueio externo do Hyprland com o leitor desligado apagou o histórico.")
        send(b"listen 2\n")
        read("ready")
        token=text()
        send(("keep "+json.dumps([[[token,int(time.time()*1000),True]],False])+"\n").encode())
        # A second lock must revoke the running reader, deny access to a
        # replacement and only let the shell start listening after unlock.
        with ExitStack() as reader_during_lock:
            with locked():
                g.require(active.wait(timeout=1.5)==75,"O leitor ativo não parou no bloqueio.")
                _,locked_read,waiting=reader_during_lock.enter_context(reader(75))
                locked_read("locked",exact=True)
                g.require(peer.query("locked").get("locked") is True,"Leitura tardia do bloqueio.")
            g.require(waiting.wait(timeout=3)==75,"O leitor não foi liberado após desbloquear.")
    with reader() as (send,read,_):
        g.require(read("resumed",exact=True)["volatile"],"O favorito sobreviveu ao segundo bloqueio.")
        send(b"listen 3\n")
        read("ready")
        text()
    with reader() as (send,read,active):
        read("resumed")
        # A concurrent reader must be refused without disturbing the active
        # one; only the holder's own lock signal or an explicit forget ends it.
        with reader(1) as (_,_,second):
            g.require(second.wait(timeout=4)==1,"O leitor concorrente foi aceito.")
        send(b"listen 4\n")
        read("ready")
        text()
    sp.run([str(fake_qs),"python3","-B",str(LAB/"clipboard.py"),"--clear-session"],env=session,check=True,timeout=4)
    print("[ok] Bloqueio com leitor ativo, recusa durante o bloqueio, favoritos apagados e nova cópia após desbloquear.")


def check_thumbnail(g, pixels, left=503):
    """The default 1080p settings panel has a 221×136 tile at (503,443)."""
    def color(x, y):
        offset = ((443 + y) * 1920 + left + x) * 3
        return tuple(pixels[offset:offset+3])

    def distance(a, b):
        return max(abs(x-y) for x, y in zip(a, b))

    # A solid placeholder with an intact outline is also a regression.
    samples = {color(x, y) for x in range(30, 191, 3) for y in range(18, 88, 3)}
    g.require(len(samples) > 110, "A miniatura do papel de parede ficou em branco.")
    for corner in range(4):
        def pixel(x, y):
            return color(220-x if corner & 1 else x, 135-y if corner & 2 else y)

        border, gap, outside = pixel(1, 19), pixel(4, 19), pixel(0, 0)
        g.require(distance(border, gap) > 48, "Falta a borda da imagem selecionada.")
        for x in range(20):
            for y in range(20):
                # Sample away from antialiased edges at insets 0, 3 and 5.
                inset = 20 - math.hypot(19.5-x, 19.5-y)
                if 1.1 < inset < 2:
                    expected = border
                elif 3.65 < inset < 4.35:
                    expected = gap
                elif inset < -1:
                    expected = outside
                else:
                    continue
                g.require(distance(pixel(x, y), expected) <= 24,
                          f"Miniatura fora da curva no canto {corner + 1}, pixel {x},{y}.")


def run(g,stack,instance,output,hypr):
    daily=isolated()
    # The Wayland peer and DBus here are real, but private. Only this child
    # receives the normal desktop environment, entirely inside the namespace.
    env={k:v for k,v in os.environ.items() if not k.startswith(("MAFU_","ANANTA_","JAY_"))}
    env.update(XDG_SESSION_ID="c999",DBUS_SYSTEM_BUS_ADDRESS=env["DBUS_SESSION_BUS_ADDRESS"])
    # loginctl verifies sd_booted() before it will connect to any bus.
    Path("/run/systemd/system").mkdir(parents=True,exist_ok=True)
    login=g.launch(stack,"login1",["python3","-IB",str(BASE/"login1.py")],env=env)
    def login_check(method,*args):
        return sp.check_output(["busctl","--system","--auto-start=no","--no-pager","call","org.freedesktop.login1",
               "/org/freedesktop/login1","org.freedesktop.login1.Manager",method,*args],env=env,timeout=2).strip()
    def has_login():
        return sp.run(["busctl","--system","--auto-start=no","--no-pager","call","org.freedesktop.login1",
                  "/org/freedesktop/login1","org.freedesktop.login1.Manager","GetSession","s","c999"],
                  stdout=sp.DEVNULL,stderr=sp.DEVNULL,env=env,timeout=2).returncode==0
    g.until("serviço simulado do login1",login,has_login)
    startup=ROOT/"config/hypr/hyprland/execs.lua"
    startup.parent.mkdir(parents=True,mode=0o700)
    initial_lua=(b'hl.on("hyprland.start", function ()\n'
                 b'    hl.exec_cmd("timeout 6s /usr/lib/kf6/pam_kwallet_init; exec qs -n -c end4-pC")\nend)\n')
    startup.write_bytes(initial_lua)
    config=ROOT/"config/quickshell"
    old=config/daily.OLD
    old.mkdir(mode=0o700,parents=True)
    shutil.copyfile(BASE/"Previous.qml",old/"shell.qml")
    # Avoid another render context for the disposable document. The real
    # Ananta process and both nested compositors keep accelerated rendering.
    client=g.launch(stack,"draft",["qs","-p",str(BASE/"Draft.qml")],
                    env=dict(os.environ,QT_QUICK_BACKEND="software"))
    def client_call(name):
        return g.ipc(BASE/"Draft.qml","client",name)
    g.until("rascunho",client,lambda:len(g.observe("clients"))==1)
    client_call("typeDraft")
    address=g.observe("clients")[0]["address"]
    def intact():
        return (client.poll() is None and hypr.poll() is None and
            client_call("draftIntact")=="true" and
            any(c["pid"]==client.pid and c["address"]==address for c in g.observe("clients")))
    g.require(intact(),"O cliente não confirmou o texto editável.")
    original=g.observe("binds")
    before=g.launch(stack,"old",["qs","-n","-c",daily.OLD])
    def restored():
        a,b=daily.owners(env)
        return bool(a and a==b and g.ipc(old,"search","toggle")=="previous")
    g.until("serviços iniciais",before,restored)
    g.require(daily.owners(env)==(before.pid,before.pid),"Dono anterior divergente.")
    print("[ok] Um app com rascunho e um QS anterior com notificação, SNI e atalhos no monitor privado.")

    def launch(name,fault=False):
        return g.launch(stack,name,["/usr/bin/python3","-ISBu",str(BASE/"daily.py"),
                                  "fail" if fault else "login" if name=="login" else "watch"],env=env)
    def current():
        return g.ipc(config/daily.NAME,"handoff","status")
    def ok():
        try: return json.loads(current()).get("ready") is True
        except ValueError: return False
    def state():
        try: return json.loads(g.ipc(config/daily.NAME,"shell","estado"))
        except ValueError: return {}
    def dispatch(name):
        sp.run(["hyprctl","dispatch",'hl.dsp.global("quickshell:'+name+'")'],
               stdout=sp.DEVNULL,check=True,timeout=2)
    def step(name,page):
        dispatch(name)
        g.until(name,supervisor,lambda:state().get("page")==page)
    def close():
        g.ipc(config/daily.NAME,"shell","fechar")
        g.until("overlay fechado",supervisor,lambda:state().get("page")=="")
        time.sleep(.24)
    def switched():
        try:
            return ok() and daily.control(env,"estado")=="pronta"
        except OSError:
            return False
    def selector(name):
        g.require(sp.check_output(["hyprctl","eval",'assert(os.getenv("qsConfig")=="'+name+'")'],
                  timeout=2).strip()==b"ok","Seletor divergente.")
    def settings(op,initial=None,border=0):
        session=daily.desktop_env(env)
        events=list(ROOT.glob("ananta-daily-*/events"))
        if events or op=="save":
            [active]=events
            session["ANANTA_DAILY_EVENTS"]=str(active)
        else:
            session.pop("ANANTA_DAILY",None)
        payload={"op":op,"connector":output}
        if initial:
            payload.update(revision=initial["revision"],values=dict(initial["values"],theme_border_width=border))
        result=sp.run(["python3","-ISB",str(LAB/"adapters/hyprland/settings.py"),json.dumps(payload)],
                      env=session,stdout=sp.PIPE,timeout=4)
        reply=json.loads(result.stdout)
        g.require(reply["ok"] and result.returncode==0,"Erro do editor: "+reply.get("error",""))
        return reply
    def clean():
        selector(daily.OLD)
        g.require(intact() and restored() and original==g.observe("binds"),"App, serviços ou atalhos alterados.")
        g.require(not os.path.lexists(config/daily.NAME),"O alias ficou para trás.")
        g.require(not sp.check_output(["hyprctl","configerrors"],timeout=3).strip(),"Erro do compositor.")
    try:
        peer=daily.Connection(daily.desktop_env(env))
        g.require(peer.query("locked").get("locked") is False,"Estado inicial do compositor incorreto.")
        baseline=settings("read")["values"]["theme_border_width"]
        one,two,other=[v for v in (2,3,4,5,6) if v!=baseline][:3]
        failed=launch("intentional",True)
        g.require(failed.wait(timeout=17)!=0 and before.wait(timeout=1)==0,"Falha de inicialização não exercitada.")
        clean()
        print("[ok] Falha provocada depois de soltar os serviços. O QS anterior voltou sozinho.")
        supervisor=launch("supervisor")
        g.until("troca para a Ananta",supervisor,switched,21)
        selector(daily.NAME)
        status=json.loads(current())
        g.require(status["tray"] and status["notices"] and daily.owners(env)==(status["pid"],)*2,
                  "A Ananta não recebeu ambos os serviços.")
        g.require(intact() and original==g.observe("binds"),"A troca afetou o rascunho ou os binds.")
        g.until("editor do Hyprland pronto",supervisor,lambda:json.loads(current()).get("settings"),7)
        g.until("ícone SNI do cliente",supervisor,lambda:json.loads(current()).get("trayCount")==1,5)
        # Exercise the gap before onColorsChanged schedules a new profile save.
        # "versao" checks the same guard as "voltar" without exiting the UI.
        g.until("perfil inicial salvo",supervisor,lambda:json.loads(current())["busy"] is False,8)
        g.ipc(config/daily.NAME,"cores","atualizar")
        reply=daily.control(env,"versao")
        palette=json.loads(g.ipc(config/daily.NAME,"cores","estado"))
        g.require(palette["wallpaper"] and (reply=="ocupada" or not palette["busy"]),
                  "A troca foi liberada enquanto a paleta ainda podia agendar uma gravação.")
        g.until("paleta e perfil salvos",supervisor,lambda:json.loads(current())["busy"] is False,8)
        g.require(daily.control(env,"versao")!="ocupada","A troca continuou bloqueada após salvar a paleta.")
        print("[ok] Troca de versão protegida durante o recálculo da paleta e a gravação do perfil.")
        g.shot("diario-barra",output)
        g.require(sp.run(["qs","-c",daily.NAME,"ipc","call","TEST_ALIVE"],env=env,timeout=3,
                         stdout=sp.DEVNULL).returncode==0,"O atalho abriria também o aplicativo de contingência.")
        print("[ok] Barra, editor nativo, atalhos e dois serviços da Ananta com a janela original ainda aberta.")
        sp.run(["hyprctl","eval",'hl.exec_cmd("qs -c $qsConfig ipc call search toggle")'],
               stdout=sp.DEVNULL,timeout=2,check=True)
        g.until("Super e busca",supervisor,lambda:state().get("page") in ("menu","search"))
        g.shot("diario-menu",output)
        close()
        sp.run(["gdbus","call","--session","--dest","org.freedesktop.Notifications",
                "--object-path","/org/freedesktop/Notifications","--method","org.freedesktop.Notifications.Notify",
                "Ananta","0","","Chegou uma notificação","Tudo pronto para continuar.","[]","{}","5000"],
               check=True,timeout=3,stdout=sp.DEVNULL)
        g.until("notificação real no barramento isolado",supervisor,lambda:state().get("notices",{}).get("count")==1)
        step("sidebarRightToggle","notices")
        g.shot("diario-notificacoes",output)
        close()
        step("overviewWorkspacesToggle","menu")
        g.until("Super+Tab abre a visão de espaços",supervisor,lambda:state().get("menuView")=="SpaceLauncher")
        g.shot("diario-espacos",output)
        step("overviewWorkspacesToggle","")
        time.sleep(.3)
        step("overviewEmojiToggle","search")
        close()
        step("overviewClipboardToggle","clipboard")
        g.shot("diario-clipboard",output)
        close()
        step("regionScreenshot","region")
        close()
        dispatch("settingsToggle")
        g.until("ajustes",supervisor,lambda:state().get("expanded"))
        g.shot("diario-ajustes",output)
        check_thumbnail(g, g.frame(output))
        print("[ok] Miniatura preenchida e contorno preservado nos quatro cantos.")
        dispatch("settingsToggle")
        g.until("fechar ajustes",supervisor,lambda:state().get("expanded")==False)
        print("[ok] Super, Super+Tab, emojis, central D-Bus, bandeja SNI, Super+V, recorte e Ajustes.")
        sp.run(["hyprctl","reload"],stdout=sp.DEVNULL,check=True,timeout=3)
        g.until("seletor após recarregar o Lua",supervisor,lambda:
                sp.run(["hyprctl","eval",'assert(os.getenv("qsConfig")=="ananta-daily")'],
                       stdout=sp.DEVNULL,stderr=sp.DEVNULL,timeout=2).returncode==0,2)
        g.require(original==g.observe("binds") and intact(),"O reload alterou um atalho ou a janela.")
        print("[ok] Releitura da configuração Lua preservou a seleção e os atalhos.")
        # Use the same shell command as Ctrl+Super+R in the previous profile.
        first=status["pid"]
        sp.run(["hyprctl","eval",'hl.exec_cmd("qs -c $qsConfig kill; qs -c $qsConfig")'],
               check=True,timeout=2,stdout=sp.DEVNULL)
        g.until("reinício supervisionado por Ctrl+Super+R",supervisor,
                lambda:switched() and json.loads(current())["pid"]!=first,18)
        status=json.loads(current())
        g.require(intact() and original==g.observe("binds") and daily.owners(env)==(status["pid"],)*2,
                  "O reinício afetou apps, serviços ou atalhos.")
        print("[ok] Ctrl+Super+R reiniciou a interface preservando rascunho, bandeja e notificações.")
        g.until("SNI após reiniciar",supervisor,lambda:json.loads(current()).get("trayCount")==1)
        clipboard_roundtrip(g,env,output)
        duplicate=launch("duplicate")
        g.require(duplicate.wait(timeout=4)!=0 and json.loads(current())["pid"]==status["pid"],"Supervisor duplicado.")
        g.require(startup.read_bytes()==initial_lua,"O ensaio temporário modificou a entrada.")
        g.until("perfil salvo após reiniciar a interface",supervisor,lambda:json.loads(current())["busy"] is False,8)
        sp.run([str(BASE/"ananta-hyprland"),"fixar"],env=env,check=True,timeout=7)
        g.require(b" _login || exec qs -n -c end4-pC" in startup.read_bytes(),
                  "O login não tem retorno ao end4.")
        # Let the actual Lua parser validate the edited fragment. The start
        # event already happened and the KWallet command is never executed.
        daily.Connection(daily.desktop_env(env)).apply("assert(loadfile('"+str(startup)+"'))")
        original_settings=settings("read")
        changed=settings("save",original_settings,one)
        changed=settings("save",changed,two)
        g.require(settings("read")["values"]["theme_border_width"]==two,"As edições nativas não foram aplicadas.")
        dispatch("lock")
        g.until("pedido de bloqueio → logind → privacidade",supervisor,lambda:json.loads(current())["locked"],4)
        g.until("ext-session-lock no Hyprland privado",supervisor,lambda:peer.query("locked").get("locked") is True)
        g.require(daily.control(env,"voltar")=="ocupada","Troca permitida em tela protegida.")
        g.until("desbloqueio no monitor de teste",supervisor,lambda:
                not json.loads(current())["locked"] and peer.query("locked")["locked"] is False)
        print("[ok] login1 simulado e bloqueio Wayland real confirmado no monitor virtual, sem PAM.")
        g.require(login_check("Held")==b"b true","A espera de suspensão não foi armada.")
        login_check("SimulateSleep","b","true")
        g.until("o compositor confirmou o bloqueio antes de liberar a espera",supervisor,lambda:
                login_check("Held")==b"b false" and peer.query("locked")["locked"] is True)
        login_check("SimulateSleep","b","false")
        g.until("rearmar espera no retorno",supervisor,lambda:login_check("Held")==b"b true")
        g.until("estado inativo",supervisor,lambda:not json.loads(current())["busy"] and not peer.query("locked")["locked"])
        print("[ok] Preparação de suspensão simulada. O descritor foi liberado após o bloqueio e rearmado ao voltar.")
        g.require(daily.control(env,"voltar")=="end4" and supervisor.wait(timeout=4)==0,"Retorno não confirmado.")
        clean()
        g.require(login_check("Held")==b"b false","A espera de suspensão ficou retida.")
        g.require(settings("read")["values"]["theme_border_width"]==baseline,"O valor inicial não voltou.")
        print("[ok] Duas alterações do editor restituídas ao retornar. Preferências continuam salvas.")
        g.require(not (ROOT/"state/ananta/editor").exists() and not (ROOT/"state/jay-preview").exists(),"Perfil do editor alterado.")
        print("[ok] Volta explícita. Mesmos PIDs, janela, texto e pilha de desfazer. Perfil do Jay intacto.")
        supervisor=launch("crash")
        g.until("nova entrada",supervisor,switched,21)
        pid=json.loads(current())["pid"]
        g.require(pid not in (client.pid,hypr.pid) and daily.owners(env)==(pid,pid),"UI isolada divergente.")
        initial=settings("read")
        g.require(initial["values"]["theme_border_width"]==baseline,"O teste reaplicou valores sem pedido.")
        settings("save",initial,one)
        daily.Connection(daily.desktop_env(env)).apply('hl.config({["general.border_size"]='+str(other)+'})')
        os.kill(pid,9)
        g.require(supervisor.wait(timeout=15)!=0,"Falha da interface não exercitada.")
        clean()
        g.require(settings("read")["values"]["theme_border_width"]==other,"Uma mudança externa foi perdida.")
        print("[ok] Queda simulada da interface. O QS anterior retomou serviços e atalhos, rascunho intacto.")
        client_call("done")
        g.require(client.wait(timeout=3)==0,"Erro no cliente.")
        # Start the installed copy with a clean QS slate, as at a new login.
        old_pid=daily.owners(env)[0]
        g.require(old_pid and restored() and old_pid!=hypr.pid,"Perfil anterior divergente.")
        sp.run(["qs","kill","--pid",str(old_pid)],env=env,check=True,timeout=3,stdout=sp.DEVNULL)
        g.until("serviços vazios",hypr,lambda:daily.owners(env)==(None,None))
        supervisor=launch("login")
        g.until("entrada pela versão instalada",supervisor,switched,18)
        g.until("último valor salvo no login",supervisor,
                lambda: json.loads(current()).get("settings") and settings("read")["values"]["theme_border_width"]==one)
        g.until("perfil aplicado e gravações concluídas",supervisor,
                lambda: json.loads(current()).get("busy") is False,8)
        g.require(daily.control(env,"voltar")=="end4" and supervisor.wait(timeout=4)==0,"Retorno do login.")
        g.require(settings("read")["values"]["theme_border_width"]==other and restored(),"O perfil invadiu o retorno.")
        sp.run([str(BASE/"ananta-hyprland"),"desfazer"],env=env,check=True,timeout=5)
        g.require(startup.read_bytes()==initial_lua,"A entrada anterior não foi restaurada.")
        print("[ok] Cópia fixa, login com perfil salvo e retorno. Lua original idêntico, KWallet preservado.")
        log=(ROOT/(daily.NAME+".log")).read_text(errors="replace")
        for error in ("TypeError","ReferenceError","Binding loop","Cannot assign","Could not load","QML IpcHandler",
                      "Unable to assign","is not a function","is not defined","Failed to load configuration"):
            if error in log:
                raise RuntimeError("Erro de runtime: "+error)
    except Exception:
        print("Amostra da UI de teste:",current())
        for name in ("login1","test-lock","draft","old","intentional","supervisor","crash","login",daily.OLD,daily.NAME):
            path=ROOT/(name+".log")
            if path.is_file():
                print(name,path.read_text(errors="replace")[-1200:])
        raise


if __name__=="__main__":
    watcher(sys.argv[1:]==["fail"],sys.argv[1:]==["login"])
