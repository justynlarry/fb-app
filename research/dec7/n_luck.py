# N-LUCK (docs/model-tests.md, NFL carry-over plan of 3, approved 2026-12-07; college Test L on the NFL).  Run ONCE.
# Deserved margin: for season S, home margin regressed on the game's home - away stat differences (epa_per_play,
# success_rate, explosiveness, plays; NFL team_game_stats) over NFL games of 2016 .. S-1.  Luck = margin - deserved.
# X = home team's luck in its previous game - away team's: previous game in the same season, within 15 days, and kicked
# off at least 4 h before bet time (else dropped: a Monday-night team's game hadn't finished when the line was set).
# Lines (T-OPEN's rule): bet time Monday 8:00 AM Eastern of game week.  2018, 2019, 2021, 2022: last TeamRankings
# consensus quote (reference/line_history.csv) at or before bet time, timestamped after 7:00 PM Eastern the previous
# Sunday (week 1: no check); close = last quote before kickoff.  2023-25: picksfootball 'mon' / 'gameday'.
# Regular season, 2020 out.  Home-margin terms: move = close margin - Monday margin = monday - close (home-signed
# spreads); result = home margin + monday.  Supported if slope(move on X) <= -c SE and slope(result on X) < 0,
# SE = season-week cluster bootstrap (2,000), c = t(G - 1) at one-sided 0.0125.
#
# The two reference files must be copied into the worker first (the containers mount only cfb/):
#   docker compose exec -T worker mkdir -p /tmp/nfl_ref
#   docker compose cp reference/line_history.csv worker:/tmp/nfl_ref/
#   docker compose cp reference/games-selected-columns.csv worker:/tmp/nfl_ref/

from zoneinfo import ZoneInfo

from sklearn.linear_model import LinearRegression

from cfb import nfl_model

ET = ZoneInfo("America/New_York")
SEASONS = [2018, 2019, 2021, 2022, 2023, 2024, 2025]
LH_SEASONS = {2018, 2019, 2021, 2022}
STATS = ["epa_per_play", "success_rate", "explosiveness", "plays"]
ALIASES = {"Oakland Raiders": "Las Vegas Raiders", "Washington Redskins": "Washington Commanders",
           "Washington Football Team": "Washington Commanders", "Washington": "Washington Commanders"}

banner("N-LUCK: does the NFL Monday line overreact to last week's luck?")
G = query("""SELECT g.id AS game_id, g.season, g.week, g.season_type, g.start_time, g.home_id, g.away_id,
                    g.home_points, g.away_points, h.school AS home, a.school AS away
             FROM games g JOIN teams h ON h.id = g.home_id JOIN teams a ON a.id = g.away_id
             WHERE g.league = 'nfl' AND g.season BETWEEN 2016 AND 2025""")
G["start_time"] = pd.to_datetime(G["start_time"], utc=True)

# --- bet time: Monday 08:00 Eastern on or before the week's first kickoff (regular season)
reg = G[G["season_type"] == "regular"].copy()
first = reg.groupby(["season", "week"])["start_time"].min().dt.tz_convert(ET)
monday = {k: (t - pd.Timedelta(days=t.weekday())).normalize() + pd.Timedelta(hours=8) for k, t in first.items()}
reg["bet_time"] = [monday[(s, w)].tz_convert("UTC") for s, w in zip(reg["season"], reg["week"])]

# --- luck per team-game: deserved margin fit on earlier seasons
S = query("SELECT s.game_id, s.team_id, " + ", ".join("s." + m for m in STATS) +
          " FROM team_game_stats s JOIN games g ON g.id = s.game_id WHERE g.league = 'nfl'")
done = G.dropna(subset=["home_points", "away_points"]).copy()
done["margin"] = done["home_points"] - done["away_points"]
h = S.add_prefix("h_").rename(columns={"h_game_id": "game_id", "h_team_id": "home_id"})
a = S.add_prefix("a_").rename(columns={"a_game_id": "game_id", "a_team_id": "away_id"})
GS = done.merge(h, on=["game_id", "home_id"]).merge(a, on=["game_id", "away_id"])
D = ["d_" + m for m in STATS]
for m in STATS:
    GS["d_" + m] = GS["h_" + m].astype(float) - GS["a_" + m].astype(float)
GS = GS.dropna(subset=D)
luck_parts = []
for season in SEASONS:
    fit = LinearRegression().fit(GS.loc[GS["season"] < season, D], GS.loc[GS["season"] < season, "margin"])
    cur = GS[GS["season"] == season].copy()
    cur["home_luck"] = cur["margin"] - fit.predict(cur[D])
    luck_parts.append(cur)
L = pd.concat(luck_parts)
team_luck = pd.concat([
    pd.DataFrame({"team_id": L["home_id"], "season": L["season"], "pt": L["start_time"], "luck": L["home_luck"]}),
    pd.DataFrame({"team_id": L["away_id"], "season": L["season"], "pt": L["start_time"], "luck": -L["home_luck"]}),
])
# every previous game (with or without stats) decides the 15-day / 4-hour checks; luck comes from it if rated
allg = pd.concat([G[["game_id", "season", "start_time", "home_id"]].rename(columns={"home_id": "team_id"}),
                  G[["game_id", "season", "start_time", "away_id"]].rename(columns={"away_id": "team_id"})])
allg = allg.merge(team_luck.rename(columns={"pt": "start_time"}), on=["team_id", "season", "start_time"], how="left")
allg = allg.rename(columns={"start_time": "pt"}).sort_values("pt")

drops = {}
J = reg[reg["season"].isin(SEASONS)].sort_values("start_time").copy()
for side in ("home", "away"):
    q = J[["game_id", "season", "start_time", side + "_id"]].rename(columns={side + "_id": "team_id"})
    m = pd.merge_asof(q, allg[["team_id", "season", "pt", "luck"]], left_on="start_time", right_on="pt",
                      by=["team_id", "season"], allow_exact_matches=False, direction="backward")
    J[side + "_prev"] = pd.to_datetime(m["pt"].values, utc=True)
    J[side + "_luck"] = m["luck"].values
J["status"] = "ok"
recent = lambda s: J[s + "_prev"].notna() & ((J["start_time"] - J[s + "_prev"]) <= pd.Timedelta(days=15))
J.loc[~(recent("home") & recent("away")), "status"] = "no previous game within 15 days (incl. week 1)"
late = lambda s: J[s + "_prev"] > J["bet_time"] - pd.Timedelta(hours=4)
J.loc[(J["status"] == "ok") & (late("home") | late("away")), "status"] = "previous game after bet time - 4 h (Monday night)"
J.loc[(J["status"] == "ok") & (J["home_luck"].isna() | J["away_luck"].isna()), "status"] = "previous game without stats"
J["x"] = J["home_luck"] - J["away_luck"]

# --- lines: TeamRankings 2018-22 (by line_history's own game id), picksfootball 2023-25
lh = pd.read_csv("/tmp/nfl_ref/line_history.csv", usecols=["game_id", "market", "quote_time_utc", "line"])
lh = lh[(lh["market"] == "spread") & lh["line"].notna()].copy()
lh["t"] = pd.to_datetime(lh["quote_time_utc"], utc=True)
lg = pd.read_csv("/tmp/nfl_ref/games-selected-columns.csv")
lg["t"] = pd.to_datetime(lg["start_time_utc"], utc=True)
lg["home"] = lg["home_team"].replace(ALIASES)
lg["away"] = lg["away_team"].replace(ALIASES)
cand = J[J["season"].isin(LH_SEASONS)][["game_id", "season", "start_time", "home", "away", "week", "bet_time"]]
mm = cand.merge(lg[["game_id", "home", "away", "t"]].rename(columns={"game_id": "lh_id"}), on=["home", "away"])
mm = mm[(mm["t"] - mm["start_time"]).abs() <= pd.Timedelta(hours=12)]
print(f"TeamRankings games matched to ours: {mm['game_id'].nunique()} of {len(cand)} regular-season games in "
      f"{sorted(LH_SEASONS)}")
quotes = lh.merge(mm[["lh_id", "game_id", "start_time", "week", "bet_time"]], left_on="game_id", right_on="lh_id",
                  suffixes=("_lh", ""))
mon_q = quotes[quotes["t"] <= quotes["bet_time"]].sort_values("t").groupby("game_id").last()
fresh = (mon_q["week"] == 1) | (mon_q["t"] > mon_q["bet_time"] - pd.Timedelta(hours=13))   # after 19:00 ET Sunday
close_q = quotes[quotes["t"] < quotes["start_time"]].sort_values("t").groupby("game_id").last()
tr = pd.DataFrame({"monday": mon_q["line"].where(fresh), "close": close_q["line"]})
pf = query("""SELECT m.game_id, max(m.home_spread) FILTER (WHERE m.snapshot = 'mon')::float AS monday,
                     max(m.home_spread) FILTER (WHERE m.snapshot = 'gameday')::float AS close
              FROM nfl_line_moves m WHERE m.source = 'picksfootball' GROUP BY m.game_id""").set_index("game_id")
pf = pf[pf.index.isin(J.loc[J["season"] >= 2023, "game_id"])]
lines = pd.concat([tr, pf])
J = J.merge(lines, left_on="game_id", right_index=True, how="left")
nflv = query("SELECT game_id, spread::float AS nflverse_close FROM lines WHERE provider = 'nflverse'")
J = J.merge(nflv, on="game_id", how="left")
J.loc[(J["status"] == "ok") & (J["monday"].isna() | J["close"].isna()), "status"] = "no Monday line or close"
J["home_margin"] = J["home_points"] - J["away_points"]
J.loc[(J["status"] == "ok") & J["home_margin"].isna(), "status"] = "not played"
print("games by status:", J["status"].value_counts().to_dict())
d = J[J["status"] == "ok"].copy().reset_index(drop=True)
d["move"] = d["monday"] - d["close"]
d["res"] = d["home_margin"] + d["monday"]
print("judged games per season:", d.groupby("season").size().to_dict(), "total", len(d))

if not COUNT_ONLY:
    G_clusters = len(week_clusters(d))
    c = t_crit(0.0125, G_clusters)
    banner("N-LUCK judged")
    s_move = lambda f: slope(f["x"], f["move"])
    s_res = lambda f: slope(f["x"], f["res"])
    mv, mv_se = s_move(d), week_boot(d, s_move)
    rs, rs_se = s_res(d), week_boot(d, s_res)
    print(f"week clusters G = {G_clusters}; t(G - 1) one-sided 0.0125 = {c:.3f}")
    print(f"slope of line move on X: {mv:+.4f} ± {mv_se:.4f} = {mv / mv_se:+.2f} SE (need <= -{c:.3f}) -> "
          f"{verdict(mv / mv_se <= -c)}")
    print(f"slope of result on X:    {rs:+.4f} ± {rs_se:.4f} = {rs / rs_se:+.2f} SE (need < 0) -> {verdict(rs < 0)}")
    print(f"\nN-LUCK: {'SUPPORTED' if (mv / mv_se <= -c and rs < 0) else 'NOT SUPPORTED'}")

    banner("N-LUCK reported, not judged")
    for season, s in d.groupby("season"):
        print(f"  {season} (n {len(s)}): move slope {s_move(s):+.4f}, result slope {s_res(s):+.4f}")
    rows = nfl_model.build_rows(nfl_model.SETTINGS, nfl_model.FIRST_SEASON, 2025)
    base = nfl_model.walk_forward(rows, SEASONS, nfl_model.FEATURES)
    g = d.merge(base[["spread"]], left_on="game_id", right_index=True)
    g["gap"] = g["spread"] - g["monday"]
    for name, y in (("move", "move"), ("result", "res")):
        b = ols(g[["x", "gap"]], g[y])
        print(f"{name} on X and nfl-v3's gap at Monday (n {len(g)}): X {b[1]:+.4f}, gap {b[2]:+.4f}")
    v = d.dropna(subset=["nflverse_close"])
    print(f"with the nflverse close (n {len(v)}): move slope {slope(v['x'], v['monday'] - v['nflverse_close']):+.4f}")
    print(f"luck SD per team-game (judged seasons): {team_luck['luck'].std():.2f} pts")
    d["third"] = pd.qcut(d["x"], 3, labels=["low", "mid", "high"])
    print("mean line move by thirds of X:", d.groupby("third", observed=True)["move"].mean().round(3).to_dict(),
          "| X cut points", [round(float(q), 1) for q in d["x"].quantile([1 / 3, 2 / 3])])
