"""Synthetic Freedesktop roots only, through the actual icon helper protocol."""
import io
import json
import os
from pathlib import Path
import sys
import time

root=Path(__file__).resolve().parent
assert (root.is_relative_to("/tmp") and root.name=="controls" and
        os.environ.get("MAFU_NESTED")=="1" and os.environ.get("ANANTA_UI_TEST")=="1")
sys.path.insert(0,str(root))
import catalog_impl

data=sys.stdin.buffer.read(catalog_impl.MAX_INPUT_BYTES+1)
request=json.loads(data)
with (root/"icon-requests").open("a") as events:
    if request=={"action":"list"}:
        print("list",file=events)
    else:
        keys=request["names"]
        assert all(k in ("atlas","cafe","nova","fallback") or k.startswith("extra-") for k in keys)
        print(request["theme"]+":"+str(len(keys)),file=events)
if request.get("theme")=="Slow":
    time.sleep(0.55)
raise SystemExit(catalog_impl.main([],stdin=io.BytesIO(data),env={"MAFU_NESTED":"1"},
                                  system_roots=[root/"synthetic-icons"],home_roots=[]))
