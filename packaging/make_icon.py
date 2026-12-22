"""Build OrbiTUS desktop icons from the 1024 px packaging/icon.png master.

Run .venv/bin/python packaging/make_icon.py on macOS to build both formats.
Other platforms build the Windows ICO. Pass --preview for a contact sheet.
The web header and favicon use web/img/logo.svg and web/img/brand.png.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)


def write_icons(master):
    master.save(HERE / "icon.ico", sizes=[(n, n) for n in ICO_SIZES])
    iconutil = shutil.which("iconutil")
    if sys.platform != "darwin" or not iconutil:
        print("iconutil not available: icon.icns not regenerated")
        return

    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "icon.iconset"
        iconset.mkdir()
        for size in (16, 32, 128, 256, 512):
            for scale, suffix in ((1, ""), (2, "@2x")):
                pixels = size * scale
                frame = master.resize((pixels, pixels), Image.Resampling.LANCZOS)
                frame.save(iconset / f"icon_{size}x{size}{suffix}.png")
        subprocess.run([iconutil, "-c", "icns", str(iconset), "-o", str(HERE / "icon.icns")], check=True)


def preview(master):
    sizes = (256, 128, 64, 48, 32, 24, 16)
    pad = 24
    row_height = max(sizes) + 2 * pad
    width = sum(sizes) + (len(sizes) + 1) * pad
    sheet = Image.new("RGB", (width, 2 * row_height), "#ececec")
    sheet.paste("#2b2b2b", (0, row_height, width, row_height * 2))
    x = pad
    for size in sizes:
        frame = master.resize((size, size), Image.Resampling.LANCZOS)
        y = (row_height - size) // 2
        sheet.paste(frame, (x, y), frame)
        sheet.paste(frame, (x, y + row_height), frame)
        x += size + pad
    sheet.save(HERE / "contact-sheet.png")


if __name__ == "__main__":
    with Image.open(HERE / "icon.png") as master:
        write_icons(master)
        if "--preview" in sys.argv:
            preview(master)
