#!/usr/bin/env bash
# Put a finished video on its own branch, media/<slug>, without touching main or the
# working tree. The publish workflow downloads it from there.
#
#   publish/stage_media.sh <slug> <path/to/final.mp4>
#
# Run only after the owner has approved the video in chat.
set -euo pipefail
slug="${1:?usage: stage_media.sh <slug> <video.mp4>}"
video="${2:?usage: stage_media.sh <slug> <video.mp4>}"
[ -f "$video" ] || { echo "no such file: $video" >&2; exit 1; }
case "$slug" in *[!a-z0-9-]*) echo "slug must be lowercase letters, digits and dashes" >&2; exit 1;; esac
size=$(stat -c %s "$video")
[ "$size" -lt 95000000 ] || { echo "video is over 95 MB; GitHub refuses files over 100 MB" >&2; exit 1; }

blob=$(git hash-object -w "$video")
tree=$(printf '100644 blob %s\tvideo.mp4\n' "$blob" | git mktree)
commit=$(git -c user.name="${GIT_AUTHOR_NAME:-Claude}" -c user.email="${GIT_AUTHOR_EMAIL:-noreply@anthropic.com}" \
  commit-tree "$tree" -m "Media for $slug ($((size / 1024 / 1024)) MB)")
git -c push.negotiate=true push --force origin "$commit:refs/heads/media/$slug"
echo "media/$slug now holds $(basename "$video") ($size bytes)"
