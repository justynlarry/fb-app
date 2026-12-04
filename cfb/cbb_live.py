"""College basketball live (phase 3, 2026-12-04): this season's box scores and the daily cbb-v1 prediction, paper only.

    docker compose exec -T worker python -u -m cfb.cbb_live boxscores     this season's finished games (sportsdataverse)
    docker compose exec -T worker python -u -m cfb.cbb_live predict       upcoming games (paper)

Box scores: the current season's sportsdataverse schedule + team box files through cfb.cbb_history.load_season (2
downloads, 0 CFBD calls).  sportsdataverse refreshes them around 04:30 MT with games through the previous night; a
finished game still without a box is counted, and simply missing from the ratings until a later run has it.
Predictions: cbb-v1 exactly as backtested (model-tests.md section 15): the frozen SETTINGS, the same ratings code
(cbb_ratings.ratings_at with the game day's first tip as the cutoff), and a points model trained on EARLIER seasons
only (the walk-forward rule), kept in memory for the season.  Each game in the next DAYS_AHEAD days gets
  - a predictions row (model_version cbb-v1, is_backtest false), updated each run until tip-off, then left alone;
  - a paper_predictions row for this run_date (kept for good), for grading at a bet time later.
Paper only: no real bets (model-tests.md sections 15.4 / 15.6).  Market lines are never inputs.
"""

import sys
from datetime import datetime

import numpy as np
import pandas as pd
from psycopg.rows import dict_row

from cfb import cbb_history
from cfb.cbb_model import (FEATURES, FIRST_SEASON, MODEL_VERSION, REST_CAP, build_rows, day_rows, load_games,
                           predict_games, save_predictions, train)
from cfb.cbb_ratings import NON_D1, SETTINGS, ratings_at
from cfb.db import connect
from cfb.espn import MOUNTAIN

DAYS_AHEAD = 3                  # predict games tipping off within this many days
_models = {}                    # season -> points model trained on earlier seasons (built once per worker process)


def current_season():
    """Season = ending year: games from August on belong to next year's season."""
    today = datetime.now(MOUNTAIN).date()
    return today.year + 1 if today.month >= 8 else today.year


def load_boxscores(season):
    """This season's finished games and box scores from sportsdataverse.  Returns (games, box rows, finished games
    still without a box)."""
    games, boxes = cbb_history.load_season(season)
    with connect() as conn:
        missing = conn.execute(
            """
            SELECT count(*) FROM games g
            WHERE g.league = 'cbb' AND g.season = %s AND g.completed
              AND NOT EXISTS (SELECT 1 FROM cbb_team_games t WHERE t.game_id = g.id)
            """, (season,)).fetchone()[0]
    print(f"college basketball {season}: {games} finished games, {boxes} box rows; {missing} finished games without a box")
    return games, boxes, missing


def season_model(season):
    """The points model for `season`: trained on FIRST_SEASON .. season - 1, as in the backtest (~5 minutes once)."""
    if season not in _models:
        rows = build_rows(SETTINGS, FIRST_SEASON, season - 1, quiet=True)
        _models[season] = train(rows, FEATURES)
    return _models[season]


UPCOMING_SQL = """
SELECT g.id AS game_id, g.start_time, (g.start_time AT TIME ZONE 'America/New_York')::date AS day, g.season_type,
       g.home_id, g.away_id, g.neutral_site,
       COALESCE(g.home_classification = 'd1', false) AS home_d1, COALESCE(g.away_classification = 'd1', false) AS away_d1
FROM games g
WHERE g.league = 'cbb' AND g.season = %(season)s
  AND g.start_time > now() AND g.start_time < now() + make_interval(days => %(days)s)
ORDER BY g.start_time
"""

# Each team's previous game this season (finished or not) before the given start, for rest days
PREVIOUS_GAME_SQL = """
SELECT max((p.start_time AT TIME ZONE 'America/New_York')::date)
FROM games p
WHERE p.league = 'cbb' AND p.season = %(season)s AND %(team)s IN (p.home_id, p.away_id) AND p.start_time < %(before)s
"""


def upcoming_frame(season):
    """Upcoming games as team-game rows with the columns cbb_model.day_rows reads (two rows per game, pts unknown)."""
    with connect() as conn:
        conn.row_factory = dict_row
        upcoming = conn.execute(UPCOMING_SQL, {"season": season, "days": DAYS_AHEAD}).fetchall()
        rows = []
        for g in upcoming:
            rest = {}
            for team in (g["home_id"], g["away_id"]):
                prev = conn.execute(PREVIOUS_GAME_SQL, {"season": season, "team": team,
                                                        "before": g["start_time"]}).fetchone()["max"]
                rest[team] = REST_CAP if prev is None else min((g["day"] - prev).days, REST_CAP)
            home = 0 if g["neutral_site"] else 1
            for team, opp, team_d1, opp_d1, side in ((g["home_id"], g["away_id"], g["home_d1"], g["away_d1"], home),
                                                     (g["away_id"], g["home_id"], g["away_d1"], g["home_d1"], -home)):
                rows.append({
                    "game_id": g["game_id"], "start_time": g["start_time"], "day": g["day"],
                    "season_type": g["season_type"], "team_id": team, "opponent_id": opp,
                    "is_home": team == g["home_id"], "pts": np.nan,
                    "team": team if team_d1 else NON_D1, "opp": opp if opp_d1 else NON_D1, "home": side,
                    "rest": rest[team], "opp_rest": rest[opp],
                })
    frame = pd.DataFrame(rows)
    if not frame.empty:
        frame["day"] = pd.to_datetime(frame["day"])
    return frame


def predict_upcoming(season):
    """Predict the next DAYS_AHEAD days with cbb-v1; save predictions + paper rows.  Returns how many games."""
    upcoming = upcoming_frame(season)
    if upcoming.empty:
        print("college basketball: no upcoming games to predict")
        return 0
    model = season_model(season)
    games_frame = load_games(season - 1, season)
    this = games_frame[games_frame["season"] == season]
    last = games_frame[games_frame["season"] == season - 1]
    opening = this["day"].min()
    parts = []
    for day, todays in upcoming.groupby("day", sort=True):
        rated = ratings_at(day, todays["start_time"].min(), this, last, opening, SETTINGS)
        if rated is None:
            continue
        ratings, home_edge = rated
        parts.append(day_rows(todays, ratings, home_edge, opening, season))
    parts = [p for p in parts if not p.empty]
    if not parts:
        print("college basketball: no upcoming game has both teams rated")
        return 0
    games = predict_games(model, pd.concat(parts, ignore_index=True), FEATURES)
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
    print(f"college basketball: {saved} of {upcoming['game_id'].nunique()} upcoming games predicted "
          f"({MODEL_VERSION}, paper)")
    return saved


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "boxscores":
        load_boxscores(current_season())
    elif command == "predict":
        predict_upcoming(current_season())
    else:
        sys.exit("usage: python -m cfb.cbb_live boxscores | predict")
