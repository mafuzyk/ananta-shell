"""One test application, no filesystem persistence and no display."""
import hashlib
import io
import json
import os
from pathlib import Path
import socket
import stat
import struct


def main():
    runtime=Path(os.environ["XDG_RUNTIME_DIR"])
    path=runtime/"draft.sock"
    if (os.environ.get("ANANTA_ROLLING_FIXTURE")!="1" or os.environ.get("DISPLAY")
            or os.environ.get("WAYLAND_DISPLAY") or os.environ.get("QT_QPA_PLATFORM")!="offscreen"
            or runtime.parent.parent!=Path("/tmp") or not runtime.parent.name.startswith("validar-jay-")
            or runtime.resolve()!=runtime or path.resolve()!=path or not path.is_socket()
            or runtime.stat().st_uid!=os.getuid() or stat.S_IMODE(runtime.stat().st_mode)!=0o700):
        raise RuntimeError("refuse outside isolated test")
    draft=io.StringIO()
    with socket.socket(socket.AF_UNIX) as stream:
        stream.settimeout(30)
        stream.connect(str(path))
        peer,uid,_=struct.unpack("3i",stream.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
        if uid!=os.getuid() or str(peer)!=os.environ.get("ANANTA_TEST_PARENT"):
            raise RuntimeError("wrong test supervisor")
        with stream.makefile("rb") as reader:
            for request in reader:
                data=json.loads(request)
                if data=="quit":
                    return
                if data!="check":
                    if set(data)!={"append"} or not isinstance(data["append"],str) or len(data["append"])>80:
                        raise ValueError("invalid test command")
                    draft.write(data["append"])
                response={"pid":os.getpid(),"chars":draft.tell(),
                          "digest":hashlib.sha256(draft.getvalue().encode()).hexdigest()}
                stream.sendall(json.dumps(response).encode()+bytes([10]))


if __name__=="__main__":
    main()
