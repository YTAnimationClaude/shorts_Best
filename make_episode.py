#!/usr/bin/env python3
"""Build one Short end to end: pick a dramatic round, render it, add overlay and audio.
Styles: "race" (obstacle course), "ring" (elimination ring), "territory" (flag battle).

    python make_episode.py episodes/ep001.json --quality preview
    python make_episode.py episodes/ep001.json --stills 0,300,700   # check frames only
"""
import argparse
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

from simarena.audio import build_audio
from simarena.countries import CONTINENTS, COUNTRIES
from simarena.course import build_course
from simarena.drama import score, search
from simarena.overlay import Overlay
from simarena.ring import score_ring, search_ring, simulate_ring
from simarena.sim import camera_path, simulate
from simarena.territory import score_territory, search_territory, simulate_territory

ROOT = Path(__file__).resolve().parent
QUALITY = {"draft": (1 / 3, 4), "preview": (0.5, 4), "hd": (2 / 3, 4),
           "final": (1.0, 48)}   # (scale, samples)
LENS = 85.0
TAIL_SECONDS = 2.6   # how long the video runs after the winner crosses the line


THEMES = {   # obstacle colours: (colour, metallic, roughness, emission); board: checker colours + glow
    "neon": {},
    "ice": {"colors": {"peg": ((0.85, 0.95, 1.0), 0.0, 0.25, 0.7), "bumper": ((0.10, 0.45, 1.0), 0.0, 0.25, 0.8),
                       "plank": ((0.30, 0.90, 1.0), 0.0, 0.3, 0.7), "ramp": ((0.55, 0.75, 1.0), 0.0, 0.3, 0.6),
                       "funnel": ((0.20, 0.55, 1.0), 0.0, 0.3, 0.8), "spinner": ((1.0, 1.0, 1.0), 0.0, 0.25, 0.7),
                       "gate": ((1.0, 0.25, 0.55), 0.0, 0.3, 0.9)},
            "board": {"a": (0.0009, 0.0052, 0.0089), "b": (0.0015, 0.0078, 0.0127), "emit": 1.6}},
    "lava": {"colors": {"peg": ((1.0, 0.85, 0.10), 0.0, 0.3, 0.7), "bumper": ((1.0, 0.25, 0.02), 0.0, 0.25, 0.8),
                        "plank": ((1.0, 0.50, 0.05), 0.0, 0.3, 0.7), "ramp": ((1.0, 0.70, 0.20), 0.0, 0.3, 0.6),
                        "funnel": ((0.95, 0.12, 0.10), 0.0, 0.3, 0.8), "spinner": ((1.0, 0.95, 0.55), 0.0, 0.25, 0.7),
                        "gate": ((0.20, 0.85, 1.0), 0.0, 0.3, 0.9)},
             "board": {"a": (0.0137, 0.0020, 0.0014), "b": (0.0194, 0.0030, 0.0022), "emit": 1.6}},
    "gold": {"colors": {"ring": ((1.0, 0.72, 0.10), 0.0, 0.3, 1.2)},
             "board": {"a": (0.0070, 0.0042, 0.0011), "b": (0.0105, 0.0063, 0.0017), "emit": 1.6}},
    "blue": {"colors": {"ring": ((0.10, 0.60, 1.0), 0.0, 0.3, 1.2)}},
    "red": {"colors": {"ring": ((1.0, 0.16, 0.22), 0.0, 0.3, 1.2)},
            "board": {"a": (0.0125, 0.0022, 0.0050), "b": (0.0180, 0.0034, 0.0075), "emit": 1.6}},
    "green": {"colors": {"ring": ((0.15, 1.0, 0.45), 0.0, 0.3, 1.1)},
              "board": {"a": (0.0011, 0.0058, 0.0033), "b": (0.0017, 0.0083, 0.0048), "emit": 1.6}},
    "purple": {"colors": {"ring": ((0.72, 0.28, 1.0), 0.0, 0.3, 1.2)},
               "board": {"a": (0.0075, 0.0022, 0.0150), "b": (0.0110, 0.0034, 0.0210), "emit": 1.6}},
    "orange": {"colors": {"ring": ((1.0, 0.50, 0.05), 0.0, 0.3, 1.2)},
               "board": {"a": (0.0086, 0.0036, 0.0013), "b": (0.0126, 0.0054, 0.0019), "emit": 1.6}},
}


def make_view(w_vis):
    return {"lens": LENS, "w_vis": w_vis, "view_h": w_vis * 1920 / 1080,
            "dist": (w_vis / 2) / ((18.0 / LENS) * (1080 / 1920))}


def cam_for(view, world_y, screen_y):
    """Camera height that puts world height `world_y` at pixel row `screen_y` of the 1920 frame."""
    return world_y + (screen_y - 960) * view["view_h"] / 1920


def get_entrants(cfg):
    codes = cfg.get("entrants")
    if codes is None:                     # one or more whole continents
        groups = cfg["group"] if isinstance(cfg["group"], list) else [cfg["group"]]
        codes = [c for g in groups for c in CONTINENTS[g]]
    out = []
    for code in codes:
        name, code3 = COUNTRIES[code]
        out.append({"code": code, "name": name, "code3": code3,
                    "flag_1x1": str(ROOT / "assets/flags/1x1" / f"{code}.png"),
                    "flag_4x3": str(ROOT / "assets/flags/4x3" / f"{code}.png")})
    return out


def race_bundle(cfg, entrants, n_search, seed):
    n = len(entrants)
    lo, hi = cfg.get("winner_seconds", [21, 28])
    height, modules = cfg.get("course_height", 85.0), cfg.get("modules")
    if seed is not None:
        course = build_course(seed, height, modules)
        sim = simulate(course, n, seed)
        s, stats = score(sim, 0, 1e9)
        if s is None:
            sys.exit(f"seed {seed} is unusable: {stats}")
    else:
        base = cfg.get("seed_base", 1000)
        print(f"searching {n_search} races for the most dramatic one...")
        best, rejects = search(n, range(base, base + n_search), lo, hi, height, modules)
        if best is None:
            sys.exit(f"no usable race found: {rejects}")
        s, seed, course, sim, stats = best
    view = make_view(2 * course["half_w"] + 1.0)
    n_video = min(sim["n_frames"], math.ceil((stats["t_win"] + TAIL_SECONDS) * sim["fps"]))
    return {"course": course, "sim": sim, "cam": camera_path(sim, course, view["view_h"]), "view": view,
            "stats": stats, "score": s, "n_video_frames": n_video}


def ring_bundle(cfg, entrants, n_search, seed):
    n = len(entrants)
    lo, hi = cfg.get("winner_seconds", [23, 30])
    kw = {"marble_r": 0.17, "omega": 1.8, "gap_segs": 2, "grow_every": 4.5, **cfg.get("ring", {})}
    if seed is not None:
        sim = simulate_ring(n, seed, **kw)
        s, stats = score_ring(sim, 0, 1e9, max_lull=cfg.get("max_lull", 4.0))
        if s is None:
            sys.exit(f"seed {seed} is unusable: {stats}")
    else:
        base = cfg.get("seed_base", 1000)
        print(f"searching {n_search} rounds for the best one...")
        best, rejects = search_ring(n, range(base, base + n_search), lo, hi,
                                    max_lull=cfg.get("max_lull", 4.0), **kw)
        if best is None:
            sys.exit(f"no usable round found: {rejects}")
        s, seed, sim, stats = best
    view = make_view(5.7)
    order = sim["out_order"] + [sim["winner"]]            # first out ... winner
    stats["top"] = [entrants[i]["code"] for i in reversed(order[-8:])]
    return {"sim": sim, "cam": [round(cam_for(view, 0.0, 1110), 4)] * sim["n_frames"], "view": view,
            "board_span": (-40.0, 40.0), "stats": stats, "score": s, "n_video_frames": sim["n_frames"],
            "qualify": cfg.get("qualify", 0), "audio_thin": 20, "audio_gain": cfg.get("audio_gain", 0.5),
            "music": {"bpm": 132, "roots": (82.41, 130.81, 98.0, 73.42)}}      # E, C, G, D


def territory_bundle(cfg, entrants, n_search, seed):
    n = len(entrants)
    kw = {"seconds": cfg.get("seconds", 26.0)}
    if seed is not None:
        sim = simulate_territory(n, seed, **kw)
        s, stats = score_territory(sim)
        if s is None:
            sys.exit(f"seed {seed} is unusable: {stats}")
    else:
        base = cfg.get("seed_base", 1000)
        print(f"searching {n_search} battles for the closest one...")
        best, rejects = search_territory(n, range(base, base + n_search), **kw)
        if best is None:
            sys.exit(f"no usable battle found: {rejects}")
        s, seed, sim, stats = best
    t_end = sim["n_play"] / sim["fps"]
    stats["t_win"] = t_end + 0.5
    for k in range(5, 0, -1):                              # countdown ticks, then the buzzer
        sim["events"].append([t_end - k, 5.0, "tick", 0.0, 0.0])
    sim["events"].append([t_end, 5.0, "buzzer", 0.0, 0.0])
    sim["events"].sort(key=lambda e: e[0])
    view = make_view(6.7)
    center_px = 1045
    return {"sim": sim, "cam": [round(cam_for(view, 0.0, center_px), 4)] * sim["n_frames"], "view": view,
            "board_span": (-40.0, 40.0), "board_center_px": center_px, "stats": stats, "score": s,
            "n_video_frames": sim["n_frames"], "audio_thin": 14, "audio_gain": 0.8,
            "music": {"bpm": 118, "roots": (98.0, 123.47, 146.83, 110.0)}}     # G, B, D, A


STYLES = {"race": race_bundle, "ring": ring_bundle, "territory": territory_bundle}


def make_bundle(cfg, n_search, seed):
    style = cfg.get("style", "race")
    entrants = get_entrants(cfg)
    bundle = STYLES[style](cfg, entrants, n_search, seed)
    stats = bundle["stats"]
    print(f"chosen seed {bundle['sim']['seed']} (score {bundle['score']:.1f}): "
          f"winner {entrants[stats['winner']]['name']}, {stats}")
    bundle.update({"id": cfg["id"], "title": cfg["title"], "style": style, "entrants": entrants,
                   "theme": THEMES[cfg.get("theme", "neon")]})
    for key in ("subtitle", "win_text", "cta"):
        if key in cfg:
            bundle[key] = cfg[key]
    return bundle


def run_blender(bundle_path, frames_dir, scale, samples, frames=None):
    script = str(ROOT / "simarena" / "render_blender.py")
    args = [str(bundle_path), str(frames_dir), "--scale", str(scale), "--samples", str(samples)]
    if frames:
        args += ["--frames", ",".join(map(str, frames))]
    if samples <= 8:
        args.append("--fast")
    try:
        import bpy  # noqa: F401
        cmd = [sys.executable, script, "--", *args]
    except ImportError:
        blender = shutil.which("blender")
        if not blender:
            sys.exit("Blender not found: install it or `pip install bpy`.")
        cmd = [blender, "-b", "-P", script, "--", *args]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for line in proc.stdout:
        if line.startswith(("PROGRESS", "RENDER_DONE", "Error", "Traceback")) or "Error" in line:
            print("  " + line.rstrip(), flush=True)
    if proc.wait() != 0:
        sys.exit("Blender render failed")


def assemble(bundle, frames_dir, out_dir, music):
    fps, n = bundle["sim"]["fps"], bundle["n_video_frames"]
    wav = out_dir / "audio.wav"
    build_audio(bundle, wav, n / fps, music=music)
    mp4 = out_dir / f"{bundle['id']}.mp4"
    ff = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", "1080x1920", "-r", str(fps), "-i", "-", "-i", str(wav),
         "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", str(mp4)],
        stdin=subprocess.PIPE)
    ov = Overlay(bundle)
    for f in range(n):
        img = ov.compose(f, Image.open(frames_dir / f"f{f:05d}.png"))
        ff.stdin.write(img.tobytes())
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit("ffmpeg failed")
    return mp4


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--quality", choices=QUALITY, default="preview")
    ap.add_argument("--search", type=int, default=400, help="number of races to audition")
    ap.add_argument("--seed", type=int, help="skip the search and use this seed")
    ap.add_argument("--resim", action="store_true", help="ignore a cached race")
    ap.add_argument("--stills", help="comma-separated frames: render only these, with overlay")
    ap.add_argument("--no-music", action="store_true")
    ap.add_argument("--sim-only", action="store_true", help="choose the round and stop before rendering")
    ap.add_argument("--max-frames", type=int, help="only build the first N frames (quick test)")
    a = ap.parse_args()

    cfg = json.loads(Path(a.episode).read_text())
    out_dir = ROOT / "out" / cfg["id"]
    out_dir.mkdir(parents=True, exist_ok=True)
    bundle_path = out_dir / "bundle.json"
    if bundle_path.exists() and not a.resim and a.seed is None:
        bundle = json.loads(bundle_path.read_text())
        print(f"reusing cached race (seed {bundle['sim']['seed']})")
    else:
        # a seed pinned in the episode file reproduces the same race without searching
        bundle = make_bundle(cfg, a.search, a.seed if a.seed is not None else cfg.get("seed"))
        bundle_path.write_text(json.dumps(bundle))
        for stale in out_dir.glob("frames_*"):   # frames of a previous race are no longer valid
            shutil.rmtree(stale)

    if a.sim_only:
        return
    if a.max_frames:
        bundle["n_video_frames"] = min(bundle["n_video_frames"], a.max_frames)
        bundle["id"] += "_test"
    scale, samples = QUALITY[a.quality]
    frames_dir = out_dir / f"frames_{a.quality}"
    if a.stills:
        frames = sorted(int(x) for x in a.stills.split(","))
        run_blender(bundle_path, frames_dir, scale, samples, frames)
        ov = Overlay(bundle)
        want = set(frames)
        for f in range(max(frames) + 1):   # overlay is stateful, so step through in order
            if f in want:
                ov.compose(f, Image.open(frames_dir / f"f{f:05d}.png")).save(out_dir / f"still_{f:05d}.png")
            else:
                ov.frame(f)
        print(f"stills written to {out_dir}")
        return
    run_blender(bundle_path, frames_dir, scale, samples,
                list(range(bundle["n_video_frames"])) if a.max_frames else None)
    mp4 = assemble(bundle, frames_dir, out_dir, not a.no_music)
    print(f"done: {mp4}")


if __name__ == "__main__":
    main()
