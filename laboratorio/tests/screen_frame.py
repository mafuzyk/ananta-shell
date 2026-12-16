"""In-memory test pattern. Never start grim or a Wayland client."""
import json
import os
import struct
import zlib

from screenshot import dimensions, review


def chunk(name, data=b""):
    return struct.pack(">I",len(data))+name+data+struct.pack(">I",zlib.crc32(name+data))


def frame(width=720,height=440):
    # Flat areas make it easy to spot antialiasing and wrong coordinates.
    upper=bytes([71,74,132])*width
    lower=bytes([97,93,165])*width
    middle=bytes([71,74,132])*60 + bytes([196,185,235])*248 + bytes([71,74,132])*412
    stripe=bytes([71,74,132])*60 + bytes([174,223,230])*389 + bytes([71,74,132])*271
    lines=[b"\0"+(middle if 56<=y<89 else stripe if 108<=y<130 else lower if y>=228 else upper)
           for y in range(height)]
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",width,height,8,2,0,0,0))+
            chunk(b"IDAT",zlib.compress(b"".join(lines)))+chunk(b"IEND"))


if __name__=="__main__":
    if os.getenv("ANANTA_UI_TEST")!="1" or os.getenv("MAFU_NESTED")!="1":
        raise SystemExit(2)
    with os.fdopen(os.memfd_create("fixture"),"w+b") as raw, os.fdopen(os.memfd_create("output"),"w+b") as final:
        raw.write(frame())
        review(raw,final)
        assert dimensions(final)==(661,381)
        print(json.dumps({"event":"exported"}),flush=True)
