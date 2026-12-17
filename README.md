# Sim Arena: generated physics-race Shorts

One command turns a seed into a finished 1080x1920 Short: a marble race between
countries, rendered in 3D, with a live ranking strip, synced impact sounds and a
winner card.

```bash
pip install -r requirements.txt
python make_episode.py episodes/ep001.json --quality preview
```

Output goes to `out/<episode id>/<episode id>.mp4`.

## How it works

| Step | File | What it does |
|---|---|---|
| Course | `simarena/course.py` | Random vertical obstacle course from a seed, with checkpoint gates that regroup the field |
| Physics | `simarena/sim.py` | 2D Pymunk simulation; records positions, collisions, camera path |
| Race selection | `simarena/drama.py` | Simulates hundreds of seeds, keeps the most watchable race |
| Render | `simarena/render_blender.py` | Replays the race in Blender (Cycles) |
| Overlay | `simarena/overlay.py` | Title, ranking strip, winner card |
| Audio | `simarena/audio.py` | Impact sounds from the collision log, beat, winner sting |
| Assemble | `make_episode.py` | Runs everything and encodes with FFmpeg |

## Useful commands

```bash
# check a few frames before committing to a full render
python make_episode.py episodes/ep001.json --stills 0,300,700
```

```bash
# full quality (slow on CPU; set SIMARENA_GPU=1 on a machine with a GPU)
python make_episode.py episodes/ep001.json --quality final
```

```bash
# cover-frame options for an episode
python tools/make_covers.py out/ep001/bundle.json
```

```bash
# channel art: profile pictures, banners, watermark
python tools/make_branding.py "CHANNEL NAME" "TAGLINE"
```

Quality presets: `draft` (360x640, 4 samples), `preview` (540x960, 4 samples),
`hd` (720x1280, 4 samples),
`final` (1080x1920, 48 samples). Lower presets are upscaled to 1080x1920 and the
overlay is always drawn at full resolution.

## New episodes

Copy `episodes/ep001.json`, change `id`, `title`, `entrants` (ISO country codes
from `simarena/countries.py`) and `seed_base`.

## Assets

Flags: [flag-icons](https://github.com/lipis/flag-icons) (MIT). Font: Anton (SIL OFL).
Licences are in `assets/`.
