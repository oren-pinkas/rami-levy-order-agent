#!/usr/bin/env bash
# Start Chrome with remote debugging so Playwright can attach.
# Uses your normal Chrome user-data (already logged into Rami Levy).
#
# Why the old script failed:
#   1) `open -a … --args` often ignores flags if Chrome is already running
#      (profile-picker counts as running).
#   2) CDP does not come up until a profile is actually selected.
#
# This launches the Chrome binary directly and pins a profile directory
# so the picker is skipped.
#
# Usage:
#   ./scripts/chrome-cdp.sh                 # last-used / Default
#   CHROME_PROFILE="Profile 1" ./scripts/chrome-cdp.sh
#   CDP_PORT=9222 ./scripts/chrome-cdp.sh
set -euo pipefail

PORT="${CDP_PORT:-9222}"
ENDPOINT="http://127.0.0.1:${PORT}/json/version"
CHROME="${CHROME_BIN:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
USER_DATA="${CHROME_USER_DATA_DIR:-$HOME/Library/Application Support/Google/Chrome}"

if [[ ! -x "$CHROME" ]]; then
  echo "Chrome not found at: $CHROME" >&2
  echo "Set CHROME_BIN to your Chrome binary." >&2
  exit 1
fi

if curl -fsS "$ENDPOINT" >/dev/null 2>&1; then
  echo "CDP already up at http://127.0.0.1:${PORT}"
  curl -fsS "$ENDPOINT" | python3 -c 'import sys,json; d=json.load(sys.stdin); print("browser:", d.get("Browser")); print("ws:", d.get("webSocketDebuggerUrl"))'
  exit 0
fi

# Any Chrome process without CDP → flags from a second launch are ignored.
if pgrep -x "Google Chrome" >/dev/null 2>&1; then
  echo "Google Chrome is already running, but nothing is listening on :${PORT}." >&2
  echo "Quit Chrome fully (Cmd+Q), wait until the dock icon is gone, then re-run." >&2
  exit 1
fi

# Resolve profile: env → last_used in Local State → Default
PROFILE="${CHROME_PROFILE:-}"
if [[ -z "$PROFILE" ]]; then
  PROFILE="$(CHROME_USER_DATA_DIR="$USER_DATA" python3 - <<'PY'
import json, os
from pathlib import Path
p = Path(os.environ["CHROME_USER_DATA_DIR"]) / "Local State"
profile = "Default"
if p.exists():
    data = json.loads(p.read_text())
    profile = data.get("profile", {}).get("last_used") or "Default"
print(profile)
PY
)"
fi

echo "Starting Chrome binary with CDP…"
echo "  user-data-dir: $USER_DATA"
echo "  profile:       $PROFILE"
echo "  port:          $PORT"

# --remote-allow-origins=* is required for Playwright/CDP on modern Chrome.
# Launch in background; do not use `open -a` (drops args).
"$CHROME" \
  --remote-debugging-port="${PORT}" \
  --remote-allow-origins="*" \
  --user-data-dir="$USER_DATA" \
  --profile-directory="$PROFILE" \
  --no-first-run \
  --no-default-browser-check \
  about:blank \
  >/tmp/chrome-cdp.log 2>&1 &
echo $! >/tmp/chrome-cdp.pid

for i in $(seq 1 40); do
  if curl -fsS "$ENDPOINT" >/dev/null 2>&1; then
    echo "CDP ready: http://127.0.0.1:${PORT}"
    curl -fsS "$ENDPOINT" | python3 -c 'import sys,json; d=json.load(sys.stdin); print("browser:", d.get("Browser"))'
    echo "Your profiles: Default=opmed.ai, Profile 1=Work"
    echo "If RL login is on the other profile, Cmd+Q then: CHROME_PROFILE=\"Profile 1\" $0"
    exit 0
  fi
  sleep 0.25
done

echo "Chrome launched but CDP did not answer on :${PORT}." >&2
echo "Last log lines:" >&2
tail -n 40 /tmp/chrome-cdp.log >&2 || true
exit 1
