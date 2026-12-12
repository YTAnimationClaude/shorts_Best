"""Score a simulated race for watchability and search seeds for the best one."""
from .course import build_course
from .sim import simulate


def score(sim, min_t, max_t):
    """Return (score, stats). score is None when the race is unusable."""
    fps, n = sim["fps"], len(sim["x"])
    ft = sim["finish_t"]
    if any(t is None for t in ft):
        return None, {"reject": "a marble never finished"}
    order = sorted(range(n), key=lambda i: ft[i])
    t_win, t_2nd, t_3rd, t_last = ft[order[0]], ft[order[1]], ft[order[2]], ft[order[-1]]
    if not (min_t <= t_win <= max_t):
        return None, {"reject": f"winner time {t_win:.1f}s outside {min_t}-{max_t}s"}
    if t_last - t_win > 9.0:
        return None, {"reject": "straggler"}

    win_f = int(t_win * fps)
    # lead changes, ignoring flickers shorter than 0.3 s and the opening scramble
    changes, leader, cand, held = 0, None, None, 0
    for f in range(int(1.5 * fps), win_f):
        cur = sim["ranks"][f][0]
        if cur == cand:
            held += 1
        else:
            cand, held = cur, 1
        if held == int(0.3 * fps) and cand != leader:
            if leader is not None:
                changes += 1
            leader = cand
    winner = order[0]
    rank_mid = sim["ranks"][int(win_f * 0.5)].index(winner)
    rank_late = sim["ranks"][int(win_f * 0.8)].index(winner)
    gap12, gap13 = t_2nd - t_win, t_3rd - t_win

    # how often at least half the field is within 4.5 units of the leader (all on screen)
    tight = 0
    for f in range(win_f):
        ys = sorted(sim["y"][i][f] for i in range(n))
        tight += ys[n // 2 - 1] - ys[0] < 4.5
    pack = tight / max(1, win_f)

    s = min(changes, 12) * 1.0
    s += pack * 8.0                       # the race stays visible as a race
    s += max(0.0, 1.2 - gap12) * 5.0      # photo finish
    s += max(0.0, 2.5 - gap13) * 1.0      # crowded podium
    s += min(rank_mid, 5) * 0.8           # comeback from mid-pack
    s += min(rank_late, 3) * 1.5          # late overtake
    return s, {"winner": winner, "t_win": t_win, "gap12": round(gap12, 3),
               "lead_changes": changes, "winner_rank_mid": rank_mid + 1,
               "winner_rank_at_80pct": rank_late + 1, "podium": order[:3],
               "pack": round(pack, 2)}


def search(n_marbles, seeds, min_t=20.0, max_t=30.0, target_height=105.0, modules=None, log=print):
    best = None
    rejects = {}
    for seed in seeds:
        course = build_course(seed, target_height, modules)
        sim = simulate(course, n_marbles, seed)
        s, stats = score(sim, min_t, max_t)
        if s is None:
            key = stats["reject"].split(" ")[0]
            rejects[key] = rejects.get(key, 0) + 1
            continue
        if best is None or s > best[0]:
            best = (s, seed, course, sim, stats)
            log(f"  seed {seed}: score {s:.1f} {stats}")
    return best, rejects
