"""Shared helpers for the Dec 7 queue scripts (docs/model-tests.md; each script runs ONCE, on or after 2026-12-07).
Keyed by Claude at the user's request (2026-12-05), rule unchanged.  Read-only: nothing is written to the database and
no CFBD call is made (every CFBD response used here is already stored in api_responses).

The containers mount only cfb/, so each script is piped in after this file:

    cat research/dec7/common.py research/dec7/h_over.py | docker compose exec -T worker python - [--count]

--count prints only game counts (no scores, results or outcomes), to check a script before its one real run.
"""

import sys

import numpy as np
import pandas as pd
from psycopg.rows import dict_row
from scipy.stats import t as t_dist

from cfb.db import connect

COUNT_ONLY = "--count" in sys.argv
SEED = 2027
N_BOOT = 2000
BREAK_EVEN = 0.524          # -110


def query(sql, params=None):
    with connect() as conn:
        conn.row_factory = dict_row
        return pd.DataFrame(conn.execute(sql, params or {}).fetchall())


def banner(title):
    print("\n" + "=" * 100 + f"\n{title}\n" + "=" * 100)


# ------------------------------------------------------------------------------------------------------ lines
# Per game: Bovada open (view 018's rule) and Bovada's own close (only where Bovada has an open), the mean of providers
# (CFBD's close as the backtest uses it), the median of providers, and the mean of every provider's open ("mixed").
MARKET_SQL = """
SELECT game_id,
       (avg(spread_open)     FILTER (WHERE provider = 'Bovada'))::float                             AS bov_open,
       (avg(spread)          FILTER (WHERE provider = 'Bovada' AND spread_open IS NOT NULL))::float AS bov_close,
       (avg(over_under_open) FILTER (WHERE provider = 'Bovada'))::float                             AS bov_open_total,
       (avg(over_under)      FILTER (WHERE provider = 'Bovada' AND over_under_open IS NOT NULL))::float AS bov_close_total,
       avg(spread)::float                                                     AS mean_close,
       avg(over_under)::float                                                 AS mean_close_total,
       (percentile_cont(0.5) WITHIN GROUP (ORDER BY spread))::float           AS median_close,
       avg(spread_open)::float                                                AS mixed_open,
       avg(over_under_open)::float                                            AS mixed_open_total
FROM lines
GROUP BY game_id
"""

GAMES_SQL = """
SELECT g.id AS game_id, g.cfbd_id, g.season, g.week, g.season_type, g.start_time, g.home_id, g.away_id,
       g.home_classification AS hc, g.away_classification AS ac, g.neutral_site, g.completed,
       (g.away_points - g.home_points)::float AS result, (g.away_points + g.home_points)::float AS actual_total,
       h.school AS home, a.school AS away
FROM games g
JOIN teams h ON h.id = g.home_id
JOIN teams a ON a.id = g.away_id
WHERE g.league = 'cfb' AND g.season BETWEEN %(first)s AND %(last)s
"""

PREDICTIONS_SQL = """
SELECT p.game_id, p.spread::float AS our_spread, p.total::float AS our_total, p.weeks_played
FROM predictions p
JOIN games g ON g.id = p.game_id
WHERE p.model_version = %(version)s AND p.is_backtest = %(backtest)s AND g.league = 'cfb'
"""


def college_games(first, last, version="v5", backtest=True, regular_only=True, need_prediction=True):
    """Games first..last with the stored predictions of `version` and every line column above.  Regular season only
    by default (conference championships and Army-Navy are 'regular'; bowls and the CFP are postseason).
    need_prediction=False keeps games without a prediction (our_spread NaN), for line-only measures."""
    g = query(GAMES_SQL, {"first": first, "last": last})
    if regular_only:
        g = g[g["season_type"] == "regular"]
    p = query(PREDICTIONS_SQL, {"version": version, "backtest": backtest})
    m = query(MARKET_SQL)
    return (g.merge(p, on="game_id", how="inner" if need_prediction else "left")
            .merge(m, on="game_id", how="left").reset_index(drop=True))


# ------------------------------------------------------------------------------------- season-correct conferences
CONFERENCES_SQL = """
SELECT (e->>'id')::int AS cfbd_id, e->>'homeConference' AS home_conf, e->>'awayConference' AS away_conf,
       (e->>'conferenceGame')::boolean AS conference_game
FROM api_responses r, jsonb_array_elements(r.body) e
WHERE r.source = 'cfbd' AND r.endpoint = '/games' AND (r.params->>'year')::int BETWEEN %(first)s AND %(last)s
"""


def season_conferences(first, last):
    """{cfbd game id: (home conference, away conference, conferenceGame)} as CFBD listed them that season."""
    c = query(CONFERENCES_SQL, {"first": first, "last": last}).drop_duplicates("cfbd_id")
    return c


# --------------------------------------------------------------------------------------------------- grading
def spread_outcome(ours, line, result):
    """1 win / 0 loss for our side vs `line` (home-side spreads, result = away - home); NaN for a push, no side or no
    line."""
    ours, line, result = (np.asarray(x, float) for x in (ours, line, result))
    out = np.where(ours < line, (result < line).astype(float), (result > line).astype(float))
    out[(ours == line) | (result == line) | np.isnan(line) | np.isnan(result) | np.isnan(ours)] = np.nan
    return out


def side_outcome(side_home, line, result):
    """1 / 0 for a fixed side (True = home) vs `line`; NaN on a push."""
    side_home, line, result = np.asarray(side_home, bool), np.asarray(line, float), np.asarray(result, float)
    out = np.where(side_home, (result < line).astype(float), (result > line).astype(float))
    out[(result == line) | np.isnan(line) | np.isnan(result)] = np.nan
    return out


def total_outcome(over, line, actual):
    """1 / 0 for the over (over=True) or under vs `line`; NaN on a push or no line."""
    over, line, actual = np.asarray(over, bool), np.asarray(line, float), np.asarray(actual, float)
    out = np.where(over, (actual > line).astype(float), (actual < line).astype(float))
    out[(actual == line) | np.isnan(line) | np.isnan(actual)] = np.nan
    return out


def rate(outcomes):
    """'W-L, p% ± 95%' and (wins, n, p) for an array of 1 / 0 / NaN."""
    o = pd.Series(outcomes).dropna()
    n, w = len(o), int(o.sum())
    if n == 0:
        return "n = 0", (0, 0, np.nan)
    p = w / n
    return f"{w}-{n - w} ({100 * p:.1f}% ± {196 * np.sqrt(p * (1 - p) / n):.1f}, n = {n})", (w, n, p)


# ------------------------------------------------------------------------------------------------ statistics
def slope(x, y):
    """OLS slope of y on x (with intercept)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    xc = x - x.mean()
    return float((xc * (y - y.mean())).sum() / (xc * xc).sum())


def game_boot(d, stat, seed=SEED, n_boot=N_BOOT):
    """SE of stat(frame) over 2,000 resamples of games (rows), both models scored on the same resampled rows."""
    rng = np.random.default_rng(seed)
    d = d.reset_index(drop=True)
    vals = [stat(d.iloc[rng.integers(0, len(d), len(d))]) for _ in range(n_boot)]
    return float(np.nanstd(vals))


def week_clusters(d):
    return d.groupby(["season", "week"]).indices


def week_boot(d, stat, seed=SEED, n_boot=N_BOOT):
    """SE of stat(frame) over 2,000 resamples of season-weeks (cluster bootstrap)."""
    d = d.reset_index(drop=True)
    groups = list(week_clusters(d).values())
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n_boot):
        pick = rng.integers(0, len(groups), len(groups))
        vals.append(stat(d.iloc[np.concatenate([groups[i] for i in pick])]))
    return float(np.nanstd(vals))


def t_crit(one_sided_alpha, clusters):
    """§11.5: the t(G - 1) quantile at the same one-sided alpha as the normal bar."""
    return float(t_dist.ppf(1 - one_sided_alpha, clusters - 1))


def ols(X, y):
    """OLS coefficients with an intercept first."""
    A = np.column_stack([np.ones(len(X)), np.asarray(X, float)])
    return np.linalg.lstsq(A, np.asarray(y, float), rcond=None)[0]


def verdict(ok):
    return "PASS" if ok else "FAIL"


# ------------------------------------------------------------------------------------------- NFL (plan of 2)
NFL_LINES_SQL = """
SELECT g.id AS game_id, g.season, g.week, g.season_type,
       (g.away_points - g.home_points)::float AS result, (g.away_points + g.home_points)::float AS actual_total,
       l.spread::float AS close, l.over_under::float AS close_total,
       mon.home_spread::float AS monday, gd.home_spread::float AS gameday
FROM games g
LEFT JOIN lines l ON l.game_id = g.id AND l.provider = 'nflverse'
LEFT JOIN nfl_line_moves mon ON mon.game_id = g.id AND mon.source = 'picksfootball' AND mon.snapshot = 'mon'
LEFT JOIN nfl_line_moves gd ON gd.game_id = g.id AND gd.source = 'picksfootball' AND gd.snapshot = 'gameday'
WHERE g.league = 'nfl' AND g.season BETWEEN 2021 AND 2025
"""
NFL_STORED_V3_MAE = 10.088      # stored nfl-v3 backtest 2021-25 (before the 2026-11-25 nflverse EPA reload)


def nfl_judge(base, cand, coefs=None, title=""):
    """The NFL accuracy rule ('Rule for T-QB and T-skill'), 2021-25 (2020 is never in the walk-forward), against the
    nflverse closing line.  base / cand = nfl_model.walk_forward output (indexed by game_id: spread, total)."""
    lines = query(NFL_LINES_SQL)
    d = lines.merge(base[["spread", "total"]].rename(columns={"spread": "b", "total": "bt"}), left_on="game_id",
                    right_index=True).merge(cand[["spread", "total"]].rename(columns={"spread": "c", "total": "ct"}),
                                            left_on="game_id", right_index=True)
    d = d.dropna(subset=["result", "close"]).reset_index(drop=True)
    mae = lambda f, col, actual="result": float((f[col] - f[actual]).abs().mean())
    print(f"judged games 2021-25 (regular season and playoffs) with the nflverse close: {len(d)}")
    print(f"baseline replay: rebuilt nfl-v3 spread MAE {mae(d, 'b'):.3f} vs the stored nfl-v3 figure "
          f"{NFL_STORED_V3_MAE} (differences expected from the 2026-11-25 reload)")
    print("3+ gaps at the close: baseline", int(((d["b"] - d["close"]).abs() >= 3).sum()),
          "| candidate", int(((d["c"] - d["close"]).abs() >= 3).sum()))
    if COUNT_ONLY:
        return
    banner(f"{title}: the NFL accuracy rule")
    better = 0
    for season, s in d.groupby("season"):
        b, c = mae(s, "b"), mae(s, "c")
        better += c < b
        print(f"  {season}: spread MAE {b:.3f} -> {c:.3f} ({c - b:+.3f})")
    b, c = mae(d, "b"), mae(d, "c")
    ok1 = c < b and better >= 4
    print(f"1. spread MAE pooled {b:.3f} -> {c:.3f}, better in {better} of 5 -> {verdict(ok1)}")
    close_slope = lambda f, col: slope(f[col] - f["close"], f["result"] - f["close"])
    diff = lambda f: close_slope(f, "c") - close_slope(f, "b")
    dv, se = diff(d), game_boot(d, diff)
    ok2 = dv / se >= -1
    print(f"2. slope at the close {close_slope(d, 'b'):+.3f} -> {close_slope(d, 'c'):+.3f}, Δ {dv:+.4f} ± {se:.4f} "
          f"= {dv / se:+.2f} paired SE (limit -1) -> {verdict(ok2)}")
    t = d.dropna(subset=["actual_total"])
    bt, ct = mae(t, "bt", "actual_total"), mae(t, "ct", "actual_total")
    ok3 = ct <= bt
    print(f"3. total MAE pooled {bt:.3f} -> {ct:.3f} (not worse) -> {verdict(ok3)}")
    print(f"\n{title}: {'PASS (accuracy)' if ok1 and ok2 and ok3 else 'FAIL'}")
    banner(f"{title} reported, not judged")
    if coefs:
        print("coefficients (points per unit, model trained on 2016-24 for 2025):", coefs)
    m = d.dropna(subset=["monday", "gameday"])
    for col, name in (("b", "baseline"), ("c", "candidate")):
        gap = m[col] - m["monday"]
        toward = (np.sign(gap) * (m["gameday"] - m["monday"]))[gap.abs() >= 3]
        print(f"Monday line 2023-25 (n {len(m)}), {name}: slope at Monday "
              f"{slope(gap, m['result'] - m['monday']):+.3f}; mean move toward us on 3+ gaps {toward.mean():+.3f} "
              f"(n {len(toward)})")
        picks = d[(d[col] - d["close"]).abs() >= 3]
        print(f"ATS 3+ at the close, {name}: {rate(spread_outcome(picks[col], picks['close'], picks['result']))[0]}")
    return d
