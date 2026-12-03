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

import csv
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
            rows.append(expected_row(
                r["game_id"], season, day, team, opp, r["is_home"], r["pts"], (day - this["day"].min()).days,
                no_crowd(season, r["start_time"]), r["home"], rest[(r["game_id"], team)], rest[(r["game_id"], opp)],
                ratings, home_edge))
    return pd.DataFrame(rows)


def expected_row(game_id, season, day, team, opp, is_home, points, days_in, crowdless, home, own_rest, opp_rest,
                 ratings, home_edge):
    """One team's feature row (shared by the walk-forward and live predictions, cfb/nba_live.py)."""
    mine = expected(ratings, home_edge, team, opp, home)
    theirs = expected(ratings, home_edge, opp, team, -home)
    pace = (mine["pace"] + theirs["pace"]) / 2          # one pace per game
    row = {
        "game_id": game_id, "season": season, "day": day, "team_id": team, "opponent_id": opp,
        "is_home": is_home, "points": points, "days_in": days_in, "no_crowd": crowdless, "home": home,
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
    return row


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


# ------ ------ Part B: the registered 2016-2026 run (model-tests.md section 13.2) ------ ------

JUDGE_SEASONS = range(2016, 2027)
BAR = 2.13                      # one-sided, 3 tests (alpha 0.0166); applied as the t(G - 1) quantile
ML_TO_SPREAD = -0.03148         # spread = ML_TO_SPREAD x total x logit(no-vig home probability), step 1
OPEN_TOTAL_DAYS = 30            # T for the open's conversion = mean Kaggle close total over the 30 days before
STAR_MINUTES = 25               # injury gap: a player averaging 25+ minutes over his team's previous 10 games
STAR_GAMES = 10


def save_predictions(games, is_backtest, version=MODEL_VERSION):
    """One row per game in predictions (shared with football).  A backtest never overwrites a live prediction."""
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


def cluster_slope(x, y, clusters):
    """OLS slope of y on x with a cluster-robust (CR1) SE.  Returns (slope, se, number of clusters)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    xc = x - x.mean()
    b = np.sum(xc * (y - y.mean())) / np.sum(xc ** 2)
    e = (y - y.mean()) - b * xc
    scores = pd.Series(xc * e).groupby(np.asarray(clusters)).sum()
    g, n = len(scores), len(x)
    var = np.sum(scores ** 2) / np.sum(xc ** 2) ** 2 * g / (g - 1) * (n - 1) / (n - 2)
    return b, float(np.sqrt(var)), g


def open_spreads(games):
    """S-MOVE's open: first timed TeamRankings moneyline before tip, converted with a total known beforehand."""
    with connect() as conn:
        first = conn.execute(
            """
            SELECT DISTINCT ON (m.game_id) m.game_id, m.home_ml, m.away_ml
            FROM nba_moneylines m JOIN games g ON g.id = m.game_id
            WHERE m.kind = 'move' AND m.seen_at < g.start_time AND g.season BETWEEN 2016 AND 2026
            ORDER BY m.game_id, m.seen_at
            """).fetchall()
        closes = conn.execute(
            """
            SELECT (g.start_time AT TIME ZONE 'America/New_York')::date AS day, l.over_under::float8
            FROM lines l JOIN games g ON g.id = l.game_id
            WHERE l.provider = 'kaggle' AND g.league = 'nba' AND l.over_under IS NOT NULL
            """).fetchall()
    totals = pd.DataFrame(closes, columns=["day", "total"])
    totals["day"] = pd.to_datetime(totals["day"])
    daily = totals.groupby("day")["total"].agg(["sum", "count"])

    def prior_total(day):
        window = daily[(daily.index >= day - pd.Timedelta(days=OPEN_TOTAL_DAYS)) & (daily.index < day)]
        return window["sum"].sum() / window["count"].sum() if window["count"].sum() else np.nan

    def implied(ml):
        return -ml / (100.0 - ml) if ml < 0 else 100.0 / (ml + 100.0)

    out, skipped = {}, 0
    for game_id, home_ml, away_ml in first:
        if game_id not in games.index:
            continue
        if abs(home_ml) < 100 or abs(away_ml) < 100:
            skipped += 1
            continue
        p = implied(home_ml) / (implied(home_ml) + implied(away_ml))
        out[game_id] = ML_TO_SPREAD * prior_total(games.at[game_id, "day"]) * np.log(p / (1 - p))
    return pd.Series(out, name="open_spread"), skipped


def star_absences(stream, games):
    """Injury gap (hindsight, reported only): game ids where either team was missing a player who averaged
    STAR_MINUTES+ over his team's previous STAR_GAMES games (missed games count 0) and played for the team in its
    previous game.  `stream` = player_boxscores.csv."""
    with connect() as conn:
        ids = dict(conn.execute(
            "SELECT nba_game_id, game_id FROM nba_team_games n JOIN games g ON g.id = n.game_id "
            "WHERE g.season BETWEEN 2015 AND 2026 GROUP BY 1, 2").fetchall())
    minutes = {}                                 # (nba game id, team) -> {player: minutes}
    for r in csv.DictReader(stream):
        if r["game_id"] in ids and r["game_id"].startswith("002"):
            m = float(r["min"] or 0)
            minutes.setdefault((r["game_id"], r["team_id"]), {})[r["player_id"]] = m
    by_team = {}
    for (nba_id, team), players in minutes.items():
        by_team.setdefault(team, []).append((nba_id, players))
    missing = set()
    for team, team_games in by_team.items():
        team_games.sort()                        # NBA.com ids run in date order within a season
        for i in range(1, len(team_games)):
            nba_id, players = team_games[i]
            if nba_id[3:5] != team_games[i - 1][0][3:5]:
                continue                         # first game of a season: no previous game this season
            recent = team_games[max(0, i - STAR_GAMES):i]
            if len(recent) < STAR_GAMES:
                continue
            last_game = recent[-1][1]
            for player, last_min in last_game.items():
                if last_min <= 0:
                    continue
                avg = sum(g.get(player, 0.0) for _, g in recent) / STAR_GAMES
                if avg >= STAR_MINUTES and players.get(player, 0.0) <= 0:
                    missing.add(ids[nba_id])
                    break
    return {g for g in missing if g in games.index}


def judged(name, x, y, games, by_season):
    """One registered test: pooled day-clustered slope vs the t(G - 1) bar, and the season count."""
    from scipy import stats
    b, se, g = cluster_slope(x, y, games.loc[x.index, "day"])
    crit = stats.t.ppf(stats.norm.cdf(BAR), g - 1)
    seasons = games.loc[x.index, "season"]
    signs = {s: np.polyfit(x[seasons == s], y[seasons == s], 1)[0] for s in sorted(set(seasons))}
    positive = sum(v > 0 for v in signs.values())
    ok = b / se >= crit and positive >= 7
    print(f"{name}: slope {b:+.4f} ± {se:.4f} (z {b / se:+.2f}, bar t(G-1) {crit:.3f}, G {g}, n {len(x)}); "
          f"positive in {positive} of {len(signs)} seasons -> {'PASS' if ok else 'FAIL'}")
    by_season[name] = signs
    return ok


def backtest(player_stream=None):
    """The registered run (section 13.2): frozen SETTINGS, every season 2016-2026 predicted by a model trained on
    earlier seasons, saved as nba-v1 backtest rows, then the reported items and the three judged tests."""
    print(f"settings (frozen): {SETTINGS}")
    rows = build_rows(SETTINGS, FIRST_SEASON, max(JUDGE_SEASONS))
    games = walk_forward(rows, JUDGE_SEASONS)
    print(f"{save_predictions(games, is_backtest=True)} games saved as {MODEL_VERSION} backtest predictions\n")

    print("== reported: all games, no-crowd seasons flagged ==")
    report(games)
    games = games.join(kaggle_close(games.index), how="left")
    margin = games["away_points"] - games["home_points"]
    points = games["home_points"] + games["away_points"]
    print("\nspread miss by days into the season (judged games):")
    judge = games[~games["no_crowd"]]
    for lo, hi in ((0, 14), (14, 30), (30, 60), (60, 120), (120, 400)):
        g = judge[(judge["days_in"] >= lo) & (judge["days_in"] < hi) & judge["close_spread"].notna()]
        print(f"  days {lo:3d}-{hi:3d}: n {len(g):5d}  ours {np.mean(np.abs(margin[g.index] - g['spread'])):.2f}"
              f"  close {np.mean(np.abs(margin[g.index] - g['close_spread'])):.2f}")
    model = train(rows[rows["season"] < max(JUDGE_SEASONS)])
    print("\nschedule coefficients (trained through 2025):")
    print(coefficients(model)[SCHEDULE_FEATURES + ["exp_points", "exp_pace"]].round(2).to_string())
    no_crowd_games = games[games["no_crowd"]]
    print(f"\nno-crowd games (not judged): n {len(no_crowd_games)}, spread miss ours "
          f"{np.mean(np.abs(margin[no_crowd_games.index] - no_crowd_games['spread'])):.2f} vs close "
          f"{np.mean(np.abs(margin[no_crowd_games.index] - no_crowd_games['close_spread'])):.2f}")

    if player_stream is not None:
        missing = star_absences(player_stream, judge)
        print("\ninjury gap (HINDSIGHT, reported only): 25+ minute player missing on either team")
        for label, part in (("missing", judge[judge.index.isin(missing)]),
                            ("full", judge[~judge.index.isin(missing)])):
            part = part[part["close_spread"].notna()]
            x = part["spread"] - part["close_spread"]
            y = margin[part.index] - part["close_spread"]
            b, se, g = cluster_slope(x, y, part["day"])
            print(f"  {label:8s} n {len(part):5d}  miss ours {np.mean(np.abs(margin[part.index] - part['spread'])):.2f}"
                  f"  close {np.mean(np.abs(y)):.2f}  slope at close {b:+.3f} ± {se:.3f}")

    print("\n== judged (section 13.2), no-crowd games out ==")
    by_season = {}
    ok = judge["close_spread"].notna()
    j = judge[ok]
    judged("S-CLOSE", j["spread"] - j["close_spread"], margin[j.index] - j["close_spread"], judge, by_season)
    ok = judge["close_total"].notna()
    j = judge[ok]
    judged("T-CLOSE", j["total"] - j["close_total"], points[j.index] - j["close_total"], judge, by_season)
    opens, skipped = open_spreads(judge)
    j = judge.join(opens, how="inner")
    j = j[j["close_spread"].notna() & j["open_spread"].notna()]
    print(f"S-MOVE: {len(j)} games with an open; {skipped} left out (moneyline under |100|)")
    judged("S-MOVE", j["spread"] - j["open_spread"], j["close_spread"] - j["open_spread"], judge, by_season)
    print("\nper-season slopes:")
    for name, signs in by_season.items():
        print(f"  {name}: " + "  ".join(f"{s} {v:+.3f}" for s, v in signs.items()))


# ------ ------ S-MOVE-B (model-tests.md section 13.5) ------ ------

def cluster_ols(X, y, clusters):
    """OLS of y on the columns of X plus an intercept, with cluster-robust (CR1) SEs.
    Returns (coefficients, SEs, number of clusters); the intercept is last."""
    X = np.column_stack([np.asarray(X, float), np.ones(len(y))])
    y = np.asarray(y, float)
    xtx_inv = np.linalg.inv(X.T @ X)
    beta = xtx_inv @ X.T @ y
    e = y - X @ beta
    scores = pd.DataFrame(X * e[:, None]).groupby(np.asarray(clusters)).sum().to_numpy()
    g, n, k = len(scores), len(y), X.shape[1]
    meat = scores.T @ scores * g / (g - 1) * (n - 1) / (n - k)
    cov = xtx_inv @ meat @ xtx_inv
    return beta, np.sqrt(np.diag(cov)), g


def cluster_iv(x, y, z, clusters):
    """Just-identified IV slope of y on x with instrument z (both demeaned), cluster-robust (CR1) SE.
    Returns (slope, se, number of clusters)."""
    x, y, z = (np.asarray(v, float) for v in (x, y, z))
    xc, yc, zc = x - x.mean(), y - y.mean(), z - z.mean()
    k = np.sum(zc * yc) / np.sum(zc * xc)
    r = yc - k * xc
    scores = pd.Series(zc * r).groupby(np.asarray(clusters)).sum()
    g, n = len(scores), len(x)
    var = np.sum(scores ** 2) / np.sum(zc * xc) ** 2 * g / (g - 1) * (n - 1) / (n - 2)
    return k, float(np.sqrt(var)), g


def s_move_b():
    """The registered S-MOVE-B run: S-MOVE's games, open and close, plus NBA B1 (cfb/nba_benchmark.py)."""
    from scipy import stats
    from cfb.nba_benchmark import b1_spreads

    print(f"settings (frozen): {SETTINGS}")
    rows = build_rows(SETTINGS, FIRST_SEASON, max(JUDGE_SEASONS), quiet=True)
    games = walk_forward(rows, JUDGE_SEASONS).join(kaggle_close(rows["game_id"].unique()), how="left")
    judge = games[~games["no_crowd"]]
    opens, _ = open_spreads(judge)
    j = judge.join(opens, how="inner")
    j = j[j["close_spread"].notna() & j["open_spread"].notna()]

    # Replication: S-MOVE must come out as recorded (+0.1491, n 11,979)
    b, se, g = cluster_slope(j["spread"] - j["open_spread"], j["close_spread"] - j["open_spread"], j["day"])
    print(f"replication: S-MOVE slope {b:+.4f} ± {se:.4f}, n {len(j)} (recorded +0.1491, n 11979)")

    b1 = b1_spreads(list(JUDGE_SEASONS))
    missing = int((~j.index.isin(b1.index)).sum())
    j = j.join(b1, how="inner")
    print(f"B1 computed for {len(j)} of the games ({missing} without B1)")

    ours, bench = j["spread"] - j["open_spread"], j["b1_spread"] - j["open_spread"]
    move = j["close_spread"] - j["open_spread"]
    margin = j["away_points"] - j["home_points"]

    # Judged (amendment to 13.5): move = k (ours - open) + c, (ours - open) instrumented by z = ours - B1
    instrument = j["spread"] - j["b1_spread"]
    k, kse, g = cluster_iv(ours, move, instrument, j["day"])
    crit = stats.t.ppf(stats.norm.cdf(BAR), g - 1)
    seasons = {}
    for season, part in j.groupby("season"):
        seasons[season] = cluster_iv(ours[part.index], move[part.index], instrument[part.index], part["day"])[0]
    positive = sum(v > 0 for v in seasons.values())
    ok = k / kse >= crit and positive >= 7
    print(f"\n== judged (IV, instrument ours - B1) ==\nn {len(j)}, G {g}")
    print(f"k = {k:+.4f} ± {kse:.4f} (z {k / kse:+.2f}, bar t(G-1) {crit:.3f}); "
          f"positive in {positive} of {len(seasons)} seasons -> {'SUPPORTED' if ok else 'NOT SUPPORTED'}")
    print("k by season: " + "  ".join(f"{s} {v:+.3f}" for s, v in seasons.items()))
    print(f"first stage: corr(ours - open, ours - B1) {np.corrcoef(ours, instrument)[0, 1]:.3f}")

    print("\n== reported ==")
    beta, ses, _ = cluster_ols(np.column_stack([ours, bench]), move, j["day"])
    print(f"two-gap OLS (the original 13.5 regression, reported only): a {beta[0]:+.4f} ± {ses[0]:.4f}, "
          f"b {beta[1]:+.4f} ± {ses[1]:.4f}")
    bb, bse, _ = cluster_slope(bench, move, j["day"])
    print(f"B1's own S-MOVE slope: {bb:+.4f} ± {bse:.4f} (nba-v1's +0.1491)")
    rb, rse, _ = cluster_ols(np.column_stack([ours, bench]), margin - j["open_spread"], j["day"])
    print(f"result - open = a(ours - open) + b(B1 - open): a {rb[0]:+.4f} ± {rse[0]:.4f}, b {rb[1]:+.4f} ± {rse[1]:.4f}")
    same = np.mean(np.sign(ours) == np.sign(bench))
    print(f"same side of the open: {100 * same:.1f}%, gap correlation {np.corrcoef(ours, bench)[0, 1]:.3f}")
    for name, col in (("nba-v1", "spread"), ("B1", "b1_spread"), ("open", "open_spread"), ("close", "close_spread")):
        print(f"  spread MAE {name:6s} {np.mean(np.abs(margin - j[col])):.3f}")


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
    elif len(sys.argv) >= 2 and sys.argv[1] == "s-move-b":
        s_move_b()
    elif len(sys.argv) >= 2 and sys.argv[1] == "backtest":
        # player_boxscores.csv on stdin for the injury-gap item:
        #   python3 scripts/zip-member.py reference/nba_kaggle_csv.zip player_boxscores.csv | ... backtest -
        backtest(sys.stdin if sys.argv[-1] == "-" else None)
    else:
        sys.exit("usage: python -m cfb.nba_model check <first>-<last> | choose | backtest [-] | s-move-b")
