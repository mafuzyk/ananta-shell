"""Standalone helper double. No session, network, package-manager or child access."""
from pathlib import Path
import json
import sys
import time

request = json.loads(sys.stdin.buffer.read(256))
assert request == dict(online=False, flatpak=False, brew=False, aur=False, ignored=[])
stamp = Path(__file__).with_name("count")
n = int(stamp.read_text()) + 1 if stamp.exists() else 1
stamp.write_text(str(n))
if n == 5:
    time.sleep(.4)
if n == 42:
    rows = [dict(name=f"atlas-{i:03d}", version="1", next="2", source="apt") for i in range(500)]
    rows[0]["name"] = "<i>texto de teste</i>" + "á" * 119
    print(json.dumps(dict(ok=True, reason="", partial=False,
                          sources=[dict(id="apt", strategy="local", ok=True, reason="", count=500)],
                          items=rows, total=500)))
    sys.exit(0)
if n == 43:
    print('{"ok":true,"sources":[],"items":[],"total":1}')
    sys.exit(0)
if n == 44:
    print('{"ok":false,"reason":"unverified","sources":[],"items":[],"total":0}')
    sys.exit(1)
kind = (n - (2 if n > 5 else 1)) % 4
items = []
sources = []
if kind == 0:
    items = [dict(name=name, version=ver, next=new, source="apt")
             for name, ver, new in (("café", "1.0.2", "1.1.0"),
                                    ("lumen", "6.7", "6.8"),
                                    ("atelier-qt6", "4.20.0", "4.20.1"))]
if kind != 2:
    sources.append(dict(id="apt", strategy="local", ok=kind!=1,
                        reason="timeout" if kind==1 else "", count=len(items)))
if kind == 0:
    sources.append(dict(id="dnf", strategy="local", ok=False, reason="unavailable", count=0))
print(json.dumps(dict(ok=True, reason="", partial=kind<2, sources=sources,
                      items=items, total=len(items))))
