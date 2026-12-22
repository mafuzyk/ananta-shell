"""Deterministic protocol peer for the isolated QML probe. No network or installer."""
import json
import os
from pathlib import Path
import sys

assert os.environ["MAFU_NESTED"] and os.environ["ANANTA_UI_TEST"]
log = Path(__file__).with_name("shell-update-requests")
calls = log.read_text().splitlines() if log.exists() else []
index = len(calls)
old, new, head = "a" * 64, "b" * 64, "c" * 40
notes = "<b>Beta</b> & <script>alert(1)</script>\n- Novidades\n- Fixes"
expected = [
    ["info"],
    ["channel", old, "beta"],
    ["check"],
    ["apply", old, head, "beta"],
    ["pin", new, old],
    ["rollback", new],
    ["check"],
    ["check"],
    ["info"],
    ["check"],
    ["check"],
    ["apply", old, head, "beta"],
    ["channel", old, "nightly"],
    ["check"],
    ["check"],
    ["apply", old, head, "nightly"],
    ["check"],
    ["info"],
]
assert sys.argv[1:] == expected[index], (index, sys.argv)
with log.open("a") as output:
    print(sys.argv[1], file=output)
if index in (6, 11):
    print(json.dumps(dict(ok=False, reason="network")))
    sys.exit(1)
if index in (13, 15):
    print(json.dumps(dict(ok=False, reason="nochannel")))
    sys.exit(1)
if index == 17:
    print(json.dumps(dict(ok=False, reason="managed")))
    sys.exit(1)
if index == 9:
    print('{"ok":true,"revision":"--invalid"}')
    sys.exit(0)
if index == 0:
    result = dict(ok=True, key=old, installed=old, version="0.1.0-beta.1", running=old,
                  runningVersion="0.1.0-beta.1", previous="", pin=old, channel="stable")
elif index == 1:
    result = dict(ok=True, key=old, installed=old, version="0.1.0-beta.1", running=old,
                  runningVersion="0.1.0-beta.1", previous="", pin=old, channel="beta")
elif index == 2:
    result = dict(ok=True, key=old, installed=old, version="0.1.0-beta.1", running=old,
                  runningVersion="0.1.0-beta.1", previous="", pin=old, channel="beta",
                  revision=head, remoteVersion="0.2.0", different=True, notes=notes,
                  notesTruncated=False)
elif index == 3:
    result = dict(ok=True, key=new, installed=new, version="0.2.0", running=old,
                  runningVersion="0.1.0-beta.1", previous=old, pin=old, channel="beta",
                  notes=notes, notesTruncated=False)
elif index == 4:
    result = dict(ok=True, key=new, installed=new, version="0.2.0", running=old,
                  runningVersion="0.1.0-beta.1", previous=old, pin=new, channel="beta")
elif index in (5, 8):
    result = dict(ok=True, key=old, installed=old, version="0.1.0-beta.1", running=old,
                  runningVersion="0.1.0-beta.1", previous=new, pin=new, channel="beta")
elif index == 7:
    result = dict(ok=True, key=old, installed=old, version="0.1.0-beta.1", running=old,
                  runningVersion="0.1.0-beta.1", previous=new, pin=new, channel="beta",
                  revision=head, remoteVersion="0.2.0", different=False, notes="",
                  notesTruncated=False)
elif index == 10:
    result = dict(ok=True, key=old, installed=old, version="0.1.0-beta.1", running=old,
                  runningVersion="0.1.0-beta.1", previous=new, pin=new, channel="beta",
                  revision=head, remoteVersion="0.2.0", different=True, notes="",
                  notesTruncated=False)
elif index == 12:
    result = dict(ok=True, key=old, installed=old, version="0.1.0-beta.1", running=old,
                  runningVersion="0.1.0-beta.1", previous=new, pin=new, channel="nightly")
elif index == 14:
    result = dict(ok=True, key=old, installed=old, version="0.1.0-beta.1", running=old,
                  runningVersion="0.1.0-beta.1", previous=new, pin=new, channel="nightly",
                  revision=head, remoteVersion="0.2.0", different=True, notes="",
                  notesTruncated=False)
elif index == 16:
    result = dict(ok=True, key=old, installed=old, version="0.1.0-beta.1", running=old,
                  runningVersion="0.1.0-beta.1", previous=new, pin=new, channel="nightly",
                  revision=head, remoteVersion="0.2.0", different=True,
                  notes="Notas resumidas do canal noturno.", notesTruncated=True)
else:
    raise AssertionError(index)
print(json.dumps(result))
