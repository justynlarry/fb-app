# H-LATE-OVER (docs/model-tests.md, pre-registered 2026-12-01, scope (b) all regular-season weeks). Run ONCE, after
# H-OVER.  Bet: the over at Bovada's opening total when v5's total is 3+ above it (-110, pushes out).  Judged: pooled
# p - 0.524 >= 1.645 x max(simple, week-cluster SE) AND p > 50% in at least 4 of 5 seasons.
# Pre-run count: 2021 137, 2022 132, 2023 105, 2024 170, 2025 154 = 698 (weeks 10+: 220).

banner("H-LATE-OVER: the over at the Bovada open when v5's total is 3+ above it")
d = college_games(2021, 2025).dropna(subset=["bov_open_total"])
gap = d["our_total"] - d["bov_open_total"]
overs = d[gap >= 3].copy()
print("qualifying overs per season:", overs.groupby("season").size().to_dict(), "total", len(overs),
      "weeks 10+:", int((overs["week"] >= 10).sum()),
      "(registration: {2021: 137, 2022: 132, 2023: 105, 2024: 170, 2025: 154} = 698, weeks 10+ 220)")

if not COUNT_ONLY:
    overs["win"] = total_outcome(True, overs["bov_open_total"], overs["actual_total"])
    graded = overs.dropna(subset=["win"]).reset_index(drop=True)
    text, (w, n, p) = rate(graded["win"])
    se_simple = np.sqrt(p * (1 - p) / n)
    se_week = week_boot(graded, lambda f: f["win"].mean())
    se = max(se_simple, se_week)
    z = (p - BREAK_EVEN) / se
    print(f"\npooled overs at the Bovada open total: {text}")
    print(f"SE simple {se_simple:.4f}, week-cluster {se_week:.4f} -> used {'week-cluster' if se == se_week else 'simple'} "
          f"{se:.4f};  (p - 0.524) / SE = {z:+.2f} vs bar 1.645 -> {verdict(z >= 1.645)}")
    above = 0
    for season, g in graded.groupby("season"):
        t, (_, _, ps) = rate(g["win"])
        above += ps > 0.5
        print(f"  R5 {season}: {t}")
    print(f"seasons above 50%: {above} of 5 -> {verdict(above >= 4)}")
    print(f"\nH-LATE-OVER: {'SUPPORTED' if z >= 1.645 and above >= 4 else 'NOT SUPPORTED'}")

    banner("H-LATE-OVER reported, not judged")
    print("R1 weeks 10+:", rate(overs.loc[overs["week"] >= 10, "win"])[0])
    print("R1 weeks 1-9:", rate(overs.loc[overs["week"] < 10, "win"])[0])
    unders = d[gap <= -3].copy()
    unders["win"] = total_outcome(False, unders["bov_open_total"], unders["actual_total"])
    print("R2 unders at 3+ below the open:", rate(unders["win"])[0])
    overs["win_close"] = total_outcome(True, overs["bov_close_total"], overs["actual_total"])
    print("R3 the same overs at the Bovada close:", rate(overs["win_close"])[0])
    move = overs["bov_close_total"] - overs["bov_open_total"]
    for label, m in (("market pulled down 2+", move <= -2), ("flat (-2 < move < +2)", (move > -2) & (move < 2)),
                     ("up 2+", move >= 2)):
        print(f"R4 open -> close total {label}: {rate(overs.loc[m, 'win'])[0]}")
