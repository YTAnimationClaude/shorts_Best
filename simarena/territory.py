"""Flag battle: each country owns a block of tiles and has one ball. A ball bounces
around inside its own territory; when it hits a rival's tile, the tile changes to
its flag. Whoever owns the most tiles when the clock runs out wins."""
import math
import random

ROWS, TILE = 12, 0.5333
BALL_R = 0.19
LAYOUT = {4: (2, 2), 6: (3, 2), 8: (2, 4)}      # teams -> (blocks across, blocks down)
GRID_COLS = {4: 8, 6: 9, 8: 8}                  # tiles across, so every team starts with an equal block


def simulate_territory(n, seed, seconds=26.0, speed=6.5, speed_end=10.0, fps=30, substeps=10, tail=3.0):
    rng = random.Random(seed * 15485863 + 11)
    COLS = GRID_COLS[n]
    bx, by = LAYOUT[n]
    bw, bh = COLS // bx, ROWS // by
    x0 = -(COLS - 1) * TILE / 2
    y0 = (ROWS - 1) * TILE / 2
    left, right = x0 - TILE / 2, x0 + (COLS - 0.5) * TILE
    top, bottom = y0 + TILE / 2, y0 - (ROWS - 0.5) * TILE

    order = list(range(n))
    rng.shuffle(order)                              # which team gets which starting block
    owner = [0] * (COLS * ROWS)
    for j in range(ROWS):
        for i in range(COLS):
            owner[j * COLS + i] = order[(j // bh) * bx + (i // bw)]
    owner0 = list(owner)

    balls = []
    for team in range(n):
        block = order.index(team)
        cx = x0 + ((block % bx) * bw + (bw - 1) / 2) * TILE
        cy = y0 - ((block // bx) * bh + (bh - 1) / 2) * TILE
        ang = rng.choice([1, 3, 5, 7]) * math.pi / 4 + rng.uniform(-0.45, 0.45)
        balls.append([cx, cy, math.cos(ang), math.sin(ang)])      # position and unit direction

    probes = [(math.cos(k * math.pi / 4), math.sin(k * math.pi / 4)) for k in range(8)]
    xs = [[] for _ in range(n)]
    ys = [[] for _ in range(n)]
    counts, flips, events = [], [], []
    n_play = int(seconds * fps)
    n_frames = n_play + int(tail * fps)
    for frame in range(n_frames):
        for t in range(n):
            xs[t].append(round(balls[t][0], 4))
            ys[t].append(round(balls[t][1], 4))
        c = [0] * n
        for o in owner:
            c[o] += 1
        counts.append(c)
        if frame >= n_play:                          # clock has run out: everything freezes
            continue
        v = speed + (speed_end - speed) * (frame / n_play) ** 2     # the battle speeds up
        step = v / (fps * substeps)
        for _ in range(substeps):
            for t in range(n):
                b = balls[t]
                b[0] += b[2] * step
                b[1] += b[3] * step
                if b[0] - BALL_R < left:
                    b[0], b[2] = left + BALL_R, abs(b[2])
                if b[0] + BALL_R > right:
                    b[0], b[2] = right - BALL_R, -abs(b[2])
                if b[1] + BALL_R > top:
                    b[1], b[3] = top - BALL_R, -abs(b[3])
                if b[1] - BALL_R < bottom:
                    b[1], b[3] = bottom + BALL_R, abs(b[3])
                hit = False
                for px, py in probes:
                    qx, qy = b[0] + px * BALL_R, b[1] + py * BALL_R
                    i = int(math.floor((qx - left) / TILE))
                    j = int(math.floor((top - qy) / TILE))
                    if not (0 <= i < COLS and 0 <= j < ROWS):
                        continue
                    idx = j * COLS + i
                    if owner[idx] == t:
                        continue
                    owner[idx] = t
                    flips.append([frame + 1, idx, t])
                    hit = True
                    if abs(px) > abs(py):
                        b[2] = -abs(b[2]) if px > 0 else abs(b[2])
                    else:
                        b[3] = -abs(b[3]) if py > 0 else abs(b[3])
                if hit:
                    a = math.atan2(b[3], b[2]) + rng.uniform(-0.12, 0.12)   # avoids repeating loops
                    # keep away from near-horizontal or near-vertical paths
                    q = round(a / (math.pi / 2)) * (math.pi / 2)
                    if abs(a - q) < 0.2:
                        a = q + math.copysign(0.2, a - q if a != q else 1)
                    b[2], b[3] = math.cos(a), math.sin(a)
                    events.append([round((frame + 1) / fps, 4), 2.2, "flip", round(b[0], 3), round(b[1], 3)])

    return {
        "fps": fps, "seed": seed, "n_frames": n_frames, "n_play": n_play,
        "x": xs, "y": ys,
        "cols": COLS, "rows": ROWS, "tile": TILE, "x0": x0, "y0": y0,
        "owner0": owner0, "flips": flips, "counts": counts, "events": events,
        "marble_r": BALL_R, "seconds": seconds,
        "bounds": [left, right, bottom, top],
    }


def score_territory(sim):
    n, fps, n_play = len(sim["x"]), sim["fps"], sim["n_play"]
    final = sim["counts"][n_play]
    ranked = sorted(range(n), key=lambda t: -final[t])
    if final[ranked[0]] == final[ranked[1]]:
        return None, {"reject": "tie"}
    if min(final) < 3:
        return None, {"reject": "wipeout"}
    changes, leader, cand, held = 0, None, None, 0
    for f in range(int(3 * fps), n_play):
        c = sim["counts"][f]
        cur = max(range(n), key=lambda t: c[t])
        if cur == cand:
            held += 1
        else:
            cand, held = cur, 1
        if held == int(0.4 * fps) and cand != leader:
            if leader is not None:
                changes += 1
            leader = cand
    winner = ranked[0]
    margin = final[ranked[0]] - final[ranked[1]]
    at70 = sim["counts"][int(n_play * 0.7)]
    rank70 = sorted(range(n), key=lambda t: -at70[t]).index(winner)
    last_lead = n_play
    for f in range(n_play - 1, 0, -1):                 # when did the winner take the lead for good
        c = sim["counts"][f]
        if max(range(n), key=lambda t: c[t]) != winner:
            last_lead = f
            break
    late = (n_play - last_lead) / fps
    s = min(changes, 10) * 1.0 + max(0, 8 - margin) * 0.8 + min(rank70, 3) * 1.5
    s += max(0.0, 4.0 - late) * 1.5                    # decided in the final seconds
    return s, {"winner": winner, "final": final, "margin": margin, "lead_changes": changes,
               "winner_rank_at_70pct": rank70 + 1, "took_lead_before_end_s": round(late, 2),
               "runner_up": ranked[1]}


def search_territory(n, seeds, log=print, **kw):
    best, rejects = None, {}
    for seed in seeds:
        sim = simulate_territory(n, seed, **kw)
        s, stats = score_territory(sim)
        if s is None:
            rejects[stats["reject"]] = rejects.get(stats["reject"], 0) + 1
            continue
        if best is None or s > best[0]:
            best = (s, seed, sim, stats)
            log(f"  seed {seed}: score {s:.1f} {stats}")
    return best, rejects
