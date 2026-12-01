"""NFL starters' availability beyond QB (docs/nfl-player-availability-2026-12-01.md, addendum).

For each NFL game in the next 10 days: the non-QB starters listed Out, Doubtful, Questionable or on injured reserve,
each with a weight and a position cost.  Written each morning by the worker into nfl_availability (040); read by the
Overrides page (suggested adjustments) and the nfl-v3-auto-avail shadow.  Display and paper only: never a model input.

  Starter: 50%+ of the snaps in at least 2 of the team's previous 3 games this season, top slots per position
           (nflverse snap counts).  Weeks 1-3 have too few games, so nothing is suggested then.
  Status:  that game week's injury report (nfl_injuries), or IR (RES) in the team's latest weekly roster (nflverse).
  Weight:  1 for Out, Doubtful or IR; for Questionable, the chance he sits by position and final practice status.
  Points:  weight x position cost.  Defensive absences change the opponent's score.  Effects add up.

QBs are left to the QB suggestion (nfl_qbs.qb_out_suggestion).  Costs and sit rates were fitted on 2017-25 and passed
the walk-forward backtest (full rule no worse than QB-only on spread accuracy); refit each August.

    docker compose exec worker python -m cfb.nfl_availability 2026     # compute and save now
"""

import io
import re
import sys
import time

import pandas as pd
from psycopg.rows import dict_row

from cfb.db import connect
from cfb.nflverse import download, team_id as nfl_team

BASE_URL = "https://github.com/nflverse/nflverse-data/releases/download/"
GROUP = {"RB": "RB", "WR": "WR", "TE": "TE", "T": "OL", "G": "OL", "C": "OL", "DE": "EDGE",
         "DT": "IDL", "NT": "IDL", "LB": "LB", "CB": "CB", "FS": "S", "SS": "S"}
SLOTS = {"RB": 1, "WR": 3, "TE": 1, "OL": 5, "EDGE": 2, "IDL": 2, "LB": 2, "CB": 3, "S": 2}
OFFENSE = {"RB", "WR", "TE", "OL"}

# Points per absent starter (shrunk position averages, 2017-25).  Offense: change to the team's own score (negative).
# Defense: change to the opponent's score (positive).
COSTS = {"RB": -0.94, "WR": -0.28, "TE": -0.34, "OL": -0.54,
         "EDGE": 0.51, "IDL": 1.04, "LB": 0.73, "CB": 0.72, "S": 0.04}
# Chance a starter listed Questionable sits (0 snaps), 2017-25: by position and final practice status where the cell
# has 50+ cases, otherwise by practice status alone.  QB/Limited is used by the QB part of the shadow.
P_SIT_CELLS = {
    ("CB", "DNP"): 0.59, ("CB", "Full"): 0.16, ("CB", "Limited"): 0.312,
    ("EDGE", "DNP"): 0.297, ("EDGE", "Limited"): 0.16,
    ("IDL", "DNP"): 0.302, ("IDL", "Limited"): 0.121,
    ("LB", "DNP"): 0.429, ("LB", "Full"): 0.132, ("LB", "Limited"): 0.21,
    ("OL", "DNP"): 0.55, ("OL", "Full"): 0.124, ("OL", "Limited"): 0.255,
    ("QB", "Limited"): 0.459,
    ("RB", "Limited"): 0.188,
    ("S", "DNP"): 0.571, ("S", "Full"): 0.069, ("S", "Limited"): 0.27,
    ("TE", "Limited"): 0.189,
    ("WR", "DNP"): 0.442, ("WR", "Full"): 0.047, ("WR", "Limited"): 0.176,
}
P_SIT_PRACTICE = {"DNP": 0.49, "Limited": 0.233, "Full": 0.106, None: 0.377}
PRACTICE = {"Did Not Participate In Practice": "DNP", "Limited Participation in Practice": "Limited",
            "Full Participation in Practice": "Full"}


def p_sit(group, practice):
    """Chance a starter listed Questionable sits, from his position and final practice status (DNP/Limited/Full)."""
    return P_SIT_CELLS.get((group, practice), P_SIT_PRACTICE.get(practice, P_SIT_PRACTICE[None]))


def norm(name):
    """Name key used to match players across nflverse files: lower case, letters only, no Jr./Sr./II/III."""
    n = re.sub(r"[^a-z ]", "", str(name).lower().replace("-", " "))
    return " ".join(re.sub(r"\b(jr|sr|ii|iii|iv|v)\b", "", n).split())


def fetch(path):
    """One nflverse release file as a DataFrame (GitHub's links sometimes expire: retried)."""
    err = None
    for attempt in range(4):
        try:
            return pd.read_csv(io.StringIO(download(BASE_URL + path).text), low_memory=False)
        except Exception as e:
            err = e
            time.sleep(5 * (attempt + 1))
    raise err


def team_starters(snaps, team_id, before_week):
    """[(group, slot, key, player)] for a team's game in `before_week`, from its previous 3 games this season."""
    played = snaps[(snaps["team_id"] == team_id) & (snaps["week"] < before_week)]
    weeks = sorted(played["week"].unique())[-3:]
    if len(weeks) < 3:
        return []
    last3 = played[played["week"].isin(weeks)]
    out = []
    for group, slots in SLOTS.items():
        rows = last3[last3["group"] == group]
        ranked = []
        for key, p in rows.groupby("key"):
            shares = [p.loc[p["week"] == w, "pct"].max() if (p["week"] == w).any() else 0.0 for w in weeks]
            if sum(s >= 0.5 for s in shares) >= 2:
                ranked.append((sum(shares) / 3, key, p["player"].iloc[-1]))
        for slot, (_, key, player) in enumerate(sorted(ranked, reverse=True)[:slots], start=1):
            out.append((group, slot, key, player))
    return out


UPCOMING_SQL = """
SELECT id AS game_id, season, week, home_id, away_id
FROM games
WHERE league = 'nfl' AND season = %(season)s
  AND start_time > now() AND start_time < now() + interval '10 days'
"""

INJURY_SQL = """
SELECT week, team_id, full_name, report_status, practice_status
FROM nfl_injuries
WHERE season = %(season)s AND week = ANY(%(weeks)s) AND report_status IN ('Out', 'Doubtful', 'Questionable')
"""


def compute(season):
    """Rows for nfl_availability: every flagged non-QB starter in the next 10 days' games."""
    with connect() as conn:
        conn.row_factory = dict_row
        games = conn.execute(UPCOMING_SQL, {"season": season}).fetchall()
        if not games:
            return [], []
        tids = {r["abbreviation"]: r["id"] for r in conn.execute(
            "SELECT abbreviation, id FROM teams WHERE league = 'nfl'").fetchall()}
        weeks = sorted({g["week"] for g in games})
        injuries = conn.execute(INJURY_SQL, {"season": season, "weeks": weeks}).fetchall()

    snaps = fetch(f"snap_counts/snap_counts_{season}.csv")
    snaps["group"] = snaps["position"].map(GROUP)
    snaps = snaps[snaps["group"].notna()].copy()
    snaps["pct"] = snaps["offense_pct"].where(snaps["group"].isin(OFFENSE), snaps["defense_pct"])
    snaps["team_id"] = [nfl_team(tids, t) for t in snaps["team"]]
    snaps["key"] = snaps["player"].map(norm)

    rosters = fetch(f"weekly_rosters/roster_weekly_{season}.csv")
    rosters["team_id"] = [nfl_team(tids, t) for t in rosters["team"]]
    rosters["key"] = rosters["full_name"].map(norm)

    report = {(r["week"], r["team_id"], norm(r["full_name"])): r for r in injuries}
    rows = []
    for g in games:
        for team, opponent in ((g["home_id"], g["away_id"]), (g["away_id"], g["home_id"])):
            team_roster = rosters[(rosters["team_id"] == team) & (rosters["week"] <= g["week"])]
            latest = team_roster[team_roster["week"] == team_roster["week"].max()] if len(team_roster) else team_roster
            on_ir = set(latest.loc[latest["status"] == "RES", "key"])
            for group, slot, key, player in team_starters(snaps, team, g["week"]):
                listed = report.get((g["week"], team, key))
                practice = PRACTICE.get(listed["practice_status"]) if listed else None
                if key in on_ir:
                    status, weight = "IR", 1.0
                elif listed and listed["report_status"] in ("Out", "Doubtful"):
                    status, weight = listed["report_status"], 1.0
                elif listed and listed["report_status"] == "Questionable":
                    status, weight = "Questionable", p_sit(group, practice)
                else:
                    continue
                cost = COSTS[group]
                rows.append({
                    "game_id": g["game_id"], "team_id": team, "player_key": key, "player": player,
                    "position_group": group, "slot": slot, "status": status, "practice": practice,
                    "weight": round(weight, 3), "cost": cost, "points": round(weight * cost, 2),
                    "applies_to": "own" if group in OFFENSE else "opponent",
                    "report_week": g["week"] if listed else None,
                })
    return rows, [g["game_id"] for g in games]


SAVE_SQL = """
INSERT INTO nfl_availability (game_id, team_id, player_key, player, position_group, slot, status, practice,
                              weight, cost, points, applies_to, report_week, loaded_at)
VALUES (%(game_id)s, %(team_id)s, %(player_key)s, %(player)s, %(position_group)s, %(slot)s, %(status)s, %(practice)s,
        %(weight)s, %(cost)s, %(points)s, %(applies_to)s, %(report_week)s, now())
ON CONFLICT (game_id, team_id, player_key, position_group) DO NOTHING
"""


def save(rows, game_ids):
    """Replace these games' rows (a player who is no longer listed drops out)."""
    with connect() as conn:
        conn.execute("DELETE FROM nfl_availability WHERE game_id = ANY(%s)", (game_ids,))
        for r in rows:
            conn.execute(SAVE_SQL, r)
        conn.commit()
    return len(rows)


def run(season):
    """Compute and save; returns (rows saved, games covered)."""
    rows, game_ids = compute(season)
    if game_ids:
        save(rows, game_ids)
    return len(rows), len(game_ids)


# Each team's change to its own score from the availability rows: its own offensive absences, plus the opponent's
# defensive absences
ADJUSTMENTS_SQL = """
SELECT a.game_id,
       CASE WHEN a.applies_to = 'own' THEN a.team_id
            WHEN a.team_id = g.home_id THEN g.away_id ELSE g.home_id END AS scoring_team,
       sum(a.points) AS points
FROM nfl_availability a
JOIN games g ON g.id = a.game_id
WHERE a.game_id = ANY(%(ids)s)
GROUP BY 1, 2
"""


def adjustments(game_ids):
    """{(game_id, team_id): points added to that team's score} for the non-QB availability rule."""
    with connect() as conn:
        rows = conn.execute(ADJUSTMENTS_SQL, {"ids": [int(g) for g in game_ids]}).fetchall()
    return {(game_id, team): float(points) for game_id, team, points in rows}


if __name__ == "__main__":
    saved, covered = run(int(sys.argv[1]))
    print(f"NFL availability: {saved} flagged starters in {covered} upcoming games")
