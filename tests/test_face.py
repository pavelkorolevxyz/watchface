"""Build the face once, render fixed states and compare them with reviewed PNGs.

A layout change shows up as a failing state. Look at the new images in the pytest temp
folder, and if they are right, refresh the references: UPDATE_GOLDEN=1 uv run pytest
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "face"))
from simulate import render  # noqa: E402

GOLDEN = ROOT / "tests" / "golden"
PACKER = ROOT / "tools" / "miband9-face-packer"
BASE = {"0811": 10, "1011": 9, "2012": 6, "1012": 12, "1812": 6, "2031": -5, "3031": 15,
        "0841": 76, "0822": 72, "1022": 0, "0821": 8432, "2041": 1}
STATES = {
    "rest": {},
    "training": {"0822": 128, "1022": 3, "2031": 24, "3031": 0, "0841": 100},
    "limit": {"0822": 176, "1022": 1, "3031": 8, "2031": 12},
    "low-battery-no-phone": {"0841": 12, "2041": 0, "0822": 55, "3031": 4, "2031": 31},
    "september-30": {"1012": 9, "1812": 30, "2012": 2, "0811": 23, "1011": 59, "0821": 12},
}


@pytest.fixture(scope="session")
def project(tmp_path_factory):
    out = tmp_path_factory.mktemp("build")
    subprocess.run([sys.executable, ROOT / "face" / "make_face.py", out, "--id", "123456789"], check=True)
    return out / "project"


def compare(name, image, tmp_path):
    ref = GOLDEN / f"{name}.png"
    if os.environ.get("UPDATE_GOLDEN") or not ref.exists():
        image.save(ref)
        pytest.skip(f"wrote {ref.name}")
    got = tmp_path / f"{name}.png"
    image.save(got)
    diff = ImageChops.difference(Image.open(ref).convert("RGB"), image).convert("L")
    changed = diff.point(lambda v: 255 if v > 8 else 0).histogram()[255]
    assert changed == 0, f"{name}: {changed} px differ from {ref.name}, see {got}"


@pytest.mark.parametrize("state", STATES)
def test_main_screen(project, state, tmp_path):
    compare(state, render(project / "watchface.fprj", {**BASE, **STATES[state]}), tmp_path)


def test_aod(project, tmp_path):
    compare("aod", render(project / "AOD" / "watchfaceAOD.fprj", BASE), tmp_path)


def test_packs_and_passes_gadgetbridge_check(project, tmp_path):
    face = tmp_path / "test.face"
    subprocess.run([sys.executable, PACKER / "pack_face.py", project, face, "--id", "123456789"], check=True)
    out = subprocess.run([sys.executable, PACKER / "validate_gb.py", face], check=True,
                         capture_output=True, text=True).stdout
    assert '"gb_parse": "PASS"' in out and '"id": "123456789"' in out


def test_rejects_bad_id(tmp_path):
    r = subprocess.run([sys.executable, ROOT / "face" / "make_face.py", tmp_path, "--id", "12"],
                       capture_output=True, text=True)
    assert r.returncode != 0 and "9 digits" in r.stderr
