#!/usr/bin/env bash
# Double-click this file in Finder to start the editor.
# Serves the project root (so frame iframes can resolve "../source/index.html"),
# disables HTTP caching, AND accepts POST /__save so the editor can write
# edits.json straight into the repo without a Save-As dialog.
cd "$(dirname "$0")"
PORT=5731

# ── Prerequisites ──────────────────────────────────────────────────────────
# prereqs.sh checks Apple's Command Line Tools (git + python3), Python 3.9+
# and Node.js 18+, installs whatever is missing (no admin password; Node and
# a fallback Python land in ~/Woven/runtime) and draws a 0-100% bar. On a
# failure keep the window open so the message stays readable.
RT="${WOVEN_RUNTIME_DIR:-$HOME/Woven/runtime}"
echo ""
echo "  Checking what Woven needs..."
if ! /bin/bash ./prereqs.sh; then
  echo "  Press Return to close this window."
  read -r _
  exit 1
fi
[ -d "$RT/node/bin" ] && PATH="$RT/node/bin:$PATH"
[ -d "$RT/python/bin" ] && PATH="$RT/python/bin:$PATH"
export PATH

# Same search as prereqs.sh, which has just made sure one exists.
find_python() {
  for cand in python3 python3.14 python3.13 python3.12 python3.11 python3.10 python3.9; do
    if command -v "$cand" >/dev/null 2>&1; then
      if "$cand" -c 'import sys; raise SystemExit(0 if sys.version_info[:2] >= (3, 9) else 1)' >/dev/null 2>&1; then
        echo "$cand"; return 0
      fi
    fi
  done
  return 1
}
PY="$(find_python)"
echo ""

( sleep 0.6 && open "http://localhost:$PORT/editor/" ) &
EDITOR_PORT=$PORT exec "$PY" ./serve.py
