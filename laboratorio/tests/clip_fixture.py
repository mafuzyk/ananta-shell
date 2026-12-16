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
if sys.argv[1:] == ["--clear-session"]:
    clip_session.forget(address)
    sys.exit(0)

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
    channel = clip_session.Channel.open(address,fd)
finally:
    os.close(fd)
asyncio.run(worker.run("",channel))
