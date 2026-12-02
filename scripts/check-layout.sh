#!/bin/sh
# Layout check: screenshots every page at phone (390 px, light + dark), tablet (820) and desktop (1440) and reports
# anything that sticks out sideways. Run it after CSS / template changes:
#   scripts/check-layout.sh                  # all three sizes
#   scripts/check-layout.sh phone tablet     # only some
# Screenshots: layout-shots/ (git-ignored; open the PNGs to look). Exit code 1 if any page has a problem.
#
# Needs the Playwright image (pulled 2026-12-02):  docker pull mcr.microsoft.com/playwright/python:v1.49.0-noble
# Logs in with a temporary session for the first active admin, made with cfb.auth.create_session. The token is kept
# in a private temp file, never printed, and the session is deleted when the script ends (even on error / Ctrl-C).
# Side effect: that admin's "last login" time is updated.
set -eu

APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$APP_DIR"
IMAGE="mcr.microsoft.com/playwright/python:v1.49.0-noble"
OUT="$APP_DIR/layout-shots"

# Only WEB_BIND / WEB_PORT are read from .env (nothing else in it is touched or printed)
WEB_BIND="$(grep -E '^WEB_BIND=' .env | cut -d= -f2-)"
WEB_PORT="$(grep -E '^WEB_PORT=' .env | cut -d= -f2-)"
BASE="http://${WEB_BIND}:${WEB_PORT:-8000}"

WORK="$(mktemp -d)"
chmod 700 "$WORK"
mkdir -p "$WORK/shots"

end_session() {
    if [ -s "$WORK/token.txt" ]; then
        docker compose exec -T app python -c "
import sys
from cfb.web.main import connect
from cfb import auth
with connect() as conn:
    auth.end_session(conn, sys.stdin.read().strip())
" < "$WORK/token.txt" && echo "Temporary session ended."
    fi
    rm -rf "$WORK"
}
trap end_session EXIT INT TERM

(umask 077 && docker compose exec -T app python -c "
from cfb.web.main import connect
from cfb import auth
with connect() as conn:
    row = conn.execute('SELECT id FROM users WHERE is_admin AND active ORDER BY id LIMIT 1').fetchone()
    print(auth.create_session(conn, row[0]))
" > "$WORK/token.txt")

GAME_ID="$(docker compose exec -T db psql -U fb-user -d football -Atc \
  "SELECT id FROM games WHERE league = 'cfb' AND completed ORDER BY start_time DESC LIMIT 1")"

cp scripts/check_layout.py "$WORK/check_layout.py"
echo "Checking $BASE (this takes about a minute)..."
STATUS=0
docker run --rm --network host --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$WORK:/work" "$IMAGE" \
    sh -c "pip install -q --user --disable-pip-version-check playwright==1.49.0 >/dev/null 2>&1; \
           python /work/check_layout.py '$BASE' '$GAME_ID' $*" || STATUS=$?

rm -rf "$OUT"
cp -r "$WORK/shots" "$OUT"
echo "Screenshots: $OUT"
exit $STATUS
