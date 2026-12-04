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
    python -m cfb.cbb_model backtest            Part B, ONCE, after SETTINGS are frozen (section 15.2)
    python -m cfb.cbb_model s-close-b           S-CLOSE-B, ONCE (section 15.5)

Settings frozen 2026-12-04 (cbb_ratings.SETTINGS, model-tests.md section 15.3).
"""

import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

from cfb.cbb_ratings import METRICS, NON_D1, SETTINGS, load_team_games, season_ratings
from cfb.db import connect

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
    """Pooled 2010-2015 walk-forward spread miss for one setting.  One maths thread per process: 6 processes each
    starting 8 BLAS threads ran the machine at load 46 and no setting finished in 20 minutes (2026-12-04)."""
    from threadpoolctl import threadpool_limits
    with threadpool_limits(1):
        return _grid_point(settings)


def _grid_point(settings):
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


# ------ ------ Part B: one run on 2016-2026 (model-tests.md section 15.2) ------ ------

JUDGED_SEASONS = [2016, 2017, 2018, 2019, 2020, 2022, 2023, 2024, 2025, 2026]     # 2021 (no crowds) reported apart
BACKTEST_SEASONS = range(2016, 2027)
CLOSE_ORDER = ["sbro", "cbbd-draftkings", "cbbd-espn-bet", "cbbd-teamrankings"]    # never cbbd-consensus
BAR_ALPHA = 0.025                       # one-sided 5% split over 2 tests (Bonferroni): bar 1.96 SE (t with G - 1)
NOISE_DRAWS = 200


def closes(game_ids):
    """The registered close per game (home number): first provider in CLOSE_ORDER with the number, spread and total
    chosen separately; columns close_spread, close_total, spread_book, total_book.  Evaluation only."""
    with connect() as conn:
        found = conn.execute(
            """
            SELECT game_id, provider, spread::float8, over_under::float8 FROM lines
            WHERE game_id = ANY(%s) AND provider = ANY(%s)
            """, (list(map(int, game_ids)), CLOSE_ORDER)).fetchall()
    df = pd.DataFrame(found, columns=["game_id", "provider", "spread", "total"])
    df["rank"] = df["provider"].map({p: i for i, p in enumerate(CLOSE_ORDER)})
    df = df.sort_values("rank")
    spread = df.dropna(subset=["spread"]).drop_duplicates("game_id").set_index("game_id")
    total = df.dropna(subset=["total"]).drop_duplicates("game_id").set_index("game_id")
    return pd.DataFrame({"close_spread": spread["spread"], "spread_book": spread["provider"],
                         "close_total": total["total"], "total_book": total["provider"]})


def sbro_opens(game_ids):
    """SBRO's untimed open (reported only; noise in it biases the move toward us)."""
    with connect() as conn:
        found = conn.execute(
            "SELECT game_id, spread_open::float8, over_under_open::float8 FROM lines "
            "WHERE provider = 'sbro' AND game_id = ANY(%s)", (list(map(int, game_ids)),)).fetchall()
    return pd.DataFrame(found, columns=["game_id", "open_spread", "open_total"]).set_index("game_id")


def cluster_slope(x, y, clusters):
    """OLS slope of y on x with a cluster-robust (CR1) SE.  Returns (slope, se, number of clusters).  (= nba_model's)"""
    x, y = np.asarray(x, float), np.asarray(y, float)
    xc = x - x.mean()
    b = np.sum(xc * (y - y.mean())) / np.sum(xc ** 2)
    e = (y - y.mean()) - b * xc
    scores = pd.Series(xc * e).groupby(np.asarray(clusters)).sum()
    g, n = len(scores), len(x)
    var = np.sum(scores ** 2) / np.sum(xc ** 2) ** 2 * g / (g - 1) * (n - 1) / (n - 2)
    return b, float(np.sqrt(var)), g


def judged_test(g, ours, close, actual):
    """One registered test on judged games g: pooled slope of (actual - close) on (ours - close), day-clustered SE,
    bar t(G-1), and the per-season signs.  Returns a dict."""
    from scipy import stats
    ok = g[close].notna()
    g = g[ok]
    x, y = g[ours] - g[close], g[actual] - g[close]
    b, se, n_days = cluster_slope(x, y, g["day"])
    bar = float(stats.t.ppf(1 - BAR_ALPHA, n_days - 1))
    per_season = {}
    for season, s in g.groupby("season"):
        per_season[season] = cluster_slope(s[ours] - s[close], s[actual] - s[close], s["day"])[:2]
    positive = sum(v[0] > 0 for v in per_season.values())
    passed = b / se >= bar and positive >= 7
    return {"n": len(g), "slope": b, "se": se, "z": b / se, "bar": bar, "days": n_days,
            "positive": positive, "seasons": len(per_season), "per_season": per_season, "passed": passed}


def judged_games(games):
    """games (predict_games output, indexed by game id) + closes + margin / points, judged rows only."""
    g = games[games["both_d1"]].join(closes(games.index), how="left")
    g["margin"] = g["away_points"] - g["home_points"]          # same sign as the spread
    g["points"] = g["home_points"] + g["away_points"]
    return g


def noise_check(g, sd_spread, sd_total, draws=NOISE_DRAWS, seed=20261204):
    """Registered design check: ours = close + independent normal noise (no information), real results and closes;
    how often would each test pass?  Must be <= 5%."""
    rng = np.random.default_rng(seed)
    out = {}
    for name, close, actual, sd in (("S-CLOSE", "close_spread", "margin", sd_spread),
                                    ("T-CLOSE", "close_total", "points", sd_total)):
        sub = g[g[close].notna()].copy()
        passes = 0
        for _ in range(draws):
            sub["fake"] = sub[close] + rng.normal(0, sd, len(sub))
            passes += judged_test(sub, "fake", close, actual)["passed"]
        out[name] = passes / draws
        print(f"noise check {name}: noise sd {sd:.2f}, passed {passes} of {draws} ({100 * passes / draws:.1f}%)",
              flush=True)
    return out


def ats(g, ours, close, actual, gap):
    """Record when |ours - close| >= gap, taking our side against the close (pushes left out): (wins, losses, pct, se)."""
    x = g[ours] - g[close]
    y = g[actual] - g[close]
    pick = g[(x.abs() >= gap) & (y != 0) & g[close].notna()]
    win = int(((pick[ours] - pick[close]) * (pick[actual] - pick[close]) > 0).sum())
    n = len(pick)
    pct = win / n if n else float("nan")
    return win, n - win, pct, (np.sqrt(pct * (1 - pct) / n) if n else float("nan"))


def backtest_report(games, model):
    """Everything section 15.2 lists: judged tests first, then the reported-only items."""
    g = judged_games(games)
    print(f"\ngames predicted 2016-2026: {len(games)}; both D-I: {len(g)}; "
          f"no close spread {int(g['close_spread'].isna().sum())}, no close total {int(g['close_total'].isna().sum())}")
    print("close books used:", g["spread_book"].value_counts().to_dict(), "| totals:", g["total_book"].value_counts().to_dict())
    judged = g[g["season"].isin(JUDGED_SEASONS)]

    print("\n=== JUDGED (one-sided, bar t(G-1) at 2.5% each; also > 0 in >= 7 of 10 seasons) ===")
    for name, ours, close, actual in (("S-CLOSE", "spread", "close_spread", "margin"),
                                      ("T-CLOSE", "total", "close_total", "points")):
        r = judged_test(judged, ours, close, actual)
        print(f"{name}: slope {r['slope']:+.4f} +- {r['se']:.4f} (n {r['n']}, {r['days']} game days), z {r['z']:+.2f} "
              f"vs bar {r['bar']:.3f}; positive in {r['positive']} of {r['seasons']} seasons -> "
              f"{'PASS' if r['passed'] else 'FAIL'}")
        print("    by season: " + ", ".join(f"{s} {b:+.3f}+-{se:.3f}" for s, (b, se) in r["per_season"].items()))

    print("\n=== REPORTED ONLY ===")
    print("season     n  spread: ours  close | calib |  total: ours  close  bias")
    for season, s in g.groupby("season"):
        sp = s[s["close_spread"].notna()]
        tt = s[s["close_total"].notna()]
        calib = np.polyfit(s["spread"], s["margin"], 1)[0]
        flag = "  (no crowds: apart)" if season == 2021 else ""
        print(f"{season} {len(s):5d}  {(sp['margin'] - sp['spread']).abs().mean():11.2f}"
              f" {(sp['margin'] - sp['close_spread']).abs().mean():6.2f} | {calib:5.2f} |"
              f" {(tt['points'] - tt['total']).abs().mean():11.2f} {(tt['points'] - tt['close_total']).abs().mean():6.2f}"
              f" {(tt['points'] - tt['total']).mean():+5.2f}{flag}")
    sp = judged[judged["close_spread"].notna()]
    tt = judged[judged["close_total"].notna()]
    print(f"judged pooled: spread {(sp['margin'] - sp['spread']).abs().mean():.3f} vs close "
          f"{(sp['margin'] - sp['close_spread']).abs().mean():.3f}; total {(tt['points'] - tt['total']).abs().mean():.3f}"
          f" vs close {(tt['points'] - tt['close_total']).abs().mean():.3f}; calibration "
          f"{np.polyfit(judged['spread'], judged['margin'], 1)[0]:.3f}")

    print("\nspread miss by days into the season (judged): ours / close / gap")
    bands = pd.cut(sp["days_in"], [-1, 20, 49, 89, 10_000], labels=["0-20", "21-49", "50-89", "90+"])
    for band, s in sp.groupby(bands, observed=True):
        ours_m, close_m = (s["margin"] - s["spread"]).abs().mean(), (s["margin"] - s["close_spread"]).abs().mean()
        print(f"  {band:>6}: n {len(s):6d}  {ours_m:.2f} / {close_m:.2f} / {ours_m - close_m:+.2f}")

    print("\nby game type (judged; 'Jan 1+' = mostly conference play, a date proxy: per-season conferences aren't stored)")
    month = pd.to_datetime(sp["day"]).dt.month
    kind = np.where(sp["season_type"] == "postseason", "postseason",
                    np.where(sp["neutral"], "regular, neutral court",
                             np.where(month.between(1, 4), "regular, Jan 1+ home/away", "regular, before Jan 1 home/away")))
    for k, s in sp.groupby(kind):
        ours_m, close_m = (s["margin"] - s["spread"]).abs().mean(), (s["margin"] - s["close_spread"]).abs().mean()
        b, se, _ = cluster_slope(s["spread"] - s["close_spread"], s["margin"] - s["close_spread"], s["day"])
        print(f"  {k:34s} n {len(s):6d}  miss {ours_m:.2f} vs {close_m:.2f}, slope at close {b:+.3f} +- {se:.3f}")

    print("\nrecords against the close (judged, our side; n and SE):")
    for name, ours, close, actual in (("ATS", "spread", "close_spread", "margin"), ("O/U", "total", "close_total", "points")):
        for gap in (3, 5):
            w, l, pct, se = ats(judged, ours, close, actual, gap)
            print(f"  {name} {gap}+: {w}-{l} ({100 * pct:.1f}% +- {196 * se:.1f})")

    coef = dict(zip(FEATURES, model.coef_))
    print("\nschedule coefficients (model trained through 2025): " +
          ", ".join(f"{k} {coef[k]:+.2f}" for k in SCHEDULE_FEATURES) + f", exp_points {coef['exp_points']:+.3f}")

    opens = judged.join(sbro_opens(judged.index), how="inner").dropna(subset=["open_spread", "close_spread"])
    gap = opens["spread"] - opens["open_spread"]
    big = opens[gap.abs() >= 3]
    move = ((big["close_spread"] - big["open_spread"]) * np.sign(big["spread"] - big["open_spread"])).mean()
    print(f"\nSBRO open -> close move toward us on 3+ gaps at the open: {move:+.3f} pts (n {len(big)}; open untimed, "
          "noise in it biases this upward: decides nothing)")
    return g


def backtest(save=True):
    """Part B, run once with the frozen SETTINGS: walk-forward 2016-2026, noise check, judged tests, report, save."""
    print(f"settings (frozen): {SETTINGS}", flush=True)
    rows = build_rows(SETTINGS, FIRST_SEASON, max(BACKTEST_SEASONS), quiet=False)
    games = walk_forward(rows, BACKTEST_SEASONS)
    g = judged_games(games)
    judged = g[g["season"].isin(JUDGED_SEASONS)]
    print("\n=== noise check (registered: each test must pass <= 5% of draws) ===", flush=True)
    sd_spread = float((judged["margin"] - judged["spread"]).std())
    sd_total = float((judged["points"] - judged["total"]).std())
    rates = noise_check(judged, sd_spread, sd_total)
    if max(rates.values()) > 0.05:
        print("NOISE CHECK FAILED: the design goes back to the user before any judged result is read.")
        return games
    model = train(rows[rows["season"] < max(BACKTEST_SEASONS)])
    backtest_report(games, model)
    if save:
        n = save_predictions(games, is_backtest=True)
        print(f"\nsaved {n} games as {MODEL_VERSION} backtest predictions")
    return games


QUALITY_GAP = 6.0                       # S-CLOSE-B: another book this far from the close -> game left out
S_CLOSE_B_BAR = 2.24


def s_close_b():
    """model-tests.md section 15.5, run once: S-CLOSE on the saved cbb-v1 backtest rows, corrected lines, games whose
    close disagrees with another book by more than QUALITY_GAP left out."""
    from scipy import stats
    with connect() as conn:
        found = conn.execute(
            """
            SELECT p.game_id, g.season, (g.start_time AT TIME ZONE 'America/New_York')::date AS game_day,
                   p.spread::float8, (g.away_points - g.home_points)::float8
            FROM predictions p JOIN games g ON g.id = p.game_id
            WHERE p.model_version = %s AND p.is_backtest AND g.league = 'cbb' AND g.season = ANY(%s)
              AND g.home_classification = 'd1' AND g.away_classification = 'd1'
            """, (MODEL_VERSION, JUDGED_SEASONS)).fetchall()
        others = conn.execute(
            """
            SELECT game_id, provider, spread::float8 FROM lines
            WHERE provider <> 'cbbd-consensus' AND spread IS NOT NULL AND game_id = ANY(%s)
            """, ([r[0] for r in found],)).fetchall()
    g = pd.DataFrame(found, columns=["game_id", "season", "day", "spread", "margin"]).set_index("game_id")
    g = g.join(closes(g.index)).dropna(subset=["close_spread"])
    o = pd.DataFrame(others, columns=["game_id", "provider", "other"])
    o = o.join(g[["close_spread", "spread_book"]], on="game_id", how="inner")
    o = o[o["provider"] != o["spread_book"]]
    bad = set(o.loc[(o["other"] - o["close_spread"]).abs() > QUALITY_GAP, "game_id"])
    print(f"judged games with a close: {len(g)}; left out by the line-quality rule: {len(bad & set(g.index))}")
    g = g[~g.index.isin(bad)]

    sd = float((g["margin"] - g["spread"]).std())
    rng = np.random.default_rng(20261204)
    passes = 0
    for _ in range(NOISE_DRAWS):
        fake = g.assign(fake=g["close_spread"] + rng.normal(0, sd, len(g)))
        b, se, n_days = cluster_slope(fake["fake"] - fake["close_spread"], fake["margin"] - fake["close_spread"], fake["day"])
        pos = sum(cluster_slope(s["fake"] - s["close_spread"], s["margin"] - s["close_spread"], s["day"])[0] > 0
                  for _, s in fake.groupby("season"))
        passes += b / se >= stats.t.ppf(1 - 0.0125, n_days - 1) and pos >= 7
    print(f"noise check: passed {passes} of {NOISE_DRAWS} ({100 * passes / NOISE_DRAWS:.1f}%)")
    if passes / NOISE_DRAWS > 0.05:
        print("NOISE CHECK FAILED: back to the user before reading the result.")
        return

    b, se, n_days = cluster_slope(g["spread"] - g["close_spread"], g["margin"] - g["close_spread"], g["day"])
    bar = max(S_CLOSE_B_BAR, float(stats.t.ppf(1 - 0.0125, n_days - 1)))
    per = {s: cluster_slope(x["spread"] - x["close_spread"], x["margin"] - x["close_spread"], x["day"])[:2]
           for s, x in g.groupby("season")}
    pos = sum(v[0] > 0 for v in per.values())
    ok = b / se >= bar and pos >= 7
    print(f"S-CLOSE-B: slope {b:+.4f} +- {se:.4f} (n {len(g)}, {n_days} game days), z {b / se:+.2f} vs bar {bar:.3f}; "
          f"positive in {pos} of {len(per)} seasons -> {'PASS' if ok else 'FAIL'}")
    print("    by season: " + ", ".join(f"{s} {v[0]:+.3f}+-{v[1]:.3f}" for s, v in per.items()))
    miss, close_miss = (g["margin"] - g["spread"]).abs().mean(), (g["margin"] - g["close_spread"]).abs().mean()
    w, l, pct, sep = ats(g, "spread", "close_spread", "margin", 3)
    print(f"reported: spread miss {miss:.3f} vs close {close_miss:.3f}; ATS 3+ {w}-{l} ({100 * pct:.1f}% +- {196 * sep:.1f})")


def save_predictions(games, is_backtest, version=MODEL_VERSION):
    """One row per game in predictions (shared with the other leagues).  A backtest never overwrites a live row."""
    with connect() as conn:
        for game_id, g in games.iterrows():
            conn.execute(
                """
                INSERT INTO predictions (game_id, model_version, home_points, away_points,
                                         spread, total, weeks_played, is_backtest)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (game_id, model_version) DO UPDATE SET
                    home_points  = EXCLUDED.home_points,
                    away_points  = EXCLUDED.away_points,
                    spread       = EXCLUDED.spread,
                    total        = EXCLUDED.total,
                    weeks_played = EXCLUDED.weeks_played,
                    is_backtest  = EXCLUDED.is_backtest,
                    created_at   = now()
                WHERE predictions.is_backtest OR NOT EXCLUDED.is_backtest
                """,
                (int(game_id), version, round(float(g["home_pred"]), 2), round(float(g["away_pred"]), 2),
                 round(float(g["spread"]), 2), round(float(g["total"]), 2), int(g["days_in"]) // 7, is_backtest),
            )
    return len(games)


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
    elif len(sys.argv) == 2 and sys.argv[1] == "backtest":
        backtest()
    elif len(sys.argv) == 2 and sys.argv[1] == "s-close-b":
        s_close_b()
    elif len(sys.argv) >= 3 and sys.argv[1] == "check":
        first, _, last = sys.argv[2].partition("-")
        check(list(range(int(first), int(last or first) + 1)))
    else:
        sys.exit("usage: python -m cfb.cbb_model check <first>-<last> | choose | backtest | s-close-b")
