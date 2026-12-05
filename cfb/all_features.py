"""Feature groups for the 2027 'everything' paper models and neutral pace (docs/plan-2027.md sections 10.2 and 11).
Never used for a pick; no market input of any kind.  Keyed by Claude at the user's request (2026-12-05).

    v6-all   v6 + every group that showed a real accuracy gain (plan-2027 11.2):
               coach career     coach_career / opp_coach_career: the head coach's shrunk mean residual vs v5 (K = 100)
               T4 batch         paper_features.add_t4_columns (as v6-ht4)
               SP+ prior        last season's final SP+ offense / defense, standardized, faded like the prior inputs
               special teams    st_epa rated (T5a's play types and sign rule), from table plays
               drive metrics    points per scoring opportunity, opportunity rate, start yards-to-goal, rated
               schedule spots   bye, short week, travel km, time zones crossed, second straight road game
               neutral pace     only if its Stage A passes (PACE_IN_V6_ALL)
    v6-pace  v6 + neutral_pace rated as off_ / oppdef_ / def_ / oppoff_ (plan-2027 10.2; Stage A after the Dec 7 queue)

Every rated metric uses the v5 rating machinery (same recency weights, same ridge) through
paper_features.rated_columns.  Cached CFBD responses are read straight from api_responses: a missing season gives
empty values, never an API call.

    docker compose exec -T worker python -m cfb.all_features 2026      # build check (plan-2027 11.2), judges nothing
"""

import sys

import numpy as np
import pandas as pd

from cfb import paper_features as PF
from cfb.db import connect

# cfb.model is imported inside the functions: cfb.model reads the column lists below.
PRIOR_INPUT_WEEKS = 16          # = model.PRIOR_INPUT_WEEKS (checked in build_check)

PACE_IN_V6_ALL = False          # set True only if neutral pace passes its Stage A (plan-2027 10.2), before week 0

# --------------------------------------------------------------------------------------------- shared definitions
# CFBD's garbage-time rule: score margin before the play over 38 in Q2, 28 in Q3, 22 in Q4 (never Q1 / overtime)
GARBAGE_SQL = """(CASE p.period WHEN 2 THEN abs(p.offense_score - p.defense_score) > 38
                                 WHEN 3 THEN abs(p.offense_score - p.defense_score) > 28
                                 WHEN 4 THEN abs(p.offense_score - p.defense_score) > 22
                                 ELSE false END)"""

# T5a's special-teams play types (model-tests.md T5a), exactly as listed there
ST_PLAY_TYPES = [
    "Kickoff", "Kickoff Return (Offense)", "Kickoff Return Touchdown", "Kickoff Team Fumble Recovery",
    "Punt", "Punt Return Touchdown", "Punt Team Fumble Recovery", "Blocked Punt", "Blocked Punt Touchdown",
    "Punt (Safety)", "Field Goal Good", "Field Goal Missed", "Blocked Field Goal", "Blocked Field Goal Touchdown",
    "Missed Field Goal Return",
]

DRIVE_STATS = ["ppo", "opp_rate", "start_ytg"]
SPOT_COLUMNS = ["bye", "short_week", "travel_km", "time_zones", "second_road"]
SP_PRIORS = ["sp_off", "sp_def"]
COACH_K = 100                   # Test 4 / 5A: 100 games of prior toward 0


# ------------------------------------------------------------------------------------- team-game metrics (one row
# per team-game, the team's offense side; rated with the opponent as the defense)
ST_SQL = """
SELECT p.game_id, t.team_id,
       sum(CASE WHEN p.offense_id = t.team_id THEN p.epa ELSE -p.epa END) AS st_epa
FROM plays p
JOIN games g ON g.id = p.game_id
CROSS JOIN LATERAL (VALUES (g.home_id), (g.away_id)) AS t(team_id)
WHERE g.league = 'cfb'
  AND p.period BETWEEN 1 AND 4
  AND p.play_type = ANY(%(types)s)
  AND p.epa IS NOT NULL
GROUP BY p.game_id, t.team_id
"""

# Seconds per play in one-score games (plan-2027 10.2, amended 2026-12-05: from drives, because the play-by-play clock
# often doesn't move between plays before 2024).  Neutral drives: start within 8 points, not garbage time, regulation,
# not starting inside the last 2:00 of Q2 / Q4, not ending at the end of a half or the game, in time_ok games (view
# drive_times' chosen clock).  neutral_pace = drive seconds / plays over those drives; 4+ drives and 20+ plays or missing.
PACE_SQL = """
SELECT t.game_id, t.offense_id AS team_id, (sum(t.drive_s)::float8 / sum(t.plays)) AS neutral_pace
FROM drive_times t
JOIN drives d ON d.id = t.id
JOIN games g ON g.id = t.game_id
WHERE g.league = 'cfb'
  AND t.time_ok
  AND NOT t.is_garbage
  AND t.start_period BETWEEN 1 AND 4
  AND abs(t.start_offense_score - t.start_defense_score) <= 8
  AND NOT (t.start_period IN (2, 4) AND d.start_clock_s <= 120)
  AND t.plays >= 1 AND t.drive_s > 0
  AND t.result NOT IN ('END OF HALF', 'END OF GAME', 'END OF 4TH QUARTER')
GROUP BY t.game_id, t.offense_id
HAVING count(*) >= 4 AND sum(t.plays) >= 20
"""

# Round 4's drive metrics, garbage time out, regulation drives.  Opportunity = a drive that ends at or inside the
# opponent's 40; its points from the score columns (CFBD's 'scoring' flag also counts the defense): TD 7, FG 3.
DRIVES_SQL = """
WITH d AS (
    SELECT d.game_id, d.offense_id AS team_id, d.start_yards_to_goal,
           d.end_yards_to_goal <= 40 AS opportunity,
           CASE WHEN d.end_offense_score - d.start_offense_score >= 6 THEN 7
                WHEN d.end_offense_score - d.start_offense_score = 3 THEN 3
                ELSE 0 END AS points
    FROM drives d
    JOIN games g ON g.id = d.game_id
    WHERE g.league = 'cfb'
      AND NOT d.is_garbage
      AND d.start_period BETWEEN 1 AND 4
)
SELECT game_id, team_id,
       (sum(points) FILTER (WHERE opportunity))::float8 / nullif(count(*) FILTER (WHERE opportunity), 0) AS ppo,
       (count(*) FILTER (WHERE opportunity))::float8 / count(*) AS opp_rate,
       avg(start_yards_to_goal)::float8 AS start_ytg
FROM d
GROUP BY game_id, team_id
"""


def team_game_metric(sql, params=None):
    with connect() as conn:
        return pd.read_sql(sql, conn, params=params)


def all_team_games():
    """paper_features' T4 team-game frame (keys, plays, the 8 T4 stats) plus st_epa, neutral_pace and the drive metrics."""
    tg = PF.t4_team_games()
    for frame in (team_game_metric(ST_SQL, {"types": ST_PLAY_TYPES}), team_game_metric(PACE_SQL),
                  team_game_metric(DRIVES_SQL)):
        tg = tg.merge(frame, on=["game_id", "team_id"], how="left")
    return tg


# ------------------------------------------------------------------------------------------------- schedule spots
SPOT_GAMES_SQL = """
SELECT g.id AS game_id, g.season, g.start_time, g.neutral_site, g.home_id, g.away_id, g.venue_id,
       v.latitude, v.longitude
FROM games g
LEFT JOIN venues v ON v.id = g.venue_id
WHERE g.league = 'cfb'
ORDER BY g.start_time
"""


def km_between(lat1, lon1, lat2, lon2):
    """Great-circle distance in km (NaN if a coordinate is missing)."""
    lat1, lon1, lat2, lon2 = (np.radians(np.asarray(x, float)) for x in (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


def schedule_spots():
    """One row per team-game: bye (rest 12+ days), short_week (rest 5 days or fewer), travel_km (home stadium ->
    game stadium; 0 at home), time_zones (round(|longitude difference| / 15)), second_road (this and the previous
    game both true road games).  A team's home stadium = its most used venue in non-neutral home games that season."""
    with connect() as conn:
        g = pd.read_sql(SPOT_GAMES_SQL, conn)
    sides = pd.concat([
        g.assign(team_id=g["home_id"], road=False),
        g.assign(team_id=g["away_id"], road=~g["neutral_site"]),
    ], ignore_index=True)
    sides["at_home"] = (sides["team_id"] == sides["home_id"]) & ~sides["neutral_site"]
    home_games = sides[sides["at_home"] & sides["latitude"].notna()]
    home_venue = (home_games.groupby(["team_id", "season", "latitude", "longitude"]).size().reset_index(name="n")
                  .sort_values("n", ascending=False).drop_duplicates(["team_id", "season"])
                  .rename(columns={"latitude": "home_lat", "longitude": "home_lon"})[["team_id", "season", "home_lat", "home_lon"]])
    s = sides.merge(home_venue, on=["team_id", "season"], how="left").sort_values(["team_id", "start_time"])
    prev = s.groupby(["team_id", "season"])
    s["rest_days"] = (s["start_time"] - prev["start_time"].shift()).dt.total_seconds() / 86400
    s["prev_road"] = prev["road"].shift().astype("boolean").fillna(False).astype(bool)
    s["bye"] = (s["rest_days"] >= 12).astype(float)
    s["short_week"] = (s["rest_days"] <= 5).astype(float)
    km = km_between(s["home_lat"], s["home_lon"], s["latitude"], s["longitude"])
    s["travel_km"] = np.where(s["at_home"], 0.0, km)
    s["time_zones"] = np.where(s["at_home"], 0.0, np.round(np.abs(s["home_lon"] - s["longitude"]) / 15))
    s["second_road"] = (s["road"] & s["prev_road"]).astype(float)
    for col in ("travel_km", "time_zones"):     # stadium unknown: league average of the column
        s[col] = s[col].fillna(s[col].mean())
    return s[["game_id", "team_id"] + SPOT_COLUMNS]


def add_spot_columns(rows):
    spots = schedule_spots()
    rows = rows.merge(spots, on=["game_id", "team_id"], how="left")
    opp = spots.rename(columns={"team_id": "opponent_id", **{c: "opp_" + c for c in SPOT_COLUMNS}})
    rows = rows.merge(opp, on=["game_id", "opponent_id"], how="left")
    for c in SPOT_COLUMNS:
        rows[c] = rows[c].fillna(0.0)
        rows["opp_" + c] = rows["opp_" + c].fillna(0.0)
    return rows


# ----------------------------------------------------------------------------------------------------- SP+ prior
CACHED_SQL = """
SELECT DISTINCT ON (params->>'year') (params->>'year')::int AS year, body
FROM api_responses
WHERE source = 'cfbd' AND endpoint = %(endpoint)s
ORDER BY params->>'year', fetched_at DESC
"""


def cached(endpoint):
    """{year: body} of the newest stored CFBD response per year (never calls the API)."""
    with connect() as conn:
        return dict(conn.execute(CACHED_SQL, {"endpoint": endpoint}).fetchall())


def sp_priors():
    """{season: DataFrame(team_id, sp_off, sp_def)}: the previous season's final SP+ offense and defense ratings,
    standardized among FBS teams (as priors.py does talent).  The 2027 values need the January 2027 refetch of
    /ratings/sp?year=2026 (the stored 2026 copy is from November)."""
    with connect() as conn:
        fbs = dict(conn.execute("SELECT school, id FROM teams WHERE league = 'cfb' AND classification = 'fbs'").fetchall())
    out = {}
    for year, body in cached("/ratings/sp").items():
        recs = [{"team_id": fbs[r["team"]],
                 "sp_off": (r.get("offense") or {}).get("rating"),
                 "sp_def": (r.get("defense") or {}).get("rating")}
                for r in body if r.get("team") in fbs]
        df = pd.DataFrame(recs, columns=["team_id"] + SP_PRIORS).dropna()
        for c in SP_PRIORS:
            df[c] = (df[c] - df[c].mean()) / df[c].std()
        out[year + 1] = df
    return out


def add_sp_columns(rows):
    """pr_sp_off / pr_sp_def and the opponent's oppr_ versions, faded over PRIOR_INPUT_WEEKS like model.add_prior_inputs."""
    priors = sp_priors()
    parts = []
    for season, sub in rows.groupby("season"):
        p = priors.get(season, pd.DataFrame(columns=["team_id"] + SP_PRIORS))
        own = p.rename(columns={c: "pr_" + c for c in SP_PRIORS})
        opp = p.rename(columns={"team_id": "opponent_id", **{c: "oppr_" + c for c in SP_PRIORS}})
        parts.append(sub.merge(own, on="team_id", how="left").merge(opp, on="opponent_id", how="left"))
    rows = pd.concat(parts, ignore_index=True)
    fade = (1 - rows["weeks_played"] / PRIOR_INPUT_WEEKS).clip(lower=0)
    for c in SP_PRIORS:
        for col in ("pr_" + c, "oppr_" + c):
            rows[col] = rows[col].astype(float).fillna(0.0) * fade
    return rows


# -------------------------------------------------------------------------------------------------- coach career
V5_RESIDUAL_SQL = """
SELECT g.id AS game_id, g.season, g.start_time, g.home_id, g.away_id,
       (g.home_points - g.away_points) - (p.home_points - p.away_points) AS home_residual
FROM predictions p
JOIN games g ON g.id = p.game_id
WHERE p.model_version = 'v5'
  AND g.league = 'cfb'
  AND g.home_points IS NOT NULL
"""


def coach_of_games():
    """One row per (game_id, team_id) with that team's head coach key ('First Last').  Seasons with one coach: that
    coach.  With a confirmed coach_changes row: games before changed_at = the coach who also coached the previous
    season (else the first listed), games after = the other coach, or coach_changes.incoming for hand-entered changes."""
    coaches = cached("/coaches")
    with connect() as conn:
        cfbd_to_id = dict(conn.execute("SELECT cfbd_id, id FROM teams WHERE league = 'cfb'").fetchall())
        school_to_id = dict(conn.execute("SELECT school, id FROM teams WHERE league = 'cfb'").fetchall())
        changes = {(t, s): (at, inc) for t, s, at, inc in conn.execute(
            "SELECT team_id, season, changed_at, incoming FROM coach_changes WHERE status = 'confirmed'").fetchall()}
        games = pd.read_sql("SELECT id AS game_id, season, start_time, home_id, away_id FROM games WHERE league = 'cfb'", conn)
    by_team_season = {}
    for year, body in coaches.items():
        for c in body:
            name = f"{c.get('firstName', '')} {c.get('lastName', '')}".strip()
            for s in c.get("seasons", []):
                if s.get("year") != year:
                    continue
                team = cfbd_to_id.get(s.get("teamId")) or school_to_id.get(s.get("school"))
                if team is not None:
                    by_team_season.setdefault((team, year), []).append(name)
    sides = pd.concat([games.assign(team_id=games["home_id"]), games.assign(team_id=games["away_id"])], ignore_index=True)
    keys = []
    for team, season, start in zip(sides["team_id"], sides["season"], sides["start_time"]):
        names = by_team_season.get((team, season), [])
        change = changes.get((team, season))
        if change is None or start <= change[0]:
            before = by_team_season.get((team, season - 1), [])
            keys.append(next((n for n in names if n in before), names[0] if names else None))
        else:
            later = [n for n in names if n not in by_team_season.get((team, season - 1), [])]
            keys.append(later[0] if later else (change[1] or None))
    sides["coach"] = keys
    return sides[["game_id", "team_id", "coach"]]


def add_coach_columns(rows):
    """coach_career = sum of the coach's team residuals vs v5 in seasons before this one / (games + K); 0 with no
    history.  Residual = team margin - v5's predicted team margin (stored v5 rows, walk-forward from 2018; 2020 left
    out, as in Test 4).  opp_coach_career = the opponent's."""
    with connect() as conn:
        res = pd.read_sql(V5_RESIDUAL_SQL, conn)
    res = res[res["season"] != 2020]
    team_res = pd.concat([
        res.assign(team_id=res["home_id"], residual=res["home_residual"]),
        res.assign(team_id=res["away_id"], residual=-res["home_residual"]),
    ], ignore_index=True)[["game_id", "team_id", "season", "residual"]]
    coach = coach_of_games()
    team_res = team_res.merge(coach, on=["game_id", "team_id"]).dropna(subset=["coach"])
    per_season = team_res.groupby(["coach", "season"])["residual"].agg(["sum", "count"]).reset_index()
    values = {}
    for season in sorted(rows["season"].unique()):
        earlier = per_season[per_season["season"] < season].groupby("coach")[["sum", "count"]].sum()
        values[season] = (earlier["sum"] / (earlier["count"] + COACH_K)).to_dict()
    rows = rows.merge(coach, on=["game_id", "team_id"], how="left")
    rows["coach_career"] = [values[s].get(c, 0.0) for s, c in zip(rows["season"], rows["coach"])]
    opp = rows[["game_id", "team_id", "coach_career"]].rename(
        columns={"team_id": "opponent_id", "coach_career": "opp_coach_career"})
    return rows.drop(columns=["coach"]).merge(opp, on=["game_id", "opponent_id"], how="left").fillna(
        {"coach_career": 0.0, "opp_coach_career": 0.0})


# ------------------------------------------------------------------------------------------------- column lists
COACH_FEATURES = ["coach_career", "opp_coach_career"]
SP_FEATURES = ["pr_" + c for c in SP_PRIORS] + ["oppr_" + c for c in SP_PRIORS]
ST_FEATURES = ["off_st_epa", "oppdef_st_epa"]
DRIVE_FEATURES = ["off_" + s for s in DRIVE_STATS] + ["oppdef_" + s for s in DRIVE_STATS]
SPOT_FEATURES = SPOT_COLUMNS + ["opp_" + c for c in SPOT_COLUMNS]
PACE_FEATURES = ["off_neutral_pace", "oppdef_neutral_pace", "def_neutral_pace", "oppoff_neutral_pace"]
ALL_FEATURES = (COACH_FEATURES + PF.T4_FEATURES + SP_FEATURES + ST_FEATURES + DRIVE_FEATURES + SPOT_FEATURES
                + (PACE_FEATURES if PACE_IN_V6_ALL else []))


def add_pace_columns(rows, tg=None):
    """v6-pace (plan-2027 10.2): neutral_pace rated, with the T1 matchup pair (own defense, opponent offense)."""
    tg = all_team_games() if tg is None else tg
    return PF.rated_columns(rows, tg, ["neutral_pace"], matchup=True)


def add_all_columns(rows):
    """rows (from model.build_rows) plus every v6-all column (plan-2027 11.2).  The T4 columns come out identical to
    v6-ht4's (same frame, same rating code); the rest are rated in the same pass."""
    tg = all_team_games()
    rows = PF.rated_columns(rows, tg, list(PF.T4_STATS) + ["st_epa"] + DRIVE_STATS)
    if PACE_IN_V6_ALL:
        rows = add_pace_columns(rows, tg)
    rows = add_spot_columns(rows)
    rows = add_sp_columns(rows)
    return add_coach_columns(rows)


# --------------------------------------------------------------------------------------- build check (11.2 / 10.2)
def build_check(season):
    """plan-2027 11.2's build check: coverage of every group by season, alpha chosen, line SD and correlation with v6
    on this season's games, mean |diff| of v6-ridge vs v6.  Nothing is compared with results or lines."""
    from cfb import model
    assert model.PRIOR_INPUT_WEEKS == PRIOR_INPUT_WEEKS, "all_features.PRIOR_INPUT_WEEKS out of step with cfb.model"
    rows = model.build_rows(season)
    all_rows = add_all_columns(rows)
    print("coverage (share of rows with a non-default value), by season:")
    groups = {"coach": COACH_FEATURES[:1], "T4": PF.T4_FEATURES[:1], "SP+": SP_FEATURES[:1], "special teams": ST_FEATURES[:1],
              "drives": DRIVE_FEATURES[:1], "spots": ["travel_km"]}
    cov = pd.DataFrame({g: all_rows.groupby("season")[cols[0]].apply(lambda s: float((s.fillna(0) != 0).mean()))
                        for g, cols in groups.items()})
    print(cov.round(3).to_string())
    tg = all_team_games()
    print("neutral_pace team-games with a value, by season:",
          tg.dropna(subset=["neutral_pace"]).groupby("season").size().to_dict())
    lines = {}
    for version, r in (("v6", rows), ("v6-ridge", rows), ("v6-all", all_rows)):
        pred = model.pair_predictions(model.train(r[r["season"] < season], version, season), r[r["season"] == season], version)
        lines[version] = (pred["away_points"] - pred["home_points"]).values
        if version != "v6":
            print(f"{version}: alpha {model.LAST_ALPHA.get(version)}")
    print(f"{season} games: {len(lines['v6'])}; line SD v6 {lines['v6'].std():.2f}, v6-ridge {lines['v6-ridge'].std():.2f}, "
          f"v6-all {lines['v6-all'].std():.2f}")
    print(f"correlation with v6: v6-ridge {np.corrcoef(lines['v6'], lines['v6-ridge'])[0, 1]:.4f}, "
          f"v6-all {np.corrcoef(lines['v6'], lines['v6-all'])[0, 1]:.4f}")
    print(f"mean |v6-ridge - v6| {np.abs(lines['v6-ridge'] - lines['v6']).mean():.3f}, "
          f"mean |v6-all - v6| {np.abs(lines['v6-all'] - lines['v6']).mean():.3f}")


if __name__ == "__main__":
    build_check(int(sys.argv[1]))
