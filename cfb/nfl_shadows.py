"""NFL shadow challengers (docs/model-tests.md section 12): paper only, reported only.

Each shadow is built from nfl-v3's raw prediction for the morning (paper.run_nfl passes it in) and saved to
paper_predictions under its own version.  Nothing here writes to predictions, pick_log or overrides, so nfl-v3's
live line, the logged picks and the hand-entered overrides are untouched.

  nfl-v3-auto-override  nfl-v3 plus the Overrides page's suggested QB override (nfl_qbs.qb_out_suggestion),
                        applied whenever the model's starting QB is listed Out or Doubtful in the injury report
                        for that game's week, as loaded before this morning's save.  The week's first
                        report loads Thursday, so at the Monday 6 AM bet time it is identical to nfl-v3: it is
                        informative only for a later bet time (the last save before kickoff).
  nfl-v3-auto-avail     nfl-v3 plus the full availability rule (2026-12-01, docs/nfl-player-availability-2026-12-01.md
                        addendum): the QB suggestion for a model starter listed Out or Doubtful, the QB suggestion x
                        the chance he sits if Questionable, and the non-QB starters' points from nfl_availability
                        (written by the worker the previous morning).  Graded at the latest daily save before kickoff.
  nfl-v3-blend          nfl-v3's spread and total pulled toward the open (the Monday 6:00 AM MT save, books'
                        median): blend = w * v3 + (1 - w) * open, with w fitted on completed earlier seasons only.
"""

import pandas as pd

from cfb import nfl_availability
from cfb.db import connect
from cfb.nfl_qbs import qb_out_suggestion

AUTO_VERSION = "nfl-v3-auto-override"
AVAIL_VERSION = "nfl-v3-auto-avail"
BLEND_VERSION = "nfl-v3-blend"

# Blend weights by season: least squares of (result - Monday line) on (v3 - Monday line), through the origin,
# fitted on every completed earlier season with a Monday line (2018-25 for 2026; 2020 left out), v3 at the
# bet-time starter rule.  Fitted 2026-12-01 (model-tests.md section 12).  Add next season's weights each August.
BLEND_W = {2026: {"spread": -0.017, "total": 0.155}}


def to_points(games, spread, total):
    """predict_games-shaped frame (indexed by game_id) from a spread (away - home) and a total."""
    out = games[["weeks_played"]].copy()
    out["home_pred"] = (total - spread) / 2
    out["away_pred"] = (total + spread) / 2
    return out


# The model's projected starter for each team, where the injury report for that game's week lists him Out or
# Doubtful (the same match the NFL predictions page uses for its QB badges)
STARTERS_OUT_SQL = """
SELECT g.id AS game_id, g.season, g.week, s.team_id, g.home_id = s.team_id AS is_home
FROM games g
JOIN nfl_starters s ON s.game_id = g.id
JOIN nfl_injuries i ON i.season = g.season AND i.week = g.week
                   AND i.team_id = s.team_id AND i.gsis_id = s.qb_id
WHERE g.id = ANY(%(ids)s)
  AND i.report_status IN ('Out', 'Doubtful')
"""


def auto_override(v3, season):
    """nfl-v3 plus the suggested QB override for every model starter listed Out or Doubtful."""
    games = v3.copy()
    with connect() as conn:
        out = conn.execute(STARTERS_OUT_SQL, {"ids": [int(g) for g in games.index]}).fetchall()
    for game_id, game_season, week, team_id, is_home in out:
        suggestion = qb_out_suggestion(game_id, team_id, game_season, week)
        if suggestion is None:
            continue
        side = "home_pred" if is_home else "away_pred"
        games.loc[game_id, side] += suggestion["points"]
    return games[["home_pred", "away_pred", "weeks_played"]]


# The model's projected starter with any status on that week's report, and his final practice status
STARTERS_LISTED_SQL = """
SELECT g.id AS game_id, g.season, g.week, s.team_id, g.home_id = s.team_id AS is_home,
       i.report_status, i.practice_status
FROM games g
JOIN nfl_starters s ON s.game_id = g.id
JOIN nfl_injuries i ON i.season = g.season AND i.week = g.week
                   AND i.team_id = s.team_id AND i.gsis_id = s.qb_id
WHERE g.id = ANY(%(ids)s)
  AND i.report_status IN ('Out', 'Doubtful', 'Questionable')
"""


def auto_avail(v3, season):
    """nfl-v3 plus the full availability rule: QB (Out/Doubtful in full, Questionable x chance he sits) and the
    non-QB starters in nfl_availability.  Each team's score changes; nothing else does."""
    games = v3.copy()
    ids = [int(g) for g in games.index]
    with connect() as conn:
        listed = conn.execute(STARTERS_LISTED_SQL, {"ids": ids}).fetchall()
        sides = {g: (h, a) for g, h, a in conn.execute(
            "SELECT id, home_id, away_id FROM games WHERE id = ANY(%s)", (ids,)).fetchall()}
    for game_id, game_season, week, team_id, is_home, status, practice in listed:
        suggestion = qb_out_suggestion(game_id, team_id, game_season, week)
        if suggestion is None:
            continue
        weight = 1.0 if status in ("Out", "Doubtful") else nfl_availability.p_sit(
            "QB", nfl_availability.PRACTICE.get(practice))
        games.loc[game_id, "home_pred" if is_home else "away_pred"] += weight * suggestion["points"]
    for (game_id, team_id), points in nfl_availability.adjustments(ids).items():
        home_id, away_id = sides[game_id]
        games.loc[game_id, "home_pred" if team_id == home_id else "away_pred"] += points
    return games[["home_pred", "away_pred", "weeks_played"]]


# The open for each game: books' median in the first snapshot with 4+ books from Monday 6:00 AM Mountain of game
# week (the Monday of the week's first kickoff), before kickoff.  Same rule as NFL_PREDICTIONS_SQL's open.
OPENS_SQL = """
WITH wk AS (
    SELECT g.id, g.start_time,
           (date_trunc('week', min(g2.start_time) AT TIME ZONE 'America/Denver') + interval '6 hours')
             AT TIME ZONE 'America/Denver' AS open_from
    FROM games g
    JOIN games g2 ON g2.league = g.league AND g2.season = g.season
                 AND g2.week = g.week AND g2.season_type = g.season_type
    WHERE g.id = ANY(%(ids)s)
    GROUP BY g.id, g.start_time
)
SELECT wk.id, op.spread, op.total
FROM wk
JOIN LATERAL (
    SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY s.spread::float) AS spread,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY s.total::float) AS total
    FROM odds_snapshots s
    WHERE s.game_id = wk.id
      AND s.fetched_at >= wk.open_from
      AND s.fetched_at < wk.start_time
    GROUP BY s.fetched_at
    HAVING count(s.spread) >= 4
    ORDER BY s.fetched_at
    LIMIT 1
) op ON true
WHERE op.spread IS NOT NULL AND op.total IS NOT NULL
"""


def opens(game_ids):
    """{game_id: (open spread, open total)} for the games whose Monday open has been saved."""
    with connect() as conn:
        rows = conn.execute(OPENS_SQL, {"ids": [int(g) for g in game_ids]}).fetchall()
    return {game_id: (spread, total) for game_id, spread, total in rows}


def blend(v3, season):
    """v3 pulled toward the open with this season's fitted weights; only games whose open exists yet."""
    w = BLEND_W[season]         # no weights registered for the season: an error, recorded by the paper runner
    found = opens(v3.index)
    games = v3.loc[[g for g in v3.index if g in found]]
    if games.empty:
        return pd.DataFrame(columns=["home_pred", "away_pred", "weeks_played"])
    open_spread = pd.Series({g: found[g][0] for g in games.index})
    open_total = pd.Series({g: found[g][1] for g in games.index})
    v3_spread = games["away_pred"] - games["home_pred"]
    v3_total = games["away_pred"] + games["home_pred"]
    spread = open_spread + w["spread"] * (v3_spread - open_spread)
    total = open_total + w["total"] * (v3_total - open_total)
    return to_points(games, spread, total)


SHADOWS = {AUTO_VERSION: auto_override, AVAIL_VERSION: auto_avail, BLEND_VERSION: blend}


def expected_rows(version, game_ids):
    """How many games a shadow should cover today (for the paper check): the blend only has games whose open
    has been saved; the auto-override covers every game nfl-v3 does (None = use the usual rule)."""
    if version == BLEND_VERSION:
        return len(opens(game_ids))
    return None
