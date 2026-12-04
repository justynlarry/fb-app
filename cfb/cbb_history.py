"""Men's college basketball history (2026-12-04): past games and team box scores from sportsdataverse.

    docker compose exec -T worker python -m cfb.cbb_history load 2008-2026

Seasons are named by their ending year (2025-26 = 2026), as ESPN and sportsdataverse do.

Source: sportsdataverse-data's ESPN-derived files (free, GitHub releases, one schedule file and one team box file per
season, 0 CFBD calls).  The game ids are ESPN's, the same ids the live poller uses, so a season loaded here and the
live season share one games table without duplicates.

games:  every finished game in the schedule file, regular season (incl. conference tournaments) and postseason (NCAA
        tournament, NIT and the like).  Neutral sites and ESPN's event name (games.notes: "CANCUN CHALLENGE") are kept.
        home_ / away_classification = 'd1' when that team had a Division I conference THAT season (lower-division
        opponents have none), so the ratings can group them.  Weeks are Monday to Sunday in Mountain time; week 1 is
        the week of the first day with FIRST_FULL_DAY+ games, earlier openers are week 0 (the live rule,
        espn.CBB_WEEK1_MONDAY).
teams:  matched by ESPN id.  A team not in `teams` yet (a school that has left Division I, a lower-division opponent)
        is added under its ESPN location; existing teams are never renamed or moved to another conference here (the
        live poller owns today's names and conferences).
box:    one cbb_team_games row per team per finished game.  Minutes = 40 + 5 per overtime period.  Rows whose points
        don't match the schedule's final score, whose team isn't in the game, or that are empty (0 field-goal
        attempts) are skipped and counted.  About 0.06% of rows have points that don't add up from the shooting
        counts (2 x FGM + 3PM + FTM); they are kept (the points match the final score).

Re-running a season updates it in place.  Nothing here reads betting lines.
"""

import io
import sys
from collections import Counter
from datetime import datetime, timedelta

import httpx
import psycopg
import pyarrow.parquet as pq

from cfb.db import connect
from cfb.espn import MOUNTAIN

RELEASES = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"
SCHEDULE_URL = RELEASES + "espn_mens_college_basketball_schedules/mbb_schedule_{season}.parquet"
BOX_URL = RELEASES + "espn_mens_college_basketball_team_boxscores/team_box_{season}.parquet"
FIRST_FULL_DAY = 50         # a day with this many games starts week 1 (2026-27: Mon Nov 2, 182 games)

SCHEDULE_COLUMNS = ["id", "date", "season_type", "status_type_completed", "status_period", "neutral_site",
                    "notes_headline",
                    "home_id", "home_location", "home_display_name", "home_name", "home_abbreviation",
                    "home_conference_id", "home_score",
                    "away_id", "away_location", "away_display_name", "away_name", "away_abbreviation",
                    "away_conference_id", "away_score"]
BOX_COLUMNS = ["game_id", "team_id", "team_score", "field_goals_made", "field_goals_attempted",
               "three_point_field_goals_made", "three_point_field_goals_attempted", "free_throws_made",
               "free_throws_attempted", "offensive_rebounds", "defensive_rebounds", "assists", "total_turnovers",
               "steals", "blocks", "fouls"]
SEASON_TYPES = {2: "regular", 3: "postseason"}


def parse_seasons(args):
    """'2008-2026' and '2027' -> a sorted list of seasons."""
    seasons = set()
    for arg in args:
        if "-" in arg:
            first, last = (int(x) for x in arg.split("-"))
            seasons.update(range(first, last + 1))
        else:
            seasons.add(int(arg))
    return sorted(seasons)


def download(url, columns):
    """One sportsdataverse parquet file as a list of dicts (only the columns we use)."""
    resp = httpx.get(url, follow_redirects=True, timeout=120)
    resp.raise_for_status()
    return pq.read_table(io.BytesIO(resp.content), columns=columns).to_pylist()


def to_time(value):
    """sportsdataverse's '2016-04-05T01:19Z' as an aware UTC datetime."""
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def number(value):
    """A whole number from the file (ints, or floats with NaN for missing), or None."""
    if value is None or value != value:         # NaN is the only value not equal to itself
        return None
    return int(value)


def week1_monday(rows):
    """The Monday of the first day (Mountain time) with FIRST_FULL_DAY or more games."""
    per_day = Counter(r["start"].astimezone(MOUNTAIN).date() for r in rows)
    full_days = sorted(d for d, n in per_day.items() if n >= FIRST_FULL_DAY)
    first = full_days[0] if full_days else min(per_day)
    return first - timedelta(days=first.weekday())


# ---------- teams ----------

def team_id(conn, cache, r, side):
    """Our id for the home or away team of a schedule row, adding the team if it isn't in `teams` yet.
    Name = ESPN's location ("Centenary Louisiana"); if that name is already another team's, ESPN's full name."""
    espn_id = int(r[side + "_id"])
    if espn_id in cache:
        return cache[espn_id]
    location = r[side + "_location"] or r[side + "_display_name"]
    for name in dict.fromkeys([location, r[side + "_display_name"]]):      # unique, in order
        if not name:
            continue
        try:
            with conn.transaction():
                row = conn.execute(
                    """
                    INSERT INTO teams (league, espn_id, school, mascot, abbreviation)
                    VALUES ('cbb', %s, %s, %s, %s)
                    ON CONFLICT (league, espn_id) DO NOTHING
                    RETURNING id
                    """,
                    (espn_id, name, r[side + "_name"], r[side + "_abbreviation"]),
                ).fetchone()
            if row is None:         # added meanwhile by someone else: read it
                row = conn.execute("SELECT id FROM teams WHERE league = 'cbb' AND espn_id = %s", (espn_id,)).fetchone()
            cache[espn_id] = row[0]
            return row[0]
        except psycopg.errors.UniqueViolation:
            print(f"  team name {name!r} is taken (ESPN id {espn_id}), trying the full name")
    raise ValueError(f"no free name for ESPN team {espn_id}")


# ---------- one season ----------

def load_season(season):
    """Load one season's finished games and team box scores.  Returns (games, box rows) saved."""
    rows = download(SCHEDULE_URL.format(season=season), SCHEDULE_COLUMNS)
    rows = [r for r in rows
            if r["status_type_completed"] and r["season_type"] in SEASON_TYPES
            and r["home_id"] is not None and r["away_id"] is not None
            and r["home_score"] is not None and r["away_score"] is not None]
    if not rows:
        print(f"{season}: no finished games in the file")
        return 0, 0
    for r in rows:
        r["start"] = to_time(r["date"])
    monday = week1_monday(rows)

    with connect() as conn:
        cache = dict(conn.execute("SELECT espn_id, id FROM teams WHERE league = 'cbb' AND espn_id IS NOT NULL").fetchall())
        games = {}          # ESPN game id -> (our game id, {ESPN team id: (our team id, is_home)}, {ESPN team id: points})
        for r in rows:
            home_id, away_id = team_id(conn, cache, r, "home"), team_id(conn, cache, r, "away")
            week = max(0, (r["start"].astimezone(MOUNTAIN).date() - monday).days // 7 + 1)
            classes = ["d1" if number(r[side + "_conference_id"]) is not None else None for side in ("home", "away")]
            game = conn.execute(
                """
                INSERT INTO games (league, espn_id, season, week, season_type, start_time, start_time_tbd,
                                   neutral_site, home_id, away_id, home_points, away_points, completed,
                                   home_classification, away_classification, notes)
                VALUES ('cbb', %s, %s, %s, %s, %s, false, %s, %s, %s, %s, %s, true, %s, %s, %s)
                ON CONFLICT (league, espn_id) DO UPDATE SET
                    season              = EXCLUDED.season,
                    week                = EXCLUDED.week,
                    season_type         = EXCLUDED.season_type,
                    start_time          = EXCLUDED.start_time,
                    neutral_site        = EXCLUDED.neutral_site,
                    home_id             = EXCLUDED.home_id,
                    away_id             = EXCLUDED.away_id,
                    home_points         = EXCLUDED.home_points,
                    away_points         = EXCLUDED.away_points,
                    completed           = true,
                    home_classification = EXCLUDED.home_classification,
                    away_classification = EXCLUDED.away_classification,
                    notes               = EXCLUDED.notes
                RETURNING id
                """,
                (int(r["id"]), season, week, SEASON_TYPES[r["season_type"]], r["start"], bool(r["neutral_site"]),
                 home_id, away_id, int(r["home_score"]), int(r["away_score"]), *classes, r["notes_headline"] or None),
            ).fetchone()[0]
            games[int(r["id"])] = (
                game,
                {int(r["home_id"]): (home_id, away_id, True), int(r["away_id"]): (away_id, home_id, False)},
                {int(r["home_id"]): int(r["home_score"]), int(r["away_id"]): int(r["away_score"])},
                40 + 5 * max(0, (number(r["status_period"]) or 2) - 2),
            )

        box = download(BOX_URL.format(season=season), BOX_COLUMNS)
        saved, skipped = 0, Counter()
        for b in box:
            entry = games.get(int(b["game_id"]))
            if entry is None:
                skipped["game not loaded"] += 1          # unfinished, exhibition, or not in the schedule file
                continue
            game, sides, points, minutes = entry
            espn_team = int(b["team_id"])
            if espn_team not in sides:
                skipped["team not in game"] += 1
                continue
            if number(b["team_score"]) != points[espn_team]:
                skipped["points differ from the final score"] += 1
                continue
            stats = [number(b[c]) for c in BOX_COLUMNS[3:]]
            if None in (stats[0], stats[1], stats[2], stats[3], stats[4], stats[5], stats[6], stats[7], stats[9]):
                skipped["missing shooting / rebound / turnover counts"] += 1
                continue
            if stats[1] == 0:
                skipped["empty box (0 field-goal attempts)"] += 1     # 2 rows in 2008-2026, e.g. a 2011 NAIA game
                continue
            team, opponent, is_home = sides[espn_team]
            conn.execute(
                """
                INSERT INTO cbb_team_games (game_id, team_id, opponent_id, is_home, minutes, pts, fgm, fga, fg3m, fg3a,
                                            ftm, fta, oreb, dreb, ast, tov, stl, blk, pf, source)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'sportsdataverse')
                ON CONFLICT (game_id, team_id) DO UPDATE SET
                    opponent_id = EXCLUDED.opponent_id, is_home = EXCLUDED.is_home, minutes = EXCLUDED.minutes,
                    pts = EXCLUDED.pts, fgm = EXCLUDED.fgm, fga = EXCLUDED.fga, fg3m = EXCLUDED.fg3m,
                    fg3a = EXCLUDED.fg3a, ftm = EXCLUDED.ftm, fta = EXCLUDED.fta, oreb = EXCLUDED.oreb,
                    dreb = EXCLUDED.dreb, ast = EXCLUDED.ast, tov = EXCLUDED.tov, stl = EXCLUDED.stl,
                    blk = EXCLUDED.blk, pf = EXCLUDED.pf, source = EXCLUDED.source
                """,
                (game, team, opponent, is_home, minutes, points[espn_team], *stats),
            )
            saved += 1
    print(f"{season}: {len(games)} games (week 1 starts {monday}), {saved} team box rows"
          + (f"; skipped {dict(skipped)}" if skipped else ""))
    return len(games), saved


def main(args):
    if len(args) < 2 or args[0] != "load":
        print(__doc__)
        sys.exit(1)
    total_games = total_box = 0
    for season in parse_seasons(args[1:]):
        g, b = load_season(season)
        total_games += g
        total_box += b
    print(f"done: {total_games} games, {total_box} team box rows")


if __name__ == "__main__":
    main(sys.argv[1:])
