#!/usr/bin/env python3
"""Copy a built face project into the showcase site as face.js plus images.

The page draws the real band images, so it never drifts from the build. face.js is a
plain script (window.FACE = ...) so the page also works when opened from disk.
Usage: python3 tools/export_site.py <build>/site/project site/face
"""
import json
import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def screen(fprj, prefix):
    widgets = []
    for w in ET.parse(fprj).getroot().iter("Widget"):
        shape = w.get("Shape")
        item = {"name": w.get("Name"), "shape": int(shape), "x": int(w.get("X")), "y": int(w.get("Y"))}
        if shape == "30":
            item["bitmap"] = prefix + w.get("Bitmap")
        elif shape == "31":
            item["src"] = w.get("Index_Src")
            item["frames"] = [[int(e.split(")")[0][1:]), prefix + e.split(":", 1)[1]]
                              for e in w.get("BitmapList").split("|")]
        elif shape == "32":
            item.update(src=w.get("Value_Src"), digits=int(w.get("Digits")),
                        align=int(w.get("Alignment")), blanking=w.get("Blanking") == "0",
                        glyphs=[prefix + n for n in w.get("BitmapList").split("|")])
        else:
            raise SystemExit(f"unsupported widget shape {shape} in {fprj}")
        widgets.append(item)
    return widgets


def main(proj, out):
    proj, out = Path(proj), Path(out)
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(proj / "images", out / "images")
    shutil.copytree(proj / "AOD" / "images", out / "aod")
    root = ET.parse(next(proj.glob("*.fprj"))).getroot()
    from PIL import Image
    bg = next(root.iter("Widget")).get("Bitmap")
    data = {"id": root.get("Id"), "scale": Image.open(proj / "images" / bg).width // 192,
            "main": screen(next(proj.glob("*.fprj")), "images/"),
            "aod": screen(next((proj / "AOD").glob("*.fprj")), "aod/")}
    (out / "face.js").write_text("window.FACE = " + json.dumps(data, separators=(",", ":")) + ";\n")
    print(f"ok {out}: {len(data['main'])} widgets, {len(data['aod'])} on AOD")


if __name__ == "__main__":
    main(*sys.argv[1:3])
