"""Load CFBD /drives (cached in api_responses) into the drives table.

Costs no API calls when the season is already saved.  Refreshing the current
season is 1 call (refresh=True).
"""

from cfb import cfbd
from cfb.db import connect

# CFBD's garbage-time rule:  the score margin at which a quarter counts as garbage time.
# The 1st quarter and overtime never do.
GARBAGE_MARGIN = {2: 38, 3: 28, 4: 22}


def clock_seconds(clock):
    """Turn CFBD's {"minutes": 5, "seconds": 24} into 324.  None if it's missing or negative."""
    if not clock or clock.get("minutes") is None or clock.get("seconds") is None:
        return None
    seconds = clock["minutes"] * 60 + clock["seconds"]
    if seconds < 0:
        return None
    return seconds


def is_garbage(period, offense_score, defense_score):
    """True if a drive starts in garbage time (by the score when it starts)."""
    limit = GARBAGE_MARGIN.get(period)
    if limit is None or offense_score is None or defense_score is None:
        return False
    return abs(offense_score - defense_score) > limit


def load_drives(year, refresh=False):
    """Insert or update every drive of a season.  refresh=True re-downloads it first (1 API call)."""
    drives = cfbd.get("/drives", {"year": year}, refresh=refresh)
    with connect() as conn:
        game_ids = dict(
            conn.execute("SELECT cfbd_id, id FROM games WHERE league = 'cfb'").fetchall()
        )
        # Drives give team NAMES, not ids, so map school name -> our teams.id
        team_ids = dict(
            conn.execute("SELECT school, id FROM teams WHERE league = 'cfb'").fetchall()
        )

        rows = []
        skipped = 0
        for d in drives:
            game_id = game_ids.get(d["gameId"])
            offense_id = team_ids.get(d["offense"])
            defense_id = team_ids.get(d["defense"])
            if game_id is None or offense_id is None or defense_id is None:
                skipped += 1        # a game we don't track (e.g. two lower-division teams)
                continue

            rows.append((
                game_id,
                d["id"],
                d["driveNumber"],
                offense_id,
                defense_id,
                d["isHomeOffense"],
                d["startPeriod"],
                clock_seconds(d.get("startTime")),
                d.get("endPeriod"),
                clock_seconds(d.get("endTime")),
                clock_seconds(d.get("elapsed")),
                d.get("plays"),
                d.get("yards"),
                d.get("startYardsToGoal"),
                d.get("endYardsToGoal"),
                d["driveResult"],
                d["scoring"],
                d.get("startOffenseScore"),
                d.get("startDefenseScore"),
                d.get("endOffenseScore"),
                d.get("endDefenseScore"),
                is_garbage(d["startPeriod"], d.get("startOffenseScore"), d.get("startDefenseScore")),
            ))

        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO drives (
                    game_id, source_id, drive_number, offense_id, defense_id,
                    is_home_offense, start_period, start_clock_s, end_period, end_clock_s,
                    elapsed_s, plays, yards, start_yards_to_goal, end_yards_to_goal,
                    result, scoring, start_offense_score, start_defense_score,
                    end_offense_score, end_defense_score, is_garbage)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (game_id, source_id) DO UPDATE SET
                    drive_number        = EXCLUDED.drive_number,
                    offense_id          = EXCLUDED.offense_id,
                    defense_id          = EXCLUDED.defense_id,
                    is_home_offense     = EXCLUDED.is_home_offense,
                    start_period        = EXCLUDED.start_period,
                    start_clock_s       = EXCLUDED.start_clock_s,
                    end_period          = EXCLUDED.end_period,
                    end_clock_s         = EXCLUDED.end_clock_s,
                    elapsed_s           = EXCLUDED.elapsed_s,
                    plays               = EXCLUDED.plays,
                    yards               = EXCLUDED.yards,
                    start_yards_to_goal = EXCLUDED.start_yards_to_goal,
                    end_yards_to_goal   = EXCLUDED.end_yards_to_goal,
                    result              = EXCLUDED.result,
                    scoring             = EXCLUDED.scoring,
                    start_offense_score = EXCLUDED.start_offense_score,
                    start_defense_score = EXCLUDED.start_defense_score,
                    end_offense_score   = EXCLUDED.end_offense_score,
                    end_defense_score   = EXCLUDED.end_defense_score,
                    is_garbage          = EXCLUDED.is_garbage
                """,
                rows,
            )

    print(f"drives {year}: {len(rows)} loaded, {skipped} skipped")
    return len(rows), skipped


if __name__ == "__main__":
    import sys

    for arg in sys.argv[1:]:
        load_drives(int(arg))
