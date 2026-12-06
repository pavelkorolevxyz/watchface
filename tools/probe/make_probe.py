#!/usr/bin/env python3
"""Probe face for Xiaomi Smart Band 9: shows raw data sources and rendering tests.

Answers questions the mockup cannot:
  - what 1022 (heart rate zone) returns and in which order
  - which weather codes 3031 sends, how 2031 shows negative temperatures
  - whether an image list with 221 entries works (heart rate arc needs it)
  - what an image list shows for a value missing from its table
  - whether #1d1d1d is visible on the AMOLED, whether 13 px text is readable
  - whether the AOD sub-project works

Usage: python3 tools/probe/make_probe.py <out-dir>
Then:  python3 -I tools/miband9-face-packer/pack_face.py <out-dir>/project <out-dir>/probe.face
"""
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
FONTS = ROOT / "assets" / "fonts"
W, H = 192, 490
MONO = str(FONTS / "GeistMono-SemiBold.ttf")
SANS = str(FONTS / "Geist-Medium.ttf")
LABEL = (110, 110, 110)
WHITE = (238, 238, 238)


def font(path, size):
    return ImageFont.truetype(path, size, layout_engine=ImageFont.Layout.RAQM)


def digit_set(prefix, size, color, out):
    """Digits 0-9 plus minus, each in a cell as wide as the widest digit."""
    f = font(MONO, size)
    glyphs = [str(i) for i in range(10)] + ["-"]
    cell = max(math.ceil(f.getlength(g, features=["ss09"])) for g in glyphs)
    asc, desc = f.getmetrics()
    names = []
    for i, g in enumerate(glyphs):
        im = Image.new("RGBA", (cell, asc + desc), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((cell / 2, 0), g, font=f, fill=color, anchor="ma", features=["ss09"])
        name = f"{prefix}_{i}.png"
        im.save(out / name)
        names.append(name)
    return names, cell, asc + desc


def text_frame(text, size, w, h, color, out, name, f=MONO):
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((w / 2, h / 2), text, font=font(f, size), fill=color, anchor="mm", features=["ss09"])
    im.save(out / name)
    return name


def number(screen, name, src, names, cell, x, y, digits, blanking=1, align=2):
    ET.SubElement(screen, "Widget", Shape="32", Name=name, X=str(x), Y=str(y),
                  Width=str(cell * digits), Height="24", Alpha="255", Visible_Src="0",
                  BitmapList="|".join(names), Value_Src=src, Digits=str(digits),
                  Alignment=str(align), Blanking=str(blanking), Spacing="0")


def image_list(screen, name, src, entries, x, y, w, h):
    ET.SubElement(screen, "Widget", Shape="31", Name=name, X=str(x), Y=str(y),
                  Width=str(w), Height=str(h), Alpha="255", Visible_Src="0",
                  BitmapList="|".join(f"({v}):{n}" for v, n in entries), Index_Src=src)


def main_face(proj):
    img = proj / "images"
    img.mkdir(parents=True, exist_ok=True)
    bg = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    d = ImageDraw.Draw(bg)
    small = font(SANS, 11)

    # Battery-style arc in the exact final color, so we see if #1d1d1d is visible.
    d.arc((12, 12, 180, 180), 200, 340, fill=(0x1d, 0x1d, 0x1d), width=4)

    rows = [  # label, source, digits
        ("TIME", None, None),
        ("HR 0822", "0822", 3),
        ("ZONE 1022", "1022", 2),
        ("WX 3031", "3031", 3),
        ("TEMP 2031", "2031", 3),
        ("BATT 0841", "0841", 3),
        ("BT 2041", "2041", 1),
        ("STEPS 0821", "0821", 5),
    ]
    digits, cell, dh = digit_set("d", 18, WHITE, img)
    screen_root = ET.Element("FaceProject", DeviceType="366", Id="167210066")
    screen = ET.SubElement(screen_root, "Screen", Title="Watchface probe", Bitmap="preview.png")
    ET.SubElement(screen, "Widget", Shape="30", Name="background", Bitmap="background.png",
                  X="0", Y="0", Width=str(W), Height=str(H), Alpha="255", Visible_Src="0")
    y0, step = 58, 25
    for i, (label, src, n) in enumerate(rows):
        y = y0 + i * step
        d.text((24, y + 12), label, font=small, fill=LABEL, anchor="lm")
        if src is None:
            number(screen, "hours", "0811", digits, cell, 104, y, 2, blanking=0, align=0)
            d.text((104 + 2 * cell + 5, y + 12), ":", font=font(MONO, 18), fill=WHITE, anchor="mm")
            number(screen, "minutes", "1011", digits, cell, 104 + 2 * cell + 10, y, 2, blanking=0, align=0)
        else:
            number(screen, f"n_{src}", src, digits, cell, 170 - cell * n, y, n)

    # Sparse list on heart rate: frames only for 0, 60, 80, 100, 120.
    # If 72 bpm shows "60+", the firmware picks the nearest lower key; if blank, exact match only.
    y = y0 + len(rows) * step
    d.text((24, y + 12), "SPARSE", font=small, fill=LABEL, anchor="lm")
    sparse = [(v, text_frame(t, 14, 60, 24, (255, 200, 110), img, f"sp_{v}.png"))
              for v, t in ((0, "=0"), (60, "60+"), (80, "80+"), (100, "100+"), (120, "120+"))]
    image_list(screen, "sparse_hr", "0822", sparse, 110, y, 60, 24)

    # Long list on heart rate: 221 entries, 0..220, each frame prints its own value.
    y += step
    d.text((24, y + 12), "LONG 221", font=small, fill=LABEL, anchor="lm")
    long_ = [(v, text_frame(str(v), 14, 60, 24, (110, 200, 255), img, f"lg_{v}.png")) for v in range(221)]
    image_list(screen, "long_hr", "0822", long_, 110, y, 60, 24)

    # Zone as an image list too, with a name per index, in case 1022 is fine as a number but odd as an index.
    y += step
    d.text((24, y + 12), "ZONE LIST", font=small, fill=LABEL, anchor="lm")
    zone_names = ["0 none", "1", "2", "3", "4", "5", "6"]
    zl = [(v, text_frame(t, 13, 70, 24, (62, 207, 142), img, f"zn_{v}.png")) for v, t in enumerate(zone_names)]
    image_list(screen, "zone_list", "1022", zl, 100, y, 70, 24)

    # Gray swatches: final arc and label colors next to darker and lighter neighbours.
    y += step + 6
    grays = [0x0a, 0x14, 0x1d, 0x2a, 0x3a, 0x4a, 0x6e]
    sw = 20
    x0 = (W - len(grays) * sw) // 2
    for i, g in enumerate(grays):
        d.rectangle((x0 + i * sw, y, x0 + i * sw + sw - 3, y + 16), fill=(g, g, g))
        d.text((x0 + i * sw + (sw - 3) / 2, y + 26), f"{g:02x}", font=font(SANS, 9), fill=LABEL, anchor="mm")

    # Text size samples in the final styles.
    y += 40
    d.text((96, y), "128  13px", font=font(MONO, 13), fill=(62, 207, 142), anchor="mt", features=["ss09"])
    d.text((96, y + 20), "STEPS 14px", font=font(SANS, 14), fill=(0x4a, 0x4a, 0x4a), anchor="mt")
    d.text((96, y + 40), "RAIN", font=font(SANS, 14), fill=(0x4e, 0xa6, 0xff), anchor="mt")
    d.text((96, y + 58), "12:00", font=font(MONO, 28), fill=WHITE, anchor="mt", features=["ss09"])

    bg.save(img / "background.png")
    bg.convert("RGB").save(img / "preview.png")
    ET.indent(screen_root)
    ET.ElementTree(screen_root).write(proj / "Probe.fprj", encoding="utf-8", xml_declaration=True)


def aod_face(proj):
    aod = proj / "AOD"
    img = aod / "images"
    img.mkdir(parents=True, exist_ok=True)
    bg = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    ImageDraw.Draw(bg).text((96, 200), "AOD PROBE", font=font(SANS, 14), fill=(0x4a, 0x4a, 0x4a), anchor="mm")
    bg.save(img / "background.png")
    digits, cell, _ = digit_set("a", 40, WHITE, img)
    root = ET.Element("FaceProject", DeviceType="366", Id="167210066")
    screen = ET.SubElement(root, "Screen", Title="Watchface probe AOD", Bitmap="")
    ET.SubElement(screen, "Widget", Shape="30", Name="background", Bitmap="background.png",
                  X="0", Y="0", Width=str(W), Height=str(H), Alpha="255", Visible_Src="0")
    number(screen, "hours", "0811", digits, cell, 96 - 2 * cell - 4, 225, 2, blanking=0, align=0)
    number(screen, "minutes", "1011", digits, cell, 96 + 4, 225, 2, blanking=0, align=0)
    ET.indent(root)
    ET.ElementTree(root).write(aod / "ProbeAOD.fprj", encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    out = Path(sys.argv[1]).resolve()
    proj = out / "project"
    main_face(proj)
    aod_face(proj)
    print(f"ok {proj}")
