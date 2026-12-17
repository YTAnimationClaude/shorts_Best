#!/usr/bin/env python3
"""Build one Short end to end: pick a dramatic race, render it, add overlay and audio.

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
from simarena.countries import COUNTRIES
from simarena.course import build_course
from simarena.drama import score, search
from simarena.overlay import Overlay
from simarena.sim import camera_path, simulate

ROOT = Path(__file__).resolve().parent
QUALITY = {"draft": (1 / 3, 4), "preview": (0.5, 4), "hd": (2 / 3, 4),
           "final": (1.0, 48)}   # (scale, samples)
LENS = 85.0
TAIL_SECONDS = 2.6   # how long the video runs after the winner crosses the line


def make_bundle(cfg, n_search, seed):
    entrants = []
    for code in cfg["entrants"]:
        name, code3 = COUNTRIES[code]
        entrants.append({"code": code, "name": name, "code3": code3,
                         "flag_1x1": str(ROOT / "assets/flags/1x1" / f"{code}.png"),
                         "flag_4x3": str(ROOT / "assets/flags/4x3" / f"{code}.png")})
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
    print(f"chosen seed {seed} (score {s:.1f}): winner {entrants[stats['winner']]['name']}, {stats}")

    w_vis = 2 * course["half_w"] + 1.0
    view_h = w_vis * 1920 / 1080
    view = {"lens": LENS, "w_vis": w_vis, "view_h": view_h,
            "dist": (w_vis / 2) / ((18.0 / LENS) * (1080 / 1920))}
    n_video = min(sim["n_frames"], math.ceil((stats["t_win"] + TAIL_SECONDS) * sim["fps"]))
    return {"id": cfg["id"], "title": cfg["title"], "entrants": entrants, "course": course,
            "sim": sim, "cam": camera_path(sim, course, view_h), "view": view,
            "stats": stats, "score": s, "n_video_frames": n_video}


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
