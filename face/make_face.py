#!/usr/bin/env python3
"""Watchface for Xiaomi Smart Band 9: writes a Mi Create project (.fprj + images) for the packer.

The band has no conditional visibility, so every "show only when" from the mockup
is an image list with transparent frames:
  - battery arc and the low battery percent: one list on 0841, 101 frames
  - heart rate arc: zone colored full arc (1022) under a black mask indexed by bpm (0822)
  - heart rate number: zone colored block (1022) under a black stencil with
    transparent digits indexed by bpm (0822), fully black below 70
  - weather word: list on 3031, only rain, snow and storm codes get a word
  - NO PHONE: list on 2041

Two things differ from the mockup because the band cannot center two widgets as one:
  - the date is "DEC 06" (month list plus zero-padded day number): a fixed-width day keeps it
    centered within a few px; "DEC 6" or a full month name would sit off center
  - the temperature number is right aligned against a fixed degree sign

Usage: python3 face/make_face.py <out-dir> [--id <9 digits>]
The Makefile runs this and then packs <out-dir>/project with tools/miband9-face-packer.
"""
import argparse
import math
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, features

if not features.check("raqm"):
    raise SystemExit("Pillow has no libraqm: letter spacing and the ss09 zero need it. Install FriBiDi (libfribidi0 on Debian and Ubuntu).")

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "assets" / "fonts"
ICONS = ROOT / "assets" / "icons"  # white masks rendered from the SVGs by tools/render_icons.py
MONO = str(FONTS / "GeistMono-SemiBold.ttf")
SANS = str(FONTS / "Geist-Medium.ttf")
W, H = 192, 490
CX = 96
DEFAULT_ID = "167210080"  # 9 digits; the band keys installed faces by it, so bump it for every release
FACE_ID = DEFAULT_ID

WHITE = "#eeeeee"
GRAY_ARC = "#444444"        # full-length track under the arcs; #1d1d1d was invisible on the band
GRAY_TEXT = "#b4b4b4"      # weekday, date, labels, resting heart rate number; #4a4a4a was too dark on the band
RED = "#ff3f4d"
ZONE = {  # 1022 as Mi Create documents it; 0 is rest (seen on the band)
    0: None, 1: RED, 2: "#ff8a3d", 3: "#f2b84b", 4: "#3ecf8e", 5: None, 6: None,
}
COND = {"RAIN": "#4ea6ff", "SNOW": "#a9dcff", "STORM": "#b98cff"}
WEATHER_WORD = {**{c: "RAIN" for c in (3, 7, 8, 9, 10, 11, 12, 19, 21, 22, 23, 24, 25)},
                **{c: "SNOW" for c in (6, 13, 14, 15, 16, 17, 26, 27, 28, 33)},
                **{c: "STORM" for c in (4, 5)}}
WEATHER_CODES = list(range(34)) + [99]
WEEKDAYS = ["SUNDAY", "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY"]
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]

# Preview values: Saturday Dec 6, 10:09, -5° snow, 76 % battery, 128 bpm aerobic.
SAMPLE = {"0811": 10, "1011": 9, "2012": 6, "1012": 12, "1812": 6, "2031": -5, "3031": 15,
          "0841": 76, "0822": 128, "1022": 3, "0821": 8432, "2041": 1}

R_ARC, STROKE = 84, 5
ARC_EXT = 110  # straight runs that continue both arcs along the screen sides, px

# Sizes and line box tops (CSS line-height:1). Bigger than the mockup: on the band
# 14 px gray text was hard to read and the blocks left empty bands around the time.
# Scale taken from Xiaomi's own faces for this band: time digits 65-75 px of ink,
# small numbers 17-21 px, secondary text #ccc. Geist Mono digit ink is 0.74 em.
TIME_CENTER = 245
TIME_SIZE = 72
CAPS_SIZE, CAPS_TRACK, CAPS_GAP = 20, 0.05, 16   # weekday and date, gap to the time's ink
VALUE_SIZE = 28                                  # temperature and steps
LABEL_SIZE = 18                                  # weather word, STEPS, NO PHONE
SMALL_SIZE = 20                                  # heart rate and battery numbers
TEMP_TOP, WORD_TOP = 63, 97                      # mirror of STEPS and the steps number at the bottom
STEPS_TOP, STEPS_LABEL_TOP = 374, 408
BATT_NUM_TOP, HR_NUM_TOP = 25, 446               # 13 px of air to the arc, both
PHONE_TOP = 331                                  # centered between the date and the steps
BATT_CY, HR_CY = 96, H - 96
HR_MIN, HR_MAX, HR_NUM_MIN, HR_TOP = 40, 180, 70, 220
SS = 4  # supersampling for arcs
K = 1   # output scale: 1 for the band; the showcase site renders the same layout bigger

SCALED = ["W", "H", "CX", "R_ARC", "STROKE", "ARC_EXT", "TIME_CENTER", "TIME_SIZE", "CAPS_SIZE", "CAPS_GAP",
          "VALUE_SIZE", "LABEL_SIZE", "SMALL_SIZE", "TEMP_TOP", "WORD_TOP", "STEPS_TOP", "STEPS_LABEL_TOP",
          "BATT_NUM_TOP", "HR_NUM_TOP", "PHONE_TOP", "BATT_CY", "HR_CY"]


def px(v):
    """A length in band pixels, at the output scale."""
    return v * K


def configure(scale):
    """Multiply every band-pixel constant by `scale`. Call once, before drawing."""
    global K, SS, TRACK_HALF
    g = globals()
    for name in SCALED:
        g[name] = g[name] * scale
    K = scale
    SS = 2  # the canvas is already scale times bigger
    TRACK_HALF = math.pi * R_ARC / 2 + ARC_EXT


def font(path, size):
    return ImageFont.truetype(path, size, layout_engine=ImageFont.Layout.RAQM)


def rgba(hex_, a=255):
    h = hex_.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (a,)


def baseline(top, size, path):
    """Baseline of a CSS line-height:1 box that starts at `top`."""
    asc, desc = font(path, size).getmetrics()
    return top + (size - asc - desc) / 2 + asc


def tracked_width(text, f, tracking):
    return sum(f.getlength(ch, features=["ss09"]) + tracking for ch in text)


def draw_tracked(d, x, y, text, f, fill, tracking):
    """Left edge x, baseline y. CSS letter-spacing adds after every glyph, the last one too."""
    for ch in text:
        d.text((x, y), ch, font=f, fill=fill, anchor="ls", features=["ss09"])
        x += f.getlength(ch, features=["ss09"]) + tracking


def label(d, top, text, color, size=None, path=SANS, tracking_em=0.08):
    size = size or LABEL_SIZE
    f = font(path, size)
    tr = size * tracking_em
    w = tracked_width(text, f, tr)
    draw_tracked(d, CX - w / 2, baseline(top, size, path), text, f, color, tr)


ICON_SIZES = {"battery-low": 19, "heart-fill": 15}  # px on the band; masks are 4 times bigger


def icon(name, color):
    size = px(ICON_SIZES[name])
    mask = Image.open(ICONS / f"{name}@{ICON_SIZES[name] * 4}.png").getchannel("A")
    im = Image.new("RGBA", mask.size, rgba(color))
    im.putalpha(mask)
    return im if mask.width == size else im.resize((size, size), Image.LANCZOS)


def small_row(text, ico, color):
    """Icon, 3 px gap, mono number: the heart rate and battery rows, in a strip 30 px tall."""
    size = SMALL_SIZE
    f = font(MONO, size)
    tr = -0.03 * size
    tw = tracked_width(text, f, tr)
    ico_size = px(ICON_SIZES[ico])
    total = ico_size + px(3) + tw
    im = Image.new("RGBA", (W, px(30)), (0, 0, 0, 0))
    x0 = CX - total / 2
    ic = icon(ico, color)
    # flex align-items:center: the icon is centered on the line box starting at y 4
    im.alpha_composite(ic, (round(x0), round(px(4) + (size - ico_size) / 2)))
    draw_tracked(ImageDraw.Draw(im), x0 + ico_size + px(3), baseline(px(4), size, MONO), text, f, color, tr)
    return im


def track(top, d0, d1, color, stroke=None, box=None):
    """Part of an arc track from distance d0 to d1 px away from its middle, on both sides.

    The track is the half circle (top or bottom) plus ARC_EXT px straight down (top) or up (bottom)
    along the screen sides, the same path the mockup draws with a centered SVG dash."""
    stroke = stroke or STROKE
    q = math.pi * R_ARC / 2  # quarter circle length
    cy = BATT_CY if top else HR_CY
    big = Image.new("L", (W * SS, H * SS), 0)
    dr = ImageDraw.Draw(big)
    a0, a1 = min(d0, q) / q * 90, min(d1, q) / q * 90
    if a1 > a0:
        r = (R_ARC + stroke / 2) * SS
        bb = (CX * SS - r, cy * SS - r, CX * SS + r, cy * SS + r)
        mid = 270 if top else 90
        for lo, hi in ((mid - a1, mid - a0), (mid + a0, mid + a1)):
            dr.arc(bb, lo, hi, fill=255, width=round(stroke * SS))
    s0, s1 = max(d0, q) - q, max(d1, q) - q
    if s1 > s0:
        y0, y1 = (cy + s0, cy + s1) if top else (cy - s1, cy - s0)
        for x in (CX - R_ARC, CX + R_ARC):
            dr.rectangle(((x - stroke / 2) * SS, y0 * SS, (x + stroke / 2) * SS - 1, y1 * SS - 1), fill=255)
    im = Image.new("RGBA", (W, H), rgba(color, 0))
    im.putalpha(big.resize((W, H), Image.BOX))
    return im.crop(box) if box else im


TRACK_HALF = math.pi * R_ARC / 2 + ARC_EXT


class Face:
    def __init__(self, proj, title, fprj, preview):
        self.proj = proj
        self.img = proj / "images"
        self.img.mkdir(parents=True, exist_ok=True)
        self.root = ET.Element("FaceProject", DeviceType="366", Id=FACE_ID)
        self.screen = ET.SubElement(self.root, "Screen", Title=title, Bitmap="preview.png" if preview else "")
        self.fprj = fprj
        self.saved = {}

    def save(self, im, name):
        im.save(self.img / name)
        return name

    def image(self, name, im, x=0, y=0):
        ET.SubElement(self.screen, "Widget", Shape="30", Name=name, Bitmap=self.save(im, f"{name}.png"),
                      X=str(x), Y=str(y), Width=str(im.width), Height=str(im.height),
                      Alpha="255", Visible_Src="0")

    def image_list(self, name, src, frames, x, y):
        """frames: [(value, image)]; identical images share one file."""
        entries = []
        for v, im in frames:
            key = im.tobytes()
            if key not in self.saved:
                self.saved[key] = self.save(im, f"{name}_{len(self.saved)}.png")
            entries.append(f"({v}):{self.saved[key]}")
        w, h = frames[0][1].size
        ET.SubElement(self.screen, "Widget", Shape="31", Name=name, X=str(x), Y=str(y),
                      Width=str(w), Height=str(h), Alpha="255", Visible_Src="0",
                      BitmapList="|".join(entries), Index_Src=src)

    def number(self, name, src, glyphs, x, y, digits, align, blanking=1):
        names = [self.save(g, f"{name}_{i}.png") for i, g in enumerate(glyphs)]
        ET.SubElement(self.screen, "Widget", Shape="32", Name=name, X=str(x), Y=str(y),
                      Width=str(glyphs[0].width * digits), Height=str(glyphs[0].height),
                      Alpha="255", Visible_Src="0", BitmapList="|".join(names), Value_Src=src,
                      Digits=str(digits), Alignment=str(align), Blanking=str(blanking), Spacing="0")

    def write(self):
        ET.indent(self.root)
        ET.ElementTree(self.root).write(self.proj / self.fprj, encoding="utf-8", xml_declaration=True)


def glyph_cells(chars, size, path, color, cell, minus="−"):
    """One image per glyph, all `cell` wide, height = ascent + descent; glyph centered in its cell."""
    f = font(path, size)
    asc, desc = f.getmetrics()
    out = []
    for ch in chars:
        ch = minus if ch == "-" else ch
        im = Image.new("RGBA", (cell, asc + desc), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((cell / 2, asc), ch, font=f, fill=color, anchor="ms", features=["ss09"])
        out.append(im)
    return out, asc


DIGITS = "0123456789"


def core(face, bg):
    """Weekday, time, date: shared by the main screen and AOD."""
    # Time, line box centered on TIME_CENTER. Mono advance 0.6em, letter-spacing -0.05em.
    size = TIME_SIZE
    adv = size * 0.6 - size * 0.05            # 31.9
    cell = round(adv)
    colon_adv = adv - 2 * 0.12 * size         # 17.98
    glyphs, asc = glyph_cells(DIGITS, size, MONO, WHITE, cell)
    l, t, r_, b = font(MONO, size).getbbox("0", anchor="ls", features=["ss09"])
    base = baseline(TIME_CENTER - size / 2, size, MONO)
    top = round(base - asc)
    hx = round(CX - colon_adv / 2 - 2 * cell)
    mx = round(CX + colon_adv / 2)
    face.number("hours", "0811", glyphs, hx, top, 2, align=0, blanking=0)
    face.number("minutes", "1011", glyphs, mx, top, 2, align=0, blanking=0)
    ImageDraw.Draw(bg).text((CX, base), ":", font=font(MONO, size), fill=WHITE, anchor="ms", features=["ss09"])
    ink_top, ink_bottom = base + t, base + b

    # Weekday above the time and date below it, CAPS_GAP from the digits' ink.
    size, tr = CAPS_SIZE, CAPS_SIZE * CAPS_TRACK
    f = font(SANS, size)
    asc, desc = f.getmetrics()
    cap = -f.getbbox("H", anchor="ls")[1]
    wd_base = ink_top - CAPS_GAP
    frames = []
    for i, wd in enumerate(WEEKDAYS):
        im = Image.new("RGBA", (W, asc + desc), (0, 0, 0, 0))
        w = tracked_width(wd, f, tr)
        draw_tracked(ImageDraw.Draw(im), CX - w / 2, asc, wd, f, GRAY_TEXT, tr)
        frames.append((i, im))
    face.image_list("weekday", "2012", frames, 0, round(wd_base - asc))
    dt_base = round(ink_bottom + CAPS_GAP + cap)

    # Date "DEC 06": month right-aligned to a fixed edge, two-digit day left-aligned after a space.
    day_cell = math.ceil(max(f.getlength(c) for c in DIGITS)) + px(1)
    space = f.getlength(" ") + tr
    month_w = max(tracked_width(m, f, tr) for m in MONTHS)
    # Center "MMM DD" with a typical month width and two digits.
    typical = sum(tracked_width(m, f, tr) for m in MONTHS) / 12
    edge = round(CX - (typical + space + 2 * day_cell) / 2 + typical)
    frames = []
    for i, m in enumerate(MONTHS, 1):
        im = Image.new("RGBA", (math.ceil(month_w) + px(2), asc + desc), (0, 0, 0, 0))
        mw = tracked_width(m, f, tr)
        draw_tracked(ImageDraw.Draw(im), im.width - mw, asc, m, f, GRAY_TEXT, tr)
        frames.append((i, im))
    face.image_list("month", "1012", frames, edge - frames[0][1].width, dt_base - asc)
    dglyphs = []
    for ch in DIGITS:
        im = Image.new("RGBA", (day_cell, asc + desc), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((day_cell / 2, asc), ch, font=f, fill=GRAY_TEXT, anchor="ms")
        dglyphs.append(im)
    day_top = dt_base - asc
    face.number("day", "1812", dglyphs, round(edge + space), day_top, 2, align=0, blanking=0)


def main_face(proj):
    face = Face(proj, "Watchface", "watchface.fprj", preview=True)
    bg = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    face.image("background", bg)  # saved again at the end with the static text drawn in

    # Gray tracks show the full scale of both arcs; the value is drawn over them.
    bg.alpha_composite(track(True, 0, TRACK_HALF, GRAY_ARC))
    bg.alpha_composite(track(False, 0, TRACK_HALF, GRAY_ARC))

    # Battery: arc centered at the top, shrinking from both ends. Percent under it below 20.
    box = (0, 0, W, BATT_CY + ARC_EXT + px(2))
    frames = []
    for b in range(101):
        color = RED if b < 20 else WHITE
        im = track(True, 0, TRACK_HALF * b / 100, color, box=box)
        if b < 20:
            im.alpha_composite(small_row(f"{b}%", "battery-low", RED), (0, BATT_NUM_TOP - px(4)))
        frames.append((b, im))
    face.image_list("battery", "0841", frames, 0, 0)

    # Heart rate number: zone colored block under a black stencil with transparent digits.
    nb = (CX - px(36), HR_NUM_TOP - px(2), CX + px(30), HR_NUM_TOP + SMALL_SIZE + px(1))  # clear of the bottom arc
    nw, nh = nb[2] - nb[0], nb[3] - nb[1]
    frames = []
    for z, c in ZONE.items():
        frames.append((z, Image.new("RGBA", (nw, nh), rgba(c or GRAY_TEXT))))
    face.image_list("hr_color", "1022", frames, nb[0], nb[1])
    frames = []
    for v in range(HR_TOP + 1):
        st = Image.new("RGBA", (nw, nh), (0, 0, 0, 255))
        if v >= HR_NUM_MIN:
            row = small_row(str(v), "heart-fill", "#ffffff").crop(
                (nb[0], nb[1] - HR_NUM_TOP + px(4), nb[2], nb[3] - HR_NUM_TOP + px(4)))
            st.putalpha(ImageChops.invert(row.getchannel("A")))
        frames.append((v, st))
    face.image_list("hr_stencil", "0822", frames, nb[0], nb[1])

    # Heart rate arc: full bottom arc in the zone color, then a mask over the part above the bpm:
    # black wider than the stroke to hide the colored edges, with the gray track drawn back on it.
    box = (0, HR_CY - ARC_EXT - px(2), W, H)
    frames = [(z, track(False, 0, TRACK_HALF, c or WHITE, box=box)) for z, c in ZONE.items()]
    face.image_list("hr_arc", "1022", frames, 0, box[1])
    frames = []
    for v in range(HR_TOP + 1):
        k = min(1, max(0, (v - HR_MIN) / (HR_MAX - HR_MIN)))
        # Black over both hidden ends, wider than the stroke to cover antialiased edges.
        im = track(False, TRACK_HALF * k, TRACK_HALF, "#000000", stroke=px(8), box=box)
        im.alpha_composite(track(False, TRACK_HALF * k, TRACK_HALF, GRAY_ARC, box=box))
        frames.append((v, im))
    face.image_list("hr_mask", "0822", frames, 0, box[1])

    core(face, bg)
    d = ImageDraw.Draw(bg)

    # Temperature: 21 px mono, right aligned so the degree sign stays put. "12°" is centered.
    size = VALUE_SIZE
    cell = round(size * 0.6 - size * 0.03)
    glyphs, asc = glyph_cells(DIGITS + "-", size, MONO, WHITE, cell)
    base = baseline(TEMP_TOP, size, MONO)
    right = CX + round(1.5 * cell) - cell
    face.number("temp", "2031", glyphs, right - 3 * cell, round(base - asc), 3, align=2)
    d.text((right + cell / 2, base), "°", font=font(MONO, size), fill=WHITE, anchor="ms")

    # Weather word under the temperature, only for rain, snow, storm.
    words = {}
    for w in (None, *COND):
        im = Image.new("RGBA", (px(120), px(24)), (0, 0, 0, 0))
        if w:
            tmp = Image.new("RGBA", (W, px(28)), (0, 0, 0, 0))
            label(ImageDraw.Draw(tmp), px(4), w, COND[w])
            im = tmp.crop((px(36), px(2), px(156), px(26)))
        words[w] = im
    face.image_list("weather", "3031", [(c, words[WEATHER_WORD.get(c)]) for c in WEATHER_CODES], px(36), WORD_TOP - px(2))

    # Steps: number centered, gray label under it.
    glyphs, asc = glyph_cells(DIGITS, size, MONO, WHITE, cell)
    face.number("steps", "0821", glyphs, CX - round(2.5 * cell), round(baseline(STEPS_TOP, size, MONO) - asc), 5, align=1)
    label(d, STEPS_LABEL_TOP, "STEPS", GRAY_TEXT)

    # NO PHONE between the date and the steps, only when Bluetooth is off.
    off = Image.new("RGBA", (W, px(28)), (0, 0, 0, 0))
    label(ImageDraw.Draw(off), px(4), "NO PHONE", RED)
    face.image_list("phone", "2041", [(0, off), (1, Image.new("RGBA", (W, px(28)), (0, 0, 0, 0)))], 0, PHONE_TOP - px(4))

    face.save(bg, "background.png")
    face.write()
    return face


def aod_face(proj):
    face = Face(proj / "AOD", "Watchface AOD", "watchfaceAOD.fprj", preview=False)
    bg = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    face.image("background", bg)
    core(face, bg)
    face.save(bg, "background.png")
    face.write()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out", type=Path, help="output folder; the project goes to <out>/project")
    ap.add_argument("--id", default=DEFAULT_ID, help=f"9-digit face id (default {DEFAULT_ID})")
    ap.add_argument("--scale", type=int, default=1,
                    help="draw everything this many times bigger; only for the showcase, the band needs 1")
    args = ap.parse_args()
    if not (args.id.isdigit() and len(args.id) == 9):
        ap.error("--id must be 9 digits")
    FACE_ID = args.id
    if args.scale != 1:
        configure(args.scale)
    proj = args.out.resolve() / "project"
    main_face(proj)
    aod_face(proj)
    from simulate import render
    render(proj / "watchface.fprj", SAMPLE).save(proj / "images" / "preview.png")
    print(f"ok {proj}")
