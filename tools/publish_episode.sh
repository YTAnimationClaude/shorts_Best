#!/usr/bin/env bash
# Approve one finished episode and hand it to the publisher.
#   tools/publish_episode.sh <slug> <video.mp4> "<YYYY-MM-DD HH:MM>"   (time in the channel's timezone)
# A time in the past publishes at once; a future time is scheduled on YouTube.
# Pass "-" as the video when it is already on its media/<slug> branch.
set -euo pipefail
slug="$1"; video="$2"; when="$3"
cd "$(dirname "$0")/.."
branch=$(git rev-parse --abbrev-ref HEAD)
git fetch -q origin main
git merge -q --no-edit origin/main            # picks up the publisher's own result commits
[ "$video" = "-" ] || publish/stage_media.sh "$slug" "$video"
python3 - "$slug" "$when" <<'PY'
import json, sys
p = f"videos/{sys.argv[1]}/post.json"
d = json.load(open(p))
d["approved"], d["publish_at"] = True, sys.argv[2]
with open(p, "w") as f:
    json.dump(d, f, indent=2, ensure_ascii=False)
    f.write("\n")
PY
python3 publish/publish.py check | grep "$slug"
git add "videos/$slug/post.json"
git commit -q -m "Approve $slug for publishing at $when"
git push -q origin "$branch"
git push -q origin "$branch:main"
echo "pushed $slug to main at $(git rev-parse --short HEAD)"
