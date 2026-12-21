#!/usr/bin/env python3
"""Safe Unix-socket workspace IPC helper for Niri and MangoWC.

No shell interpolation, strict SO_PEERCRED / lstat checks, bounded reads,
and strict JSON validation. Reads one JSON request from stdin:
  {"backend": "niri"|"mangowc", "action": "list"|"switchWorkspace", "selector": ...}
"""
import json
import os
import socket
import stat
import struct
import sys

TIMEOUT_SECONDS = 1.0
MAX_RESPONSE_BYTES = 1024 * 1024


def _verify_socket_path(path: str) -> bool:
    if not path or not os.path.isabs(path) or "\x00" in path:
        return False
    try:
        st = os.lstat(path)
    except OSError:
        return False
    if not stat.S_ISSOCK(st.st_mode):
        return False
    if st.st_uid != os.getuid():
        return False
    if os.path.dirname(path) != os.environ.get('XDG_RUNTIME_DIR'):
        return False
    parent = os.path.dirname(path)
    try:
        pst = os.lstat(parent)
    except OSError:
        return False
    if stat.S_ISLNK(pst.st_mode) or not stat.S_ISDIR(pst.st_mode):
        return False
    if pst.st_uid != os.getuid() or (pst.st_mode & 0o022) != 0:
        return False
    return True


def _verify_peer(sock: socket.socket) -> bool:
    try:
        creds = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        _pid, uid, _gid = struct.unpack("3i", creds)
        return uid == os.getuid() and str(_pid) == os.environ.get('ANANTA_SESSION_PID')
    except OSError:
        return False


def _exchange_json(sock_path: str, payload: str) -> object:
    if not _verify_socket_path(sock_path):
        raise RuntimeError("unsafe-socket")
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(TIMEOUT_SECONDS)
    try:
        sock.connect(sock_path)
        if not _verify_peer(sock):
            raise RuntimeError("peer-mismatch")
        sock.sendall(payload.encode("utf-8") + b"\n")
        buf = bytearray()
        while len(buf) < MAX_RESPONSE_BYTES:
            chunk = sock.recv(65536)
            if not chunk:
                break
            buf.extend(chunk)
            if b"\n" in chunk:
                break
        line = bytes(buf).split(b"\n", 1)[0]
        if not line:
            raise RuntimeError("empty-reply")
        return json.loads(line.decode("utf-8"))
    finally:
        sock.close()


def _parse_niri_workspaces(raw: object) -> list[dict]:
    if not isinstance(raw, dict) or "Ok" not in raw:
        raise RuntimeError("niri-err")
    ok = raw["Ok"]
    if not isinstance(ok, dict) or "Workspaces" not in ok or not isinstance(ok["Workspaces"], list):
        raise RuntimeError("niri-shape")
    spaces = []
    for item in ok["Workspaces"]:
        if not isinstance(item, dict):
            continue
        wid = item.get("id")
        if not isinstance(wid, int) or isinstance(wid, bool) or wid < 0:
            continue
        name = item.get("name") if isinstance(item.get("name"), str) else str(item.get("idx", wid))
        output = item.get("output") if isinstance(item.get("output"), str) else ""
        spaces.append({
            "selector": wid,
            "name": name,
            "output": output,
            "active": item.get("is_active") is True,
            "focused": item.get("is_focused") is True,
            "urgent": item.get("is_urgent") is True,
        })
    return spaces


def _parse_mangowc_tags(raw: object) -> list[dict]:
    if not isinstance(raw, dict) or "all_tags" not in raw or not isinstance(raw["all_tags"], list):
        raise RuntimeError("mangowc-shape")
    spaces = []
    for monitor in raw['all_tags']:
        for item in monitor['tags']:
            tag = item['index']
            if type(tag) is not int or not 1 <= tag <= 31:
                raise RuntimeError('invalid-tag')
            spaces.append(dict(selector=tag, name=str(tag), output=monitor['monitor'],
                               active=item['is_active'] is True, urgent=item['is_urgent'] is True,
                               focused=len(raw['all_tags']) == 1 and item['is_active'] is True))
    return spaces


def _niri_socket() -> str:
    return os.environ.get("NIRI_SOCKET", "")


def _mangowc_socket() -> str:
    return os.environ.get('MANGO_INSTANCE_SIGNATURE', '')


def watch(backend):
    niri = backend == 'niri'
    path = (os.path.join(os.environ['XDG_RUNTIME_DIR'], os.environ['WAYLAND_DISPLAY'])
            if backend == 'labwc' else _niri_socket() if niri else _mangowc_socket())
    if not _verify_socket_path(path):
        raise RuntimeError('unsafe-socket')
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.connect(path)
        if not _verify_peer(sock):
            raise RuntimeError('peer-mismatch')
        if backend == 'labwc':
            sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
            import labwc_spaces
            return labwc_spaces.watch(sock)
        sock.sendall(b'"EventStream"\n' if niri else b'watch all-tags\n')
        with sock.makefile('rb') as stream:
            while line := stream.readline(MAX_RESPONSE_BYTES):
                if not line.endswith(b'\n'):
                    raise RuntimeError('oversize')
                event = json.loads(line)
                if niri:
                    if not {'WorkspacesChanged', 'WorkspaceActivated', 'WorkspaceUrgencyChanged'} & event.keys():
                        continue
                    result = handle_request(dict(backend=backend, action='list'))
                else:
                    result = dict(available=True, spaces=_parse_mangowc_tags(event))
                print(json.dumps(result), flush=True)


def handle_request(req: dict) -> dict:
    backend = req.get("backend")
    action = req.get("action")
    if backend == "niri":
        sock_path = _niri_socket()
        if not sock_path:
            return {"available": False, "reason": "no-socket"}
        if action == "list":
            raw = _exchange_json(sock_path, json.dumps("Workspaces"))
            return {"available": True, "spaces": _parse_niri_workspaces(raw)}
        if action == "switchWorkspace":
            sel = req.get("selector")
            if not isinstance(sel, int) or isinstance(sel, bool) or sel < 0:
                return {"ok": False, "reason": "invalid-selector"}
            raw = _exchange_json(
                sock_path,
                json.dumps({"Action": {"FocusWorkspace": {"reference": {"Id": sel}}}}),
            )
            if isinstance(raw, dict) and "Ok" in raw:
                return {"ok": True, "reason": "confirmed"}
            return {"ok": False, "reason": "niri-err"}
        return {"ok": False, "reason": "unsupported-action"}

    if backend == "mangowc":
        sock_path = _mangowc_socket()
        if not sock_path:
            return {"available": False, "reason": "no-socket"}
        if action == "list":
            raw = _exchange_json(sock_path, "get all-tags")
            return {"available": True, "spaces": _parse_mangowc_tags(raw)}
        if action == "switchWorkspace":
            sel = req.get("selector")
            if type(sel) is not int or not 1 <= sel <= 31:
                return {"ok": False, "reason": "invalid-selector"}
            raw = _exchange_json(sock_path, f"dispatch view,{sel}")
            if isinstance(raw, dict) and raw.get("success") is True:
                return {"ok": True, "reason": "confirmed"}
            return {"ok": False, "reason": "mangowc-err"}
        return {"ok": False, "reason": "unsupported-action"}

    return {"available": False, "reason": "unsupported-backend"}


def main() -> int:
    try:
        backend = os.environ.get('ANANTA_SESSION_BACKEND')
        if sys.argv[1:] == ['watch'] and backend in ('niri', 'mangowc', 'labwc'):
            watch(backend)
            return 0
        line = sys.stdin.readline(65536)
        if not line:
            print(json.dumps({"available": False, "reason": "empty-input"}))
            return 1
        req = json.loads(line)
        if not isinstance(req, dict) or req.get('backend') != backend:
            print(json.dumps({"available": False, "reason": "invalid-input"}))
            return 1
        res = handle_request(req)
        print(json.dumps(res))
        return 0 if res.get("available") or res.get("ok") else 1
    except Exception as exc:
        msg = str(exc)
        safe = msg if msg.replace("-", "").isalnum() and len(msg) <= 32 else "ipc-failed"
        print(json.dumps({"available": False, "reason": safe}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
