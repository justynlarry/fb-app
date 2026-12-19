"""Web UI. Pages only read from Postgres; the worker does all the fetching."""
from collections import Counter
import hmac
import ipaddress
import os
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Literal
from urllib.parse import quote, urlsplit
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from psycopg.errors import UniqueViolation
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from cfb import alerts, coordinators, paper, schedule
from cfb import settings as app_settings
from cfb.auth import (
    SESSION_DAYS,
    authenticate,
    change_password,
    create_session,
    end_session,
    record_attempt,
    session_user,
    too_many_failures,
)
from cfb.db import connect
from cfb.espn import CBB_CONFERENCES
from cfb.model import MODEL_VERSION
from cfb.nfl_model import MODEL_VERSION as NFL_MODEL_VERSION
from cfb.nba_model import MODEL_VERSION as NBA_MODEL_VERSION
from cfb.cbb_model import MODEL_VERSION as CBB_MODEL_VERSION
from cfb.nfl_availability import PRACTICE as NFL_PRACTICE, p_sit as nfl_p_sit
from cfb.nfl_qbs import depth_chart as nfl_depth_chart
from cfb.nfl_qbs import qb_out_suggestion as nfl_qb_out_suggestion
from cfb.picks import make_pick, recorded_pick
from cfb.qbs import qb_out_suggestion
from cfb.signups import SignupError, approve, create_invite, open_invite, reject, submit
from cfb.users import UserError, add_user, all_users, reset_password, set_active, set_admin

WEB_DIR = Path(__file__).parent
LOCAL_TZ = ZoneInfo(os.environ.get("TZ", "America/Denver"))
# Display time zones a user can pick (users.time_zone): IANA name -> label shown on the pages.
# Arizona (America/Phoenix) has no daylight saving time, so it isn't the same as Mountain.
TIME_ZONES = {
    "America/New_York": "Eastern",
    "America/Chicago": "Central",
    "America/Denver": "Mountain",
    "America/Phoenix": "Arizona",
    "America/Los_Angeles": "Pacific",
    "America/Anchorage": "Alaska",
    "Pacific/Honolulu": "Hawaii",
}


# Avatars users can pick on /account: key = the file name in static/img/avatars/ (and what users.avatar stores),
# value = the name shown under the picture.  Order = order in the picker.
AVATARS = {
    "odin": "Odin",
    "thor": "Thor",
    "loki": "Loki",
    "loki-toboggan": "Toboggan Loki",
    "freyja": "Freyja",
    "heimdall": "Heimdall",
    "tyr": "Tyr",
    "frigg": "Frigg",
    "sif": "Sif",
    "baldr": "Baldr",
    "valkyrie": "Valkyrie",
    "fenrir": "Fenrir",
    "sleipnir": "Sleipnir",
}


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=WEB_DIR / "static"), name="static")
templates = Jinja2Templates(directory=WEB_DIR / "templates")
templates.env.globals["TIME_ZONES"] = TIME_ZONES     # the header picker and the "times in ..." labels
templates.env.globals["AVATARS"] = AVATARS          # the account page's picker and every avatar's name

SESSION_COOKIE = "session"
DOCKER_NETWORK = ipaddress.ip_network("172.16.0.0/12")   # the cloudflared container lives here


def client_ip(request):
    """The visitor's real IP. Through the tunnel, Cloudflare puts it in a header."""
    direct = request.client.host if request.client else None
    if direct and ipaddress.ip_address(direct) in DOCKER_NETWORK:
        return request.headers.get("cf-connecting-ip") or direct
    return direct


def same_origin(request):
    """True if a POST came from one of our own pages (blocks cross-site form posts)."""
    origin = request.headers.get("origin")
    if origin is None:
        return False
    return urlsplit(origin).netloc == request.headers.get("host")


def viewer_tz(request):
    """The time zone to show times in for this request's user (Mountain if none)."""
    return ZoneInfo(getattr(request.state, "tz_name", "America/Denver"))


def safe_next(url):
    """Only redirect to our own pages (blocks /login?next_url=https://evil.example)."""
    if url.startswith("/") and not url.startswith("//") and "\\" not in url:
        return url
    return "/"


def set_session_cookie(request, response, token):
    """Store the session token in an HttpOnly cookie."""
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_DAYS * 24 * 3600,
        httponly=True,
        samesite="lax",
        secure=request.headers.get("x-forwarded-proto") == "https",
    )


def require_admin(request):
    """Stop non-admins from changing data."""
    if not request.state.user["is_admin"]:
        raise HTTPException(status_code=403, detail="Only admins can do that.")


@app.middleware("http")
async def require_login(request: Request, call_next):
    """Every page needs a logged-in user, except the login page and static files."""
    path = request.url.path
    # Plain http:// through Cloudflare: send the browser to https:// before anything else
    if request.headers.get("x-forwarded-proto") == "http" and request.headers.get("cf-connecting-ip"):
        return RedirectResponse(str(request.url.replace(scheme="https")), status_code=301)
    if request.method == "POST" and not same_origin(request):
        return PlainTextResponse("Forbidden", status_code=403)
    if path in ("/login", "/signup") or path.startswith("/static/"):
        return await call_next(request)
    if path == "/metrics":
        return metrics(request)     # its own check: a bearer token, LAN only (no login session)

    with connect() as conn:
        user = session_user(conn, request.cookies.get(SESSION_COOKIE))
        live = {}
        favorites = set()
        todo = None
        if user is not None:
            rows = conn.execute(LIVE_NOW_SQL).fetchall()
            live = {league: games for league, games in rows}
            fav_rows = conn.execute(FAVORITES_SQL, {"user_id": user["id"]}).fetchall()
            favorites = {(league, school) for league, school in fav_rows}
            if user["is_admin"]:
                todo = admin_todo(conn)

    if user is None:
        if request.headers.get("hx-request"):
            # HTMX refresh (scores page): tell the browser to go to the login page
            return Response(status_code=401, headers={"HX-Redirect": "/login"})
        if request.method != "GET":
            return PlainTextResponse("Please log in.", status_code=401)
        # Keep the query string (e.g. /results?season=2026&week=13) so the login lands on the same view.
        # quote() encodes ? & = too, so it stays one next_url value; safe_next checks it after login.
        wanted = path + ("?" + request.url.query if request.url.query else "")
        return RedirectResponse("/login?next_url=" + quote(wanted), status_code=303)

    if user["must_change_password"] and path not in ("/account/password", "/logout"):
        return RedirectResponse("/account/password", status_code=303)

    request.state.user = user
    request.state.live = live
    request.state.favorites = favorites
    request.state.admin_todo = todo          # None for non-admins
    request.state.tz_name = user["time_zone"] if user["time_zone"] in TIME_ZONES else "America/Denver"
    return await call_next(request)


def metrics(request: Request):
    """Prometheus scrape: paper-model rows and the worker jobs' last runs (cfb/paper.py metrics_text).
    Off (404) unless METRICS_TOKEN is set in .env; needs "Authorization: Bearer <METRICS_TOKEN>"; refused through
    Cloudflare (a CF-Connecting-IP header), so it's reachable only on the LAN address."""
    token = os.environ.get("METRICS_TOKEN", "")
    if not token or request.method != "GET":
        return PlainTextResponse("Not Found", status_code=404)
    if request.headers.get("cf-connecting-ip"):
        return PlainTextResponse("Forbidden", status_code=403)
    given = request.headers.get("authorization", "")
    if not hmac.compare_digest(given.encode(), f"Bearer {token}".encode()):
        return PlainTextResponse("Unauthorized", status_code=401)
    today = datetime.now()
    season = today.year if today.month >= 8 else today.year - 1     # January bowls belong to last fall's season
    with connect() as conn:
        in_season = {
            league: conn.execute(
                """SELECT EXISTS (SELECT 1 FROM games WHERE league = %s AND season = %s
                                  AND start_time BETWEEN now() - interval '3 days' AND now() + interval '10 days')""",
                (league, season),
            ).fetchone()[0]
            for league in ("cfb", "nfl")
        }
    return PlainTextResponse(paper.metrics_text(season, in_season), media_type="text/plain; version=0.0.4")


# Games in progress right now, per league, for the live dot on "Scores" in the menu.
# updated_at: if the poller has stopped, an old 'in' row must not keep the dot on forever.
LIVE_NOW_SQL = """
    SELECT g.league, count(*) AS games
    FROM live_scores l
    JOIN games g ON g.id = l.game_id
    WHERE l.state = 'in'
      AND l.updated_at > now() - interval '15 minutes'
    GROUP BY g.league
"""

# Things waiting on /admin, for the red badge on the Admin link (admins only).  A job counts as failed when its
# latest finished run in the last 24 h failed (a failure the retry fixed doesn't count, like the alert digest), or
# when a run has been going for HUNG_HOURS+ with no finish.
ADMIN_TODO_SQL = """
    SELECT (SELECT count(*) FROM signup_requests WHERE status = 'pending') AS signups,
           (SELECT count(*) FROM coach_changes WHERE status = 'pending') AS coaches,
           (SELECT count(*) FROM coordinator_changes WHERE status = 'pending') AS coordinators,
           (SELECT coalesce(array_agg(job ORDER BY job), '{}')
            FROM (
                SELECT job
                FROM job_runs
                WHERE started_at >= now() - interval '24 hours'
                GROUP BY job
                HAVING (array_agg(ok ORDER BY started_at DESC) FILTER (WHERE finished_at IS NOT NULL))[1] IS FALSE
                    OR count(*) FILTER (WHERE finished_at IS NULL
                                          AND started_at < now() - %(hung)s * interval '1 hour') > 0
            ) failed) AS failed_jobs
"""


def backup_problem():
    """What's wrong with the nightly backup, or None.  None too when ./backups isn't mounted in this container."""
    if not alerts.BACKUP_DIR.is_dir():
        return None
    newest = alerts.newest_backup()
    if newest is None:
        return "no nightly backup found"
    age, size, name = newest
    if age > alerts.BACKUP_MAX_HOURS:
        return f"newest backup is {age:.0f} h old"
    if size < alerts.BACKUP_MIN_BYTES:
        return f"newest backup is only {size / 1e6:.1f} MB"
    return None


def admin_todo(conn):
    """Counts for the Admin badge and the "Needs a look" list on /admin."""
    signups, coaches, coordinators, failed_jobs = conn.execute(
        ADMIN_TODO_SQL, {"hung": alerts.HUNG_HOURS}
    ).fetchone()
    backup = backup_problem()
    total = signups + coaches + coordinators + len(failed_jobs) + (1 if backup else 0)
    return {
        "signups": signups,
        "coaches": coaches,
        "coordinators": coordinators,
        "failed_jobs": failed_jobs,
        "backup": backup,
        "total": total,
    }

# The logged-in user's starred teams, as (league, school) pairs.  Pages match them by name,
# which is unique per league (teams has UNIQUE (league, school)).
FAVORITES_SQL = """
    SELECT t.league, t.school
    FROM favorite_teams f
    JOIN teams t ON t.id = f.team_id
    WHERE f.user_id = %(user_id)s
"""


# One game for the game page: teams, kickoff, live or final score, stadium, TV networks.
GAME_SQL = """
SELECT g.id AS game_id, g.league, g.season, g.week, g.season_type,
    g.start_time, g.start_time_tbd, g.neutral_site, g.notes,
    a.school AS away, h.school AS home,
    g.away_id, g.home_id,
    a.espn_id AS away_espn_id, h.espn_id AS home_espn_id,
    COALESCE(l.state, CASE WHEN g.completed THEN 'post' END) AS state,
    l.status_detail, l.down_distance,
    COALESCE(l.away_score, g.away_points) AS away_score,
    COALESCE(l.home_score, g.home_points) AS home_score,
    l.possession_team_id = g.away_id AS away_has_ball,
    l.possession_team_id = g.home_id AS home_has_ball,
    l.away_timeouts, l.home_timeouts,
    l.away_rank, l.home_rank, l.away_record, l.home_record,
    v.name AS venue, v.city, v.state AS venue_state, v.dome,
    (SELECT string_agg(DISTINCT b.network, ', ')
       FROM game_broadcasts b WHERE b.game_id = g.id) AS networks
FROM games g
JOIN teams h ON h.id = g.home_id
JOIN teams a ON a.id = g.away_id
LEFT JOIN live_scores l ON l.game_id = g.id
LEFT JOIN venues v ON v.id = g.venue_id
WHERE g.id = %(game_id)s
"""


# Game page: every weather forecast saved for this game (cfb/weather.py, one per day), oldest first;
# the page shows the newest one and folds the earlier ones under it.
GAME_WEATHER_SQL = """
SELECT forecast_date, temperature_f, wind_mph, gust_mph, precip_in
FROM weather_forecasts
WHERE game_id = %(game_id)s
ORDER BY forecast_date
"""


# Game page, NFL: the model's starting QB for each team (nflverse's projected / actual starter).
GAME_NFL_QBS_SQL = """
SELECT team_id, qb_name
FROM nfl_starters
WHERE game_id = %(game_id)s
"""


# College football only: each team's offense by half (1, 2, 3 = overtime) from play-by-play (table plays).
# Pass and rush plays only.  ppa = CFBD's value per play (the one that matches our box scores), not the
# file's own EPA.  passers = each passer and his number of passes that half, most first.
GAME_HALVES_SQL = """
WITH p AS (
    SELECT offense_id,
           CASE WHEN period <= 2 THEN 1
                WHEN period <= 4 THEN 2
                ELSE 3 END AS half,
           is_pass, is_rush, success, ppa, passer
    FROM plays
    WHERE game_id = %(game_id)s
      AND (is_pass OR is_rush)
),
passers AS (
    SELECT offense_id, half,
           string_agg(passer || ' ' || n, ', ' ORDER BY n DESC) AS passers
    FROM (SELECT offense_id, half, passer, count(*) AS n
          FROM p
          WHERE is_pass AND passer IS NOT NULL
          GROUP BY offense_id, half, passer) AS x
    GROUP BY offense_id, half
)
SELECT p.half, t.school AS team, p.offense_id = g.home_id AS is_home,
       count(*) AS plays,
       avg(p.ppa) AS ppa,
       avg(p.success::int)::float8 AS success,
       count(*) FILTER (WHERE p.is_pass) AS passes,
       avg(p.ppa) FILTER (WHERE p.is_pass) AS pass_ppa,
       avg(p.success::int) FILTER (WHERE p.is_pass)::float8 AS pass_success,
       count(*) FILTER (WHERE p.is_rush) AS rushes,
       avg(p.ppa) FILTER (WHERE p.is_rush) AS rush_ppa,
       avg(p.success::int) FILTER (WHERE p.is_rush)::float8 AS rush_success,
       max(s.passers) AS passers
FROM p
JOIN games g ON g.id = %(game_id)s
JOIN teams t ON t.id = p.offense_id
LEFT JOIN passers s ON s.offense_id = p.offense_id AND s.half = p.half
GROUP BY p.half, t.school, g.home_id, p.offense_id
ORDER BY p.half, is_home
"""


# Market line at every odds save before kickoff: the median across the books in that save.
# t = epoch milliseconds and ::float8 numbers, so the rows can go straight to the chart as JSON.
GAME_LINE_HISTORY_SQL = """
SELECT s.fetched_at,
       (extract(epoch FROM s.fetched_at) * 1000)::float8 AS t,
       count(*) AS books,
       (percentile_cont(0.5) WITHIN GROUP (ORDER BY s.spread))::float8 AS spread,
       (percentile_cont(0.5) WITHIN GROUP (ORDER BY s.total))::float8 AS total
FROM odds_snapshots s
JOIN games g ON g.id = s.game_id
WHERE s.game_id = %(game_id)s
  AND s.fetched_at < g.start_time
GROUP BY s.fetched_at
ORDER BY s.fetched_at
"""

# ESPN's line (one book, DraftKings) each time it changed before tip-off, oldest first (espn_lines, logged by the
# poller).  The NBA's only line source so far; the last row is the line now.
GAME_ESPN_LINES_SQL = """
SELECT e.seen_at,
       (extract(epoch FROM e.seen_at) * 1000)::float8 AS t,
       e.provider,
       e.home_spread::float8 AS home_spread, e.home_spread_price, e.away_spread_price,
       e.total::float8 AS total, e.over_price, e.under_price,
       e.home_ml, e.away_ml,
       e.open_home_spread::float8 AS open_home_spread, e.open_total::float8 AS open_total,
       e.open_home_ml, e.open_away_ml
FROM espn_lines e
JOIN games g ON g.id = e.game_id
WHERE e.game_id = %(game_id)s
  AND e.seen_at < g.start_time
ORDER BY e.seen_at
"""

# Our number and pick at every save (pick_log), oldest first; the last row is the current pick.
GAME_PICKS_SQL = """
SELECT recorded_at,
       (extract(epoch FROM recorded_at) * 1000)::float8 AS t,
       our_spread::float8 AS our_spread, our_total::float8 AS our_total,
       market_spread::float8 AS market_spread, market_total::float8 AS market_total,
       books, tier, side, bet_spread::float8 AS bet_spread, bet_price, bet_book,
       total_side, bet_total::float8 AS bet_total, total_price, total_book
FROM pick_log
WHERE game_id = %(game_id)s
  AND model_version = %(version)s
ORDER BY recorded_at
"""

# NBA "Our numbers" (no pick_log for the NBA): the same columns as GAME_PICKS_SQL so game.html and the chart reuse
# them. One row per nba-v1 paper run (paper_predictions, every morning's number kept), against ESPN's line showing when
# it was made (else the first after it, before tip-off). Games from before paper tracking get the backtest replay
# against the Kaggle close instead (recorded_at NULL, is_backtest true). tier is NULL: NBA leans are paper only.
# Also NCAAB (cbb-v1, 2026-12-04): same paper runs vs ESPN's line; backtest replays vs the CLOSE_ORDER book.
GAME_NBA_OURS_SQL = """
SELECT p.created_at AS recorded_at,
       (extract(epoch FROM p.created_at) * 1000)::float8 AS t,
       p.spread::float8 AS our_spread, p.total::float8 AS our_total,
       e.home_spread::float8 AS market_spread, e.total::float8 AS market_total,
       1 AS books, NULL::text AS tier,
       CASE WHEN p.spread < e.home_spread THEN 'home' WHEN p.spread > e.home_spread THEN 'away' END AS side,
       e.home_spread::float8 AS bet_spread,
       CASE WHEN p.spread < e.home_spread THEN e.home_spread_price ELSE e.away_spread_price END AS bet_price,
       e.provider AS bet_book,
       CASE WHEN p.total > e.total THEN 'over' WHEN p.total < e.total THEN 'under' END AS total_side,
       e.total::float8 AS bet_total,
       CASE WHEN p.total > e.total THEN e.over_price ELSE e.under_price END AS total_price,
       e.provider AS total_book,
       false AS is_backtest
FROM paper_predictions p
JOIN games g ON g.id = p.game_id
LEFT JOIN LATERAL (     -- ESPN's line showing when our number was made, else the first one after it (before tip-off)
    SELECT * FROM espn_lines e
    WHERE e.game_id = p.game_id AND e.home_spread IS NOT NULL AND e.seen_at < g.start_time
    ORDER BY (e.seen_at > p.created_at),
             CASE WHEN e.seen_at <= p.created_at THEN -extract(epoch FROM e.seen_at) ELSE extract(epoch FROM e.seen_at) END
    LIMIT 1
) e ON true
WHERE p.game_id = %(game_id)s AND p.model_version = %(version)s

UNION ALL

SELECT NULL, NULL,
       pr.spread::float8, pr.total::float8,
       k.spread::float8, k.over_under::float8,
       1, NULL,
       CASE WHEN pr.spread < k.spread THEN 'home' WHEN pr.spread > k.spread THEN 'away' END,
       k.spread::float8, NULL, NULL,
       CASE WHEN pr.total > k.over_under THEN 'over' WHEN pr.total < k.over_under THEN 'under' END,
       k.over_under::float8, NULL, NULL,
       true
FROM predictions pr
LEFT JOIN LATERAL (     -- the close: Kaggle (NBA), else the first NCAAB book in cbb_model.CLOSE_ORDER
    SELECT l.spread, l.over_under
    FROM lines l
    WHERE l.game_id = pr.game_id AND l.provider = ANY(ARRAY['kaggle', 'sbro', 'cbbd-draftkings', 'cbbd-espn-bet', 'cbbd-teamrankings'])
    ORDER BY array_position(ARRAY['kaggle', 'sbro', 'cbbd-draftkings', 'cbbd-espn-bet', 'cbbd-teamrankings'], l.provider)
    LIMIT 1
) k ON true
WHERE pr.game_id = %(game_id)s AND pr.model_version = %(version)s AND pr.is_backtest
  AND NOT EXISTS (SELECT 1 FROM paper_predictions q WHERE q.game_id = %(game_id)s AND q.model_version = %(version)s)

ORDER BY recorded_at NULLS FIRST
"""

# Every book's line in the last save before kickoff.
GAME_BOOKS_SQL = """
SELECT s.book, s.fetched_at, s.spread::float8 AS spread, s.home_price, s.away_price,
       s.total::float8 AS total, s.over_price, s.under_price
FROM odds_snapshots s
WHERE s.game_id = %(game_id)s
  AND s.fetched_at = (
        SELECT max(s2.fetched_at)
        FROM odds_snapshots s2
        JOIN games g ON g.id = s2.game_id
        WHERE s2.game_id = %(game_id)s
          AND s2.fetched_at < g.start_time)
ORDER BY s.spread NULLS LAST, s.book
"""


# ---- Home dashboard ----
# Games in progress right now, both leagues.
DASH_LIVE_SQL = """
SELECT g.id AS game_id, g.league, a.school AS away, h.school AS home,
       a.espn_id AS away_espn_id, h.espn_id AS home_espn_id,
       l.away_score, l.home_score, l.status_detail
FROM live_scores l
JOIN games g ON g.id = l.game_id
JOIN teams a ON a.id = g.away_id
JOIN teams h ON h.id = g.home_id
WHERE l.state = 'in'
  AND l.updated_at > now() - interval '15 minutes'
  -- College basketball has 60+ games live on a Saturday: only ranked teams and the viewer's starred ones
  AND (g.league <> 'cbb'
       OR l.away_rank IS NOT NULL OR l.home_rank IS NOT NULL
       OR EXISTS (SELECT 1 FROM favorite_teams f
                  WHERE f.user_id = %(user_id)s AND f.team_id IN (g.home_id, g.away_id)))
ORDER BY g.league, g.start_time, a.school
"""

# Each starred team's next game, or one that started in the last 24 hours (so last night's result shows).
DASH_TEAMS_SQL = """
SELECT DISTINCT ON (f.team_id)
       t.league, t.school AS team, g.id AS game_id, g.start_time, g.start_time_tbd,
       a.school AS away, h.school AS home,
       a.espn_id AS away_espn_id, h.espn_id AS home_espn_id,
       COALESCE(l.state, CASE WHEN g.completed THEN 'post' END) AS state,
       COALESCE(l.away_score, g.away_points) AS away_score,
       COALESCE(l.home_score, g.home_points) AS home_score,
       l.status_detail
FROM favorite_teams f
JOIN teams t ON t.id = f.team_id
JOIN games g ON t.id IN (g.home_id, g.away_id)
JOIN teams a ON a.id = g.away_id
JOIN teams h ON h.id = g.home_id
LEFT JOIN live_scores l ON l.game_id = g.id
WHERE f.user_id = %(user_id)s
  AND g.start_time > now() - interval '1 day'
ORDER BY f.team_id, g.start_time
"""

# Play / Caution picks for the next 8 days: the latest pick_log row per game, both live models.
DASH_PLAYS_SQL = """
SELECT *
FROM (
    SELECT DISTINCT ON (p.game_id)
           p.game_id, g.league, g.start_time, p.tier, p.side,
           p.bet_spread::float8 AS bet_spread, p.bet_price, p.bet_book,
           abs(p.our_spread - p.market_spread)::float8 AS gap,
           a.school AS away, h.school AS home,
           a.espn_id AS away_espn_id, h.espn_id AS home_espn_id
    FROM pick_log p
    JOIN games g ON g.id = p.game_id
    JOIN teams a ON a.id = g.away_id
    JOIN teams h ON h.id = g.home_id
    WHERE p.model_version = ANY(%(versions)s)
      AND g.start_time > now()
      AND g.start_time < now() + interval '8 days'
    ORDER BY p.game_id, p.recorded_at DESC
) latest
WHERE tier IN ('play', 'caution')
ORDER BY start_time, away
"""

# Graded Play + Caution spread picks from the last 7 days, per league, Early ('first') and Late ('last').
DASH_RECORD_SQL = """
SELECT g.league, r.taken,
       count(*) FILTER (WHERE r.spread_outcome = 'win') AS wins,
       count(*) FILTER (WHERE r.spread_outcome = 'loss') AS losses,
       count(*) FILTER (WHERE r.spread_outcome = 'push') AS pushes,
       coalesce(sum(r.spread_units), 0)::float8 AS units
FROM pick_results r
JOIN games g ON g.id = r.game_id
WHERE r.model_version = ANY(%(versions)s)
  AND r.tier IN ('play', 'caution')
  AND r.start_time > now() - interval '7 days'
  AND r.spread_outcome IS NOT NULL
GROUP BY g.league, r.taken
ORDER BY g.league, r.taken
"""

# The viewer's bets that aren't graded yet.
DASH_BETS_SQL = """
SELECT r.game_id, r.bet_type, r.side, r.line, r.price, r.book, r.stake, r.league, r.start_time,
       h.school AS home, a.school AS away
FROM bet_results r
JOIN games g ON g.id = r.game_id
JOIN teams h ON h.id = g.home_id
JOIN teams a ON a.id = g.away_id
WHERE r.user_id = %(user_id)s
  AND r.removed_at IS NULL
  AND r.outcome IS NULL
ORDER BY r.start_time
"""


# One week's games for one league (FBS only for college) with their latest live snapshot (if any).
# Which week: the one asked for (season, week, season_type), or when week is NULL, "this week" =
# the week of the next game that hasn't been over for 24+ hours (12+ for the NFL: Monday night rolls over Tuesday morning).
# Live snapshots exist only since Nov 15, 2026; older games fall back to the final score in games.
SCORES_SQL = """
WITH current_week AS (
    SELECT season, week, season_type
    FROM games
    WHERE league = %(league)s
      AND (league <> 'cfb' OR 'fbs' IN (home_classification, away_classification))
      AND (
            (%(week)s::int IS NULL AND start_time > now() - (CASE WHEN league = 'cfb' THEN interval '24 hours' ELSE interval '12 hours' END))
         OR (season = %(season)s::int AND week = %(week)s::int AND season_type = %(season_type)s::text)
      )
    ORDER BY start_time
    LIMIT 1
)
SELECT g.id AS game_id,
    a.school AS away,
    h.school AS home,
    g.start_time,
    g.start_time_tbd,
    g.is_cfp,
    g.notes AS game_notes,
    v.name AS venue,
    v.city AS venue_city,
    v.state AS venue_state,
    w.season AS view_season, w.week AS view_week, w.season_type AS view_season_type,
    COALESCE(l.state, CASE WHEN g.completed THEN 'post' END) AS state,
    l.status_detail,
    COALESCE(l.away_score, g.away_points) AS away_score,
    COALESCE(l.home_score, g.home_points) AS home_score,
    l.possession_team_id = g.away_id AS away_has_ball,
    l.possession_team_id = g.home_id AS home_has_ball,
    l.away_timeouts,
    l.home_timeouts,
    l.down_distance,
    a.espn_id AS away_espn_id,
    h.espn_id AS home_espn_id,
    l.odds_details,
    l.over_under,
    l.away_rank, l.home_rank,
    l.away_record, l.home_record,
    l.away_conf_record, l.home_conf_record
FROM games g
JOIN current_week w ON w.season = g.season
                    AND w.week = g.week
                    AND w.season_type = g.season_type
JOIN teams h ON h.id = g.home_id
JOIN teams a ON a.id = g.away_id
LEFT JOIN live_scores l ON l.game_id = g.id
LEFT JOIN venues v ON v.id = g.venue_id
WHERE g.league = %(league)s
  AND (g.league <> 'cfb' OR 'fbs' IN (g.home_classification, g.away_classification))
ORDER BY g.start_time, a.school
"""

# Weeks the scores page can show: every week with at least one game (FBS only for college).
SCORE_WEEKS_SQL = """
SELECT season, week, season_type, min(start_time) AS first_kickoff
FROM games
WHERE league = %(league)s
  AND (league <> 'cfb' OR 'fbs' IN (home_classification, away_classification))
GROUP BY season, week, season_type
ORDER BY first_kickoff
"""

# "This week" on the scores page (same rule as SCORES_SQL: 24 hours for college, 12 for the NFL and NBA), so the picker knows which week is current.
SCORES_CURRENT_WEEK_SQL = """
SELECT season, week, season_type
FROM games
WHERE league = %(league)s
  AND (league <> 'cfb' OR 'fbs' IN (home_classification, away_classification))
  AND start_time > now() - CASE WHEN league = 'cfb' THEN interval '24 hours' ELSE interval '12 hours' END
ORDER BY start_time
LIMIT 1
"""

# Men's college basketball (2026-12-04): Scores is one game day at a time (Mountain date), not a week (~700 games).
# Same columns as SCORES_SQL, plus each team's conference (Top 25 / conference filters on the page).
CBB_SCORES_SQL = """
SELECT g.id AS game_id,
    a.school AS away,
    h.school AS home,
    g.start_time,
    g.start_time_tbd,
    g.neutral_site,
    COALESCE(l.state, CASE WHEN g.completed THEN 'post' END) AS state,
    l.status_detail,
    COALESCE(l.away_score, g.away_points) AS away_score,
    COALESCE(l.home_score, g.home_points) AS home_score,
    l.possession_team_id = g.away_id AS away_has_ball,
    l.possession_team_id = g.home_id AS home_has_ball,
    l.away_timeouts,
    l.home_timeouts,
    l.down_distance,
    a.espn_id AS away_espn_id,
    h.espn_id AS home_espn_id,
    a.conference AS away_conference,
    h.conference AS home_conference,
    l.odds_details,
    l.over_under,
    l.away_rank, l.home_rank,
    l.away_record, l.home_record,
    l.away_conf_record, l.home_conf_record
FROM games g
JOIN teams h ON h.id = g.home_id
JOIN teams a ON a.id = g.away_id
LEFT JOIN live_scores l ON l.game_id = g.id
WHERE g.league = 'cbb'
  AND (g.start_time AT TIME ZONE 'America/Denver')::date = %(day)s
ORDER BY g.start_time, a.school
"""

# The day picker: "today" = the first game day from 6 hours ago on (so late West Coast games stay on screen
# until 6 AM, then the page moves on); off-season, the last day with games.  Then the game days either side of
# the one shown, and the first / last game day for the date box.
CBB_TODAY_SQL = """
WITH d AS (SELECT DISTINCT (start_time AT TIME ZONE 'America/Denver')::date AS day FROM games WHERE league = 'cbb')
SELECT COALESCE((SELECT min(day) FROM d WHERE day >= ((now() AT TIME ZONE 'America/Denver') - interval '6 hours')::date),
                (SELECT max(day) FROM d)) AS today
"""
CBB_DAY_NAV_SQL = """
WITH d AS (SELECT DISTINCT (start_time AT TIME ZONE 'America/Denver')::date AS day FROM games WHERE league = 'cbb')
SELECT (SELECT max(day) FROM d WHERE day < %(day)s) AS prev,
       (SELECT min(day) FROM d WHERE day > %(day)s) AS next,
       (SELECT min(day) FROM d) AS first,
       (SELECT max(day) FROM d) AS last
"""

# Our predictions for one week's games, with the typical miss for that point in
# the season (from the backtest), any manual overrides, and the market line for comparison.
# Which week: the one asked for (season, week, season_type), or when week is NULL, "this week" =
# the week of the next game that hasn't been over for 12+ hours. 12, not 24 like the scores page,
# so a normal Saturday rolls over Sunday morning, before the Sunday 4 PM openers.
PREDICTIONS_SQL = """
WITH current_week AS (
    SELECT season, week, season_type
    FROM games
    WHERE league = 'cfb'
      AND 'fbs' IN (home_classification, away_classification)
      AND (
            (%(week)s::int IS NULL AND start_time > now() - interval '12 hours')
         OR (season = %(season)s::int AND week = %(week)s::int AND season_type = %(season_type)s::text)
      )
    ORDER BY start_time
    LIMIT 1
),
model_miss AS (
    SELECT LEAST(p.weeks_played, 6) AS bucket,
           avg(abs((g.away_points - g.home_points) - p.spread)) AS spread_miss,
           avg(abs((g.home_points + g.away_points) - p.total)) AS total_miss
    FROM predictions p
    JOIN games g ON g.id = p.game_id
    WHERE p.is_backtest AND p.model_version = %(version)s AND g.completed
    GROUP BY 1
),
market AS (
    SELECT game_id,
           avg(spread) AS spread,
           avg(over_under) AS total,
           -- The open is Bovada's only: other books' "open" can be a days-old lookahead line
           avg(spread_open) FILTER (WHERE provider = 'Bovada') AS open_spread,
           max(spread_open) FILTER (WHERE provider = 'Bovada') AS open_hi,
           min(spread_open) FILTER (WHERE provider = 'Bovada') AS open_lo,
           avg(over_under_open) FILTER (WHERE provider = 'Bovada') AS open_total
    FROM lines
    GROUP BY game_id
),
adjustments AS (
    SELECT o.game_id,
           sum(o.points) FILTER (WHERE o.team_id = g.home_id) AS home_adj,
           sum(o.points) FILTER (WHERE o.team_id = g.away_id) AS away_adj,
           string_agg(t.school || ' ' || o.points || ': ' || o.reason, '; ') AS notes
    FROM overrides o
    JOIN games g ON g.id = o.game_id
    JOIN teams t ON t.id = o.team_id
    WHERE o.active
    GROUP BY o.game_id
)
SELECT g.id AS game_id,
       a.school AS away,
       h.school AS home,
       a.espn_id AS away_espn_id,
       h.espn_id AS home_espn_id,
       a.conference AS away_conference,
       h.conference AS home_conference,
       g.start_time,
       g.start_time_tbd,
       g.notes AS game_notes,
       g.is_cfp,
       p.spread AS model_spread,
       p.total AS model_total,
       (p.away_points + COALESCE(adj.away_adj, 0))
         - (p.home_points + COALESCE(adj.home_adj, 0)) AS spread,
       p.total + COALESCE(adj.home_adj, 0) + COALESCE(adj.away_adj, 0) AS total,
       adj.notes AS adjustment_notes,
       p.weeks_played,
       p.model_version,
       g.start_time <= now() AS started,
       r.tier AS rec_tier, r.side AS rec_side,
       r.our_spread AS rec_our_spread, r.market_spread AS rec_market_spread,
       r.bet_spread AS rec_bet_spread, r.bet_price AS rec_bet_price, r.bet_book AS rec_bet_book,
       r.spread_outcome, r.spread_units,
       r.our_total AS rec_our_total, r.market_total AS rec_market_total,
       r.total_side AS rec_total_side, r.bet_total AS rec_bet_total,
       r.total_price AS rec_total_price, r.total_book AS rec_total_book,
       r.total_outcome, r.total_units,
       mm.spread_miss,
       mm.total_miss,
       COALESCE(mn.spread, l.spread, m.spread) AS market_spread,
       COALESCE(mn.total, l.over_under, m.total) AS market_total,
       m.open_spread,
       m.open_hi,
       m.open_lo,
       m.open_total,
       mn.books AS books_count,
       mn.best_home_book, mn.best_home_spread, mn.best_home_price,
       mn.best_away_book, mn.best_away_spread, mn.best_away_price,
       mn.best_over_book, mn.best_over_total, mn.best_over_price,
       mn.best_under_book, mn.best_under_total, mn.best_under_price,
       w.season AS view_season, w.week AS view_week, w.season_type AS view_season_type,
       -- live_scores only holds recent games; older finals come from the games table
       COALESCE(l.state, CASE WHEN g.completed THEN 'post' END) AS state,
       COALESCE(l.away_score, g.away_points) AS away_score,
       COALESCE(l.home_score, g.home_points) AS home_score,
       l.status_detail,
       l.away_rank, l.home_rank,
       l.away_record, l.home_record,
       l.away_conf_record, l.home_conf_record,
       ven.dome,
       wf.temperature_f, wf.wind_mph, wf.gust_mph, wf.precip_in
FROM games g
JOIN current_week w ON w.season = g.season
                   AND w.week = g.week
                   AND w.season_type = g.season_type
JOIN LATERAL (          -- this version's prediction, or else the latest pre-game one from an older version
    SELECT *
    FROM predictions pr
    WHERE pr.game_id = g.id
      AND NOT pr.is_backtest
    ORDER BY pr.model_version = %(version)s DESC, pr.created_at DESC
    LIMIT 1
) p ON true
JOIN teams h ON h.id = g.home_id
JOIN teams a ON a.id = g.away_id
LEFT JOIN model_miss mm ON mm.bucket = LEAST(p.weeks_played, 6)
LEFT JOIN market m ON m.game_id = g.id
LEFT JOIN adjustments adj ON adj.game_id = g.id
LEFT JOIN live_scores l ON l.game_id = g.id
LEFT JOIN venues ven ON ven.id = g.venue_id
LEFT JOIN market_now mn ON mn.game_id = g.id
LEFT JOIN pick_results r ON r.game_id = g.id
                        AND r.model_version = p.model_version
                        AND r.taken = 'last'
LEFT JOIN LATERAL (
    SELECT temperature_f, wind_mph, gust_mph, precip_in
    FROM weather_forecasts f
    WHERE f.game_id = g.id
    ORDER BY f.forecast_date DESC
    LIMIT 1
) wf ON true
WHERE g.league = 'cfb'
  AND 'fbs' IN (g.home_classification, g.away_classification)
ORDER BY g.start_time, a.school
"""


# How each kind of pick did in the backtest (2021+, the seasons with a Bovada opening line), using the
# CURRENT pick-rule settings (play_gap, move_min, total_gap; admin page), so the rates describe the rule in force.
# Play and Pass are graded at the Bovada OPEN, because that's when we bet: play_gap+ apart = play, else pass.
# Caution needs a line that has already moved, so it can only be graded later: play_gap+ apart at the CLOSE
# after Bovada's line moved move_min+ away from us (the same test as cfb/picks.py make_pick()).
# Totals are graded at the close. graded_at tells the page which line each rate used.
PICK_RATES_SQL = """
SELECT CASE WHEN abs(open_diff) >= %(play_gap)s THEN 'play' ELSE 'pass' END AS tier,
       'open' AS graded_at,
       count(open_win) AS games,
       avg(open_win::int) AS win_rate
FROM backtest_games
WHERE model_version = %(version)s
  AND is_backtest
  AND season >= 2021
  AND open_spread IS NOT NULL
GROUP BY 1

UNION ALL

SELECT 'caution',
       'close',
       count(spread_win),
       avg(spread_win::int)
FROM backtest_games
WHERE model_version = %(version)s
  AND is_backtest
  AND season >= 2021
  AND open_spread IS NOT NULL
  AND abs(spread_diff) >= %(play_gap)s
  AND abs(open_book_close - open_spread) >= %(move_min)s
  AND sign(open_book_close - open_spread) <> sign(model_spread - open_spread)

UNION ALL

SELECT CASE WHEN total_diff > 0 THEN 'over' ELSE 'under' END,
       'close',
       count(total_win),
       avg(total_win::int)
FROM backtest_games
WHERE model_version = %(version)s
  AND is_backtest
  AND season <> 2020
  AND abs(total_diff) >= %(total_gap)s
GROUP BY 1
"""


# Weeks the predictions page can show: every week with at least one pre-game (live) prediction.
# Backtest predictions aren't included: they're walk-forward replays, not what the page showed at the time.
PREDICTION_WEEKS_SQL = """
SELECT g.season, g.week, g.season_type, min(g.start_time) AS first_kickoff
FROM games g
WHERE g.league = %(league)s
  AND (g.league <> 'cfb' OR 'fbs' IN (g.home_classification, g.away_classification))
  AND EXISTS (SELECT 1 FROM predictions p WHERE p.game_id = g.id AND NOT p.is_backtest)
GROUP BY g.season, g.week, g.season_type
ORDER BY first_kickoff
"""


# NFL predictions for one week: our line and total (nfl model), the projected or actual starting QBs,
# and the nflverse line beside them. Picks are paper only (not bets): our NFL lines trail the close and are too
# flat (model-tests.md section 9). Started games carry the last pick saved before kickoff (pick_results 'last',
# Odds API books) and its official result, like the college page. Same week rule as PREDICTIONS_SQL.
NFL_PREDICTIONS_SQL = """
WITH current_week AS (
    SELECT season, week, season_type
    FROM games
    WHERE league = 'nfl'
      AND (
            (%(week)s::int IS NULL AND start_time > now() - interval '12 hours')
         OR (season = %(season)s::int AND week = %(week)s::int AND season_type = %(season_type)s::text)
      )
    ORDER BY start_time
    LIMIT 1
),
model_miss AS (         -- typical miss in the NFL backtest, by weeks of data (2020 left out)
    SELECT LEAST(p.weeks_played, 6) AS bucket,
           avg(abs((g.away_points - g.home_points) - p.spread)) AS spread_miss,
           avg(abs((g.home_points + g.away_points) - p.total)) AS total_miss
    FROM predictions p
    JOIN games g ON g.id = p.game_id
    WHERE p.is_backtest AND p.model_version = %(version)s AND g.completed AND g.season <> 2020
    GROUP BY 1
),
adjustments AS (        -- active overrides, same as the college page
    SELECT o.game_id,
           sum(o.points) FILTER (WHERE o.team_id = g.home_id) AS home_adj,
           sum(o.points) FILTER (WHERE o.team_id = g.away_id) AS away_adj,
           string_agg(t.school || ' ' || o.points || ': ' || o.reason, '; ') AS notes
    FROM overrides o
    JOIN games g ON g.id = o.game_id
    JOIN teams t ON t.id = o.team_id
    WHERE o.active
    GROUP BY o.game_id
),
week_open AS (              -- the NFL "open" time: Monday 6:00 AM Mountain of game week (the Early pick's save)
    SELECT (date_trunc('week', min(g.start_time) AT TIME ZONE 'America/Denver') + interval '6 hours')
             AT TIME ZONE 'America/Denver' AS open_from
    FROM games g
    JOIN current_week w ON w.season = g.season AND w.week = g.week AND w.season_type = g.season_type
    WHERE g.league = 'nfl'
)
SELECT g.id AS game_id,
       a.school AS away, h.school AS home,
       a.espn_id AS away_espn_id, h.espn_id AS home_espn_id,
       g.start_time, g.start_time_tbd,
       g.start_time <= now() AS started,
       w.season AS view_season, w.week AS view_week, w.season_type AS view_season_type,
       p.spread AS model_spread, p.total AS model_total,
       (p.away_points + COALESCE(adj.away_adj, 0))
         - (p.home_points + COALESCE(adj.home_adj, 0)) AS spread,
       p.total + COALESCE(adj.home_adj, 0) + COALESCE(adj.away_adj, 0) AS total,
       adj.notes AS adjustment_notes,
       p.weeks_played, p.model_version,
       mm.spread_miss, mm.total_miss,
       COALESCE(mn.spread, ln.spread) AS market_spread,
       COALESCE(mn.total, ln.over_under) AS market_total,
       mn.books AS books_count,
       op.spread AS open_spread, op.total AS open_total,
       mn.best_home_book, mn.best_home_spread, mn.best_home_price,     -- best number per side, for make_pick()
       mn.best_away_book, mn.best_away_spread, mn.best_away_price,
       mn.best_over_book, mn.best_over_total, mn.best_over_price,
       mn.best_under_book, mn.best_under_total, mn.best_under_price,
       sa.qb_name AS away_qb, sh.qb_name AS home_qb,
       ia.report_status AS away_qb_status, ih.report_status AS home_qb_status,
       ven.dome, wf.temperature_f, wf.wind_mph, wf.gust_mph, wf.precip_in,
       COALESCE(l.state, CASE WHEN g.completed THEN 'post' END) AS state,
       COALESCE(l.away_score, g.away_points) AS away_score,
       COALESCE(l.home_score, g.home_points) AS home_score,
       l.status_detail,
       l.away_record, l.home_record,
       r.tier AS rec_tier, r.side AS rec_side,
       r.our_spread AS rec_our_spread, r.market_spread AS rec_market_spread,
       r.bet_spread AS rec_bet_spread, r.bet_price AS rec_bet_price, r.bet_book AS rec_bet_book,
       r.spread_outcome, r.spread_units,
       r.our_total AS rec_our_total, r.market_total AS rec_market_total,
       r.total_side AS rec_total_side, r.bet_total AS rec_bet_total,
       r.total_price AS rec_total_price, r.total_book AS rec_total_book,
       r.total_outcome, r.total_units
FROM games g
JOIN current_week w ON w.season = g.season
                   AND w.week = g.week
                   AND w.season_type = g.season_type
JOIN teams h ON h.id = g.home_id
JOIN teams a ON a.id = g.away_id
LEFT JOIN LATERAL (     -- this version's pre-game prediction, or else the latest from an older version
    SELECT *
    FROM predictions pr
    WHERE pr.game_id = g.id
      AND NOT pr.is_backtest
    ORDER BY pr.model_version = %(version)s DESC, pr.created_at DESC
    LIMIT 1
) p ON true
LEFT JOIN model_miss mm ON mm.bucket = LEAST(p.weeks_played, 6)
LEFT JOIN adjustments adj ON adj.game_id = g.id
LEFT JOIN lines ln ON ln.game_id = g.id AND ln.provider = 'nflverse'
LEFT JOIN market_now mn ON mn.game_id = g.id
CROSS JOIN week_open wo
LEFT JOIN LATERAL (     -- books' median in the first snapshot from Monday 6 AM with 4+ books, before kickoff
    SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY s.spread::float) AS spread,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY s.total::float) AS total
    FROM odds_snapshots s
    WHERE s.game_id = g.id
      AND s.fetched_at >= wo.open_from
      AND s.fetched_at < g.start_time
    GROUP BY s.fetched_at
    HAVING count(s.spread) >= 4
    ORDER BY s.fetched_at
    LIMIT 1
) op ON true
LEFT JOIN nfl_starters sa ON sa.game_id = g.id AND sa.team_id = g.away_id
LEFT JOIN nfl_starters sh ON sh.game_id = g.id AND sh.team_id = g.home_id
LEFT JOIN nfl_injuries ia ON ia.season = g.season AND ia.week = g.week
                         AND ia.team_id = g.away_id AND ia.gsis_id = sa.qb_id
LEFT JOIN nfl_injuries ih ON ih.season = g.season AND ih.week = g.week
                         AND ih.team_id = g.home_id AND ih.gsis_id = sh.qb_id
LEFT JOIN venues ven ON ven.id = g.venue_id
LEFT JOIN LATERAL (     -- the latest forecast saved for this game (cfb/weather.py)
    SELECT temperature_f, wind_mph, gust_mph, precip_in
    FROM weather_forecasts f
    WHERE f.game_id = g.id
    ORDER BY f.forecast_date DESC
    LIMIT 1
) wf ON true
LEFT JOIN live_scores l ON l.game_id = g.id
LEFT JOIN pick_results r ON r.game_id = g.id
                        AND r.model_version = p.model_version
                        AND r.taken = 'last'
WHERE g.league = 'nfl'
ORDER BY g.start_time, a.school
"""

# Team history page: one team's games in one season, with the final score, the market line and our line.
# Market close = median of our odds feed before kickoff (market_now, since Nov 2026), else the average of the
# stored lines (CFBD providers for college, nflverse for the NFL), the same close the backtest grades at.
# Open = Bovada's opener for college (as on the predictions page); for the NFL, the books' median in the first
# 4+-book save from Monday 6 AM Mountain of game week (odds feed only, Nov 17, 2026 on).
# Our line = the live pre-game prediction if there is one (any version, newest first), else the backtest replay
# of the current version. Raw model numbers: overrides are not applied here.
TEAM_GAMES_SQL = """
WITH tg AS (
    SELECT g.*
    FROM games g
    WHERE g.league = %(league)s
      AND g.season = %(season)s
      AND %(team_id)s IN (g.home_id, g.away_id)
),
market AS (
    SELECT l.game_id,
           -- College basketball: the first book in cbb_model.CLOSE_ORDER that has the game (SBRO to 2021-22, then
           -- CBBD's DraftKings / ESPN Bet / TeamRankings); never cbbd-consensus (wrong sign on 1 to 2 in 100 games)
           COALESCE((array_agg(l.spread ORDER BY array_position(ARRAY['sbro', 'cbbd-draftkings', 'cbbd-espn-bet', 'cbbd-teamrankings'], l.provider))
                       FILTER (WHERE tg.league = 'cbb' AND l.provider = ANY(ARRAY['sbro', 'cbbd-draftkings', 'cbbd-espn-bet', 'cbbd-teamrankings']) AND l.spread IS NOT NULL))[1],
                    avg(l.spread) FILTER (WHERE tg.league NOT IN ('nba', 'cbb') OR l.provider = 'kaggle')) AS close_spread,
           COALESCE((array_agg(l.over_under ORDER BY array_position(ARRAY['sbro', 'cbbd-draftkings', 'cbbd-espn-bet', 'cbbd-teamrankings'], l.provider))
                       FILTER (WHERE tg.league = 'cbb' AND l.provider = ANY(ARRAY['sbro', 'cbbd-draftkings', 'cbbd-espn-bet', 'cbbd-teamrankings']) AND l.over_under IS NOT NULL))[1],
                    avg(l.over_under) FILTER (WHERE tg.league NOT IN ('nba', 'cbb') OR l.provider = 'kaggle')) AS close_total,
           avg(l.spread_open) FILTER (WHERE l.provider IN ('Bovada', 'espn-draftkings')) AS open_spread,
           avg(l.over_under_open) FILTER (WHERE l.provider IN ('Bovada', 'espn-draftkings')) AS open_total
    FROM lines l
    JOIN tg ON tg.id = l.game_id
    GROUP BY l.game_id
),
drv AS (                -- college drive stats for these games (view team_game_drives); the ANY(ARRAY(...))
    SELECT d.*          -- filter lets the view use the drives index (a plain join read every drive: +1.8 s)
    FROM team_game_drives d
    WHERE d.game_id = ANY(ARRAY(SELECT id FROM tg))
)
SELECT tg.id AS game_id, tg.season, tg.week, tg.season_type, tg.start_time, tg.start_time_tbd,
       tg.neutral_site, tg.completed,
       tg.home_id = %(team_id)s AS is_home,
       opp.school AS opponent, opp.espn_id AS opponent_espn_id,
       tg.home_points, tg.away_points,
       l.state, l.away_score AS live_away_score, l.home_score AS live_home_score, l.status_detail,
       COALESCE(mn.spread, el.home_spread, m.close_spread) AS market_spread,
       COALESCE(mn.total, el.total, m.close_total) AS market_total,
       mn.books AS books_count,
       COALESCE(m.open_spread, op.spread, el.open_home_spread) AS open_spread,
       COALESCE(m.open_total, op.total, el.open_total) AS open_total,
       p.spread AS our_spread, p.total AS our_total, p.model_version, p.is_backtest,
       r.tier, r.side, r.bet_spread, r.spread_outcome, r.spread_units,
       r.total_side, r.bet_total, r.total_outcome, r.total_units,
       dr.time_ok AS dr_time_ok, dr.possession_s AS dr_possession_s, dr.defense_s AS dr_defense_s,
       dr.three_and_outs AS dr_tao, dr.forced_three_and_outs AS dr_forced_tao,
       dr.giveaways AS dr_giveaways, dr.takeaways AS dr_takeaways,
       dr.opp_avg_start_ytg AS dr_opp_start, dr.opp_short_fields AS dr_opp_short,
       dr.points_off_giveaways AS dr_pts_off_ga, dro.points_off_giveaways AS dr_pts_off_ta
FROM tg
JOIN teams opp ON opp.id = CASE WHEN tg.home_id = %(team_id)s THEN tg.away_id ELSE tg.home_id END
LEFT JOIN drv dr ON dr.game_id = tg.id AND dr.team_id = %(team_id)s
LEFT JOIN drv dro ON dro.game_id = tg.id AND dro.team_id <> %(team_id)s   -- opponent: its points off giveaways = ours off takeaways
LEFT JOIN market m ON m.game_id = tg.id
LEFT JOIN market_now mn ON mn.game_id = tg.id
LEFT JOIN LATERAL (     -- NFL open: first 4+-book save from Monday 6 AM Mountain of game week, before kickoff
    SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY s.spread::float) AS spread,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY s.total::float) AS total
    FROM odds_snapshots s
    WHERE tg.league = 'nfl'
      AND s.game_id = tg.id
      AND s.fetched_at < tg.start_time
      AND s.fetched_at >= (
            SELECT (date_trunc('week', min(w.start_time) AT TIME ZONE 'America/Denver') + interval '6 hours')
                     AT TIME ZONE 'America/Denver'
            FROM games w
            WHERE w.league = tg.league AND w.season = tg.season
              AND w.week = tg.week AND w.season_type = tg.season_type
          )
    GROUP BY s.fetched_at
    HAVING count(s.spread) >= 4
    ORDER BY s.fetched_at
    LIMIT 1
) op ON true
LEFT JOIN LATERAL (     -- NBA / NCAAB: ESPN's last line before tip-off and its opener (espn_lines, 2026-27 on)
    SELECT e.home_spread, e.total, e.open_home_spread, e.open_total
    FROM espn_lines e
    WHERE tg.league IN ('nba', 'cbb')
      AND e.game_id = tg.id
      AND e.seen_at < tg.start_time
      AND e.home_spread IS NOT NULL
    ORDER BY e.seen_at DESC
    LIMIT 1
) el ON true
LEFT JOIN LATERAL (     -- live pre-game prediction if any, else this version's backtest replay
    SELECT pr.spread, pr.total, pr.model_version, pr.is_backtest
    FROM predictions pr
    WHERE pr.game_id = tg.id
      AND (NOT pr.is_backtest OR pr.model_version = %(version)s)
    ORDER BY pr.is_backtest, pr.model_version = %(version)s DESC, pr.created_at DESC
    LIMIT 1
) p ON true
LEFT JOIN live_scores l ON l.game_id = tg.id
LEFT JOIN pick_results r ON r.game_id = tg.id
                        AND r.model_version = p.model_version
                        AND r.taken = 'last'
ORDER BY tg.start_time
"""

# Seasons we have games for, for one team (newest first): the team page's season picker.
TEAM_SEASONS_SQL = """
SELECT DISTINCT season
FROM games
WHERE league = %(league)s
  AND %(team_id)s IN (home_id, away_id)
ORDER BY season DESC
"""

# College football team page (2026-12-05): who threw the passes in each game, from play-by-play (table plays).
# One row per game and passer, most passes first.  Sacks count as passes (the player who was sacked).
TEAM_QBS_SQL = """
SELECT game_id, passer, count(*) AS passes
FROM plays
WHERE offense_id = %(team_id)s
  AND game_id = ANY(%(game_ids)s)
  AND is_pass
  AND passer IS NOT NULL
GROUP BY game_id, passer
ORDER BY game_id, passes DESC
"""


# The same school in the other college league (football <-> basketball): ESPN uses one id per school in every sport
SIBLING_TEAM_SQL = """
SELECT school
FROM teams
WHERE league = %(league)s AND espn_id = %(espn_id)s
"""


# How each NFL tier did in the NFL backtest (2021-25), graded at the CLOSING line: there are no NFL
# opening lines yet, so this is the only grade we have. Same play_gap / total_gap settings as the college page.
NFL_PICK_RATES_SQL = """
SELECT CASE WHEN abs(model_spread - close_spread) >= %(play_gap)s THEN 'play' ELSE 'pass' END AS tier,
       count(spread_win) AS games,
       avg(spread_win::int) AS win_rate
FROM backtest_games
WHERE model_version = %(version)s
  AND is_backtest
  AND season >= 2021
GROUP BY 1

UNION ALL

SELECT CASE WHEN total_diff > 0 THEN 'over' ELSE 'under' END,
       count(total_win),
       avg(total_win::int)
FROM backtest_games
WHERE model_version = %(version)s
  AND is_backtest
  AND season >= 2021
  AND abs(total_diff) >= %(total_gap)s
GROUP BY 1
"""

# Flagged non-QB starters for these games (040, written each morning by the worker; cfb/nfl_availability.py)
NFL_AVAILABILITY_SQL = """
SELECT game_id, team_id, player, position_group, status, practice, weight, points, applies_to, loaded_at
FROM nfl_availability
WHERE game_id = ANY(%(game_ids)s)
ORDER BY game_id, team_id, abs(points) DESC, player
"""


NFL_CURRENT_WEEK_SQL = """
SELECT season, week, season_type
FROM games
WHERE league = 'nfl' AND start_time > now() - interval '12 hours'
ORDER BY start_time
LIMIT 1
"""


# NBA predictions page (nba-v1, PAPER ONLY: model-tests.md 13.6-13.7). One game day at a time (Mountain date, the
# bet-time rule's day).  ESPN's line (DraftKings, logged on change in espn_lines): "6 AM" = the line showing at the
# bet time, 06:00 MT on game day (the last row at or before it, else the first after it before tip-off); "now" = the
# latest row before tip-off.  Rest = days since each team's previous game (US Eastern dates, as the model counts):
# 1 = back-to-back.  ± = nba-v1's backtest miss by weeks into the season.
# One game day of NBA or college basketball predictions (%(league)s 'nba' / 'cbb'; 2026-12-04 made league-aware)
NBA_PREDICTIONS_SQL = """
WITH model_miss AS (
    SELECT LEAST(p.weeks_played, 4) AS bucket,
           avg(abs((g.away_points - g.home_points) - p.spread)) AS spread_miss,
           avg(abs((g.home_points + g.away_points) - p.total)) AS total_miss
    FROM predictions p
    JOIN games g ON g.id = p.game_id
    WHERE p.is_backtest AND p.model_version = %(version)s AND g.completed
    GROUP BY 1
),
day_games AS (
    SELECT g.*,
           ((g.start_time AT TIME ZONE 'America/Denver')::date + time '06:00') AT TIME ZONE 'America/Denver'
             AS bet_time
    FROM games g
    WHERE g.league = %(league)s AND (g.start_time AT TIME ZONE 'America/Denver')::date = %(day)s
)
SELECT g.id AS game_id, a.school AS away, h.school AS home, a.espn_id AS away_espn_id, h.espn_id AS home_espn_id,
       g.start_time, g.start_time_tbd, g.start_time <= now() AS started, g.bet_time, g.bet_time <= now() AS past_bet_time,
       p.spread, p.total, p.weeks_played, mm.spread_miss, mm.total_miss,
       bet.home_spread AS bet_spread, bet.total AS bet_total, bet.seen_at AS bet_seen_at,
       nw.home_spread AS now_spread, nw.total AS now_total,
       pp.spread AS paper_spread, pp.total AS paper_total,
       (g.start_time AT TIME ZONE 'America/New_York')::date - ra.day AS away_rest,
       (g.start_time AT TIME ZONE 'America/New_York')::date - rh.day AS home_rest,
       COALESCE(l.state, CASE WHEN g.completed THEN 'post' END) AS state,
       COALESCE(l.away_score, g.away_points) AS away_score,
       COALESCE(l.home_score, g.home_points) AS home_score,
       l.status_detail, l.away_record, l.home_record, g.completed,
       l.away_rank, l.home_rank, l.away_conf_record, l.home_conf_record,
       a.conference AS away_conference, h.conference AS home_conference
FROM day_games g
JOIN teams h ON h.id = g.home_id
JOIN teams a ON a.id = g.away_id
LEFT JOIN LATERAL (     -- the live pre-game prediction (kept as it was at tip-off)
    SELECT * FROM predictions pr
    WHERE pr.game_id = g.id AND NOT pr.is_backtest AND pr.model_version = %(version)s
) p ON true
LEFT JOIN model_miss mm ON mm.bucket = LEAST(p.weeks_played, 4)
LEFT JOIN LATERAL (     -- the paper record: our number made before the bet time
    SELECT pa.spread, pa.total FROM paper_predictions pa
    WHERE pa.game_id = g.id AND pa.model_version = %(version)s AND pa.created_at < g.bet_time
    ORDER BY pa.created_at DESC LIMIT 1
) pp ON true
LEFT JOIN LATERAL (     -- the line at the bet time (logged on change: the last row at or before it, else the next)
    SELECT e.home_spread, e.total, e.seen_at FROM espn_lines e
    WHERE e.game_id = g.id AND e.home_spread IS NOT NULL AND e.seen_at < g.start_time
    ORDER BY (e.seen_at > g.bet_time), CASE WHEN e.seen_at <= g.bet_time THEN -extract(epoch FROM e.seen_at)
                                            ELSE extract(epoch FROM e.seen_at) END
    LIMIT 1
) bet ON true
LEFT JOIN LATERAL (     -- the latest line before tip-off
    SELECT e.home_spread, e.total FROM espn_lines e
    WHERE e.game_id = g.id AND e.home_spread IS NOT NULL AND e.seen_at < g.start_time
    ORDER BY e.seen_at DESC LIMIT 1
) nw ON true
LEFT JOIN LATERAL (     -- each team's previous game day this season (Eastern), for rest
    SELECT max((q.start_time AT TIME ZONE 'America/New_York')::date) AS day FROM games q
    WHERE q.league = %(league)s AND q.season = g.season AND q.start_time < g.start_time AND g.away_id IN (q.home_id, q.away_id)
) ra ON true
LEFT JOIN LATERAL (
    SELECT max((q.start_time AT TIME ZONE 'America/New_York')::date) AS day FROM games q
    WHERE q.league = %(league)s AND q.season = g.season AND q.start_time < g.start_time AND g.home_id IN (q.home_id, q.away_id)
) rh ON true
LEFT JOIN live_scores l ON l.game_id = g.id
ORDER BY g.start_time, a.school
"""

# NBA / college basketball game days with a live (non-backtest) prediction, for the day picker, and the default
# day: the Mountain date of the first game that tipped off within the last 12 hours or later.
NBA_PREDICTION_DAYS_SQL = """
SELECT DISTINCT (g.start_time AT TIME ZONE 'America/Denver')::date AS day
FROM games g
WHERE g.league = %(league)s
  AND EXISTS (SELECT 1 FROM predictions p WHERE p.game_id = g.id AND NOT p.is_backtest AND p.model_version = %(version)s)
ORDER BY 1
"""
NBA_CURRENT_DAY_SQL = """
SELECT (start_time AT TIME ZONE 'America/Denver')::date AS day
FROM games
WHERE league = %(league)s AND start_time > now() - interval '12 hours'
ORDER BY start_time
LIMIT 1
"""


# Weeks with saved picks for one model version, newest first, for the Results page's week picker.
# Reads pick_log, not the pick_results view: same weeks, much faster.
RESULTS_WEEKS_SQL = """
SELECT g.season, g.week, g.season_type, min(g.start_time) AS first_kickoff
FROM pick_log p
JOIN games g ON g.id = p.game_id
WHERE p.model_version = %(version)s
GROUP BY g.season, g.week, g.season_type
ORDER BY g.season DESC, g.season_type, g.week DESC
"""

# Every game in one league's week; the Results page limits its queries to these ids
# (%(game_ids)s in the Results queries: NULL = every week).
WEEK_GAME_IDS_SQL = """
SELECT id
FROM games
WHERE league = %(league)s
  AND season = %(season)s
  AND week = %(week)s
  AND season_type = %(season_type)s
"""


# College "All weeks": the record counts regular-season games only (conference title games and Army-Navy are regular);
# bowls and the CFP get their own row (user, 2026-11-29).  The game ids with picks, by season type.
# Bowls = postseason games that aren't CFP games (games.is_cfp, 039); everything else is the main record
BOWL_GAME_IDS_SQL = """
SELECT DISTINCT p.game_id
FROM pick_log p
JOIN games g ON g.id = p.game_id
WHERE g.league = %(league)s
  AND (g.season_type = 'postseason' AND NOT g.is_cfp) = %(bowls)s
"""


# Power 4 = SEC, Big Ten, Big 12, ACC, plus Notre Dame.
# Uses each team's conference in 'teams' today, so a team that changes
# conference counts under its current one.
P4_CONFERENCES = ["SEC", "Big Ten", "Big 12", "ACC"]
P4_INDEPENDENTS = ["Notre Dame"]


def is_p4(conference, school):
    """True for a Power 4 team: one of the four conferences, or Notre Dame."""
    return conference in P4_CONFERENCES or school in P4_INDEPENDENTS


# How many Power 4 teams play in each college game with a saved pick: 2, 1, or 0.
MATCHUP_GAME_IDS_SQL = """
SELECT DISTINCT p.game_id,
       (COALESCE(h.conference = ANY(%(p4)s), false) OR h.school = ANY(%(p4_independents)s))::int
     + (COALESCE(a.conference = ANY(%(p4)s), false) OR a.school = ANY(%(p4_independents)s))::int AS p4_teams
FROM pick_log p
JOIN games g ON g.id = p.game_id
JOIN teams h ON h.id = g.home_id
JOIN teams a ON a.id = g.away_id
WHERE g.league = 'cfb'
"""


RESULTS_SUMMARY_SQL = """
SELECT taken,
       tier,
       count(*) FILTER (WHERE spread_outcome IS NOT NULL) AS graded,
       count(*) FILTER (WHERE spread_outcome = 'win') AS wins,
       count(*) FILTER (WHERE spread_outcome = 'loss') AS losses,
       count(*) FILTER (WHERE spread_outcome = 'push') AS pushes,
       COALESCE(sum(spread_units), 0) AS units,
       count(*) FILTER (WHERE spread_outcome IS NULL AND side IS NOT NULL AND start_time <= now()) AS awaiting,
       count(*) FILTER (WHERE spread_outcome IS NULL AND side IS NOT NULL AND start_time > now()) AS upcoming
FROM pick_results
WHERE model_version = %(version)s
  AND (%(game_ids)s::int[] IS NULL OR game_id = ANY(%(game_ids)s::int[]))
GROUP BY taken, tier

UNION ALL

SELECT taken,
       'total',
       count(*) FILTER (WHERE total_outcome IS NOT NULL),
       count(*) FILTER (WHERE total_outcome = 'win'),
       count(*) FILTER (WHERE total_outcome = 'loss'),
       count(*) FILTER (WHERE total_outcome = 'push'),
       COALESCE(sum(total_units), 0),
       count(*) FILTER (WHERE total_outcome IS NULL AND start_time <= now()),
       count(*) FILTER (WHERE total_outcome IS NULL AND start_time > now())
FROM pick_results
WHERE model_version = %(version)s
  AND (%(game_ids)s::int[] IS NULL OR game_id = ANY(%(game_ids)s::int[]))
  AND total_side IS NOT NULL
GROUP BY taken

UNION ALL

SELECT taken,
       CASE WHEN abs(our_total - market_total) >= 1 THEN 'total_lean' ELSE 'total_pass' END,
       count(*) FILTER (WHERE actual_total IS NOT NULL),
       count(*) FILTER (WHERE (actual_total - market_total) * (our_total - market_total) > 0),
       count(*) FILTER (WHERE (actual_total - market_total) * (our_total - market_total) < 0),
       count(*) FILTER (WHERE actual_total = market_total),
       COALESCE(sum(CASE WHEN (actual_total - market_total) * (our_total - market_total) > 0 THEN 100.0 / 110
                         WHEN (actual_total - market_total) * (our_total - market_total) < 0 THEN -1
                         ELSE 0 END), 0),
       count(*) FILTER (WHERE actual_total IS NULL AND start_time <= now()),
       count(*) FILTER (WHERE actual_total IS NULL AND start_time > now())
FROM pick_results
WHERE model_version = %(version)s
  AND (%(game_ids)s::int[] IS NULL OR game_id = ANY(%(game_ids)s::int[]))
  AND total_side IS NULL
  AND market_total IS NOT NULL
  AND our_total <> market_total
GROUP BY 1, 2
"""


# The same picks graded at the BETTABLE number and price (view 029, the Nov 17 rule that rule 5C and H-TOT use),
# with the best-anywhere units beside them for comparison.  no_line = picks whose snapshot had no bettable book.
BETTABLE_SUMMARY_SQL = """
SELECT taken,
       tier,
       count(*) FILTER (WHERE b_spread_outcome IS NOT NULL) AS graded,
       count(*) FILTER (WHERE b_spread_outcome = 'win') AS wins,
       count(*) FILTER (WHERE b_spread_outcome = 'loss') AS losses,
       count(*) FILTER (WHERE b_spread_outcome = 'push') AS pushes,
       COALESCE(sum(b_spread_units), 0) AS units,
       COALESCE(sum(spread_units) FILTER (WHERE b_spread_outcome IS NOT NULL), 0) AS units_anywhere,
       count(*) FILTER (WHERE side IS NOT NULL AND b_spread IS NULL) AS no_line
FROM pick_results_bettable
WHERE model_version = %(version)s
  AND (%(game_ids)s::int[] IS NULL OR game_id = ANY(%(game_ids)s::int[]))
GROUP BY taken, tier

UNION ALL

SELECT taken,
       'total',
       count(*) FILTER (WHERE b_total_outcome IS NOT NULL),
       count(*) FILTER (WHERE b_total_outcome = 'win'),
       count(*) FILTER (WHERE b_total_outcome = 'loss'),
       count(*) FILTER (WHERE b_total_outcome = 'push'),
       COALESCE(sum(b_total_units), 0),
       COALESCE(sum(total_units) FILTER (WHERE b_total_outcome IS NOT NULL), 0),
       count(*) FILTER (WHERE total_side IS NOT NULL AND b_total IS NULL)
FROM pick_results_bettable
WHERE model_version = %(version)s
  AND (%(game_ids)s::int[] IS NULL OR game_id = ANY(%(game_ids)s::int[]))
  AND total_side IS NOT NULL
GROUP BY taken
"""

# NBA Results:  nba-v1 paper leans (view nba_pick_results), in the same row shape as RESULTS_SUMMARY_SQL so the
# page can reuse football's tables.  taken:  'first' = the 6 AM line, 'last' = the last line before tip-off.
# tier:  'all' spread leans, 'gap3' / 'under3' split at a 3-point gap (display only, not a pick rule), 'total' = O/U.
NBA_RESULTS_SUMMARY_SQL = """
SELECT r.taken,
       t.tier,
       count(*) FILTER (WHERE t.outcome IS NOT NULL) AS graded,
       count(*) FILTER (WHERE t.outcome = 'win') AS wins,
       count(*) FILTER (WHERE t.outcome = 'loss') AS losses,
       count(*) FILTER (WHERE t.outcome = 'push') AS pushes,
       COALESCE(sum(t.units), 0) AS units,
       count(*) FILTER (WHERE t.outcome IS NULL AND r.start_time <= now()) AS awaiting,
       count(*) FILTER (WHERE t.outcome IS NULL AND r.start_time > now()) AS upcoming
FROM nba_pick_results r
CROSS JOIN LATERAL (VALUES
    ('all', r.side, r.spread_outcome, r.spread_units),
    (CASE WHEN r.gap >= 3 THEN 'gap3' ELSE 'under3' END, r.side, r.spread_outcome, r.spread_units),
    ('total', r.total_side, r.total_outcome, r.total_units)
) AS t(tier, side, outcome, units)
WHERE t.side IS NOT NULL
  AND (%(game_ids)s::int[] IS NULL OR r.game_id = ANY(%(game_ids)s::int[]))
GROUP BY r.taken, t.tier
ORDER BY r.taken, t.tier
"""


# NBA weeks with paper leans, newest first, for the Results week picker (same columns as RESULTS_WEEKS_SQL;
# NBA weeks are Monday-Sunday, and the NBA has only 'regular' weeks so far).
NBA_RESULTS_WEEKS_SQL = """
SELECT season, week, 'regular' AS season_type, min(start_time) AS first_kickoff
FROM nba_pick_results
GROUP BY season, week
ORDER BY season DESC, week DESC
"""

# NBA games list on Results: one row per started game with its 6 AM lean ('first', f) and the close ('last', l)
# side by side. All weeks = the last 21 days, like football; one week = that week's games.
NBA_RECENT_PICKS_SQL = """
SELECT f.game_id, f.start_time, a.school AS away, h.school AS home, a.espn_id AS away_espn_id, h.espn_id AS home_espn_id,
       f.home_points, f.away_points, f.completed,
       f.our_spread, f.our_total,
       f.side, f.gap, f.line, f.price, f.spread_outcome, f.spread_units,
       l.line AS close_line, l.spread_outcome AS close_outcome, l.spread_units AS close_units,
       f.total_side, f.total_gap, f.total_line, f.total_price, f.total_outcome, f.total_units,
       l.total_line AS close_total
FROM nba_pick_results f
JOIN nba_pick_results l ON l.game_id = f.game_id AND l.taken = 'last'
JOIN games g ON g.id = f.game_id
JOIN teams h ON h.id = g.home_id
JOIN teams a ON a.id = g.away_id
WHERE f.taken = 'first'
  AND f.start_time <= now()
  AND (%(game_ids)s::int[] IS NOT NULL OR f.start_time > now() - interval '21 days')
  AND (%(game_ids)s::int[] IS NULL OR f.game_id = ANY(%(game_ids)s::int[]))
ORDER BY f.start_time DESC, a.school
"""


# Our first saved line graded against Bovada's opening line (from CFBD) at an assumed -110.
# No line movement exists yet at the open, so 3+ apart = 'play', otherwise 'pass' (no 'caution').
OPEN_RESULTS_SQL = """
WITH opening AS (
    SELECT game_id,
        avg(spread_open) FILTER (WHERE provider = 'Bovada') AS open_spread,
        avg(over_under_open) FILTER (WHERE provider = 'Bovada') AS open_total
    FROM lines
    GROUP BY game_id
),
picks AS (
    SELECT p.start_time, p.our_spread, p.our_total,
        o.open_spread, o.open_total,
        g.completed,
        g.away_points - g.home_points AS result,
        g.away_points + g.home_points AS actual_total
    FROM pick_results p
    JOIN opening o ON o.game_id = p.game_id
    JOIN games g ON g.id = p.game_id
    WHERE p.model_version = %(version)s
      AND p.taken = 'first'
      AND (%(game_ids)s::int[] IS NULL OR p.game_id = ANY(%(game_ids)s::int[]))
      AND o.open_spread IS NOT NULL
),
graded AS (
    SELECT start_time,
        CASE WHEN abs(our_spread - open_spread) >= 3 THEN 'play' ELSE 'pass' END AS tier,
        CASE
            WHEN NOT completed OR our_spread = open_spread THEN NULL
            WHEN result = open_spread THEN 'push'
            WHEN our_spread < open_spread AND result < open_spread THEN 'win'
            WHEN our_spread > open_spread AND result > open_spread THEN 'win'
            ELSE 'loss'
        END AS spread_outcome,
        abs(our_total - open_total) >= 3 AS total_pick,
        CASE
            WHEN NOT completed THEN NULL
            WHEN actual_total = open_total THEN 'push'
            WHEN our_total > open_total AND actual_total > open_total THEN 'win'
            WHEN our_total < open_total AND actual_total < open_total THEN 'win'
            ELSE 'loss'
        END AS total_outcome
    FROM picks
)
SELECT 'open' AS taken,
    tier,
    count(spread_outcome) AS graded,
    count(*) FILTER (WHERE spread_outcome = 'win') AS wins,
    count(*) FILTER (WHERE spread_outcome = 'loss') AS losses,
    count(*) FILTER (WHERE spread_outcome = 'push') AS pushes,
    sum(CASE spread_outcome WHEN 'win' THEN 100.0 / 110 WHEN 'loss' THEN -1 ELSE 0 END) AS units
FROM graded
GROUP BY tier

UNION ALL

SELECT 'open',
    'total',
    count(total_outcome),
    count(*) FILTER (WHERE total_outcome = 'win'),
    count(*) FILTER (WHERE total_outcome = 'loss'),
    count(*) FILTER (WHERE total_outcome = 'push'),
    sum(CASE total_outcome WHEN 'win' THEN 100.0 / 110 WHEN 'loss' THEN -1 ELSE 0 END)
FROM graded
WHERE total_pick
"""


# The last pick before kickoff for every Play, Caution or total from the last 3 weeks (graded or not)
RECENT_PICKS_SQL = """
SELECT r.game_id, r.start_time, r.tier, r.side, r.our_spread, r.our_total,
       r.market_spread, r.bet_spread, r.bet_price, r.bet_book, r.spread_outcome, r.spread_units,
       r.total_side, r.market_total, r.bet_total, r.total_price, r.total_book, r.total_outcome, r.total_units,
       a.school AS away, h.school AS home,
       a.espn_id AS away_espn_id, h.espn_id AS home_espn_id,
       g.away_points, g.home_points, g.completed
FROM pick_results r
JOIN games g ON g.id = r.game_id
JOIN teams a ON a.id = g.away_id
JOIN teams h ON h.id = g.home_id
WHERE r.model_version = %(version)s
  AND r.taken = 'last'
  AND (r.side IS NOT NULL OR r.total_side IS NOT NULL)   -- Pass picks too (graded on our lean)
  AND CASE WHEN %(game_ids)s::int[] IS NULL THEN r.start_time > now() - interval '21 days'
           ELSE r.game_id = ANY(%(game_ids)s::int[]) END
ORDER BY r.start_time DESC, a.school
"""


# The same picks graded at the median line of all books at -110, to show what line shopping adds.
# pick_log doesn't save a median price, so -110 (the usual price) stands in for it.
SHOPPING_SQL = """
WITH graded AS (
    SELECT tier AS kind,
        spread_units AS best_units,
        abs(bet_spread - market_spread) AS points_gained,
        CASE
            WHEN result = market_spread THEN 0
            WHEN side = 'home' AND result < market_spread THEN 100.0 / 110
            WHEN side = 'away' AND result > market_spread THEN 100.0 / 110
            ELSE -1
        END AS median_units
    FROM pick_results
    WHERE model_version = %(version)s
      AND (%(game_ids)s::int[] IS NULL OR game_id = ANY(%(game_ids)s::int[]))
      AND taken = 'last'
      AND tier IN ('play', 'caution')
      AND spread_outcome IS NOT NULL
      AND market_spread IS NOT NULL

    UNION ALL

    SELECT 'total',
        total_units,
        abs(bet_total - market_total),
        CASE
            WHEN actual_total = market_total THEN 0
            WHEN total_side = 'over' AND actual_total > market_total THEN 100.0 / 110
            WHEN total_side = 'under' AND actual_total < market_total THEN 100.0 / 110
            ELSE -1
        END
    FROM pick_results
    WHERE model_version = %(version)s
      AND (%(game_ids)s::int[] IS NULL OR game_id = ANY(%(game_ids)s::int[]))
      AND taken = 'last'
      AND total_outcome IS NOT NULL
      AND market_total IS NOT NULL
)
SELECT kind,
    count(*) AS graded,
    sum(best_units) AS best_units,
    sum(median_units) AS median_units,
    avg(points_gained) AS avg_points,
    count(*) FILTER (WHERE points_gained > 0) AS better_number
FROM graded
GROUP BY kind
"""


# One user's bets, newest game first, with team names for the page
BETS_SQL = """
SELECT r.id, r.game_id, r.bet_type, r.side, r.line, r.price, r.book, r.stake, r.note,
       r.created_at, r.logged_after_kickoff, r.outcome, r.profit,
       r.league, r.start_time, r.home_points, r.away_points,
       h.school AS home, a.school AS away,
       h.espn_id AS home_espn_id, a.espn_id AS away_espn_id
FROM bet_results r
JOIN games g ON g.id = r.game_id
JOIN teams h ON h.id = g.home_id
JOIN teams a ON a.id = g.away_id
WHERE r.user_id = %(user_id)s
  AND (%(game_ids)s::int[] IS NULL OR r.game_id = ANY(%(game_ids)s::int[]))
ORDER BY r.start_time DESC, r.id DESC
"""


# Weeks with at least one bet or parlay leg by this user, for the My bets week picker
BET_WEEKS_SQL = """
SELECT g.league, g.season, g.week, g.season_type, min(g.start_time) AS first_kickoff
FROM games g
WHERE g.id IN (
    SELECT game_id FROM bet_results WHERE user_id = %(user_id)s
    UNION
    SELECT l.game_id
    FROM parlay_legs l
    JOIN parlays p ON p.id = l.parlay_id
    WHERE p.user_id = %(user_id)s
      AND p.removed_at IS NULL
)
GROUP BY g.league, g.season, g.week, g.season_type
ORDER BY min(g.start_time) DESC
"""


# One user's parlays, graded (parlay_results view, 048); with a week chosen, parlays with any leg in that week
PARLAYS_SQL = """
SELECT id, price, book, stake, note, created_at, logged_after_kickoff,
       leg_count, legs_won, legs_lost, legs_pushed, legs_pending, same_game,
       first_kickoff, last_kickoff, outcome, profit, profit_estimated
FROM parlay_results
WHERE user_id = %(user_id)s
  AND (%(game_ids)s::int[] IS NULL
       OR EXISTS (SELECT 1
                  FROM parlay_legs l
                  WHERE l.parlay_id = parlay_results.id
                    AND l.game_id = ANY(%(game_ids)s::int[])))
ORDER BY first_kickoff DESC, id DESC
"""


# The legs of those parlays, with team names, in kickoff order
PARLAY_LEGS_SQL = """
SELECT r.parlay_id, r.bet_type, r.side, r.line, r.price, r.outcome,
       r.league, r.start_time, r.home_points, r.away_points,
       h.school AS home, a.school AS away
FROM parlay_leg_results r
JOIN games g ON g.id = r.game_id
JOIN teams h ON h.id = g.home_id
JOIN teams a ON a.id = g.away_id
WHERE r.parlay_id = ANY(%(parlay_ids)s)
ORDER BY r.parlay_id, r.start_time, r.id
"""


# The viewer's own bets on the games shown on the scores page
SCORE_BETS_SQL = """
SELECT r.game_id, r.bet_type, r.side, r.line, r.price, r.book, r.stake,
       r.outcome, r.profit, r.league,
       h.school AS home, a.school AS away
FROM bet_results r
JOIN games g ON g.id = r.game_id
JOIN teams h ON h.id = g.home_id
JOIN teams a ON a.id = g.away_id
WHERE r.user_id = %(user_id)s
  AND r.game_id = ANY(%(game_ids)s::int[])
ORDER BY r.created_at
"""

# The viewer's parlay legs on the games shown (scores page, game page), numbered in kickoff order within each
# parlay ("leg 2 of 3"), with the whole parlay's standing
SCORE_PARLAY_LEGS_SQL = """
SELECT l.game_id, l.parlay_id, l.leg_number, l.bet_type, l.side, l.line, l.price, l.outcome, l.league,
       p.leg_count, p.legs_won, p.price AS parlay_price, p.stake, p.book,
       p.outcome AS parlay_outcome, p.profit,
       h.school AS home, a.school AS away
FROM (
    SELECT r.*,
           row_number() OVER (PARTITION BY r.parlay_id ORDER BY r.start_time, r.id) AS leg_number
    FROM parlay_leg_results r
) l
JOIN parlay_results p ON p.id = l.parlay_id
JOIN games g ON g.id = l.game_id
JOIN teams h ON h.id = g.home_id
JOIN teams a ON a.id = g.away_id
WHERE p.user_id = %(user_id)s
  AND l.game_id = ANY(%(game_ids)s::int[])
ORDER BY p.id, l.leg_number
"""


# One user's record by bet type, plus an "all bets" row (bet_type NULL) from ROLLUP
BET_SUMMARY_SQL = """
SELECT bet_type,
       count(*) FILTER (WHERE outcome = 'win')  AS wins,
       count(*) FILTER (WHERE outcome = 'loss') AS losses,
       count(*) FILTER (WHERE outcome = 'push') AS pushes,
       count(*) FILTER (WHERE outcome IS NULL)  AS pending,
       coalesce(sum(stake) FILTER (WHERE outcome IS NOT NULL), 0) AS risked,
       coalesce(sum(profit), 0) AS profit
FROM bet_results
WHERE user_id = %(user_id)s
  AND (%(game_ids)s::int[] IS NULL OR game_id = ANY(%(game_ids)s::int[]))
GROUP BY ROLLUP (bet_type)
ORDER BY bet_type NULLS LAST
"""


# Bets on the Results page, for one league: the viewer's own and those of users who share their record
RESULTS_BETTORS_SQL = """
SELECT u.username, u.avatar,
       u.id = %(me)s AS is_me,
       count(*) FILTER (WHERE r.outcome = 'win')  AS wins,
       count(*) FILTER (WHERE r.outcome = 'loss') AS losses,
       count(*) FILTER (WHERE r.outcome = 'push') AS pushes,
       count(*) FILTER (WHERE r.outcome IS NULL)  AS pending,
       coalesce(sum(r.stake) FILTER (WHERE r.outcome IS NOT NULL), 0) AS risked,
       coalesce(sum(r.profit), 0) AS profit
FROM bet_results r
JOIN users u ON u.id = r.user_id
WHERE r.league = %(league)s
  AND (u.id = %(me)s OR (u.share_bets AND u.active))
  AND (%(game_ids)s::int[] IS NULL OR r.game_id = ANY(%(game_ids)s::int[]))
GROUP BY u.id, u.username
ORDER BY u.id <> %(me)s, lower(u.username)
"""

# The same users' bets on games from the last 3 weeks (and upcoming ones), newest game first
RESULTS_BETS_SQL = """
SELECT u.username, u.avatar, r.bet_type, r.side, r.line, r.price, r.book, r.stake,
       r.outcome, r.profit, r.logged_after_kickoff, r.league, r.start_time,
       r.home_points, r.away_points, h.school AS home, a.school AS away
FROM bet_results r
JOIN users u ON u.id = r.user_id
JOIN games g ON g.id = r.game_id
JOIN teams h ON h.id = g.home_id
JOIN teams a ON a.id = g.away_id
WHERE r.league = %(league)s
  AND (u.id = %(me)s OR (u.share_bets AND u.active))
  AND CASE WHEN %(game_ids)s::int[] IS NULL THEN r.start_time > now() - interval '21 days'
           ELSE r.game_id = ANY(%(game_ids)s::int[]) END
ORDER BY r.start_time DESC, lower(u.username)
"""

# Parlay record per user on the Results page: the viewer's own and those of users who share their record.
# A parlay counts on every league tab that has one of its legs; with a week chosen, if any leg is in that week.
RESULTS_PARLAY_BETTORS_SQL = """
SELECT u.username, u.avatar,
       u.id = %(me)s AS is_me,
       count(*) FILTER (WHERE r.outcome = 'win')  AS wins,
       count(*) FILTER (WHERE r.outcome = 'loss') AS losses,
       count(*) FILTER (WHERE r.outcome = 'push') AS pushes,
       count(*) FILTER (WHERE r.outcome IS NULL)  AS pending,
       coalesce(sum(r.stake) FILTER (WHERE r.outcome IS NOT NULL), 0) AS risked,
       coalesce(sum(r.profit), 0) AS profit
FROM parlay_results r
JOIN users u ON u.id = r.user_id
WHERE %(league)s = ANY(r.leagues)
  AND (u.id = %(me)s OR (u.share_bets AND u.active))
  AND (%(game_ids)s::int[] IS NULL
       OR EXISTS (SELECT 1
                  FROM parlay_legs l
                  WHERE l.parlay_id = r.id
                    AND l.game_id = ANY(%(game_ids)s::int[])))
GROUP BY u.id, u.username
ORDER BY u.id <> %(me)s, lower(u.username)
"""


# The same users' parlays: last 3 weeks (by last leg) or, with a week chosen, any leg in that week; newest first
RESULTS_PARLAYS_SQL = """
SELECT r.id, u.username, u.avatar, r.price, r.book, r.stake, r.leg_count, r.legs_won, r.same_game, r.leagues,
       r.first_kickoff, r.logged_after_kickoff, r.outcome, r.profit, r.profit_estimated
FROM parlay_results r
JOIN users u ON u.id = r.user_id
WHERE %(league)s = ANY(r.leagues)
  AND (u.id = %(me)s OR (u.share_bets AND u.active))
  AND CASE WHEN %(game_ids)s::int[] IS NULL THEN r.last_kickoff > now() - interval '21 days'
           ELSE EXISTS (SELECT 1
                        FROM parlay_legs l
                        WHERE l.parlay_id = r.id
                          AND l.game_id = ANY(%(game_ids)s::int[])) END
ORDER BY r.first_kickoff DESC, lower(u.username)
"""


# Every pick-rule change (settings_log), newest first, for the Results page.  %(keys)s = settings.RULE_KEYS.
RULE_CHANGES_SQL = """
SELECT l.changed_at, l.key, l.old_value, l.new_value, l.reason, u.username
FROM settings_log l
LEFT JOIN users u ON u.id = l.changed_by
WHERE l.key = ANY(%(keys)s)
ORDER BY l.changed_at DESC, l.id DESC
"""

# Coach changes the detector found, waiting for an admin, newest first
PENDING_COACH_SQL = """
SELECT c.id, t.school, c.season, c.changed_at, c.outgoing, c.incoming, c.detected_at
FROM coach_changes c
JOIN teams t ON t.id = c.team_id
WHERE c.status = 'pending'
ORDER BY c.detected_at DESC
"""


# Overrides page, college: this season's head-coach changes, every status (entered, detected, rejected).
COACH_CHANGES_SQL = """
SELECT c.id, t.school, c.season, c.changed_at, c.outgoing, c.incoming, c.source, c.status, c.note
FROM coach_changes c
JOIN teams t ON t.id = c.team_id
WHERE c.season = %(season)s
ORDER BY c.changed_at
"""


# Coach-change form: each FBS team's regular-season games that have kicked off (the "last game
# under the outgoing coach" list).  day_label is Mountain time, like the other admin dates.
COACH_GAMES_SQL = """
SELECT t.id AS team_id, t.school, g.id AS game_id,
    o.school AS opponent,
    g.home_id = t.id AS is_home,
    to_char(g.start_time AT TIME ZONE 'America/Denver', 'Dy Mon FMDD') AS day_label
FROM games g
JOIN teams t ON t.id IN (g.home_id, g.away_id)
JOIN teams o ON o.id = CASE WHEN g.home_id = t.id THEN g.away_id ELSE g.home_id END
WHERE g.league = 'cfb'
  AND g.season = %(season)s
  AND g.season_type = 'regular'
  AND g.start_time < now()
  AND t.classification = 'fbs'
ORDER BY t.school, g.start_time
"""


# Signup requests waiting for an admin (admin page).
PENDING_SIGNUPS_SQL = """
SELECT r.id, r.username, r.first_name, r.last_name, r.email, r.created_at, i.note
FROM signup_requests r
JOIN signup_invites i ON i.id = r.invite_id
WHERE r.status = 'pending'
ORDER BY r.created_at
"""

# The last 10 invite links and what became of them (admin page).
RECENT_INVITES_SQL = """
SELECT i.id, i.note, i.created_at, i.expires_at, i.used_at, i.expires_at < now() AS expired,
       u.username AS created_by, r.username AS requested, r.status
FROM signup_invites i
JOIN users u ON u.id = i.created_by
LEFT JOIN signup_requests r ON r.invite_id = i.id
ORDER BY i.created_at DESC
LIMIT 10
"""


# Coordinator changes the coordinator detector found, waiting for an admin, newest first
PENDING_COORD_SQL = """
SELECT c.id, t.school, c.season, c.unit, c.old_names, c.new_names, c.source_title, c.detected_at
FROM coordinator_changes c
JOIN teams t ON t.id = c.team_id
WHERE c.status = 'pending'
ORDER BY c.detected_at DESC, t.school, c.unit
"""

# Latest run of each scheduled worker job
JOB_RUNS_SQL = """
SELECT DISTINCT ON (job) job, started_at, finished_at, ok, message
FROM job_runs
ORDER BY job, started_at DESC
"""

# When each kind of data last arrived
FRESHNESS_SQL = """
SELECT (SELECT max(updated_at)  FROM live_scores)                         AS live_scores,
       (SELECT max(fetched_at)  FROM odds_snapshots)                      AS odds_snapshot,
       (SELECT max(recorded_at) FROM pick_log)                            AS picks,
       (SELECT max(created_at)  FROM predictions WHERE NOT is_backtest)   AS predictions,
       (SELECT max(fetched_at)  FROM api_responses WHERE source = 'cfbd') AS cfbd_fetch,
       (SELECT max(fetched_at)  FROM weather_forecasts)                   AS weather
"""


# Backtest results, grouped by {group_by} (filled in from GROUPINGS below, never from user input)
BACKTEST_SQL = """
SELECT {group_by} AS label,
       count(*) AS games,
       avg(abs(result - model_spread))       AS model_spread_miss,
       avg(abs(result - close_spread))       AS market_spread_miss,
       avg(abs(actual_total - model_total))  AS model_total_miss,
       avg(abs(actual_total - close_total))  AS market_total_miss,
       count(*) FILTER (WHERE abs(spread_diff) >= 3 AND spread_win)     AS ats3_w,
       count(*) FILTER (WHERE abs(spread_diff) >= 3 AND NOT spread_win) AS ats3_l,
       count(*) FILTER (WHERE abs(spread_diff) >= 5 AND spread_win)     AS ats5_w,
       count(*) FILTER (WHERE abs(spread_diff) >= 5 AND NOT spread_win) AS ats5_l,
       count(*) FILTER (WHERE abs(total_diff) >= 3 AND total_win)       AS ou3_w,
       count(*) FILTER (WHERE abs(total_diff) >= 3 AND NOT total_win)   AS ou3_l,
       count(*) FILTER (WHERE abs(open_diff) >= 3 AND clv_win)          AS clv_w,
       count(*) FILTER (WHERE abs(open_diff) >= 3 AND NOT clv_win)      AS clv_l,
       count(*) FILTER (WHERE abs(open_diff) >= 3 AND open_win)         AS open3_w,
       count(*) FILTER (WHERE abs(open_diff) >= 3 AND NOT open_win)     AS open3_l,
       count(*) FILTER (WHERE abs(open_diff) >= 3 AND best_open_win)    AS best3_w,
       count(*) FILTER (WHERE abs(open_diff) >= 3 AND NOT best_open_win) AS best3_l
FROM backtest_games
WHERE model_version = %(version)s
  AND is_backtest
  AND (%(include_2020)s OR season <> 2020)
GROUP BY 1
ORDER BY 1
"""

GROUPINGS = {"all": "'all'", "season": "season", "weeks": "weeks_bucket"}


# NBA backtest (nba-v1, 2016-2026), the same columns as BACKTEST_SQL so backtest.html can show it. Graded against the
# Kaggle closing line only: backtest_games averages every stored line, and the NBA's include the 2017 ESPN consensus,
# whose spreads are often the wrong sign. No opening lines in the history, so no open / line-moved columns.
# No-crowd games (2020 bubble from July 30, all of 2020-21) are left out unless include_no_crowd, as the
# registered backtest judged them (model-tests.md 13). weeks_bucket = first week of each band: 0, 1-2, 3-5, 6-11, 12-19, 20+.
NBA_BACKTEST_SQL = """
WITH bt AS (
    SELECT g.season,
           CASE WHEN p.weeks_played = 0 THEN 0 WHEN p.weeks_played <= 2 THEN 1 WHEN p.weeks_played <= 5 THEN 3
                WHEN p.weeks_played <= 11 THEN 6 WHEN p.weeks_played <= 19 THEN 12 ELSE 20 END AS weeks_bucket,
           (g.away_points - g.home_points)::numeric AS result,
           (g.home_points + g.away_points)::numeric AS actual_total,
           p.spread AS model_spread, p.total AS model_total,
           k.spread AS close_spread, k.over_under AS close_total
    FROM predictions p
    JOIN games g ON g.id = p.game_id
    JOIN lines k ON k.game_id = p.game_id AND k.provider = 'kaggle'
    WHERE p.model_version = %(version)s
      AND p.is_backtest
      AND g.completed
      AND k.spread IS NOT NULL
      AND (%(include_no_crowd)s OR NOT (g.season = 2021 OR (g.season = 2020 AND g.start_time >= '2020-07-30')))
),
graded AS (
    SELECT bt.*,
           model_spread - close_spread AS spread_diff,
           model_total - close_total AS total_diff,
           CASE WHEN result = close_spread THEN NULL
                WHEN model_spread < close_spread THEN result < close_spread
                ELSE result > close_spread END AS spread_win,
           CASE WHEN actual_total = close_total THEN NULL
                WHEN model_total > close_total THEN actual_total > close_total
                ELSE actual_total < close_total END AS total_win
    FROM bt
)
SELECT {group_by} AS label,
       count(*) AS games,
       avg(abs(result - model_spread))       AS model_spread_miss,
       avg(abs(result - close_spread))       AS market_spread_miss,
       avg(abs(actual_total - model_total))  AS model_total_miss,
       avg(abs(actual_total - close_total))  AS market_total_miss,
       count(*) FILTER (WHERE abs(spread_diff) >= 3 AND spread_win)     AS ats3_w,
       count(*) FILTER (WHERE abs(spread_diff) >= 3 AND NOT spread_win) AS ats3_l,
       count(*) FILTER (WHERE abs(spread_diff) >= 5 AND spread_win)     AS ats5_w,
       count(*) FILTER (WHERE abs(spread_diff) >= 5 AND NOT spread_win) AS ats5_l,
       count(*) FILTER (WHERE abs(total_diff) >= 3 AND total_win)       AS ou3_w,
       count(*) FILTER (WHERE abs(total_diff) >= 3 AND NOT total_win)   AS ou3_l
FROM graded
GROUP BY 1
ORDER BY 1
"""


# "This week" (same 12-hour rule as the predictions page), shared by the overrides queries
CURRENT_WEEK_CTE = """
current_week AS (
    SELECT season, week, season_type
    FROM games
    WHERE league = %(league)s
      AND (league <> 'cfb' OR 'fbs' IN (home_classification, away_classification))
      AND start_time > now() - interval '12 hours'
    ORDER BY start_time
    LIMIT 1
)
"""

# This week's games that haven't kicked off, for the overrides form
OVERRIDE_GAMES_SQL = f"""
WITH {CURRENT_WEEK_CTE}
SELECT g.id AS game_id,
       g.start_time,
       g.away_id,
       g.home_id,
       a.school AS away,
       h.school AS home
FROM games g
JOIN current_week w ON w.season = g.season
                   AND w.week = g.week
                   AND w.season_type = g.season_type
JOIN teams h ON h.id = g.home_id
JOIN teams a ON a.id = g.away_id
WHERE g.league = %(league)s
  AND (g.league <> 'cfb' OR 'fbs' IN (g.home_classification, g.away_classification))
  AND g.start_time > now()
ORDER BY g.start_time, a.school
"""

# Active overrides for recent and upcoming games
ACTIVE_OVERRIDES_SQL = """
SELECT o.id,
       o.points,
       o.reason,
       o.created_at,
       t.school AS team,
       a.school AS away,
       h.school AS home,
       g.start_time
FROM overrides o
JOIN games g ON g.id = o.game_id
JOIN teams t ON t.id = o.team_id
JOIN teams h ON h.id = g.home_id
JOIN teams a ON a.id = g.away_id
WHERE o.active
  AND g.league = %(league)s
  AND g.start_time > now() - interval '7 days'
ORDER BY g.start_time, a.school
"""

# "Drive form" panel on /overrides (both leagues): for each team in the given (upcoming) games, its averages per game
# this season and over its last 3 games, from view team_game_drives (CFBD /drives; nflverse for the NFL).  Possession times only from games whose
# drive times add up (time_ok).  The ANY(ARRAY(...)) line lets the view use the drives index (56 ms for 11 games).
DRIVE_FORM_SQL = """
WITH upcoming AS (
    SELECT g.id AS upcoming_id, g.league, g.season, g.start_time, x.team_id
    FROM games g
    CROSS JOIN LATERAL (VALUES (g.away_id), (g.home_id)) AS x (team_id)
    WHERE g.id = ANY(%(game_ids)s)
),
played AS (
    SELECT u.upcoming_id, u.team_id, g.id AS game_id,
           row_number() OVER (PARTITION BY u.upcoming_id, u.team_id ORDER BY g.start_time DESC) AS n_back
    FROM upcoming u
    JOIN games g ON g.league = u.league
                AND g.season = u.season
                AND g.start_time < u.start_time
                AND u.team_id IN (g.home_id, g.away_id)
),
form AS (
    SELECT p.upcoming_id, p.n_back, d.*
    FROM played p
    JOIN team_game_drives d ON d.game_id = p.game_id AND d.team_id = p.team_id
    WHERE d.game_id = ANY(ARRAY(SELECT game_id FROM played))
)
SELECT upcoming_id AS game_id,
       team_id,
       count(*) AS games,
       avg(possession_s) FILTER (WHERE time_ok) AS possession_s,
       avg(defense_s) FILTER (WHERE time_ok) AS defense_s,
       avg(possession_s) FILTER (WHERE time_ok AND n_back <= 3) AS possession_s_last3,
       avg(defense_s) FILTER (WHERE time_ok AND n_back <= 3) AS defense_s_last3,
       avg(three_and_outs) AS three_and_outs,
       avg(three_and_outs) FILTER (WHERE n_back <= 3) AS three_and_outs_last3,
       avg(giveaways) AS giveaways,
       avg(giveaways) FILTER (WHERE n_back <= 3) AS giveaways_last3,
       avg(takeaways) AS takeaways,
       avg(points_off_giveaways) AS points_off_giveaways,
       avg(points_off_giveaways) FILTER (WHERE n_back <= 3) AS points_off_giveaways_last3,
       avg(opp_avg_start_ytg) AS opp_start_ytg
FROM form
GROUP BY upcoming_id, team_id
"""


# This week's NFL injury reports (nflverse, loaded daily by cfb/nfl_injuries.py) for the panel on
# /overrides?league=nfl: players listed Out, Doubtful or Questionable for the given games.
# season_dropbacks is filled only for QBs: it shows whether an injured QB is the usual starter.
NFL_INJURIES_SQL = """
SELECT g.id AS game_id,
       i.team_id,
       i.full_name,
       i.position,
       i.report_status,
       i.injury,
       i.practice_status,
       i.loaded_at,
       (SELECT sum(q.dropbacks)
        FROM nfl_qb_games q
        JOIN games g2 ON g2.id = q.game_id
        WHERE q.qb_id = i.gsis_id
          AND g2.season = i.season) AS season_dropbacks,
       EXISTS (SELECT 1
               FROM nfl_starters s
               WHERE s.game_id = g.id
                 AND s.team_id = i.team_id
                 AND s.qb_id = i.gsis_id) AS is_model_starter
FROM nfl_injuries i
JOIN games g ON g.league = 'nfl'
            AND g.season = i.season
            AND g.week = i.week
            AND i.team_id IN (g.home_id, g.away_id)
WHERE g.id = ANY(%(game_ids)s)
  AND i.report_status IS NOT NULL
ORDER BY g.id,
         i.team_id,
         CASE i.report_status WHEN 'Out' THEN 1 WHEN 'Doubtful' THEN 2 ELSE 3 END,
         array_position(ARRAY['QB', 'WR', 'TE', 'RB', 'FB', 'T', 'G', 'C',
                              'DE', 'DT', 'LB', 'CB', 'S', 'K', 'P', 'LS'], i.position),
         i.full_name
"""


# Search bar by team.
TEAM_SEARCH_SQL = """
SELECT league, school
FROM teams
WHERE school ILIKE %(pattern)s
  AND (league IN ('nfl', 'nba')
       OR (league = 'cfb' AND classification = 'fbs')
       OR (league = 'cbb' AND classification = 'd1'))
ORDER BY school ILIKE %(prefix)s DESC, school, league
LIMIT 10
"""


class OverrideIn(BaseModel):
    """What the overrides form sends."""
    game_id: int
    team_id: int
    points: float = Field(ge=-30, le=30)
    reason: str = Field(min_length=1, max_length=200)


class BetIn(BaseModel):
    """What the bet form sends.  For a spread, line is the HOME team's number (the form converts it)."""
    game_id: int
    bet_type: Literal["spread", "total", "moneyline"]
    side: Literal["home", "away", "over", "under"]
    line: float | None = Field(default=None, ge=-100, le=200)
    price: int = Field(ge=-10000, le=10000)
    book: str = Field(min_length=1, max_length=40)
    stake: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    note: str = Field(default="", max_length=200)


# Which sides go with which bet type
BET_SIDES = {
    "spread": ("home", "away"),
    "total": ("over", "under"),
    "moneyline": ("home", "away"),
}


class ParlayLegIn(BaseModel):
    """One leg of a parlay: like a straight bet, but book and stake belong to the whole ticket."""
    game_id: int
    bet_type: Literal["spread", "total", "moneyline"]
    side: Literal["home", "away", "over", "under"]
    line: float | None = Field(default=None, ge=-100, le=200)
    price: int = Field(ge=-10000, le=10000)


class ParlayIn(BaseModel):
    """What the parlay slip sends: 2 to 12 legs, plus the ticket's price, book and stake."""
    legs: list[ParlayLegIn] = Field(min_length=2, max_length=12)
    price: int = Field(ge=-10000, le=100000)
    book: str = Field(min_length=1, max_length=40)
    stake: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    note: str = Field(default="", max_length=200)


def check_bet(bet_type: str, side: str, line: float | None, price: int) -> None:
    """Refuse a bet (or parlay leg) whose side, line or price doesn't fit its bet type."""
    if side not in BET_SIDES[bet_type]:
        raise HTTPException(status_code=400, detail="That side doesn't go with that bet type.")
    if (line is None) != (bet_type == "moneyline"):
        raise HTTPException(status_code=400, detail="Spreads and totals need a line; moneylines don't.")
    if -100 < price < 100:
        raise HTTPException(status_code=400, detail="Price must be American odds, like -110 or +150.")


class BetSettingsIn(BaseModel):
    """What the settings form on the bets page sends."""
    unit_size: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    share_bets: bool


class FavoriteIn(BaseModel):
    """What the star button on the team page sends."""
    favorite: bool


class TimeZoneIn(BaseModel):
    """What the time zone picker in the header sends."""
    time_zone: str


class AvatarIn(BaseModel):
    """What the avatar picker on the account page sends (None = no avatar: show initials)."""
    avatar: str | None



class ProfileIn(BaseModel):
    """What the "Your details" form on the account page sends (blank fields = not given)."""
    first_name: str = Field(max_length=40)
    last_name: str = Field(max_length=60)
    email: str = Field(max_length=254)


class InviteIn(BaseModel):
    """What "Make an invite link" on the admin page sends."""
    note: str = Field(default="", max_length=80)


class SignupDecisionIn(BaseModel):
    """Approve or reject a signup request (admin page)."""
    action: Literal["approve", "reject"]


class NewUserIn(BaseModel):
    """What the add-account form on the admin page sends."""
    username: str = Field(min_length=2, max_length=40)
    is_admin: bool = False


class UserChangeIn(BaseModel):
    """One change to an existing account; the actions match the cfb.users commands."""
    username: str = Field(min_length=1, max_length=40)
    action: Literal["reset", "disable", "enable", "make-admin", "remove-admin"]


class RulesIn(BaseModel):
    """The pick-rule thresholds from the admin page.  A reason is required for any change."""
    play_gap: float = Field(ge=0.5, le=20)
    total_gap: float = Field(ge=0.5, le=20)
    move_min: float = Field(ge=0, le=10)
    reason: str = Field(max_length=300)


class ScheduleIn(BaseModel):
    """The schedule editor on the admin page.  check_only = just return the warnings and credits."""
    job_schedule: dict
    odds_schedule: dict
    poll_fast_seconds: int = Field(ge=10, le=300)
    poll_slow_seconds: int = Field(ge=60, le=3600)
    reason: str = Field(default="", max_length=300)
    check_only: bool = False


class CoachChangeIn(BaseModel):
    """Confirm or reject one detected coach change; the date can be corrected when confirming."""
    action: Literal["confirm", "reject"]
    changed_at: datetime | None = None


class CoachChangeAdd(BaseModel):
    """A head-coach change entered by hand (Overrides page, college)."""
    team_id: int
    last_game_id: int
    outgoing: str = Field(min_length=2, max_length=80)
    incoming: str = Field(min_length=2, max_length=80)
    note: str = Field(default="", max_length=300)


class CoordinatorChangeIn(BaseModel):
    """Confirm or reject one detected coordinator change."""
    action: Literal["confirm", "reject"]


class BooksIn(BaseModel):
    """The bettable-books list from the admin page."""
    books: list[str] = Field(min_length=1, max_length=20)


def admin_status():
    """Everything the admin status panel shows (read-only)."""
    with connect() as conn:
        conn.row_factory = dict_row
        jobs = conn.execute(JOB_RUNS_SQL).fetchall()
        quota = conn.execute(
            "SELECT source, remaining, used_last, checked_at FROM api_quota ORDER BY source"
        ).fetchall()
        freshness = conn.execute(FRESHNESS_SQL).fetchone()
    return {
        "jobs": {j["job"]: j for j in jobs},
        "quota": {q["source"]: q for q in quota},
        "freshness": freshness,
        "versions": {"CFB": MODEL_VERSION, "NFL": NFL_MODEL_VERSION, "NBA": NBA_MODEL_VERSION, "NCAAB": CBB_MODEL_VERSION},
        "settings": app_settings.get_all(),
        "job_labels": schedule.JOBS,
    }


@app.get("/admin")
def admin_page(request: Request):
    """The admin page: accounts for now; status, books, pick rules and schedules as they're built."""
    require_admin(request)
    with connect() as conn:
        conn.row_factory = dict_row
        pending = conn.execute(PENDING_COACH_SQL).fetchall()
        pending_coords = conn.execute(PENDING_COORD_SQL).fetchall()
        signups = conn.execute(PENDING_SIGNUPS_SQL).fetchall()
        invites = conn.execute(RECENT_INVITES_SQL).fetchall()
    return templates.TemplateResponse(
        request,
        "admin.html",
        {"users": all_users(), "status": admin_status(), "pending_coaches": pending,
         "pending_coordinators": pending_coords, "active": "admin",
         "signups": signups, "invites": invites},
    )


@app.post("/api/admin/users")
def admin_add_user(request: Request, form: NewUserIn):
    """Create an account.  The temporary password goes back to the admin once, to pass on."""
    require_admin(request)
    try:
        password = add_user(form.username, form.is_admin)
    except UserError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    return {"username": form.username.strip(), "password": password}


@app.post("/api/admin/invites")
def admin_make_invite(request: Request, form: InviteIn):
    """Make a single-use invite link; the page turns the token into the full URL."""
    require_admin(request)
    with connect() as conn:
        token = create_invite(conn, request.state.user["id"], form.note.strip() or None)
    expires = (datetime.now(viewer_tz(request)) + timedelta(days=7)).strftime("%b %-d")
    return {"token": token, "expires": expires}


@app.post("/api/admin/signups/{request_id}")
def admin_decide_signup(request: Request, request_id: int, form: SignupDecisionIn):
    """Approve (create the account) or reject a signup request."""
    require_admin(request)
    username = None
    try:
        with connect() as conn:
            if form.action == "approve":
                username = approve(conn, request_id, request.state.user["id"])
            else:
                reject(conn, request_id, request.state.user["id"])
    except SignupError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    return {"action": form.action, "username": username}



@app.post("/api/admin/users/change")
def admin_change_user(request: Request, form: UserChangeIn):
    """Reset a password, disable or enable, or give or take admin rights."""
    require_admin(request)
    is_me = form.username.lower() == request.state.user["username"].lower()
    if is_me and form.action in ("reset", "disable", "remove-admin"):
        raise HTTPException(status_code=400, detail="Not on your own account (use Change password instead).")
    try:
        if form.action == "reset":
            return {"password": reset_password(form.username)}
        if form.action == "disable":
            set_active(form.username, False)
        elif form.action == "enable":
            set_active(form.username, True)
        elif form.action == "make-admin":
            set_admin(form.username, True)
        elif form.action == "remove-admin":
            set_admin(form.username, False)
    except UserError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    return {"done": form.action}


@app.post("/api/admin/settings/books")
def admin_save_books(request: Request, form: BooksIn):
    """Save the list of books users can actually bet at."""
    require_admin(request)
    books = []
    for name in form.books:
        name = name.strip()
        if not name or len(name) > 40:
            raise HTTPException(status_code=400, detail="Each book needs a name of 1 to 40 characters.")
        if name.lower() not in [b.lower() for b in books]:
            books.append(name)
    app_settings.set_value("bettable_books", books, request.state.user["id"])
    return {"books": books}


@app.post("/api/admin/settings/rules")
def admin_save_rules(request: Request, form: RulesIn):
    """Change the pick-rule thresholds.  Each value that changed is logged with the reason; the rest aren't."""
    require_admin(request)
    reason = form.reason.strip()
    if len(reason) < 5:
        raise HTTPException(status_code=400, detail="Please give a reason: it goes in the change log on the Results page.")
    changed = []
    for key in ("play_gap", "total_gap", "move_min"):
        value = round(getattr(form, key), 1)
        if app_settings.set_value(key, value, request.state.user["id"], reason):
            changed.append(key)
    return {"changed": changed}


@app.post("/api/admin/settings/schedule")
def admin_save_schedule(request: Request, form: ScheduleIn):
    """Check (and unless check_only, save) the worker's schedule.  The worker picks it up within 5 minutes.
    Changing the odds snapshot times needs a reason, like the pick rules: they decide which lines picks use."""
    require_admin(request)
    if form.poll_fast_seconds > form.poll_slow_seconds:
        raise HTTPException(status_code=400, detail="The game-time poll can't be slower than the quiet-time poll.")
    try:
        jobs = schedule.check(form.job_schedule, schedule.DEFAULT_JOB_SCHEDULE)
        odds = schedule.check(form.odds_schedule, schedule.DEFAULT_ODDS_SCHEDULE)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    result = {"warnings": schedule.warnings(odds, jobs), "monthly_credits": schedule.monthly_credits(odds),
              "snapshots_per_week": schedule.snapshots_per_week(odds)}
    if form.check_only:
        return result

    reason = form.reason.strip()
    current_odds = schedule.check(app_settings.get("odds_schedule"), schedule.DEFAULT_ODDS_SCHEDULE)
    if odds != current_odds and len(reason) < 5:
        raise HTTPException(status_code=400, detail="Changing the odds snapshot times needs a reason: "
                                                    "it goes in the change log on the Results page.")
    user_id = request.state.user["id"]
    changed = []
    for key, value in (("job_schedule", jobs), ("odds_schedule", odds),
                       ("poll_fast_seconds", form.poll_fast_seconds), ("poll_slow_seconds", form.poll_slow_seconds)):
        if app_settings.set_value(key, value, user_id, reason or None):
            changed.append(key)
    result["changed"] = changed
    return result


@app.post("/api/admin/coach-changes/{change_id}")
def admin_coach_change(request: Request, change_id: int, form: CoachChangeIn):
    """Confirm a pending coach change (the model uses it from the next update) or reject it."""
    require_admin(request)
    status = "confirmed" if form.action == "confirm" else "rejected"
    with connect() as conn:
        row = conn.execute(
            """
            UPDATE coach_changes
            SET status     = %(status)s,
                changed_at = COALESCE(%(changed_at)s, changed_at),
                note       = concat_ws('; ', note, %(who)s::text)
            WHERE id = %(id)s
              AND status = 'pending'
            RETURNING id
            """,
            {"status": status, "changed_at": form.changed_at, "id": change_id,
             "who": f"{status} by {request.state.user['username']}"},
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="No pending coach change with that id.")
    return {"done": status}


@app.post("/api/admin/coach-changes")
def add_coach_change(request: Request, form: CoachChangeAdd):
    """Enter a mid-season head-coach change by hand.  changed_at = the outgoing coach's last kickoff
    + 1 day (the loader's rule), so every later regular-season game counts as the new coach's.
    One change per team and season (the model's feature is on/off); a removed one can be re-entered."""
    require_admin(request)
    params = {"team_id": form.team_id, "last_game_id": form.last_game_id,
              "outgoing": form.outgoing.strip(), "incoming": form.incoming.strip(),
              "note": form.note.strip() or None,
              "who": f"entered by {request.state.user['username']}"}
    with connect() as conn:
        game = conn.execute(
            "SELECT 1 FROM games WHERE id = %(last_game_id)s AND league = 'cfb' "
            "AND %(team_id)s IN (home_id, away_id)",
            params,
        ).fetchone()
        if game is None:
            raise HTTPException(status_code=400, detail="That game isn't one of this team's games.")
        row = conn.execute(
            """
            INSERT INTO coach_changes (team_id, season, changed_at, outgoing, incoming,
                                       source, note, status, detected_at)
            SELECT %(team_id)s, g.season, g.start_time + interval '1 day', %(outgoing)s, %(incoming)s,
                   'manual', concat_ws('; ', %(note)s::text, %(who)s::text), 'confirmed', now()
            FROM games g
            WHERE g.id = %(last_game_id)s
            ON CONFLICT (team_id, season) DO UPDATE
            SET changed_at = EXCLUDED.changed_at, outgoing = EXCLUDED.outgoing,
                incoming = EXCLUDED.incoming, source = 'manual', note = EXCLUDED.note,
                status = 'confirmed', detected_at = now()
            WHERE coach_changes.status = 'rejected'
            RETURNING id
            """,
            params,
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=409, detail="That team already has a coach change this season. "
                            "Confirm a pending one on Admin, or remove the wrong one first.")
    return {"saved": row[0]}


@app.post("/api/admin/coach-changes/{change_id}/remove")
def remove_coach_change(request: Request, change_id: int):
    """Take back a confirmed coach change entered by mistake.  The row stays as 'rejected', so the
    detector won't flag that team again this season and the history is kept."""
    require_admin(request)
    with connect() as conn:
        row = conn.execute(
            """
            UPDATE coach_changes
            SET status = 'rejected', note = concat_ws('; ', note, %(who)s::text)
            WHERE id = %(id)s AND status = 'confirmed'
            RETURNING id
            """,
            {"id": change_id, "who": f"removed by {request.state.user['username']}"},
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="No confirmed coach change with that id.")
    return {"removed": change_id}


@app.post("/api/admin/coordinator-changes/{change_id}")
def admin_coordinator_change(request: Request, change_id: int, form: CoordinatorChangeIn):
    """Confirm a pending coordinator change (its new names are added to that season's row) or reject it."""
    require_admin(request)
    status = "confirmed" if form.action == "confirm" else "rejected"
    who = f"{status} by {request.state.user['username']}"
    with connect() as conn:
        change = conn.execute(
            """
            UPDATE coordinator_changes
            SET status = %s, note = concat_ws('; ', note, %s::text)
            WHERE id = %s AND status = 'pending'
            RETURNING team_id, season, unit, new_names
            """,
            (status, who, change_id),
        ).fetchone()
        if change is None:
            raise HTTPException(status_code=404, detail="No pending coordinator change with that id.")
        if status == "confirmed":
            team_id, season, unit, new_names = change
            row = conn.execute(
                "SELECT names FROM coordinators WHERE team_id = %s AND season = %s AND unit = %s",
                (team_id, season, unit),
            ).fetchone()
            names = list(row[0]) if row else []
            known = {coordinators.name_key(n) for n in names}
            names += [n for n in new_names if coordinators.name_key(n) not in known]
            # The season row keeps everyone listed during the season, like the infobox; is_new stays as it was
            conn.execute(
                "UPDATE coordinators SET names = %s WHERE team_id = %s AND season = %s AND unit = %s",
                (names, team_id, season, unit),
            )
    return {"done": status}


def backtest_summary(group, include_2020, version=MODEL_VERSION):
    """Backtest results for one grouping: 'all' (one row), 'season', or 'weeks'."""
    sql = BACKTEST_SQL.format(group_by=GROUPINGS[group])
    with connect() as conn:
        conn.row_factory = dict_row
        return conn.execute(
            sql, {"version": version, "include_2020": include_2020}
        ).fetchall()


# Backtest page: every model version with saved backtest rows in a league (the version picker).
BACKTEST_VERSIONS_SQL = """
SELECT DISTINCT p.model_version
FROM predictions p
JOIN games g ON g.id = p.game_id
WHERE p.is_backtest
  AND g.league = %(league)s
ORDER BY p.model_version
"""


def nba_backtest_summary(group, include_no_crowd):
    """NBA backtest results for one grouping ('all', 'season', or 'weeks'), graded at the Kaggle close."""
    sql = NBA_BACKTEST_SQL.format(group_by=GROUPINGS[group])
    with connect() as conn:
        conn.row_factory = dict_row
        return conn.execute(
            sql, {"version": NBA_MODEL_VERSION, "include_no_crowd": include_no_crowd}
        ).fetchall()


LEAGUES = ("cfb", "nfl")
SCORE_LEAGUES = ("cfb", "nfl", "nba", "cbb")   # NBA: also paper predictions; college basketball ('cbb'): live scores only
MODEL_VERSIONS = {"cfb": MODEL_VERSION, "nfl": NFL_MODEL_VERSION, "nba": NBA_MODEL_VERSION, "cbb": CBB_MODEL_VERSION}


def pick_league(league):
    """The league from the URL, or 'cfb' for anything we don't know."""
    return league if league in LEAGUES else "cfb"


def pick_score_league(league):
    """The scores page's league: like pick_league, but the NBA and college basketball are allowed too."""
    return league if league in SCORE_LEAGUES else "cfb"


def score_games(league, season=None, week=None, season_type="regular", tz=LOCAL_TZ):
    """Run SCORES_SQL for one league and week (this week when week is None), with local kickoff times."""
    params = {"league": league, "season": season, "week": week, "season_type": season_type}
    with connect() as conn:
        conn.row_factory = dict_row     # rows come back as dicts: g["away"]
        games = conn.execute(SCORES_SQL, params).fetchall()
    for g in games:
        g["local_start"] = g["start_time"].astimezone(tz)
    return games


def add_my_bets(games, user_id):
    """Attach the viewer's own bets and parlay legs to each game as g["bets"] and g["parlay_legs"] (lists, often empty)."""
    game_ids = [g["game_id"] for g in games]
    params = {"user_id": user_id, "game_ids": game_ids}
    with connect() as conn:
        conn.row_factory = dict_row
        rows = conn.execute(SCORE_BETS_SQL, params).fetchall()
        legs = conn.execute(SCORE_PARLAY_LEGS_SQL, params).fetchall()
    for g in games:
        g["bets"] = [b for b in rows if b["game_id"] == g["game_id"]]
        g["parlay_legs"] = [l for l in legs if l["game_id"] == g["game_id"]]


def attach_parlay_legs(parlays, legs, tz):
    """Give each parlay its own list of legs (p["legs"], kickoff order) and its first kickoff in local time."""
    by_id = {p["id"]: p for p in parlays}
    for p in parlays:
        p["legs"] = []
        p["local_start"] = p["first_kickoff"].astimezone(tz)
    for leg in legs:
        leg["local_start"] = leg["start_time"].astimezone(tz)
        by_id[leg["parlay_id"]]["legs"].append(leg)


@app.get("/login")
def login_page(request: Request, next_url: str = "/"):
    """The login form."""
    return templates.TemplateResponse(
        request, "login.html", {"error": None, "next_url": safe_next(next_url), "username": ""}
    )


@app.get("/signup")
def signup_page(request: Request, invite: str = ""):
    """The signup form for an invite link (no login needed)."""
    with connect() as conn:
        invite_ok = open_invite(conn, invite) is not None
    return templates.TemplateResponse(
        request, "signup.html",
        {"invite": invite, "invite_ok": invite_ok, "error": None, "done": False, "form": {}}
    )


@app.post("/signup")
def signup_submit(
    request: Request,
    invite: str = Form(""),
    username: str = Form(""),
    password: str = Form(""),
    confirm_password: str = Form(""),
    first_name: str = Form(""),
    last_name: str = Form(""),
    email: str = Form(""),
):
    """Save a signup request from an invite link; an admin approves it on /admin."""
    form = {"username": username, "first_name": first_name, "last_name": last_name, "email": email}
    ip = client_ip(request)
    first, last = first_name.strip()[:40], last_name.strip()[:60]
    error = None
    with connect() as conn:
        if too_many_failures(conn, "(signup)", ip):
            error = "Too many tries from here. Wait 15 minutes and try again."
        elif password != confirm_password:
            error = "The two passwords don't match."
        elif not first or not last or not email.strip():
            error = "Please fill in your first name, last name and email."
        else:
            try:
                submit(conn, invite, username, password, first, last, clean_email(email), ip)
            except SignupError as err:
                error = str(err)
            except HTTPException as err:          # clean_email: not an email address
                error = err.detail
        if error:
            conn.rollback()                       # a failed INSERT leaves the transaction unusable
            record_attempt(conn, "(signup)", ip, False)
            invite_ok = open_invite(conn, invite) is not None
    if error:
        return templates.TemplateResponse(
            request, "signup.html",
            {"invite": invite, "invite_ok": invite_ok, "error": error, "done": False, "form": form},
            status_code=400,
        )
    alerts.send("New signup request", f"{username.strip()} ({first} {last}) is waiting on /admin")
    return templates.TemplateResponse(
        request, "signup.html", {"invite": "", "invite_ok": False, "error": None, "done": True, "form": {}},
    )


@app.post("/login")
def login(
    request: Request,
    username: str = Form(""),
    password: str = Form(""),
    next_url: str = Form("/"),
):
    """Check the password; on success set the session cookie and go on."""
    with connect() as conn:
        user_id, error = authenticate(conn, username, password, client_ip(request))
        token = None
        if user_id is not None:
            token = create_session(conn, user_id)
    if error:
        return templates.TemplateResponse(
            request,
            "login.html",
            {"error": error, "next_url": safe_next(next_url), "username": username},
            status_code=401,
        )
    response = RedirectResponse(safe_next(next_url), status_code=303)
    set_session_cookie(request, response, token)
    return response


@app.post("/logout")
def logout(request: Request):
    """End this session and go back to the login page."""
    with connect() as conn:
        end_session(conn, request.cookies.get(SESSION_COOKIE))
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie(SESSION_COOKIE)
    return response


@app.get("/account/password")
def password_page(request: Request):
    """The change-password form."""
    forced = request.state.user["must_change_password"]
    return templates.TemplateResponse(
        request, "password.html", {"error": None, "done": False, "forced": forced}
    )


@app.post("/account/password")
def password_change(
    request: Request,
    current_password: str = Form(""),
    new_password: str = Form(""),
    confirm_password: str = Form(""),
):
    """Change your own password."""
    user = request.state.user
    if new_password != confirm_password:
        error = "The two new passwords don't match."
    else:
        with connect() as conn:
            error = change_password(
                conn, user["id"], current_password, new_password,
                request.cookies.get(SESSION_COOKIE),
            )
    if error:
        return templates.TemplateResponse(
            request,
            "password.html",
            {"error": error, "done": False, "forced": user["must_change_password"]},
            status_code=400,
        )
    if user["must_change_password"]:
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(
        request, "password.html", {"error": None, "done": True, "forced": False}
    )


@app.get("/api/teams")
def team_search(q: str = ""):
    """Teams whose name contains q (FBS, NFL and NBA), for the header search box."""
    q = q.strip()
    if len(q) < 2:
        return []
    with connect() as conn:
        conn.row_factory = dict_row
        rows = conn.execute(
            TEAM_SEARCH_SQL, {"pattern": f"%{q}%", "prefix": f"{q}%"}
        ).fetchall()
    return rows


# Line-move watch (2026-12-02): unstarted games we flagged Play or Caution, where the market line (median of books,
# market_now) has moved 1+ point since the FIRST time we flagged them. toward > 0 = the line moved toward our number
# (side = the side we took then); < 0 = against us. Shown on the home page and the Our Lines pages; display only.
LINE_MOVES_SQL = """
WITH first_flag AS (
    SELECT DISTINCT ON (pl.game_id)
           pl.game_id, pl.recorded_at, pl.tier, pl.side, pl.market_spread
    FROM pick_log pl
    JOIN games g ON g.id = pl.game_id
    WHERE pl.model_version = ANY(%(versions)s)
      AND pl.tier IN ('play', 'caution')
      AND pl.market_spread IS NOT NULL
      AND g.start_time > now()
    ORDER BY pl.game_id, pl.recorded_at
)
SELECT f.game_id,
       f.recorded_at AS first_at,
       f.tier AS first_tier,
       f.side,
       f.market_spread AS first_spread,
       mn.spread::numeric AS now_spread,
       (f.market_spread - mn.spread::numeric) * CASE WHEN f.side = 'home' THEN 1 ELSE -1 END AS toward
FROM first_flag f
JOIN market_now mn ON mn.game_id = f.game_id
WHERE abs(f.market_spread - mn.spread::numeric) >= 1
"""


def line_moves(conn):
    """{game_id: row} for unstarted Play/Caution games whose line moved 1+ point since we first flagged them."""
    rows = conn.execute(LINE_MOVES_SQL, {"versions": [MODEL_VERSION, NFL_MODEL_VERSION]}).fetchall()
    return {r["game_id"]: r for r in rows}


@app.get("/")
def home(request: Request):
    """Home dashboard: live games, your teams, this week's plays, the last 7 days, your open bets."""
    tz = viewer_tz(request)
    params = {"versions": [MODEL_VERSION, NFL_MODEL_VERSION], "user_id": request.state.user["id"]}
    with connect() as conn:
        conn.row_factory = dict_row
        live = conn.execute(DASH_LIVE_SQL, params).fetchall()
        teams = conn.execute(DASH_TEAMS_SQL, params).fetchall()
        plays = conn.execute(DASH_PLAYS_SQL, params).fetchall()
        record = conn.execute(DASH_RECORD_SQL, params).fetchall()
        bets = conn.execute(DASH_BETS_SQL, params).fetchall()
        moves = line_moves(conn)
    return templates.TemplateResponse(
        request, "home.html",
        {"active": "home", "tz": tz, "now_local": datetime.now(tz),
         "live": live, "teams": teams, "plays": plays, "record": record, "bets": bets, "moves": moves},
    )


def clean_email(value):
    """A trimmed, lower-case email, or None if blank.  A rough check that catches typos, not a full RFC parser."""
    email = value.strip().lower()
    if not email:
        return None
    local, at, domain = email.partition("@")
    looks_ok = (
        local and at and "@" not in domain and " " not in email
        and "." in domain and not domain.startswith(".") and not domain.endswith(".")
    )
    if not looks_ok:
        raise HTTPException(status_code=400, detail="That doesn't look like an email address.")
    return email


@app.get("/scores")
def scores_page(request: Request, league: str = "cfb", season: int | None = None,
                week: int | None = None, season_type: str = "regular", day: date | None = None):
    """The scores page for one league (?league=cfb, nfl or nba), this week or a chosen one (&season=2026&week=11).
    College basketball (?league=cbb[&day=2026-12-05]) goes by day instead."""
    league = pick_score_league(league)
    if league == "cbb":
        return cbb_scores_page(request, day)
    if season is None or week is None or season_type not in ("regular", "postseason"):
        season, week, season_type = None, None, "regular"      # anything incomplete: this week
    games = score_games(league, season, week, season_type, viewer_tz(request))
    add_my_bets(games, request.state.user["id"])
    with connect() as conn:
        conn.row_factory = dict_row
        weeks = conn.execute(SCORE_WEEKS_SQL, {"league": league}).fetchall()
        current = conn.execute(SCORES_CURRENT_WEEK_SQL, {"league": league}).fetchone()
    week_nav = make_week_nav(games, weeks, current, season, week, season_type)
    return templates.TemplateResponse(
        request, "scores.html",
        {"games": games, "league": league, "active": "scores", "week_nav": week_nav,
         "cfp_open": cfp_open(week_nav, viewer_tz(request)) if league == "cfb" else []},
    )


@app.get("/scores/rows")
def scores_rows(request: Request, league: str = "cfb", day: date | None = None):
    """Just the table rows; HTMX swaps these in every 30 seconds."""
    league = pick_score_league(league)
    if league == "cbb":
        games = cbb_score_games(day or cbb_today(), viewer_tz(request))
    else:
        games = score_games(league, tz=viewer_tz(request))
    add_my_bets(games, request.state.user["id"])
    return templates.TemplateResponse(
        request, "_score_rows.html", {"games": games, "league": league}
    )


def cbb_today():
    """The college basketball game day the Scores page opens on (CBB_TODAY_SQL), or None before any games."""
    with connect() as conn:
        return conn.execute(CBB_TODAY_SQL).fetchone()[0]


def cbb_score_games(day, tz):
    """One day of college basketball games (CBB_SCORES_SQL) with local tip-off times."""
    if day is None:
        return []
    with connect() as conn:
        conn.row_factory = dict_row
        games = conn.execute(CBB_SCORES_SQL, {"day": day}).fetchall()
    for g in games:
        g["local_start"] = g["start_time"].astimezone(tz)
    return games


def cbb_scores_page(request, day):
    """College basketball Scores: one game day (Mountain date), today unless &day= asks for another.
    Only today polls for updates.  The conference list for the filter = the conferences playing that day."""
    today = cbb_today()
    day = day or today
    games = cbb_score_games(day, viewer_tz(request))
    add_my_bets(games, request.state.user["id"])
    nav = {"day": day, "today": today, "is_today": day == today, "prev": None, "next": None, "first": None, "last": None}
    if day is not None:
        with connect() as conn:
            conn.row_factory = dict_row
            nav.update(conn.execute(CBB_DAY_NAV_SQL, {"day": day}).fetchone())
    conferences = sorted(set(CBB_CONFERENCES.values()), key=str.lower)
    return templates.TemplateResponse(
        request, "cbb_scores.html",
        {"games": games, "league": "cbb", "active": "scores", "day_nav": nav, "conferences": conferences},
    )


def make_week_nav(games, weeks, current, season, week, season_type):
    """Which week is on screen, its neighbours in the list, and whether it's past, for the week picker."""
    if games:
        shown = (games[0]["view_season"], games[0]["view_week"], games[0]["view_season_type"])
    else:
        shown = (season, week, season_type)
    keys = [(w["season"], w["week"], w["season_type"]) for w in weeks]
    at = keys.index(shown) if shown in keys else None
    now_key = (current["season"], current["week"], current["season_type"]) if current else None
    now_at = keys.index(now_key) if now_key in keys else None
    return {
        "weeks": weeks,
        "shown": shown,
        "prev": keys[at - 1] if at is not None and at > 0 else None,
        "next": keys[at + 1] if at is not None and at + 1 < len(keys) else None,
        "is_current": season is None or shown == now_key,
        # before this week in the list (a week with no predictions counts as past)
        "is_past": shown != now_key and (at is None or now_at is None or at < now_at),
    }


def add_college_picks(request, games, rules):
    """Local kickoff, Power 4 flags and the pick for each PREDICTIONS_SQL row (predictions and bowls pages)."""
    for g in games:
        g["local_start"] = g["start_time"].astimezone(viewer_tz(request))
        g["away_p4"] = is_p4(g["away_conference"], g["away"])
        g["home_p4"] = is_p4(g["home_conference"], g["home"])
        if g["started"] and g["rec_tier"] is not None:
            g["pick"] = recorded_pick(g)    # what we actually picked before kickoff
        else:
            g["pick"] = make_pick(g, rules)        # same rule the worker uses to record picks


CFP_ROUNDS = ["First Round", "Quarterfinal", "Semifinal", "National Championship"]


# Playoff games after the first round, in bracket order.  A side is a team name, or the ESPN id of the game whose
# winner plays there.  Fill in each December after selection Sunday (ESPN's scoreboard lists all of them).
CFP_SLOTS = {
    2026: [
        # ESPN id, round, bowl, kickoff (UTC), away, home
        (401874342, 1, "Peach Bowl", "2027-01-01T21:00Z", 401874295, "Georgia"),
        (401874321, 1, "Rose Bowl", "2027-01-02T01:00Z", 401874297, "Wake Forest"),
        (401874320, 1, "Cotton Bowl", "2027-01-01T17:00Z", 401874296, "Notre Dame"),
        (401874299, 1, "Fiesta Bowl", "2026-12-31T00:30Z", 401874298, "Utah"),
        (401874300, 2, "Orange Bowl", "2027-01-15T00:30Z", 401874342, 401874321),
        (401874301, 2, "Sugar Bowl", "2027-01-16T00:30Z", 401874320, 401874299),
        (401874322, 3, "National Championship", "2027-01-26T00:30Z", 401874300, 401874301),
    ],
}

CFP_GAMES_SQL = """
SELECT g.id, g.espn_id, g.completed, g.away_points, g.home_points,
       a.school AS away, a.espn_id AS away_espn_id,
       h.school AS home, h.espn_id AS home_espn_id
FROM games g
JOIN teams a ON a.id = g.away_id
JOIN teams h ON h.id = g.home_id
WHERE g.league = 'cfb' AND g.season = %(season)s AND g.is_cfp
"""


def cfp_side(side, games, bowls, logos):
    """One side of a playoff game: the team if we know it, else who it's waiting on."""
    if isinstance(side, str):                       # a bye seed, known from the start
        return {"name": side, "espn_id": logos.get(side), "text": None}
    g = games.get(side)                             # the earlier game whose winner plays here
    if g is None:
        return {"name": None, "espn_id": None, "text": f"{bowls[side]} winner"}
    if g["completed"] and g["home_points"] is not None:
        won = "home" if g["home_points"] > g["away_points"] else "away"
        return {"name": g[won], "espn_id": g[won + "_espn_id"], "text": None}
    return {"name": None, "espn_id": None, "text": f"{g['away']} / {g['home']} winner"}


def cfp_slots(season, tz):
    """Every playoff game after the first round, in bracket order. game_id is None until CFBD lists the game."""
    slots = CFP_SLOTS.get(season, [])
    if not slots:
        return []
    seeds = [side for s in slots for side in s[4:] if isinstance(side, str)]
    with connect() as conn:
        conn.row_factory = dict_row
        games = {g["espn_id"]: g for g in conn.execute(CFP_GAMES_SQL, {"season": season}).fetchall()}
        logos = {t["school"]: t["espn_id"] for t in conn.execute(
            "SELECT school, espn_id FROM teams WHERE league = 'cfb' AND school = ANY(%(names)s)",
            {"names": seeds}).fetchall()}
    bowls = {s[0]: s[2] for s in slots}
    result = []
    for espn_id, round_number, bowl, kickoff, away, home in slots:
        result.append({
            "game_id": games[espn_id]["id"] if espn_id in games else None,
            "round": round_number,
            "bowl": bowl,
            "local_start": datetime.fromisoformat(kickoff).astimezone(tz),
            "away": cfp_side(away, games, bowls, logos),
            "home": cfp_side(home, games, bowls, logos),
            "feeders": [games[side]["id"] for side in (away, home) if side in games],
        })
    return result


def cfp_open(week_nav, tz):
    """Playoff games not loaded yet, by kickoff, when the college bowls are the week on screen; else []."""
    season, _, season_type = week_nav["shown"]
    if season_type != "postseason":
        return []
    waiting = [s for s in cfp_slots(season, tz) if s["game_id"] is None]
    return sorted(waiting, key=lambda s: s["local_start"])


def cfp_round(notes):
    """Which CFP round (0-3) a game is, from CFBD's notes; None if the name isn't there."""
    for i, name in enumerate(CFP_ROUNDS):
        if name.lower() in (notes or "").lower():
            return i
    return None


@app.get("/predictions")
def predictions_page(request: Request, season: int | None = None, week: int | None = None,
                     season_type: str = "regular", league: str = "cfb", day: str | None = None):
    """Our model's lines for this week, or for a past week (?season=2026&week=11); &league=nfl for the NFL;
    &league=nba[&day=2026-12-04] for one NBA game day; &league=cbb[&day=...] for college basketball."""
    if league == "nba":
        return nba_predictions_page(request, day)
    if league == "cbb":
        return nba_predictions_page(request, day, league="cbb")
    if season is None or week is None or season_type not in ("regular", "postseason"):
        season, week, season_type = None, None, "regular"      # anything incomplete: this week
    if pick_league(league) == "nfl":
        return nfl_predictions_page(request, season, week, season_type)
    params = {"version": MODEL_VERSION, "season": season, "week": week, "season_type": season_type}
    rules = app_settings.get_all()
    with connect() as conn:
        conn.row_factory = dict_row
        games = conn.execute(PREDICTIONS_SQL, params).fetchall()
        rates = conn.execute(PICK_RATES_SQL, {"version": MODEL_VERSION, **rules}).fetchall()
        weeks = conn.execute(PREDICTION_WEEKS_SQL, {"league": "cfb"}).fetchall()
        current = conn.execute(f"WITH {CURRENT_WEEK_CTE} SELECT season, week, season_type FROM current_week",
                               {"league": "cfb"}).fetchone()
        moves = line_moves(conn)
    week_nav = make_week_nav(games, weeks, current, season, week, season_type)
    pick_rates = {r["tier"]: r for r in rates}      # e.g. {"play": {...}, "pass": {...}}
    add_college_picks(request, games, rules)
    return templates.TemplateResponse(
        request,
        "predictions.html",
        {"games": games, "pick_rates": pick_rates, "version": MODEL_VERSION, "active": "predictions",
         "week_nav": week_nav, "league": "cfb", "bettable_books": rules["bettable_books"], "rules": rules,
         "moves": moves, "cfp_open": cfp_open(week_nav, viewer_tz(request))},
    )


def nfl_predictions_page(request, season, week, season_type):
    """NFL tab of the predictions page: our line and total beside the nflverse line, paper picks only."""
    params = {"version": NFL_MODEL_VERSION, "season": season, "week": week, "season_type": season_type}
    rules = app_settings.get_all()
    with connect() as conn:
        conn.row_factory = dict_row
        games = conn.execute(NFL_PREDICTIONS_SQL, params).fetchall()
        weeks = conn.execute(PREDICTION_WEEKS_SQL, {"league": "nfl"}).fetchall()
        current = conn.execute(NFL_CURRENT_WEEK_SQL).fetchone()
        rates = conn.execute(NFL_PICK_RATES_SQL, {"version": NFL_MODEL_VERSION, **rules}).fetchall()
        moves = line_moves(conn)
    for g in games:
        g["local_start"] = g["start_time"].astimezone(viewer_tz(request))
        # Same pick as the worker records (picks.record_picks): make_pick() with no opener, so no Caution tier
        # for the NFL. Started games with a saved pick show that pick and its official result instead.
        if g["started"] and g["rec_tier"] is not None:
            g["pick"] = recorded_pick(g)
        elif g["spread"] is not None:
            g["pick"] = make_pick({**g, "open_spread": None}, rules)
        else:
            g["pick"] = make_pick({}, rules)        # no prediction yet: an empty pick
    return templates.TemplateResponse(
        request,
        "nfl_predictions.html",
        {"games": games, "version": NFL_MODEL_VERSION, "active": "predictions", "league": "nfl",
         "bettable_books": rules["bettable_books"], "rules": rules,
         "pick_rates": {r["tier"]: r for r in rates}, "moves": moves,
         "week_nav": make_week_nav(games, weeks, current, season, week, season_type)},
    )


def nba_predictions_page(request, day, league="nba"):
    """NBA tab of the predictions page: nba-v1's line and total for one game day beside ESPN's line at the 06:00 MT
    bet time and now.  Paper only: no tiers, no bet button (model-tests.md 13.6-13.7).  league='cbb': the same for
    college basketball (cbb-v1, paper only, model-tests.md section 15), with Top 25 / conference / My teams filters."""
    version = CBB_MODEL_VERSION if league == "cbb" else NBA_MODEL_VERSION
    params = {"league": league, "version": version}
    try:
        chosen = datetime.strptime(day, "%Y-%m-%d").date() if day else None
    except ValueError:
        chosen = None
    with connect() as conn:
        conn.row_factory = dict_row
        days = [r["day"] for r in conn.execute(NBA_PREDICTION_DAYS_SQL, params).fetchall()]
        current = conn.execute(NBA_CURRENT_DAY_SQL, params).fetchone()
        today = current["day"] if current else (days[-1] if days else datetime.now(LOCAL_TZ).date())
        shown = chosen or today
        games = conn.execute(NBA_PREDICTIONS_SQL, {**params, "day": shown}).fetchall()
    tz = viewer_tz(request)
    for g in games:
        g["local_start"] = g["start_time"].astimezone(tz)
        g["lean"] = nba_lean(g)
    earlier = [d for d in days if d < shown]
    later = [d for d in days if d > shown]
    nav = {"days": days, "shown": shown, "today": today, "is_today": shown == today,
           "prev": earlier[-1] if earlier else None, "next": later[0] if later else None}
    if league == "cbb":
        conferences = sorted(set(CBB_CONFERENCES.values()), key=str.lower)
        return templates.TemplateResponse(
            request,
            "cbb_predictions.html",
            {"games": games, "version": version, "active": "predictions", "league": "cbb", "nav": nav,
             "conferences": conferences},
        )
    return templates.TemplateResponse(
        request,
        "nba_predictions.html",
        {"games": games, "version": version, "active": "predictions", "league": "nba", "nav": nav},
    )


def nba_lean(g):
    """Our side against ESPN's line at the bet time (the paper record), and its grade once the game is final.
    Uses the paper number made before the bet time when there is one, else the live prediction (not yet recorded).
    Spreads are home-side numbers: we lean home when our number is below the line (home more favoured)."""
    ours = g["paper_spread"] if g["paper_spread"] is not None else g["spread"]
    line = g["bet_spread"] if g["bet_spread"] is not None else g["now_spread"]
    if ours is None or line is None:
        return None
    gap = float(line) - float(ours)              # > 0: we like the home team more than the line does
    lean = {"side": "home" if gap > 0 else "away", "gap": abs(gap), "line": line,
            "recorded": g["paper_spread"] is not None and g["bet_spread"] is not None and g["past_bet_time"],
            "outcome": None}
    if abs(gap) < 0.05:
        lean["side"] = None
    final = g["completed"] and g["home_score"] is not None and g["away_score"] is not None
    if final and lean["side"] and lean["recorded"]:
        cover = (g["home_score"] - g["away_score"]) + float(line)        # > 0: home covered
        if cover == 0:
            lean["outcome"] = "push"
        else:
            lean["outcome"] = "win" if (cover > 0) == (lean["side"] == "home") else "loss"
    return lean


@app.get("/models")
def models_page(request: Request, league: str = "cfb"):
    """Plain-words summary of every model and challenger per league (the text lives in models.html). Text only, no
    records. `running` = the versions the code produces today, so the page can flag one it doesn't describe yet."""
    league = pick_score_league(league)
    running = {
        "cfb": paper.all_versions() + paper.LATE_VERSIONS,
        "nfl": paper.versions_for("nfl"),
        "nba": [NBA_MODEL_VERSION],
        "cbb": [CBB_MODEL_VERSION],
    }
    return templates.TemplateResponse(
        request, "models.html", {"active": "models", "league": league, "running": running[league]}
    )


@app.get("/bowls")
def bowls_page(request: Request, season: int | None = None):
    """CFP bracket and bowl games with our lines and picks (college). ?season=2027 for another season."""
    if season is None:
        today = datetime.now()
        season = today.year if today.month >= 8 else today.year - 1    # January bowls belong to last fall
    rules = app_settings.get_all()
    params = {"version": MODEL_VERSION, "season": season, "week": 1, "season_type": "postseason"}
    with connect() as conn:
        conn.row_factory = dict_row
        games = conn.execute(PREDICTIONS_SQL, params).fetchall()
        rates = conn.execute(PICK_RATES_SQL, {"version": MODEL_VERSION, **rules}).fetchall()
    add_college_picks(request, games, rules)
    rounds = [[], [], [], []]
    bowls = []
    for g in games:
        r = cfp_round(g["game_notes"]) if g["is_cfp"] else None
        if r is None:
            bowls.append(g)
        else:
            rounds[r].append(g)
    return templates.TemplateResponse(
        request,
        "bowls.html",
        {"season": season, "rounds": rounds, "bowls": bowls, "cfp_slots": cfp_slots(season, viewer_tz(request)), "version": MODEL_VERSION,
         "pick_rates": {r["tier"]: r for r in rates}, "rules": rules, "active": "predictions"},
    )


def grade(value, line):
    """'W' if value is above line, 'L' if below, 'P' on a push; None when either is missing."""
    if value is None or line is None:
        return None
    if value > line:
        return "W"
    if value < line:
        return "L"
    return "P"


def add_team_side(g, tz):
    """Fill in one TEAM_GAMES_SQL row from the team's side: score, result, both lines as the team's
    number (-3 = the team favored by 3), and how the market and our line did.
    Spreads in the DB are home-side numbers (-7 = home by 7), so the away team's number is the opposite."""
    g["local_start"] = g["start_time"].astimezone(tz)
    sign = 1 if g["is_home"] else -1

    # Score from the team's side: final from games, or the live score while it's being played
    if g["completed"] and g["home_points"] is not None:
        home, away = g["home_points"], g["away_points"]
    elif g["state"] == "in":
        home, away = g["live_home_score"], g["live_away_score"]
    else:
        home, away = None, None
    g["us"] = home if g["is_home"] else away
    g["them"] = away if g["is_home"] else home
    final = g["completed"] and home is not None
    g["final"] = final

    g["team_market"] = float(g["market_spread"]) * sign if g["market_spread"] is not None else None
    g["team_open"] = float(g["open_spread"]) * sign if g["open_spread"] is not None else None
    g["team_ours"] = float(g["our_spread"]) * sign if g["our_spread"] is not None else None

    g["result"] = g["ats"] = g["our_side"] = g["our_side_result"] = None
    g["our_miss"] = g["market_miss"] = g["total_side"] = g["total_result"] = None
    if final:
        margin = g["us"] - g["them"]
        g["result"] = grade(margin, 0).replace("P", "T")
        g["ats"] = grade(margin + g["team_market"], 0) if g["team_market"] is not None else None
        if g["team_market"] is not None:
            g["market_miss"] = abs(margin + g["team_market"])
        if g["team_ours"] is not None:
            g["our_miss"] = abs(margin + g["team_ours"])
        # Our side against the market: the team if our number for it is lower (more favored) than the market's
        if g["team_ours"] is not None and g["team_market"] is not None and g["team_ours"] != g["team_market"]:
            g["our_side"] = "team" if g["team_ours"] < g["team_market"] else "opponent"
            team_ats = g["ats"]
            g["our_side_result"] = team_ats if g["our_side"] == "team" else {"W": "L", "L": "W", "P": "P"}[team_ats]
        # Our O/U side against the market total
        if g["our_total"] is not None and g["market_total"] is not None and g["our_total"] != g["market_total"]:
            g["total_side"] = "over" if g["our_total"] > g["market_total"] else "under"
            total_result = grade(home + away, float(g["market_total"]))
            if g["total_side"] == "under" and total_result != "P":
                total_result = "W" if total_result == "L" else "L"
            g["total_result"] = total_result
    return g


def drive_summary(games):
    """Season drive stats for the team page (college, from team_game_drives): averages per game.
    Possession times come only from games whose drive times add up (dr_time_ok); 'last 3' = the latest 3 such games."""
    def mean(values):
        values = [float(v) for v in values if v is not None]
        return sum(values) / len(values) if values else None

    with_drives = [g for g in games if g["dr_tao"] is not None]
    timed = [g for g in with_drives if g["dr_time_ok"]]
    last3 = timed[-3:]                  # games come in kickoff order
    return {
        "drive_games": len(with_drives),
        "timed_games": len(timed),
        "possession": mean(g["dr_possession_s"] for g in timed),
        "defense_time": mean(g["dr_defense_s"] for g in timed),
        "possession_last3": mean(g["dr_possession_s"] for g in last3) if len(last3) == 3 else None,
        "defense_last3": mean(g["dr_defense_s"] for g in last3) if len(last3) == 3 else None,
        "tao": mean(g["dr_tao"] for g in with_drives),
        "forced_tao": mean(g["dr_forced_tao"] for g in with_drives),
        "giveaways": sum(g["dr_giveaways"] for g in with_drives),
        "takeaways": sum(g["dr_takeaways"] for g in with_drives),
        "pts_off_ga": sum(g["dr_pts_off_ga"] for g in with_drives),
        "pts_off_ta": sum(g["dr_pts_off_ta"] or 0 for g in with_drives),
        "opp_start": mean(g["dr_opp_start"] for g in with_drives),
    }


def chart_points(values, labels, tones, lo, hi):
    """Positions for a small chart drawn behind a team-page card, in a 100 x 30 box (x 4..96, y 27 = lo, 3 = hi).
    tones: 'good' / 'bad' / None per point (green / red / gray).  None for fewer than 3 points: not a trend."""
    if len(values) < 3:
        return None
    last = len(values) - 1
    return [
        {"x": round(4 + 92 * i / last, 2), "y": round(27 - 24 * (v - lo) / (hi - lo), 2), "label": label, "tone": tone}
        for i, (v, label, tone) in enumerate(zip(values, labels, tones))
    ]


def tone(value):
    """'good' above 0, 'bad' below, None at 0: the colour of a chart point."""
    return "good" if value > 0 else ("bad" if value < 0 else None)


def team_charts(games):
    """The four card charts on the team page, from games already loaded (kickoff order, played games only):
    possession per game (centred on 30:00), running turnover margin (centred on 0), three-and-outs per game (bars),
    and the W/L record (dots).  Every point carries a label for its hover tooltip."""
    def clock(s):
        s = round(float(s))
        return f"{s // 60}:{s % 60:02d}"

    def game_name(g):
        when = "Bowl" if g["season_type"] == "postseason" else f"Wk {g['week']}"
        where = "vs" if (g["is_home"] or g["neutral_site"]) else "@"
        return f"{when} {where} {g['opponent']}"

    played = [g for g in games if g["final"]]
    drives = [g for g in played if g["dr_tao"] is not None]
    timed = [g for g in drives if g["dr_time_ok"]]

    possession = [float(g["dr_possession_s"]) for g in timed]
    reach = max([abs(v - 1800) for v in possession] + [240]) + 60          # at least ±4 min, so small swings stay small
    margins, running = [], 0
    for g in drives:
        running += g["dr_takeaways"] - g["dr_giveaways"]
        margins.append(running)
    margin_reach = max([abs(m) for m in margins] + [2]) + 0.5
    tao = [g["dr_tao"] for g in drives]

    return {
        "possession": chart_points(
            possession,
            [f"{game_name(g)}: offense {clock(g['dr_possession_s'])}, defense {clock(g['dr_defense_s'])}" for g in timed],
            ["good" if v >= 1800 else "bad" for v in possession],           # held the ball 30+ minutes
            1800 - reach, 1800 + reach),
        "turnovers": chart_points(
            margins,
            [f"{game_name(g)}: {g['dr_takeaways']} taken, {g['dr_giveaways']} given · season {m:+d}"
             for g, m in zip(drives, margins)],
            [tone(m) for m in margins],
            -margin_reach, margin_reach),
        "three_and_outs": chart_points(
            tao,
            [f"{game_name(g)}: {g['dr_tao']} three-and-outs (forced {g['dr_forced_tao']})" for g in drives],
            [tone(g["dr_forced_tao"] - g["dr_tao"]) for g in drives],     # forced more than it had = good
            0, max(tao + [3]) + 0.5),
        "record": [{"result": g["result"], "label": f"{game_name(g)}: {g['result']} {g['us']}–{g['them']}"}
                   for g in played] if len(played) >= 3 else None,
    }


def add_team_qbs(games, qb_rows):
    """College team page: each game's main passer (most passes) and anyone else with 5+ passes, from TEAM_QBS_SQL.
    The season's usual QB = the passer who led the most games (ties: the earliest); games led by anyone else get
    qb_change.  Returns the usual QB's name (None without play-by-play)."""
    by_game = {}
    for r in qb_rows:
        by_game.setdefault(r["game_id"], []).append(r)
    leaders = [by_game[g["game_id"]][0]["passer"] for g in games if g["game_id"] in by_game]
    usual = Counter(leaders).most_common(1)[0][0] if leaders else None
    for g in games:
        qbs = by_game.get(g["game_id"], [])
        g["qb"] = qbs[0]["passer"] if qbs else None
        g["qb_others"] = [q["passer"] for q in qbs[1:] if q["passes"] >= 5]
        g["qb_change"] = g["qb"] is not None and g["qb"] != usual
    return usual


def team_summary(games):
    """Season totals for the team page: record, cover record vs the market, our side's record, average misses."""
    def count(key, value):
        return sum(1 for g in games if g[key] == value)

    both = [g for g in games if g["our_miss"] is not None and g["market_miss"] is not None]
    drives = drive_summary(games)
    return {
        **drives,
        "wins": count("result", "W"), "losses": count("result", "L"), "ties": count("result", "T"),
        "ats_w": count("ats", "W"), "ats_l": count("ats", "L"), "ats_p": count("ats", "P"),
        "side_w": count("our_side_result", "W"), "side_l": count("our_side_result", "L"),
        "side_p": count("our_side_result", "P"),
        "tot_w": count("total_result", "W"), "tot_l": count("total_result", "L"),
        "compared": len(both),
        "our_miss": sum(g["our_miss"] for g in both) / len(both) if both else None,
        "market_miss": sum(g["market_miss"] for g in both) / len(both) if both else None,
        "backtest_games": sum(1 for g in games if g["is_backtest"]),
        "live_games": sum(1 for g in games if g["is_backtest"] is False),
    }


@app.get("/game/{game_id}")
def game_page(request: Request, game_id: int):
    """Everything we store about one game on one page."""
    with connect() as conn:
        conn.row_factory = dict_row
        game = conn.execute(GAME_SQL, {"game_id": game_id}).fetchone()
        if game is None:
            raise HTTPException(status_code=404, detail="No such game")
        version = MODEL_VERSIONS.get(game["league"])
        basketball = game["league"] in ("nba", "cbb")       # paper models: no pick_log, ESPN's logged line
        params = {"game_id": game_id, "version": version}
        history = conn.execute(GAME_LINE_HISTORY_SQL, params).fetchall()
        ours_sql = GAME_NBA_OURS_SQL if basketball else GAME_PICKS_SQL
        ours = conn.execute(ours_sql, params).fetchall()
        books = conn.execute(GAME_BOOKS_SQL, params).fetchall()
        espn_lines = []
        if basketball:                       # no Odds API snapshots for basketball: ESPN's logged line instead
            espn_lines = conn.execute(GAME_ESPN_LINES_SQL, params).fetchall()
        halves = []
        if game["league"] == "cfb":          # play-by-play is college football only
            halves = conn.execute(GAME_HALVES_SQL, params).fetchall()
        weather, nfl_qbs, injuries, drive_form = [], [], [], []
        if game["league"] in ("cfb", "nfl"):        # football only: no weather or drives for basketball
            weather = conn.execute(GAME_WEATHER_SQL, params).fetchall()
            drive_form = conn.execute(DRIVE_FORM_SQL, {"game_ids": [game_id]}).fetchall()
        if game["league"] == "nfl":
            nfl_qbs = conn.execute(GAME_NFL_QBS_SQL, params).fetchall()
            injuries = conn.execute(NFL_INJURIES_SQL, {"game_ids": [game_id]}).fetchall()
    game["local_start"] = game["start_time"].astimezone(viewer_tz(request))
    add_my_bets([game], request.state.user["id"])
    return templates.TemplateResponse(
        request, "game.html",
        {"active": "", "game": game, "league": game["league"],
         "history": history, "ours": ours, "books": books, "espn_lines": espn_lines, "halves": halves,
         "weather": weather, "nfl_qbs": nfl_qbs, "injuries": injuries, "drive_form": drive_form,
         "version": version},
    )


@app.get("/team")
def team_page(request: Request, name: str, league: str = "cfb", season: int | None = None):
    """One team's games for a season: final score, market line (open -> close), our line, and how each did."""
    league = league if league in SCORE_LEAGUES else "cfb"       # pick_league() knows only cfb / nfl
    version = MODEL_VERSIONS.get(league)
    with connect() as conn:
        conn.row_factory = dict_row
        team = conn.execute(
            "SELECT id, school, espn_id, conference, classification FROM teams WHERE league = %s AND school = %s",
            (league, name),
        ).fetchone()
        if team is None:
            raise HTTPException(status_code=404, detail="No such team")
        sibling = None
        other_league = {"cfb": "cbb", "cbb": "cfb"}.get(league)
        if other_league and team["espn_id"] is not None:
            row = conn.execute(
                SIBLING_TEAM_SQL, {"league": other_league, "espn_id": team["espn_id"]}
            ).fetchone()
            if row:
                sibling = row["school"]
        seasons = [r["season"] for r in conn.execute(
            TEAM_SEASONS_SQL, {"league": league, "team_id": team["id"]}).fetchall()]
        if season not in seasons:
            season = seasons[0] if seasons else None
        games = []
        qb_rows = []
        if season is not None:
            games = conn.execute(
                TEAM_GAMES_SQL,
                {"league": league, "season": season, "team_id": team["id"], "version": version},
            ).fetchall()
            if league == "cfb" and games:            # play-by-play is college football only
                qb_rows = conn.execute(
                    TEAM_QBS_SQL, {"team_id": team["id"], "game_ids": [g["game_id"] for g in games]}
                ).fetchall()
    games = [add_team_side(g, viewer_tz(request)) for g in games]
    usual_qb = add_team_qbs(games, qb_rows) if league == "cfb" else None
    return templates.TemplateResponse(
        request,
        "team.html",
        {"team": team, "league": league, "season": season, "seasons": seasons, "games": games,
         "summary": team_summary(games), "charts": team_charts(games), "version": version, "sibling": sibling,
         "usual_qb": usual_qb, "active": "predictions"},
    )


@app.get("/backtest")
def backtest_page(request: Request, league: str = "cfb", version: str | None = None):
    """How the model would have done, walk-forward, vs. the market (?league=nfl for the NFL)."""
    if league == "nba":
        return templates.TemplateResponse(
            request,
            "backtest.html",
            {
                "overall": nba_backtest_summary("all", include_no_crowd=False),
                "seasons": nba_backtest_summary("season", include_no_crowd=True),
                "weeks": nba_backtest_summary("weeks", include_no_crowd=False),
                "version": NBA_MODEL_VERSION,
                "active": "backtest",
                "league": "nba",
            },
        )
    league = pick_league(league)
    live_version = NFL_MODEL_VERSION if league == "nfl" else MODEL_VERSION
    with connect() as conn:
        rows = conn.execute(BACKTEST_VERSIONS_SQL, {"league": league}).fetchall()
    versions = [r[0] for r in rows]
    if version not in versions:          # missing or unknown -> the live model
        version = live_version
    compare = []                         # one summary row per version, for the side-by-side table
    for v in versions:
        summary = backtest_summary("all", include_2020=False, version=v)
        if summary:
            compare.append({"version": v, **summary[0]})
    return templates.TemplateResponse(
        request,
        "backtest.html",
        {
            "overall": backtest_summary("all", include_2020=False, version=version),
            "seasons": backtest_summary("season", include_2020=True, version=version),
            "weeks": backtest_summary("weeks", include_2020=False, version=version),
            "version": version,
            "live_version": live_version,
            "versions": versions,
            "compare": compare,
            "active": "backtest",
            "league": league,
        },
    )


@app.get("/results")
def results_page(request: Request, league: str = "cfb", season: int | None = None,
                 week: int | None = None, season_type: str = "regular"):
    """Our picks, saved before kickoff and graded at the best price we could get (?league=nfl for the NFL).
    ?season=2026&week=13 shows one week; without them, every week."""
    if league in ("nba", "cbb"):
        return nba_results_page(request, season, week, league)
    league = pick_league(league)
    version = NFL_MODEL_VERSION if league == "nfl" else MODEL_VERSION
    if season_type not in ("regular", "postseason"):
        season_type = "regular"
    with connect() as conn:
        conn.row_factory = dict_row
        weeks = conn.execute(RESULTS_WEEKS_SQL, {"version": version}).fetchall()
        chosen = None
        game_ids = None                     # None = every week
        if season is not None and week is not None:
            chosen = (season, week, season_type)
            week_params = {"league": league, "season": season, "week": week,
                           "season_type": season_type}
            game_ids = [r["id"] for r in conn.execute(WEEK_GAME_IDS_SQL, week_params).fetchall()]
        picks = {"version": version, "game_ids": game_ids}
        # College, all weeks: the record tables are the regular season + CFP (rule 5C, model-tests §11.9);
        # bowls get their own row
        record_picks, bowl_picks = picks, None
        if league == "cfb" and game_ids is None:
            def ids(bowls):
                rows = conn.execute(BOWL_GAME_IDS_SQL, {"league": league, "bowls": bowls})
                return [r["game_id"] for r in rows.fetchall()]
            record_picks = {"version": version, "game_ids": ids(False)}
            bowl_picks = {"version": version, "game_ids": ids(True)}
        summary = conn.execute(RESULTS_SUMMARY_SQL, record_picks).fetchall()
        bettable = conn.execute(BETTABLE_SUMMARY_SQL, record_picks).fetchall()
        if league == "cfb":
            # Bovada's opening line exists only for college
            summary += conn.execute(OPEN_RESULTS_SQL, record_picks).fetchall()
        bowls = bowls_bettable = None
        if bowl_picks is not None:
            bowls = conn.execute(RESULTS_SUMMARY_SQL, bowl_picks).fetchall()
            bowls += conn.execute(OPEN_RESULTS_SQL, bowl_picks).fetchall()
            bowls_bettable = conn.execute(BETTABLE_SUMMARY_SQL, bowl_picks).fetchall()
        # College: the same record for each Power 4 matchup group
        matchups = []
        if league == "cfb":
            on_screen = set(record_picks["game_ids"] or [])
            groups = {2: [], 1: [], 0: []}
            rows = conn.execute(MATCHUP_GAME_IDS_SQL,
                                {"p4": P4_CONFERENCES, "p4_independents": P4_INDEPENDENTS}).fetchall()
            for row in rows:
                if row["game_id"] in on_screen:
                    groups[row["p4_teams"]].append(row["game_id"])
            for count, label in [(2, "Power 4 vs Power 4"), (1, "Power 4 vs non-Power 4"),
                                 (0, "Non-Power 4 vs non-Power 4")]:
                group_picks = {"version": version, "game_ids": groups[count]}
                group_rows = conn.execute(RESULTS_SUMMARY_SQL, group_picks).fetchall()
                group_rows += conn.execute(OPEN_RESULTS_SQL, group_picks).fetchall()
                matchups.append({"label": label, "summary": group_rows})
        recent = conn.execute(RECENT_PICKS_SQL, picks).fetchall()
        shopping = conn.execute(SHOPPING_SQL, picks).fetchall()
        rule_changes = conn.execute(RULE_CHANGES_SQL,
                                    {"keys": sorted(app_settings.RULE_KEYS | app_settings.LOGGED_RULES)}).fetchall()
        params = {"league": league, "me": request.state.user["id"], "game_ids": game_ids}
        bettors = conn.execute(RESULTS_BETTORS_SQL, params).fetchall()
        bets = conn.execute(RESULTS_BETS_SQL, params).fetchall()
        parlay_bettors = conn.execute(RESULTS_PARLAY_BETTORS_SQL, params).fetchall()
        parlays = conn.execute(RESULTS_PARLAYS_SQL, params).fetchall()
        legs = conn.execute(
            PARLAY_LEGS_SQL, {"parlay_ids": [p["id"] for p in parlays]}
        ).fetchall()
    for r in recent:
        r["local_start"] = r["start_time"].astimezone(viewer_tz(request))
    for b in bets:
        b["local_start"] = b["start_time"].astimezone(viewer_tz(request))
    attach_parlay_legs(parlays, legs, viewer_tz(request))
    return templates.TemplateResponse(
        request,
        "results.html",
        {"summary": summary, "recent": recent, "shopping": shopping, "version": version,
         "active": "results", "league": league,
         "rules": app_settings.get_all(), "rule_changes": rule_changes,
         "bettors": bettors, "bets": bets, "bettable": bettable,
         "parlay_bettors": parlay_bettors, "parlays": parlays,
         "bowls": bowls, "bowls_bettable": bowls_bettable,
         "weeks": weeks, "chosen": chosen,
         "matchups": matchups},
    )


def basketball_sql(sql, league):
    """The NBA Results queries read view nba_pick_results; college basketball's twin is cbb_pick_results (061)."""
    return sql if league == "nba" else sql.replace("nba_pick_results", "cbb_pick_results")


def nba_results_page(request, season, week, league="nba"):
    """NBA tab of the Results page: nba-v1's paper leans graded at the 6 AM line ('first') and at the close ('last').
    ?season=2027&week=7 shows one week; without them, every week.  league='cbb': the same for cbb-v1 (college
    basketball weeks are Monday-Sunday too; postseason games sit in their own weeks, not in the picker yet)."""
    version = CBB_MODEL_VERSION if league == "cbb" else NBA_MODEL_VERSION
    with connect() as conn:
        conn.row_factory = dict_row
        weeks = conn.execute(basketball_sql(NBA_RESULTS_WEEKS_SQL, league)).fetchall()
        chosen = None
        game_ids = None             # None = every week
        if season is not None and week is not None:
            chosen = (season, week, "regular")
            week_params = {"league": league, "season": season, "week": week, "season_type": "regular"}
            game_ids = [r["id"] for r in conn.execute(WEEK_GAME_IDS_SQL, week_params).fetchall()]
        summary = conn.execute(basketball_sql(NBA_RESULTS_SUMMARY_SQL, league), {"game_ids": game_ids}).fetchall()
        recent = conn.execute(basketball_sql(NBA_RECENT_PICKS_SQL, league), {"game_ids": game_ids}).fetchall()
    for r in recent:
        r["local_start"] = r["start_time"].astimezone(viewer_tz(request))
    return templates.TemplateResponse(
        request,
        "nba_results.html",
        {"summary": summary, "recent": recent, "weeks": weeks, "chosen": chosen,
         "version": version, "active": "results", "league": league},
    )


@app.get("/bets")
def bets_page(request: Request, user: str | None = None, league: str | None = None,
              season: int | None = None, week: int | None = None, season_type: str = "regular"):
    """Your bets and record.  ?user=name shows another user's record, if they share it."""
    me = request.state.user
    with connect() as conn:
        conn.row_factory = dict_row
        settings = conn.execute(
            "SELECT unit_size, share_bets FROM users WHERE id = %s", (me["id"],)
        ).fetchone()
        # Other users who share their record, for the "view" links
        sharing = conn.execute(
            """
            SELECT username, avatar FROM users
            WHERE share_bets AND active AND id <> %s
            ORDER BY lower(username)
            """,
            (me["id"],),
        ).fetchall()

        if user is None or user.lower() == me["username"].lower():
            owner = {"id": me["id"], "username": me["username"], "unit_size": settings["unit_size"],
                     "avatar": me["avatar"]}
        else:
            owner = conn.execute(
                """
                SELECT id, username, unit_size, avatar FROM users
                WHERE lower(username) = lower(%s) AND share_bets AND active
                """,
                (user,),
            ).fetchone()
            if owner is None:
                raise HTTPException(status_code=404, detail="No shared record for that user.")

        weeks = conn.execute(BET_WEEKS_SQL, {"user_id": owner["id"]}).fetchall()
        chosen = None
        game_ids = None                     # None = every week
        if league is not None and season is not None and week is not None:
            league = pick_league(league)
            if season_type not in ("regular", "postseason"):
                season_type = "regular"
            chosen = (league, season, week, season_type)
            week_params = {"league": league, "season": season, "week": week,
                           "season_type": season_type}
            game_ids = [r["id"] for r in conn.execute(WEEK_GAME_IDS_SQL, week_params).fetchall()]
        params = {"user_id": owner["id"], "game_ids": game_ids}
        summary = conn.execute(BET_SUMMARY_SQL, params).fetchall()
        bets = conn.execute(BETS_SQL, params).fetchall()
        parlays = conn.execute(PARLAYS_SQL, params).fetchall()
        legs = conn.execute(
            PARLAY_LEGS_SQL, {"parlay_ids": [p["id"] for p in parlays]}
        ).fetchall()

    for b in bets:
        b["local_start"] = b["start_time"].astimezone(viewer_tz(request))
    attach_parlay_legs(parlays, legs, viewer_tz(request))
    return templates.TemplateResponse(
        request,
        "bets.html",
        {"owner": owner, "is_me": owner["id"] == me["id"], "settings": settings,
         "sharing": sharing, "summary": summary, "bets": bets, "active": "bets",
         "weeks": weeks, "chosen": chosen, "parlays": parlays},
    )


@app.get("/overrides")
def overrides_page(request: Request, game_id: int | None = None, league: str = "cfb", view: str = "games"):
    """Add or remove manual adjustments for this week's games (?league=nfl for the NFL).
    &view=qbs (NFL): every team's QBs with the model's QB values (cfb/nfl_qbs.py depth_chart)."""
    league = pick_league(league)
    if league == "nfl" and view == "qbs":
        with connect() as conn:
            conn.row_factory = dict_row
            current = conn.execute(NFL_CURRENT_WEEK_SQL).fetchone()
        chart = []
        if current:
            chart = nfl_depth_chart(current["season"], current["week"], current["season_type"])
            for team in chart:
                if team["game"]:
                    team["game"]["local_start"] = team["game"]["start_time"].astimezone(viewer_tz(request))
        return templates.TemplateResponse(
            request,
            "overrides.html",
            {"active": "overrides", "league": league, "view": "qbs", "chart": chart, "qb_week": current,
             "games": [], "overrides": [], "selected_game": None, "injury_games": [], "injuries": []},
        )
    injury_games, injuries, availability = [], [], []
    with connect() as conn:
        conn.row_factory = dict_row
        games = conn.execute(OVERRIDE_GAMES_SQL, {"league": league}).fetchall()
        overrides = conn.execute(ACTIVE_OVERRIDES_SQL, {"league": league}).fetchall()
        coach_changes, coach_games, coach_season = [], [], None
        if league == "cfb":
            today = datetime.now()
            coach_season = today.year if today.month >= 8 else today.year - 1
            coach_changes = conn.execute(COACH_CHANGES_SQL, {"season": coach_season}).fetchall()
            coach_games = conn.execute(COACH_GAMES_SQL, {"season": coach_season}).fetchall()
        if league == "nfl":                                             # new: injury panel
            params = {"version": NFL_MODEL_VERSION, "season": None, "week": None, "season_type": None}
            injury_games = [g for g in conn.execute(NFL_PREDICTIONS_SQL, params).fetchall()
                            if not g["started"]]
            injuries = conn.execute(
                NFL_INJURIES_SQL, {"game_ids": [g["game_id"] for g in injury_games]}
            ).fetchall()
            # Suggested points when the model's starting QB is listed Out, Doubtful or Questionable (rare: ~1 s each);
            # for Questionable also the expected value: chance he sits (position x final practice status) x points
            for p in injuries:
                if p["is_model_starter"] and p["report_status"] in ("Out", "Doubtful", "Questionable"):
                    game = next(g for g in injury_games if g["game_id"] == p["game_id"])
                    s = nfl_qb_out_suggestion(p["game_id"], p["team_id"],
                                              game["view_season"], game["view_week"])
                    if s and s["backup_id"]:
                        row = conn.execute("SELECT qb_name FROM nfl_starters WHERE qb_id = %s LIMIT 1",
                                           (s["backup_id"],)).fetchone()
                        s["backup_name"] = row["qb_name"] if row else "his backup"
                    if s and p["report_status"] == "Questionable":
                        s["sit_chance"] = nfl_p_sit("QB", NFL_PRACTICE.get(p["practice_status"]))
                        s["expected"] = round(s["sit_chance"] * s["points"] * 2) / 2
                    p["suggestion"] = s
    if injury_games:                    # own connection: the page still works before 040 is applied
        try:
            with connect() as conn:
                conn.row_factory = dict_row
                availability = conn.execute(
                    NFL_AVAILABILITY_SQL, {"game_ids": [g["game_id"] for g in injury_games]}).fetchall()
        except Exception as err:
            print(f"NFL availability not shown: {err!r}")
    drive_form = []
    if games:                           # own connection: a problem here never breaks the overrides form
        try:
            with connect() as conn:
                conn.row_factory = dict_row
                drive_form = conn.execute(
                    DRIVE_FORM_SQL, {"game_ids": [g["game_id"] for g in games]}).fetchall()
        except Exception as err:
            print(f"Drive form not shown: {err!r}")
    for row in games + overrides + injury_games:                       # changed: + injury_games
        row["local_start"] = row["start_time"].astimezone(viewer_tz(request))
    for c in coach_changes:
        c["local_changed"] = c["changed_at"].astimezone(viewer_tz(request))
    return templates.TemplateResponse(
        request,
        "overrides.html",
        {"games": games, "overrides": overrides, "selected_game": game_id,
         "active": "overrides", "league": league, "view": "games",
         "injury_games": injury_games, "injuries": injuries, "availability": availability,
         "drive_form": drive_form, "coach_changes": coach_changes, "coach_games": coach_games,
         "coach_season": coach_season},
    )


@app.post("/api/bets")
def add_bet(request: Request, bet: BetIn):
    """Save one bet for the logged-in user."""
    if bet.side not in BET_SIDES[bet.bet_type]:
        raise HTTPException(status_code=400, detail="That side doesn't go with that bet type.")
    if (bet.line is None) != (bet.bet_type == "moneyline"):
        raise HTTPException(status_code=400, detail="Spreads and totals need a line; moneylines don't.")
    if -100 < bet.price < 100:
        raise HTTPException(status_code=400, detail="Price must be American odds, like -110 or +150.")

    params = bet.model_dump()
    params["user_id"] = request.state.user["id"]
    params["book"] = params["book"].strip()
    params["note"] = params["note"].strip() or None
    with connect() as conn:
        added = conn.execute(
            """
            INSERT INTO bets (user_id, game_id, bet_type, side, line, price, book, stake, note)
            SELECT %(user_id)s, %(game_id)s, %(bet_type)s, %(side)s, %(line)s, %(price)s,
                   %(book)s, %(stake)s, %(note)s
            WHERE EXISTS (SELECT 1 FROM games WHERE id = %(game_id)s)
            RETURNING id
            """,
            params,
        ).fetchone()
    if added is None:
        raise HTTPException(status_code=404, detail="No such game.")
    return {"id": added[0]}


@app.post("/api/bets/{bet_id}/remove")
def remove_bet(request: Request, bet_id: int):
    """Remove one of your own bets before its game kicks off (the row is kept for history)."""
    with connect() as conn:
        removed = conn.execute(
            """
            UPDATE bets b
            SET removed_at = now()
            FROM games g
            WHERE b.id = %(bet_id)s
              AND b.user_id = %(user_id)s
              AND b.removed_at IS NULL
              AND g.id = b.game_id
              AND g.start_time > now()
            """,
            {"bet_id": bet_id, "user_id": request.state.user["id"]},
        ).rowcount
    if removed == 0:
        raise HTTPException(status_code=404, detail="No bet of yours that can still be removed.")
    return {"removed": bet_id}


@app.post("/api/parlays")
def add_parlay(request: Request, parlay: ParlayIn):
    """Save one parlay (the ticket and its legs) for the logged-in user."""
    for leg in parlay.legs:
        check_bet(leg.bet_type, leg.side, leg.line, leg.price)
    if -100 < parlay.price < 100:
        raise HTTPException(status_code=400, detail="Price must be American odds, like +264.")
    keys = [(leg.game_id, leg.bet_type) for leg in parlay.legs]
    if len(set(keys)) < len(keys):
        raise HTTPException(status_code=400, detail="The same game and bet type is on the slip twice.")

    game_ids = list({leg.game_id for leg in parlay.legs})
    with connect() as conn:
        found = conn.execute(
            "SELECT count(*) FROM games WHERE id = ANY(%(ids)s)", {"ids": game_ids}
        ).fetchone()[0]
        if found != len(game_ids):
            raise HTTPException(status_code=404, detail="One of those games doesn't exist.")

        parlay_id = conn.execute(
            """
            INSERT INTO parlays (user_id, price, book, stake, note)
            VALUES (%(user_id)s, %(price)s, %(book)s, %(stake)s, %(note)s)
            RETURNING id
            """,
            {"user_id": request.state.user["id"], "price": parlay.price, "book": parlay.book.strip(),
             "stake": parlay.stake, "note": parlay.note.strip() or None},
        ).fetchone()[0]

        for leg in parlay.legs:
            conn.execute(
                """
                INSERT INTO parlay_legs (parlay_id, game_id, bet_type, side, line, price)
                VALUES (%(parlay_id)s, %(game_id)s, %(bet_type)s, %(side)s, %(line)s, %(price)s)
                """,
                {"parlay_id": parlay_id, **leg.model_dump()},
            )
    return {"id": parlay_id}


@app.post("/api/parlays/{parlay_id}/remove")
def remove_parlay(request: Request, parlay_id: int):
    """Remove one of your own parlays before its first leg kicks off (the rows are kept for history)."""
    with connect() as conn:
        removed = conn.execute(
            """
            UPDATE parlays p
            SET removed_at = now()
            WHERE p.id = %(parlay_id)s
              AND p.user_id = %(user_id)s
              AND p.removed_at IS NULL
              AND NOT EXISTS (
                  SELECT 1
                  FROM parlay_legs l
                  JOIN games g ON g.id = l.game_id
                  WHERE l.parlay_id = p.id
                    AND g.start_time <= now()
              )
            """,
            {"parlay_id": parlay_id, "user_id": request.state.user["id"]},
        ).rowcount
    if removed == 0:
        raise HTTPException(status_code=404, detail="No parlay of yours that can still be removed.")
    return {"removed": parlay_id}


@app.post("/api/bets/settings")
def save_bet_settings(request: Request, form: BetSettingsIn):
    """Save your unit size and whether other users can see your record."""
    params = form.model_dump()
    params["user_id"] = request.state.user["id"]
    with connect() as conn:
        conn.execute(
            """
            UPDATE users
            SET unit_size = %(unit_size)s, share_bets = %(share_bets)s
            WHERE id = %(user_id)s
            """,
            params,
        )
    return {"saved": True}


@app.post("/api/favorites/{team_id}")
def set_favorite(request: Request, team_id: int, form: FavoriteIn):
    """Star or unstar a team for the logged-in user."""
    params = {"user_id": request.state.user["id"], "team_id": team_id}
    with connect() as conn:
        team = conn.execute("SELECT id FROM teams WHERE id = %(team_id)s", params).fetchone()
        if team is None:
            raise HTTPException(status_code=404, detail="No such team.")
        if form.favorite:
            conn.execute(
                """
                INSERT INTO favorite_teams (user_id, team_id)
                VALUES (%(user_id)s, %(team_id)s)
                ON CONFLICT DO NOTHING
                """,
                params,
            )
        else:
            conn.execute(
                "DELETE FROM favorite_teams WHERE user_id = %(user_id)s AND team_id = %(team_id)s",
                params,
            )
    return {"team_id": team_id, "favorite": form.favorite}


@app.post("/api/account/time-zone")
def save_time_zone(request: Request, form: TimeZoneIn):
    """Save the logged-in user's display time zone."""
    if form.time_zone not in TIME_ZONES:
        raise HTTPException(status_code=400, detail="Unknown time zone.")
    with connect() as conn:
        conn.execute(
            "UPDATE users SET time_zone = %(time_zone)s WHERE id = %(user_id)s",
            {"time_zone": form.time_zone, "user_id": request.state.user["id"]},
        )
    return {"time_zone": form.time_zone}

@app.post("/api/account/avatar")
def save_avatar(request: Request, form: AvatarIn):
    """Save the logged-in user's avatar (None clears it)."""
    if form.avatar is not None and form.avatar not in AVATARS:
        raise HTTPException(status_code=400, detail="Unknown avatar.")
    with connect() as conn:
        conn.execute(
            "UPDATE users SET avatar = %(avatar)s WHERE id = %(user_id)s",
            {"avatar": form.avatar, "user_id": request.state.user["id"]},
        )
    return {"avatar": form.avatar}


@app.post("/api/account/profile")
def save_profile(request: Request, form: ProfileIn):
    """Save your first name, last name, and email (blank = not given)."""
    params = {
        "first_name": form.first_name.strip() or None,
        "last_name": form.last_name.strip() or None,
        "email": clean_email(form.email),
        "user_id": request.state.user["id"],
    }
    try:
        with connect() as conn:
            conn.execute(
                """
                UPDATE users
                SET first_name = %(first_name)s, last_name = %(last_name)s, email = %(email)s
                WHERE id = %(user_id)s
                """,
                params,
            )
    except UniqueViolation:
        raise HTTPException(status_code=400, detail="Another account already uses that email.")
    return {"saved": True}


@app.post("/api/overrides")
def add_override(request: Request, override: OverrideIn):
    """Save one adjustment. The team must be playing in that game."""
    require_admin(request)
    params = override.model_dump()
    params["reason"] = params["reason"].strip()
    if not params["reason"]:
        raise HTTPException(status_code=400, detail="Please give a reason.")
    with connect() as conn:
        added = conn.execute(
            """
            INSERT INTO overrides (game_id, team_id, points, reason)
            SELECT %(game_id)s, %(team_id)s, %(points)s, %(reason)s
            WHERE EXISTS (
                SELECT 1 FROM games
                WHERE id = %(game_id)s AND %(team_id)s IN (home_id, away_id)
            )
            RETURNING id
            """,
            params,
        ).fetchone()
    if added is None:
        raise HTTPException(status_code=400, detail="That team isn't playing in that game.")
    return {"id": added[0]}


@app.post("/api/overrides/{override_id}/remove")
def remove_override(request: Request, override_id: int):
    """Switch an override off (kept in the table for history)."""
    require_admin(request)
    with connect() as conn:
        removed = conn.execute(
            "UPDATE overrides SET active = false WHERE id = %s AND active", (override_id,)
        ).rowcount
    if removed == 0:
        raise HTTPException(status_code=404, detail="No active override with that id.")
    return {"removed": override_id}


@app.get("/api/qb-suggestion")
def qb_suggestion(game_id: int, team_id: int):
    """Main QB for the team this season and a suggested adjustment if he's out."""
    with connect() as conn:
        row = conn.execute(
            "SELECT season FROM games WHERE id = %s AND %s IN (home_id, away_id)",
            (game_id, team_id),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="That team isn't playing in that game.")
    suggestion = qb_out_suggestion(team_id, row[0])
    if suggestion is None:
        raise HTTPException(status_code=404, detail="No passing data for that team this season yet.")
    return suggestion
