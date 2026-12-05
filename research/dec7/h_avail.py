# H-AVAIL (docs/model-tests.md, pre-registered 2026-12-01, frozen in commit e23f062). Run ONCE, after H-LATE-OVER.
# Difference-in-differences.  Treated = conference games of SEC 2024-25, ACC 2025, Big 12 2025 (availability reports).
# Games: 2021-25 regular season, FBS vs FBS, Bovada open and close.  Pre-run count: treated 269 (2024 65, 2025 204),
# comparison 3,449.  Two judged tests, one-sided 1.96 each, as t(G - 1) for week clusters (§11.5: alpha 0.025).
#   T1: |Bovada close - Bovada open| on treated + report-conference-game + season fixed effects; treated > 0.
#   T2: (result - Bovada close) on (v5 - Bovada close), slope allowed to differ by season, by report-conference game and
#       for treated games (each group also gets its own intercept); the treated slope term < 0.
# SE: week-cluster bootstrap, 2,000 resamples of season-weeks.

REPORTS = {"SEC": {2024, 2025}, "ACC": {2025}, "Big 12": {2025}}

banner("H-AVAIL: conference availability reports")
d = college_games(2021, 2025, need_prediction=False)       # T1 uses lines only (3 week-1 games have no v5 row)
d = d.merge(season_conferences(2021, 2025), on="cfbd_id", how="left")
d = d[(d["hc"] == "fbs") & (d["ac"] == "fbs")].dropna(subset=["bov_open", "bov_close"]).reset_index(drop=True)
d["conf_game"] = d["conference_game"].fillna(False).astype(bool) & (d["home_conf"] == d["away_conf"])
d["rcg"] = d["conf_game"] & d["home_conf"].isin(REPORTS.keys())              # report-conference game, any season
d["treated"] = [cg and s in REPORTS.get(c, set()) for cg, c, s in zip(d["conf_game"], d["home_conf"], d["season"])]
print(f"FBS vs FBS regular-season games with a Bovada open and close: {len(d)}; treated {int(d['treated'].sum())} "
      f"{d[d['treated']].groupby('season').size().to_dict()}, comparison {int((~d['treated']).sum())} "
      "(registration: treated 269 = 2024 65 + 2025 204, comparison 3,449)")
G = len(week_clusters(d))
crit = t_crit(0.025, G)
print(f"week clusters G = {G}; t(G - 1) one-sided 0.025 = {crit:.3f}")
seasons = sorted(d["season"].unique())


def t1_coef(f):
    X = np.column_stack([f["treated"], f["rcg"]] + [(f["season"] == s) for s in seasons[1:]]).astype(float)
    return ols(X, (f["bov_close"] - f["bov_open"]).abs())[1]


def t2_coef(f):
    x = (f["our_spread"] - f["bov_close"]).values
    cols = [x, f["rcg"] * x, f["treated"] * x, f["rcg"], f["treated"]]
    for s in seasons[1:]:
        cols += [(f["season"] == s).astype(float), (f["season"] == s) * x]
    return ols(np.column_stack(cols).astype(float), f["result"] - f["bov_close"])[3]      # treated x slope


if not COUNT_ONLY:
    b1, se1 = t1_coef(d), week_boot(d, t1_coef)
    print(f"\nT1 market: treated coefficient {b1:+.3f} pts, SE {se1:.3f}, z {b1 / se1:+.2f} vs {crit:.2f} -> "
          f"{'SUPPORTED' if b1 > 0 and b1 / se1 >= crit else 'NOT SUPPORTED'}")
    g2 = d.dropna(subset=["result", "our_spread"]).reset_index(drop=True)
    print(f"T2 games (with a v5 number and a result): {len(g2)}")
    b2, se2 = t2_coef(g2), week_boot(g2, t2_coef)
    print(f"T2 our number at the close: treated slope term {b2:+.3f}, SE {se2:.3f}, z {b2 / se2:+.2f} vs -{crit:.2f} -> "
          f"{'SUPPORTED' if b2 < 0 and -b2 / se2 >= crit else 'NOT SUPPORTED'}")

    banner("H-AVAIL reported, not judged")
    move = (d["bov_close"] - d["bov_open"]).abs()
    for conf in REPORTS:
        m = d["conf_game"] & (d["home_conf"] == conf)
        tr, pre = m & d["treated"], m & ~d["treated"]
        print(f"T1 {conf} conference games: mean |move| with reports {move[tr].mean():.2f} (n {int(tr.sum())}), "
              f"before {move[pre].mean():.2f} (n {int(pre.sum())})")
    for conf in REPORTS:
        f = g2[g2["conf_game"] & (g2["home_conf"] == conf)]
        x, y = f["our_spread"] - f["bov_close"], f["result"] - f["bov_close"]
        print(f"T2 {conf}: slope at the close with reports {slope(x[f['treated']], y[f['treated']]):+.3f}, "
              f"before {slope(x[~f['treated']], y[~f['treated']]):+.3f}")
    d = d.dropna(subset=["our_spread"]).reset_index(drop=True)     # the rest need our number
    d["clv"] = np.sign(d["our_spread"] - d["bov_open"]) * (d["bov_close"] - d["bov_open"])
    print(f"CLV pts toward our number: treated {d.loc[d['treated'], 'clv'].mean():+.3f}, "
          f"comparison {d.loc[~d['treated'], 'clv'].mean():+.3f}")
    for label, line in (("close", "bov_close"), ("Bovada open", "bov_open")):
        g = d[(d["our_spread"] - d[line]).abs() >= 3].copy()
        g["win"] = spread_outcome(g["our_spread"], g[line], g["result"])
        print(f"ATS 3+ at the {label}: treated {rate(g.loc[g['treated'], 'win'])[0]} | "
              f"comparison {rate(g.loc[~g['treated'], 'win'])[0]}")
    print("treated games with a 3+ gap: at the open", int((d["treated"] & ((d["our_spread"] - d["bov_open"]).abs() >= 3)).sum()),
          "| at the close", int((d["treated"] & ((d["our_spread"] - d["bov_close"]).abs() >= 3)).sum()))
    # 2026, information only (the source of the idea): live v5 predictions, CFBD lines
    n26 = college_games(2026, 2026, backtest=False).merge(season_conferences(2026, 2026), on="cfbd_id", how="left")
    n26 = n26[(n26["hc"] == "fbs") & (n26["ac"] == "fbs")].dropna(subset=["bov_open", "bov_close", "result"])
    n26["conf_game"] = n26["conference_game"].fillna(False).astype(bool) & (n26["home_conf"] == n26["away_conf"])
    rep26 = n26["conf_game"] & n26["home_conf"].isin(["SEC", "ACC", "Big 12", "Big Ten"])
    mv26 = (n26["bov_close"] - n26["bov_open"]).abs()
    for label, m in (("Big Ten conference games", n26["conf_game"] & (n26["home_conf"] == "Big Ten")),
                     ("all report conference games", rep26), ("everything else", ~rep26)):
        f = n26[m]
        print(f"2026 info, {label}: n {len(f)}, mean |move| {mv26[m].mean():.2f}, slope at the close "
              f"{slope(f['our_spread'] - f['bov_close'], f['result'] - f['bov_close']):+.3f}")
