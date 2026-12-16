"""Use the production clipboard protocol with a synthetic source and copy sink."""
import asyncio
import json
import os
from pathlib import Path
import sys

import clip_session
import clip_worker as worker

assert os.environ["MAFU_NESTED"] == os.environ["ANANTA_UI_TEST"] == "1"
root = Path(os.environ["XDG_RUNTIME_DIR"])
assert root.is_relative_to("/tmp") and not os.environ.get("WAYLAND_DISPLAY")
address = root / "clipboard.sock"
app = Path(__file__).resolve().parent


def stage(name, text):
    path = root / name
    if not path.exists():
        path.write_text(text)
        path.chmod(0o700)
    return path


# The shell proves clients from Quickshell's own IPC listing. This stand-in
# publishes the exact parent process that spawned the current reader.
fake_qs = stage("fake-qs", "\n".join([
    "#!/usr/bin/python3",
    "import json,sys",
    "if sys.argv[1:]!=['list','--all','--json']: sys.exit(2)",
    "try: pid=int(open(" + repr(str(root / "fake-qs.pid")) + ").read())",
    "except Exception: pid=0",
    "print(json.dumps([{'config_path':" + repr(str(app / "shell.qml")) + ",'pid':pid}]))",
]) + "\n")
# Independent Hyprland-style lock monitor: unlocked at start and stays attached,
# so the holder keeps the snapshot across shell processes during these probes.
watch = stage("fake-watch-lock", "#!/usr/bin/python3\nimport os,time\nos.write(1,b'U')\ntime.sleep(3600)\n")


def publish_parent():
    (root / "fake-qs.pid").write_text(str(os.getppid()))


if sys.argv[1:] == ["--clear-session"]:
    if (root / "fail-clear").exists():
        (root / "fail-clear").unlink()
        with (root / "clear-attempts").open("a") as log:
            log.write("failed\n")
        sys.exit(1)
    with (root / "clear-attempts").open("a") as log:
        log.write("ok\n")
    publish_parent()
    clip_session.forget(address)
    sys.exit(0)

publish_parent()
phase = int(os.environ["ANANTA_PROBE_INDEX"])
picture = (Path(__file__).parent / "icons/ananta.png").read_bytes()


async def produce(binary, cache, epoch, images):
    stream = asyncio.StreamReader()
    async def send(data, payload=b""):
        stream.feed_data(json.dumps(data).encode()+b"\n"+payload)
        await worker.accept(stream,cache,epoch,images)
    await send({"event":"ready"})
    if phase in (0,3) and not (root/f"sent-{phase}").exists():
        (root/f"sent-{phase}").touch()
        await send({"event":"text", "text":"Example 🐈\nsecond line"})
        if images:
            await send({"event":"image","size":len(picture),"mime":"image/png"},picture)
    if phase in (6,8,10) and not (root/f"sent-{phase}").exists():
        (root/f"sent-{phase}").touch()
        await send({"event":"text", "text":"Item antigo %d" % phase})
    await asyncio.Future()


def copy(self,key,env):
    if bytes(self.items[key][1])!=picture:
        return False
    (root/"copied-original").touch()
    return True


worker.supported = lambda env: True
worker.Originals.copy = copy
worker.watch = produce
fd = os.pidfd_open(int(os.environ["ANANTA_TEST_PARENT"]))
try:
    channel = clip_session.Channel.open(
        address, fd,
        watch={"ANANTA_CLIPBOARD_HELPER": str(watch)},
        tools={"ANANTA_QS": str(fake_qs), "XDG_RUNTIME_DIR": str(root)})
finally:
    os.close(fd)
asyncio.run(worker.run("",channel))
