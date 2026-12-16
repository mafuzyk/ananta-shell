"""Desktop preview: genuine Quickshell switchers on a simulated Unix peer."""
import json
import os
from pathlib import Path
import select
import socket
import struct
import time

from validar_observador import fixture,check,REPLIES


def run():
    if (os.getuid()==0 or os.getenv("ANANTA_HYPRLAND_OFFSCREEN")!="1" or
            any(Path(p).exists() for p in ("/dev/dri","/dev/input","/dev/kfd","/dev/fb0"))):
        raise RuntimeError("Require an isolated software-only service")
    clients=[dict(REPLIES[b"j/clients"][0],title="Mesmo título",address="0x123"+suffix,
                  pid=111,stableId="slot"+suffix,focusHistoryID=rank)
             for suffix,rank in zip("abc",(0,2,1))]
    # Like stock Hyprland, openwindow omits PID and mapped/hidden flags.
    # The second client is present on the first read. For the third, the
    # first response is still the previous list (an in-flight read).
    replies={**REPLIES,b"j/clients":clients[:1],b"j/activewindow":clients[0]}
    with fixture("windows") as (root,paths,servers,child,stack):
        start=time.monotonic()
        watchers={}
        stream=None
        steps=[]
        reader=None
        markers=[]
        reconciled=False
        refreshes=0
        expected=["c","c","a","a","b"]
        log=root/"qs.log"
        def event(name,suffix):
            stream.sendall(f"{name}>>123{suffix}\n".encode())
        try:
            while child.poll() is None and time.monotonic()-start<10:
                output=log.read_text(errors="replace")
                for tag in ("WINDOW_SINGLE","WINDOW_PAIR","WINDOW_MODEL","WINDOW_RESET","WINDOW_CLOSE","WINDOW_WITHDRAW"):
                    if tag not in output or tag in markers:
                        continue
                    markers.append(tag)
                    if tag=="WINDOW_SINGLE":
                        replies[b"j/clients"]=clients[:2]
                        stream.sendall("openwindow>>123b,1,org.Fixture,Mesmo título\n".encode())
                    elif tag=="WINDOW_PAIR":
                        check(refreshes==1,"expected one successful openwindow reconciliation")
                        stream.sendall("openwindow>>123c,1,org.Fixture,Mesmo título\n".encode())
                    elif tag in ("WINDOW_MODEL","WINDOW_RESET"):
                        event("activewindowv2","a")
                    elif tag=="WINDOW_CLOSE":
                        check(len(steps)==4,"unexpected close")
                        clients.pop()
                        event("closewindow","c")
                    else:
                        check(len(steps)==5,"unexpected withdrawal")
                        paths[1].rename(paths[1].with_name("retired"))
                for server in select.select(servers,[],[],.015)[0]:
                    route=servers.index(server)
                    conn=stack.enter_context(server.accept()[0])
                    conn.settimeout(.5)
                    pid,uid,_=struct.unpack("3i",conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
                    check(uid==os.getuid(),"unexpected UID")
                    if pid==child.pid:
                        check(reader and watchers[reader]==[0,1,2],"module ran before identity")
                        if route==0:
                            conn.close()
                            continue
                        if route==1:
                            check(stream is None,"multiple event streams")
                            stream=conn
                            continue
                    request=conn.recv(4096)
                    if pid!=child.pid and not request:
                        if reader is None:
                            reader=pid
                        watchers.setdefault(pid,[]).append(route)
                        continue
                    check(route==2 and pid!=reader,"unexpected route")
                    if pid!=child.pid:
                        check(watchers[pid]==[0,1,2],"unverified helper")
                    if request in replies:
                        if pid==child.pid and request==b"j/clients" and "WINDOW_SINGLE" in markers and not steps:
                            refreshes+=1
                            if refreshes==3:
                                replies[b"j/clients"]=clients
                        if pid==child.pid and request==b"j/clients" and len(steps)==4:
                            reconciled=True
                        conn.sendall(json.dumps(replies[request]).encode())
                        conn.close()
                        continue
                    check(pid!=child.pid and request.startswith(b"/eval for _,w in ipairs(hl.get_windows())"),
                          "unexpected operation")
                    key=expected[len(steps)]
                    check(f'w.address=="0x123{key}"'.encode() in request and b"w.pid==111 " in request and
                          b"Mesmo" not in request and b"Fixture" not in request and request.count(b"hl.dispatch(")==1,
                          "incorrect selector")
                    steps.append(key)
                    if len(steps)==2:
                        replies[b"j/activewindow"]=clients[2]
                        event("activewindowv2","c")
                    elif len(steps)==3:
                        continue  # No reply at all. Never resend to guess what happened.
                    elif len(steps)==4:
                        replies[b"j/activewindow"]=clients[0]  # Lost event; Qt must not claim focus.
                    elif len(steps)==5:
                        clients.pop()
                        event("closewindow","b")
                    conn.sendall(b"ok")
                    conn.close()
        finally:
            output=log.read_text(errors="replace")
            if (child.returncode or "WINDOWS_OK" not in output or "WINDOW_STYLES_OK" not in output or
                any(word in output for word in ("WINDOW_FAILURE","TypeError","ReferenceError","Binding loop",
                    "Unable to assign","Cannot assign","Failed to load configuration","is not a function"))):
                print(output[-3300:])
                raise RuntimeError("switcher proof failed: "+str((steps,markers,reconciled)))
        check(refreshes==3,"expected one read for b and two for c, without polling")
        check(steps==expected and len(markers)==6 and reconciled and len(watchers)==6,"incomplete proof")
        print("[ok] Janelas: openwindow, releitura imediata e nova tentativa após resposta antiga, duas teclas opt-in, desativação/recarga, 5 estilos, homônimos, MRU, seleção Qt nos dois sentidos, cancelar, clique, "
              "Alt solto, ACK falso, timeout, evento perdido, fechamento e retirada do IPC. Somente simulado.")


if __name__=="__main__":
    run()
