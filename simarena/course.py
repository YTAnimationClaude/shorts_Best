"""Procedural vertical obstacle course.

2D coordinates: x to the right, y up. The course starts at y=0 and descends
towards negative y. Every module is built from circles, thick segments and
motor-driven spinners, with gaps chosen so a marble can never wedge.
"""
import math
import random

HALF_W = 2.6
MARBLE_R = 0.23
MODULE_GAP = 0.7


def _circle(x, y, r, mat):
    return {"type": "circle", "x": x, "y": y, "r": r, "mat": mat}


def _seg(ax, ay, bx, by, r, mat):
    return {"type": "seg", "ax": ax, "ay": ay, "bx": bx, "by": by, "r": r, "mat": mat}


def mod_pegs(rng, y):
    rows = rng.randint(5, 7)
    pitch, row_h, r = HALF_W / 2.5, 0.8, 0.09
    statics = []
    for i in range(rows):
        yy = y - 0.4 - i * row_h
        if i % 2 == 0:  # pegs flush with both walls, so no pocket can form there
            xs = [-HALF_W + pitch * k for k in range(6)]
        else:
            xs = [-1.5 * pitch, -0.5 * pitch, 0.5 * pitch, 1.5 * pitch]
        statics += [_circle(x, yy, r, "peg") for x in xs]
    return statics, [], 0.4 + rows * row_h


def mod_planks(rng, y):
    rows = rng.randint(3, 4)
    half, row_h = 0.4, 1.15
    statics = []
    for i in range(rows):
        yy = y - 0.6 - i * row_h
        xs = [-1.5, 0.0, 1.5] if i % 2 == 0 else [-0.75, 0.75]
        for x in xs:
            tilt = math.radians(rng.uniform(18, 32)) * rng.choice([-1, 1])
            if abs(x) > 1:  # next to a wall: always slope towards the centre
                tilt = math.copysign(abs(tilt), x)
            dx, dy = half * math.cos(tilt), half * math.sin(tilt)
            statics.append(_seg(x - dx, yy - dy, x + dx, yy + dy, 0.07, "plank"))
    return statics, [], 0.6 + rows * row_h


def mod_spinners(rng, y):
    rows = rng.randint(1, 2)
    spinners = []
    for i in range(rows):
        yy = y - 1.1 - i * 2.3
        direction = rng.choice([-1, 1])
        rate = rng.uniform(2.2, 3.4)
        for sx in (-1.2, 1.2):  # tip-to-wall and tip-to-tip gaps both exceed a marble
            spinners.append({"x": sx, "y": yy, "arm": 0.72, "r": 0.07,
                             "rate": rate * direction * (1 if sx < 0 else -1)})
    return [], spinners, 2.2 + (rows - 1) * 2.3


def mod_bumpers(rng, y):
    statics = []
    rows = rng.randint(2, 3)
    for i in range(rows):
        yy = y - 0.8 - i * 1.3
        xs = [-1.3, 1.3] if i % 2 == 0 else [0.0]
        statics += [_circle(x + rng.uniform(-0.1, 0.1), yy, 0.42, "bumper") for x in xs]
    return statics, [], 0.8 + rows * 1.3


def mod_funnel(rng, y):
    gap = rng.uniform(0.7, 0.85)  # half-gap; the opening is ~3 marble diameters
    cx = rng.uniform(-0.8, 0.8)
    drop = 1.5
    statics = [
        _seg(-HALF_W, y - 0.3, cx - gap, y - 0.3 - drop, 0.07, "funnel"),
        _seg(HALF_W, y - 0.3, cx + gap, y - 0.3 - drop, 0.07, "funnel"),
        _circle(cx, y - 0.3 - drop - 0.9, 0.16, "peg"),  # splitter under the spout
    ]
    return statics, [], drop + 1.6


def mod_zigzag(rng, y):
    n = rng.randint(2, 3)
    side = rng.choice([-1, 1])
    slope = math.radians(rng.uniform(17, 22))
    length = 2 * HALF_W - 1.15
    pitch = length * math.tan(slope) + 0.85
    statics = []
    for i in range(n):
        yy = y - 0.3 - i * pitch
        x0 = side * HALF_W
        x1 = x0 - side * length
        statics.append(_seg(x0, yy, x1, yy - length * math.tan(slope), 0.07, "ramp"))
        side = -side
    return statics, [], 0.3 + n * pitch


MODULES = {
    "pegs": mod_pegs,
    "planks": mod_planks,
    "spinners": mod_spinners,
    "bumpers": mod_bumpers,
    "funnel": mod_funnel,
    "zigzag": mod_zigzag,
}


def build_course(seed, target_height=85.0, modules=None, n_gates=2):
    """Return a course dict. `modules` fixes the module order; otherwise it is random."""
    rng = random.Random(seed)
    statics, spinners, layout, gates = [], [], [], []
    gate_marks = [target_height * k / (n_gates + 1) for k in range(1, n_gates + 1)]
    y = -0.6
    names = list(modules) if modules else None
    prev = None
    i = 0
    while True:
        if names is not None:
            if i >= len(names):
                break
            name = names[i]
        else:
            if -y >= target_height:
                break
            if i == 0:
                name = "pegs"  # instant action for the first second of the video
            else:
                pool = [m for m in MODULES if m != prev]
                weights = [0.5 if m == "zigzag" else 1.0 for m in pool]
                name = rng.choices(pool, weights)[0]
        if names is None and gate_marks and -y >= gate_marks[0]:
            # checkpoint: a bar across the course that holds the field, then opens
            gate_marks.pop(0)
            gates.append({"y": y - 0.5})
            layout.append({"name": "gate", "y_top": y, "y_bot": y - 0.6})
            y -= 0.6 + MODULE_GAP
        s, sp, h = MODULES[name](rng, y)
        statics += s
        spinners += sp
        layout.append({"name": name, "y_top": y, "y_bot": y - h})
        y -= h + MODULE_GAP
        prev = name
        i += 1
    finish_y = y - 0.4
    return {
        "half_w": HALF_W,
        "marble_r": MARBLE_R,
        "statics": statics,
        "spinners": spinners,
        "gates": gates,
        "layout": layout,
        "top_y": 3.0,
        "finish_y": finish_y,
        "floor_y": finish_y - 2.6,
    }
