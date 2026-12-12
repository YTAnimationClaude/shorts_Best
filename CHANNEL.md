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
