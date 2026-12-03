"""NBA B1: a market-implied benchmark built only from earlier closing spreads (no basketball data, no scores).
Registered 2026-12-03 for S-MOVE-B (docs/model-tests.md section 13.5) and frozen as written there:

    close = R_away - R_home - H x home          (home = 1, or 0 at neutral sites and in the 2020 bubble)

ridge alpha 10 on the close divided by its SD (no intercept: "no other terms"), fit on the Kaggle closing spreads of
regular-season games that tipped off before the game day's first tip, weighted as nba-v1's ratings: this season
0.5 ** (age / half_life_days), last season last_weight x fade (1 -> 0 over prior_days from opening night).
B1 never sees nba-v1, an open, results, or anything after the cutoff.  Evaluation only.
"""

import numpy as np
import pandas as pd
from psycopg.rows import dict_row
from sklearn.linear_model import Ridge

from cfb.db import connect
from cfb.nba_ratings import BUBBLE_START, SETTINGS

CLOSES_SQL = """
SELECT g.id AS game_id, g.season, g.start_time, (g.start_time AT TIME ZONE 'America/New_York')::date AS day,
       g.home_id, g.away_id, g.neutral_site, l.spread::float8 AS close
FROM games g JOIN lines l ON l.game_id = g.id AND l.provider = 'kaggle'
WHERE g.league = 'nba' AND g.season_type = 'regular' AND g.season BETWEEN %(first)s AND %(last)s
  AND l.spread IS NOT NULL
ORDER BY g.start_time
"""


def load_closes(first, last):
    with connect() as conn:
        conn.row_factory = dict_row
        df = pd.DataFrame(conn.execute(CLOSES_SQL, {"first": first, "last": last}).fetchall())
    df["day"] = pd.to_datetime(df["day"])
    bubble = (df["season"] == 2020) & (df["start_time"] >= BUBBLE_START)
    df["home"] = np.where(df["neutral_site"] | bubble, 0, 1)
    return df


def fit(history, weights, alpha):
    """Ratings R (Series by team) and H from closes: close = R_away - R_home - H x home."""
    teams = sorted(set(history["home_id"]) | set(history["away_id"]))
    index = {t: i for i, t in enumerate(teams)}
    n = len(history)
    X = np.zeros((n, len(teams) + 1))
    X[np.arange(n), history["away_id"].map(index).to_numpy()] += 1
    X[np.arange(n), history["home_id"].map(index).to_numpy()] -= 1
    X[:, -1] = -history["home"].to_numpy()
    y = history["close"].to_numpy()
    sd = y.std()
    model = Ridge(alpha=alpha, fit_intercept=False)
    model.fit(X, y / sd, sample_weight=weights)
    coef = model.coef_ * sd
    return pd.Series(coef[:-1], index=teams), coef[-1]


def season_b1(season, closes, settings=SETTINGS):
    """{game_id: B1 spread} for every game of the season with both teams rated."""
    this = closes[closes["season"] == season]
    last = closes[closes["season"] == season - 1]
    opening = this["day"].min()
    decay = np.log(2) / settings["half_life_days"]
    out = {}
    for day, todays in this.groupby("day", sort=True):
        cutoff = todays["start_time"].min()
        played = this[this["start_time"] < cutoff]
        fade = max(0.0, 1 - (day - opening).days / settings["prior_days"])
        parts, weights = [], []
        if not played.empty:
            parts.append(played)
            weights.append(np.exp(-decay * (day - played["day"]).dt.days.to_numpy()))
        if fade > 0 and not last.empty:
            parts.append(last)
            weights.append(np.full(len(last), settings["last_weight"] * fade))
        if not parts:
            continue
        history = pd.concat(parts, ignore_index=True)
        w = np.concatenate(weights)
        ratings, home_edge = fit(history, w / w.mean(), settings["alpha"])
        for _, g in todays.iterrows():
            if g["home_id"] in ratings.index and g["away_id"] in ratings.index:
                out[g["game_id"]] = ratings[g["away_id"]] - ratings[g["home_id"]] - home_edge * g["home"]
    return out


def b1_spreads(seasons):
    """B1 spread for every game of these seasons (pd.Series by game id)."""
    closes = load_closes(min(seasons) - 1, max(seasons))
    out = {}
    for season in seasons:
        out.update(season_b1(season, closes))
    return pd.Series(out, name="b1_spread")
