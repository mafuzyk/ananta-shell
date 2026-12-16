"""One selected normal workspace in an already verified desktop, never a scan."""
import json
import os
from pathlib import Path
import re
import signal
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from settings import Connection, session_identity


def valid_address(addr,wid):
    # In 0.57 a numbered workspace uses its addressable name ("2"), not a
    # window pointer. Only accept the exact decimal form of the *same* ID.
    if not isinstance(addr,str):
        return False
    if not addr or (type(wid) is int and 0<wid<=2147483647 and addr==str(wid)):
        return True
    if addr.startswith("0x"):
        return bool(re.fullmatch(r"0x[0-9a-fA-F]{1,16}",addr) and int(addr,16))
    # Named workspaces have no numbered ID. The address is only ever
    # compared byte-for-byte against a live, normal workspace below.
    return (wid is None and len(addr)<=512 and not re.search(r"[\x00-\x1f\x7f]",addr)
            and not re.fullmatch(r"[-+]?[0-9]+",addr)
            and addr!="special" and not addr.startswith("special:"))


def valid(target):
    if not isinstance(target,dict) or set(target)!={"id","name","monitor","monitorID","address"}:
        return False
    wid,mid=target["id"],target["monitorID"]
    addr=target["address"]
    if not valid_address(addr,wid):
        return False
    identified=(wid is None and bool(addr)) or (type(wid) is int and (-2147483647<=wid<-99 or 1<=wid<=2147483647))
    return (identified
            and type(mid) is int and 0<=mid<=2147483647
            and all(isinstance(target[k],str) and 0<len(target[k])<=512 and "\0" not in target[k]
                    for k in ("name","monitor"))
            and target["name"]!="special" and not target["name"].startswith("special:"))


def is_lua_provider(peer):
    """Return True only when the compositor explicitly reports the Lua config provider."""
    try:
        status=peer.query("status")
    except (ValueError,RuntimeError,OSError):
        return False
    return isinstance(status,dict) and status.get("configProvider")=="lua"


def active(peer,target):
    """True / False for a live target, None for an obsolete or ambiguous one."""
    def same(row):
        return ((target["id"] is not None and row.get("id")==target["id"]) or
                (bool(target["address"]) and row.get("address")==target["address"]))
    items=[r for r in peer.query("workspaces") if same(r)]
    if len(items)!=1 or any(items[0].get(k)!=target[k] for k in ("name","monitorID","monitor")):
        return None
    row=items[0]
    if (row.get("type","normal")!="normal" or row.get("id")!=target["id"] or
            (target["id"] is None and not target["address"].startswith("0x") and row.get("type")!="normal")):
        return None
    if target["address"] and items[0].get("address")!=target["address"]:
        return None
    heads=[r for r in peer.query("monitors") if r.get("id")==target["monitorID"]
           or r.get("name")==target["monitor"]]
    if len(heads)!=1:
        return None
    monitor=heads[0]
    special=monitor.get("specialWorkspace",{})
    if (monitor.get("id")!=target["monitorID"] or monitor.get("name")!=target["monitor"] or
            monitor.get("disabled") or special.get("id",0)!=0 or special.get("name") or
            special.get("address") or special.get("type")):
        return None
    current=monitor.get("activeWorkspace",{})
    if not current.get("name") or (type(current.get("id")) is not int and not current.get("address")):
        return None
    if not same(current):
        return False if current.get("name")!=target["name"] else None
    if (current["name"]!=target["name"] or current.get("type","normal")!="normal" or
            ("id" in current and current["id"]!=target["id"]) or
            (current.get("address") and target["address"] and current["address"]!=target["address"])):
        return None
    return True


def focus(peer,target):
    if not valid(target):
        return False
    return drive(peer,target,active,dispatch,dispatch_standard)=="confirmed"


def dispatch(peer,target):
    # Re-resolve inside the compositor. An absent target must not implicitly
    # create a workspace. Compare bytes, not selector syntax: this supports
    # named workspaces whose Lua ID is nil. No names enter the source or argv.
    name="".join("\\%03d"%b for b in target["name"].encode())
    wid=target["id"]
    if wid is None:
        same_id="w.id==nil"
        if not target["address"].startswith("0x"):
            address="".join("\\%03d"%b for b in target["address"].encode())
            same_id+=f' and w.addressable_name=="{address}"'
    elif wid>0:
        same_id=f"w.id=={wid}"
    else:
        same_id=f"(w.id=={wid} or w.id==nil)"
    peer.apply("for _,w in ipairs(hl.get_workspaces()) do "
               f'if {same_id} and w.name=="{name}" and not w.special and not w.visible '
               f'and w.monitor and w.monitor.id=={target["monitorID"]} then '
               "hl.dispatch(hl.dsp.focus({workspace=w})) break end end")


def dispatch_standard(peer,target):
    """Standard Hyprland IPC dispatch for non-Lua compositors."""
    wid=target["id"]
    if type(wid) is int and wid>0:
        command=f"dispatch workspace {wid}"
    else:
        name=target["name"]
        if re.search(r"[\x00-\x1f\x7f]",name):
            raise ValueError("unsafe-workspace-name")
        command=f"dispatch workspace name:{name}"
    reply=peer.call(command)
    if isinstance(reply,str) and reply.strip()!="ok":
        raise RuntimeError("dispatch-failed")


def drive(peer,target,read,send,send_standard=None):
    """Read back the same live target. Repeat only reads, never the action."""
    lua=is_lua_provider(peer)
    if not lua and send_standard is None:
        return "provider"
    current=read(peer,target)
    if current is not False:
        return "confirmed" if current else "target-before"
    (send if lua else send_standard)(peer,target)
    for delay in (0,.03,.08):
        if delay:
            time.sleep(delay)
        current=read(peer,target)
        if current is not False:
            return "confirmed" if current else "target-after"
    return "readback"


def result(data,check,run):
    """Validate the pinned endpoint before invoking any one-shot operation."""
    if (not isinstance(data,dict) or set(data)!={"target","stamp"}
            or not isinstance(data["stamp"],str) or not re.fullmatch("[a-f0-9]{64}",data["stamp"])):
        return "input"
    target=data["target"]
    if not check(target):
        if check is valid and isinstance(target,dict) and not valid_address(target.get("address"),target.get("id")):
            return "workspace-address"
        return "target"
    peer=Connection(os.environ)
    if session_identity.endpoint_stamp(peer.pid,peer.peers.values())!=data["stamp"]:
        return "peer-changed"
    value=run(peer,target)
    if isinstance(value,bool):
        return "confirmed" if value else "unconfirmed"
    return value


def request(data,check=valid,run=focus):
    return result(data,check,run)=="confirmed"


def main(check,run,*,action=False):
    # Bound the entire request including optional readback retries and stdin.
    def expired(*_):
        raise TimeoutError
    signal.signal(signal.SIGALRM,expired)
    signal.setitimer(signal.ITIMER_REAL,1.35)
    try:
        data=json.loads(sys.stdin.buffer.readline(8192))
        reason=result(data,check,run)
    except TimeoutError:
        reason="timeout"
    except (ValueError,OSError,TypeError,RuntimeError,AttributeError,RecursionError,KeyError):
        reason="ipc"
    finally:
        signal.setitimer(signal.ITIMER_REAL,0)
    # Only actions print a fixed code. service_owner emits its own reply.
    if action:
        print(reason)
    sys.exit(0 if reason=="confirmed" else 1)


def action_main(check,read,send,send_standard=None):
    main(check,lambda peer,target:drive(peer,target,read,send,send_standard),action=True)


if __name__=="__main__":
    action_main(valid,active,dispatch,dispatch_standard)
