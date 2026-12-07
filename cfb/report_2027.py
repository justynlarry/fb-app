"""Reported measures and tags for the 2027 record (docs/plan-2027.md sections 4 and 6). Read-only: it reads pick_results,
pick_results_bettable, paper_predictions, odds_snapshots, games and team_game_stats, and writes nothing.

    docker compose exec worker python -m cfb.report_2027 2027

None of these decides anything during the season. Each is reported once after the regular season beside the judged items:
  line_moves      bet-time median -> last pre-kickoff median (spreads and totals): share toward us on Plays / totals
                  picks, and the slope of the move on our gap at bet time (the opener-noise check, plan-2027 section 6)
  totals_agree    totals picks tagged agree / disagree: our total and B1-total on the same side of the bettable open
                  total at bet time (registered 2026-11-18, reported only)
  weeknight       Test 1: Mon-Thu (US Eastern) games involving MAC, Sun Belt or C-USA (each game's own conferences)
  luck            Test L: X = home team's luck in its previous game - away team's (actual - deserved margin), as
                  registered in docs/edge-plan-2026-11-16.md; slope of the line move on X, X in thirds
  dk_lookahead    Test F: our line against DraftKings' first-seen line when that line was posted before bet time
                  (a lookahead line), graded at DraftKings' number and price on 3+ gaps
  nfl_tot_b1      NFL N-TOT-B1 (judged, plan-2027 8.3): Monday -> last median total move on nfl-v3's raw gap, B1 in
  xpbp            X-PBP (plan-2027 10.1): play-level luck beside Test L's X; line move / result slopes, thirds, coverage
  section11       plan-2027 11.4: v6-all, v6-ridge, H-STACK (and H-AVG) vs v6: accuracy, independence, information
Conference tier (Holdout T) is added only if Holdout T is "supported" on December 7.
"""

import json
import sys

import numpy as np
import pandas as pd
from psycopg.rows import dict_row
from scipy.stats import norm
from scipy.stats import t as t_dist
from sklearn.linear_model import LinearRegression

from cfb.all_features import GARBAGE_SQL, V5_RESIDUAL_SQL, coach_of_games
from cfb.db import connect
from cfb.model import MODEL_VERSION

G5_MIDWEEK = {"Mid-American", "Sun Belt", "Conference USA"}
LUCK_STATS = ["epa_per_play", "success_rate", "explosiveness", "plays"]


def query(sql, params=None):
    with connect() as conn:
        conn.row_factory = dict_row
        return pd.DataFrame(conn.execute(sql, params or {}).fetchall())


def slope_se(x, y, seed=2027, n_boot=2000):
    """Slope of y on x and its game-bootstrap SE (None if fewer than 10 games)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    if len(x) < 10 or np.var(x) == 0:
        return None, None
    def sl(a, b):
        a = a - a.mean()
        return float((a * (b - b.mean())).sum() / (a * a).sum())
    rng = np.random.default_rng(seed)
    boots = [sl(x[i], y[i]) for i in (rng.integers(0, len(x), len(x)) for _ in range(n_boot))]
    return sl(x, y), float(np.std(boots))


def record(outcomes, units):
    """W-L-P, win % with 95% interval, units, ROI for a set of graded picks."""
    o = pd.Series(outcomes).dropna()
    w, l, p = int((o == "win").sum()), int((o == "loss").sum()), int((o == "push").sum())
    n = w + l
    u = float(pd.Series(units).dropna().sum())
    if n == 0:
        return {"W-L-P": f"{w}-{l}-{p}", "n": 0}
    rate = w / n
    return {"W-L-P": f"{w}-{l}-{p}", "win %": round(100 * rate, 1), "±95%": round(196 * np.sqrt(rate * (1 - rate) / n), 1),
            "units": round(u, 2), "ROI %": round(100 * u / (n + p), 1)}


# ------------------------------------------------------------------------------- bettable lines at bet time, any side
# The bettable books, fixed as in 029_bettable_grading.sql (user, 2026-11-17), so a later edit of the bet-form setting
# can't change a past record.
BETTABLE_BOOKS = ["mybookieag", "draftkings", "fanduel", "betmgm", "williamhill_us", "fanatics"]

# Every bettable book's line in the snapshot each game's bet-time ('first') pick was made from: the latest snapshot
# saved at or before the pick, as in pick_results_bettable.
BET_TIME_LINES_SQL = """
SELECT f.game_id, s.book, s.spread::float, s.home_price, s.away_price, s.total::float, s.over_price, s.under_price
FROM pick_results f
JOIN games g ON g.id = f.game_id
JOIN LATERAL (SELECT max(s2.fetched_at) AS at
              FROM odds_snapshots s2
              WHERE s2.game_id = f.game_id AND s2.fetched_at <= f.recorded_at) snap ON true
JOIN odds_snapshots s ON s.game_id = f.game_id AND s.fetched_at = snap.at
WHERE f.taken = 'first' AND f.model_version = %(version)s AND g.season = %(season)s AND g.league = %(league)s
  AND s.book = ANY(%(books)s)
"""


def bet_time_lines(season, league, version):
    """Bettable books' lines at each game's bet time, one row per game and book."""
    return query(BET_TIME_LINES_SQL, {"season": season, "league": league, "version": version, "books": BETTABLE_BOOKS})


def best_bet(lines, side):
    """Best bettable (number, price) for one side among one game's lines: best number first, then best price.
    side: 'home' / 'away' (home-side spreads) or 'over' / 'under'.  None if no book has that market."""
    if side in ("home", "away"):
        col, price_col = "spread", "home_price" if side == "home" else "away_price"
    else:
        col, price_col = "total", "over_price" if side == "over" else "under_price"
    d = lines.dropna(subset=[col, price_col])                  # a book without that price can't be bet
    number, price = d[col], d[price_col]
    if side == "home":
        better = number         # home-side spreads: home wants +7 over +3
    elif side == "away":
        better = -number        # away wants -7 (away +7) over -3 (away +3)
    elif side == "over":
        better = -number        # over wants the lowest total
    else:
        better = number         # under wants the highest total
    if d.empty:
        return None
    order = pd.DataFrame({"better": better, "price": price}).sort_values(["better", "price"], ascending=False)
    i = order.index[0]
    return float(number[i]), int(price[i])


def grade(side, number, price, result, actual_total):
    """('win' / 'loss' / 'push', units) for one bet, graded like pick_results (result = away - home points)."""
    if side in ("home", "away"):
        if result == number:
            return "push", 0.0
        won = result < number if side == "home" else result > number
    else:
        if actual_total == number:
            return "push", 0.0
        won = actual_total > number if side == "over" else actual_total < number
    if not won:
        return "loss", -1.0
    return "win", price / 100 if price > 0 else 100 / -price


# ---------------------------------------------------------------- C-WX / N-WX: forecast weather and the totals move
# Thresholds as registered 2026-11-27 (model-tests.md, C-WX and N-WX): a game is tagged if its forecast at bet time
# meets any one of them (None = not used in that league).
WX_RULES = {"cfb": {"wind_mph": None, "gust_mph": 25, "precip_in": 0.1},
            "nfl": {"wind_mph": 15, "gust_mph": 25, "precip_in": 0.1}}
WX_BAR = {"cfb": 2.54, "nfl": 2.24}

# Open-air games with their bet-time and last pre-kickoff median totals and the forecast used:
#   college: the latest forecast fetched before the bet-time pick;
#   NFL: the forecast saved on the bet day (Monday); if it was fetched after bet time, the game is left out.
WX_GAMES_SQL = """
SELECT f.game_id, g.season_type, g.week, f.recorded_at, f.our_total::float,
       f.market_total::float AS bet_tmedian, l.market_total::float AS last_tmedian, f.actual_total,
       w.fetched_at AS wx_fetched_at, w.wind_mph::float, w.gust_mph::float, w.precip_in::float
FROM pick_results f
JOIN games g ON g.id = f.game_id
JOIN venues v ON v.id = g.venue_id
LEFT JOIN pick_results l ON l.game_id = f.game_id AND l.model_version = f.model_version AND l.taken = 'last'
LEFT JOIN LATERAL (
    SELECT w2.fetched_at, w2.wind_mph, w2.gust_mph, w2.precip_in
    FROM weather_forecasts w2
    WHERE w2.game_id = f.game_id
      AND CASE WHEN %(league)s = 'nfl'
               THEN w2.forecast_date = (f.recorded_at AT TIME ZONE 'UTC')::date
               ELSE w2.fetched_at < f.recorded_at END
    ORDER BY w2.fetched_at DESC
    LIMIT 1) w ON true
WHERE f.taken = 'first' AND f.model_version = %(version)s AND g.season = %(season)s AND g.league = %(league)s
  AND NOT v.dome
"""


def wx_tag(row, rules):
    """'tagged' / 'untagged', or why the game is left out ('no forecast', 'fetched after bet time')."""
    if pd.isna(row["wx_fetched_at"]):
        return "no forecast"
    if row["wx_fetched_at"] >= row["recorded_at"]:
        return "fetched after bet time"
    hit = any(limit is not None and pd.notna(row[col]) and row[col] >= limit for col, limit in rules.items())
    return "tagged" if hit else "untagged"


def cluster_diff(values, tagged, clusters, seed=2027, n_boot=2000):
    """Mean of values in tagged games minus the mean in untagged games, and its bootstrap SE resampling whole
    clusters (weeks), so games of the same week move together.  (None, None) if either group is empty."""
    v, t, c = np.asarray(values, float), np.asarray(tagged, bool), np.asarray(clusters)
    if not t.any() or t.all():
        return None, None
    def diff(i):
        return float(v[i][t[i]].mean() - v[i][~t[i]].mean())
    keys = np.unique(c)
    where = {k: np.where(c == k)[0] for k in keys}
    rng = np.random.default_rng(seed)
    boots = []
    for _ in range(n_boot):
        i = np.concatenate([where[k] for k in rng.choice(keys, len(keys))])
        if t[i].any() and not t[i].all():          # a draw with no tagged (or no untagged) game can't give a difference
            boots.append(diff(i))
    return diff(np.arange(len(v))), float(np.std(boots))


def weather_totals(season, league, version):
    """C-WX (college) / N-WX (NFL), registered 2026-11-27.  Judged: mean total move (bet-time median -> last
    pre-kickoff median) in tagged minus untagged open-air games.  Reported: the under at the bettable number and price
    in tagged games, scoring against our total and the market, counts."""
    d = query(WX_GAMES_SQL, {"season": season, "league": league, "version": version})
    if d.empty:
        return {"games": 0}
    rules = WX_RULES[league]
    d["tag"] = d.apply(lambda row: wx_tag(row, rules), axis=1)
    out = {"left out": d.loc[~d["tag"].isin(["tagged", "untagged"]), "tag"].value_counts().to_dict()}
    d = d[d["tag"].isin(["tagged", "untagged"])].dropna(subset=["bet_tmedian", "last_tmedian"])
    d["move"] = d["last_tmedian"] - d["bet_tmedian"]
    d["week_key"] = d["season_type"] + d["week"].astype(str)

    # College is judged on the regular season (conference championships included); bowls and the CFP are reported
    if league == "cfb":
        groups = {"judged": d[d["season_type"] == "regular"], "bowls and CFP (reported)": d[d["season_type"] != "regular"]}
    else:
        groups = {"judged": d}

    lines = bet_time_lines(season, league, version)
    by_game = dict(tuple(lines.groupby("game_id")))
    for name, g in groups.items():
        tagged = g["tag"] == "tagged"
        res = {"tagged": int(tagged.sum()), "untagged": int((~tagged).sum()),
               "tagged by condition": {col: int((g.loc[tagged, col] >= limit).sum())
                                       for col, limit in rules.items() if limit is not None}}
        delta, se = cluster_diff(g["move"], tagged, g["week_key"])
        if delta is not None and se:
            res["Δ move, tagged − untagged (pts)"] = (f"{delta:+.2f} ± {se:.2f} ({delta / se:+.2f} SE; "
                                                       f"supported if ≤ −{WX_BAR[league]} SE)")
        # The under at the best bettable number and price at bet time, tagged games
        outcomes, units = [], []
        for row in g[tagged].itertuples():
            best = best_bet(by_game[row.game_id], "under") if row.game_id in by_game else None
            if best is None or pd.isna(row.actual_total):
                continue
            o, u = grade("under", best[0], best[1], None, row.actual_total)
            outcomes.append(o)
            units.append(u)
        res["under at the bettable number (tagged)"] = record(outcomes, units)
        # Scoring against our total and against the bet-time market total, tagged vs untagged
        done = g.dropna(subset=["actual_total"])
        done_tagged = done["tag"] == "tagged"
        for label, col in (("result − our total", "our_total"), ("result − bet-time total", "bet_tmedian")):
            diff = done["actual_total"] - done[col]
            res[f"mean {label} (pts)"] = {"tagged": round(float(diff[done_tagged].mean()), 2) if done_tagged.any() else None,
                                          "untagged": round(float(diff[~done_tagged].mean()), 2) if (~done_tagged).any() else None}
        out[name] = res
    return out


# ------------------------------------------------------------------- reversal check, both leagues (reported only)
# Registered 2026-11-27 (model-tests.md): Moskowitz (2021) finds about half of an NFL open -> close move reversed by
# the result.  Do the moves toward us hold up (information) or reverse (sentiment)?
REVERSAL_SQL = """
SELECT f.game_id, f.tier, f.side, f.total_side, f.result, f.actual_total,
       f.our_spread::float AS bet_ours, f.market_spread::float AS bet_line, f.market_total::float AS bet_tline,
       l.our_spread::float AS last_ours, l.market_spread::float AS last_line,
       l.our_total::float AS last_tours, l.market_total::float AS last_tline
FROM pick_results f
JOIN games g ON g.id = f.game_id
JOIN pick_results l ON l.game_id = f.game_id AND l.model_version = f.model_version AND l.taken = 'last'
WHERE f.taken = 'first' AND f.model_version = %(version)s AND g.season = %(season)s AND g.league = %(league)s
  AND f.result IS NOT NULL
"""


def fmt_slope(b, se):
    return None if b is None else f"{b:+.3f} ± {se:.3f}"


def reversal(season, league, version):
    """Reversal check: (1) result slope at the last pre-kickoff line on all games (≈ 0: our information was absorbed;
    < 0: we predict moves that reverse); (2) on our picks, the result after the move regressed on the move itself,
    in points for our side (≈ −0.5 = an ordinary market move that half reverses; ≈ 0 = information); (3) the same
    for totals picks."""
    d = query(REVERSAL_SQL, {"season": season, "league": league, "version": version})
    if d.empty:
        return {"games": 0}
    out = {}

    # 1. All games, at the last line before kickoff
    s = d.dropna(subset=["last_ours", "last_line"])
    b, se = slope_se(s["last_ours"] - s["last_line"], s["result"] - s["last_line"])
    out["spreads: result slope at the last line, all games"] = {"games": len(s), "slope": fmt_slope(b, se)}
    t = d.dropna(subset=["last_tours", "last_tline", "actual_total"])
    b, se = slope_se(t["last_tours"] - t["last_tline"], t["actual_total"] - t["last_tline"])
    out["totals: result slope at the last line, all games"] = {"games": len(t), "slope": fmt_slope(b, se)}

    # 2. Our spread picks: college Plays, NFL 3+ gaps at bet time
    if league == "cfb":
        picks, label = d[d["tier"] == "play"], "spreads: Plays"
    else:
        picks, label = d[(d["bet_ours"] - d["bet_line"]).abs() >= 3], "spreads: 3+ gaps at bet time"
    picks = picks.dropna(subset=["side", "bet_line", "last_line"])
    sgn = np.where(picks["side"] == "home", 1.0, -1.0)
    move = sgn * (picks["bet_line"] - picks["last_line"])      # points the line moved our way after bet time (CLV)
    after = sgn * (picks["last_line"] - picks["result"])       # our side's margin against the last line
    b, se = slope_se(move, after)
    out[label] = {"picks": len(picks), "mean move toward us (pts)": round(float(move.mean()), 2) if len(picks) else None,
                  "slope of result-after-move on the move": fmt_slope(b, se)}

    # 3. Our totals picks
    tp = d.dropna(subset=["total_side", "bet_tline", "last_tline", "actual_total"])
    o = np.where(tp["total_side"] == "over", 1.0, -1.0)
    move = o * (tp["last_tline"] - tp["bet_tline"])            # a rising total helps an over we already hold
    after = o * (tp["actual_total"] - tp["last_tline"])
    b, se = slope_se(move, after)
    out["totals picks"] = {"picks": len(tp), "mean move toward us (pts)": round(float(move.mean()), 2) if len(tp) else None,
                           "slope of result-after-move on the move": fmt_slope(b, se)}
    return out


# ------------------------------------------------------------------------------------------------- picks at bet time
PICKS_SQL = """
SELECT f.game_id, f.season, f.week, f.start_time, f.tier, f.side, f.total_side, f.recorded_at,
       f.our_spread::float, f.our_total::float, f.market_spread::float AS bet_median, f.market_total::float AS bet_tmedian,
       l.market_spread::float AS last_median, l.market_total::float AS last_tmedian,
       b.b_spread::float, b.b_spread_outcome, b.b_spread_units::float, b.b_total::float, b.b_total_outcome,
       b.b_total_units::float
FROM pick_results f
JOIN games g ON g.id = f.game_id
LEFT JOIN pick_results l ON l.game_id = f.game_id AND l.model_version = f.model_version AND l.taken = 'last'
LEFT JOIN pick_results_bettable b ON b.game_id = f.game_id AND b.model_version = f.model_version AND b.taken = 'first'
WHERE f.taken = 'first' AND f.model_version = %(version)s AND f.season = %(season)s AND g.league = 'cfb'
"""


def bet_time_picks(season, version=MODEL_VERSION):
    return query(PICKS_SQL, {"season": season, "version": version})


def line_moves(p):
    """Bet-time median -> last pre-kickoff median, spreads and totals (home-side spreads: lower = home favoured more)."""
    out = {}
    for kind, ours, bet, last, picked in (("spreads", "our_spread", "bet_median", "last_median", p["tier"] == "play"),
                                          ("totals", "our_total", "bet_tmedian", "last_tmedian", p["total_side"].notna())):
        d = p.dropna(subset=[ours, bet, last])
        gap, move = (d[ours] - d[bet]).values, (d[last] - d[bet]).values
        toward = np.sign(gap) * move
        sel = picked.loc[d.index].values
        b, se = slope_se(gap, move)
        out[kind] = {"games": len(d), "slope of move on our gap": None if b is None else f"{b:+.3f} ± {se:.3f}",
                     "picks": int(sel.sum()),
                     "picks: moved toward us %": round(100 * float((toward[sel] > 0).mean()), 1) if sel.any() else None,
                     "picks: mean move toward us (pts)": round(float(toward[sel].mean()), 2) if sel.any() else None}
    return out


# --------------------------------------------------------------------------------------------------- totals agree
B1_AT_BET_TIME_SQL = """
SELECT f.game_id,
       (SELECT pp.total::float FROM paper_predictions pp
        WHERE pp.game_id = f.game_id AND pp.model_version = 'b1-total' AND pp.created_at <= f.recorded_at
        ORDER BY pp.created_at DESC LIMIT 1) AS b1_total
FROM pick_results f
WHERE f.taken = 'first' AND f.model_version = %(version)s AND f.season = %(season)s AND f.total_side IS NOT NULL
"""


def totals_agree(p, season, version=MODEL_VERSION):
    b1 = query(B1_AT_BET_TIME_SQL, {"season": season, "version": version})
    d = p[p["total_side"].notna()].merge(b1, on="game_id", how="left") if len(b1) else p[p["total_side"].notna()].assign(b1_total=np.nan)
    d["b1_total"] = pd.to_numeric(d["b1_total"], errors="coerce")       # all empty before B1 existed -> object column
    ours = np.sign(d["our_total"] - d["b_total"])
    theirs = np.sign(d["b1_total"] - d["b_total"])
    d["tag"] = np.where(d["b1_total"].isna() | d["b_total"].isna() | (theirs == 0), "untagged",
                        np.where(ours == theirs, "agree", "disagree"))
    out = {"counts": d["tag"].value_counts().to_dict()}
    for tag in ("agree", "disagree"):
        g = d[d["tag"] == tag]
        rec = record(g["b_total_outcome"], g["b_total_units"])
        move = np.sign(g["our_total"] - g["bet_tmedian"]) * (g["last_tmedian"] - g["bet_tmedian"])
        rec["mean move toward our side (pts)"] = round(float(move.mean()), 2) if move.notna().any() else None
        out[tag] = rec
    return out


# ------------------------------------------------------------------------------------------------------ weeknight
CONFERENCES_SQL = """
SELECT g.id AS game_id, j->>'homeConference' AS home_conf, j->>'awayConference' AS away_conf
FROM games g
JOIN (SELECT DISTINCT ON (params->>'year') params->>'year' AS year, body
      FROM api_responses WHERE source = 'cfbd' AND endpoint = '/games'
      ORDER BY params->>'year', fetched_at DESC) r ON r.year::int = g.season
JOIN LATERAL jsonb_array_elements(r.body) j ON (j->>'id')::int = g.cfbd_id
WHERE g.league = 'cfb' AND g.season = %(season)s
"""


def weeknight(p, season):
    conf = query(CONFERENCES_SQL, {"season": season})
    d = p.merge(conf, on="game_id", how="left")
    dow = pd.to_datetime(d["start_time"], utc=True).dt.tz_convert("America/New_York").dt.dayofweek
    d["tag"] = dow.isin([0, 1, 2, 3]) & (d["home_conf"].isin(G5_MIDWEEK) | d["away_conf"].isin(G5_MIDWEEK))
    plays = d[d["tag"] & (d["tier"] == "play")]
    return {"tagged games": int(d["tag"].sum()), "games without conference info": int(d["home_conf"].isna().sum()),
            "Plays, at the bettable number": record(plays["b_spread_outcome"], plays["b_spread_units"])}


# ----------------------------------------------------------------------------------------------------------- luck
LUCK_GAMES_SQL = """
SELECT id AS game_id, season, start_time, home_id, away_id, home_points, away_points,
       home_classification AS hc, away_classification AS ac, completed
FROM games WHERE league = 'cfb' AND season BETWEEN %(first)s AND %(season)s
"""


def luck_x(season, S=None, stats=LUCK_STATS, strict=False):
    """{game_id: X} for every game of the season with both teams' previous-game luck (Test L's input).
    S / stats: the per-team-game frame and its columns (default: Test L's, from team_game_stats).  strict=True
    (X-PBP): a previous game without the stats gives no X (Test L's default instead looks back to the last game
    that has them, as it always has)."""
    G = query(LUCK_GAMES_SQL, {"first": 2016, "season": season})
    if S is None:
        S = query("SELECT game_id, team_id, " + ", ".join(stats) + " FROM team_game_stats")
    done = G[G["completed"] & G["home_points"].notna()].copy()
    done["margin"] = done["home_points"] - done["away_points"]
    h = S.add_prefix("h_").rename(columns={"h_game_id": "game_id", "h_team_id": "home_id"})
    a = S.add_prefix("a_").rename(columns={"a_game_id": "game_id", "a_team_id": "away_id"})
    how = "left" if strict else "inner"
    GS = done.merge(h, on=["game_id", "home_id"], how=how).merge(a, on=["game_id", "away_id"], how=how)
    D = ["d_" + m for m in stats]
    for m in stats:
        GS["d_" + m] = GS["h_" + m].astype(float) - GS["a_" + m].astype(float)
    if not strict:
        GS = GS.dropna(subset=D)
    has_stats = GS[D].notna().all(axis=1)
    fbs2 = (GS["hc"] == "fbs") & (GS["ac"] == "fbs")
    train = GS[has_stats & fbs2 & (GS["season"] < season)]
    fit = LinearRegression().fit(train[D], train["margin"])         # deserved margin, from seasons before this one
    cur = GS[GS["season"] == season].copy()
    cur["home_luck"] = np.nan
    rated = has_stats.loc[cur.index]
    if rated.any():
        cur.loc[rated, "home_luck"] = cur.loc[rated, "margin"] - fit.predict(cur.loc[rated, D])
    tl = pd.concat([
        pd.DataFrame({"team_id": cur["home_id"], "opp_cls": cur["ac"], "t": cur["start_time"], "luck": cur["home_luck"]}),
        pd.DataFrame({"team_id": cur["away_id"], "opp_cls": cur["hc"], "t": cur["start_time"], "luck": -cur["home_luck"]}),
    ]).sort_values("t")
    games = G[G["season"] == season][["game_id", "start_time", "home_id", "away_id"]].sort_values("start_time")

    def previous(team_col):
        q = games[["game_id", "start_time", team_col]].rename(columns={team_col: "team_id"})
        m = pd.merge_asof(q, tl.rename(columns={"t": "pt"}), left_on="start_time", right_on="pt", by="team_id",
                          allow_exact_matches=False, direction="backward")
        ok = (m["opp_cls"] == "fbs") & ((m["start_time"] - m["pt"]) <= pd.Timedelta(days=15))
        return m.set_index("game_id")["luck"].where(ok.values)

    x = (previous("home_id") - previous("away_id")).dropna()
    return x.to_dict()


def luck(p, season):
    x = luck_x(season)
    d = p.assign(X=p["game_id"].map(x)).dropna(subset=["X", "bet_median", "last_median"])
    # home margin terms: the market's home margin = -spread, so its rise from bet time to the end = bet - last
    move = (d["bet_median"] - d["last_median"]).values
    b, se = slope_se(d["X"].values, move)
    out = {"games with X": len(d), "slope of line move on X (registered sign: negative)": None if b is None else f"{b:+.4f} ± {se:.4f}"}
    if len(d) >= 30:
        d = d.assign(third=pd.qcut(d["X"], 3, labels=["low X (away luckier)", "middle", "high X (home luckier)"]),
                     move=move)
        out["thirds"] = {str(k): {"n": len(g), "mean X": round(float(g["X"].mean()), 1),
                                  "mean line move (home margin)": round(float(g["move"].mean()), 2)}
                         for k, g in d.groupby("third", observed=True)}
    return out


# --------------------------------------------------------------------------------------------------- DK lookahead
DK_FIRST_SQL = """
WITH first_dk AS (
    SELECT DISTINCT ON (s.game_id) s.game_id, s.fetched_at, s.spread::float AS dk_spread, s.home_price, s.away_price
    FROM odds_snapshots s JOIN games g ON g.id = s.game_id
    WHERE s.book = 'draftkings' AND g.league = 'cfb' AND g.season = %(season)s AND s.spread IS NOT NULL
    ORDER BY s.game_id, s.fetched_at
)
SELECT d.*, g.start_time, (g.away_points - g.home_points)::float AS result, g.completed,
       (SELECT max(e.start_time) FROM games e
        WHERE e.league = 'cfb' AND e.season = g.season AND e.start_time < g.start_time
          AND (e.home_id IN (g.home_id, g.away_id) OR e.away_id IN (g.home_id, g.away_id))) + interval '8 hours' AS earliest,
       (SELECT p.our_spread::float FROM pick_log p
        WHERE p.game_id = d.game_id AND p.model_version = %(version)s
          AND p.recorded_at BETWEEN d.fetched_at AND d.fetched_at + interval '1 hour'
        ORDER BY p.recorded_at LIMIT 1) AS our_spread
FROM first_dk d JOIN games g ON g.id = d.game_id
"""


def dk_lookahead(season, version=MODEL_VERSION):
    d = query(DK_FIRST_SQL, {"season": season, "version": version})
    if d.empty:
        return {"games": 0}
    d["lookahead"] = d["earliest"].notna() & (d["fetched_at"] < d["earliest"])
    la = d[d["lookahead"] & d["our_spread"].notna()].copy()
    la["gap"] = la["our_spread"] - la["dk_spread"]
    big = la[(la["gap"].abs() >= 3) & la["completed"]].copy()
    side_home = big["gap"] < 0                         # our home-side spread lower = we like the home team more
    res = big["result"]
    big["outcome"] = np.where(res == big["dk_spread"], "push",
                              np.where(side_home & (res < big["dk_spread"]) | ~side_home & (res > big["dk_spread"]), "win", "loss"))
    price = np.where(side_home, big["home_price"], big["away_price"]).astype(float)
    big["units"] = np.select([big["outcome"] == "win", big["outcome"] == "loss"],
                             [np.where(price > 0, price / 100, 100 / -price), -1.0], 0.0)
    return {"games with a DK line": len(d), "first DK line was a lookahead": int(d["lookahead"].sum()),
            "lookahead with our line at that snapshot": len(la),
            "3+ gaps, finished, at DK's number and price": record(big["outcome"], big["units"])}


# ------------------------------------------------------------------------------------------------- NFL N-TOT-B1
# plan-2027 section 8.3: (last pre-kickoff median total - bet-time median total) = a * (nfl-v3 raw total at bet time -
# bet-time median) + b * (NFL B1-total - bet-time median) + c.  Judged after the 2027 regular season: a >= 1.96 SE
# (season-week bootstrap, 2,000).  nfl-v3's raw line = its paper_predictions row in force at bet time (no overrides).
NFL_PICKS_SQL = """
SELECT f.game_id, f.recorded_at, g.season, g.week, g.season_type,
       f.market_total::float AS bet_tmedian, l.market_total::float AS last_tmedian,
       (SELECT pp.total::float FROM paper_predictions pp
        WHERE pp.game_id = f.game_id AND pp.model_version = 'nfl-v3' AND pp.created_at <= f.recorded_at
        ORDER BY pp.created_at DESC LIMIT 1) AS ours
FROM pick_results f
JOIN games g ON g.id = f.game_id
LEFT JOIN pick_results l ON l.game_id = f.game_id AND l.model_version = f.model_version AND l.taken = 'last'
WHERE f.taken = 'first' AND f.model_version = 'nfl-v3' AND g.season = %(season)s AND g.league = 'nfl'
"""


def nfl_tot_b1(season, seed=2027):
    from cfb import benchmark
    p = query(NFL_PICKS_SQL, {"season": season})
    if p.empty:
        return {"games": 0}
    G = benchmark.nfl_load(season - 1, season)
    b1 = {}
    for when, x in p.groupby("recorded_at"):
        for gid, (_, total) in benchmark.nfl_predictions(G, season, when, list(x["game_id"])).items():
            b1[gid] = total
    d = p.assign(b1=p["game_id"].map(b1)).dropna(subset=["ours", "b1", "bet_tmedian", "last_tmedian"]).reset_index(drop=True)
    out = {"bet-time picks": len(p), "games with all inputs": len(d)}
    if len(d) < 20:
        return out
    g, gb, mv = (d["ours"] - d["bet_tmedian"]).values, (d["b1"] - d["bet_tmedian"]).values, (d["last_tmedian"] - d["bet_tmedian"]).values
    def fit(i):
        X = np.column_stack([g[i], gb[i], np.ones(len(i))])
        return np.linalg.lstsq(X, mv[i], rcond=None)[0]
    cl = (d["season"].astype(str) + d["season_type"] + d["week"].astype(str)).values
    keys = np.unique(cl)
    where = {k: np.where(cl == k)[0] for k in keys}
    rng = np.random.default_rng(seed)
    boots = np.array([fit(np.concatenate([where[k] for k in rng.choice(keys, len(keys))])) for _ in range(2000)])
    a, b, _ = fit(np.arange(len(d)))
    out.update({"a (our gap, B1 in)": f"{a:+.4f} ± {boots[:, 0].std():.4f} ({a / boots[:, 0].std():+.2f} SE; bar 2.24)",
                "b (B1's gap)": f"{b:+.4f} ± {boots[:, 1].std():.4f}", "week clusters": len(keys)})
    return out


# -------------------------------------------------------------- C-CENS: Arscott's censoring rule, college totals
# Registered 2026-11-27 (model-tests.md, C-CENS).  The paper's numbers, frozen: Tobit SDs of each team's points around
# the score implied by the spread and total (Arscott 2023, Table 3), and the cut for betting the over.
SIGMA_DOG = 11.280
SIGMA_FAV = 11.941
CENS_CUT = 1.00            # bet the over when biasTotals > 1.00 (the stricter 1.75 is reported)

CENS_GAMES_SQL = """
SELECT f.game_id, f.actual_total, f.our_total::float
FROM pick_results f
JOIN games g ON g.id = f.game_id
WHERE f.taken = 'first' AND f.model_version = %(version)s AND g.season = %(season)s AND g.league = 'cfb'
  AND f.actual_total IS NOT NULL
"""


def censoring_bias(mu, sigma):
    """How much a floor at zero raises a team's expected points: E[max(0, X)] - mu for X ~ Normal(mu, sigma)."""
    return sigma * norm.pdf(mu / sigma) - mu * norm.cdf(-mu / sigma)


def bias_totals(spread, total):
    """Arscott's biasTotals (Eq. 13) from a spread (either sign) and a total."""
    s = abs(spread)
    dog = (total - s) / 2          # underdog's implied points (Eq. 6)
    fav = dog + s                  # favourite's implied points (Eq. 7)
    return censoring_bias(fav, SIGMA_FAV) + censoring_bias(dog, SIGMA_DOG)


def censoring(season, version):
    """C-CENS at bet time: the median of the bettable books' spread and total gives biasTotals; the over is graded at
    the best bettable number and price.  Stage 1 was SUPPORTED (2026-12-07, model-tests C-CENS), so this is Stage 2:
    judged once after the 2027 season by the sign check (win rate > 50%, pushes out).  Paper only, never bet in 2027;
    if it passes, C-CENS becomes a 2028 betting candidate (a new registration with its own bar)."""
    games = query(CENS_GAMES_SQL, {"season": season, "version": version})
    if games.empty:
        return {"games": 0}
    lines = bet_time_lines(season, "cfb", version)
    by_game = dict(tuple(lines.groupby("game_id")))
    rows = []
    for g in games.itertuples():
        if g.game_id not in by_game:
            continue
        book_lines = by_game[g.game_id]
        spread, total = book_lines["spread"].median(), book_lines["total"].median()
        if pd.isna(spread) or pd.isna(total) or spread == 0:      # no line, or no underdog
            continue
        bias = bias_totals(spread, total)
        if bias <= CENS_CUT:
            continue
        best = best_bet(book_lines, "over")
        if best is None:
            continue
        outcome, units = grade("over", best[0], best[1], None, g.actual_total)
        rows.append({"bias": bias, "outcome": outcome, "units": units, "total": total,
                     "ours": g.our_total, "actual": g.actual_total})
    d = pd.DataFrame(rows)
    if d.empty:
        return {"games": len(games), "qualifying": 0}
    strict = d[d["bias"] > 1.75]
    wins, losses = int((d["outcome"] == "win").sum()), int((d["outcome"] == "loss").sum())
    if wins + losses == 0:
        sign_check = "no graded bets"
    elif wins > losses:
        sign_check = f"PASSED: {wins}-{losses}, win rate above 50%"
    else:
        sign_check = f"FAILED: {wins}-{losses}, win rate not above 50%"
    return {"games": len(games), "qualifying (biasTotals > 1.00)": len(d),
            "Stage 2 sign check (judged once, after the 2027 season)": sign_check,
            "over at the bettable number": record(d["outcome"], d["units"]),
            "over, biasTotals > 1.75": record(strict["outcome"], strict["units"]),
            "mean our total − market total (pts)": round(float((d["ours"] - d["total"]).mean()), 2),
            "mean result − our total (pts)": round(float((d["actual"] - d["ours"]).mean()), 2)}


# ----------------------------------------------------- C-G5ATS: next-game reaction in non-Power 5 games (reported)
# Registered 2026-11-27 (model-tests.md, C-G5ATS), after Bennett (2021).  A team's A = its last game's margin minus
# what the CFBD closing spread expected (its ATS margin).  Back a team with A >= +14, fade one with A <= -14.
G5ATS_CUT = 14
POWER_CONFERENCES = {"ACC", "Big Ten", "Big 12", "SEC"}

# Every finished game of the season with the CFBD close (mean over providers; NULL if no provider had a spread)
CLOSES_SQL = """
SELECT g.id AS game_id, g.start_time, g.home_id, g.away_id, g.home_points, g.away_points,
       (SELECT avg(l.spread) FROM lines l WHERE l.game_id = g.id AND l.spread IS NOT NULL)::float AS close_spread
FROM games g
WHERE g.league = 'cfb' AND g.season = %(season)s AND g.completed AND g.home_points IS NOT NULL
"""


def last_game_ats(season, bet_games):
    """For each bet game, both teams' ATS margin in their previous game of the season (NaN if that game had no line)."""
    done = query(CLOSES_SQL, {"season": season})
    margin = done["home_points"] - done["away_points"]
    close = done["close_spread"].astype(float)          # all-NULL early in a season would otherwise be text-like
    # Spreads are home-side (the expected away - home margin), so home's ATS margin = margin + spread
    by_team = pd.concat([
        pd.DataFrame({"team_id": done["home_id"], "pt": done["start_time"], "ats": margin + close}),
        pd.DataFrame({"team_id": done["away_id"], "pt": done["start_time"], "ats": -margin - close}),
    ]).sort_values("pt")
    games = bet_games.sort_values("start_time")
    out = games[["game_id"]].copy()
    for side in ("home", "away"):
        q = games[["game_id", "start_time", f"{side}_id"]].rename(columns={f"{side}_id": "team_id"})
        m = pd.merge_asof(q, by_team, left_on="start_time", right_on="pt", by="team_id",
                          allow_exact_matches=False, direction="backward")
        out[f"a_{side}"] = m["ats"].values
    return out


# Bet-time picks in regular-season games between two FBS teams, Notre Dame out (conferences filtered in Python)
G5ATS_GAMES_SQL = """
SELECT f.game_id, f.start_time, f.result, g.home_id, g.away_id, f.market_spread::float AS bet_line
FROM pick_results f
JOIN games g ON g.id = f.game_id
JOIN teams th ON th.id = g.home_id
JOIN teams ta ON ta.id = g.away_id
WHERE f.taken = 'first' AND f.model_version = %(version)s AND g.season = %(season)s AND g.league = 'cfb'
  AND g.season_type = 'regular' AND g.home_classification = 'fbs' AND g.away_classification = 'fbs'
  AND th.school <> 'Notre Dame' AND ta.school <> 'Notre Dame'
"""


def g5ats_side(a_home, a_away, cut=G5ATS_CUT):
    """The side C-G5ATS bets ('home' / 'away'), or None: back a team that beat its last line by cut+, fade one that
    missed it by cut+.  Both teams' signals on the same side = one bet; signals that disagree = no bet.  A missing A
    (NaN) gives no signal, because comparisons with NaN are False."""
    votes = set()
    if a_home >= cut:
        votes.add("home")
    if a_home <= -cut:
        votes.add("away")
    if a_away >= cut:
        votes.add("away")
    if a_away <= -cut:
        votes.add("home")
    return votes.pop() if len(votes) == 1 else None


def g5ats(season, version):
    """C-G5ATS (reported only): bets at the best bettable number and price at bet time, the slope of home's margin
    against the bet-time line on the difference in A, and how A relates to Test L's X in the same games."""
    g = query(G5ATS_GAMES_SQL, {"season": season, "version": version})
    if g.empty:
        return {"games": 0}
    conf = query(CONFERENCES_SQL, {"season": season})
    g = g.merge(conf, on="game_id", how="left")
    g = g[g["home_conf"].notna() & g["away_conf"].notna()
          & ~g["home_conf"].isin(POWER_CONFERENCES) & ~g["away_conf"].isin(POWER_CONFERENCES)]
    if g.empty:
        return {"games": 0}
    g = g.merge(last_game_ats(season, g), on="game_id")
    g["side"] = [g5ats_side(h, a) for h, a in zip(g["a_home"], g["a_away"])]

    lines = bet_time_lines(season, "cfb", version)
    by_game = dict(tuple(lines.groupby("game_id")))
    outcomes, units = [], []
    for row in g[g["side"].notna() & g["result"].notna()].itertuples():
        best = best_bet(by_game[row.game_id], row.side) if row.game_id in by_game else None
        if best is None:
            continue
        o, u = grade(row.side, best[0], best[1], row.result, None)
        outcomes.append(o)
        units.append(u)

    # Home's margin against the bet-time line (home covers when result < line) on the difference in A
    s = g.dropna(subset=["a_home", "a_away", "bet_line", "result"])
    b, se = slope_se(s["a_home"] - s["a_away"], s["bet_line"] - s["result"])
    # Beside Test L: Bennett says ATS form carries over, Test L that the opener over-reacts to luck
    x = pd.Series(luck_x(season), name="luck_x")
    both = s.merge(x, left_on="game_id", right_index=True)
    corr = (round(float(np.corrcoef(both["a_home"] - both["a_away"], both["luck_x"])[0, 1]), 3)
            if len(both) >= 10 else None)
    return {"non-Power 5 games": len(g), "games with a signal": int(g["side"].notna().sum()),
            "bets at the bettable number": record(outcomes, units),
            "slope of home's margin vs the bet-time line on the A difference": fmt_slope(b, se),
            "same games with Test L's X": len(both), "correlation of the A difference with Test L's X": corr}


# ------------------------------------------------------------------- H-LEAN: Pass-tier leans (reported only)
# Registered 2026-11-25 (model-tests.md, H-LEAN).  A lean = a spread pick of tier Pass, graded on the side of the
# market our line is on (games where our line equals the number have no side and are left out).  Never bet in 2027.
BACKTEST_PASS_RATE = 51.0      # backtest Pass at the Bovada open, 2021-25 (n = 1,999), as stated in the registration

LEAN_SQL = """
SELECT r.game_id, r.taken, r.side, r.start_time, g.season_type,
       r.spread_outcome, r.spread_units::float,
       b.b_price, b.b_spread_outcome, b.b_spread_units::float,
       (SELECT f.side FROM pick_results f
        WHERE f.game_id = r.game_id AND f.model_version = r.model_version AND f.taken = 'first') AS first_side,
       (SELECT f.tier FROM pick_results f
        WHERE f.game_id = r.game_id AND f.model_version = r.model_version AND f.taken = 'first') AS first_tier
FROM pick_results r
JOIN games g ON g.id = r.game_id
LEFT JOIN pick_results_bettable b ON b.game_id = r.game_id AND b.model_version = r.model_version AND b.taken = r.taken
WHERE r.model_version = %(version)s AND g.season = %(season)s AND g.league = 'cfb'
  AND r.tier = 'pass' AND r.side IS NOT NULL AND r.spread_outcome IS NOT NULL
"""


def break_even(price):
    """Win rate needed to break even at an American price (-110 -> 52.4%)."""
    return -price / (-price + 100) if price < 0 else 100 / (price + 100)


def leans(season, version):
    """H-LEAN's four measures: (1) Early leans (bet time), (2) Late leans (last save before kickoff), each at the
    bettable number and price with best-anywhere beside it; (3) Late split by whether the Early lean was on the
    other side (the line moved past our number), the same side, or there was no Early lean; (4) break-even at the
    median bettable price and the backtest Pass rate, for comparison.  Regular season and bowls / CFP separately."""
    d = query(LEAN_SQL, {"season": season, "version": version})
    if d.empty:
        return {"leans": 0}
    out = {}
    for part, rows in (("regular season", d[d["season_type"] == "regular"]),
                       ("bowls and CFP", d[d["season_type"] != "regular"])):
        res = {}
        for taken, label in (("first", "1. Early (bet time)"), ("last", "2. Late (last save before kickoff)")):
            g = rows[rows["taken"] == taken]
            res[label] = {"at the bettable number": record(g["b_spread_outcome"], g["b_spread_units"]),
                          "best anywhere": record(g["spread_outcome"], g["spread_units"])}
        late = rows[rows["taken"] == "last"]
        no_early = late["first_side"].isna()
        flipped = ~no_early & (late["first_side"] != late["side"])
        same = ~no_early & (late["first_side"] == late["side"])
        early_pass = late["first_tier"] == "pass"
        # Same side is split by the Early pick's tier: the registration's 2026 figure (32-27) is the Early-Pass part
        parts = {"flipped: Early lean on the other side": flipped,
                 "same side, Early also a Pass": same & early_pass,
                 "same side, Early was a Play or Caution": same & ~early_pass,
                 "no Early lean": no_early}
        res["3. Late, split (at the bettable number)"] = {
            name: record(late.loc[m, "b_spread_outcome"], late.loc[m, "b_spread_units"]) for name, m in parts.items()}
        prices = rows["b_price"].dropna()
        res["4. compare with"] = {
            "break-even at the median bettable price %": round(100 * break_even(float(prices.median())), 1) if len(prices) else None,
            "backtest Pass rate at the open %": BACKTEST_PASS_RATE}
        out[part] = res
    return out


# ----------------------------------------------------------- X-PBP: play-level luck beside Test L (plan-2027 10.1)
# Amended 2026-12-05 (plan-2027 10.1): "interceptable passes" dropped (breakups coded differently each season), so
# interceptions count wholly as luck, like fumble recoveries.
XPBP_STATS = ["success", "ppa_clean", "plays", "fumble_rate"]

# Per team-game, non-garbage scrimmage plays (pass, rush, or a fumble play: ~2,600 fumbles sit on rows flagged as
# neither, e.g. aborted snaps).
XPBP_SQL = """
SELECT p.game_id, p.offense_id AS team_id,
       avg(p.success::int)::float8 AS success,
       (avg(p.ppa) FILTER (WHERE NOT p.is_turnover))::float8 AS ppa_clean,
       count(*)::float8 AS plays,
       avg(p.is_fumble::int)::float8 AS fumble_rate
FROM plays p
JOIN games g ON g.id = p.game_id
WHERE g.league = 'cfb'
  AND (p.is_pass OR p.is_rush OR starts_with(p.play_type, 'Fumble'))
  AND NOT """ + GARBAGE_SQL + """
GROUP BY p.game_id, p.offense_id
"""

MARGINS_SQL = """
SELECT id AS game_id, (home_points - away_points)::float AS margin
FROM games WHERE league = 'cfb' AND season = %(season)s AND home_points IS NOT NULL
"""


def ols_se(X, y, seed=2027, n_boot=2000):
    """OLS coefficients (intercept dropped) of y on the columns of X, with game-bootstrap SEs."""
    X, y = np.asarray(X, float), np.asarray(y, float)
    A = np.column_stack([np.ones(len(X)), X])
    coef = lambda i: np.linalg.lstsq(A[i], y[i], rcond=None)[0][1:]
    rng = np.random.default_rng(seed)
    boots = np.array([coef(rng.integers(0, len(y), len(y))) for _ in range(n_boot)])
    return coef(np.arange(len(y))), boots.std(axis=0)


def luck_pbp(p, season):
    """plan-2027 10.1's six measures, at the champion's bet time, beside Test L's X."""
    x = luck_x(season)
    xp = luck_x(season, query(XPBP_SQL), XPBP_STATS, strict=True)
    margins = query(MARGINS_SQL, {"season": season})
    d = p.assign(X=p["game_id"].map(x), XP=p["game_id"].map(xp)).dropna(subset=["bet_median", "last_median"])
    with_x = d.dropna(subset=["X"])
    out = {"6. coverage: games with X-PBP / games with X": f"{int(d['XP'].notna().sum())} / {len(with_x)}"}
    d = d.dropna(subset=["XP"])
    if len(d) < 10:
        return out
    move = (d["bet_median"] - d["last_median"]).values         # home margin terms, as Test L
    b, se = slope_se(d["XP"].values, move)
    out["1. slope of line move on X-PBP (expected sign: negative)"] = f"{b:+.4f} ± {se:.4f}"
    both = d.dropna(subset=["X"])
    if len(both) >= 10:
        c, cse = ols_se(both[["X", "XP"]].values, (both["bet_median"] - both["last_median"]).values)
        out["2. line move on X and X-PBP together"] = {"X": f"{c[0]:+.4f} ± {cse[0]:.4f}", "X-PBP": f"{c[1]:+.4f} ± {cse[1]:.4f}",
                                                         "games": len(both)}
        out["3. correlation of X and X-PBP"] = round(float(np.corrcoef(both["X"], both["XP"])[0, 1]), 3)
    if len(d) >= 30:
        t = d.assign(third=pd.qcut(d["XP"], 3, labels=["low X-PBP (away luckier)", "middle", "high X-PBP (home luckier)"]),
                     move=move)
        out["4. thirds"] = {str(k): {"n": len(g), "mean X-PBP": round(float(g["XP"].mean()), 1),
                                     "mean line move (home margin)": round(float(g["move"].mean()), 2)}
                            for k, g in t.groupby("third", observed=True)}
    r = d.merge(margins, on="game_id")
    if len(r) >= 10:
        b, se = slope_se(r["XP"].values, (r["margin"] + r["bet_median"]).values)     # home margin - market home margin
        out["5. slope of result (home margin - bet-time median) on X-PBP"] = f"{b:+.4f} ± {se:.4f}"
    return out


# ----------------------------------------------- plan-2027 11.4: v6-all, v6-ridge, H-STACK (and H-AVG) against v6
STACK_VERSIONS = ["v6", "v6-ht2b", "v6-ht4", "v6-all"]          # H-STACK = their equal-weight mean (11.3)
AVG_VERSIONS = ["v6", "v6-ht2b"]                                # H-AVG, as registered
SECTION11_PAPER = STACK_VERSIONS + ["v6-ridge"]
WEEK_BANDS = [(0, 4, "weeks 0-4"), (5, 9, "weeks 5-9"), (10, 99, "weeks 10+")]

# Each version's latest paper row at or before the champion's bet-time pick (8.1), with the game's result
PAPER_AT_BET_TIME_SQL = """
SELECT f.game_id, v.version, pp.spread::float, pp.total::float, pp.weeks_played,
       (g.away_points - g.home_points)::float AS result, (g.away_points + g.home_points)::float AS actual_total
FROM pick_results f
JOIN games g ON g.id = f.game_id
CROSS JOIN unnest(%(versions)s::text[]) AS v(version)
JOIN LATERAL (SELECT pp.spread, pp.total, pp.weeks_played FROM paper_predictions pp
              WHERE pp.game_id = f.game_id AND pp.model_version = v.version AND pp.created_at <= f.recorded_at
              ORDER BY pp.created_at DESC LIMIT 1) pp ON true
WHERE f.taken = 'first' AND f.model_version = %(version)s AND g.season = %(season)s AND g.league = 'cfb'
"""


def section11_frame(p, season, version):
    """One row per bet-time game: each model's spread / total (columns '<model> spread' / '<model> total', H-STACK and
    H-AVG only where all their members have a row), the bet-time and last medians, result, week, tier."""
    pp = query(PAPER_AT_BET_TIME_SQL, {"season": season, "version": version, "versions": SECTION11_PAPER})
    if pp.empty:
        return pd.DataFrame()
    wide = pp.pivot_table(index="game_id", columns="version", values=["spread", "total"])
    d = pd.DataFrame(index=wide.index)
    for kind in ("spread", "total"):
        for v in SECTION11_PAPER:
            d[f"{v} {kind}"] = wide[kind][v] if v in wide[kind] else np.nan
        d[f"H-STACK {kind}"] = d[[f"{v} {kind}" for v in STACK_VERSIONS]].mean(axis=1, skipna=False)
        d[f"H-AVG {kind}"] = d[[f"{v} {kind}" for v in AVG_VERSIONS]].mean(axis=1, skipna=False)
    facts = pp.drop_duplicates("game_id").set_index("game_id")[["result", "actual_total"]]
    weeks = pp[pp["version"] == "v6"].set_index("game_id")["weeks_played"]
    d = d.join(facts).assign(weeks_played=weeks)
    cols = ["game_id", "week", "tier", "bet_median", "last_median", "bet_tmedian", "last_tmedian"]
    return p[cols].merge(d.reset_index(), on="game_id")


def slope(x, y):
    x = x - x.mean()
    return float((x * (y - y.mean())).sum() / (x * x).sum())


def week_boot_se(d, stat, seed=2027, n_boot=2000):
    """Season-week (cluster) bootstrap SE of stat(frame); d is one season, so the clusters are its weeks."""
    groups = [g.index.values for _, g in d.groupby("week")]
    rng = np.random.default_rng(seed)
    vals = [stat(d.loc[np.concatenate([groups[i] for i in rng.integers(0, len(groups), len(groups))])])
            for _ in range(n_boot)]
    return float(np.std(vals))


def paired(d, stat, m):
    """stat(frame, model) for model m minus v6, and its season-week bootstrap SE: 'diff ± se'."""
    diff = lambda f: stat(f, m) - stat(f, "v6")
    return f"{diff(d):+.3f} ± {week_boot_se(d, diff):.3f}"


def side_bets(d, m, lines_by_game, kind, min_gap=3.0, rows=None):
    """Record of model m's side vs the bet-time median (gap >= min_gap; min_gap 0 = any lean), graded at the best
    bettable number and price at bet time."""
    col, bet = (f"{m} spread", "bet_median") if kind == "spread" else (f"{m} total", "bet_tmedian")
    rows = d if rows is None else rows
    outcomes, units = [], []
    for _, r in rows.dropna(subset=[col, bet]).iterrows():
        gap = r[col] - r[bet]
        if gap == 0 or abs(gap) < min_gap or r["game_id"] not in lines_by_game:
            continue
        if kind == "spread":
            side = "home" if gap < 0 else "away"        # home-side spreads: ours lower = home better than the market
        else:
            side = "over" if gap > 0 else "under"
        bb = best_bet(lines_by_game[r["game_id"]], side)
        if bb is None or pd.isna(r["result"]):
            continue
        o, u = grade(side, bb[0], bb[1], r["result"], r["actual_total"])
        outcomes.append(o)
        units.append(u)
    return record(outcomes, units)


def section11(p, season, version=MODEL_VERSION):
    """plan-2027 11.4's three scorecards for v6-all, v6-ridge, H-STACK and H-AVG, each paired with v6 on the games
    where both have a row at bet time.  Reported only; nothing here is judged or selects a bet."""
    d = section11_frame(p, season, version)
    if d.empty:
        return {"games": 0}
    lines = bet_time_lines(season, "cfb", version)
    lines_by_game = {g: x for g, x in lines.groupby("game_id")} if len(lines) else {}
    mae = lambda kind, actual: (lambda f, m: float((f[f"{m} {kind}"] - f[actual]).abs().mean()))
    calib = lambda f, m: slope(f[f"{m} spread"], f["result"])
    move_slope = lambda f, m: slope(f[f"{m} spread"] - f["bet_median"], f["last_median"] - f["bet_median"])
    result_slope = lambda f, m: slope(f[f"{m} spread"] - f["bet_median"], f["result"] - f["bet_median"])
    out = {}
    for m in ("v6-all", "v6-ridge", "H-STACK", "H-AVG"):
        g = d.dropna(subset=[f"{m} spread", "v6 spread", f"{m} total", "v6 total", "result"]).reset_index(drop=True)
        if len(g) < 30:
            out[m] = {"games": len(g)}
            continue
        mv = g.dropna(subset=["last_median"]).reset_index(drop=True)
        acc = {"games": len(g),
               "spread MAE (model, v6)": [round(mae("spread", "result")(g, m), 3), round(mae("spread", "result")(g, "v6"), 3)],
               "Δ spread MAE": paired(g, mae("spread", "result"), m),
               "Δ total MAE": paired(g, mae("total", "actual_total"), m),
               "calibration slope (model, v6)": [round(calib(g, m), 3), round(calib(g, "v6"), 3)],
               "Δ calibration slope": paired(g, calib, m)}
        for lo, hi, label in WEEK_BANDS:
            b = g[g["weeks_played"].between(lo, hi)].reset_index(drop=True)
            acc[f"Δ spread MAE, {label}"] = paired(b, mae("spread", "result"), m) if len(b) >= 30 else f"n = {len(b)}"
        gaps = lambda f, mm, kind, bet: (f[f"{mm} {kind}"] - f[bet])
        ind = {"Δ line-move slope (bet-time median -> last median)": paired(mv, move_slope, m) if len(mv) >= 30 else None,
               "Δ result slope at the bet-time median": paired(g, result_slope, m),
               "3+ spread gaps (model, v6)": [int((gaps(g, m, "spread", "bet_median").abs() >= 3).sum()),
                                              int((gaps(g, "v6", "spread", "bet_median").abs() >= 3).sum())],
               "3+ total gaps (model, v6)": [int((gaps(g, m, "total", "bet_tmedian").abs() >= 3).sum()),
                                             int((gaps(g, "v6", "total", "bet_tmedian").abs() >= 3).sum())],
               "correlation of spread gaps with v6's": round(float(np.corrcoef(gaps(g, m, "spread", "bet_median"),
                                                                               gaps(g, "v6", "spread", "bet_median"))[0, 1]), 3),
               "correlation of total gaps with v6's": round(float(np.corrcoef(gaps(g, m, "total", "bet_tmedian").fillna(0),
                                                                              gaps(g, "v6", "total", "bet_tmedian").fillna(0))[0, 1]), 3)}
        passes = g[g["tier"] == "pass"]
        info = {"ATS 3+ at the bettable number (model, v6)": [side_bets(g, m, lines_by_game, "spread"),
                                                              side_bets(g, "v6", lines_by_game, "spread")],
                "O/U 3+ at the bettable number (model, v6)": [side_bets(g, m, lines_by_game, "total"),
                                                              side_bets(g, "v6", lines_by_game, "total")],
                "leans in the champion's Pass games (model, v6)": [side_bets(g, m, lines_by_game, "spread", 0, passes),
                                                                   side_bets(g, "v6", lines_by_game, "spread", 0, passes)]}
        out[m] = {"accuracy": acc, "independence / edge": ind, "information only": info}
    return out


# ------------------------------------------------- v6-cc (model-tests "v6-cc", registered 2026-12-07)
# Part 1 = adoption (one season: spread accuracy + three no-harm checks); Part 2 = the college family slot (result slope
# at the Bovada open, interim after 2027, final on 2027-2029 pooled, model-tests 11.4 / 11.5). Both models' numbers are
# their latest paper row at or before the champion's bet-time pick (PAPER_AT_BET_TIME_SQL).  Never run on 2016-2026 data.
CC_VERSIONS = ["v6", "v6-cc"]
CC_ALPHA = {"interim": 0.0005, "final": 0.00504}
CC_FIRST_SEASON = 2027

# Bovada's opening spread and the median close across CFBD's providers (home-side numbers, like our spreads)
CC_LINES_SQL = """
SELECT l.game_id, g.season, g.week, g.season_type, g.start_time,
       max(l.spread_open) FILTER (WHERE l.provider = 'Bovada')::float AS bovada_open,
       (percentile_cont(0.5) WITHIN GROUP (ORDER BY l.spread))::float AS median_close
FROM lines l
JOIN games g ON g.id = l.game_id
WHERE l.game_id = ANY(%(game_ids)s)
  AND l.spread IS NOT NULL
GROUP BY l.game_id, g.season, g.week, g.season_type, g.start_time
"""


def cc_frame(seasons, version=MODEL_VERSION):
    """One row per game (2027+ regular season, Bovada open and a closing line): both models' spread / total at bet
    time, the open, the median close, result, and 'week' = season * 100 + week (the season-week cluster)."""
    if min(seasons) < CC_FIRST_SEASON:
        raise ValueError("v6-cc is judged on 2027+ only (2016-26 must not be looked at)")
    frames = []
    for season in seasons:
        pp = query(PAPER_AT_BET_TIME_SQL, {"season": season, "version": version, "versions": CC_VERSIONS})
        if pp.empty:
            continue
        wide = pp.pivot_table(index="game_id", columns="version", values=["spread", "total"])
        if "v6-cc" not in wide["spread"] or "v6" not in wide["spread"]:
            continue
        d = pd.DataFrame({f"{v} {kind}": wide[kind][v] for kind in ("spread", "total") for v in CC_VERSIONS})
        d = d.join(pp.drop_duplicates("game_id").set_index("game_id")[["result", "actual_total"]])
        lines = query(CC_LINES_SQL, {"game_ids": [int(g) for g in d.index]}).set_index("game_id")
        frames.append(d.join(lines, how="inner"))
    if not frames:
        return pd.DataFrame()
    d = pd.concat(frames).reset_index()
    d = d[d["season_type"] == "regular"].dropna(subset=["v6 spread", "v6-cc spread", "bovada_open", "median_close", "result"])
    d["week"] = d["season"] * 100 + d["week"]
    return d.reset_index(drop=True)


def cc_diff(d, stat, lower_is_better=False):
    """v6-cc against v6 on stat(frame, model), signed so + always means v6-cc did better on a 'miss' (lower is better)
    and + = v6-cc higher on a slope; with its season-week bootstrap SE and the difference in SE units."""
    sign = -1 if lower_is_better else 1
    f = lambda x: sign * (stat(x, "v6-cc") - stat(x, "v6"))
    value, se = f(d), week_boot_se(d, f)
    in_se = value / se if se > 0 else 0.0     # identical numbers (se 0): no difference at all
    return {"diff": round(value, 4), "se": round(se, 4), "in_se": round(in_se, 2)}


def cc_side_record(d, m):
    """Model m's 3+ gaps at the Bovada open: W-L against the open, and line move toward us (CLV) both ways."""
    p = d[(d[f"{m} spread"] - d["bovada_open"]).abs() >= 3]
    gap = p[f"{m} spread"] - p["bovada_open"]
    margin = p["result"] - p["bovada_open"]               # < 0: home covered the open
    home = gap < 0                                        # our number lower = we like home more than the open
    wins = int(((home & (margin < 0)) | (~home & (margin > 0))).sum())
    losses = int(((home & (margin > 0)) | (~home & (margin < 0))).sum())
    toward = np.sign(gap) * (p["median_close"] - p["bovada_open"])   # > 0: the line moved our way
    moved = toward[toward != 0]
    return {"ATS 3+ at the Bovada open": f"{wins}-{losses}",
            "CLV %, moved only": round(100 * float((moved > 0).mean()), 1) if len(moved) else None,
            "CLV %, all picks": round(100 * float((toward > 0).mean()), 1) if len(toward) else None,
            "CLV points": round(float(toward.mean()), 3) if len(toward) else None}


def cc_history_games(season):
    """Game ids in `season` where either team's head coach has 2+ earlier seasons of v5 residuals (2020 out)."""
    with connect() as conn:
        res = pd.read_sql(V5_RESIDUAL_SQL, conn)
    res = res[(res["season"] != 2020) & (res["season"] < season)]
    sides = pd.concat([res.assign(team_id=res["home_id"]),
                       res.assign(team_id=res["away_id"])])[["game_id", "team_id", "season"]]
    coach = coach_of_games()
    seasons_per_coach = sides.merge(coach, on=["game_id", "team_id"]).groupby("coach")["season"].nunique()
    veterans = set(seasons_per_coach[seasons_per_coach >= 2].index)
    return set(coach.loc[coach["coach"].isin(veterans), "game_id"])


def cc_report(seasons, look="interim", version=MODEL_VERSION):
    """model-tests "v6-cc": Part 1 (adoption, judged on one season) and Part 2 (look 'interim' after 2027, 'final' on
    2027-29 pooled), plus the reported-only items.  python -m cfb.report_2027 cc 2027 interim"""
    d = cc_frame(seasons, version)
    if len(d) < 30:
        return {"games": len(d)}
    mae = lambda kind, actual: (lambda f, m: float((f[f"{m} {kind}"] - f[actual]).abs().mean()))
    move = lambda f, m: slope(f[f"{m} spread"] - f["bovada_open"], f["median_close"] - f["bovada_open"])
    at_open = lambda f, m: slope(f[f"{m} spread"] - f["bovada_open"], f["result"] - f["bovada_open"])
    spread_mae = cc_diff(d, mae("spread", "result"), lower_is_better=True)
    line_move = cc_diff(d, move)
    result_open = cc_diff(d, at_open)
    totals = d.dropna(subset=["v6 total", "v6-cc total", "actual_total"]).reset_index(drop=True)
    total_mae = cc_diff(totals, mae("total", "actual_total"), lower_is_better=True)
    ok = lambda x, bar: x["in_se"] >= bar
    part1 = {"games": len(d),
             "1. spread ΔMAE, v6 − v6-cc (needs ≥ 1 SE)": spread_mae,
             "2. Δ line-move slope, open → median close (needs ≥ −1 SE)": line_move,
             "3. Δ result slope at the Bovada open (needs ≥ −1 SE)": result_open,
             "4. total ΔMAE, v6 − v6-cc (needs ≥ −1 SE)": total_mae}
    part1["supported"] = ok(spread_mae, 1) and ok(line_move, -1) and ok(result_open, -1) and ok(total_mae, -1)
    G = int(d["week"].nunique())
    bar = float(t_dist.ppf(1 - CC_ALPHA[look], G - 1))
    part2 = {"look": look, "seasons": seasons, "week clusters G": G, "bar t(G − 1)": round(bar, 2),
             "Δ result slope at the Bovada open": result_open, "supported": ok(result_open, bar)}
    vets = set().union(*[cc_history_games(s) for s in seasons])
    split = {}
    for label, rows in (("coach with 2+ seasons", d[d["game_id"].isin(vets)]),
                        ("the rest", d[~d["game_id"].isin(vets)])):
        rows = rows.reset_index(drop=True)
        split[label] = cc_diff(rows, mae("spread", "result"), lower_is_better=True) if len(rows) >= 30 else f"n = {len(rows)}"
    by_month = {month: round(mae("spread", "result")(rows, "v6") - mae("spread", "result")(rows, "v6-cc"), 3)
                for month, rows in d.groupby(d["start_time"].dt.strftime("%Y-%m"))}
    reported = {"v6": cc_side_record(d, "v6"), "v6-cc": cc_side_record(d, "v6-cc"),
                "spread ΔMAE by coach history": split, "spread ΔMAE by month (v6 − v6-cc)": by_month}
    return {"part 1 (adoption)": part1, "part 2 (betting information)": part2, "reported only": reported}


def report(season, version=MODEL_VERSION):
    p = bet_time_picks(season, version)
    if p.empty:
        return {"season": season, "version": version, "picks": 0}
    return {"season": season, "version": version, "bet-time picks": len(p),
            "line_moves": line_moves(p), "totals_agree": totals_agree(p, season, version),
            "weeknight": weeknight(p, season), "luck": luck(p, season), "dk_lookahead": dk_lookahead(season, version),
            "nfl_tot_b1": nfl_tot_b1(season),
            "weather_cfb": weather_totals(season, "cfb", version),
            "weather_nfl": weather_totals(season, "nfl", "nfl-v3"),
            "reversal_cfb": reversal(season, "cfb", version),
            "reversal_nfl": reversal(season, "nfl", "nfl-v3"),
            "censoring": censoring(season, version),
            "g5ats": g5ats(season, version),
            "leans": leans(season, version),
            "xpbp": luck_pbp(p, season),
            "section11": section11(p, season, version)}


if __name__ == "__main__":
    if sys.argv[1] == "cc":            # python -m cfb.report_2027 cc 2027 interim   /   cc 2027-2029 final
        first, _, last = sys.argv[2].partition("-")
        seasons = list(range(int(first), int(last or first) + 1))
        print(json.dumps(cc_report(seasons, sys.argv[3]), indent=1, default=str, ensure_ascii=False))
    else:
        print(json.dumps(report(int(sys.argv[1])), indent=1, default=str))
