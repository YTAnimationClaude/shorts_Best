"""Render channel-page art: 3 profile pictures, 3 banners and a video watermark.

Usage: python tools/make_branding.py "CHANNEL NAME" "TAGLINE" [final|all|profile|banner]

`final` renders the chosen designs (profile.png, banner.png, watermark_150.png);
`all` renders every option for comparison.

Banner is 2560x1440; everything essential sits in the central 1546x423 safe area,
which is the only part shown on phones and desktop.
"""
import math
import os
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import bpy  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from simarena import render_blender as rb  # noqa: E402

FONT = str(ROOT / "assets/fonts/Anton-Regular.ttf")
GOLD, WHITE, NAVY = (255, 205, 40), (255, 255, 255), (10, 14, 38)
FLAGS = ["us", "br", "in", "jp", "de", "mx", "tr", "ph"]
OUT = ROOT / "out" / "branding"
LENS = 85.0


def font(size):
    return ImageFont.truetype(FONT, size)


def fit(text, size, max_w):
    while font(size).getlength(text) > max_w:
        size -= 4
    return font(size)


def draw_text(d, xy, s, f, fill=WHITE, stroke=10, anchor="mm"):
    d.text(xy, s, font=f, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0), anchor=anchor)


def tex_checker(path, n=6):
    img = Image.new("RGB", (512, 512), (245, 245, 245))
    d = ImageDraw.Draw(img)
    c = 512 // n
    for i in range(n):
        for j in range(n):
            if (i + j) % 2:
                d.rectangle((i * c, j * c, (i + 1) * c, (j + 1) * c), fill=(12, 12, 16))
    img.save(path)
    return str(path)


def tex_monogram(path, initials):
    img = Image.new("RGB", (512, 512), NAVY)
    d = ImageDraw.Draw(img)
    d.ellipse((40, 40, 472, 472), outline=GOLD, width=22)
    d.text((256, 262), initials, font=fit(initials, 250, 330), fill=GOLD, anchor="mm")
    img.save(path)
    return str(path)


def render(name, size, w_vis, marble_r, marbles, statics=(), center=(0.0, 0.0), samples=96, finish_y=-200.0):
    """marbles: list of (texture_path, x, y, angle). Returns an RGBA PIL image."""
    path = OUT / "raw" / f"{name}.png"
    if os.environ.get("BRANDING_REUSE") and path.exists():   # text-only changes need no re-render
        return Image.open(path).convert("RGBA")
    w, h = size
    hw = 60.0
    bundle = {
        "course": {"half_w": hw, "marble_r": marble_r, "statics": list(statics), "spinners": [],
                   "top_y": 30, "finish_y": finish_y, "floor_y": -210},
        "view": {"lens": LENS, "dist": 10.0},
        "entrants": [{"code": f"m{i}", "flag_1x1": m[0]} for i, m in enumerate(marbles)],
    }
    scene, cam, obs, _, _ = rb.build_scene(bundle, SimpleNamespace(samples=samples, scale=1.0))
    scene.render.resolution_x, scene.render.resolution_y = w, h
    half_tan = 18.0 / LENS                      # the longer side maps to the 36 mm sensor
    long_units = w_vis if w >= h else w_vis * h / w
    cam.location = (center[0], -(long_units / 2) / half_tan, center[1])
    for ob, (_, x, y, ang) in zip(obs, marbles):
        ob.location, ob.rotation_euler = (x, 0, y), (0, -ang, 0)
    path = OUT / "raw" / f"{name}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    return Image.open(path).convert("RGBA")


def flag(code):
    return str(ROOT / "assets/flags/1x1" / f"{code}.png")


def vignette(img, strength=0.55):
    w, h = img.size
    small = Image.new("L", (64, 64))
    px = small.load()
    for y in range(64):
        for x in range(64):
            r = math.hypot((x - 31.5) / 32, (y - 31.5) / 32)
            px[x, y] = int(255 * min(1.0, max(0.0, (r - 0.55) / 0.75)) * strength)
    ov = Image.new("RGBA", (w, h), (2, 3, 10, 255))
    ov.putalpha(small.resize((w, h), Image.BICUBIC))
    img.alpha_composite(ov)


def profile_final():
    """The chosen profile picture (flag cluster) plus a matching 150x150 watermark."""
    ms = [(flag("br"), 0, 0, 0.0)]
    for k, code in enumerate(["us", "in", "jp", "de", "mx", "tr"]):
        a = math.pi / 2 + k * math.pi / 3
        ms.append((flag(code), 0.56 * math.cos(a), 0.56 * math.sin(a), 0.0))
    p = render("p3", (800, 800), 2.0, 0.27, ms, samples=128)
    vignette(p)
    p.convert("RGB").save(OUT / "profile.png")
    mask = Image.new("L", (800, 800), 0)
    ImageDraw.Draw(mask).ellipse((60, 60, 740, 740), fill=255)
    wm = p.copy()
    wm.putalpha(mask)
    wm.crop((60, 60, 740, 740)).resize((150, 150), Image.LANCZOS).save(OUT / "watermark_150.png")


def banner_final(name, tagline):
    """The chosen banner (name left, 2x4 marbles right)."""
    W, H, w_vis = 2560, 1440, 16.0
    cx, cy = W // 2, H // 2
    deco = pegs([-7.8 + 1.2 * i for i in range(14)], [-4.0, -3.1, -2.2, 2.2, 3.1, 4.0])
    ms = [(flag(c), 0.95 + 1.1 * (i % 4), 0.56 - 1.12 * (i // 4), 0.0) for i, c in enumerate(FLAGS)]
    ms += [(flag("gb"), -6.6, 2.7, 0.4), (flag("fr"), 6.5, -2.8, -0.3), (flag("kr"), -5.4, -3.5, 0.2),
           (flag("ar"), 5.6, 3.4, 0.5), (flag("it"), -7.1, -1.0, -0.5), (flag("ng"), 7.2, 0.9, 0.1)]
    b = render("b1", (W, H), w_vis, 0.5, ms, deco, samples=64)
    vignette(b, 0.45)
    d = ImageDraw.Draw(b)
    if " " in name:
        words = name.split(" ", 1)
        f = fit(max(words, key=len), 168, 800)
        draw_text(d, (cx - 740, cy - 108), words[0], f, WHITE, 12, "lm")
        draw_text(d, (cx - 740, cy + 50), words[1], f, GOLD, 12, "lm")
        draw_text(d, (cx - 736, cy + 165), tagline, fit(tagline, 44, 800), WHITE, 5, "lm")
    else:   # one-word name: a single large line with the tagline in gold underneath
        draw_text(d, (cx - 740, cy - 40), name, fit(name, 230, 750), WHITE, 12, "lm")
        draw_text(d, (cx - 736, cy + 130), tagline, fit(tagline, 64, 800), GOLD, 6, "lm")
    b.convert("RGB").save(OUT / "banner.png")
    g = b.copy()
    ImageDraw.Draw(g).rectangle((cx - 773, cy - 211, cx + 773, cy + 211), outline=(255, 60, 60, 255), width=5)
    g.convert("RGB").resize((1280, 720), Image.LANCZOS).save(OUT / "banner_safe_area_check.png")


def profile_pics(initials):
    tmp = OUT / "raw"
    tmp.mkdir(parents=True, exist_ok=True)
    # P1: checkered-flag marble
    p = render("p1", (800, 800), 2.0, 0.66, [(tex_checker(tmp / "checker.png"), 0, 0, 0.35)])
    vignette(p)
    p.convert("RGB").save(OUT / "profile_1_checkered.png")
    # watermark: same marble, transparent outside the circle, 150x150
    mask = Image.new("L", (800, 800), 0)
    ImageDraw.Draw(mask).ellipse((130, 130, 670, 670), fill=255)
    wm = p.copy()
    wm.putalpha(mask)
    wm.crop((130, 130, 670, 670)).resize((150, 150), Image.LANCZOS).save(OUT / "watermark_150.png")
    # P2: monogram marble
    p = render("p2", (800, 800), 2.0, 0.66, [(tex_monogram(tmp / "mono.png", initials), 0, 0, 0.0)])
    vignette(p)
    p.convert("RGB").save(OUT / "profile_2_monogram.png")
    # P3: cluster of seven flag marbles
    ms = [(flag("br"), 0, 0, 0.0)]
    for k, code in enumerate(["us", "in", "jp", "de", "mx", "tr"]):
        a = math.pi / 2 + k * math.pi / 3
        ms.append((flag(code), 0.56 * math.cos(a), 0.56 * math.sin(a), 0.0))
    p = render("p3", (800, 800), 2.0, 0.27, ms)
    vignette(p)
    p.convert("RGB").save(OUT / "profile_3_cluster.png")


def pegs(xs, ys, skip_band=1.9):
    out = []
    for j, y in enumerate(ys):
        if abs(y) < skip_band:
            continue
        for x in xs:
            out.append({"type": "circle", "x": x + (0.6 if j % 2 else 0), "y": y, "r": 0.11, "mat": "peg"})
    return out


def banners(name, tagline):
    W, H, w_vis = 2560, 1440, 16.0
    ppu = W / w_vis                                 # 160 px per unit
    cx, cy = W // 2, H // 2
    deco = pegs([-7.8 + 1.2 * i for i in range(14)], [-4.0, -3.1, -2.2, 2.2, 3.1, 4.0])
    r = 0.5

    def stray():
        # a few marbles outside the safe area for TV and tablet crops
        return [(flag("gb"), -6.6, 2.7, 0.4), (flag("fr"), 6.5, -2.8, -0.3), (flag("kr"), -5.4, -3.5, 0.2),
                (flag("ar"), 5.6, 3.4, 0.5), (flag("it"), -7.1, -1.0, -0.5), (flag("ng"), 7.2, 0.9, 0.1)]

    # B1: name on the left, 2x4 marbles on the right
    ms = [(flag(c), 0.95 + 1.1 * (i % 4), 0.56 - 1.12 * (i // 4), 0.0) for i, c in enumerate(FLAGS)]
    b = render("b1", (W, H), w_vis, r, ms + stray(), deco, samples=64)
    vignette(b, 0.45)
    d = ImageDraw.Draw(b)
    words = name.split(" ", 1) if " " in name else [name, ""]
    f = fit(max(words, key=len), 168, 820)
    draw_text(d, (cx - 740, cy - 108), words[0], f, WHITE, 12, "lm")
    draw_text(d, (cx - 740, cy + 50), words[1], f, GOLD, 12, "lm")
    draw_text(d, (cx - 736, cy + 165), tagline, fit(tagline, 44, 800), WHITE, 5, "lm")
    b.convert("RGB").save(OUT / "banner_1_name_left.png")

    # B2: centred name, marbles in an arc underneath
    ms = [(flag(c), -3.85 + 1.1 * i, -0.5 + 0.06 * math.cos((i - 3.5) / 3.5 * math.pi), 0.0)
          for i, c in enumerate(FLAGS)]
    b = render("b2", (W, H), w_vis, r, ms + stray(), deco, samples=64)
    vignette(b, 0.45)
    d = ImageDraw.Draw(b)
    draw_text(d, (cx, cy - 118), name, fit(name, 190, 1480), WHITE, 12)
    draw_text(d, (cx, cy + 190), tagline, fit(tagline, 40, 1400), GOLD, 5)
    b.convert("RGB").save(OUT / "banner_2_centred.png")

    # B3: finish-line theme: marbles crossing a checkered strip
    strip_y = -0.56
    ms = [(flag(c), -4.2 + 1.2 * i, strip_y + [0.2, -0.1, 0.25, 0.0, 0.15, -0.2, 0.1, 0.25][i], 0.0)
          for i, c in enumerate(FLAGS)]
    b = render("b3", (W, H), w_vis, r, ms + stray(), deco, samples=64, finish_y=strip_y + 0.26)
    vignette(b, 0.45)
    d = ImageDraw.Draw(b)
    draw_text(d, (cx, cy - 122), name, fit(name, 180, 1480), GOLD, 12)
    b.convert("RGB").save(OUT / "banner_3_finish_line.png")

    # guide: shows the safe area on banner 1 so the crop can be checked
    g = Image.open(OUT / "banner_1_name_left.png").convert("RGBA")
    gd = ImageDraw.Draw(g)
    gd.rectangle((cx - 773, cy - 211, cx + 773, cy + 211), outline=(255, 60, 60, 255), width=5)
    g.convert("RGB").resize((1280, 720), Image.LANCZOS).save(OUT / "banner_safe_area_check.png")


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "MARBLE NATIONS"
    tagline = sys.argv[2] if len(sys.argv) > 2 else "8 ENTER. 1 WINS. EVERY DAY."
    initials = "".join(w[0] for w in name.split())[:2]
    OUT.mkdir(parents=True, exist_ok=True)
    which = sys.argv[3] if len(sys.argv) > 3 else "all"
    if which == "final":
        profile_final()
        banner_final(name, tagline)
    if which in ("all", "profile"):
        profile_pics(initials)
    if which in ("all", "banner"):
        banners(name, tagline)
    print("branding written to", OUT)


if __name__ == "__main__":
    main()
