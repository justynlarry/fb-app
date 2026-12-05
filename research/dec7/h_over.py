# H-OVER (docs/model-tests.md, pre-registered 2026-12-01, frozen in commit e23f062). Run ONCE, after 5A and C-CENS.
# Crossing game: our v5 line strictly on one side of the Bovada open and strictly on the other side of Bovada's close.
# Bet: our side against the Bovada close at -110.  Judged: pooled p - 0.524 >= 1.645 x max(simple SE, week-cluster
# SE) AND p > 50% in at least 4 of the 5 seasons.  Pre-run count: 2021 71, 2022 83, 2023 108, 2024 84, 2025 113 = 459.

banner("H-OVER: when the close crosses v5's number, our side at the close")
d = college_games(2021, 2025)
d = d.dropna(subset=["bov_open", "bov_close"])
print(f"regular-season games 2021-25 with v5 and a Bovada open and close: {len(d)} (registration: 3,955)")
s_open, s_close = np.sign(d["our_spread"] - d["bov_open"]), np.sign(d["our_spread"] - d["bov_close"])
cross = d[(s_open != 0) & (s_close != 0) & (s_open == -s_close)].copy()
print("crossing games per season:", cross.groupby("season").size().to_dict(), "total", len(cross),
      "(registration: {2021: 71, 2022: 83, 2023: 108, 2024: 84, 2025: 113} = 459)")

if not COUNT_ONLY:
    cross["win"] = spread_outcome(cross["our_spread"], cross["bov_close"], cross["result"])
    graded = cross.dropna(subset=["win"]).reset_index(drop=True)
    text, (w, n, p) = rate(graded["win"])
    se_simple = np.sqrt(p * (1 - p) / n)
    se_week = week_boot(graded, lambda f: f["win"].mean())
    se = max(se_simple, se_week)
    z = (p - BREAK_EVEN) / se
    print(f"\npooled, our side at the Bovada close: {text}")
    print(f"SE simple {se_simple:.4f}, week-cluster {se_week:.4f} -> used {'week-cluster' if se == se_week else 'simple'} "
          f"{se:.4f};  (p - 0.524) / SE = {z:+.2f} vs bar 1.645 -> {verdict(z >= 1.645)}")
    seasons = {}
    for season, g in graded.groupby("season"):
        t, (_, _, ps) = rate(g["win"])
        seasons[season] = ps
        print(f"  {season}: {t}")
    above = sum(ps > 0.5 for ps in seasons.values())
    print(f"seasons above 50%: {above} of 5 -> {verdict(above >= 4)}")
    print(f"\nH-OVER: {'SUPPORTED' if z >= 1.645 and above >= 4 else 'NOT SUPPORTED'}")

    banner("H-OVER reported, not judged")
    cross["win_mean"] = spread_outcome(cross["our_spread"], cross["mean_close"], cross["result"])
    print("R1 graded at the mean-of-providers close:", rate(cross["win_mean"])[0])
    gap_open = (cross["our_spread"] - cross["bov_open"]).abs()
    past = (cross["our_spread"] - cross["bov_close"]).abs()
    for label, m in (("gap at open < 3", gap_open < 3), ("gap at open 3+", gap_open >= 3),
                     ("close past our number < 1 pt", past < 1), ("close past our number 1+", past >= 1)):
        print(f"R2 {label}: {rate(cross.loc[m, 'win'])[0]}")
    move = (cross["bov_close"] - cross["bov_open"]).abs()
    print("R3 crossing games per season and mean |open -> close move|:",
          {s: (len(g), round(float(move[g.index].mean()), 2)) for s, g in cross.groupby("season")})
    toward = (s_open != 0) & (s_close == s_open) & ((d["bov_close"] - d["bov_open"]) * s_open > 0)
    mirror = d[toward].copy()
    mirror["win"] = spread_outcome(mirror["our_spread"], mirror["bov_close"], mirror["result"])
    print(f"R4 mirror (moved toward us, stopped short), our side at the Bovada close: {rate(mirror['win'])[0]}")
