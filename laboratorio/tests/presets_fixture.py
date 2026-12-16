"""No network. A gallery whose slow downloads become available in the next listing."""
import json
import os
from pathlib import Path
import sys
import time

assert os.environ.get("MAFU_NESTED") == "1" and os.environ.get("ANANTA_UI_TEST") == "1"
here = Path(__file__).parent
arg = sys.argv[1] if len(sys.argv)>1 else ""
web = Path(__file__).name == "gallery.py"
names = {"one":"Red", "two":"Blue"} if web else {"plasma":"Red", "windows":"Blue", "macos":"Green"}
if arg in names:
    time.sleep(.14)
    if arg == "one" and os.environ.get("ANANTA_PROBE_INDEX") == "4":
        (here / "ready-failed").touch()
        print(json.dumps({"ok": False, "error": "superseded failure"}))
        sys.exit(1)
    (here / ("ready-" + arg)).touch()
elif arg and arg != "--local":
    raise ValueError(arg)
def wall(key):
    return str(here / (names[key] + " #1.svg")) if (here / ("ready-" + key)).exists() else ""
if web:
    print(json.dumps(dict(ok=True,items=[
        dict(id=key,name=key,remote=True,wallpaper=wall(key),accentColor="#ccaaff",
             avatar=str(here / "Green #1.svg"),portrait=str(here / "Red #1.svg"))
        for key in names])))
else:
    print(json.dumps(dict(ok=True,files={key:wall(key) for key in names if wall(key)},local=[])))
