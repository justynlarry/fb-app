"""NBA history: past regular-season games and their betting lines (2026-12-02).

    docker compose exec -T worker python -m cfb.nba_history games 2008-2026
    docker compose exec -T worker python -m cfb.nba_history lines 2017-2022 2026
    docker compose exec -T worker python -m cfb.nba_history kaggle < reference/nba_2008-2026.csv

Seasons are named by their ending year (2025-26 = 2026), as ESPN and sportsdataverse do.

games:  the sportsdataverse schedule file for each season (free, one download per season, ESPN-derived, so the game
        ids are ESPN's, the same ids the live poller uses).  Regular season only (type STD: no All-Star game, no NBA
        Cup final, no play-in or playoffs yet).  Weeks are Monday to Sunday in Mountain time from each season's
        opening night, the live poller's rule (espn.schedule_week).  Teams are matched by ESPN id; the 30 current
        teams are already in `teams`, so names stay today's names ("New Orleans Pelicans" for the 2008 Hornets).
lines:  ESPN's game summary for each game (one request per game, short pause between them): the `pickcenter` lines,
        saved to `lines` as provider espn-<name>.  2017-18 to 2022-23 have consensus / TeamRankings (/ numberFire to
        ~2020): one untimed, close-ish number each.  2023-24 and 2024-25 have nothing.  2025-26 has DraftKings with
        open and close.  numberFire's "spread odds" are win probabilities, not prices, so only its lines and
        moneylines are kept.  Games that already have an espn-* line are skipped, so a stopped run can just be
        started again.
kaggle: the user's copy of Kaggle's "NBA Betting Data | October 2007 to June 2026" (reference/, git-ignored; licence
        and line source not stated on the file), on stdin.  One spread (unsigned + whos_favored), total and
        moneylines per game, provider 'kaggle'; matched to our games by home team, away team and date.

Evaluation only, like every line: never a model input.
"""

import csv
import io
import sys
import time
from datetime import date, datetime, timedelta

import httpx
import pyarrow.parquet as pq

from cfb.db import connect
from cfb.espn import MOUNTAIN, to_int, to_number

SCHEDULE_URL = ("https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"
                "espn_nba_schedules/nba_schedule_{season}.parquet")
SUMMARY_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary"
PAUSE = 0.4                         # seconds between ESPN summary requests
NO_ESPN_LINES = (2024, 2025)        # seasons whose summaries have no lines (checked 2026-12-02)

SCHEDULE_COLUMNS = ["id", "date", "season", "season_type", "type_abbreviation", "status_type_completed",
                    "neutral_site", "home_id", "home_display_name", "home_score",
                    "away_id", "away_display_name", "away_score"]


def parse_seasons(args):
    """'2008-2026' and '2026' -> a sorted list of seasons."""
    seasons = set()
    for arg in args:
        if "-" in arg:
            first, last = (int(x) for x in arg.split("-"))
            seasons.update(range(first, last + 1))
        else:
            seasons.add(int(arg))
    return sorted(seasons)


# ---------- games ----------

def load_games(season):
    """Add one season's regular-season games to games.  Returns how many were saved.
    Only games between the 30 NBA teams already in `teams` (added by the live poller, so they carry today's names):
    ESPN files the 2017 All-Star game as an ordinary regular-season game ("Eastern Conf All-Stars"), and history
    should never create teams."""
    resp = httpx.get(SCHEDULE_URL.format(season=season), follow_redirects=True, timeout=120)
    resp.raise_for_status()
    rows = pq.read_table(io.BytesIO(resp.content), columns=SCHEDULE_COLUMNS).to_pylist()
    with connect() as conn:
        team_ids = dict(conn.execute("SELECT espn_id, id FROM teams WHERE league = 'nba'").fetchall())
    if len(team_ids) != 30:
        raise RuntimeError(f"expected the 30 NBA teams in teams, found {len(team_ids)}")
    skipped = [r for r in rows if r["season_type"] == 2 and r["type_abbreviation"] == "STD"
               and (r["home_id"] not in team_ids or r["away_id"] not in team_ids)]
    for r in skipped:
        print(f"  {season}: skipped {r['away_display_name']} at {r['home_display_name']} ({r['id']}): not NBA teams")
    # Finished games only: postponed games (32 in 2020-21) reappear under a new id when they're replayed, and the
    # old id stays in the file unfinished.  History is for past seasons; the live poller owns the current one.
    rows = [r for r in rows if r["season_type"] == 2 and r["type_abbreviation"] == "STD"
            and r["home_id"] in team_ids and r["away_id"] in team_ids and r["status_type_completed"]]
    if not rows:
        print(f"{season}: no regular-season games in the file")
        return 0
    for r in rows:
        r["start"] = to_time(r["date"])

    # Week 1 = the Monday-to-Sunday week (Mountain time) of opening night
    opening_day = min(r["start"] for r in rows).astimezone(MOUNTAIN).date()
    week1_monday = opening_day - timedelta(days=opening_day.weekday())

    saved = 0
    with connect() as conn:
        for r in rows:
            done = bool(r["status_type_completed"])
            week = (r["start"].astimezone(MOUNTAIN).date() - week1_monday).days // 7 + 1
            conn.execute(
                """
                INSERT INTO games (league, espn_id, season, week, season_type, start_time, start_time_tbd,
                                   neutral_site, home_id, away_id, home_points, away_points, completed)
                VALUES ('nba', %s, %s, %s, 'regular', %s, false, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (league, espn_id) DO UPDATE SET
                    season       = EXCLUDED.season,
                    week         = EXCLUDED.week,
                    start_time   = EXCLUDED.start_time,
                    neutral_site = EXCLUDED.neutral_site,
                    home_id      = EXCLUDED.home_id,
                    away_id      = EXCLUDED.away_id,
                    home_points  = EXCLUDED.home_points,
                    away_points  = EXCLUDED.away_points,
                    completed    = EXCLUDED.completed
                """,
                (r["id"], season, week, r["start"], bool(r["neutral_site"]),
                 team_ids[r["home_id"]], team_ids[r["away_id"]],
                 to_int(r["home_score"]) if done else None, to_int(r["away_score"]) if done else None, done),
            )
            saved += 1
    print(f"{season}: {saved} games, week 1 starts {week1_monday}")
    return saved


def to_time(value):
    """sportsdataverse's '2016-10-25T23:30Z' as an aware UTC datetime."""
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


# ---------- ESPN lines ----------

def summary_lines(event_id):
    """ESPN's pickcenter lines for one game: a list of dicts ready for the lines table ([] when there are none)."""
    for attempt in (1, 2, 3):
        try:
            resp = httpx.get(SUMMARY_URL, params={"event": event_id}, timeout=20)
            if resp.status_code == 404:
                return []
            resp.raise_for_status()
            picks = resp.json().get("pickcenter") or []
            break
        except (httpx.HTTPError, ValueError) as err:
            if attempt == 3:
                raise
            print(f"  summary {event_id} failed ({attempt}/3): {err!r}")
            time.sleep(5 * attempt)

    found = []
    for p in picks:
        name = ((p.get("provider") or {}).get("name") or "").strip().lower()
        if not name:
            continue
        home, away = p.get("homeTeamOdds") or {}, p.get("awayTeamOdds") or {}
        spread_home = ((p.get("pointSpread") or {}).get("home") or {})
        total_over = ((p.get("total") or {}).get("over") or {})
        open_spread = to_number((spread_home.get("open") or {}).get("line"))
        open_total_text = (total_over.get("open") or {}).get("line")
        found.append({
            "provider": "espn-" + name,
            "spread": to_number(p.get("spread")),           # already the home team's number
            "spread_open": open_spread,
            "over_under": to_number(p.get("overUnder")),
            "over_under_open": to_number(open_total_text.lstrip("ou")) if isinstance(open_total_text, str) else None,
            "home_moneyline": to_int(home.get("moneyLine")),
            "away_moneyline": to_int(away.get("moneyLine")),
        })
    return found


def save_line(conn, game_id, line):
    conn.execute(
        """
        INSERT INTO lines (game_id, provider, spread, spread_open, over_under, over_under_open,
                           home_moneyline, away_moneyline)
        VALUES (%(game_id)s, %(provider)s, %(spread)s, %(spread_open)s, %(over_under)s, %(over_under_open)s,
                %(home_moneyline)s, %(away_moneyline)s)
        ON CONFLICT (game_id, provider) DO UPDATE SET
            spread          = EXCLUDED.spread,
            spread_open     = EXCLUDED.spread_open,
            over_under      = EXCLUDED.over_under,
            over_under_open = EXCLUDED.over_under_open,
            home_moneyline  = EXCLUDED.home_moneyline,
            away_moneyline  = EXCLUDED.away_moneyline
        """,
        {"game_id": game_id, **line},
    )


def load_espn_lines(season):
    """Fetch ESPN's summary for every completed game of a season that has no espn-* line yet."""
    if season in NO_ESPN_LINES:
        print(f"{season}: ESPN has no lines for this season, skipped")
        return
    with connect() as conn:
        todo = conn.execute(
            """
            SELECT g.id, g.espn_id
            FROM games g
            WHERE g.league = 'nba' AND g.season = %s AND g.completed
              AND NOT EXISTS (SELECT 1 FROM lines l WHERE l.game_id = g.id AND l.provider LIKE 'espn-%%')
            ORDER BY g.start_time
            """,
            (season,),
        ).fetchall()
    print(f"{season}: {len(todo)} games to fetch")
    with_lines = 0
    for n, (game_id, espn_id) in enumerate(todo, 1):
        found = summary_lines(espn_id)
        if found:
            with connect() as conn:            # one short transaction per game: a stop loses at most one game
                for line in found:
                    save_line(conn, game_id, line)
            with_lines += 1
        if n % 100 == 0 or n == len(todo):
            print(f"  {season}: {n}/{len(todo)} fetched, {with_lines} with lines", flush=True)
        time.sleep(PAUSE)


# ---------- Kaggle file ----------

def load_kaggle(text):
    """Match the Kaggle rows to our games (home, away, date in US Eastern, +-1 day) and save provider 'kaggle'."""
    with connect() as conn:
        teams = dict(conn.execute(
            "SELECT lower(abbreviation), id FROM teams WHERE league = 'nba' AND abbreviation IS NOT NULL"
        ).fetchall())
        games = conn.execute(
            """
            SELECT id, home_id, away_id, (start_time AT TIME ZONE 'America/New_York')::date AS day
            FROM games WHERE league = 'nba'
            """
        ).fetchall()
        by_key = {(h, a, d): gid for gid, h, a, d in games}

        saved, unmatched, no_team = 0, 0, set()
        for r in csv.DictReader(io.StringIO(text)):
            if r["regular"] != "True":
                continue
            home, away = teams.get(r["home"]), teams.get(r["away"])
            if home is None or away is None:
                no_team.update(x for x in (r["home"], r["away"]) if x not in teams)
                continue
            day = date.fromisoformat(r["date"])
            game_id = None
            for shift in (0, -1, 1):
                game_id = by_key.get((home, away, day + timedelta(days=shift)))
                if game_id:
                    break
            if game_id is None:
                unmatched += 1
                continue
            points = to_number(r["spread"])
            spread = None
            if points is not None:
                spread = -points if r["whos_favored"] == "home" else points    # home team's number
            save_line(conn, game_id, {
                "provider": "kaggle",
                "spread": spread,
                "spread_open": None,
                "over_under": to_number(r["total"]),
                "over_under_open": None,
                "home_moneyline": to_int(r["moneyline_home"]),
                "away_moneyline": to_int(r["moneyline_away"]),
            })
            saved += 1
    print(f"kaggle: {saved} regular-season rows saved, {unmatched} not matched to a game"
          + (f", unknown team codes {sorted(no_team)}" if no_team else ""))


if __name__ == "__main__":
    command, args = sys.argv[1], sys.argv[2:]
    if command == "games":
        for s in parse_seasons(args):
            load_games(s)
    elif command == "lines":
        for s in parse_seasons(args):
            load_espn_lines(s)
    elif command == "kaggle":
        load_kaggle(sys.stdin.read())
    else:
        sys.exit("usage: python -m cfb.nba_history games|lines <seasons> | kaggle < file.csv")
