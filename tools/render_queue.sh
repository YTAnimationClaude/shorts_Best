#!/usr/bin/env bash
# Render a list of episodes one after another (frames already on disk are reused).
#   tools/render_queue.sh [--after PID] ep003 ep004 ...
# Each finished episode leaves out/<id>/done; progress goes to out/<id>/render.log.
cd "$(dirname "$0")/.."
if [ "${1:-}" = "--after" ]; then tail --pid="$2" -f /dev/null; shift 2; fi
for ep in "$@"; do
  mkdir -p "out/$ep"
  if python3 make_episode.py "episodes/$ep.json" --quality hd >> "out/$ep/render.log" 2>&1; then
    touch "out/$ep/done"
  else
    touch "out/$ep/failed"
  fi
done
