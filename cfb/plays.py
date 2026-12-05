"""College football play-by-play (2026-12-05): one row per play from sportsdataverse's cfbfastR files.

Source: github.com/sportsdataverse/sportsdataverse-data, release cfbfastR_cfb_pbp, one parquet file per
season (free, no CFBD calls; the current season is refreshed each morning, ~7 AM MT). The file's game_id
is CFBD's game id (games.cfbd_id). Only plays in games we already have are stored.

Display and research only: not a model input.  The file's win probability (wp_before / wp_after) is
built from the betting spread, so it isn't read.  Its EPA is sportsdataverse's own model, not CFBD's.

    python -m cfb.plays 2016-2026        (any seasons; re-running replaces each game's plays)
"""

import sys

from cfb.cbb_history import download, parse_seasons
from cfb.db import connect

PBP_URL = ("https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"
           "cfbfastR_cfb_pbp/play_by_play_{season}.parquet")

# The only columns read from the file (it has 362)
COLUMNS = [
    "game_id", "game_row_number", "id_play", "drive_id", "period", "clock_minutes", "clock_seconds",
    "pos_team", "pos_team_score", "def_pos_team_score", "home", "away",
    "down", "distance", "yards_to_goal", "play_type", "yards_gained",
    "pass", "rush", "sack", "turnover", "scoring", "penalty_flag", "success", "EPA", "ppa",
    "completion_player", "incompletion_player", "interception_thrown_player", "sack_taken_player",
    "rush_player", "reception_player", "target_player", "play_text",
    "fumble_vec", "pass_breakup_player",        # 063 (2026-12-05, plan-2027 10.1 X-PBP)
]


def whole(value):
    """A number the file stores as a float (3.0) as an int, or None if it's missing."""
    if value is None:
        return None
    return int(value)


def score(value):
    """The score before the play. A few games in the file have broken (negative) scores -> None."""
    if value is None or value < 0:
        return None
    return value


def first_name(*names):
    """The first player name that's filled in, or None."""
    for name in names:
        if name:
            return name
    return None


def play_row(row, game):
    """One row of the file -> the values for one plays row, in the INSERT's column order (30 values).
    game = (our game id, home_id, away_id)."""
    game_id, home_id, away_id = game
    if row["pos_team"] == row["home"]:
        offense, defense = home_id, away_id
    elif row["pos_team"] == row["away"]:
        offense, defense = away_id, home_id
    else:
        offense, defense = None, None
    return (
        game_id,
        str(whole(row["id_play"])),
        row["game_row_number"],
        str(whole(row["drive_id"])),
        row["period"],
        row["clock_minutes"] * 60 + row["clock_seconds"],
        offense,
        defense,
        score(row["pos_team_score"]),
        score(row["def_pos_team_score"]),
        whole(row["down"]),
        whole(row["distance"]),
        whole(row["yards_to_goal"]),
        row["play_type"],
        whole(row["yards_gained"]),
        row["pass"] == 1,
        row["rush"] == 1,
        row["sack"] == 1,
        row["turnover"] == 1,
        bool(row["scoring"]),
        bool(row["penalty_flag"]),
        row["success"] == 1,
        row["EPA"],
        row["ppa"],
        first_name(row["completion_player"], row["incompletion_player"],
                   row["interception_thrown_player"], row["sack_taken_player"]),
        row["rush_player"],
        first_name(row["reception_player"], row["target_player"]),
        row["play_text"],
        row["fumble_vec"] == 1,
        row["pass_breakup_player"] is not None,
    )


# Our college games for a season, by CFBD id (= the file's game_id)
SEASON_GAMES_SQL = """
SELECT cfbd_id, id, home_id, away_id
FROM games
WHERE league = 'cfb'
  AND season = %(season)s
  AND cfbd_id IS NOT NULL
"""

INSERT_SQL = """
INSERT INTO plays (game_id, source_id, play_number, drive_source_id, period, clock_s,
                   offense_id, defense_id, offense_score, defense_score,
                   down, distance, yards_to_goal, play_type, yards_gained,
                   is_pass, is_rush, is_sack, is_turnover, is_scoring, is_penalty,
                   success, epa, ppa, passer, rusher, receiver, play_text,
                   is_fumble, is_breakup)
VALUES (%s, %s, %s, %s, %s, %s, %s,
        %s, %s, %s, %s, %s, %s, %s,
        %s, %s, %s, %s, %s, %s, %s,
        %s, %s, %s, %s, %s, %s, %s,
        %s, %s)
"""


def load_season(season):
    """Download one season's file and replace the plays of each of our games in it.
    Returns (games saved, plays saved)."""
    with connect() as conn:
        games = {cfbd_id: (game_id, home_id, away_id)
                 for cfbd_id, game_id, home_id, away_id
                 in conn.execute(SEASON_GAMES_SQL, {"season": season}).fetchall()}
    rows = download(PBP_URL.format(season=season), COLUMNS)

    # Group the file's rows by our game id, skipping exact repeats (same game, same row number)
    by_game = {}
    seen = set()
    for row in rows:
        game = games.get(row["game_id"])
        if game is None:
            continue                        # not one of our games (e.g. FCS vs FCS)
        key = (row["game_id"], row["game_row_number"])
        if key in seen:
            continue
        seen.add(key)
        by_game.setdefault(game[0], []).append(play_row(row, game))

    # One transaction per game: its old plays out, the new ones in
    with connect() as conn:
        for game_id, plays in by_game.items():
            with conn.transaction():
                conn.execute("DELETE FROM plays WHERE game_id = %s", (game_id,))
                with conn.cursor() as cur:
                    cur.executemany(INSERT_SQL, plays)
    return len(by_game), sum(len(p) for p in by_game.values())


if __name__ == "__main__":
    for season in parse_seasons(sys.argv[1:]):
        games, plays = load_season(season)
        print(f"{season}: {plays} plays in {games} games")
