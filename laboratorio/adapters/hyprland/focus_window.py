"""Focus one previously selected live client using the pinned desktop endpoint."""
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from workspace import action_main, drive


def valid(t):
    return (isinstance(t,dict) and set(t)=={"address","pid","stable"}
            and isinstance(t["address"],str) and bool(re.fullmatch(r"0x[0-9a-fA-F]{1,16}",t["address"]))
            and int(t["address"],16)!=0 and type(t["pid"]) is int and 1<t["pid"]<=2147483647
            and isinstance(t["stable"],str) and len(t["stable"])<=256 and "\0" not in t["stable"])


def active(peer,target):
    """None means that the original target is no longer unambiguous or usable."""
    def matches(row):
        return (row.get("address")==target["address"] and row.get("pid")==target["pid"]
                and row.get("stableId","")==target["stable"])
    windows=[w for w in peer.query("clients") if w.get("address")==target["address"]]
    if len(windows)!=1 or not matches(windows[0]):
        return None
    w=windows[0]
    space=w.get("workspace",{})
    if not isinstance(space,dict) or space.get("type","normal")!="normal":
        return None
    name=space.get("name","")
    if (w.get("mapped") is not True or w.get("hidden") is not False or not name or
            name=="special" or name.startswith("special:")):
        return None
    current=peer.query("activewindow")
    return matches(current)


def focus(peer,target):
    return valid(target) and drive(peer,target,active,dispatch,dispatch_standard)=="confirmed"


def dispatch(peer,target):
    # Re-resolve in the compositor. No title, class, client selector or
    # arbitrary argument is a dispatch target. Keep a stable ID when supplied.
    stable="".join("\\%03d"%b for b in target["stable"].encode())
    match=f'and w.stable_id=="{stable}" ' if stable else ""
    peer.apply("for _,w in ipairs(hl.get_windows()) do "
               f'if w.address=="{target["address"]}" and w.pid=={target["pid"]} {match}'
               "and w.mapped and not w.hidden and w.accepts_input "
               "and not (w.workspace and w.workspace.special) then "
               "hl.dispatch(hl.dsp.focus({window=w})) break end end")


def dispatch_standard(peer,target):
    """Standard Hyprland IPC focuswindow dispatch for non-Lua compositors."""
    reply=peer.call(f"dispatch focuswindow address:{target['address']}")
    if isinstance(reply,str) and reply.strip()!="ok":
        raise RuntimeError("dispatch-failed")


if __name__=="__main__":
    action_main(valid,active,dispatch,dispatch_standard)
