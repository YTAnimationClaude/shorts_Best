"""2D overlay (title, live standings, winner card) composited over the render.
One class per style; `Overlay(bundle)` picks the right one."""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT = str(ROOT / "assets" / "fonts" / "Anton-Regular.ttf")
W, H = 1080, 1920
GOLD = (255, 205, 40)
_fonts = {}


def _font(size):
    if size not in _fonts:
        _fonts[size] = ImageFont.truetype(FONT, size)
    return _fonts[size]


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


class _Base:
    title_y = 205
    card_y = 880

    def __init__(self, bundle):
        self.b = bundle
        self.sim = bundle["sim"]
        self.fps = self.sim["fps"]
        self.n = len(bundle["entrants"])
        self.title = bundle["title"]
        self.subtitle = bundle.get("subtitle", "")
        self.win_text = bundle.get("win_text", "WINS!")
        self.cta = bundle.get("cta", "WHO DID YOU PICK?")
        self.flags = [Image.open(e["flag_4x3"]).convert("RGB") for e in bundle["entrants"]]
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
        self.win_frame = int(math.ceil(bundle["stats"]["t_win"] * self.fps))

    def _text(self, d, xy, text, font, fill=(255, 255, 255), stroke=6, anchor="mm"):
        d.text(xy, text, font=font, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0), anchor=anchor)

    def _start(self, f):
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ov.alpha_composite(self.shade, (0, 0))
        d = ImageDraw.Draw(ov)
        s = 1.0 + 0.12 * max(0.0, 1 - (f / self.fps) / 0.5)     # quick pop at the very start
        self._text(d, (W // 2, self.title_y), self.title, _font(int(self.title_size * s)), stroke=8)
        if self.subtitle:
            size = 44
            while _font(size).getlength(self.subtitle) > W - 70:
                size -= 2
            self._text(d, (W // 2, self.title_y + 82), self.subtitle, _font(size), fill=GOLD, stroke=5)
        return ov, d

    def _strip(self, ov, d, order, labels, y_flag, numbers=True, leader=None):
        """Flags in ranking order, sliding as places change. order[place] = entrant index."""
        slot_w = min(124, (W - 60) // self.n)
        x0 = (W - slot_w * self.n) // 2
        target = [0] * self.n
        for place, idx in enumerate(order):
            target[idx] = place
        if getattr(self, "pos", None) is None:
            self.pos = [float(p) for p in target]
        else:
            self.pos = [p + (tg - p) * 0.22 for p, tg in zip(self.pos, target)]
        fw, fh = slot_w - 20, int((slot_w - 20) * 0.75)
        small = slot_w < 100
        for place in range(self.n if numbers else 0):
            cx = x0 + place * slot_w + slot_w // 2
            self._text(d, (cx, y_flag - 24), str(place + 1), _font(28 if small else 34),
                       fill=GOLD if place == 0 else (200, 205, 220), stroke=4)
        for idx in sorted(range(self.n), key=lambda i: -self.pos[i]):  # leader drawn last, on top
            cx = x0 + self.pos[idx] * slot_w + slot_w / 2
            lead = target[idx] == 0 if leader is None else idx == leader
            k = 1.14 if lead else 1.0
            w2, h2 = int(fw * k), int(fh * k)
            flag = _rounded(self.flags[idx].resize((w2, h2), Image.LANCZOS), 10)
            x, y = int(cx - w2 / 2), int(y_flag + fh / 2 - h2 / 2)
            d.rounded_rectangle((x - 4, y - 4, x + w2 + 3, y + h2 + 3), 13,
                                fill=GOLD if lead else (10, 12, 24))
            ov.alpha_composite(flag, (x, y))
            self._text(d, (cx, y_flag + fh + 26), labels[idx], _font(24 if small else 30),
                       fill=GOLD if lead else (255, 255, 255), stroke=4)

    def _winner_card(self, ov, d, f):
        if f < self.win_frame:
            return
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
        size = 96
        while _font(size).getlength(self.win_text) > W - 220:
            size -= 4
        self._text(cd, (W // 2, 530), self.win_text, _font(size), stroke=8)
        if k != 1.0:
            cw, ch = max(2, int(W * k)), max(2, int(620 * k))
            card = card.resize((cw, ch), Image.LANCZOS)
        ov.alpha_composite(card, ((W - card.size[0]) // 2, self.card_y - card.size[1] // 2))
        if tt > 0.8:
            self._text(d, (W // 2, self.card_y + 410), self.cta, _font(64), stroke=7)

    def compose(self, f, render_img):
        base = render_img.convert("RGB")
        if base.size != (W, H):
            base = base.resize((W, H), Image.LANCZOS)
        base = base.convert("RGBA")
        base.alpha_composite(self.frame(f))
        return base.convert("RGB")


class RaceOverlay(_Base):
    def __init__(self, bundle):
        super().__init__(bundle)
        self.win_frame = int(math.ceil(self.sim["finish_t"][self.winner] * self.fps))
        self.labels = [e["code3"] for e in bundle["entrants"]]

    def frame(self, f):
        """Return the RGBA overlay for video frame f. Must be called in frame order."""
        ov, d = self._start(f)
        rank = self.sim["ranks"][min(f, self.sim["n_frames"] - 1)]
        self._strip(ov, d, rank, self.labels, 318)
        self._winner_card(ov, d, f)
        return ov


class RingOverlay(_Base):
    """Roster of every country (dimmed once it is out) and a big "N LEFT" counter."""
    title_y = 150
    card_y = 1110

    def __init__(self, bundle):
        super().__init__(bundle)
        self.win_frame = self.sim["win_frame"] + int(0.45 * self.fps)
        self.qualify = bundle.get("qualify", 0)
        n = self.n
        self.cols = 8 if n <= 16 else math.ceil(n / 3)
        self.slot = min(124, (W - 60) // self.cols)
        self.fw = self.slot - 8
        self.fh = int(self.fw * 0.75)
        rows = math.ceil(n / self.cols)
        self.pitch = self.fh + 10
        self.top = 268 + (3 * 56 - rows * self.pitch) // 2 if rows < 3 else 268
        order = sorted(range(n), key=lambda i: bundle["entrants"][i]["name"])
        self.cell = {}
        for k, idx in enumerate(order):
            row, col = divmod(k, self.cols)
            in_row = min(self.cols, n - row * self.cols)
            x0 = (W - in_row * self.slot) // 2
            self.cell[idx] = (x0 + col * self.slot + 4, self.top + row * self.pitch)
        rad = max(4, self.fw // 9)
        self.live, self.dead = [], []
        for fl in self.flags:
            small = fl.resize((self.fw, self.fh), Image.LANCZOS)
            self.live.append(_rounded(small, rad))
            dim = ImageEnhance.Brightness(ImageEnhance.Color(small).enhance(0.15)).enhance(0.28)
            self.dead.append(_rounded(dim, rad))
        self.rad = rad
        self.last_alive, self.pop = None, 0
        order = self.sim["out_order"] + [self.sim["winner"]]
        self.qualified = set(order[-self.qualify:]) if self.qualify else set()

    def frame(self, f):
        ov, d = self._start(f)
        f = min(f, self.sim["n_frames"] - 1)
        out = self.sim["out_frame"]
        alive = sum(1 for o in out if o is None or o > f)
        if alive != self.last_alive:
            self.last_alive, self.pop = alive, f
        for idx in range(self.n):
            x, y = self.cell[idx]
            o = out[idx]
            gone = o is not None and o <= f
            through = idx in self.qualified and alive <= self.qualify     # made the cut, even if out later
            if gone and not through:
                ov.alpha_composite(self.dead[idx], (x, y))
                age = (f - o) / self.fps
                if age < 0.35:                                   # red flash as it goes out
                    a = int(200 * (1 - age / 0.35))
                    d.rounded_rectangle((x - 3, y - 3, x + self.fw + 2, y + self.fh + 2), self.rad + 2,
                                        outline=(255, 40, 40, a), width=5)
            else:
                if through or (not gone and alive <= 3):
                    d.rounded_rectangle((x - 4, y - 4, x + self.fw + 3, y + self.fh + 3), self.rad + 3, fill=GOLD)
                ov.alpha_composite(self.live[idx], (x, y))
        if f < self.win_frame:
            k = 1.0 + 0.35 * max(0.0, 1 - (f - self.pop) / (0.25 * self.fps))
            gold = self.qualify and alive <= self.qualify
            text = f"{alive} LEFT"
            if self.qualify and alive <= self.qualify and alive > 1:
                text = f"TOP {alive} - QUALIFIED!" if alive == self.qualify else f"{alive} LEFT"
            self._text(d, (W // 2, 545), text, _font(int(84 * k)), fill=GOLD if gold else (255, 255, 255), stroke=8)
        self._winner_card(ov, d, f)
        return ov


class TerritoryOverlay(_Base):
    """Standings by tile count, a countdown bar, and big digits for the last seconds."""
    title_y = 160
    card_y = 1000

    def __init__(self, bundle):
        super().__init__(bundle)
        self.n_play = self.sim["n_play"]
        self.win_frame = self.n_play + int(0.5 * self.fps)
        self.order = list(range(self.n))
        self.leader = 0
        self.board_y = bundle.get("board_center_px", 1045)

    def frame(self, f):
        ov, d = self._start(f)
        f = min(f, self.sim["n_frames"] - 1)
        counts = self.sim["counts"][min(f, self.n_play)]
        # the lead changes many times a second, so flags keep their places and only the
        # highlight moves (a leader keeps the highlight on a tie)
        if counts[self.leader] < max(counts):
            self.leader = counts.index(max(counts))
        self._strip(ov, d, self.order, [str(c) for c in counts], 296, numbers=False, leader=self.leader)
        left = max(0.0, (self.n_play - f) / self.fps)
        frac = left / (self.n_play / self.fps)
        hot = left <= 5.0
        d.rounded_rectangle((60, 444, W - 60, 468), 12, fill=(10, 12, 24, 230))
        if frac > 0.005:
            d.rounded_rectangle((64, 448, 64 + int((W - 128) * frac), 464), 8,
                                fill=(255, 60, 50) if hot else (255, 255, 255))
        if 0 < left <= 5.0:
            digit = str(int(math.ceil(left)))
            age = math.ceil(left) - left                          # 0..1 within this second
            size = int(430 * (1.0 + 0.25 * max(0.0, 1 - age / 0.25)))
            a = int(150 * (1 - 0.5 * age))
            d.text((W // 2, self.board_y), digit, font=_font(size), fill=(255, 255, 255, a),
                   stroke_width=10, stroke_fill=(0, 0, 0, a), anchor="mm")
        self._winner_card(ov, d, f)
        return ov


def Overlay(bundle):
    return {"ring": RingOverlay, "territory": TerritoryOverlay}.get(bundle.get("style", "race"), RaceOverlay)(bundle)
