"""Men's college basketball opponent-adjusted team ratings (phase 2, step 2; 2026-12-04).

The NBA's method (cfb/nba_ratings.py) with college basketball's differences:

    metric for a team's offense in a game = offense strength + opponent's defense strength + home edge

fitted by ridge regression, weighted toward recent games, before each GAME DAY (US Eastern date): every game on a day
sees only games from earlier days.  Recency is measured in days.  What's different from the NBA:
  - About 360 Division I teams (30 in the NBA), so the design matrix is sparse (scipy) and solved with sparse_cg.
  - Lower-division opponents (no Division I conference that season: games.home_/away_classification is NULL) play
    one or two D-I games each, too few to rate.  They are pooled into one pseudo-team, NON_D1, per fit (CLAUDE.md:
    "group or down-weight FCS opponents").
  - Possessions = FGA - OREB + TOV + 0.475 x FTA (the usual college free-throw factor; the NBA uses 0.44), averaged
    over both teams; pace is per 40 minutes (overtime games last 45, 50, ...).
  - Neutral sites (early-season events, conference tournaments, the NCAA tournament) get no home edge.

Metrics never mix with football's or the NBA's: these come from cbb_team_games only.

Usage:  for day, cutoff, ratings, home_edge in season_ratings(2015, SETTINGS): ...
        python -m cfb.cbb_ratings check 2010-2015     (one-step-ahead check against season-to-date averages)
"""

import sys

import numpy as np
import pandas as pd
from psycopg.rows import dict_row
from scipy import sparse
from sklearn.linear_model import Ridge

from cfb.db import connect

NON_D1 = -1          # the pooled lower-division opponent

# Offense-side metrics, each rated for offense (what this team produces) and defense (what it allows)
METRICS = [
    "ortg",       # points per 100 possessions
    "pace",       # possessions per 40 minutes (a game property: both teams share it)
    "efg",        # effective FG%: (FGM + 0.5 x 3PM) / FGA
    "tov_pct",    # turnovers per possession
    "orb_pct",    # offensive rebounds / (own OREB + opponent DREB)
    "ft_rate",    # free throws made per field-goal attempt
    "fg3a_rate",  # share of field-goal attempts from three (style)
]

# FROZEN 2026-12-04 (model-tests.md section 15.3): chosen from a 72-setting grid on 2010-2015 only, lowest pooled
# spread miss vs results (8.5484).  On the grid edge for all four settings: reported, grid not widened (as registered).
SETTINGS = {
    "half_life_days": 90,   # a game this many days old counts half as much as yesterday's
    "prior_days": 70,       # last season's games fade from full weight to 0 over this many days of the new season
    "last_weight": 0.25,    # weight of last season's games (before the fade) relative to a game played today
    "alpha": 2.0,           # ridge shrinkage toward the league average
}

TEAM_GAMES_SQL = """
SELECT g.id AS game_id, g.season, g.season_type, g.start_time,
       (g.start_time AT TIME ZONE 'America/New_York')::date AS day,
       n.team_id, n.opponent_id, n.is_home, g.neutral_site, n.minutes,
       COALESCE((CASE WHEN n.is_home THEN g.home_classification ELSE g.away_classification END) = 'd1', false) AS team_d1,
       COALESCE((CASE WHEN n.is_home THEN g.away_classification ELSE g.home_classification END) = 'd1', false) AS opp_d1,
       n.pts, n.fgm, n.fga, n.fg3m, n.fg3a, n.ftm, n.fta, n.oreb, n.tov,
       o.dreb AS opp_dreb,
       n.fga - n.oreb + n.tov + 0.475 * n.fta AS own_poss,
       o.fga - o.oreb + o.tov + 0.475 * o.fta AS opp_poss
FROM cbb_team_games n
JOIN cbb_team_games o ON o.game_id = n.game_id AND o.team_id = n.opponent_id
JOIN games g ON g.id = n.game_id
WHERE g.league = 'cbb' AND g.season BETWEEN %(first)s AND %(last)s
ORDER BY g.start_time, g.id, n.team_id
"""


def load_team_games(first_season, last_season):
    """Every team-game (one row per team per game) in the seasons, with the per-game metrics computed.
    `team` / `opp` = the ids the ratings use (lower-division sides become NON_D1); team_id / opponent_id stay real."""
    with connect() as conn:
        conn.row_factory = dict_row
        rows = conn.execute(TEAM_GAMES_SQL, {"first": first_season, "last": last_season}).fetchall()
    df = pd.DataFrame(rows)
    for col in ["minutes", "own_poss", "opp_poss"]:
        df[col] = df[col].astype(float)

    df["poss"] = (df["own_poss"] + df["opp_poss"]) / 2
    df["ortg"] = 100 * df["pts"] / df["poss"]
    df["pace"] = df["poss"] * 40 / df["minutes"]
    df["efg"] = (df["fgm"] + 0.5 * df["fg3m"]) / df["fga"]
    df["tov_pct"] = df["tov"] / df["poss"]
    df["orb_pct"] = df["oreb"] / (df["oreb"] + df["opp_dreb"])
    df["ft_rate"] = df["ftm"] / df["fga"]
    df["fg3a_rate"] = df["fg3a"] / df["fga"]

    df["team"] = np.where(df["team_d1"], df["team_id"], NON_D1)
    df["opp"] = np.where(df["opp_d1"], df["opponent_id"], NON_D1)
    df["home"] = np.where(df["neutral_site"], 0, np.where(df["is_home"], 1, -1))
    df["day"] = pd.to_datetime(df["day"])
    return df


def fit_ratings(df, weights, alpha):
    """One ridge fit for all metrics at once (same rows and weights).

    Returns (ratings, home_edge): ratings has off_<metric> = expected value for this offense against an average
    defense on a neutral floor, def_<metric> = expected value this defense allows to an average offense (index =
    team ids, NON_D1 included when it played); home_edge = the home team's edge per metric (the away team gets minus).
    """
    teams = sorted(set(df["team"]) | set(df["opp"]))
    index = {t: i for i, t in enumerate(teams)}
    n, k = len(df), len(teams)
    rows = np.repeat(np.arange(n), 3)
    cols = np.column_stack([df["team"].map(index).to_numpy(),
                            k + df["opp"].map(index).to_numpy(),
                            np.full(n, 2 * k)]).ravel()
    vals = np.column_stack([np.ones(n), np.ones(n), df["home"].to_numpy(dtype=float)]).ravel()
    X = sparse.csr_matrix((vals, (rows, cols)), shape=(n, 2 * k + 1))

    # Standardise the targets so one alpha means the same shrinkage for every metric, then scale back
    y = df[METRICS].to_numpy(dtype=float)
    mean, sd = y.mean(axis=0), y.std(axis=0)
    model = Ridge(alpha=alpha, solver="sparse_cg", tol=1e-6)
    model.fit(X, (y - mean) / sd, sample_weight=weights)
    coef = model.coef_.T * sd                          # rows = columns of X, columns = metrics
    base = model.intercept_ * sd + mean

    off = pd.DataFrame(base + coef[:k], index=teams, columns=["off_" + m for m in METRICS])
    dfn = pd.DataFrame(base + coef[k:2 * k], index=teams, columns=["def_" + m for m in METRICS])
    home_edge = pd.Series(coef[-1], index=METRICS)
    return off.join(dfn), home_edge


def season_ratings(season, settings=SETTINGS, games=None):
    """Walk forward through one season: yields (day, cutoff, ratings, home_edge) before each game day.

    cutoff = the day's first tip-off; only games that started before it are used.  Last season's games are mixed in
    with weight last_weight x fade, fade going 1 -> 0 over prior_days days from the season's first game day.  `games` =
    output of load_team_games covering season - 1 and season (loaded here if not given).
    """
    if games is None:
        games = load_team_games(season - 1, season)
    this = games[games["season"] == season]
    last = games[games["season"] == season - 1]
    if this.empty:
        return
    opening = this["day"].min()

    for day, todays in this.groupby("day", sort=True):
        cutoff = todays["start_time"].min()
        rated = ratings_at(day, cutoff, this, last, opening, settings)
        if rated is None:
            continue                    # first day of our first season: nothing to rate on
        yield (day, cutoff) + rated


def ratings_at(day, cutoff, this, last, opening, settings=SETTINGS):
    """(ratings, home_edge) for game day `day` from this season's games that started before `cutoff` and last season's
    games (faded), or None when there is nothing to rate on.  `opening` = this season's first game day.  Shared by the
    walk-forward (season_ratings) and, later, live predictions, so both rate teams the same way."""
    decay = np.log(2) / settings["half_life_days"]
    played = this[this["start_time"] < cutoff]
    fade = max(0.0, 1 - (day - opening).days / settings["prior_days"])

    parts, weights = [], []
    if not played.empty:
        age = (day - played["day"]).dt.days.to_numpy()
        parts.append(played)
        weights.append(np.exp(-decay * age))
    if fade > 0 and not last.empty:
        parts.append(last)
        weights.append(np.full(len(last), settings["last_weight"] * fade))
    if not parts:
        return None
    history = pd.concat(parts, ignore_index=True)
    w = np.concatenate(weights)
    w = w * history["poss"].to_numpy() / history["poss"].mean()     # longer games tell us a little more
    return fit_ratings(history, w / w.mean(), settings["alpha"])


def rating_id(team_id, is_d1):
    """The id a team is rated under: its own when Division I that season, else the pooled NON_D1."""
    return team_id if is_d1 else NON_D1


def expected(ratings, home_edge, team, opponent, home):
    """Expected metrics for `team`'s offense against `opponent`'s defense (rating ids; home = 1, 0 neutral, -1 away).

    off + def both contain the league average once, so it is taken away once (the mean over rated D-I teams)."""
    d1 = ratings.drop(index=NON_D1, errors="ignore")
    avg = {m: d1["off_" + m].mean() for m in METRICS}
    return {m: ratings.at[team, "off_" + m] + ratings.at[opponent, "def_" + m] - avg[m] + home * home_edge[m]
            for m in METRICS}


# ---------- check: do the ratings predict the next day's games better than raw averages? ----------

def check(seasons, settings=SETTINGS):
    """One step ahead: before each game day, predict each team-game's metrics (a) from the ratings, (b) from the
    team's own season-to-date average for offense + its opponent's average allowed - league average (no opponent
    adjustment, no recency).  Reports mean absolute error per metric, games from day 15 of each season on, both
    sides rated (seen before the day)."""
    games = load_team_games(min(seasons) - 1, max(seasons))
    for season in seasons:
        errors = {m: [] for m in METRICS}
        naive = {m: [] for m in METRICS}
        this = games[games["season"] == season]
        opening = this["day"].min()
        homes = []
        for day, cutoff, ratings, home_edge in season_ratings(season, settings, games):
            if (day - opening).days < 15:
                continue
            played = this[this["start_time"] < cutoff]
            off_avg = played.groupby("team")[METRICS].mean()
            def_avg = played.groupby("opp")[METRICS].mean()
            league = played[METRICS].mean()
            homes.append(home_edge["ortg"])
            for r in this[this["day"] == day].itertuples(index=False):
                if (r.team not in ratings.index or r.opp not in ratings.index
                        or r.team not in off_avg.index or r.opp not in def_avg.index):
                    continue
                e = expected(ratings, home_edge, r.team, r.opp, r.home)
                for m in METRICS:
                    actual = getattr(r, m)
                    errors[m].append(abs(actual - e[m]))
                    naive[m].append(abs(actual - (off_avg.at[r.team, m] + def_avg.at[r.opp, m] - league[m])))
        parts = [f"{m} {np.mean(errors[m]):.4g} vs {np.mean(naive[m]):.4g}" for m in METRICS]
        print(f"{season}: n {len(errors['ortg'])}, home ortg edge {np.mean(homes):+.2f} | " + " | ".join(parts),
              flush=True)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "check":
        first, _, last = sys.argv[2].partition("-")
        check(list(range(int(first), int(last or first) + 1)))
    else:
        sys.exit("usage: python -m cfb.cbb_ratings check <first>-<last>")
