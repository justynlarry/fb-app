# T-SPOT (docs/model-tests.md, NFL plan of 2, pre-registered 2026-12-01; body clock = Pacific and Mountain teams).
# Run ONCE, after T-TOP.  Baseline nfl-v3 exactly as live (nfl_model.FEATURES, SETTINGS, 2016+ training, walk-forward),
# rebuilt on today's DB for baseline and candidate alike.  Candidate: + 6 columns, same LinearRegression:
#   short_week = rest <= 5 days; off_bye = rest >= 12 days (nflverse home_rest / away_rest, nfl_schedule_info);
#   body_clock = the team's home zone is Pacific or Mountain, the game's zone (the home team's; non-neutral games only)
#   is Eastern, and kickoff is before 14:00 Eastern;  each also for the opponent (opp_).
# Judged with the NFL accuracy rule (common.nfl_judge), 2021-25 against the nflverse close.

from zoneinfo import ZoneInfo

from cfb import nfl_model, nflverse

PACIFIC = {"LAR", "LAC", "LV", "SF", "SEA"}             # LV = the Raiders, Oakland included (same team id)
MOUNTAIN = {"DEN", "ARI"}                               # Arizona counted as Mountain all year
CENTRAL = {"CHI", "DAL", "GB", "HOU", "KC", "MIN", "NO", "TEN"}
SPOT = ["short_week", "off_bye", "body_clock"]
SPOT_FEATURES = SPOT + ["opp_" + c for c in SPOT]


def zone(abbr):
    return "P" if abbr in PACIFIC else "M" if abbr in MOUNTAIN else "C" if abbr in CENTRAL else "E"


banner("T-SPOT: rest, byes and body clock (NFL)")
rows = nfl_model.build_rows(nfl_model.SETTINGS, nfl_model.FIRST_SEASON, 2025)
# Rest days straight from nflverse games.csv (the file nfl_schedule_info is filled from; that table only holds 2026, so
# history is read from the file itself: same columns, nothing written).
schedule = nflverse.fetch_schedule()
with connect() as conn:
    ids = {}
    for season in range(nfl_model.FIRST_SEASON, 2026):
        ids.update(nflverse.stored_game_ids(conn, season, schedule))
rest = pd.DataFrame([{"game_id": ids[r["game_id"]], "home_rest": nflverse.to_int(r["home_rest"]),
                      "away_rest": nflverse.to_int(r["away_rest"])} for r in schedule if r["game_id"] in ids])
info = rest.merge(query("SELECT id AS game_id, home_id, away_id, neutral_site, start_time FROM games WHERE league = 'nfl'"),
                  on="game_id")
print(f"games with nflverse rest days: {len(info)}; missing home_rest {int(info['home_rest'].isna().sum())}")
abbr = dict(query("SELECT id, abbreviation FROM teams WHERE league = 'nfl'").itertuples(index=False, name=None))
eastern_hour = pd.to_datetime(info["start_time"], utc=True).dt.tz_convert(ZoneInfo("America/New_York")).dt.hour
sides = []
for is_home in (True, False):
    team = info["home_id"] if is_home else info["away_id"]
    rest = info["home_rest"] if is_home else info["away_rest"]
    game_zone = np.where(info["neutral_site"], None, [zone(abbr[h]) for h in info["home_id"]])
    sides.append(pd.DataFrame({
        "game_id": info["game_id"], "team_id": team,
        "short_week": (rest <= 5).astype(float), "off_bye": (rest >= 12).astype(float),
        "body_clock": (np.array([zone(abbr[t]) in ("P", "M") for t in team]) & (game_zone == "E")
                       & (eastern_hour < 14).values).astype(float),
    }))
spots = pd.concat(sides, ignore_index=True)
rows = rows.merge(spots, on=["game_id", "team_id"], how="left")
rows = rows.merge(spots.rename(columns={"team_id": "opponent_id", **{c: "opp_" + c for c in SPOT}}),
                  on=["game_id", "opponent_id"], how="left")
missing = int(rows[SPOT].isna().any(axis=1).sum())
rows[SPOT_FEATURES] = rows[SPOT_FEATURES].fillna(0.0)
print(f"rows {len(rows)}; rows without schedule info (flags 0): {missing}")
print("share of rows flagged, 2021-25:", rows[rows["season"] >= 2021][SPOT].mean().round(3).to_dict())

cand_features = nfl_model.FEATURES + SPOT_FEATURES
seasons = range(2021, 2026)
base = nfl_model.walk_forward(rows, seasons, nfl_model.FEATURES)
cand = nfl_model.walk_forward(rows, seasons, cand_features)
fit = nfl_model.train(rows[rows["season"] < 2025], cand_features)
coefs = {c: round(float(v), 2) for c, v in zip(cand_features, fit.coef_) if c in SPOT_FEATURES}
nfl_judge(base, cand, coefs, "T-SPOT")
