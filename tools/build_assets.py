"""Rasterise flag SVGs (flag-icons, MIT) and convert the Anton font (OFL) into assets/.

Usage: python tools/build_assets.py <flag-icons package dir> <anton .woff file>
"""
import sys
from pathlib import Path

import cairosvg
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
flag_pkg, woff = Path(sys.argv[1]), Path(sys.argv[2])

for kind, (w, h) in {"1x1": (256, 256), "4x3": (160, 120)}.items():
    out = ROOT / "assets" / "flags" / kind
    out.mkdir(parents=True, exist_ok=True)
    for svg in sorted((flag_pkg / "flags" / kind).glob("*.svg")):
        if len(svg.stem) != 2:  # skip regional/organisation variants
            continue
        cairosvg.svg2png(url=str(svg), write_to=str(out / f"{svg.stem}.png"),
                         output_width=w, output_height=h)

font = TTFont(str(woff))
font.flavor = None
(ROOT / "assets" / "fonts").mkdir(parents=True, exist_ok=True)
font.save(str(ROOT / "assets" / "fonts" / "Anton-Regular.ttf"))
print("assets built")
