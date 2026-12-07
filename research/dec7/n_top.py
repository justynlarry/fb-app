# N-TOP (docs/model-tests.md, NFL carry-over plan of 3, approved 2026-12-07).  Run ONCE.
# T-TOP's feature on the NFL, unchanged: top_share = the team's mean possession share (possession_s / (possession_s +
# defense_s), view team_game_drives, time_ok games) over its earlier games this season (regular and postseason, kicked
# off before this game), shrunk toward last season's mean share with k = 3 games of prior; no last season -> 0.5.
# opp_top_share = the opponent's.  Candidate: nfl-v3 + both, same LinearRegression, 2016+ walk-forward.
# Judged with the NFL accuracy rule (common.nfl_judge), 2021-25 against the nflverse close.

from cfb import nfl_model

K_TOP = 3
TOP_SQL = """
SELECT d.game_id, d.team_id, g.season, g.start_time, d.possession_s::float / (d.possession_s + d.defense_s) AS share
FROM team_game_drives d
JOIN games g ON g.id = d.game_id
WHERE g.league = 'nfl' AND d.time_ok AND d.possession_s + d.defense_s > 0
"""
TOP_FEATURES = ["top_share", "opp_top_share"]

banner("N-TOP: possession share as an nfl-v3 input")
rows = nfl_model.build_rows(nfl_model.SETTINGS, nfl_model.FIRST_SEASON, 2025)
shares = query(TOP_SQL)
last_mean = shares.groupby(["team_id", "season"])["share"].mean()
by_team = {k: g.sort_values("start_time") for k, g in shares.groupby(["team_id", "season"])}
starts = query("SELECT id AS game_id, start_time FROM games WHERE league = 'nfl'").set_index("game_id")["start_time"]


def top_share(team, season, game):
    prior = last_mean.get((team, season - 1), 0.5)
    g = by_team.get((team, season))
    earlier = g[g["start_time"] < starts[game]] if g is not None else []
    n = len(earlier)
    return (n * (earlier["share"].mean() if n else 0.0) + K_TOP * prior) / (n + K_TOP)


rows["top_share"] = [top_share(t, s, g) for t, s, g in zip(rows["team_id"], rows["season"], rows["game_id"])]
opp = rows[["game_id", "team_id", "top_share"]].rename(columns={"team_id": "opponent_id", "top_share": "opp_top_share"})
rows = rows.merge(opp, on=["game_id", "opponent_id"], how="left")
print(f"rows {len(rows)}; top_share SD {rows['top_share'].std():.4f}; missing opp_top_share "
      f"{int(rows['opp_top_share'].isna().sum())}")
tok = query("SELECT g.season, avg(d.time_ok::int)::float AS ok FROM team_game_drives d JOIN games g ON g.id = d.game_id "
            "WHERE g.league = 'nfl' AND g.season BETWEEN 2016 AND 2025 GROUP BY 1 ORDER BY 1")
print("share of team-games with time_ok by season:", dict(zip(tok["season"], tok["ok"].round(3))))

cand_features = nfl_model.FEATURES + TOP_FEATURES
seasons = range(2021, 2026)
base = nfl_model.walk_forward(rows, seasons, nfl_model.FEATURES)
cand = nfl_model.walk_forward(rows, seasons, cand_features)
fit = nfl_model.train(rows[rows["season"] < 2025], cand_features)
coefs = {c + " (per SD)": round(float(v) * float(rows[c].std()), 2)
         for c, v in zip(cand_features, fit.coef_) if c in TOP_FEATURES}
nfl_judge(base, cand, coefs, "N-TOP")
