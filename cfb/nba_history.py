"""NBA history: past regular-season games and their betting lines (2026-12-02).

    docker compose exec -T worker python -m cfb.nba_history games 2008-2026
    docker compose exec -T worker python -m cfb.nba_history lines 2017-2022 2026
    docker compose exec -T worker python -m cfb.nba_history kaggle < reference/nba_2008-2026.csv
    python3 scripts/zip-member.py reference/nba_kaggle_csv.zip team_boxscores.csv \
        | docker compose run --rm -T --no-deps worker python -u -m cfb.nba_history boxscores
    (moneylines: the same with game_odds.csv, after boxscores)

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

boxscores: NBA.com team box + advanced stats (team_boxscores.csv in the user's second Kaggle zip, personal use only)
        into nba_team_games, regular season 2007-08 on.  The zip is 4 GB unpacked, so one member is streamed out of it.
moneylines: TeamRankings moneyline movement (game_odds.csv, same zip) into nba_moneylines, through the NBA.com ids.
players: NBA.com player box scores (player_boxscores.csv, same zip) into nba_players + nba_player_games.

Lines are evaluation only: never a model input.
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
# Wrong scores in the sportsdataverse/ESPN file: ESPN game id -> (home, away) as NBA.com has them (quarters add up).
SCORE_FIXES = {"400578620": (115, 106)}   # 2014-12-12 POR at CHI; the file says 115-96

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
                 *score(r, done), done),
            )
            saved += 1
    print(f"{season}: {saved} games, week 1 starts {week1_monday}")
    return saved


def score(r, done):
    """(home, away) points for a schedule row: None until finished, SCORE_FIXES over the file's numbers."""
    if not done:
        return None, None
    fixed = SCORE_FIXES.get(str(r["id"]))
    return fixed if fixed else (to_int(r["home_score"]), to_int(r["away_score"]))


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


# ---------- NBA.com team box scores (Kaggle zip) ----------

# NBA.com abbreviations (2025-26) that differ from ours.  Teams are matched by NBA.com team id, which stays with the
# franchise through moves and renames (SEA -> OKC, NJN -> BKN, NOH/NOK -> NOP), so only today's codes are needed.
NBA_COM_CODES = {"SAS": "SA", "NYK": "NY", "GSW": "GS", "UTA": "UTAH", "NOP": "NO", "WAS": "WSH"}

FIRST_BOX_SEASON = "2007-08"         # our NBA games start with 2007-08 (season 2008)
BOX_COLUMNS = ["fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast", "tov", "stl", "blk", "pf", "poss"]


def load_boxscores(stream):
    """Load team_boxscores.csv (on stdin) into nba_team_games: regular-season rows (game id 002...) matched to our
    games by home team, away team and the file's date (US Eastern, +-1 day).  Prints match counts per season."""
    rows = [r for r in csv.DictReader(stream)
            if r["game_id"].startswith("002") and r["season_year"] >= FIRST_BOX_SEASON]

    # NBA.com team id -> our team id, from the 2025-26 abbreviations
    with connect() as conn:
        ours = dict(conn.execute(
            "SELECT abbreviation, id FROM teams WHERE league = 'nba' AND abbreviation IS NOT NULL").fetchall())
        games = conn.execute(
            """
            SELECT id, home_id, away_id, (start_time AT TIME ZONE 'America/New_York')::date, home_points, away_points
            FROM games WHERE league = 'nba' AND season_type = 'regular' AND completed
            """
        ).fetchall()
    team_map = {}
    for r in rows:
        if r["season_year"] == "2025-26":
            code = NBA_COM_CODES.get(r["team_abbreviation"], r["team_abbreviation"])
            team_map[r["team_id"]] = ours[code]
    if len(team_map) != 30:
        raise RuntimeError(f"expected 30 NBA.com teams in 2025-26, found {len(team_map)}")
    by_key = {(h, a, d): (gid, hp, ap) for gid, h, a, d, hp, ap in games}

    # Pair the two rows of each game
    pairs = {}
    for r in rows:
        pairs.setdefault(r["game_id"], []).append(r)

    saved = {}
    unmatched, bad_score, incomplete = [], [], 0
    with connect() as conn:
        for nba_id, both in pairs.items():
            if len(both) != 2:
                incomplete += 1
                continue
            # NBA.com marks neither team as home at neutral sites (NBA Cup semis, games abroad): there, try both
            # ways round and keep ESPN's home team, the one our games table uses.
            if both[0]["is_home"] == "1":
                orders = [(both[0], both[1])]
            elif both[1]["is_home"] == "1":
                orders = [(both[1], both[0])]
            else:
                orders = [(both[0], both[1]), (both[1], both[0])]
            day = date.fromisoformat(both[0]["game_date"][:10])
            found = None
            for home, away in orders:
                for shift in (0, -1, 1):
                    found = by_key.get((team_map[home["team_id"]], team_map[away["team_id"]],
                                        day + timedelta(days=shift)))
                    if found:
                        break
                if found:
                    break
            if found is None:
                unmatched.append(f"{nba_id} {home['matchup']} {day}")
                continue
            game_id, home_points, away_points = found
            if (int(home["pts"]), int(away["pts"])) != (home_points, away_points):
                bad_score.append(f"{nba_id} {home['matchup']}: file {home['pts']}-{away['pts']}, "
                                 f"games {home_points}-{away_points}")
            for me, opp, is_home in ((home, away, True), (away, home, False)):
                values = {c: to_int(me[c]) for c in BOX_COLUMNS}
                # The 2025-26 regular season has no advanced stats in the file (poss, pace, ratings all 0): NULL
                advanced = values["poss"] not in (None, 0)
                if not advanced:
                    values["poss"] = None
                conn.execute(
                    """
                    INSERT INTO nba_team_games (game_id, team_id, opponent_id, nba_game_id, is_home, minutes, pts,
                        fgm, fga, fg3m, fg3a, ftm, fta, oreb, dreb, ast, tov, stl, blk, pf, poss,
                        pace, off_rating, def_rating)
                    VALUES (%(game_id)s, %(team_id)s, %(opponent_id)s, %(nba_game_id)s, %(is_home)s, %(minutes)s,
                        %(pts)s, %(fgm)s, %(fga)s, %(fg3m)s, %(fg3a)s, %(ftm)s, %(fta)s, %(oreb)s, %(dreb)s, %(ast)s,
                        %(tov)s, %(stl)s, %(blk)s, %(pf)s, %(poss)s, %(pace)s, %(off_rating)s, %(def_rating)s)
                    ON CONFLICT (game_id, team_id) DO UPDATE SET
                        opponent_id = EXCLUDED.opponent_id, nba_game_id = EXCLUDED.nba_game_id,
                        is_home = EXCLUDED.is_home, minutes = EXCLUDED.minutes, pts = EXCLUDED.pts,
                        fgm = EXCLUDED.fgm, fga = EXCLUDED.fga, fg3m = EXCLUDED.fg3m, fg3a = EXCLUDED.fg3a,
                        ftm = EXCLUDED.ftm, fta = EXCLUDED.fta, oreb = EXCLUDED.oreb, dreb = EXCLUDED.dreb,
                        ast = EXCLUDED.ast, tov = EXCLUDED.tov, stl = EXCLUDED.stl, blk = EXCLUDED.blk,
                        pf = EXCLUDED.pf, poss = EXCLUDED.poss, pace = EXCLUDED.pace,
                        off_rating = EXCLUDED.off_rating, def_rating = EXCLUDED.def_rating
                    """,
                    {**values, "game_id": game_id, "team_id": team_map[me["team_id"]],
                     "opponent_id": team_map[opp["team_id"]], "nba_game_id": nba_id, "is_home": is_home,
                     "minutes": to_number(me["min"]), "pts": int(me["pts"]), "pace": to_number(me["pace"]) if advanced else None,
                     "off_rating": to_number(me["off_rating"]) if advanced else None,
                     "def_rating": to_number(me["def_rating"]) if advanced else None},
                )
            season = int(home["season_year"][:4]) + 1
            saved[season] = saved.get(season, 0) + 1

    for season in sorted(saved):
        print(f"{season}: {saved[season]} games saved")
    print(f"not matched: {len(unmatched)}, score differs from games: {len(bad_score)}, "
          f"games without two rows: {incomplete}")
    for line in (unmatched + bad_score)[:30]:
        print("  " + line)


# ---------- TeamRankings moneyline movement (Kaggle zip) ----------

# Neutral-site games where NBA.com names no home team (both box rows read "@"), so the file's "home" odds can't be
# placed on a team: skipped.  These are the 5 games load_boxscores had to match both ways round.
NO_NBA_COM_HOME = {"0022401229", "0022401230", "0022500147", "0022500578", "0022500602"}


def load_moneylines(stream):
    """Load game_odds.csv (on stdin) into nba_moneylines, matched through nba_team_games.nba_game_id
    (run `boxscores` first).  Replaces each matched game's rows, so a re-run is safe."""
    with connect() as conn:
        game_ids = dict(conn.execute("SELECT DISTINCT nba_game_id, game_id FROM nba_team_games").fetchall())

    by_game, not_ours, blank = {}, set(), 0
    for r in csv.DictReader(stream):
        nba_id = r["game_id"]
        if not nba_id.startswith("002") or nba_id in NO_NBA_COM_HOME:
            continue
        game_id = game_ids.get(nba_id)
        if game_id is None:
            not_ours.add(nba_id)                # before 2007-08, or not one of our games
            continue
        label = r["odds_date"]
        if label == "":
            blank += 1
            continue
        home_ml, away_ml = to_int(r["moneyline_home"]), to_int(r["moneyline_away"])
        if home_ml is None or away_ml is None:
            blank += 1
            continue
        kind = label if label in ("open", "close") else "move"
        seen_at = None if kind != "move" else datetime.fromisoformat(label.replace("Z", "+00:00"))
        by_game.setdefault(game_id, {})[(kind, seen_at)] = (
            game_id, kind, seen_at, home_ml, away_ml, to_number(r["decimal_home"]), to_number(r["decimal_away"]))

    with connect() as conn:
        with conn.cursor() as cur:
            for game_id, rows in by_game.items():
                cur.execute("DELETE FROM nba_moneylines WHERE game_id = %s", (game_id,))
                cur.executemany(
                    """
                    INSERT INTO nba_moneylines (game_id, kind, seen_at, home_ml, away_ml, home_decimal, away_decimal)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    list(rows.values()),
                )
    print(f"moneylines: {len(by_game)} games, {sum(len(v) for v in by_game.values())} rows saved; "
          f"{len(not_ours)} regular-season file games not ours (before 2007-08), {blank} rows without a date or odds, "
          f"{len(NO_NBA_COM_HOME)} neutral-site games skipped")


# ---------- NBA.com player box scores (Kaggle zip) ----------

PLAYER_COLUMNS = ["minutes", "pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast", "tov", "stl",
                  "blk", "pf", "plus_minus"]


def load_players(stream):
    """Load player_boxscores.csv (on stdin) into nba_players + nba_player_games (source 'nba.com'): regular season
    2007-08 on, games matched through nba_team_games.nba_game_id (run `boxscores` first).  Replaces every NBA.com row,
    so a re-run is safe.  Then checks each team-game: player points must add up to the team's points."""
    with connect() as conn:
        game_ids = dict(conn.execute(
            "SELECT DISTINCT nba_game_id, game_id FROM nba_team_games WHERE nba_game_id IS NOT NULL").fetchall())
        ours = dict(conn.execute(
            "SELECT abbreviation, id FROM teams WHERE league = 'nba' AND abbreviation IS NOT NULL").fetchall())

    rows, names, team_map = [], {}, {}
    for r in csv.DictReader(stream):
        if not r["game_id"].startswith("002") or r["season_year"] < FIRST_BOX_SEASON:
            continue
        if r["season_year"] == "2025-26":
            team_map[r["team_id"]] = ours[NBA_COM_CODES.get(r["team_abbreviation"], r["team_abbreviation"])]
        game_id = game_ids.get(r["game_id"])
        minutes = to_number(r["min"])
        if game_id is None or not minutes or minutes <= 0:
            continue
        names[int(r["player_id"])] = r["player_name"]
        rows.append((game_id, int(r["player_id"]), r["team_id"], round(minutes, 2),
                     *[to_int(r[c]) for c in PLAYER_COLUMNS[1:]]))
    if len(team_map) != 30:
        raise RuntimeError(f"expected 30 NBA.com teams in 2025-26, found {len(team_map)}")

    with connect() as conn:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO nba_players (nba_id, name) VALUES (%s, %s) "
                "ON CONFLICT (nba_id) DO UPDATE SET name = EXCLUDED.name",
                list(names.items()))
            player_ids = dict(cur.execute(
                "SELECT nba_id, id FROM nba_players WHERE nba_id IS NOT NULL").fetchall())
            cur.execute("DELETE FROM nba_player_games WHERE source = 'nba.com'")
            with cur.copy(
                "COPY nba_player_games (game_id, player_id, team_id, " + ", ".join(PLAYER_COLUMNS)
                + ", source) FROM STDIN"
            ) as copy:
                for game_id, nba_id, team, *values in rows:
                    copy.write_row((game_id, player_ids[nba_id], team_map[team], *values, "nba.com"))
        bad = conn.execute(
            """
            SELECT g.season, count(*) FROM (
                SELECT p.game_id, p.team_id, sum(p.pts) AS pts FROM nba_player_games p
                WHERE p.source = 'nba.com' GROUP BY 1, 2) s
            JOIN nba_team_games t ON t.game_id = s.game_id AND t.team_id = s.team_id
            JOIN games g ON g.id = s.game_id
            WHERE s.pts <> t.pts GROUP BY 1 ORDER BY 1
            """).fetchall()
        missing = conn.execute(
            """
            SELECT count(*) FROM nba_team_games t
            WHERE t.source = 'nba.com'
              AND NOT EXISTS (SELECT 1 FROM nba_player_games p WHERE p.game_id = t.game_id AND p.team_id = t.team_id)
            """).fetchone()[0]
    print(f"players: {len(names)} players, {len(rows)} player-games saved; team-games without players: {missing}; "
          f"team-games whose player points don't add up: {sum(n for _, n in bad)}"
          + (f" ({', '.join(f'{s}: {n}' for s, n in bad)})" if bad else ""))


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
    elif command == "boxscores":
        load_boxscores(sys.stdin)
    elif command == "moneylines":
        load_moneylines(sys.stdin)
    elif command == "players":
        load_players(sys.stdin)
    else:
        sys.exit("usage: python -m cfb.nba_history games|lines <seasons> | kaggle < file.csv"
                 " | boxscores < team_boxscores.csv | moneylines < game_odds.csv | players < player_boxscores.csv")
