"""Application lifetime across real QML view replacement, private preview only.

No compositor, lock operation, personal .desktop files or login services.
The staged QML owner is a prototype, not the installed entry point.
"""
from contextlib import ExitStack, contextmanager
import hashlib
import json
import os
from pathlib import Path
import select
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

from portable_fixture import private_env

LAB=Path(__file__).resolve().parents[1]
FIX=LAB/"tests/rolling"
sys.path.insert(0,str(LAB.parent/"sessao"))
import instalar as release
import release_bundle as bundle


def check(ok,reason):
    if not ok:
        raise RuntimeError(reason)


def portion(filename,start,stop):
    src=(LAB/filename).read_text()
    check(src.count(start)==1,"ambiguous method boundary")
    fragment=src[src.index(start):src.index(stop,src.index(start))]
    return fragment


def stage(root,base):
    """Real manifest and release operations against a disposable prefix only."""
    tree=root/"source/laboratorio"
    tree.mkdir(parents=True)
    placeholder=root/"dummy/bin/jay"
    placeholder.parent.mkdir(parents=True)
    placeholder.write_text("# inert manifest input; never executed\n")
    store=root/"candidates"
    store.mkdir()
    (base/"releases").mkdir(parents=True)
    # LauncherSearch now depends on the local-file controller, even for an
    # inactive search. No file helper or real search folder is provided here.
    for name in ("Launcher.qml","RadialMenu.qml","LauncherSearch.qml","LocalFileSearch.qml","FileProvider.js",
                 "Calculate.js","SearchProviders.js","Looks.js","I18n.qml","Translations.js","release_bundle.py"):
        shutil.copyfile(LAB/name,tree/name)
    shutil.copyfile(FIX/"Owner.qml.in",tree/"shell.qml")
    (tree/"session.py").write_text("# no login in this test\n")
    resolver=portion("DesktopProfile.qml","    readonly property var entries: DesktopEntries.","    function setSlot(")
    dispatch=portion("DesktopTools.qml","    function action(key:","    Process {\n        id: koral")
    check("DesktopEntries.byId(key.slice(4))" in resolver and "choice.entry.execute()" in dispatch,
          "launcher route changed: review before running")
    runtime=(FIX/"DesktopRuntime.qml.in").read_text()
    for tag,part in (("// PRODUCTION_APP_RESOLVER",resolver),("// PRODUCTION_DISPATCH",dispatch)):
        check(runtime.count(tag)==1,"missing production route")
        runtime=runtime.replace(tag,part)
    (tree/"DesktopRuntime.qml").write_text(runtime)
    ring=(tree/"RadialMenu.qml").read_text()
    token=": ring.centerTitle\n"
    check(ring.count(token)==1,"review launcher label")
    # Dynamic folders loaded by Qt need an explicit singleton declaration.
    (tree/"qmldir").write_text("module AnantaFixture\nsingleton I18n 1.0 I18n.qml\n"
        "LocalFileSearch 1.0 LocalFileSearch.qml\nLauncherSearch 1.0 LauncherSearch.qml\nLauncher 1.0 Launcher.qml\nRadialMenu 1.0 RadialMenu.qml\nDesktopRuntime 1.0 DesktopRuntime.qml\n")
    catalog=(tree/"Translations.js").read_text()
    versions=[]
    for title in (None,"Pinned · B","Incompleta"):
        if title:
            alt=title=="Pinned · B"
            caption='ring.centerTitle+" · B"' if alt else json.dumps(title)
            (tree/"RadialMenu.qml").write_text(ring.replace(token,": "+caption+"\n"))
            (tree/"Translations.js").write_text(catalog.replace('"Favoritos": "Favorites"', '"Favoritos": "Pinned"')
                                                if alt else catalog)
        dest=root/"packing"
        with patch.object(release,"HERE",tree.parent/"sessao"):
            digest=release.stage(dest,placeholder)
        path=store/digest if title else base/"releases"/digest[:16]
        dest.rename(path)
        check(bundle.verify(path)==digest,"invalid staged bytes")
        versions.append(digest)
    a,b,c=versions
    check(len(set(versions))==3,"identical versions")
    original=base/"releases"/a[:16]
    (base/"current").symlink_to(original.relative_to(base))
    check(release.current(base)==a,"bad initial pin")
    for trial in (store/b,store/c):
        before,after=bundle.files(original),bundle.files(trial)
        check(before.keys()==after.keys() and {k for k in before if before[k]!=after[k]}==
              ({"laboratorio/RadialMenu.qml","laboratorio/Translations.js"} if trial==store/b else
               {"laboratorio/RadialMenu.qml"}),"unexpected UI changes")
    print("[pin] A/B/C:",*versions,flush=True)
    return original/"laboratorio",store,a,b,c


def environment(root):
    env=private_env(root)
    empty=root/"extra"
    empty.mkdir()
    env.update(XDG_DATA_DIRS=str(empty),XDG_CONFIG_DIRS=str(empty),XDG_CURRENT_DESKTOP="AnantaTest",
               ANANTA_ROLLING_FIXTURE="1",JAY_SHELL_SESSION="1",ANANTA_TEST_PARENT=str(os.getpid()),
               QT_QUICK_CONTROLS_STYLE="Basic")
    app=root/"scratch_client.py"
    shutil.copyfile(FIX/"scratch_client.py",app)
    folder=root/"data/applications"
    folder.mkdir()
    (folder/"local.ananta.Scratch.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=Rascunho\nTerminal=false\n"
        "DBusActivatable=false\nExec=/usr/bin/python3 -ISB "+str(app)+"\n")
    return env


@contextmanager
def offscreen(root,env,origin):
    with (root/"owner.log").open("ab") as log:
        qs=subprocess.Popen(["/usr/bin/qs","-n","-p",str(origin)],cwd=root,env=env,start_new_session=True,
                            stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
        try:
            yield qs
        finally:
            if qs.poll() is None:
                qs.terminate()  # Only the exact, still-owned child.
                qs.wait(timeout=3)


def run_case(root,stack):
    env=environment(root)
    runtime=root/"runtime"
    base=root/"prefix"
    origin,store,a,b,c=stage(root,base)
    prefs=root/"state/ananta/editor/shell.json"
    prefs.parent.mkdir()
    pin=b'{"language":"en","angle":19,"size":94}\n'
    prefs.write_bytes(pin)
    server=stack.enter_context(socket.socket(socket.AF_UNIX))
    server.bind(str(runtime/"draft.sock"))
    server.listen(1)
    server.settimeout(3)
    qs=stack.enter_context(offscreen(root,env,origin))
    qsfd=os.pidfd_open(qs.pid)
    stack.callback(os.close,qsfd)
    group=Path("/proc/self/cgroup").read_bytes()
    check(b"/ananta-test-" in group,"unexpected group")
    def live(pid,fd):
        check(not select.select([fd],[],[],0)[0] and Path(f"/proc/{pid}/cgroup").read_bytes()==group,
              "client retired or left the disposable test group")
    def call(target,method,*args,initial=False):
        live(qs.pid,qsfd)
        check(qs.poll() is None and Path(f"/proc/{qs.pid}/exe").samefile("/usr/bin/qs"),
              "unrelated QS pid")
        probe=subprocess.run(["/usr/bin/qs","ipc","--pid",str(qs.pid),"call",target,method,*args],
                             cwd=root,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE,text=True,timeout=2)
        if initial and probe.returncode:
            return ""
        check(probe.returncode==0,"private IPC failed: "+method+": "+probe.stderr[-200:])
        return probe.stdout.strip()
    def expect_view(label):
        end=time.monotonic()+4
        data=None
        while time.monotonic()<end:
            value=call("shell","estadoTeste",initial=True)
            data=json.loads(value) if value else {}
            if data.get("count",0)>1:
                raise RuntimeError("unexpected desktop entries; refusing launch")
            if data.get("label")==label and data.get("pid")==qs.pid and data.get("count")==1:
                check(data["healthy"]==(label!="Incompleta") and data["angle"]==19 and data["size"]==94,"unexpected health/prefs")
                return
            time.sleep(.07)
        raise RuntimeError("missing view "+label+" "+str(data))
    def status():
        return json.loads(call("ananta","versao"))
    def phase(expected,timeout):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            state=status()
            if state.get("phase")==expected:
                return state
            time.sleep(.16)
        raise RuntimeError("expected "+expected+", got "+str(state))
    expect_view("Favorites")
    check(status()["phase"]=="idle","not idle")
    result=call("shell","abrir")
    check(result=="requested","launcher rejected the synthetic entry: "+result)
    app=stack.enter_context(server.accept()[0])
    app.settimeout(2)
    pid,uid,_=struct.unpack("3i",app.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
    check(uid==os.getuid() and pid>1 and pid not in (os.getpid(),qs.pid),"untrusted draft peer")
    appfd=os.pidfd_open(pid)
    stack.callback(os.close,appfd)
    live(pid,appfd)
    check(Path(f"/proc/{pid}/exe").samefile("/usr/bin/python3") and
          Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")[-2]==os.fsencode(root/"scratch_client.py"),
          "unexpected client")
    # The launcher, not this test, creates the application. Do not move it
    # between groups: observe how DesktopEntry.execute() actually detached it.
    client_group=(os.getpgid(pid),os.getsid(pid))
    supervisor_group=(os.getpgrp(),os.getsid(0))
    owners=set()
    def check_groups():
        live(pid,appfd)
        check((os.getpgid(pid),os.getsid(pid))==client_group,"draft changed process group/session")
        live(qs.pid,qsfd)
        check((os.getpgid(qs.pid),os.getsid(qs.pid))==(qs.pid,qs.pid) and
              all(value not in {qs.pid,supervisor_group[i]} for i,value in enumerate(client_group)),
              "client not isolated from the POSIX group/session of the UI and supervisor")
    check_groups()
    owners.add(qs.pid)
    reader=stack.enter_context(app.makefile("rb"))
    content=""
    def draft(append="",*,ui=True):
        nonlocal content
        if ui:
            check_groups()
        else:
            check(qs.poll()==0 and select.select([qsfd],[],[],0)[0],"old owner not retired")
            live(pid,appfd)
            check((os.getpgid(pid),os.getsid(pid))==client_group,"client lifetime changed without UI")
        check(not select.select([server],[],[],0)[0],"second draft application")
        check(prefs.read_bytes()==pin,"changed preferences")
        if append:
            content+=append
        msg={"append":append} if append else "check"
        app.sendall(json.dumps(msg).encode()+b"\n")
        check(json.loads(reader.readline())==dict(pid=pid,chars=len(content),
              digest=hashlib.sha256(content.encode()).hexdigest()),"lost unsaved changes")
        # Count only within our verified, bounded test group, never enumerate the desktop.
        own=Path("/sys/fs/cgroup")/group.decode().split("::",1)[1].strip().lstrip("/")
        res=[]
        for name in (own/"cgroup.procs").read_text().split():
            try:
                if (Path("/proc")/name/"exe").samefile("/usr/bin/qs"):
                    res.append(int(name))
            except FileNotFoundError:
                pass
        check(res==([qs.pid] if ui else []),"unexpected QS instances in disposable group")
    draft("Rascunho sem salvar: "+os.urandom(8).hex())
    print("[ok] Launcher real → DesktopEntry → texto em memória; um QS e um cliente no mesmo cgroup.",flush=True)
    release.select_release(base,b,a,candidates=store)
    check(release.current(base)==b and release.previous(base,b)==a,"broken staged release")
    check(call("shell","corrida")=="checking","failed to start test race")
    interrupted=phase("blocked",1.8)
    check(interrupted["healthy"],"lost current health after blocked validation")
    expect_view("Favorites")
    draft()
    print("[ok] Escrita iniciada e terminada durante a verificação invalidou o pedido anterior.",flush=True)
    for op,expected in (("atualizar","Favorites"),("voltar","Pinned · B")):
        for guard in ("writing","locked","ambiguous","scale","capture"):
            check(call("shell","ocupacao",guard)=="busy","failed to simulate guard")
            check(call("ananta",op)=="blocked","unsafe swap during "+guard)
            check(call("shell","concluir")=="blocked","unsafe owner exit during "+guard)
        check(call("shell","ocupacao","idle")=="idle","guard did not clear")
        expect_view(expected)
        draft()
        if op=="voltar":
            release.select_release(base,a,b)
        check(call("ananta",op)=="checking","owner rejected "+op)
        target,prior=(b,a) if op=="atualizar" else (a,b)
        state=phase("ready",4)
        check(state["sha"]==target and state["rollback"]==prior and state["healthy"] and
              release.current(base)==target,"unconfirmed swap")
        expect_view("Pinned · B" if target==b else "Favorites")
        draft()
        draft(" · "+op)
    print("[ok] A→B→A: Rótulo do radial, SHA, IPC, PID, perfil, conteúdo e edição; 10 recusas.",flush=True)
    release.select_release(base,c,a,candidates=store)
    check(call("ananta","atualizar")=="checking","missing unhealthy candidate")
    expect_view("Incompleta")
    check(call("shell","ocupacao","locked")=="busy","missing rollback guard")
    pending=phase("rollback-deferred",11)
    check(not pending["healthy"] and pending["sha"]==a,"unhealthy UI advertised")
    draft()
    check(call("shell","ocupacao","idle")=="idle","rollback gate did not clear")
    restored=phase("restored",4)
    check(restored["sha"]==a and restored["healthy"],"rollback not confirmed")
    release.select_release(base,a,c)
    check(release.current(base)==a,"wrong final pin")
    expect_view("Favorites")
    draft(" · restaurado")
    print("[ok] C carregou sem saúde; restauração adiada no lock simulado e A validada após liberar.",flush=True)
    # Stronger than view replacement. Only this private fixture can leave a gap
    # in its IPC owner: it owns no compositor, real clients or lock protocol.
    def retire(text):
        check(call("shell","concluir")=="stopping","unsafe owner shutdown")
        check(qs.wait(timeout=3)==0,"QS did not exit cleanly")
        draft(text,ui=False)
    for target,prior,caption in ((b,a,"Pinned · B"),(a,b,"Favorites")):
        release.select_release(base,target,prior,candidates=store if target==b else None)
        selected=(base/"releases"/target[:16])
        def check_pin():
            check(release.current(base)==target and release.previous(base,target)==prior and
                  (base/"current").resolve(strict=True)==selected and bundle.verify(selected)==target,
                  "inconsistent disposable release")
        check_pin()
        check(status()["healthy"] and call("shell","ponte")==str(qs.pid),"unsafe previous UI")
        draft()
        retire(" · edição sem UI")
        check_pin()
        qs=stack.enter_context(offscreen(root,env,selected/"laboratorio"))
        check(qs.pid not in owners,"owner PID unexpectedly reused")
        owners.add(qs.pid)
        qsfd=os.pidfd_open(qs.pid)
        stack.callback(os.close,qsfd)
        expect_view(caption)
        state=status()
        check(state.get("healthy") and state.get("phase")=="idle" and
              call("shell","ponte")==str(qs.pid),"new owner failed IPC or readiness")
        check_pin()
        draft(" · "+caption)
    check(len(owners)==3 and release.current(base)==a,"wrong final UI")
    print("[ok] Prefixo A→B→A: 3 QS sucessivos, 0 nos intervalos; 10 recusas de saída. "
          "Cliente editável com mesmo pidfd/PGID/SID, grupo POSIX distinto, um cgroup.",flush=True)
    retire(" · fim do ensaio")
    app.sendall(b'"quit"\n')
    check(select.select([appfd],[],[],3)[0],"draft app still running")
    print("[ok] Cliente ainda respondeu após a saída do QS, antes de encerrar o cgroup.",flush=True)


def run():
    if (os.getuid()==0 or os.getenv("ANANTA_HYPRLAND_OFFSCREEN")!="1" or
            any(Path(p).exists() for p in ("/dev/dri","/dev/input","/dev/kfd","/dev/fb0"))):
        raise RuntimeError("Require an isolated software-only service")
    with tempfile.TemporaryDirectory(prefix="validar-jay-",dir="/tmp") as directory:
        root=Path(directory)
        try:
            with ExitStack() as stack:
                run_case(root,stack)
        except Exception:
            if (root/"owner.log").is_file():
                print((root/"owner.log").read_text(errors="replace")[-1450:])
            raise
        log=(root/"owner.log").read_text(errors="replace")
        for word in ("TypeError","ReferenceError","Unable to assign","Failed to load configuration",
                     "Cannot assign","Binding loop","is not a function","another handler is registered"):
            check(word not in log, log[-1700:])


if __name__=="__main__":
    run()
