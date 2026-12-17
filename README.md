# Sim Arena: generated physics-race Shorts

One command turns a seed into a finished 1080x1920 Short: a physics contest between
countries, rendered in 3D, with live standings, synced impact sounds and a winner card.

Three formats, chosen by `"style"` in the episode file:

| Style | What happens | Episode example |
|---|---|---|
| `race` (default) | Marbles race down an obstacle course; first over the line wins | `episodes/ep006.json` (12 countries, `"theme": "ice"`) |
| `ring` | Marbles bounce inside a rotating ring with a growing gap; last one inside wins | `episodes/ep003.json` (a whole continent via `"group"`) |
| `territory` | Each flag owns tiles and one ball; a ball flips rival tiles; most tiles at zero wins | `episodes/ep004.json` (4, 6 or 8 countries) |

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
| Ring | `simarena/ring.py` | Elimination ring simulation and its round selection (steady eliminations, short final duel) |
| Flag battle | `simarena/territory.py` | Tile battle simulation and its selection (lead changes, decided in the last seconds) |
| Countries | `simarena/countries.py` | All 195 countries with names, short codes and continents |
| Render | `simarena/render_blender.py` | Replays any style in Blender (Cycles) |
| Overlay | `simarena/overlay.py` | Title, standings (ranking strip, roster or tile counts), winner card |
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

```bash
# render several episodes back to back, detached from the terminal
tools/render_queue.sh ep003 ep004 ep005
```

## New episodes

Copy an episode file of the style you want, change `id`, `title`, `entrants` (ISO
country codes from `simarena/countries.py`, or `"group"` for whole continents) and
`seed_base`. Run once with `--sim-only` to pick the round, then write the chosen
`seed` into the file so the same round is reproduced every time.

Optional keys: `subtitle`, `win_text`, `cta` (on-screen texts), `theme` (`neon`, `ice`,
`lava`, `blue`, `red`, `green`, `purple`, `orange`, `gold`), `qualify` (ring: how many are marked
as qualified), `ring` (ring settings such as `grow_every`), `seconds` (flag battle length).

## Assets

Flags: [flag-icons](https://github.com/lipis/flag-icons) (MIT). Font: Anton (SIL OFL).
Licences are in `assets/`.
