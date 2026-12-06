#!/usr/bin/env python3
"""Render the face's icon SVGs to white PNG masks, so the face build needs only Pillow.

The generator tints a mask and downsamples it 4x. Run this only after changing an SVG
or an icon size; it needs rsvg-convert (librsvg). Usage: python3 tools/render_icons.py
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "face"))
from make_face import ICONS, ICON_SIZES, SS  # noqa: E402

for name, size in ICON_SIZES.items():
    px = size * SS
    svg = (ICONS / f"{name}.svg").read_text().replace("currentColor", "#ffffff")
    png = subprocess.run(["rsvg-convert", "-w", str(px), "-h", str(px)],
                         input=svg.encode(), capture_output=True, check=True).stdout
    (ICONS / f"{name}@{px}.png").write_bytes(png)
    print(f"{name}@{px}.png")
