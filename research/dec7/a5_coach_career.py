# Holdout 5A (docs/model-tests.md section 5A, amended 2026-11-13 and 2026-11-16; §11.2).  Run ONCE, first in the queue.
# Models: v5 features + coach_career + opp_coach_career (shrunk coach residual vs v5, K = 100, seasons before the game's
# season; for 2026 the v5 walk-forward games 2018-25, 2020 excluded) vs the same fit with v5 features only.
# Fit: Ridge(alpha = 1) on standardized features, trained on every 2017-25 row with a final score.  Both use v5
# walk-forward rows for 2026 and every confirmed 2026 coach_changes row (§11.2).
# Games: every completed 2026 FBS-involved game with a Bovada open.  Main metric: paired Δslope at the Bovada open
# ((result - open) on (ours - open)), paired game bootstrap 2,000.
#   Confirmed:  Δslope >= 2.24 x paired SE AND spread MAE better AND ATS 3+ at open not down > 2 pp AND CLV points
#               (Bovada open -> Bovada close, toward us, on 3+ picks) not down > 2 paired SE.
#   Consistent: Δslope > 0 and the other checks as above (track in 2027 frozen; no adoption on this alone).
#   Rejected:   Δslope <= 0 or MAE worse.
# Reported beside it: the same metrics at the mixed open (mean of every provider's open, CLV to the mean close).

from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from cfb import model
from cfb.all_features import COACH_FEATURES, add_coach_columns

banner("Holdout 5A: coach career as a learned feature, 2026 at the Bovada open")
rows = add_coach_columns(model.build_rows(2026))
base_features = model.VERSION_FEATURES["v5"]
coach_features = base_features + COACH_FEATURES
known = rows[(rows["season"] <= 2025)].dropna(subset=["points"])
cur = rows[rows["season"] == 2026].copy()
print(f"training rows 2017-25: {len(known)}; 2026 rows: {len(cur)}; 2026 rows with a coach_career value: "
      f"{int((cur['coach_career'] != 0).sum())}")
n_changes = query("SELECT count(*) AS n FROM coach_changes WHERE season = 2026 AND status = 'confirmed'")["n"][0]
print(f"confirmed 2026 coach_changes rows used: {n_changes}")

preds = {}
for name, feats in (("baseline", base_features), ("coach", coach_features)):
    fit = make_pipeline(StandardScaler(), Ridge(alpha=1.0)).fit(known[feats].astype(float), known["points"].astype(float))
    cur["pred_" + name] = fit.predict(cur[feats].astype(float))
    if name == "coach":
        coefs = dict(zip(feats, fit.named_steps["ridge"].coef_ / fit.named_steps["standardscaler"].scale_))
        print("coach coefficients (points per point of shrunk residual):",
              {k: round(float(coefs[k]), 3) for k in COACH_FEATURES})

g = query(GAMES_SQL, {"first": 2026, "last": 2026}).merge(query(MARKET_SQL), on="game_id", how="left")
home = cur.merge(g[["game_id", "home_id"]], on="game_id")
side = {}
for name in ("baseline", "coach"):
    h = home[home["team_id"] == home["home_id"]].set_index("game_id")["pred_" + name]
    a = home[home["team_id"] != home["home_id"]].set_index("game_id")["pred_" + name]
    side[name] = (a - h).rename(name)
d = g.join(pd.concat(side, axis=1), on="game_id")
d = d[((d["hc"] == "fbs") | (d["ac"] == "fbs")) & d["completed"] & d["result"].notna()].dropna(
    subset=["baseline", "coach", "bov_open"]).reset_index(drop=True)
live_v5 = query(PREDICTIONS_SQL, {"version": "v5", "backtest": False})
chk = d.merge(live_v5, on="game_id")
print(f"games (completed 2026, FBS-involved, Bovada open, both models): {len(d)} (registration: about 750); "
      f"baseline vs stored live v5 spread, mean |diff| {np.abs(chk['baseline'] - chk['our_spread']).mean():.3f} "
      f"(different fit: Ridge on 2017-25 vs the live LinearRegression)")
for name in ("baseline", "coach"):
    print(f"3+ picks at the Bovada open, {name}: {int(((d[name] - d['bov_open']).abs() >= 3).sum())}")


def measures(f, open_col, close_col):
    out = {}
    for name in ("baseline", "coach"):
        gap = f[name] - f[open_col]
        out[name + "_slope"] = slope(gap, f["result"] - f[open_col])
        out[name + "_mae"] = float((f[name] - f["result"]).abs().mean())
        picks = gap.abs() >= 3
        win = spread_outcome(f[name], f[open_col], f["result"])[picks.values]
        out[name + "_ats"] = float(np.nanmean(win))
        out[name + "_clv"] = float((np.sign(gap) * (f[close_col] - f[open_col]))[picks].mean())
    return out


if not COUNT_ONLY:
    for label, open_col, close_col, primary in (("Bovada open (primary)", "bov_open", "bov_close", True),
                                                ("mixed open (reported only)", "mixed_open", "mean_close", False)):
        f = d.dropna(subset=[open_col, close_col]).reset_index(drop=True)
        m = measures(f, open_col, close_col)
        dslope = m["coach_slope"] - m["baseline_slope"]
        se = game_boot(f, lambda x: (lambda mm: mm["coach_slope"] - mm["baseline_slope"])(measures(x, open_col, close_col)))
        dclv = m["coach_clv"] - m["baseline_clv"]
        se_clv = game_boot(f, lambda x: (lambda mm: mm["coach_clv"] - mm["baseline_clv"])(measures(x, open_col, close_col)))
        banner(f"5A at the {label}: n = {len(f)}")
        print(f"slope at the open: baseline {m['baseline_slope']:+.3f}, coach {m['coach_slope']:+.3f}; "
              f"Δslope {dslope:+.4f} ± {se:.4f} = {dslope / se:+.2f} paired SE (bar 2.24)")
        print(f"spread MAE: baseline {m['baseline_mae']:.3f}, coach {m['coach_mae']:.3f}")
        print(f"ATS 3+ at the open: baseline {100 * m['baseline_ats']:.2f}%, coach {100 * m['coach_ats']:.2f}% "
              f"(Δ {100 * (m['coach_ats'] - m['baseline_ats']):+.2f} pp; limit -2)")
        print(f"CLV points (3+ picks): baseline {m['baseline_clv']:+.3f}, coach {m['coach_clv']:+.3f}; "
              f"Δ {dclv:+.3f} ± {se_clv:.3f} = {dclv / se_clv:+.2f} paired SE (limit -2)")
        if primary:
            mae_ok = m["coach_mae"] < m["baseline_mae"]
            others = mae_ok and (m["coach_ats"] - m["baseline_ats"] >= -0.02) and (dclv / se_clv >= -2)
            if dslope <= 0 or not mae_ok:
                outcome = "REJECTED (drop the idea; no variants)"
            elif dslope >= 2.24 * se and others:
                outcome = "CONFIRMED"
            elif others:
                outcome = "CONSISTENT (track in 2027 frozen; no adoption on this alone)"
            else:
                outcome = "none of the three as written: Δslope > 0 and MAE better, but ATS or CLV failed its limit"
            print(f"\n5A OUTCOME: {outcome}")
