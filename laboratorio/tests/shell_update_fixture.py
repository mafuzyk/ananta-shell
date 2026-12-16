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
expected = [
    ["info"], ["check"], ["apply", old, head], ["pin", new, old],
    ["rollback", new], ["check"], ["check"], ["info"], ["check"],
    ["check"], ["apply", old, head], ["info"],
]
assert sys.argv[1:] == expected[index], (index, sys.argv)
with log.open("a") as output:
    print(sys.argv[1], file=output)
if index in (5, 10):
    print(json.dumps(dict(ok=False, reason="network")))
    sys.exit(1)
if index == 11:
    print(json.dumps(dict(ok=False, reason="managed")))
    sys.exit(1)
if index == 8:
    print('{"ok":true,"revision":"--invalid"}')
    sys.exit(0)
changed = index in (2, 3)
result = dict(ok=True, key=new if changed else old, installed=new if changed else old,
              version="0.2.0" if changed else "0.1.0-beta.1", running=old,
              runningVersion="0.1.0-beta.1", previous="" if index < 2 else old if changed else new,
              pin=old if index < 3 else new)
if index in (1, 6, 9):
    result.update(revision=head, remoteVersion="0.2.0", different=index != 6)
print(json.dumps(result))
