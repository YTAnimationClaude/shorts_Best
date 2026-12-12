"""Render three cover-frame options for an episode: start grid, hero close-up, photo finish.

Usage: python tools/make_covers.py out/ep001/bundle.json
"""
import json
import math
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT = str(ROOT / "assets/fonts/Anton-Regular.ttf")
GOLD, WHITE = (255, 205, 40), (255, 255, 255)
W, H = 1080, 1920


def render(bundle_path, out_dir, frame, samples=40):
    subprocess.run([sys.executable, str(ROOT / "simarena/render_blender.py"), "--", str(bundle_path),
                    str(out_dir), "--scale", "1.0", "--samples", str(samples), "--frames", str(frame)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return Image.open(out_dir / f"f{frame:05d}.png").convert("RGBA")


def shade(img, top=0.0, bottom=0.0):
    """Darken the top and/or bottom so text reads."""
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    px = ov.load()
    for y in range(H):
        a = 0.0
        if top:
            a = max(a, top * max(0.0, 1 - y / 700) ** 1.3)
        if bottom:
            a = max(a, bottom * max(0.0, (y - (H - 800)) / 800) ** 1.3)
        if a:
            for x in range(W):
                px[x, y] = (3, 5, 14, int(255 * a))
    img.alpha_composite(ov)


def text(d, y, s, size, fill=WHITE, stroke=12):
    font = ImageFont.truetype(FONT, size)
    while font.getlength(s) > W - 90:
        size -= 6
        font = ImageFont.truetype(FONT, size)
    d.text((W // 2, y), s, font=font, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0), anchor="mm")


def main():
    bundle_path = Path(sys.argv[1])
    bundle = json.loads(bundle_path.read_text())
    out = bundle_path.parent / "covers"
    out.mkdir(exist_ok=True)
    n, fps = len(bundle["entrants"]), bundle["sim"]["fps"]

    # A: start grid
    a = render(bundle_path, out / "raw_a", 22)
    shade(a, top=0.85, bottom=0.6)
    d = ImageDraw.Draw(a)
    text(d, 250, "PICK YOUR", 190)
    text(d, 460, "COUNTRY", 230, GOLD)
    text(d, 1560, f"{n} COUNTRIES. 1 WINNER.", 96)
    a.convert("RGB").save(out / "cover_A_start_grid.png")

    # B: hero close-up of all marbles (a one-frame custom scene)
    hero = json.loads(bundle_path.read_text())
    layout = [(-0.62, 0.62), (0, 0.62), (0.62, 0.62), (-0.31, 0.0), (0.31, 0.0),
              (-0.62, -0.62), (0, -0.62), (0.62, -0.62)]
    hero["course"].update({"statics": [], "spinners": [], "half_w": 9.0,
                           "top_y": 20, "finish_y": -60, "floor_y": -70})
    hero["sim"]["x"] = [[layout[i % 8][0]] for i in range(n)]
    hero["sim"]["y"] = [[layout[i % 8][1]] for i in range(n)]
    hero["sim"]["angle"] = [[(i * 0.5) % 0.6 - 0.3] for i in range(n)]
    hero["sim"]["spinner_angle"] = []
    hero["cam"] = [0.0]
    hero["n_video_frames"] = 1
    w_vis = 2.5
    hero["view"].update({"w_vis": w_vis, "dist": (w_vis / 2) / ((18.0 / hero["view"]["lens"]) * (1080 / 1920))})
    hero_path = out / "hero_bundle.json"
    hero_path.write_text(json.dumps(hero))
    b = render(hero_path, out / "raw_b", 0, samples=64)
    shade(b, top=0.8, bottom=0.8)
    d = ImageDraw.Draw(b)
    text(d, 230, "WHICH", 170)
    text(d, 420, "COUNTRY", 210, GOLD)
    text(d, 1500, "WINS?", 300)
    b.convert("RGB").save(out / "cover_B_hero.png")

    # C: photo finish, a few frames before the winner crosses
    win = bundle["stats"]["winner"]
    f = max(0, int(bundle["sim"]["finish_t"][win] * fps) - 3)
    c = render(bundle_path, out / "raw_c", f)
    shade(c, top=0.9)
    d = ImageDraw.Draw(c)
    text(d, 240, "PHOTO", 220, GOLD)
    text(d, 470, "FINISH!", 220)
    text(d, 690, "WHO GOT IT?", 110)
    c.convert("RGB").save(out / "cover_C_photo_finish.png")
    print("covers written to", out)


if __name__ == "__main__":
    main()
