"""2D physics for a race (Pymunk). Produces per-frame trajectories, ranking,
collision events for audio, and a camera path."""
import math
import random

import pymunk

CT_MARBLE, CT_PEG, CT_BUMPER, CT_SOFT, CT_WALL, CT_SPIN = 1, 2, 3, 4, 5, 6
MATS = {  # material -> (collision type, elasticity, friction)
    "peg": (CT_PEG, 0.65, 0.1),
    "bumper": (CT_BUMPER, 1.25, 0.1),
    "plank": (CT_SOFT, 0.45, 0.15),
    "ramp": (CT_SOFT, 0.2, 0.2),
    "funnel": (CT_SOFT, 0.35, 0.1),
    "wall": (CT_WALL, 0.5, 0.05),
}
GATE_HOLD = 0.6      # seconds the full field waits at a gate before it opens
GATE_TIMEOUT = 3.5   # a gate never holds the leader longer than this
KIND = {CT_MARBLE: "marble", CT_PEG: "peg", CT_BUMPER: "bumper",
        CT_SOFT: "soft", CT_WALL: "wall", CT_SPIN: "soft"}


def simulate(course, n_marbles, seed, fps=30, substeps=8, gravity=10.0, max_t=75.0):
    rng = random.Random(seed * 7919 + 13)
    space = pymunk.Space()
    space.gravity = (0, -gravity)
    space.iterations = 20
    static = space.static_body
    hw, r = course["half_w"], course["marble_r"]

    def add_static(shape, mat):
        ct, e, f = MATS[mat]
        shape.collision_type, shape.elasticity, shape.friction = ct, e, f
        space.add(shape)

    for x in (-hw, hw):
        add_static(pymunk.Segment(static, (x, course["top_y"] + 4), (x, course["floor_y"]), 0.0), "wall")
    add_static(pymunk.Segment(static, (-hw, course["floor_y"]), (hw, course["floor_y"]), 0.0), "wall")
    for s in course["statics"]:
        if s["type"] == "circle":
            add_static(pymunk.Circle(static, s["r"], (s["x"], s["y"])), s["mat"])
        else:
            add_static(pymunk.Segment(static, (s["ax"], s["ay"]), (s["bx"], s["by"]), s["r"]), s["mat"])

    gates = []
    for g in course.get("gates", []):
        shape = pymunk.Segment(static, (-hw, g["y"]), (hw, g["y"]), 0.07)
        add_static(shape, "plank")
        gates.append({"y": g["y"], "shape": shape, "first": None, "all": None, "open_t": None})

    spin_bodies = []
    for sp in course["spinners"]:
        body = pymunk.Body(4.0, pymunk.moment_for_box(4.0, (2 * sp["arm"], 2 * sp["arm"])))
        body.position = (sp["x"], sp["y"])
        shapes = []
        for k in range(2):
            a = k * math.pi / 2
            d = (sp["arm"] * math.cos(a), sp["arm"] * math.sin(a))
            seg = pymunk.Segment(body, (-d[0], -d[1]), d, sp["r"])
            seg.collision_type, seg.elasticity, seg.friction = CT_SPIN, 0.4, 0.2
            seg.filter = pymunk.ShapeFilter(group=1)
            shapes.append(seg)
        motor = pymunk.SimpleMotor(static, body, sp["rate"])
        motor.max_force = 60.0  # strong enough to fling marbles, too weak to crush them
        space.add(body, *shapes, pymunk.PivotJoint(static, body, (sp["x"], sp["y"])), motor)
        spin_bodies.append(body)

    # start grid: two rows above the first module, order shuffled by seed
    slots = [(-1.5 + 1.0 * (i % 4) + (0.5 if i >= 4 else 0) - 0.25, 0.6 + 0.75 * (i // 4))
             for i in range(8)]
    while len(slots) < n_marbles:
        i = len(slots)
        slots.append((-1.75 + 1.0 * (i % 4), 0.6 + 0.75 * (i // 4)))
    rng.shuffle(slots)
    marbles = []
    for i in range(n_marbles):
        body = pymunk.Body(1.0, pymunk.moment_for_circle(1.0, 0, r))
        body.position = (slots[i][0] + rng.uniform(-0.05, 0.05), slots[i][1])
        body.velocity = (rng.uniform(-0.6, 0.6), rng.uniform(-0.5, 0))
        shape = pymunk.Circle(body, r)
        shape.collision_type, shape.elasticity, shape.friction = CT_MARBLE, 0.55, 0.2
        shape.marble_id = i
        space.add(body, shape)
        marbles.append(body)

    events = []
    clock = {"t": 0.0}

    def post_solve(arbiter, space_, data):
        if not arbiter.is_first_contact:
            return
        imp = arbiter.total_impulse.length
        if imp < 0.25:
            return
        a, b = arbiter.shapes
        other = b if a.collision_type == CT_MARBLE else a
        me = a if a.collision_type == CT_MARBLE else b
        events.append([round(clock["t"], 4), round(imp, 3), KIND[other.collision_type],
                       round(me.body.position.x, 3), round(me.body.position.y, 3)])

    space.on_collision(CT_MARBLE, None, post_solve=post_solve)

    dt = 1.0 / (fps * substeps)
    xs = [[] for _ in marbles]
    ys = [[] for _ in marbles]
    angs = [[] for _ in marbles]
    spin_a = [[] for _ in spin_bodies]
    finish_t = [None] * n_marbles
    ranks = []
    frame = 0
    all_done_frame = None
    while frame < int(max_t * fps):
        for i, m in enumerate(marbles):
            xs[i].append(round(m.position.x, 4))
            ys[i].append(round(m.position.y, 4))
            angs[i].append(round(m.angle, 4))
        for i, b in enumerate(spin_bodies):
            spin_a[i].append(round(b.angle, 4))
        done = sorted((i for i in range(n_marbles) if finish_t[i] is not None), key=lambda i: finish_t[i])
        racing = sorted((i for i in range(n_marbles) if finish_t[i] is None), key=lambda i: ys[i][-1])
        ranks.append(done + racing)
        if all_done_frame is not None and frame >= all_done_frame + fps:
            break
        for g in gates:   # open once the whole field has arrived (or after a timeout)
            if g["open_t"] is not None:
                continue
            ys_now = [m.position.y for m in marbles]
            if g["first"] is None and min(ys_now) < g["y"] + 0.8:
                g["first"] = clock["t"]
            if g["first"] is not None and g["all"] is None and max(ys_now) < g["y"] + 2.4:
                g["all"] = clock["t"]
            if (g["all"] is not None and clock["t"] - g["all"] >= GATE_HOLD) or \
                    (g["first"] is not None and clock["t"] - g["first"] >= GATE_TIMEOUT):
                g["open_t"] = round(clock["t"], 4)
                space.remove(g["shape"])
                events.append([g["open_t"], 9.0, "gate", 0.0, g["y"]])
        for _ in range(substeps):
            space.step(dt)
            clock["t"] += dt
            for i, m in enumerate(marbles):
                if finish_t[i] is None and m.position.y < course["finish_y"]:
                    finish_t[i] = round(clock["t"], 4)
        if all_done_frame is None and all(t is not None for t in finish_t):
            all_done_frame = frame
        frame += 1

    return {
        "fps": fps,
        "seed": seed,
        "n_frames": len(ranks),
        "x": xs, "y": ys, "angle": angs,
        "spinner_angle": spin_a,
        "finish_t": finish_t,
        "gate_open_t": [g["open_t"] for g in gates],
        "ranks": ranks,
        "events": events,
    }


def camera_path(sim, course, view_h):
    """Vertical camera centre per frame. The whole race is known in advance, so the
    path is smoothed with a centred filter: no lag, and it eases into fast drops."""
    n = sim["n_frames"]
    lo = course["floor_y"] + view_h / 2 - 0.5   # never look below the tray
    # start with the whole grid visible just below the top overlay (which covers 2.98 units)
    hi = max(sim["y"][i][0] for i in range(len(sim["y"]))) + 0.38 - 2.98
    path = []
    for f in range(n):
        ys = [sim["y"][i][f] for i in range(len(sim["y"]))]
        lead, mean = min(ys), sum(ys) / len(ys)
        # keep the leader a little below centre; drift up slightly towards a trailing pack
        target = lead - 0.6 + max(0.0, min(1.6, 0.3 * (mean - lead)))
        path.append(max(lo, min(hi, target)))
    half = int(0.3 * sim["fps"])
    for _ in range(3):                          # three box passes ~ a Gaussian
        padded = [path[0]] * half + path + [path[-1]] * half
        acc = sum(padded[:2 * half + 1])
        out = []
        for f in range(n):
            out.append(acc / (2 * half + 1))
            if f + 1 < n:
                acc += padded[f + 2 * half + 1] - padded[f]
        path = out
    return [round(c, 4) for c in path]
