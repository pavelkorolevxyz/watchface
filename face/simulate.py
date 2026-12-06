#!/usr/bin/env python3
"""Draws a .fprj project the way the band should, for given data source values.

Image lists pick the exact key, else the nearest lower one (what the probe suggested).
Usage: python3 face/simulate.py <project.fprj> <out.png> [src=value ...]
"""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image


def render(fprj, values, size=None):
    """size defaults to the first widget's image, the full-screen background."""
    fprj = Path(fprj)
    img = fprj.parent / "images"
    if size is None:
        size = Image.open(img / next(ET.parse(fprj).getroot().iter("Widget")).get("Bitmap")).size
    out = Image.new("RGBA", size, (0, 0, 0, 255))
    for w in ET.parse(fprj).getroot().iter("Widget"):
        x, y = int(w.get("X")), int(w.get("Y"))
        shape = w.get("Shape")
        if shape == "30":
            out.alpha_composite(Image.open(img / w.get("Bitmap")).convert("RGBA"), (x, y))
        elif shape == "31":
            v = values.get(w.get("Index_Src"), 0)
            entries = [(int(e.split(")")[0][1:]), e.split(":", 1)[1]) for e in w.get("BitmapList").split("|")]
            lower = [e for e in entries if e[0] <= v] or entries[:1]
            name = max(lower, key=lambda e: e[0])[1]
            out.alpha_composite(Image.open(img / name).convert("RGBA"), (x, y))
        elif shape == "32":
            names = w.get("BitmapList").split("|")
            v = values.get(w.get("Value_Src"), 0)
            digits = int(w.get("Digits"))
            text = str(abs(v))
            if w.get("Blanking") == "0":
                text = text.zfill(digits)
            if v < 0:
                text = "-" + text
            glyphs = [Image.open(img / names[10 if c == "-" else int(c)]).convert("RGBA") for c in text]
            gw = glyphs[0].width
            extent = gw * digits
            width = gw * len(glyphs)
            align = w.get("Alignment")
            x0 = x if align == "0" else x + (extent - width) // 2 if align == "1" else x + extent - width
            for i, g in enumerate(glyphs):
                out.alpha_composite(g, (x0 + i * gw, y))
    return out.convert("RGB")


if __name__ == "__main__":
    vals = {k: int(v) for k, v in (a.split("=") for a in sys.argv[3:])}
    render(sys.argv[1], vals).save(sys.argv[2])
