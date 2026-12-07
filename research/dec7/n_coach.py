# N-COACH (docs/model-tests.md, NFL carry-over plan of 3, approved 2026-12-07).  Run ONCE.
# nflverse games.csv home_coach / away_coach.  A change = a regular-season game whose listed coach differs from the team's
# coach in its previous game that season (name variants of one coach merged first: lower case, letters only).
# coach_change = 1 for this team from that game through the rest of the regular season (playoffs 0, as v5);
# opp_coach_change the same for the opponent.  Candidate: nfl-v3 + both, size learned walk-forward.
# Judged with the NFL accuracy rule (common.nfl_judge), 2021-25 against the nflverse close.

import re

from cfb import nfl_model, nflverse

COACH_FEATURES = ["coach_change", "opp_coach_change"]
# Hand corrections (registration amended 2026-12-07, before the run): nflverse lists one coach per team in 2024 and 2025
# and misses Carolina 2019.  (season, team, first week, coach listed from that week on, regular season).
MANUAL = [
    (2019, "CAR", 14, "Perry Fewell"),
    (2024, "NO", 10, "Darren Rizzi"),
    (2024, "CHI", 14, "Thomas Brown"),
    (2025, "TEN", 7, "Mike McCoy"),         # 2025 from the user's list + web check, 2026-12-07
    (2025, "NYG", 11, "Mike Kafka"),
]


def norm(name):
    return re.sub(r"[^a-z]", "", (name or "").lower())


banner("N-COACH: mid-season head-coach change as an nfl-v3 input")
rows = nfl_model.build_rows(nfl_model.SETTINGS, nfl_model.FIRST_SEASON, 2025)
schedule = nflverse.fetch_schedule()
with connect() as conn:
    ids = {}
    for season in range(nfl_model.FIRST_SEASON, 2026):
        ids.update(nflverse.stored_game_ids(conn, season, schedule))
sides = query("SELECT id AS game_id, home_id, away_id FROM games WHERE league = 'nfl'").set_index("game_id")
reg = [r for r in schedule if r["game_type"] == "REG" and r["game_id"] in ids
       and nfl_model.FIRST_SEASON <= int(r["season"]) <= 2025]
reg.sort(key=lambda r: (int(r["season"]), int(r["week"])))
for season, team, week, coach in MANUAL:
    for r in reg:
        if int(r["season"]) == season and int(r["week"]) >= week:
            for side in ("home", "away"):
                if r[side + "_team"] == team:
                    r[side + "_coach"] = coach
print("hand corrections applied:", [f"{s} {t} from week {w}: {c}" for s, t, w, c in MANUAL])

seen, variants, flags, changes = {}, {}, [], []     # seen: (season, abbr) -> (normalized coach, raw); flags: rows
for r in reg:
    gid = ids[r["game_id"]]
    for side in ("home", "away"):
        abbr, coach = r[side + "_team"], (r[side + "_coach"] or "").strip()
        key = (int(r["season"]), abbr)
        variants.setdefault((key, norm(coach)), set()).add(coach)
        before = seen.get(key)
        changed = before is not None and before[0] != norm(coach)
        if changed:
            changes.append({"season": key[0], "team": abbr, "week": int(r["week"]), "out": before[1], "in": coach})
        seen[key] = (norm(coach), coach)
        if changed or any(c["season"] == key[0] and c["team"] == abbr for c in changes):
            team_id = int(sides.loc[gid, side + "_id"])
            flags.append({"game_id": gid, "team_id": team_id, "coach_change": 1.0})
merged = {k: v for k, v in variants.items() if len(v) > 1}
print(f"regular-season games read: {len(reg)}; name variants merged: "
      + ("; ".join(f"{k[0][0]} {k[0][1]}: {sorted(v)}" for k, v in merged.items()) or "none"))
ch = pd.DataFrame(changes)
print(f"changes found 2016-25: {len(ch)}; per season:", ch.groupby("season").size().to_dict() if len(ch) else {})
for c in changes:
    print(f"  {c['season']} {c['team']}: from week {c['week']}, {c['out']} -> {c['in']}")

fl = pd.DataFrame(flags).drop_duplicates(["game_id", "team_id"])
rows = rows.merge(fl, on=["game_id", "team_id"], how="left")
rows = rows.merge(fl.rename(columns={"team_id": "opponent_id", "coach_change": "opp_coach_change"}),
                  on=["game_id", "opponent_id"], how="left")
rows[COACH_FEATURES] = rows[COACH_FEATURES].fillna(0.0)
print(f"rows {len(rows)}; flagged team-games by season:",
      rows[rows["coach_change"] == 1].groupby("season").size().to_dict())

cand_features = nfl_model.FEATURES + COACH_FEATURES
seasons = range(2021, 2026)
base = nfl_model.walk_forward(rows, seasons, nfl_model.FEATURES)
cand = nfl_model.walk_forward(rows, seasons, cand_features)
fit = nfl_model.train(rows[rows["season"] < 2025], cand_features)
coefs = {c: round(float(v), 2) for c, v in zip(cand_features, fit.coef_) if c in COACH_FEATURES}
d = nfl_judge(base, cand, coefs, "N-COACH")

if d is not None:
    flagged = rows[rows["coach_change"] == 1][["game_id", "is_home"]]
    a = d.merge(flagged, on="game_id")
    # the changed team's margin minus our predicted margin (home-signed spreads: result = away - home)
    sign = np.where(a["is_home"], -1.0, 1.0)
    print(f"affected team-games 2021-25 (n {len(a)}): spread MAE baseline {(a['b'] - a['result']).abs().mean():.3f}, "
          f"candidate {(a['c'] - a['result']).abs().mean():.3f}")
    print(f"bias in affected games (changed team's actual margin - our margin): baseline "
          f"{(sign * (a['result'] - a['b'])).mean():+.2f}, candidate {(sign * (a['result'] - a['c'])).mean():+.2f}")
    games = d[d["game_id"].isin(flagged["game_id"])]
    for col, name in (("b", "baseline"), ("c", "candidate")):
        p = games[(games[col] - games["close"]).abs() >= 3]
        print(f"ATS 3+ at the close in affected games, {name}: "
              f"{rate(spread_outcome(p[col], p['close'], p['result']))[0]}")
