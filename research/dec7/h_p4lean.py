# H-P4LEAN (docs/model-tests.md, rule written 2026-12-07 and approved by the user the same day). Run ONCE.
# v5 backtest, 2021-25 regular season (title games and Army-Navy count; bowls / CFP out).  Groups from each season's own
# conferences (cached CFBD /games): Power = SEC, Big Ten, Big 12, ACC every season, Pac-12 in 2021-23, Notre Dame.
# P4 = both teams Power; rest = every other game.  Lean = our side when 0 < |v5 - line| < 3; gap 0 and pushes left out.
# Judged at the Bovada close (Pass set measured against the close): d = p(P4) - p(rest), SE = larger of the simple
# two-sample SE and a season-week cluster bootstrap SE.  Supported if d >= 1.96 SE AND d at the Bovada open > 0.

POWER = {"SEC", "Big Ten", "Big 12", "ACC"}
PLAY_GAP = 3.0
BAR = 1.96


def is_power(conference, school, season):
    return (conference in POWER) or (conference == "Pac-12" and season <= 2023) or (school == "Notre Dame")


def pass_leans(frame, line_col):
    """The Pass-tier leans against `line_col`: 0 < |gap| < 3, graded on our side (NaN = push, dropped later)."""
    f = frame.dropna(subset=[line_col, "result"]).copy()
    gap = (f["our_spread"] - f[line_col]).abs()
    f = f[(gap > 0) & (gap < PLAY_GAP)].copy()
    f["win"] = spread_outcome(f["our_spread"], f[line_col], f["result"])
    return f.dropna(subset=["win"])


def diff(f):
    """p(P4) - p(rest) on a frame of graded leans."""
    a, b = f.loc[f["p4"], "win"], f.loc[~f["p4"], "win"]
    if len(a) == 0 or len(b) == 0:
        return np.nan
    return a.mean() - b.mean()


def simple_se(f):
    a, b = f.loc[f["p4"], "win"], f.loc[~f["p4"], "win"]
    pa, pb = a.mean(), b.mean()
    return float(np.sqrt(pa * (1 - pa) / len(a) + pb * (1 - pb) / len(b)))


banner("H-P4LEAN: v5 Pass leans, Power 4 vs Power 4 against every other game")
d = college_games(2021, 2025)
d = d.merge(season_conferences(2021, 2025), on="cfbd_id", how="left")
d["home_power"] = [is_power(c, s, y) for c, s, y in zip(d["home_conf"], d["home"], d["season"])]
d["away_power"] = [is_power(c, s, y) for c, s, y in zip(d["away_conf"], d["away"], d["season"])]
d["p4"] = d["home_power"] & d["away_power"]
d["rest_kind"] = np.where(d["p4"], "P4", np.where(d["home_power"] ^ d["away_power"], "P4 vs non-P4", "no P4"))
print(f"regular-season games with v5: {len(d)}; without season conferences: {int(d['home_conf'].isna().sum())}; "
      f"P4 {int(d['p4'].sum())}, rest {int((~d['p4']).sum())}")

close = pass_leans(d, "bov_close")
open_ = pass_leans(d, "bov_open")
print(f"Pass leans at the Bovada close (pushes out): P4 {int(close['p4'].sum())}, rest {int((~close['p4']).sum())}")
print(f"Pass leans at the Bovada open (pushes out):  P4 {int(open_['p4'].sum())}, rest {int((~open_['p4']).sum())}")
print("Pass leans at the close per season:", close.groupby("season").size().to_dict())

if not COUNT_ONLY:
    banner("H-P4LEAN judged")
    d_close, d_open = diff(close), diff(open_)
    se_simple, se_week = simple_se(close), week_boot(close, diff)
    se = max(se_simple, se_week)
    z = d_close / se
    print(f"at the Bovada close: P4   {rate(close.loc[close['p4'], 'win'])[0]}")
    print(f"                     rest {rate(close.loc[~close['p4'], 'win'])[0]}")
    print(f"d = P4 - rest = {100 * d_close:+.1f} pts; SE simple {100 * se_simple:.2f}, week-cluster {100 * se_week:.2f} "
          f"-> used {'week-cluster' if se_week >= se_simple else 'simple'} {100 * se:.2f}; d / SE = {z:+.2f} vs bar {BAR} "
          f"-> {verdict(z >= BAR)}")
    print(f"at the Bovada open:  P4   {rate(open_.loc[open_['p4'], 'win'])[0]}")
    print(f"                     rest {rate(open_.loc[~open_['p4'], 'win'])[0]}")
    print(f"d at the open = {100 * d_open:+.1f} pts (must be > 0) -> {verdict(d_open > 0)}")
    print(f"\nH-P4LEAN: {'SUPPORTED' if (z >= BAR and d_open > 0) else 'NOT SUPPORTED'}")

    banner("H-P4LEAN reported, not judged")
    for kind in ("P4 vs non-P4", "no P4"):
        print(f"rest split, {kind}: close {rate(close.loc[close['rest_kind'] == kind, 'win'])[0]} | "
              f"open {rate(open_.loc[open_['rest_kind'] == kind, 'win'])[0]}")
    mean_c = pass_leans(d, "mean_close")
    print(f"mean-of-providers close: P4 {rate(mean_c.loc[mean_c['p4'], 'win'])[0]} | "
          f"rest {rate(mean_c.loc[~mean_c['p4'], 'win'])[0]} | d {100 * diff(mean_c):+.1f} pts")
    for season, s in close.groupby("season"):
        print(f"  {season} at the Bovada close: P4 {rate(s.loc[s['p4'], 'win'])[0]} | rest {rate(s.loc[~s['p4'], 'win'])[0]}"
              f" | d {100 * diff(s):+.1f}")
    # flipped = the lean at the Bovada open was on the other side from the lean at the Bovada close
    side_open = np.sign(close["our_spread"] - close["bov_open"])
    side_close = np.sign(close["our_spread"] - close["bov_close"])
    close["flip"] = np.where(close["bov_open"].isna() | (side_open == 0), "no open lean",
                             np.where(side_open != side_close, "flipped", "same side"))
    for kind in ("flipped", "same side", "no open lean"):
        s = close[close["flip"] == kind]
        print(f"{kind} at the close: P4 {rate(s.loc[s['p4'], 'win'])[0]} | rest {rate(s.loc[~s['p4'], 'win'])[0]}")
    _, (_, n_all, p_all) = rate(close["win"])
    print(f"all Pass leans at the Bovada close: {rate(close['win'])[0]}, vs break-even {100 * BREAK_EVEN:.1f}%: "
          f"{100 * (p_all - BREAK_EVEN):+.1f} pts")
    _, (_, _, p_o) = rate(open_["win"])
    print(f"all Pass leans at the Bovada open:  {rate(open_['win'])[0]}, vs break-even: {100 * (p_o - BREAK_EVEN):+.1f} pts")
