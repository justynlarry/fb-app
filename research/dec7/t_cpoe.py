# T-CPOE (docs/model-tests.md, NFL plan of 2, pre-registered 2026-12-01).  Run ONCE, after T-SPOT.
# A QB's CPOE value = his attempt-weighted mean CPOE over earlier games (any team; ordering and season rules as
# nfl_qbs.QBs.value), shrunk toward the replacement level (mean CPOE of QBs outside the top 32 by dropbacks that season,
# the previous season's level, as replacement_levels) with K attempts, K = the attempts at which split-half reliability
# is 0.5 on 2016-20 QB seasons (odd vs even attempts), measured before the run and reported.
# cpoe_adj = the starter's CPOE value - his team's recent QBs' value (qb_adj's construction and settings); opp_cpoe_adj.
# Candidate: nfl-v3 + those 2 columns.  Judged with the NFL accuracy rule, actual starter (like T-QB).
# Re-reported (not judged) with the previous-game starter (IR exception, as T-OPEN) on the predicted games; the points
# model is trained on actual-starter rows of earlier seasons (as §12.6).
#
# Details fixed here before any run (the registration leaves them open):
#   - CPOE plays: every play with a non-missing `cpoe` and `passer_player_id` in nflverse play-by-play (attempts with
#     air yards; spikes / throwaways have no cpoe).  Regular season and playoffs.
#   - K: QB seasons 2016-20 with 100+ CPOE attempts; each QB season's attempts in play order split into odd and even;
#     r = correlation of the two halves' mean CPOE across QB seasons; h = median half size; K = h (1 - r) / r
#     (reliability n / (n + K) = 0.5 at n = K).
#   - IR exception: the previous game's starter counts as on IR if his status is RES in the team's latest weekly roster
#     week before this game (this season's earlier weeks; for week 1, the previous season's last roster week).  Then the
#     QB with the most dropbacks in that previous game other than him starts; if there is none, the previous starter
#     is kept.  Week 1 uses the previous season's last game's starter.

import io

from cfb import nfl_model, nfl_qbs, nflverse
from cfb.nfl_availability import fetch

SEASONS = range(2016, 2026)

banner("T-CPOE: QB accuracy in the starting-QB adjustment (NFL)")
schedule = nflverse.fetch_schedule()
with connect() as conn:
    team_ids = dict(conn.execute("SELECT abbreviation, id FROM teams WHERE league = 'nfl'").fetchall())
    game_maps = {s: nflverse.stored_game_ids(conn, s, schedule) for s in SEASONS}
parts, halves = [], []
for season in SEASONS:
    raw = nflverse.download(nflverse.PBP_URL.format(season=season)).content
    pbp = pd.read_parquet(io.BytesIO(raw), columns=["game_id", "play_id", "posteam", "passer_player_id", "cpoe"])
    pbp = pbp.dropna(subset=["cpoe", "passer_player_id", "posteam"]).sort_values(["game_id", "play_id"])
    pbp["gid"] = pbp["game_id"].map(game_maps[season])
    pbp = pbp.dropna(subset=["gid"])
    pbp["team_id"] = [nflverse.team_id(team_ids, t) for t in pbp["posteam"]]
    g = pbp.groupby(["gid", "team_id", "passer_player_id"])["cpoe"].agg(["sum", "count"]).reset_index()
    g.columns = ["game_id", "team_id", "qb_id", "cpoe", "attempts"]
    g["season"] = season
    parts.append(g)
    if season <= 2020:
        for qb, q in pbp.groupby("passer_player_id"):
            if len(q) >= 100:
                v = q["cpoe"].values
                halves.append((v[0::2].mean(), v[1::2].mean(), len(v) / 2))
    print(f"  {season}: {len(pbp)} CPOE attempts in {pbp['gid'].nunique()} games")
cp = pd.concat(parts, ignore_index=True)
weeks = query("SELECT id AS game_id, week FROM games WHERE league = 'nfl'")
cp = cp.merge(weeks, on="game_id")
cp["order"] = cp["season"] * 100 + cp["week"]

h = np.array(halves)
r = float(np.corrcoef(h[:, 0], h[:, 1])[0, 1])
half = float(np.median(h[:, 2]))
K = half * (1 - r) / r
print(f"split-half reliability, 2016-20 QB seasons with 100+ attempts: n {len(h)}, r {r:.3f}, median half {half:.0f} "
      f"attempts -> K = {K:.0f} attempts")

qbg = nfl_qbs.load_qb_games()
levels = {}
for season, games in qbg[qbg["season"].isin(SEASONS)].groupby("season"):
    backups = games.groupby("qb_id")["dropbacks"].sum().sort_values(ascending=False).iloc[nfl_qbs.REPLACEMENT_RANK:].index
    b = cp[(cp["season"] == season) & cp["qb_id"].isin(backups)]
    levels[season] = b["cpoe"].sum() / b["attempts"].sum()
levels = {s: levels.get(s - 1, levels[s]) for s in levels}
print("replacement CPOE level by season (previous season's):", {s: round(v, 2) for s, v in levels.items()})


class CpoeQBs(nfl_qbs.QBs):
    """nfl_qbs.QBs with value() = shrunk CPOE above replacement; team_recent() and adjustment() unchanged."""

    def __init__(self, starters=None):
        super().__init__()
        self.cp = {qb: g for qb, g in cp.groupby("qb_id")}
        if starters is not None:
            self.starters = starters

    def value(self, qb_id, order, season):
        g = self.cp.get(qb_id)
        if g is None:
            return 0.0
        before = g[g["order"] < order]
        n = before["attempts"].sum()
        if n == 0:
            return 0.0
        return float(n / (n + K) * (before["cpoe"].sum() / n - levels[season]))


def add_columns(rows, qbs, col):
    rows = rows.copy()
    rows[col] = [qbs.adjustment(g, t, s, w, wp, nfl_model.SETTINGS)
                 for g, t, s, w, wp in zip(rows["game_id"], rows["team_id"], rows["season"], rows["week"], rows["weeks_played"])]
    opp = rows[["game_id", "team_id", col]].rename(columns={"team_id": "opponent_id", col: "opp_" + col})
    return rows.merge(opp, on=["game_id", "opponent_id"], how="left")


rows = nfl_model.build_rows(nfl_model.SETTINGS, nfl_model.FIRST_SEASON, 2025)
rows = add_columns(rows, CpoeQBs(), "cpoe_adj")
rows[["cpoe_adj", "opp_cpoe_adj"]] = rows[["cpoe_adj", "opp_cpoe_adj"]].fillna(0.0)
print(f"rows {len(rows)}; cpoe_adj SD {rows['cpoe_adj'].std():.3f}; corr with qb_adj "
      f"{np.corrcoef(rows['cpoe_adj'], rows['qb_adj'])[0, 1]:.3f}")

# ------------------------------------------------------------------- previous-game starter (re-report only)
starts = query("""SELECT s.game_id, s.team_id, s.qb_id, g.season, g.week, g.start_time
                  FROM nfl_starters s JOIN games g ON g.id = s.game_id WHERE g.league = 'nfl' ORDER BY g.start_time""")
rosters = pd.concat([fetch(f"weekly_rosters/roster_weekly_{s}.csv").assign(season=s) for s in range(2020, 2026)])
rosters = rosters[rosters["status"] == "RES"]
rosters["team_id"] = [nflverse.team_id(team_ids, t) for t in rosters["team"]]
on_ir = set(zip(rosters["season"], rosters["week"], rosters["team_id"], rosters["gsis_id"]))
roster_weeks = {k: sorted(g["week"].unique()) for k, g in
                pd.concat([fetch(f"weekly_rosters/roster_weekly_{s}.csv")[["team", "week"]].assign(season=s)
                           for s in range(2020, 2026)]).assign(
                    team_id=lambda x: [nflverse.team_id(team_ids, t) for t in x["team"]]).groupby(["season", "team_id"])}
dropbacks = query("SELECT game_id, team_id, qb_id, dropbacks FROM nfl_qb_games")
bet_starters, changed, ir_used = dict(nfl_qbs.load_starters()), 0, 0
for team, ts in starts.groupby("team_id"):
    ts = ts.reset_index(drop=True)
    for i in range(1, len(ts)):
        cur = ts.loc[i]
        if cur["season"] < 2021:
            continue
        prev = ts.loc[i - 1]
        qb = prev["qb_id"]
        if cur["season"] == prev["season"]:
            wk = [w for w in roster_weeks.get((cur["season"], team), []) if w < cur["week"]]
            key = (cur["season"], wk[-1]) if wk else None
        else:
            wk = roster_weeks.get((prev["season"], team), [])
            key = (prev["season"], wk[-1]) if wk else None
        if key and (key[0], key[1], team, qb) in on_ir:
            others = dropbacks[(dropbacks["game_id"] == prev["game_id"]) & (dropbacks["team_id"] == team)
                               & (dropbacks["qb_id"] != qb)].sort_values("dropbacks", ascending=False)
            if len(others):
                qb = others.iloc[0]["qb_id"]
                ir_used += 1
        changed += qb != cur["qb_id"]
        bet_starters[(cur["game_id"], team)] = qb
print(f"previous-game starter rule 2021-25: {changed} team-games differ from the actual starter, IR exception used "
      f"{ir_used} times")

alt = rows[rows["season"] >= 2021].drop(columns=["qb_adj", "opp_qb_adj", "cpoe_adj", "opp_cpoe_adj"])
epa_q, cp_q = nfl_qbs.QBs(), CpoeQBs(bet_starters)
epa_q.starters = bet_starters
alt = add_columns(add_columns(alt, epa_q, "qb_adj"), cp_q, "cpoe_adj")
alt[["qb_adj", "opp_qb_adj", "cpoe_adj", "opp_cpoe_adj"]] = alt[["qb_adj", "opp_qb_adj", "cpoe_adj", "opp_cpoe_adj"]].fillna(0.0)

cand_features = nfl_model.FEATURES + ["cpoe_adj", "opp_cpoe_adj"]
seasons = range(2021, 2026)
base = nfl_model.walk_forward(rows, seasons, nfl_model.FEATURES)
cand = nfl_model.walk_forward(rows, seasons, cand_features)
fit = nfl_model.train(rows[rows["season"] < 2025], cand_features)
coefs = {c: round(float(v), 3) for c, v in zip(cand_features, fit.coef_) if "cpoe" in c}
nfl_judge(base, cand, coefs, "T-CPOE (actual starter, judged)")

bt_parts_b, bt_parts_c = [], []
for season in seasons:
    train_rows = rows[rows["season"] < season]
    for feats, bucket in ((nfl_model.FEATURES, bt_parts_b), (cand_features, bt_parts_c)):
        bucket.append(nfl_model.predict_games(nfl_model.train(train_rows, feats), alt[alt["season"] == season], feats))
if not COUNT_ONLY:
    banner("T-CPOE re-reported with the previous-game starter (reported only, not judged)")
nfl_judge(pd.concat(bt_parts_b), pd.concat(bt_parts_c), None, "T-CPOE (previous-game starter, reported only)")
