"""Synthetic PNGs only. Screen, Wayland and clipboard are never addressed."""
import ctypes as C
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_utilities import image
import screenshot
import capture_ink


def op(kind, **kwargs):
    return dict(dict(kind=kind, color="#f267a0", width=3, x=3, y=6, x2=14, y2=32), **kwargs)


class EditTests(unittest.TestCase):
    def setUp(self):
        self.source = os.fdopen(os.memfd_create("test"), "w+b")
        self.dest = os.fdopen(os.memfd_create("test-edited"), "w+b")
        self.addCleanup(self.source.close)
        self.addCleanup(self.dest.close)
        self.src = image(80, 50)
        self.source.write(self.src)
        self.source.seek(0)

    def pixel(self,x,y):
        cairo=C.CDLL("libcairo.so.2")
        load=cairo.cairo_image_surface_create_from_png
        load.argtypes=[C.c_char_p]
        load.restype=C.c_void_p
        surf=C.c_void_p(load(f"/proc/self/fd/{self.dest.fileno()}".encode()))
        data=cairo.cairo_image_surface_get_data
        data.restype=C.c_void_p
        try:
            self.assertEqual(cairo.cairo_surface_status(surf),0)
            stride=cairo.cairo_image_surface_get_stride(surf)
            return C.string_at(data(surf)+y*stride+x*4,3)[::-1]
        finally:
            cairo.cairo_surface_destroy(surf)

    def test_crop_and_redact_include_drag_endpoints(self):
        capture_ink.render(self.source,self.dest,[op("redact",color="#000000"),
            op("crop",x=2,y=2,x2=25,y2=40),op("crop",x=15,y=33,x2=2,y2=5)])
        self.assertEqual(screenshot.dimensions(self.dest),(14,29))
        self.assertEqual(self.pixel(0,0),bytes([2,5,42]))
        self.assertEqual(self.pixel(1,1),bytes(3))
        self.assertEqual(self.pixel(12,27),bytes(3))
        self.assertEqual(self.pixel(13,28),bytes([15,33,42]))
        self.source.seek(0)
        self.assertEqual(self.source.read(),self.src)

    def test_primitives(self):
        ops=[op("arrow"),op("box"),op("point",text="3"),op("oval"),
             op("pen",points=[[10,1],[34,10],[1,2]]),op("text",text="Í<b> ã")]
        capture_ink.render(self.source,self.dest,ops)
        self.assertEqual(screenshot.dimensions(self.dest),(80,50))
        self.assertNotEqual(self.pixel(3,6),bytes([3,6,42]))

    def test_fail_before_publishing(self):
        for ops in [{},None,False,[op("point")]*129,[42],[op("line")],
                    [op("pen",points=[[0,0]]*2049)],[op("pen",points=[[1,1],["x",0]])],
                    [op("pen",points=[[5,2],[80,3]])],[op("text",text="a"*161)],
                    [op("text",text="a\0b")],[op("arrow",width=0)],[op("arrow",width=33)],
                    [op("box",x=-1)],[op("box",y2=50)],[op("oval",y=0.1)],
                    [op("box",x=True)],[op("text",color="#123zxy")]]:
            with self.subTest(op=str(ops)[:80]), self.assertRaises(ValueError):
                capture_ink.render(self.source,self.dest,ops)
            self.assertEqual(os.fstat(self.dest.fileno()).st_size,0)

    def test_review_protocol(self):
        for raw in [b"",b"null\n",b"[\n",b"{}\n",b"[]",b"[]\r\n",b"123456\n"]:
            with self.subTest(raw=raw),self.assertRaises(ValueError):
                screenshot.review(self.source,self.dest,io.BytesIO(raw),io.StringIO())
        reply=io.StringIO()
        screenshot.review(self.source,self.dest,io.BytesIO(b'{"operations":[]}\n'),reply)
        preview=json.loads(reply.getvalue())
        self.assertEqual(preview["event"],"preview")
        self.assertEqual(Path(preview["source"]).read_bytes(),self.src)
        self.assertEqual(self.dest.read(),self.src)

    def test_color_pick_never_publishes_a_frame(self):
        def run(argv,**args):
            self.assertNotIn("-c",argv)
            args["stdout"].write(self.src)
        env=dict(JAY_SHELL_SESSION="1",WAYLAND_DISPLAY="wayland-1",MAFU_NESTED="1",XDG_RUNTIME_DIR="/tmp")
        with patch.object(screenshot,"_tool",return_value="/test/grim"), \
             patch.object(screenshot,"sample_only",return_value=True) as preview, \
             patch.object(screenshot,"publish") as publish:
            res=screenshot.capture("VO-1",env=env,run=run,sample=True)
            self.assertTrue(res["ok"])
            self.assertFalse(res["copied"] or res["path"])
            preview.assert_called_once()
            for invalid in [{"edit":True},{"cursor":True},{"region":[0,0,16,16]}]:
                self.assertFalse(screenshot.capture("VO-1",env=env,run=run,sample=True,**invalid)["ok"])
            publish.assert_not_called()
        for answer in (b'close\n',b'{"operations":[]}\n',b'',b'close'):
            event=io.StringIO()
            ok=screenshot.sample_only(self.source,io.BytesIO(answer),event)
            self.assertEqual(ok,answer==b"close\n")
            self.assertEqual(json.loads(event.getvalue())["event"],"preview")
            self.assertEqual(self.src,Path(json.loads(event.getvalue())["source"]).read_bytes())

    def test_cancel_does_not_save_or_copy_raw_png(self):
        def run(argv,**args):
            self.assertEqual(argv[0],"/test/grim")
            args["stdout"].write(self.src)
        env=dict(JAY_SHELL_SESSION="1",WAYLAND_DISPLAY="wayland-1",MAFU_NESTED="1",XDG_RUNTIME_DIR="/tmp")
        with patch.object(screenshot,"_tool",return_value="/test/grim"), \
             patch.object(screenshot,"review",side_effect=ValueError("cancel")), \
             patch.object(screenshot,"save_png") as save:
            res=screenshot.capture("VO-1",env=env,run=run,edit=True)
        self.assertFalse(res["ok"])
        save.assert_not_called()

    def test_attached_hyprland_needs_confirmed_identity(self):
        env=dict(ANANTA_SESSION_BACKEND="hyprland",WAYLAND_DISPLAY="wayland-10",
                 ANANTA_DESKTOP="1",ANANTA_SESSION_ROLE="attached")
        def reject(*args,**kw):
            self.fail("unverified client reached grim")
        with patch("session_identity.identify",return_value={"identityValid":False}) as identify:
            for extra in ({"JAY_SHELL_SESSION":"1"},{"MAFU_NESTED":"1"},{"WAYLAND_SOCKET":"3"},
                          {"ANANTA_SESSION_ROLE":"lab"},{"ANANTA_DESKTOP":"0"},{}):
                self.assertFalse(screenshot.capture("VO-1",env=dict(env,**extra),run=reject)["ok"])
            identify.assert_called_once()
        with patch("session_identity.identify",return_value=dict(identityValid=True,backend="hyprland",role="attached")):
            self.assertEqual(screenshot.capture("VO-1",env=env,run=reject)["reason"],"unavailable")

    def test_only_edited_png_is_published(self):
        copied=[]
        def run(argv,**args):
            if argv[0]=="/test/grim":
                args["stdout"].write(self.src)
            else:
                copied.append(args["stdin"].read())
        def review(raw,dest):
            capture_ink.render(raw,dest,[op("crop")])
        env=dict(JAY_SHELL_SESSION="1",WAYLAND_DISPLAY="wayland-1",MAFU_NESTED="1",XDG_RUNTIME_DIR="/tmp")
        with patch.object(screenshot,"_tool",side_effect=lambda e,k,n:"/test/"+n), \
             patch.object(screenshot,"review",side_effect=review):
            res=screenshot.capture("VO-1",env=env,run=run,edit=True,destination="copy")
        self.assertTrue(res["ok"])
        self.assertEqual(len(copied),1)
        self.assertEqual(screenshot.dimensions(io.BytesIO(copied[0])),(12,27))
        self.assertEqual((res["width"],res["height"]),(12,27))
        self.assertFalse(res["path"])

