"""NBA points model (nba-v1, step 3; 2026-12-03).  Same shape as cfb/nfl_model.py:  rate each team's offense and
defense (cfb/nba_ratings.py), then turn both teams' ratings into a predicted score for each side, so one model gives
the spread (away - home, negative = home favoured, like lines) and the total.

Each game gives two rows, one per team.  Features:
  - the team's offense ratings against the opponent's defense ratings, and the team's own defense against the
    opponent's offense (full matchup rows, as T1 / nfl-v3)
  - exp_points = expected pace x expected points per possession from those ratings + home edge (basketball's own
    structure: points = possessions x efficiency)
  - home (1 / 0 neutral or bubble / -1), back-to-backs and 3+ days of rest for both teams (from the schedule only)
Market lines are never inputs.  Training leaves out games without crowds (the 2020 bubble, the 2020-21 season);
they are still predicted and reported.

    python -m cfb.nba_model check 2010-2015     walk-forward on the settings seasons, vs the Kaggle close
"""

import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

from cfb.db import connect
from cfb.nba_ratings import BUBBLE_START, METRICS, SETTINGS, expected, load_team_games, season_ratings

MODEL_VERSION = "nba-v1"
FIRST_SEASON = 2008             # first season of NBA box scores (its first days have no ratings)
REST_CAP = 3                    # rest days counted up to this

RATING_FEATURES = ([p + m for p in ("off_", "oppdef_") for m in METRICS]
                   + [p + m for p in ("def_", "oppoff_") for m in METRICS])
SCHEDULE_FEATURES = ["home", "b2b", "opp_b2b", "rested", "opp_rested"]
FEATURES = RATING_FEATURES + ["exp_pace", "exp_points"] + SCHEDULE_FEATURES


def no_crowd(season, start_time):
    """Games without (normal) crowds: the Orlando bubble and the whole 2020-21 season."""
    return season == 2021 or (season == 2020 and start_time >= BUBBLE_START)


def add_rest(games):
    """Days since each team's previous regular-season game (within the season), capped at REST_CAP."""
    games = games.sort_values("start_time")
    prev = games.groupby(["season", "team_id"])["day"].shift()
    games["rest"] = (games["day"] - prev).dt.days.fillna(REST_CAP).clip(upper=REST_CAP).astype(int)
    return games


def season_rows(season, settings, games):
    """Walk-forward feature rows for every game of a season, two rows per game (no game sees its own result)."""
    rest = games.set_index(["game_id", "team_id"])["rest"]
    this = games[games["season"] == season]
    rows = []
    for day, cutoff, ratings, home_edge in season_ratings(season, settings, games):
        for _, r in this[this["day"] == day].iterrows():
            team, opp = r["team_id"], r["opponent_id"]
            if team not in ratings.index or opp not in ratings.index:
                continue
            mine = expected(ratings, home_edge, team, opp, r["home"])
            theirs = expected(ratings, home_edge, opp, team, -r["home"])
            pace = (mine["pace"] + theirs["pace"]) / 2          # one pace per game
            own_rest, opp_rest = rest[(r["game_id"], team)], rest[(r["game_id"], opp)]
            row = {
                "game_id": r["game_id"], "season": season, "day": day, "team_id": team, "opponent_id": opp,
                "is_home": r["is_home"], "points": r["pts"],
                "days_in": (day - this["day"].min()).days,
                "no_crowd": no_crowd(season, r["start_time"]),
                "home": r["home"],
                "b2b": int(own_rest == 1), "opp_b2b": int(opp_rest == 1),
                "rested": int(own_rest >= REST_CAP), "opp_rested": int(opp_rest >= REST_CAP),
                "exp_pace": pace,
                "exp_points": pace * mine["ortg"] / 100,
            }
            for m in METRICS:
                row["off_" + m] = ratings.at[team, "off_" + m]
                row["oppdef_" + m] = ratings.at[opp, "def_" + m]
                row["def_" + m] = ratings.at[team, "def_" + m]
                row["oppoff_" + m] = ratings.at[opp, "off_" + m]
            rows.append(row)
    return pd.DataFrame(rows)


def build_rows(settings=SETTINGS, first_season=FIRST_SEASON, last_season=2026, games=None, quiet=False):
    """Walk-forward rows for every season (about 4 s a season).  `games` = add_rest(load_team_games(...)) to reuse."""
    if games is None:
        games = add_rest(load_team_games(first_season - 1, last_season))
    parts = []
    for season in range(first_season, last_season + 1):
        parts.append(season_rows(season, settings, games))
        if not quiet:
            print(f"  rows {season}: {len(parts[-1])}", flush=True)
    return pd.concat(parts, ignore_index=True)


def train(rows, features=FEATURES):
    """Fit the points model on finished games with crowds."""
    known = rows.dropna(subset=["points"])
    known = known[~known["no_crowd"]]
    model = LinearRegression()
    model.fit(known[features].astype(float), known["points"].astype(float))
    return model


def predict_games(model, rows, features=FEATURES):
    """One row per game: both teams' predicted points, our spread (away - home) and total, and the final score."""
    rows = rows.copy()
    rows["pred"] = model.predict(rows[features].astype(float))
    home = rows[rows["is_home"]].set_index("game_id")
    away = rows[~rows["is_home"]].set_index("game_id")
    games = pd.DataFrame({
        "season": home["season"],
        "day": home["day"],
        "days_in": home["days_in"],
        "no_crowd": home["no_crowd"],
        "home_pred": home["pred"],
        "away_pred": away["pred"],
        "home_points": home["points"],
        "away_points": away["points"],
    }).dropna(subset=["home_pred", "away_pred"])
    games["spread"] = games["away_pred"] - games["home_pred"]
    games["total"] = games["home_pred"] + games["away_pred"]
    return games


def walk_forward(rows, seasons, features=FEATURES):
    """Predict each season with a model trained only on earlier seasons."""
    parts = []
    for season in seasons:
        model = train(rows[rows["season"] < season], features)
        parts.append(predict_games(model, rows[rows["season"] == season], features))
    return pd.concat(parts)


# ------ ------ Settings search (model-tests.md section 13.1) ------ ------

GRID = [
    {"half_life_days": h, "prior_days": p, "last_weight": w, "alpha": a}
    for h in (20, 30, 45, 70)
    for p in (20, 40, 70)
    for w in (0.25, 0.5, 1.0)
    for a in (1, 10)
]
TUNE_SEASONS = range(2010, 2016)        # chosen on these only; 2016-2026 are for judging


def spread_mae(games):
    """Average miss of our spread against the actual margin (no market line involved)."""
    actual = games["away_points"] - games["home_points"]
    return float((actual - games["spread"]).abs().mean())


def choose_settings():
    """Every GRID setting, walk-forward on 2010-2015; lowest pooled spread miss wins.  Ties at 3 decimals: longer
    half-life, then smaller alpha, then larger last_weight, then longer prior_days (as registered)."""
    games = add_rest(load_team_games(FIRST_SEASON - 1, max(TUNE_SEASONS)))
    results = []
    for n, settings in enumerate(GRID, 1):
        rows = build_rows(settings, FIRST_SEASON, max(TUNE_SEASONS), games=games, quiet=True)
        mae = spread_mae(walk_forward(rows, TUNE_SEASONS))
        key = (round(mae, 3), -settings["half_life_days"], settings["alpha"], -settings["last_weight"],
               -settings["prior_days"])
        results.append((key, mae, settings))
        print(f"{n:2d}/{len(GRID)} {settings}: spread miss {mae:.4f}", flush=True)
    results.sort(key=lambda r: r[0])
    print("\nbest ten:")
    for key, mae, settings in results[:10]:
        print(f"  {mae:.4f} {settings}")
    best = results[0][2]
    edges = [k for k, values in (("half_life_days", (20, 70)), ("prior_days", (20, 70)),
                                 ("last_weight", (0.25, 1.0)), ("alpha", (1, 10))) if best[k] in values]
    print(f"\nchosen: {best} (spread miss {results[0][1]:.4f})"
          + (f"; on the grid edge for {', '.join(edges)} (reported, grid not widened)" if edges else ""))
    return best


def kaggle_close(game_ids):
    """Kaggle closing spread and total (home number) for the games, evaluation only."""
    with connect() as conn:
        found = conn.execute(
            "SELECT game_id, spread::float8, over_under::float8 FROM lines "
            "WHERE provider = 'kaggle' AND game_id = ANY(%s)", (list(map(int, game_ids)),)).fetchall()
    return pd.DataFrame(found, columns=["game_id", "close_spread", "close_total"]).set_index("game_id")


def report(games):
    """Per season: our spread / total miss vs the Kaggle close's, and the slope of (result - close) on
    (ours - close) with its SE (positive = our disagreement with the close carries information)."""
    games = games.join(kaggle_close(games.index), how="left")
    margin = games["away_points"] - games["home_points"]            # same sign as the spread
    points = games["home_points"] + games["away_points"]
    print("season     n  spread: ours  close | slope at close      total: ours  close | calib")
    for season, g in games.groupby("season"):
        m = g.index
        ok = g["close_spread"].notna()
        x = (g["spread"] - g["close_spread"])[ok]
        y = (margin[m] - g["close_spread"])[ok]
        b = np.polyfit(x, y, 1)[0]
        se = np.sqrt(np.sum((y - y.mean() - b * (x - x.mean())) ** 2) / (len(x) - 2) / np.sum((x - x.mean()) ** 2))
        calib = np.polyfit(g["spread"], margin[m], 1)[0]            # 1 = our spreads are the right size
        flag = " (no crowds)" if g["no_crowd"].any() else ""
        print(f"{season} {len(g):5d}  {np.mean(np.abs(margin[m] - g['spread'])):11.2f} "
              f"{np.mean(np.abs(y)):6.2f} | {b:+.3f} ± {se:.3f}   "
              f"{np.mean(np.abs(points[m] - g['total'])):11.2f} {np.mean(np.abs(points[m] - g['close_total'])):6.2f}"
              f" | {calib:.2f}{flag}")


def coefficients(model, features=FEATURES):
    """The fitted points-model coefficients, largest first."""
    coefs = pd.Series(model.coef_, index=features)
    return coefs.reindex(coefs.abs().sort_values(ascending=False).index)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "check":
        first, _, last = sys.argv[2].partition("-")
        seasons = list(range(int(first), int(last or first) + 1))
        rows = build_rows(SETTINGS, FIRST_SEASON, max(seasons))
        report(walk_forward(rows, seasons))
        model = train(rows[rows["season"] < max(seasons)])
        print(f"\npoints model trained through {max(seasons) - 1}, schedule coefficients (points):")
        print(coefficients(model)[SCHEDULE_FEATURES + ["exp_points", "exp_pace"]].round(2).to_string())
    elif len(sys.argv) >= 2 and sys.argv[1] == "choose":
        choose_settings()
    else:
        sys.exit("usage: python -m cfb.nba_model check <first>-<last> | choose")
