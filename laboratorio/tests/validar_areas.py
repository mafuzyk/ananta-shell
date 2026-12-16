"""Real QML buttons and pinned helper, private simulated compositor only."""
import json
import os
import select
import socket
import struct
import time

from validar_observador import fixture,check,REPLIES as OBSERVER_REPLIES


def run(address_only=False):
    named=None if address_only else -1302
    entries=OBSERVER_REPLIES[b"j/workspaces"]
    numbered=dict(entries[0],address="1",type="normal")
    other=dict(entries[1],id=named)
    if address_only:
        del other["id"]
        other.update(address="escrita",type="normal")
    replies={**OBSERVER_REPLIES,b"j/workspaces":[numbered,other]}
    with fixture("spaces") as (root,paths,servers,child,stack):
        start=time.monotonic()
        watchers={}
        stream=None
        steps=[]
        reader=None
        active=0
        reconciled=False
        retired=False
        try:
            while child.poll() is None and time.monotonic()-start<8:
                for server in select.select(servers,[],[],.025)[0]:
                    route=servers.index(server)
                    conn=stack.enter_context(server.accept()[0])
                    conn.settimeout(.5)
                    pid,uid,_=struct.unpack("3i",conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
                    check(uid==os.getuid(),"unexpected UID")
                    if pid==child.pid:
                        check(reader and watchers[reader]==[0,1,2],"native module ran before identity check")
                        if route==0:
                            conn.close()
                            continue
                        if route==1:
                            check(stream is None,"multiple event streams")
                            stream=conn
                            continue
                    request=conn.recv(2048)
                    if pid!=child.pid and not request:
                        if reader is None:
                            reader=pid
                        watchers.setdefault(pid,[]).append(route)
                        continue
                    check(route==2 and pid!=reader,"unexpected route")
                    if pid!=child.pid:
                        check(watchers[pid]==[0,1,2],"unverified action")
                        if request==b"j/status" and len(steps)==4:
                            paths[1].rename(paths[1].with_name("retired"))
                            retired=True
                            continue
                    if request in replies:
                        if pid==child.pid and request==b"j/monitors" and len(steps)==2:
                            reconciled=True
                        response=replies[request]
                        if request==b"j/monitors":
                            response=[dict(response[0],activeWorkspace=replies[b"j/workspaces"][active])]
                        conn.sendall(json.dumps(response).encode())
                        conn.close()
                        continue
                    check(pid!=child.pid and request.startswith(b"/eval for _,w in ipairs(hl.get_workspaces())"),
                          "unexpected operation")
                    target=0 if len(steps)==2 else 1
                    wid=replies[b"j/workspaces"][target].get("id")
                    literal="nil" if wid is None else str(wid)
                    check(f"w.id=={literal} ".encode() in request and b"w.monitor.id==0 " in request
                          and b"escrita" not in request and request.count(b"hl.dispatch(")==1,
                          "incorrect selector")
                    steps.append(wid)
                    if len(steps)==4:
                        continue  # No reply at all. Not permission to repeat the change.
                    if len(steps) in (2,3):
                        active=target
                        name=replies[b"j/workspaces"][active]["name"]
                        # Drop the first successful event. Read-after-write must
                        # update the button without dispatching a second command.
                        if len(steps)==3:
                            stream.sendall(f"workspacev2>>{wid},{name}\n".encode())
                    conn.sendall(b"ok")
                    conn.close()
        finally:
            output=(root/"qs.log").read_text(errors="replace")
            if (child.returncode or "AREAS_OK" not in output or any(word in output for word in
                    ("AREA_FAILURE","TypeError","ReferenceError","Binding loop","Unable to assign","Cannot assign"))):
                print(output[-2400:])
                raise RuntimeError("workspace proof failed: "+str((steps,retired)))
        check(steps==[named,named,1,named] and retired and reconciled and len(watchers)==6,"unexpected route count")
        print("[ok] Áreas", "por endereço" if address_only else "por id", "Qt software: 5 estilos, ID opaco, ACK negativo, botão nomeado, passo numérico, timeout e retirada.")


if __name__=="__main__":
    run()
    run(address_only=True)
