# H-G5 (docs/model-tests.md, pre-registered 2026-12-01, frozen in commit e23f062). Run ONCE, after 5A and C-CENS.
# Groups from each season's own conferences (cached CFBD /games): power = SEC, Big Ten, Big 12, ACC every season,
# Pac-12 in 2021-23, Notre Dame.  A = both power, C = neither power and both FBS, B = one power (reported).
# M1 spreads / M2 totals: v5 picks with a 3+ gap at the Bovada open, graded there (pushes out).  d = win rate C - A,
# SE = sqrt(pA qA / nA + pC qC / nC).  Supported if d >= 1.96 SE (each; direction fixed: C better than A).

POWER = {"SEC", "Big Ten", "Big 12", "ACC"}
MIDWEEK = {"Mid-American", "Sun Belt", "Conference USA"}      # Test 1's weeknight conferences (R4)

banner("H-G5: v5 at the Bovada open, non-power vs non-power (C) minus power vs power (A)")
d = college_games(2021, 2025)
conf = season_conferences(2021, 2025)
d = d.merge(conf, on="cfbd_id", how="left")
print(f"regular-season games with v5: {len(d)}; without season conferences: {int(d['home_conf'].isna().sum())}")


def is_power(conference, school, season):
    return (conference in POWER) or (conference == "Pac-12" and season <= 2023) or (school == "Notre Dame")


d["home_power"] = [is_power(c, s, y) for c, s, y in zip(d["home_conf"], d["home"], d["season"])]
d["away_power"] = [is_power(c, s, y) for c, s, y in zip(d["away_conf"], d["away"], d["season"])]
both_fbs = (d["hc"] == "fbs") & (d["ac"] == "fbs")
d["group"] = np.where(d["home_power"] & d["away_power"], "A",
                      np.where(~d["home_power"] & ~d["away_power"] & both_fbs, "C",
                               np.where(d["home_power"] ^ d["away_power"], "B", "other")))
dow = pd.to_datetime(d["start_time"], utc=True).dt.tz_convert("America/New_York").dt.dayofweek
d["test1"] = dow.isin([0, 1, 2, 3]) & (d["home_conf"].isin(MIDWEEK) | d["away_conf"].isin(MIDWEEK))

sp = d.dropna(subset=["bov_open"])
sp = sp[(sp["our_spread"] - sp["bov_open"]).abs() >= 3].copy()
to = d.dropna(subset=["bov_open_total"])
to = to[(to["our_total"] - to["bov_open_total"]).abs() >= 3].copy()
print("games per group:", d["group"].value_counts().to_dict())
print("M1 spread picks (3+ at the Bovada open) per group:", sp["group"].value_counts().to_dict())
print("M2 total picks (3+ at the Bovada open total) per group:", to["group"].value_counts().to_dict())
print("C games tagged as Test 1 weeknight games:", int((d["test1"] & (d["group"] == "C")).sum()))

if not COUNT_ONLY:
    sp["win"] = spread_outcome(sp["our_spread"], sp["bov_open"], sp["result"])
    to["win"] = total_outcome(to["our_total"] > to["bov_open_total"], to["bov_open_total"], to["actual_total"])

    def compare(picks, label):
        _, (_, nA, pA) = rate(picks.loc[picks["group"] == "A", "win"])
        _, (_, nC, pC) = rate(picks.loc[picks["group"] == "C", "win"])
        se = np.sqrt(pA * (1 - pA) / nA + pC * (1 - pC) / nC)
        dd = pC - pA
        print(f"{label}: A {rate(picks.loc[picks['group'] == 'A', 'win'])[0]}")
        print(f"{' ' * len(label)}  C {rate(picks.loc[picks['group'] == 'C', 'win'])[0]}")
        print(f"{' ' * len(label)}  d = C - A = {100 * dd:+.1f} pts, SE {100 * se:.1f}, d / SE = {dd / se:+.2f} "
              f"vs bar 1.96 -> {'SUPPORTED' if dd / se >= 1.96 else 'NOT SUPPORTED'}")

    print()
    compare(sp, "M1 spreads")
    compare(to, "M2 totals")

    banner("H-G5 reported, not judged")
    print("R1 group B: M1", rate(sp.loc[sp["group"] == "B", "win"])[0], "| M2", rate(to.loc[to["group"] == "B", "win"])[0])
    sp["win_close"] = spread_outcome(sp["our_spread"], sp["mean_close"], sp["result"])
    to["win_close"] = total_outcome(to["our_total"] > to["mean_close_total"], to["mean_close_total"], to["actual_total"])
    sp["clv"] = np.sign(sp["our_spread"] - sp["bov_open"]) * (sp["bov_close"] - sp["bov_open"])
    to["clv"] = np.sign(to["our_total"] - to["bov_open_total"]) * (to["bov_close_total"] - to["bov_open_total"])
    for grp in ("A", "B", "C"):
        s, t = sp[sp["group"] == grp], to[to["group"] == grp]
        print(f"R2 {grp}: at the mean close M1 {rate(s['win_close'])[0]}, M2 {rate(t['win_close'])[0]}; "
              f"CLV pts (Bovada open -> close, toward us) M1 {s['clv'].mean():+.2f}, M2 {t['clv'].mean():+.2f}")
    for grp in ("A", "B", "C"):
        g = d[d["group"] == grp].dropna(subset=["result", "mean_close", "mean_close_total"])
        ours_s, close_s = (g["our_spread"] - g["result"]).abs().mean(), (g["mean_close"] - g["result"]).abs().mean()
        ours_t = (g["our_total"] - g["actual_total"]).abs().mean()
        close_t = (g["mean_close_total"] - g["actual_total"]).abs().mean()
        print(f"R3 {grp} (n {len(g)}): spread MAE ours {ours_s:.2f}, close {close_s:.2f}, ours - close {ours_s - close_s:+.2f}; "
              f"total MAE ours {ours_t:.2f}, close {close_t:.2f}, ours - close {ours_t - close_t:+.2f}")
    print("R4 C without Test 1's weeknight games: M1", rate(sp.loc[(sp["group"] == "C") & ~sp["test1"], "win"])[0],
          "| M2", rate(to.loc[(to["group"] == "C") & ~to["test1"], "win"])[0])
    for season in range(2021, 2026):
        s = sp[sp["season"] == season]
        print(f"R5 {season} M1: A {rate(s.loc[s['group'] == 'A', 'win'])[0]} | C {rate(s.loc[s['group'] == 'C', 'win'])[0]}")
