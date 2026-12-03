"""NBA live (nba-v1 step 5, 2026-12-03): ESPN box scores for finished games, and the daily nba-v1 prediction.

    docker compose run --rm -T --no-deps worker python -u -m cfb.nba_live boxscores     finished games without a box
    docker compose run --rm -T --no-deps worker python -u -m cfb.nba_live predict       upcoming games (paper)

Box scores: ESPN's per-game summary (espn.nba_box: team and player boxes), one request per finished regular-season
game that has no nba_team_games row yet (`players` backfills player rows for games loaded before 2026-12-03); a game whose box points differ from games' final score is skipped and reported.
Predictions: nba-v1 exactly as backtested (frozen SETTINGS, the same ratings code); the points model is trained on
every finished game.  Each upcoming game in the next DAYS_AHEAD days gets
  - a predictions row (model_version nba-v1, is_backtest false), updated each run until tip-off, then left alone;
  - a paper_predictions row for this run_date (kept for good): the record graded at the bet time, the first ESPN line
    seen at or after 06:00 MT on game day (user's choice 2026-12-03), using the prediction made before it.
Paper only: no real bets (model-tests.md section 13.6).  Market lines are never inputs.
"""

import re
import sys
import time
import unicodedata
from datetime import datetime

import numpy as np
import pandas as pd
from psycopg.rows import dict_row

from cfb import espn
from cfb.db import connect
from cfb.espn import MOUNTAIN
from cfb.nba_model import (FEATURES, MODEL_VERSION, REST_CAP, build_rows, expected_row, no_crowd, save_predictions,
                           train)
from cfb.nba_ratings import BUBBLE_START, SETTINGS, load_team_games, ratings_at

DAYS_AHEAD = 3                  # predict games tipping off within this many days
PAUSE = 0.4                     # seconds between ESPN summary requests


# ---------- box scores ----------

def load_boxscores():
    """Fetch ESPN's box for every finished NBA regular-season game without one.  Returns how many were saved."""
    with connect() as conn:
        todo = conn.execute(
            """
            SELECT g.id, g.espn_id, g.home_id, g.away_id, g.home_points, g.away_points
            FROM games g
            WHERE g.league = 'nba' AND g.season_type = 'regular' AND g.completed
              AND NOT EXISTS (SELECT 1 FROM nba_team_games n WHERE n.game_id = g.id)
            ORDER BY g.start_time
            """
        ).fetchall()
        espn_ids = dict(conn.execute("SELECT espn_id::text, id FROM teams WHERE league = 'nba'").fetchall())
    saved, problems = 0, []
    for game_id, event_id, home_id, away_id, home_points, away_points in todo:
        try:
            box = espn.nba_box(event_id)
        except Exception as err:                    # one bad request never stops the rest
            problems.append(f"{event_id}: request failed {err!r}")
            continue
        if box is None:
            problems.append(f"{event_id}: no complete final box yet")
            continue
        if (espn_ids.get(box["home"]["espn_team_id"]), espn_ids.get(box["away"]["espn_team_id"])) != (home_id, away_id):
            problems.append(f"{event_id}: teams differ from games")
            continue
        if (box["home"]["pts"], box["away"]["pts"]) != (home_points, away_points):
            problems.append(f"{event_id}: box {box['home']['pts']}-{box['away']['pts']}, "
                            f"games {home_points}-{away_points}")
            continue
        with connect() as conn:
            save_players(conn, game_id, box["players"], espn_ids)
            for side, team, opp in (("home", home_id, away_id), ("away", away_id, home_id)):
                b = box[side]
                conn.execute(
                    """
                    INSERT INTO nba_team_games (game_id, team_id, opponent_id, nba_game_id, is_home, minutes, pts,
                        fgm, fga, fg3m, fg3a, ftm, fta, oreb, dreb, ast, tov, stl, blk, pf, source)
                    VALUES (%(game_id)s, %(team_id)s, %(opponent_id)s, NULL, %(is_home)s, %(minutes)s, %(pts)s,
                        %(fgm)s, %(fga)s, %(fg3m)s, %(fg3a)s, %(ftm)s, %(fta)s, %(oreb)s, %(dreb)s, %(ast)s,
                        %(tov)s, %(stl)s, %(blk)s, %(pf)s, 'espn')
                    ON CONFLICT (game_id, team_id) DO NOTHING
                    """,
                    {**b, "game_id": game_id, "team_id": team, "opponent_id": opp, "is_home": side == "home"},
                )
        saved += 1
        time.sleep(PAUSE)
    print(f"NBA box scores: {saved} of {len(todo)} saved" + (f"; {len(problems)} skipped" if problems else ""))
    for line in problems[:20]:
        print("  " + line)
    return saved


# ---------- players ----------

NAME_SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "v"}
LINKS = {"linked": [], "new": [], "ambiguous": []}      # this run's name links, for the report


def name_key(name):
    """'Nikola Jokić' / 'Jaren Jackson Jr.' -> 'nikola jokic' / 'jaren jackson': accents, punctuation and
    suffixes removed, for linking ESPN athletes to NBA.com players."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    words = re.sub(r"[^a-z ]", " ", plain).split()
    return " ".join(w for w in words if w not in NAME_SUFFIXES)


def player_id(conn, espn_id, name, team_id):
    """Our nba_players id for an ESPN athlete: by ESPN id if seen before; else the NBA.com player with the same name
    key and no ESPN id yet (several: the one who last played for this team, else the most recent); else a new
    player (rookies, players new to the league)."""
    found = conn.execute("SELECT id FROM nba_players WHERE espn_id = %s", (espn_id,)).fetchone()
    if found:
        return found[0]
    key = name_key(name)
    candidates = conn.execute(
        """
        SELECT p.id, p.name,
               max(g.start_time) FILTER (WHERE pg.team_id = %(team)s) AS last_for_team,
               max(g.start_time) AS last_game
        FROM nba_players p
        LEFT JOIN nba_player_games pg ON pg.player_id = p.id
        LEFT JOIN games g ON g.id = pg.game_id
        WHERE p.espn_id IS NULL AND p.nba_id IS NOT NULL
          AND p.id = ANY(%(ids)s)
        GROUP BY p.id, p.name
        ORDER BY last_for_team DESC NULLS LAST, last_game DESC NULLS LAST
        """,
        {"team": team_id, "ids": [i for i, n in conn.execute(
            "SELECT id, name FROM nba_players WHERE espn_id IS NULL AND nba_id IS NOT NULL").fetchall()
            if name_key(n) == key]},
    ).fetchall()
    if candidates:
        chosen = candidates[0][0]
        conn.execute("UPDATE nba_players SET espn_id = %s WHERE id = %s", (espn_id, chosen))
        LINKS["ambiguous" if len(candidates) > 1 else "linked"].append(f"{name} -> {candidates[0][1]}")
        return chosen
    LINKS["new"].append(name)
    return conn.execute("INSERT INTO nba_players (espn_id, name) VALUES (%s, %s) RETURNING id",
                        (espn_id, name)).fetchone()[0]


def save_players(conn, game_id, players, espn_team_ids):
    """Write one game's ESPN player rows (players who played).  espn_team_ids = {ESPN team id: our team id}."""
    for pl in players:
        team = espn_team_ids.get(pl["espn_team_id"])
        if team is None or pl["espn_id"] is None:
            continue
        pid = player_id(conn, pl["espn_id"], pl["name"], team)
        conn.execute(
            """
            INSERT INTO nba_player_games (game_id, player_id, team_id, minutes, pts, fgm, fga, fg3m, fg3a, ftm, fta,
                oreb, dreb, ast, tov, stl, blk, pf, plus_minus, starter, source)
            VALUES (%(game_id)s, %(pid)s, %(team)s, %(minutes)s, %(pts)s, %(fgm)s, %(fga)s, %(fg3m)s, %(fg3a)s,
                %(ftm)s, %(fta)s, %(oreb)s, %(dreb)s, %(ast)s, %(tov)s, %(stl)s, %(blk)s, %(pf)s, %(plus_minus)s,
                %(starter)s, 'espn')
            ON CONFLICT (game_id, player_id) DO NOTHING
            """,
            {**pl, "game_id": game_id, "pid": pid, "team": team},
        )


def load_player_boxes():
    """Player rows for ESPN-sourced games that have a team box but no players yet (one request per game)."""
    with connect() as conn:
        todo = conn.execute(
            """
            SELECT DISTINCT g.id, g.espn_id FROM games g JOIN nba_team_games t ON t.game_id = g.id
            WHERE t.source = 'espn'
              AND NOT EXISTS (SELECT 1 FROM nba_player_games p WHERE p.game_id = g.id)
            ORDER BY g.id
            """).fetchall()
        espn_ids = dict(conn.execute("SELECT espn_id::text, id FROM teams WHERE league = 'nba'").fetchall())
    saved, failed = 0, 0
    for game_id, event_id in todo:
        try:
            box = espn.nba_box(event_id)
        except Exception as err:
            print(f"  {event_id}: request failed {err!r}")
            failed += 1
            continue
        if box is None:
            failed += 1
            continue
        with connect() as conn:
            save_players(conn, game_id, box["players"], espn_ids)
        saved += 1
        time.sleep(PAUSE)
    report_links()
    print(f"NBA player boxes: {saved} of {len(todo)} games saved, {failed} failed")
    return saved


def report_links():
    """Print this run's ESPN -> NBA.com name links: new players (check them) and same-name choices."""
    print(f"ESPN players linked by name: {len(LINKS['linked'])}; same-name choices: {len(LINKS['ambiguous'])}; "
          f"new players (no NBA.com match): {len(LINKS['new'])}")
    for label in ("ambiguous", "new"):
        for line in LINKS[label]:
            print(f"  {label}: {line}")


# ---------- predictions ----------

UPCOMING_SQL = """
SELECT g.id AS game_id, g.season, g.start_time, (g.start_time AT TIME ZONE 'America/New_York')::date AS day,
       g.home_id, g.away_id, g.neutral_site
FROM games g
WHERE g.league = 'nba' AND g.season_type = 'regular' AND g.season = %(season)s
  AND g.start_time > now() AND g.start_time < now() + make_interval(days => %(days)s)
ORDER BY g.start_time
"""

# Each team's previous regular-season game start (finished or not) before each upcoming game, for rest days
PREVIOUS_GAME_SQL = """
SELECT max((p.start_time AT TIME ZONE 'America/New_York')::date)
FROM games p
WHERE p.league = 'nba' AND p.season_type = 'regular' AND p.season = %(season)s
  AND %(team)s IN (p.home_id, p.away_id) AND p.start_time < %(before)s
"""


def upcoming_rows(season, games_frame):
    """Feature rows (two per game) for this season's games in the next DAYS_AHEAD days, rated from every finished
    game (ratings_at with the game day's first tip as the cutoff, so finished games only)."""
    with connect() as conn:
        conn.row_factory = dict_row
        upcoming = pd.DataFrame(conn.execute(UPCOMING_SQL, {"season": season, "days": DAYS_AHEAD}).fetchall())
        if upcoming.empty:
            return pd.DataFrame()
        rest = {}
        for _, g in upcoming.iterrows():
            for team in (g["home_id"], g["away_id"]):
                prev = conn.execute(PREVIOUS_GAME_SQL, {"season": season, "team": team,
                                                        "before": g["start_time"]}).fetchone()["max"]
                rest[(g["game_id"], team)] = REST_CAP if prev is None else min((g["day"] - prev).days, REST_CAP)
    upcoming["day"] = pd.to_datetime(upcoming["day"])
    this = games_frame[games_frame["season"] == season]
    last = games_frame[games_frame["season"] == season - 1]
    opening = this["day"].min()
    rows = []
    for day, todays in upcoming.groupby("day", sort=True):
        rated = ratings_at(day, todays["start_time"].min(), this, last, opening)
        if rated is None:
            continue
        ratings, home_edge = rated
        for _, g in todays.iterrows():
            bubble = season == 2020 and g["start_time"] >= BUBBLE_START
            home = 0 if g["neutral_site"] or bubble else 1
            for team, opp, side in ((g["home_id"], g["away_id"], home), (g["away_id"], g["home_id"], -home)):
                if team not in ratings.index or opp not in ratings.index:
                    continue
                rows.append(expected_row(
                    g["game_id"], season, day, team, opp, team == g["home_id"], None, (day - opening).days,
                    no_crowd(season, g["start_time"]), side, rest[(g["game_id"], team)], rest[(g["game_id"], opp)],
                    ratings, home_edge))
    return pd.DataFrame(rows)


def predict_upcoming(season):
    """Train nba-v1 on every finished game, predict the next DAYS_AHEAD days, save predictions + paper rows."""
    from cfb.nba_model import predict_games
    rows = build_rows(SETTINGS, 2008, season, quiet=True)
    model = train(rows, FEATURES)
    upcoming = upcoming_rows(season, load_team_games(season - 1, season))
    if upcoming.empty:
        print("NBA: no upcoming games to predict")
        return 0
    games = predict_games(model, upcoming, FEATURES)
    saved = save_predictions(games, is_backtest=False)
    run_date = datetime.now(MOUNTAIN).date()
    with connect() as conn:
        for game_id, g in games.iterrows():
            conn.execute(
                """
                INSERT INTO paper_predictions (game_id, model_version, run_date, home_points, away_points,
                                               spread, total, weeks_played)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (game_id, model_version, run_date) DO UPDATE SET
                    created_at = now(), home_points = EXCLUDED.home_points, away_points = EXCLUDED.away_points,
                    spread = EXCLUDED.spread, total = EXCLUDED.total, weeks_played = EXCLUDED.weeks_played
                """,
                (int(game_id), MODEL_VERSION, run_date, round(float(g["home_pred"]), 2),
                 round(float(g["away_pred"]), 2), round(float(g["spread"]), 2), round(float(g["total"]), 2),
                 int(g["days_in"]) // 7),
            )
    print(f"NBA: {saved} upcoming games predicted ({MODEL_VERSION}, paper)")
    return saved


def current_season():
    """NBA season = ending year: games from October on belong to next year's season."""
    today = datetime.now(MOUNTAIN).date()
    return today.year + 1 if today.month >= 8 else today.year


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "boxscores":
        load_boxscores()
        report_links()
    elif command == "players":
        load_player_boxes()
    elif command == "predict":
        predict_upcoming(current_season())
    else:
        sys.exit("usage: python -m cfb.nba_live boxscores | players | predict")
