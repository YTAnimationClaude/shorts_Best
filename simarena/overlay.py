"""2D overlay (title, live ranking strip, winner card) composited over the render."""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT = str(ROOT / "assets" / "fonts" / "Anton-Regular.ttf")
W, H = 1080, 1920
GOLD = (255, 205, 40)


def _font(size):
    return ImageFont.truetype(FONT, size)


def _rounded(img, radius):
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, img.size[0] - 1, img.size[1] - 1), radius, fill=255)
    out = img.convert("RGBA")
    out.putalpha(mask)
    return out


def _ease_out_back(t):
    t = max(0.0, min(1.0, t))
    c = 1.70158
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


class Overlay:
    def __init__(self, bundle):
        self.b = bundle
        self.fps = bundle["sim"]["fps"]
        self.n = len(bundle["entrants"])
        self.title = bundle["title"]
        self.flags = [Image.open(e["flag_4x3"]).convert("RGB") for e in bundle["entrants"]]
        self.slot_w = min(124, (W - 60) // self.n)
        self.x0 = (W - self.slot_w * self.n) // 2
        self.pos = None  # smoothed slot position per entrant
        self.title_size = 92
        while _font(int(self.title_size * 1.12)).getlength(self.title) > W - 80:
            self.title_size -= 4
        # static top gradient so text stays readable over any background
        grad = Image.new("L", (1, 520))
        for y in range(520):
            grad.putpixel((0, y), int(215 * (1 - y / 520) ** 1.4))
        self.shade = Image.new("RGBA", (W, 520), (4, 6, 16, 255))
        self.shade.putalpha(grad.resize((W, 520)))
        self.winner = bundle["stats"]["winner"]
        self.win_frame = int(math.ceil(bundle["sim"]["finish_t"][self.winner] * self.fps))

    def _text(self, d, xy, text, font, fill=(255, 255, 255), stroke=6, anchor="mm"):
        d.text(xy, text, font=font, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0), anchor=anchor)

    def frame(self, f):
        """Return the RGBA overlay for video frame f. Must be called in frame order."""
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ov.alpha_composite(self.shade, (0, 0))
        d = ImageDraw.Draw(ov)
        t = f / self.fps

        # title, with a quick pop at the very start
        s = 1.0 + 0.12 * max(0.0, 1 - t / 0.5)
        self._text(d, (W // 2, 205), self.title, _font(int(self.title_size * s)), stroke=8)

        # ranking strip
        rank = self.b["sim"]["ranks"][min(f, self.b["sim"]["n_frames"] - 1)]
        target = [0] * self.n
        for place, idx in enumerate(rank):
            target[idx] = place
        if self.pos is None:
            self.pos = [float(p) for p in target]
        else:
            self.pos = [p + (tg - p) * 0.22 for p, tg in zip(self.pos, target)]
        y_flag = 318
        fw, fh = self.slot_w - 20, int((self.slot_w - 20) * 0.75)
        for place in range(self.n):
            cx = self.x0 + place * self.slot_w + self.slot_w // 2
            self._text(d, (cx, y_flag - 24), str(place + 1), _font(34),
                       fill=GOLD if place == 0 else (200, 205, 220), stroke=4)
        for idx in sorted(range(self.n), key=lambda i: -self.pos[i]):  # leader drawn last, on top
            cx = self.x0 + self.pos[idx] * self.slot_w + self.slot_w / 2
            lead = target[idx] == 0
            k = 1.14 if lead else 1.0
            w2, h2 = int(fw * k), int(fh * k)
            flag = _rounded(self.flags[idx].resize((w2, h2), Image.LANCZOS), 10)
            x, y = int(cx - w2 / 2), int(y_flag + fh / 2 - h2 / 2)
            d.rounded_rectangle((x - 4, y - 4, x + w2 + 3, y + h2 + 3), 13,
                                fill=GOLD if lead else (10, 12, 24))
            ov.alpha_composite(flag, (x, y))
            self._text(d, (cx, y_flag + fh + 26), self.b["entrants"][idx]["code3"], _font(30),
                       fill=GOLD if lead else (255, 255, 255), stroke=4)

        # winner card
        if f >= self.win_frame:
            tt = (f - self.win_frame) / self.fps
            k = _ease_out_back(tt / 0.35)
            ent = self.b["entrants"][self.winner]
            card = Image.new("RGBA", (W, 620), (0, 0, 0, 0))
            cd = ImageDraw.Draw(card)
            cd.rounded_rectangle((70, 10, W - 70, 610), 48, fill=(6, 8, 20, 225), outline=GOLD, width=8)
            fl = _rounded(self.flags[self.winner].resize((340, 255), Image.LANCZOS), 22)
            card.alpha_composite(fl, ((W - 340) // 2, 60))
            name = ent["name"]
            size = 150
            while _font(size).getlength(name) > W - 220:
                size -= 6
            self._text(cd, (W // 2, 400), name, _font(size), fill=GOLD, stroke=8)
            self._text(cd, (W // 2, 530), "WINS!", _font(96), stroke=8)
            if k != 1.0:
                cw, ch = max(2, int(W * k)), max(2, int(620 * k))
                card = card.resize((cw, ch), Image.LANCZOS)
            ov.alpha_composite(card, ((W - card.size[0]) // 2, 880 - card.size[1] // 2))
            if tt > 0.8:
                self._text(d, (W // 2, 1290), "WHO DID YOU PICK?", _font(64), stroke=7)
        return ov

    def compose(self, f, render_img):
        base = render_img.convert("RGB")
        if base.size != (W, H):
            base = base.resize((W, H), Image.LANCZOS)
        base = base.convert("RGBA")
        base.alpha_composite(self.frame(f))
        return base.convert("RGB")
