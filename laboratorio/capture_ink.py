"""Flatten a bounded edit list into a PNG held in anonymous file descriptors.

Qt draws the interactive preview. Cairo rasterizes only on explicit submission.
No executable, filename, markup or image can be supplied by an edit.
"""
from __future__ import annotations

from contextlib import ExitStack
import ctypes as c
import math
import os
import re


def _integer(n, limit):
    return type(n) is int and 0 <= n < limit


def validate(ops, width, height):
    if not isinstance(ops, list) or len(ops) > 128 or width*height > 40_000_000 or max(width,height)>32767:
        raise ValueError("size")
    crop = (0, 0, width, height)
    for op in ops:
        if not isinstance(op, dict):
            raise ValueError("operation")
        kind = op.get("kind")
        if kind not in ("pen", "box", "redact", "arrow", "text", "oval", "crop", "point"):
            raise ValueError("kind")
        if not (_integer(op.get("x"), width) and _integer(op.get("y"), height)
                and _integer(op.get("x2"), width) and _integer(op.get("y2"), height)):
            raise ValueError("bounds")
        if not _integer(op.get("width"), 33) or not op["width"]:
            raise ValueError("width")
        if not isinstance(op.get("color"),str) or not re.fullmatch(r"#[a-fA-F0-9]{6}",op["color"]):
            raise ValueError("color")
        if kind == "crop":
            crop = _rect(op)
        if kind == "pen":
            points = op.get("points")
            if not isinstance(points,list) or not 1 <= len(points) <= 2048 or not all(
                    isinstance(p,list) and len(p)==2 and _integer(p[0],width) and
                    _integer(p[1],height) for p in points):
                raise ValueError("points")
        if kind in ("point","text"):
            text = op.get("text")
            if not isinstance(text,str) or not 1<=len(text)<=160 or re.search(r"[\x00-\x1f\x7f-\x9f]",text):
                raise ValueError("text")
            if kind=="point" and not re.fullmatch(r"[1-9][0-9]{0,2}",text):
                raise ValueError("point")
            text.encode("utf-8")
    return crop


def _rect(op):
    x, y, x2, y2 = (op[k] for k in ("x","y","x2","y2"))
    return min(x,x2), min(y,y2), abs(x2-x)+1, abs(y2-y)+1


P, D, I, S = c.c_void_p, c.c_double, c.c_int, c.c_char_p


def _api(library, name, result, *params):
    fn = getattr(library,name)
    fn.restype, fn.argtypes = result, params
    return fn


class _Canvas:
    def __init__(self):
        lib = c.CDLL("libcairo.so.2")
        calls = {
            "image_surface_create_from_png":(P,S), "image_surface_create":(P,I,I,I),
            "image_surface_get_width":(I,P), "image_surface_get_height":(I,P),
            "surface_write_to_png":(I,P,S), "surface_status":(I,P), "status":(I,P),
            "surface_destroy":(None,P), "create":(P,P), "destroy":(None,P),
            "set_source_surface":(None,P,P,D,D), "paint":(None,P),
            "save":(None,P), "restore":(None,P), "stroke":(None,P), "fill":(None,P),
            "set_source_rgb":(None,P,D,D,D), "set_line_width":(None,P,D),
            "set_line_join":(None,P,I), "set_line_cap":(None,P,I),
            "rectangle":(None,P,D,D,D,D), "arc":(None,P,D,D,D,D,D),
            "move_to":(None,P,D,D), "line_to":(None,P,D,D), "translate":(None,P,D,D),
            "scale":(None,P,D,D),
        }
        for name, args in calls.items():
            setattr(self,name,_api(lib,"cairo_"+name,*args))

    def label(self, cr, text, x, y, size, center=False):
        # The plain Pango layout API handles accents, bidi and font fallback.
        pango = c.CDLL("libpangocairo-1.0.so.0")
        with ExitStack() as clean:
            layout = _api(pango,"pango_cairo_create_layout",P,P)(cr)
            if not layout:
                raise OSError("layout")
            clean.callback(_api(pango,"g_object_unref",None,P),layout)
            desc = _api(pango,"pango_font_description_from_string",P,S)(b"sans-serif bold")
            if not desc:
                raise OSError("font")
            clean.callback(_api(pango,"pango_font_description_free",None,P),desc)
            _api(pango,"pango_font_description_set_absolute_size",None,P,D)(desc,size*1024)
            _api(pango,"pango_layout_set_font_description",None,P,P)(layout,desc)
            _api(pango,"pango_layout_set_text",None,P,S,I)(layout,text.encode("utf-8"),-1)
            if center:
                w, h = I(), I()
                _api(pango,"pango_layout_get_pixel_size",None,P,P,P)(layout,c.byref(w),c.byref(h))
                x -= w.value/2
            baseline=_api(pango,"pango_layout_get_baseline",I,P)(layout)/1024
            self.move_to(cr,x,y-baseline)
            _api(pango,"pango_cairo_show_layout",None,P,P)(cr,layout)

    def draw(self, cr, op):
        kind, weight = op["kind"], op["width"]
        if kind=="crop":
            return
        x,y,x2,y2 = (op[k] for k in ("x","y","x2","y2"))
        a,b,w,h = _rect(op)
        rgb = bytes.fromhex(op["color"][1:])
        self.set_source_rgb(cr,*(n/255 for n in rgb))
        self.set_line_width(cr,weight)
        self.set_line_join(cr,0 if kind=="box" else 1)
        if kind=="redact":
            # Opaque integer-aligned fill. No blur, alpha or undo data in the PNG.
            self.set_source_rgb(cr,0,0,0)
            self.rectangle(cr,a,b,w,h)
            self.fill(cr)
        elif kind=="box":
            self.rectangle(cr,a+.5,b+.5,max(1,w-1),max(1,h-1))
            self.stroke(cr)
        elif kind=="oval":
            if w==1 or h==1:
                self.move_to(cr,x+.5,y+.5)
                self.line_to(cr,x2+.5,y2+.5)
                self.stroke(cr)
                return
            self.save(cr)
            self.translate(cr,a+w/2,b+h/2)
            self.scale(cr,max(1,w-1)/2,max(1,h-1)/2)
            self.arc(cr,0,0,1,0,math.tau)
            self.restore(cr)
            self.stroke(cr)
        elif kind=="pen":
            points=op["points"]
            self.move_to(cr,points[0][0]+.5,points[0][1]+.5)
            for px,py in points:
                self.line_to(cr,px+.5,py+.5)
            self.stroke(cr)
        elif kind=="arrow":
            distance=math.hypot(x2-x,y2-y)
            if distance<1:
                return
            head=min(3*weight+6,distance)
            ux,uy=(x2-x)/distance,(y2-y)/distance
            bx,by=x2+.5-ux*head,y2+.5-uy*head
            if distance>head:
                self.move_to(cr,x+.5,y+.5)
                self.line_to(cr,bx,by)
                self.stroke(cr)
            self.move_to(cr,x2+.5,y2+.5)
            self.line_to(cr,bx-uy*head/2,by+ux*head/2)
            self.line_to(cr,bx+uy*head/2,by-ux*head/2)
            self.fill(cr)
        elif kind=="point":
            radius=max(12,math.floor(8.5+2.5*weight))
            ring=max(2,math.floor(radius*.12+.5))
            self.arc(cr,x+.5,y+.5,radius,0,math.tau)
            self.fill(cr)
            dark=sum(k*v for k,v in zip((.2126,.7152,.0722),rgb))>=.55*255
            fg=17/255 if dark else 1
            self.set_source_rgb(cr,fg,fg,fg)
            self.set_line_width(cr,ring)
            self.arc(cr,x+.5,y+.5,radius-ring/2,0,math.tau)
            self.stroke(cr)
            size=max(8,math.floor(radius*(1.15,.95,.72)[len(op["text"])-1]+.5))
            self.label(cr,op["text"],x+.5,y+.5+size*.36,size,True)
        elif kind=="text":
            size=12+4*weight
            self.label(cr,op["text"],x,y+math.floor(size*.8+.5),size)


def _fd(stream):
    return os.fsencode(f"/proc/self/fd/{stream.fileno()}")


def render(source, dest, operations):
    from screenshot import dimensions
    width,height=dimensions(source)
    x,y,w,h=validate(operations,width,height)
    canvas=_Canvas()
    with ExitStack() as clean:
        original=canvas.image_surface_create_from_png(_fd(source))
        clean.callback(canvas.surface_destroy,original)
        if (canvas.surface_status(original) or canvas.image_surface_get_width(original)!=width
                or canvas.image_surface_get_height(original)!=height):
            raise OSError("decode")
        dest.seek(0)
        dest.truncate()
        out=original
        if (w,h)!=(width,height):
            out=canvas.image_surface_create(0,w,h)
            clean.callback(canvas.surface_destroy,out)
            if canvas.surface_status(out):
                raise OSError("crop")
        cr=canvas.create(out)
        clean.callback(canvas.destroy,cr)
        if out!=original:
            canvas.set_source_surface(cr,original,-x,-y)
            canvas.paint(cr)
            canvas.translate(cr,-x,-y)
        canvas.set_line_cap(cr,1)
        canvas.set_line_join(cr,1)
        for op in operations:
            canvas.draw(cr,op)
        if canvas.status(cr) or canvas.surface_write_to_png(out,_fd(dest)) or dimensions(dest)!=(w,h):
            raise OSError("render")
