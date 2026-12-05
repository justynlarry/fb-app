# C-CENS Stage 1 (docs/model-tests.md, pre-registered 2026-11-27; §11.5 keeps its normal bar).  Run ONCE, after 5A.
# Arscott (2023): bet the over when biasTotals > 1.00 (S = |spread|, T = total; d = (T - S)/2, f = d + S;
# biasTotals = bias(f, 11.941) + bias(d, 11.280)).  Games: every game with an FBS team, 2018-2025, regular season and
# postseason (2020 included, flagged).  Close = the mean over CFBD /lines providers of spread and total.  Spread 0 left
# out; pushes excluded.  Supported if (p - 0.5) / sqrt(0.25 / n) >= 2.54.

from cfb.report_2027 import CENS_CUT, bias_totals

banner("C-CENS Stage 1: Arscott's censoring rule, the over at the CFBD close")
g = query(GAMES_SQL, {"first": 2018, "last": 2025})
g = g[(g["hc"] == "fbs") | (g["ac"] == "fbs")].merge(query(MARKET_SQL), on="game_id", how="left")
g = g.dropna(subset=["mean_close", "mean_close_total"])
g = g[g["mean_close"] != 0].copy()
g["bias"] = [bias_totals(s, t) for s, t in zip(g["mean_close"], g["mean_close_total"])]
q = g[g["bias"] > CENS_CUT].copy()
print(f"games with an FBS team 2018-25 with a mean close spread (non-zero) and total: {len(g)}")
print("qualifying overs (biasTotals > 1.00) per season:", q.groupby("season").size().to_dict(), "total", len(q),
      "| 1.75 cut:", int((g["bias"] > 1.75).sum()))

if not COUNT_ONLY:
    q["win"] = total_outcome(True, q["mean_close_total"], q["actual_total"])
    text, (w, n, p) = rate(q["win"])
    z = (p - 0.5) / np.sqrt(0.25 / n)
    print(f"\nover at the close when biasTotals > 1.00: {text}")
    print(f"z = (p - 0.5) / sqrt(0.25 / n) = {z:+.2f} vs bar 2.54 -> {'SUPPORTED' if z >= 2.54 else 'NOT SUPPORTED'}")

    banner("C-CENS reported, not judged")
    print(f"p against 52.38%: {100 * (p - 0.5238):+.1f} pts")
    for season, s in q.groupby("season"):
        print(f"  {season}{' (no-crowd season, flagged)' if season == 2020 else ''}: {rate(s['win'])[0]}")
    no20 = q[q["season"] != 2020]
    t20, (_, n20, p20) = rate(no20["win"])
    print(f"without 2020: {t20}, z {(p20 - 0.5) / np.sqrt(0.25 / n20):+.2f}")
    strict = g[g["bias"] > 1.75].copy()
    strict["win"] = total_outcome(True, strict["mean_close_total"], strict["actual_total"])
    print("the 1.75 cut:", rate(strict["win"])[0])
    o = g[g["season"] >= 2021].dropna(subset=["mixed_open", "mixed_open_total"])
    o = o[o["mixed_open"] != 0].copy()
    o["bias_open"] = [bias_totals(s, t) for s, t in zip(o["mixed_open"], o["mixed_open_total"])]
    o = o[o["bias_open"] > CENS_CUT].copy()
    o["win"] = total_outcome(True, o["mixed_open_total"], o["actual_total"])
    print("the same rule at the CFBD open (mean of spreadOpen / overUnderOpen), 2021-25:", rate(o["win"])[0])
    v6 = query(PREDICTIONS_SQL, {"version": "v6", "backtest": True})
    m = q.merge(v6, on="game_id")
    if len(m):
        print(f"v6 in these games (n {len(m)}): mean v6 total {m['our_total'].mean():.1f}, "
              f"mean (result - v6 total) {(m['actual_total'] - m['our_total']).mean():+.2f}")
    else:
        print("v6 in these games: no v6 backtest rows are stored (none exist yet), so nothing to report")
