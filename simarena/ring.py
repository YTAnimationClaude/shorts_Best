"""Elimination ring: marbles bounce inside a rotating ring with a gap. A marble that
falls through the gap is out; the last one inside wins. The gap widens on a fixed
schedule, so every round is guaranteed to end."""
import math
import random

import pymunk

RING_R = 2.45
N_SEG = 60
CT_MARBLE, CT_RING = 1, 2


def simulate_ring(n, seed, marble_r=0.17, gap_segs=3, grow_every=4.0, omega=1.1,
                  gravity=9.0, fps=30, substeps=8, max_t=60.0, tail=3.2):
    rng = random.Random(seed * 104729 + 7)
    space = pymunk.Space()
    space.gravity = (0, -gravity)
    space.iterations = 20

    ring = pymunk.Body(body_type=pymunk.Body.KINEMATIC)
    ring.angular_velocity = omega * rng.choice([-1, 1])
    space.add(ring)
    step_a = 2 * math.pi / N_SEG
    # start the gap about one second of rotation away from the bottom, so the first
    # eliminations land inside the opening seconds
    bottom = int(N_SEG * 0.75)
    lead = int(round(abs(ring.angular_velocity) * 0.9 / step_a))
    gap_start = (bottom - lead if ring.angular_velocity > 0 else bottom + lead - gap_segs + 1) % N_SEG
    order = [(gap_start + k) % N_SEG for k in range(N_SEG)]     # removal order widens the gap
    # alternate sides so the gap grows symmetrically
    grow = []
    lo, hi = gap_start - 1, gap_start + gap_segs
    for k in range(N_SEG - gap_segs):
        if k % 2 == 0:
            grow.append(hi % N_SEG); hi += 1
        else:
            grow.append(lo % N_SEG); lo -= 1
    initial_gap = set(order[:gap_segs])
    segs = {}
    for i in range(N_SEG):
        if i in initial_gap:
            continue
        a0, a1 = i * step_a, (i + 1) * step_a
        s = pymunk.Segment(ring, (RING_R * math.cos(a0), RING_R * math.sin(a0)),
                           (RING_R * math.cos(a1), RING_R * math.sin(a1)), 0.06)
        s.collision_type, s.elasticity, s.friction = CT_RING, 1.0, 0.15
        space.add(s)
        segs[i] = s
    removed_frame = {i: 0 for i in initial_gap}

    # start positions: jittered hex grid inside the ring
    pts = []
    pitch = marble_r * 2.35
    rows = int(2 * RING_R / (pitch * 0.866)) + 2
    for j in range(-rows, rows + 1):
        for i in range(-rows, rows + 1):
            x = (i + (0.5 if j % 2 else 0)) * pitch
            y = j * pitch * 0.866
            if math.hypot(x, y) < RING_R - marble_r - 0.25:
                pts.append((x, y))
    pts.sort(key=lambda p: math.hypot(*p))
    pts = pts[:n] if len(pts) >= n else pts
    if len(pts) < n:
        raise ValueError(f"{n} marbles of radius {marble_r} do not fit in the ring")
    rng.shuffle(pts)
    marbles = []
    for i in range(n):
        b = pymunk.Body(1.0, pymunk.moment_for_circle(1.0, 0, marble_r))
        b.position = pts[i]
        ang = rng.uniform(0, 2 * math.pi)
        sp = rng.uniform(2.5, 4.5)
        b.velocity = (sp * math.cos(ang), sp * math.sin(ang))
        sh = pymunk.Circle(b, marble_r)
        sh.collision_type, sh.elasticity, sh.friction = CT_MARBLE, 1.0, 0.25
        sh.marble_id = i
        space.add(b, sh)
        marbles.append((b, sh))

    events = []
    clock = {"t": 0.0}

    def post_solve(arbiter, space_, data):
        if not arbiter.is_first_contact:
            return
        imp = arbiter.total_impulse.length
        if imp < 0.6:
            return
        a, b = arbiter.shapes
        kind = "marble" if a.collision_type == b.collision_type else "peg"
        p = a.body.position if a.collision_type == CT_MARBLE else b.body.position
        events.append([round(clock["t"], 4), round(imp, 3), kind, round(p.x, 3), round(p.y, 3)])

    space.on_collision(CT_MARBLE, None, post_solve=post_solve)

    dt = 1.0 / (fps * substeps)
    v_target = math.sqrt(2 * gravity * RING_R) * 0.62     # keeps the field lively, not frantic
    xs = [[] for _ in range(n)]
    ys = [[] for _ in range(n)]
    angs = [[] for _ in range(n)]
    ring_a, alive_count = [], []
    out_frame = [None] * n
    out_order = []
    frame, win_frame, next_grow, grow_i = 0, None, grow_every, 0
    while frame < int(max_t * fps):
        for i, (b, _) in enumerate(marbles):
            xs[i].append(round(b.position.x, 4))
            ys[i].append(round(b.position.y, 4))
            angs[i].append(round(b.angle, 4))
        ring_a.append(round(ring.angle, 4))
        alive = [i for i in range(n) if out_frame[i] is None]
        alive_count.append(len(alive))
        if win_frame is not None and frame >= win_frame + int(tail * fps):
            break
        if win_frame is None and clock["t"] >= next_grow and grow_i < len(grow) - 6:
            idx = grow[grow_i]
            grow_i += 1
            next_grow += grow_every
            if idx in segs:
                space.remove(segs.pop(idx))
                removed_frame[idx] = frame
                events.append([round(clock["t"], 4), 6.0, "gate", 0.0, 0.0])
        # thermostat: elastic collisions slowly bleed energy, so top it up gently
        if alive:
            mean = sum(marbles[i][0].velocity.length for i in alive) / len(alive)
            k = 1.015 if mean < v_target else (0.99 if mean > v_target * 1.35 else 1.0)
            if k != 1.0:
                for i in alive:
                    marbles[i][0].velocity = marbles[i][0].velocity * k
        for _ in range(substeps):
            space.step(dt)
            clock["t"] += dt
        for i in alive:
            b, sh = marbles[i]
            if b.position.length > RING_R + marble_r + 0.12 and len(alive) - len(
                    [j for j in alive if out_frame[j] is not None]) > 1:
                out_frame[i] = frame + 1
                out_order.append(i)
                sh.filter = pymunk.ShapeFilter(categories=0b10, mask=0)     # falls away freely
                events.append([round(clock["t"], 4), 5.0, "out", round(b.position.x, 3),
                               round(b.position.y, 3)])
        remaining = [i for i in range(n) if out_frame[i] is None]
        if win_frame is None and len(remaining) == 1:
            win_frame = frame + 1
        frame += 1

    remaining = [i for i in range(n) if out_frame[i] is None]
    return {
        "fps": fps, "seed": seed, "n_frames": len(ring_a),
        "x": xs, "y": ys, "angle": angs,
        "ring_angle": ring_a,
        "seg_removed_frame": [removed_frame.get(i) for i in range(N_SEG)],
        "out_frame": out_frame, "out_order": out_order,
        "alive_count": alive_count,
        "winner": remaining[0] if len(remaining) == 1 else None,
        "win_frame": win_frame,
        "events": events,
        "ring_r": RING_R, "n_seg": N_SEG, "marble_r": marble_r,
    }


def score_ring(sim, min_t, max_t, max_lull=4.0):
    """Return (score, stats), or (None, reason) when the round is unusable."""
    if sim["winner"] is None or sim["win_frame"] is None:
        return None, {"reject": "no winner"}
    fps, n = sim["fps"], len(sim["x"])
    t_win = sim["win_frame"] / fps
    if not (min_t <= t_win <= max_t):
        return None, {"reject": f"length {t_win:.1f}s"}
    outs = sorted(f for f in sim["out_frame"] if f is not None)
    duel = (outs[-1] - outs[-2]) / fps if len(outs) >= 2 else 0.0     # time with two left
    last3 = (outs[-1] - outs[-3]) / fps if len(outs) >= 3 else duel
    gaps = [(b - a) / fps for a, b in zip([0] + outs[:-3], outs[:-2])]
    longest_lull = max(gaps) if gaps else 0.0
    first_out = outs[0] / fps
    if longest_lull > max_lull or duel > 9.0 or first_out > 2.5:
        return None, {"reject": "pacing"}
    s = 10.0
    s -= abs(duel - 3.5) * 1.2          # a real duel, but not a stalemate
    s -= abs(last3 - 6.5) * 0.5
    s -= longest_lull * 0.8
    half = sum(1 for f in outs if f / fps < t_win / 2) / max(1, n - 1)
    s -= abs(half - 0.62) * 6           # steady thinning rather than one early collapse
    return s, {"winner": sim["winner"], "t_win": round(t_win, 2), "duel": round(duel, 2),
               "last3": round(last3, 2), "lull": round(longest_lull, 2), "half_out": round(half, 2),
               "runner_up": sim["out_order"][-1] if sim["out_order"] else None}


def search_ring(n, seeds, min_t=26.0, max_t=36.0, log=print, max_lull=4.0, **kw):
    best, rejects = None, {}
    for seed in seeds:
        sim = simulate_ring(n, seed, **kw)
        s, stats = score_ring(sim, min_t, max_t, max_lull)
        if s is None:
            key = stats["reject"].split(" ")[0]
            rejects[key] = rejects.get(key, 0) + 1
            continue
        if best is None or s > best[0]:
            best = (s, seed, sim, stats)
            log(f"  seed {seed}: score {s:.1f} {stats}")
    return best, rejects
