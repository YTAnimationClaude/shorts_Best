# Channel decisions

Record of what has been decided for the channel and what is still only proposed.
Last updated: 2026-12-12.

## Decided

| Item | Decision |
|---|---|
| Concept | 3D physics competitions as Shorts: marble races between countries, no voiceover |
| Channel name | **Marblympia** |
| Handle | **@Marblympia** (not in use when checked on 2026-12-12; confirm in YouTube's handle picker) |
| Profile picture | Option 3: cluster of seven flag marbles (`branding/profile.png`) |
| Banner | Option 1: name on the left, 2x4 flag marbles on the right (`branding/banner.png`) |
| Description | "8 countries enter. 1 wins. A new 3D marble race every day. Pick your country and comment before the finish line." |

### Open risk on the name

"Marblympia" echoes "Olympia" and "Olympics". The International Olympic Committee
enforces those marks, and the best-known marble racing channel is understood to
have renamed its "MarbleLympics" series for that reason. Fallback names whose
handles were also free on 2026-12-12: **Nations On A Roll** (@NationsOnARoll),
**One Nation Wins** (@OneNationWins). Changing the name on the art is one command:

```bash
BRANDING_REUSE=1 python tools/make_branding.py "NEW NAME" "8 ENTER. 1 WINS. EVERY DAY." final
```

## Proposed, not yet confirmed

| Item | Proposal |
|---|---|
| Tagline (on the banner) | "8 enter. 1 wins. Every day." |
| Channel keywords | marble race, country marble race, marble run, flag race, countries, simulation, satisfying, which country wins, shorts |
| Video hashtags | `#shorts #marblerace #countries` on every video, plus one of `#satisfying #simulation #flags #whowins` |
| Title formula | "8 Countries, 1 Winner. Pick Yours" early on; "USA vs Brazil vs Japan: Marble Race #12" once the series has fans |
| On-screen hook | "PICK YOUR COUNTRY" |
| Cover frame | Hero close-up of all eight flag marbles with "WHICH COUNTRY WINS?" |
| Pinned comment | "Comment your flag and I'll add it" |
| Schedule | One Short a day for 30 days, then double down on the best-retaining format |
| Audience setting | Not made for kids (keeps comments on) |
| Category | Entertainment |
| Watermark | `branding/watermark_150.png` |
| Home page | Shorts shelf first, then playlists per series; best-performing race as featured video |

## Names that were checked and are taken

@MarbleNations (300 subscribers, 22 videos) plus at least eight other channels
named "Marble Nations"; @SimArena; @PickYourWinner; @RollingNations;
@NationRoll; @GlobeMarbles; @MarbleRepublic; @MarbleFlags; @NationDrop.

## Formats in use (from episode 3)

| Format | Episodes | On-screen hook |
|---|---|---|
| Elimination ring, every country in the world | 3 Europe, 5 Asia, 7 Americas + Oceania, 9 Africa, 12 World Final (top 4 of each round) | "LAST COUNTRY STANDING" |
| Flag battle for a map | 4 (six flags), 8 (four flags), 11 (eight flags) | "WHICH FLAG TAKES OVER?" |
| Marble race, 12 countries, themed course | 6 Ice Run, 10 Lava Run | "12 COUNTRIES, 1 WINNER" |

Rules followed for titles and line-ups: titles never name a previous winner; flag
battles avoid pairing countries that are in an active conflict and use "battle for the
map" wording rather than war wording; every round is decided by the physics, never edited.

## Release plan for episodes 3 to 12 (times in German time)

| Episode | Video | Release | State on 2026-12-17 |
|---|---|---|---|
| 3 | Last Country Standing: Europe | Dec 17, 17:30 | public |
| 4 | 6 Flags Battle for 1 Map | Dec 18, 01:30 | scheduled on YouTube |
| 5 | Last Country Standing: Asia | Dec 18, 09:30 | scheduled on YouTube |
| 6 | 12 Countries, 1 Winner: Ice Run | Dec 18, 17:30 | scheduled on YouTube |
| 7 | Last Country Standing: Americas + Oceania | Dec 19, 01:30 | rendered, upload on Dec 18 |
| 8 | Germany vs France vs Italy vs Spain: 4 Flags, 1 Map | Dec 19, 09:30 | rendered, upload on Dec 18 |
| 9 | Last Country Standing: Africa | Dec 19, 17:30 | rendered, upload on Dec 18 |
| 10 | 12 Countries, 1 Winner: Lava Run | Dec 20, 01:30 | rendered, upload on Dec 18 |
| 11 | 8 Flags Battle for 1 Map | Dec 20, 09:30 | rendered, upload on Dec 18 |
| 12 | World Final | Dec 20, 17:30 | rendered, upload on Dec 19 |

Uploads are spread over three days because the YouTube API allows about six uploads
a day. Every finished video is stored on its `media/<slug>` branch; uploading one is
`tools/publish_episode.sh <slug> - "<release time>"`.
