"""Men's college basketball points model (phase 2, step 3; 2026-12-04).  Same shape as cfb/nba_model.py: rate each
team's offense and defense (cfb/cbb_ratings.py), then turn both teams' ratings into a predicted score for each side,
so one model gives the spread (away - home, negative = home favoured, like lines) and the total.

Each game gives two rows, one per team.  Features:
  - the team's offense ratings against the opponent's defense ratings, and the team's own defense against the
    opponent's offense (full matchup rows, as T1 / nfl-v3 / nba-v1)
  - exp_points = expected pace x expected points per possession from those ratings + home edge
  - home (1 / 0 neutral / -1), a back-to-back (1 day of rest) and a long rest (REST_CAP+ days) for both teams,
    from the schedule only
Market lines are never inputs.

Training uses Division I vs Division I games with crowds only: games against the pooled lower-division team (NON_D1)
are predicted but are noisy blowouts that rarely have a line, and 2020-21 (few or no crowds) is predicted and reported
but not trained on.

    python -m cfb.cbb_model check 2010-2015     walk-forward on the settings seasons, no lines (step 3)
    python -m cfb.cbb_model choose              settings grid on 2010-2015 (model-tests.md section 15.1)

Settings are PROVISIONAL (cbb_ratings.SETTINGS); step 4 chooses them on early seasons only, registered first.
"""

import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

from cfb.cbb_ratings import METRICS, NON_D1, SETTINGS, load_team_games, season_ratings

MODEL_VERSION = "cbb-v1"
FIRST_SEASON = 2008             # first season of box scores (its first days have no ratings: no 2007 data)
REST_CAP = 5                    # rest days counted up to this; college teams play about twice a week

RATING_FEATURES = ([p + m for p in ("off_", "oppdef_") for m in METRICS]
                   + [p + m for p in ("def_", "oppoff_") for m in METRICS])
SCHEDULE_FEATURES = ["home", "b2b", "opp_b2b", "rested", "opp_rested"]
FEATURES = RATING_FEATURES + ["exp_pace", "exp_points"] + SCHEDULE_FEATURES


def no_crowd(season):
    """2020-21: most games had few or no fans."""
    return season == 2021


def add_rest(games):
    """Days since each team's previous game in the same season, capped at REST_CAP (first game = REST_CAP)."""
    games = games.sort_values("start_time")
    prev = games.groupby(["season", "team_id"])["day"].shift()
    games["rest"] = (games["day"] - prev).dt.days.fillna(REST_CAP).clip(upper=REST_CAP).astype(int)
    return games


def day_rows(todays, ratings, home_edge, opening, season):
    """Feature rows for one game day's team-games, all at once (shared with live predictions later).

    `todays` = rows of add_rest(load_team_games(...)) for the day (or the same columns for upcoming games, with
    pts = NaN).  Rows whose team or opponent has no rating yet are dropped."""
    rated = todays[todays["team"].isin(ratings.index) & todays["opp"].isin(ratings.index)]
    if rated.empty:
        return pd.DataFrame()
    d1 = ratings.drop(index=NON_D1, errors="ignore")
    team = ratings.loc[rated["team"].to_numpy()].reset_index(drop=True)
    opp = ratings.loc[rated["opp"].to_numpy()].reset_index(drop=True)
    home = rated["home"].to_numpy(dtype=float)

    mine, theirs = {}, {}
    for m in METRICS:
        avg = d1["off_" + m].mean()
        mine[m] = team["off_" + m].to_numpy() + opp["def_" + m].to_numpy() - avg + home * home_edge[m]
        theirs[m] = opp["off_" + m].to_numpy() + team["def_" + m].to_numpy() - avg - home * home_edge[m]
    pace = (mine["pace"] + theirs["pace"]) / 2

    rows = pd.DataFrame({
        "game_id": rated["game_id"].to_numpy(), "season": season, "day": rated["day"].to_numpy(),
        "team_id": rated["team_id"].to_numpy(), "opponent_id": rated["opponent_id"].to_numpy(),
        "is_home": rated["is_home"].to_numpy(), "points": rated["pts"].to_numpy(dtype=float),
        "days_in": (rated["day"] - opening).dt.days.to_numpy(),
        "no_crowd": no_crowd(season),
        "both_d1": (rated["team"] != NON_D1).to_numpy() & (rated["opp"] != NON_D1).to_numpy(),
        "season_type": rated["season_type"].to_numpy(),
        "home": home,
        "b2b": (rated["rest"] == 1).to_numpy().astype(int), "opp_b2b": (rated["opp_rest"] == 1).to_numpy().astype(int),
        "rested": (rated["rest"] >= REST_CAP).to_numpy().astype(int),
        "opp_rested": (rated["opp_rest"] >= REST_CAP).to_numpy().astype(int),
        "exp_pace": pace,
        "exp_points": pace * mine["ortg"] / 100,
    })
    for m in METRICS:
        rows["off_" + m] = team["off_" + m].to_numpy()
        rows["oppdef_" + m] = opp["def_" + m].to_numpy()
        rows["def_" + m] = team["def_" + m].to_numpy()
        rows["oppoff_" + m] = opp["off_" + m].to_numpy()
    return rows


def season_rows(season, settings, games):
    """Walk-forward feature rows for every game of a season, two rows per game (no game sees its own result)."""
    this = games[games["season"] == season]
    if this.empty:
        return pd.DataFrame()
    opening = this["day"].min()
    parts = [day_rows(this[this["day"] == day], ratings, home_edge, opening, season)
             for day, cutoff, ratings, home_edge in season_ratings(season, settings, games)]
    parts = [p for p in parts if not p.empty]
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def load_games(first_season, last_season):
    """Team-games with rest for both sides (rest = this team's, opp_rest = the opponent's)."""
    games = add_rest(load_team_games(first_season, last_season))
    rest = games.set_index(["game_id", "team_id"])["rest"]
    games["opp_rest"] = rest.reindex(pd.MultiIndex.from_arrays([games["game_id"], games["opponent_id"]])).to_numpy()
    return games


def build_rows(settings=SETTINGS, first_season=FIRST_SEASON, last_season=2026, games=None, quiet=False):
    """Walk-forward rows for every season.  `games` = load_games(first_season - 1, last_season) to reuse."""
    if games is None:
        games = load_games(first_season - 1, last_season)
    parts = []
    for season in range(first_season, last_season + 1):
        parts.append(season_rows(season, settings, games))
        if not quiet:
            print(f"  rows {season}: {len(parts[-1])}", flush=True)
    return pd.concat(parts, ignore_index=True)


def train(rows, features=FEATURES):
    """Fit the points model on finished Division I vs Division I games with crowds."""
    known = rows.dropna(subset=["points"])
    known = known[~known["no_crowd"] & known["both_d1"]]
    model = LinearRegression()
    model.fit(known[features].astype(float), known["points"].astype(float))
    return model


def predict_games(model, rows, features=FEATURES):
    """One row per game: both teams' predicted points, our spread (away - home) and total, the final score, and the
    raw ratings-only numbers (exp_points, no regression) for comparison."""
    rows = rows.copy()
    rows["pred"] = model.predict(rows[features].astype(float))
    home = rows[rows["is_home"]].set_index("game_id")
    away = rows[~rows["is_home"]].set_index("game_id")
    games = pd.DataFrame({
        "season": home["season"], "day": home["day"], "days_in": home["days_in"], "no_crowd": home["no_crowd"],
        "both_d1": home["both_d1"], "season_type": home["season_type"], "neutral": home["home"] == 0,
        "home_pred": home["pred"], "away_pred": away["pred"],
        "home_raw": home["exp_points"], "away_raw": away["exp_points"],
        "home_points": home["points"], "away_points": away["points"],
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


# ------ ------ Settings search (model-tests.md section 15.1) ------ ------

GRID = [
    {"half_life_days": h, "prior_days": p, "last_weight": w, "alpha": a}
    for h in (30, 45, 60, 90)
    for p in (20, 40, 70)
    for w in (0.25, 0.5, 1.0)
    for a in (2, 10)
]
GRID_EDGES = {"half_life_days": (30, 90), "prior_days": (20, 70), "last_weight": (0.25, 1.0), "alpha": (2, 10)}
TUNE_SEASONS = range(2010, 2016)        # chosen on these only; 2016-2026 are for judging
WORKERS = 6                             # settings run side by side (devGray has 8 cores)

_grid_games = None                      # the team-games, loaded once and shared with the worker processes by fork


def spread_mae(games):
    """Average miss of our spread against the actual margin, Division I vs Division I games (no market line)."""
    g = games[games["both_d1"]]
    return float(((g["away_points"] - g["home_points"]) - g["spread"]).abs().mean())


def grid_point(settings):
    """Pooled 2010-2015 walk-forward spread miss for one setting."""
    rows = build_rows(settings, FIRST_SEASON, max(TUNE_SEASONS), games=_grid_games, quiet=True)
    return settings, spread_mae(walk_forward(rows, TUNE_SEASONS))


def choose_settings():
    """Every GRID setting, walk-forward on 2010-2015; lowest pooled spread miss wins.  Ties at 3 decimals: longer
    half-life, then larger alpha, then smaller last_weight, then longer prior_days (as registered)."""
    global _grid_games
    import multiprocessing
    _grid_games = load_games(FIRST_SEASON - 1, max(TUNE_SEASONS))
    results = []
    with multiprocessing.get_context("fork").Pool(WORKERS) as pool:
        for n, (settings, mae) in enumerate(pool.imap_unordered(grid_point, GRID), 1):
            key = (round(mae, 3), -settings["half_life_days"], -settings["alpha"], settings["last_weight"],
                   -settings["prior_days"])
            results.append((key, mae, settings))
            print(f"{n:2d}/{len(GRID)} {settings}: spread miss {mae:.4f}", flush=True)
    results.sort(key=lambda r: r[0])
    print("\nbest ten:")
    for key, mae, settings in results[:10]:
        print(f"  {mae:.4f} {settings}")
    print(f"worst: {results[-1][1]:.4f} {results[-1][2]}")
    best = results[0][2]
    edges = [k for k, values in GRID_EDGES.items() if best[k] in values]
    print(f"\nchosen: {best} (spread miss {results[0][1]:.4f})"
          + (f"; on the grid edge for {', '.join(edges)} (reported, grid not widened)" if edges else ""))
    return best


# ------ ------ Step 3 check: no market lines, settings seasons only ------ ------

def report(games):
    """Per season, Division I vs Division I games only: spread and total miss (ours vs the raw ratings-only numbers),
    calibration (slope of the actual margin on our spread; 1 = right size), total bias (actual - ours), and the miss
    in the first 3 weeks vs later."""
    g = games[games["both_d1"]]
    print("season     n  spread: ours   raw | calib | total: ours   raw  bias | spread miss: first 3 wks  later")
    for season, s in g.groupby("season"):
        margin = s["away_points"] - s["home_points"]
        points = s["home_points"] + s["away_points"]
        raw_spread = s["away_raw"] - s["home_raw"]
        raw_total = s["home_raw"] + s["away_raw"]
        miss = (margin - s["spread"]).abs()
        early = s["days_in"] < 21
        calib = np.polyfit(s["spread"], margin, 1)[0]
        flag = " (no crowds: not trained on)" if s["no_crowd"].any() else ""
        print(f"{season} {len(s):5d}  {miss.mean():12.2f} {(margin - raw_spread).abs().mean():5.2f} | {calib:5.2f} |"
              f" {(points - s['total']).abs().mean():11.2f} {(points - raw_total).abs().mean():5.2f}"
              f" {(points - s['total']).mean():+5.2f} | {miss[early].mean():22.2f} {miss[~early].mean():6.2f}{flag}")
    margin = g["away_points"] - g["home_points"]
    print(f"all   {len(g):5d}  spread miss {(margin - g['spread']).abs().mean():.3f}, "
          f"total miss {((g['home_points'] + g['away_points']) - g['total']).abs().mean():.3f}")


def check(seasons, settings=SETTINGS):
    """Walk-forward over the seasons (each trained on FIRST_SEASON .. season - 1), reported without lines."""
    rows = build_rows(settings, FIRST_SEASON, max(seasons), quiet=False)
    games = walk_forward(rows, seasons)
    report(games)
    model = train(rows[rows["season"] < max(seasons)])
    coef = dict(zip(FEATURES, model.coef_))
    print(f"model trained to {max(seasons) - 1}: home {coef['home']:+.2f} pts, b2b {coef['b2b']:+.2f}, "
          f"rested {coef['rested']:+.2f}, exp_points {coef['exp_points']:+.3f}")
    return games


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "choose":
        choose_settings()
    elif len(sys.argv) >= 3 and sys.argv[1] == "check":
        first, _, last = sys.argv[2].partition("-")
        check(list(range(int(first), int(last or first) + 1)))
    else:
        sys.exit("usage: python -m cfb.cbb_model check <first>-<last> | choose")
