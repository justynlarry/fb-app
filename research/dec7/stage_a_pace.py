# Neutral-pace Stage A (docs/plan-2027.md 10.2, approved 2026-12-05, amended the same day: pace from drives).  Run ONCE,
# after the Dec 7 queue.  Candidate v6-pace = v6 + neutral_pace rated like the other metrics (cfb.all_features
# add_pace_columns: off_ / oppdef_ / def_ / oppoff_), LinearRegression like v6.  Walk-forward 2018-25 (rows 2017-25),
# judged on 2021-25.  Gates before judging: v6 replayed by this code vs cfb.freeze_check.walk's v6 (mean |diff| < 0.01),
# and the rating code checked on an existing metric (plays rated by paper_features.rated_columns vs the model's own
# off_plays; correlation >= 0.999).
# Rule:
#   1. total MAE better pooled (all judged games with a closing total) and in at least 4 of 5 seasons;
#   2. no harm, season-week paired bootstrap (2,000) at the Bovada reference open:
#      spread MAE not worse by more than 1 paired SE; delta totals line-move slope (Bovada open -> Bovada close)
#      >= -1 paired SE; O/U 3+ at the Bovada open not down by more than 1.0 pp.
#   Pass = all of 1 and 2 (accuracy only; earns a 2027 paper model).  Fail -> don't-retry list.

from cfb import model
from cfb import all_features as AF
from cfb import paper_features as PF
from cfb.freeze_check import walk

banner("Neutral-pace Stage A: v6-pace vs v6 (totals accuracy rule)")
rows = model.build_rows(2025)
tg = AF.all_team_games()
rows = AF.add_pace_columns(rows, tg)
print(f"rows {len(rows)}; pace columns missing: "
      + ", ".join(f"{c} {int(rows[c].isna().sum())}" for c in AF.PACE_FEATURES))
cov = tg[tg["season"].between(2016, 2025)].groupby("season")["neutral_pace"]
print("neutral_pace coverage by season (share of team-games, mean seconds per play):",
      {s: (round(float(x.notna().mean()), 3), round(float(x.mean()), 1)) for s, x in cov})

# gate A: the rating code on an existing metric (plays)
plays_cols = ["off_plays", "oppdef_plays", "def_plays", "oppoff_plays"]
check = PF.rated_columns(rows.drop(columns=[c for c in plays_cols if c in rows]), tg, ["plays"], matchup=True)
chk = rows[["game_id", "team_id", "off_plays"]].merge(check[["game_id", "team_id", "off_plays"]],
                                                       on=["game_id", "team_id"], suffixes=("_model", "_rated"))
r_plays = float(np.corrcoef(chk["off_plays_model"], chk["off_plays_rated"])[0, 1])
gate_a = r_plays >= 0.999
print(f"rating check on plays: n {len(chk)}, corr {r_plays:.5f}, mean |diff| "
      f"{(chk['off_plays_model'] - chk['off_plays_rated']).abs().mean():.4f} plays -> {verdict(gate_a)}")

# walk-forward predictions, both versions by the app's own code
parts, coefs = [], {}
for season in range(2018, 2026):
    train_rows = rows[rows["season"] < season]
    out = {}
    for version in ("v6", "v6-pace"):
        fit = model.train(train_rows, version, season)
        out[version] = model.pair_predictions(fit, rows[rows["season"] == season], version).set_index("game_id")
        if version == "v6-pace" and season == 2025:
            coefs = dict(zip(model.VERSION_FEATURES[version], fit.coef_))
    parts.append(pd.DataFrame({"base_spread": out["v6"]["away_points"] - out["v6"]["home_points"],
                               "base_total": out["v6"]["away_points"] + out["v6"]["home_points"],
                               "cand_spread": out["v6-pace"]["away_points"] - out["v6-pace"]["home_points"],
                               "cand_total": out["v6-pace"]["away_points"] + out["v6-pace"]["home_points"]}))
pred = pd.concat(parts).reset_index()

# gate B: v6 replay vs freeze_check's v6
home_of = dict(query("SELECT id, home_id FROM games WHERE league = 'cfb'").itertuples(index=False, name=None))
fc = walk(rows, model.VERSION_FEATURES["v6"], home_of)["line"].rename("fc_line")
rep = pred.set_index("game_id").join(fc, how="inner")
replay = float((rep["base_spread"] - rep["fc_line"]).abs().mean())
gate_b = replay < 0.01
print(f"v6 replay vs freeze_check.walk: n {len(rep)}, mean |diff| {replay:.4f} (must be < 0.01) -> {verdict(gate_b)}")

g = query(GAMES_SQL, {"first": 2021, "last": 2025}).merge(query(MARKET_SQL), on="game_id", how="left")
d = g.merge(pred, on="game_id").dropna(subset=["result"]).reset_index(drop=True)
judged_t = d.dropna(subset=["mean_close_total"]).reset_index(drop=True)
judged_s = d.dropna(subset=["mean_close"]).reset_index(drop=True)
open_t = d.dropna(subset=["bov_open_total", "bov_close_total"]).reset_index(drop=True)
open_s = d.dropna(subset=["bov_open", "bov_close", "median_close"]).reset_index(drop=True)
print(f"judged 2021-25: totals with a closing total {len(judged_t)}; spreads with a closing line {len(judged_s)}; "
      f"Bovada open + close total {len(open_t)}; Bovada open + close spread {len(open_s)}")

if not COUNT_ONLY and not (gate_a and gate_b):
    print("\nA GATE FAILED: stopping before any judgement (nothing was judged; fix the replay / rating check first).")
elif not COUNT_ONLY:
    tmae = lambda f, col: float((f[col] - f["actual_total"]).abs().mean())
    smae = lambda f, col: float((f[col] - f["result"]).abs().mean())

    banner("Stage A rule 1: total MAE (2021-25, games with a closing total)")
    better = 0
    for season, s in judged_t.groupby("season"):
        b, c = tmae(s, "base_total"), tmae(s, "cand_total")
        better += c < b
        print(f"  {season}: {b:.3f} -> {c:.3f} ({c - b:+.3f})")
    tb, tc = tmae(judged_t, "base_total"), tmae(judged_t, "cand_total")
    ok1 = tc < tb and better >= 4
    print(f"pooled {tb:.3f} -> {tc:.3f}; better in {better} of 5 -> {verdict(ok1)}")

    banner("Stage A rule 2: no harm (season-week paired bootstrap at the Bovada reference open)")
    d_smae = lambda f: smae(f, "cand_spread") - smae(f, "base_spread")
    dv, se = d_smae(judged_s), week_boot(judged_s, d_smae)
    ok_s = dv / se <= 1
    print(f"spread MAE {smae(judged_s, 'base_spread'):.3f} -> {smae(judged_s, 'cand_spread'):.3f}, "
          f"Δ {dv:+.4f} ± {se:.4f} = {dv / se:+.2f} SE (worse by at most +1) -> {verdict(ok_s)}")

    def tmove(f, col):
        return slope(f[col] - f["bov_open_total"], f["bov_close_total"] - f["bov_open_total"])

    d_tmove = lambda f: tmove(f, "cand_total") - tmove(f, "base_total")
    dv, se = d_tmove(open_t), week_boot(open_t, d_tmove)
    ok_m = dv / se >= -1
    print(f"totals line-move slope {tmove(open_t, 'base_total'):+.4f} -> {tmove(open_t, 'cand_total'):+.4f}, "
          f"Δ {dv:+.4f} ± {se:.4f} = {dv / se:+.2f} SE (limit -1) -> {verdict(ok_m)}")

    def ou3(f, col):
        gap = f[col] - f["bov_open_total"]
        p = f[gap.abs() >= 3]
        return total_outcome(p[col] > p["bov_open_total"], p["bov_open_total"], p["actual_total"])

    tb3, (_, _, pb) = rate(ou3(open_t, "base_total"))
    tc3, (_, _, pc) = rate(ou3(open_t, "cand_total"))
    ok_o = 100 * (pc - pb) >= -1.0
    print(f"O/U 3+ at the Bovada open: base {tb3} | cand {tc3}; Δ {100 * (pc - pb):+.2f} pp (limit -1.0) -> {verdict(ok_o)}")
    passed = ok1 and ok_s and ok_m and ok_o
    print(f"\nNEUTRAL-PACE STAGE A: {'PASS (accuracy)' if passed else 'FAIL'}")

    banner("Stage A reported, not judged")
    print("spread MAE by season: " + ", ".join(f"{s} {smae(x, 'base_spread'):.3f} -> {smae(x, 'cand_spread'):.3f}"
                                              for s, x in judged_s.groupby("season")))

    def res_slope(f, col):
        return slope(f[col] - f["bov_open"], f["result"] - f["bov_open"])

    def move_slope(f, col):
        return slope(f[col] - f["bov_open"], f["median_close"] - f["bov_open"])

    def clv(f, col):
        gap = f[col] - f["bov_open"]
        return float((np.sign(gap) * (f["bov_close"] - f["bov_open"]))[gap.abs() >= 3].mean())

    for name, fn in (("Rule C Δ spread result slope", res_slope), ("Rule C Δ spread line-move slope", move_slope),
                     ("Rule C Δ CLV points (3+)", clv)):
        diff = lambda f: fn(f, "cand_spread") - fn(f, "base_spread")
        dv, se = diff(open_s), week_boot(open_s, diff)
        print(f"{name}: {fn(open_s, 'base_spread'):+.4f} -> {fn(open_s, 'cand_spread'):+.4f}, Δ {dv:+.4f} ± {se:.4f} "
              f"= {dv / se:+.2f} SE")
    sds = {c: rows[c].std() for c in AF.PACE_FEATURES}
    print("coefficients (points per SD, 2025 training): "
          + ", ".join(f"{c} {coefs[c] * sds[c]:+.2f}" for c in AF.PACE_FEATURES))
    tp = tg.dropna(subset=["neutral_pace"]).sort_values("start_time").copy()
    tp["half"] = tp.groupby(["team_id", "season"]).cumcount() % 2
    halves = tp.pivot_table(index=["team_id", "season"], columns="half", values="neutral_pace", aggfunc="mean").dropna()
    print(f"split-half repeatability (odd vs even games within team-seasons): n {len(halves)}, "
          f"r {np.corrcoef(halves[0], halves[1])[0, 1]:.3f}")
    both = tg.dropna(subset=["neutral_pace", "plays"])
    print(f"correlation of neutral_pace with raw plays (team-games): {np.corrcoef(both['neutral_pace'], both['plays'])[0, 1]:+.3f}")
