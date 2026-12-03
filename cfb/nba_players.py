"""NBA player values for nba-v2 (step 2, 2026-12-03): the registered comparison of model-tests.md section 14.

Three ways to measure a player's impact I (change in the team's net rating per 100 possessions while he is on court
instead of a replacement or backup), from his games on earlier days only, weighted by age (half-life 180 days):
  A  box value: our own ridge of team net rating on per-100 box rates, fit on earlier seasons; value - replacement
  B  on-off: on-court margin per 100 minus off-court margin per 100 (from his plus-minus and the team margin)
  C  blend: w x B + (1 - w) x A, w = m / (m + K_C)
Absence cost (points) = I x expected minutes / 48 x expected pace / 100.

    docker compose run --rm -T --no-deps worker python -u -m cfb.nba_players compare     (section 14.2, 2010-2015)
"""

import sys
from collections import deque

import numpy as np
import pandas as pd
from psycopg.rows import dict_row
from sklearn.linear_model import Ridge

from cfb.db import connect

HALF_LIFE_DAYS = 180
BOX_STATS = ["pts", "fga", "fta", "fg3m", "oreb", "dreb", "ast", "tov", "stl", "blk", "pf"]
EXPECTED_GAMES = 10             # expected minutes = mean of his last 10 games played
MIN_EXPECTED = 20               # absences counted for players expected to play 20+ minutes
REPLACEMENT_MPG = 15            # replacement = player-seasons under 15 minutes a game
PLACEBO_P = 0.15
PLACEBO_SEED = 2027

GRID_A = [250, 1000]
GRID_B = [1000, 3000, 8000]
GRID_C = [1000, 3000, 8000]

PLAYER_GAMES_SQL = """
SELECT pg.game_id, pg.player_id, pg.team_id, pg.minutes::float8 AS minutes, pg.plus_minus,
       """ + ", ".join(f"pg.{c}" for c in BOX_STATS) + """,
       g.season, (g.start_time AT TIME ZONE 'America/New_York')::date AS day
FROM nba_player_games pg JOIN games g ON g.id = pg.game_id
WHERE g.league = 'nba' AND g.season_type = 'regular' AND g.season BETWEEN %(first)s AND %(last)s
ORDER BY g.start_time, pg.game_id
"""

TEAM_GAMES_SQL = """
SELECT t.game_id, t.team_id, t.opponent_id, t.is_home, g.season, g.start_time,
       (g.start_time AT TIME ZONE 'America/New_York')::date AS day,
       t.minutes::float8 AS minutes, t.pts, o.pts AS opp_pts,
       """ + ", ".join(f"t.{c} AS team_{c}" for c in BOX_STATS) + """,
       ((t.fga - t.oreb + t.tov + 0.44 * t.fta) + (o.fga - o.oreb + o.tov + 0.44 * o.fta)) / 2.0 AS poss
FROM nba_team_games t
JOIN nba_team_games o ON o.game_id = t.game_id AND o.team_id = t.opponent_id
JOIN games g ON g.id = t.game_id
WHERE g.league = 'nba' AND g.season_type = 'regular' AND g.season BETWEEN %(first)s AND %(last)s
ORDER BY g.start_time, t.game_id
"""


def load(first, last):
    with connect() as conn:
        conn.row_factory = dict_row
        players = pd.DataFrame(conn.execute(PLAYER_GAMES_SQL, {"first": first, "last": last}).fetchall())
        teams = pd.DataFrame(conn.execute(TEAM_GAMES_SQL, {"first": first, "last": last}).fetchall())
    for df in (players, teams):
        df["day"] = pd.to_datetime(df["day"])
    teams["poss"] = teams["poss"].astype(float)
    teams["margin"] = teams["pts"] - teams["opp_pts"]
    return players, teams


def fit_box(teams, season):
    """Ridge of team net rating on per-100 box rates, on every team-game before `season`.  Returns the coefficients."""
    train = teams[teams["season"] < season]
    X = np.column_stack([100 * train["team_" + c] / train["poss"] for c in BOX_STATS])
    y = 100 * train["margin"] / train["poss"]
    return Ridge(alpha=1.0).fit(X, y).coef_


def replacement_rates(players, teams, season):
    """Minutes-weighted per-100 on-court box rates of player-seasons under REPLACEMENT_MPG, seasons before `season`."""
    pg = players[players["season"] < season].merge(
        teams[["game_id", "team_id", "poss", "minutes"]].rename(columns={"minutes": "game_minutes"}),
        on=["game_id", "team_id"])
    pg["on_poss"] = pg["poss"] * pg["minutes"] / pg["game_minutes"]
    per = pg.groupby(["season", "player_id"]).agg(minutes=("minutes", "sum"), games=("game_id", "count"),
                                                  on_poss=("on_poss", "sum"), **{c: (c, "sum") for c in BOX_STATS})
    low = per[per["minutes"] / per["games"] < REPLACEMENT_MPG]
    return np.array([100 * low[c].sum() / low["on_poss"].sum() for c in BOX_STATS])


class PlayerState:
    """Decayed running totals for one player (everything from games on earlier days)."""
    __slots__ = ("day", "minutes", "on_poss", "stats", "pm", "off_margin", "off_poss", "recent", "last_game",
                 "last_team")

    def __init__(self):
        self.day = None
        self.minutes = self.on_poss = self.pm = self.off_margin = self.off_poss = 0.0
        self.stats = np.zeros(len(BOX_STATS))
        self.recent = deque(maxlen=EXPECTED_GAMES)
        self.last_game = self.last_team = None

    def decay_to(self, day):
        if self.day is not None:
            f = 0.5 ** ((day - self.day).days / HALF_LIFE_DAYS)
            self.minutes *= f
            self.on_poss *= f
            self.pm *= f
            self.off_margin *= f
            self.off_poss *= f
            self.stats = self.stats * f
        self.day = day


def walk(players, teams, seasons, residual_games):
    """One pass over every day 2008 -> last season.  For team-games of `seasons`, records each candidate player
    (fresh real absence, any recent absence, or placebo draw) with the raw pieces every setting needs."""
    rng = np.random.default_rng(PLACEBO_SEED)
    state = {}
    team_recent = {}                      # team -> deque of its last 10 game ids
    roster = {}                           # team -> players whose latest game was for this team
    by_day_players = dict(tuple(players.groupby("day")))
    records = []
    beta = rep = None
    current_season = None
    for day, todays in teams.groupby("day", sort=True):
        season = int(todays["season"].iloc[0])
        if season in seasons and season != current_season:
            beta = fit_box(teams, season)
            rep = replacement_rates(players, teams, season)
            current_season = season
        played_today = by_day_players.get(day, pd.DataFrame(columns=players.columns))

        if season in seasons:
            box_today = set(zip(played_today["game_id"], played_today["player_id"]))
            for _, t in todays.iterrows():
                if t["game_id"] not in residual_games:
                    continue
                recent = team_recent.get(t["team_id"], deque())
                prev_game = recent[-1] if recent else None
                for pid in roster.get(t["team_id"], ()):
                    s = state[pid]
                    if s.last_game not in recent or not s.recent:
                        continue
                    expected = float(np.mean(s.recent))
                    if expected < MIN_EXPECTED:
                        continue
                    fresh = s.last_game == prev_game
                    sat = (t["game_id"], pid) not in box_today
                    if sat:
                        kind = "fresh" if fresh else "any"
                    elif fresh and rng.random() < PLACEBO_P:
                        kind = "placebo"
                    else:
                        continue
                    s.decay_to(day)
                    rates = 100 * s.stats / s.on_poss if s.on_poss > 0 else rep
                    value_a = float(beta @ rates - beta @ rep)
                    on = s.pm / s.on_poss if s.on_poss > 0 else 0.0
                    off = s.off_margin / s.off_poss if s.off_poss > 0 else 0.0
                    records.append({"game_id": t["game_id"], "team_id": t["team_id"], "is_home": t["is_home"],
                                    "kind": kind, "player_id": pid, "m": s.minutes, "expected": expected,
                                    "a_raw": value_a, "b_raw": 100 * (on - off)})

        # Add today's games to the running totals
        teams_today = todays.set_index(["game_id", "team_id"])
        for _, p in played_today.iterrows():
            t = teams_today.loc[(p["game_id"], p["team_id"])]
            s = state.setdefault(p["player_id"], PlayerState())
            s.decay_to(day)
            share = p["minutes"] / t["minutes"]
            on_poss = t["poss"] * share
            s.minutes += p["minutes"]
            s.on_poss += on_poss
            s.stats = s.stats + p[BOX_STATS].to_numpy(dtype=float)
            if p["plus_minus"] is not None and not pd.isna(p["plus_minus"]) and share < 1:
                s.pm += p["plus_minus"]
                s.off_margin += t["margin"] - p["plus_minus"]
                s.off_poss += t["poss"] - on_poss
            s.recent.append(p["minutes"])
            if s.last_team is not None and s.last_team != p["team_id"]:
                roster[s.last_team].discard(p["player_id"])
            roster.setdefault(p["team_id"], set()).add(p["player_id"])
            s.last_game, s.last_team = p["game_id"], p["team_id"]
        for _, t in todays.iterrows():
            team_recent.setdefault(t["team_id"], deque(maxlen=10)).append(t["game_id"])
    return pd.DataFrame(records)


def settings_grid():
    out = [("A", ka, None, None) for ka in GRID_A] + [("B", None, kb, None) for kb in GRID_B]
    out += [("C", ka, kb, kc) for ka in GRID_A for kb in GRID_B for kc in GRID_C]
    return out


def impact(rec, method, ka, kb, kc):
    """I per candidate row for one setting."""
    a = rec["a_raw"] * rec["m"] / (rec["m"] + ka) if ka else None
    b = rec["b_raw"] * rec["m"] / (rec["m"] + kb) if kb else None
    if method == "A":
        return a
    if method == "B":
        return b
    w = rec["m"] / (rec["m"] + kc)
    return w * b + (1 - w) * a


def game_x(rec, kinds, games, method, ka, kb, kc):
    """X = cost(away) - cost(home) per game (0 where nobody qualifies), from candidate rows of these kinds."""
    r = rec[rec["kind"].isin(kinds)].copy()
    r["cost"] = impact(r, method, ka, kb, kc) * r["expected"] / 48 * games.loc[r["game_id"], "pace"].to_numpy() / 100
    side = r.groupby(["game_id", "is_home"])["cost"].sum().unstack(fill_value=0.0)
    for col in (True, False):
        if col not in side.columns:
            side[col] = 0.0
    return (side[False] - side[True]).reindex(games.index, fill_value=0.0)


def compare(seasons=range(2010, 2016)):
    """Section 14.2: placebo first, then the choice."""
    from cfb.nba_model import FIRST_SEASON, build_rows, cluster_slope, walk_forward
    from cfb.nba_ratings import SETTINGS

    print("nba-v1 walk-forward residuals (frozen settings)...", flush=True)
    rows = build_rows(SETTINGS, FIRST_SEASON, max(seasons), quiet=True)
    games = walk_forward(rows, list(seasons))
    games["residual"] = (games["home_points"] - games["away_points"]) + games["spread"]
    games["pace"] = rows[rows["is_home"]].set_index("game_id")["exp_pace"].reindex(games.index)

    print("player pass 2008 ->", max(seasons), flush=True)
    players, teams = load(2008, max(seasons))
    rec = walk(players, teams, set(seasons), set(games.index))
    print("candidates:", rec["kind"].value_counts().to_dict(), flush=True)

    results = []
    print("\nsetting                      placebo slope        | fresh absences: n  nba-v1 MAE  MAE  slope")
    for method, ka, kb, kc in settings_grid():
        label = f"{method} K_A {ka} K_B {kb} K_C {kc}"
        xp = game_x(rec, ["placebo"], games, method, ka, kb, kc)
        mp = xp != 0
        bp, sep, _ = cluster_slope(xp[mp], games.loc[mp, "residual"], games.loc[mp, "day"])
        x = game_x(rec, ["fresh"], games, method, ka, kb, kc)
        m = x != 0
        res = games.loc[m, "residual"]
        b, se, _ = cluster_slope(x[m], res, games.loc[m, "day"])
        mae, base = float(np.mean(np.abs(res - x[m]))), float(np.mean(np.abs(res)))
        xa = game_x(rec, ["fresh", "any"], games, method, ka, kb, kc)
        ma = xa != 0
        ba, sea, _ = cluster_slope(xa[ma], games.loc[ma, "residual"], games.loc[ma, "day"])
        maea, basea = (float(np.mean(np.abs(games.loc[ma, "residual"] - xa[ma]))),
                       float(np.mean(np.abs(games.loc[ma, "residual"]))))
        results.append({"label": label, "method": method, "ka": ka or 0, "kb": kb or 0, "kc": kc or 0,
                        "placebo_z": bp / sep, "slope": b, "se": se, "mae": mae, "base": base, "n": int(m.sum())})
        print(f"{label:28s} {bp:+.3f} ± {sep:.3f} (z {bp / sep:+.2f}) | {m.sum():5d}  {base:.3f}  {mae:.3f}  "
              f"{b:+.3f} ± {se:.3f}   | all absences n {ma.sum()} {basea:.3f} -> {maea:.3f}, slope {ba:+.3f} ± {sea:.3f}",
              flush=True)

    worst = max(abs(r["placebo_z"]) for r in results)
    print(f"\nplacebo precondition: largest |z| {worst:.2f} (limit 2.5) -> {'OK' if worst <= 2.5 else 'FAILED'}")
    if worst > 2.5:
        print("stopped before choosing (section 14.2)")
        return None
    ok = [r for r in results if 0.7 <= r["slope"] <= 1.3]
    if not ok:
        print("no setting has a slope between 0.7 and 1.3: nothing chosen (section 14.2)")
        return None
    order = {"C": 0, "A": 1, "B": 2}
    ok.sort(key=lambda r: (round(r["mae"], 3), order[r["method"]], -r["ka"], -r["kb"], -r["kc"]))
    for method in ("A", "B"):
        best = min((r for r in results if r["method"] == method), key=lambda r: r["mae"])
        print(f"best {method}: {best['label']} MAE {best['mae']:.3f}, slope {best['slope']:+.3f} ± {best['se']:.3f}")
    chosen = ok[0]
    print(f"chosen: {chosen['label']} (MAE {chosen['mae']:.3f} vs nba-v1 {chosen['base']:.3f} on {chosen['n']} "
          f"games, slope {chosen['slope']:+.3f} ± {chosen['se']:.3f})")
    return chosen


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "compare":
        compare()
    else:
        sys.exit("usage: python -m cfb.nba_players compare")
