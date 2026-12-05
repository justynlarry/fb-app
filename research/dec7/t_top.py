# T-TOP (docs/model-tests.md, pre-registered 2026-12-01, approved with k = 3).  Run ONCE, after H-AVAIL.
# Feature: top_share = the team's mean possession share over its earlier time_ok games this season (regular and
# postseason, kicked off before this game), shrunk toward last season's mean share with k = 3 games of prior:
# (n x this season's mean + 3 x last season's mean) / (n + 3).  No last season (new to FBS or no time_ok games) -> the
# prior is 0.5.  opp_top_share = the opponent's.  share = possession_s / (possession_s + defense_s) (view
# team_game_drives).  Candidate: v5 + top_share + opp_top_share, LinearRegression, walk-forward (rows 2017-25,
# predictions 2018-25); baseline replay vs stored v5 must have mean |diff| < 0.01 before judging.
# Rule (accuracy adoption rule since 2026-11-18), judged 2021-25:
#   1. spread MAE better pooled (all games with a closing line) and in at least 4 of 5 seasons;
#   2. at the Bovada reference open, season-week paired bootstrap 2,000: Δ result slope >= -1 SE; Δ line-move slope
#      (Bovada open -> median close) >= -1 SE; CLV points (3+ picks, Bovada open -> Bovada close) not down > 2 SE.

from cfb import model

K_TOP = 3
TOP_SQL = """
SELECT d.game_id, d.team_id, g.season, g.start_time, d.possession_s::float / (d.possession_s + d.defense_s) AS share
FROM team_game_drives d
JOIN games g ON g.id = d.game_id
WHERE g.league = 'cfb' AND d.time_ok AND d.possession_s + d.defense_s > 0
"""

banner("T-TOP: possession share as a points-model feature")
rows = model.build_rows(2025)
shares = query(TOP_SQL)
last_mean = shares.groupby(["team_id", "season"])["share"].mean()
by_team = {k: g.sort_values("start_time") for k, g in shares.groupby(["team_id", "season"])}
starts = query("SELECT id AS game_id, start_time FROM games WHERE league = 'cfb'").set_index("game_id")["start_time"]


def top_share(team, season, game):
    prior = last_mean.get((team, season - 1), 0.5)
    g = by_team.get((team, season))
    earlier = g[g["start_time"] < starts[game]] if g is not None else []
    n = len(earlier)
    return (n * (earlier["share"].mean() if n else 0.0) + K_TOP * prior) / (n + K_TOP)


rows["top_share"] = [top_share(t, s, g) for t, s, g in zip(rows["team_id"], rows["season"], rows["game_id"])]
opp = rows[["game_id", "team_id", "top_share"]].rename(columns={"team_id": "opponent_id", "top_share": "opp_top_share"})
rows = rows.merge(opp, on=["game_id", "opponent_id"], how="left")
model.VERSION_FEATURES["t-top"] = model.VERSION_FEATURES["v5"] + ["top_share", "opp_top_share"]
print(f"rows {len(rows)}; top_share SD {rows['top_share'].std():.4f}; missing opp_top_share "
      f"{int(rows['opp_top_share'].isna().sum())}")
tok = query("SELECT g.season, avg(d.time_ok::int)::float AS ok FROM team_game_drives d JOIN games g ON g.id = d.game_id "
            "WHERE g.league = 'cfb' AND g.season BETWEEN 2021 AND 2025 GROUP BY 1 ORDER BY 1")
print("share of team-games with time_ok by season:", dict(zip(tok["season"], tok["ok"].round(3))))

parts = []
for season in range(2018, 2026):
    train_rows = rows[rows["season"] < season]
    out = {}
    for version in ("v5", "t-top"):
        fit = model.train(train_rows, version)
        p = model.pair_predictions(fit, rows[rows["season"] == season], version)
        out[version] = p.set_index("game_id")
        if version == "t-top" and season == 2025:
            coefs = dict(zip(model.VERSION_FEATURES[version], fit.coef_))
            sd = rows["top_share"].std()
            print(f"coefficients (points per SD of share, 2025 training): top_share {coefs['top_share'] * sd:+.2f}, "
                  f"opp_top_share {coefs['opp_top_share'] * sd:+.2f}")
    parts.append(pd.DataFrame({"base_spread": out["v5"]["away_points"] - out["v5"]["home_points"],
                               "base_total": out["v5"]["away_points"] + out["v5"]["home_points"],
                               "cand_spread": out["t-top"]["away_points"] - out["t-top"]["home_points"],
                               "cand_total": out["t-top"]["away_points"] + out["t-top"]["home_points"],
                               "weeks_played": out["v5"]["weeks_played"]}))
pred = pd.concat(parts).reset_index()
stored = query(PREDICTIONS_SQL, {"version": "v5", "backtest": True})
chk = pred.merge(stored, on="game_id")
replay = float(np.abs(chk["base_spread"] - chk["our_spread"]).mean())
print(f"baseline replay vs stored v5: n {len(chk)}, mean |diff| {replay:.4f} (must be < 0.01) -> {verdict(replay < 0.01)}")

g = query(GAMES_SQL, {"first": 2021, "last": 2025}).merge(query(MARKET_SQL), on="game_id", how="left")
d = g.merge(pred, on="game_id").dropna(subset=["result"]).reset_index(drop=True)
judged = d.dropna(subset=["mean_close"]).reset_index(drop=True)
at_open = d.dropna(subset=["bov_open", "bov_close", "median_close"]).reset_index(drop=True)
print(f"judged games 2021-25 with a closing line: {len(judged)}; with a Bovada open and close: {len(at_open)}")

if not COUNT_ONLY and replay >= 0.01:
    print("\nBASELINE REPLAY FAILED: stopping before any judgement (fix the replay first; nothing was judged).")
elif not COUNT_ONLY:
    mae = lambda f, col: float((f[col] - f["result"]).abs().mean())
    base_mae, cand_mae = mae(judged, "base_spread"), mae(judged, "cand_spread")
    better = 0
    banner("T-TOP rule 1: spread MAE (2021-25, games with a closing line)")
    for season, s in judged.groupby("season"):
        b, c = mae(s, "base_spread"), mae(s, "cand_spread")
        better += c < b
        print(f"  {season}: {b:.3f} -> {c:.3f} ({c - b:+.3f})")
    print(f"pooled {base_mae:.3f} -> {cand_mae:.3f}; better in {better} of 5 -> "
          f"{verdict(cand_mae < base_mae and better >= 4)}")

    def res_slope(f, col):
        return slope(f[col] - f["bov_open"], f["result"] - f["bov_open"])

    def move_slope(f, col):
        return slope(f[col] - f["bov_open"], f["median_close"] - f["bov_open"])

    def clv(f, col):
        gap = f[col] - f["bov_open"]
        return float((np.sign(gap) * (f["bov_close"] - f["bov_open"]))[gap.abs() >= 3].mean())

    banner("T-TOP rule 2: no harm at the Bovada open (season-week paired bootstrap)")
    ok2 = True
    for name, fn, limit in (("Δ result slope", res_slope, -1), ("Δ line-move slope", move_slope, -1),
                            ("Δ CLV points (3+)", clv, -2)):
        diff = lambda f: fn(f, "cand_spread") - fn(f, "base_spread")
        dv, se = diff(at_open), week_boot(at_open, diff)
        ok = dv / se >= limit
        ok2 &= ok
        print(f"{name}: {fn(at_open, 'base_spread'):+.4f} -> {fn(at_open, 'cand_spread'):+.4f}, "
              f"Δ {dv:+.4f} ± {se:.4f} = {dv / se:+.2f} SE (limit {limit}) -> {verdict(ok)}")
    print(f"\nT-TOP: {'PASS (accuracy)' if (cand_mae < base_mae and better >= 4) and ok2 else 'FAIL'}")

    banner("T-TOP reported, not judged")
    tm = lambda f, col: float((f[col] - f["actual_total"]).abs().mean())
    print(f"total MAE pooled {tm(judged, 'base_total'):.3f} -> {tm(judged, 'cand_total'):.3f}; by season "
          + ", ".join(f"{s} {tm(x, 'base_total'):.3f} -> {tm(x, 'cand_total'):.3f}" for s, x in judged.groupby("season")))
    early = judged[judged["weeks_played"] <= 4]
    print(f"weeks 0-4 spread MAE (n {len(early)}): {mae(early, 'base_spread'):.3f} -> {mae(early, 'cand_spread'):.3f}")
    for col in ("base_spread", "cand_spread"):
        gap = at_open[col] - at_open["bov_open"]
        picks = at_open[gap.abs() >= 3]
        win = spread_outcome(picks[col], picks["bov_open"], picks["result"])
        toward = np.sign(gap[picks.index]) * (picks["bov_close"] - picks["bov_open"])
        print(f"{col}: ATS 3+ at the Bovada open {rate(win)[0]}; CLV % moved-only "
              f"{100 * (toward[toward != 0] > 0).mean():.1f}, all picks {100 * (toward > 0).mean():.1f}")
