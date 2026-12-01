# NFL player availability beyond QB: exploration (2026-12-01)

**Exploration only.** No model change, no registration, no purchase, nothing written to the database. Free nflverse
files were read in memory (scratch `shadows/availability.py`, 98 s, 0 CFBD calls). Every number here comes from 2017–25,
seasons already used for NFL model work, so nothing below is a clean test. It is a map of what is worth trying.

## 1. What we already knew (Step 0)

- **NFL audit 2026-11-16, §4 "Player data":** QB is the only player input whose value both repeats and is large. Skill
  players' efficiency barely repeats (split-half r 0.10–0.16). Top non-QBs are worth about 0.5–1.5 pts (published
  estimates). No free per-player measure exists for OL, pass rush or coverage. The only testable non-QB idea it named was
  a cluster (several linemen out at once). Its recommendation: use non-QB availability to size overrides and explain
  line moves, not to beat a line that moved on the same report.
- **R1/R2 (CLAUDE.md, 2026-11-16):** 80–84% of skill-player misses were flagged before game day (IR, Out/Doubtful, off
  the roster), +8–9% only by game-day inactives; a flag means he really sat (≈ 100%). Usage shares repeat (r 0.81–0.93);
  per-play efficiency doesn't.
- **T-skill (rejected 2026-11-16):** RB/WR/TE absences as points-model features made the spread worse (10.141 →
  10.249, 2 of 5 seasons). An absence cost ≈ 0.6 × the player's own EPA/game for 3 games, then 0 (the ratings absorb
  it). Use: override sizes only.
- **T-QB and the bet-time re-report (model-tests §12.6, today):** the QB adjustment helps only when the starter is
  right; with last game's starter it makes the spread worse.

## 2. Inventory

### 2.1 In our database

| Table | What | Seasons | Completeness |
|---|---|---|---|
| `nfl_qb_games` | QB dropbacks and EPA per team-game (from play-by-play) | 2016–26 | all 32 teams every season |
| `nfl_starters` | nflverse's starting QB per team-game (projected for upcoming games) | 2016–26 | all 32 teams; 54 wrong listings found in the audit, plus typo'd names |
| `nfl_injuries` | nflverse injury report (final report per week) | **2026 only** | 32 teams |
| `team_game_stats` | team-level per-game metrics (EPA/play, success, explosiveness, plays) | 2016–26 | all 32 teams |
| QB values | computed on the fly (`nfl_qbs.QBs`), not stored | 2016– | any QB with dropbacks |

**Not stored:** snap counts, rosters (IR / inactive status), depth charts, participation (who was on the field), FTN
charting, any non-QB player EPA or value.

### 2.2 Free sources

| Source (nflverse unless noted) | Content | Seasons available | Update timing |
|---|---|---|---|
| Play-by-play | every play with EPA; passer, rusher and receiver ids | 1999– | nightly in season |
| Snap counts (from PFR) | offense / defense / ST snaps and % per player per game; positions (LB not split into edge / off-ball) | 2012– | after games (exact lag not verified) |
| Weekly rosters | status per week: `ACT`, `RES` (IR), `INA` (game-day inactive, 2019+), `CUT`, `DEV`…; gsis and PFR ids (PFR id on ~64% of rows) | 2002– (checked 2012–26) | weekly |
| Depth charts | team depth charts by week | 2001– (checked 2012–26) | weekly; not used here |
| Participation | the 22 players on the field each play (for on/off splits) | **2016–25** (not 2012, not yet 2026) | after the season or with a lag |
| FTN charting | play charting (pressure, coverage tags, etc.) | **2022–26** | weekly with a lag |
| Injury reports | one row per player per week = the **final (Friday) report**; Out/Doubtful/Questionable, practice status | 2009– | nightly (~00:00 MT) |
| CFBD (college, for comparison) | player usage and PPA; no injuries, no snap counts, no depth charts on the free tier | – | – |

## 3. Player value by position (Step 1)

### 3.1 How an individual player could be measured

| Position | Individual measure | Usable here? |
|---|---|---|
| QB | EPA per dropback (we have it, shrunk K = 410) | yes, already in the model |
| RB, WR, TE | EPA share / per opportunity from play-by-play | data yes, but efficiency barely repeats (R2); value tiny except at the top |
| OL | no individual EPA; on/off splits from participation 2016–25 | possible, noisy; not estimated today |
| EDGE, IDL, LB, CB, S | no individual EPA; on/off from participation; FTN tags 2022+ | possible, noisy; not estimated today |

So today's estimates are **position averages**: what a team loses, on average, when its regular starter at a position
is out and the next player plays instead. Individual on/off values would be the next step and would need participation
data for every play.

### 3.2 Method (no lookahead)

- **Starter, known before the game:** for each team-game (from its 4th game of a season), the top slots at each
  position (QB 1, RB 1, WR 3, TE 1, OL 5, EDGE 2, IDL 2, LB 2, CB 3, S 2) among players with 50%+ of the snaps in at
  least 2 of the team's previous 3 games, ranked by their mean share. Only earlier games are used. Snap positions: OL =
  T/G/C, EDGE = DE (3-4 outside linebackers are filed as LB by the source), IDL = DT/NT, S = FS/SS.
- **Absent, known before the game:** listed Out or Doubtful on that week's final (Friday) injury report, or on IR
  (`RES`) in that week's roster. Game-day inactives (`INA`) are **not** used. Players matched across files by team,
  week and normalized name. **This game's snaps are never used to decide availability;** they are used only below,
  to check the flags.
- **Effect:** team-game offensive EPA per play, regressed on the team's pre-game offense rating, the opponent's pre-game
  defense rating, home, and the count of absent starters by position (own offense, opponent defense), errors clustered
  by game. Converted to points with the mean 54.7 plays per team-game (garbage time excluded). A direct regression on
  points (with the pre-game points ratings) is shown beside it. Non-QB estimates are also shrunk toward 0 (empirical
  Bayes across positions, τ = 0.87 pts).
- **Sample:** 4,122 team-games 2017–25 where both teams' starters are defined; 77,050 starter slots, 3,913 flagged absent.

**Flag check (uses this game's snaps, only as a check):** 99.7% of flagged starters then had 0 snaps (3,900 of 3,913).
Of starters with 0 snaps, 57.1% were flagged before game day, 15.3% only as game-day inactives, and 27.6% neither (name
mismatches across files, trades, benchings and position changes are in this group). The flags are accurate but miss a
good share of absences.

### 3.3 Position-value table: points of spread per absent starter (team's own points; − = the team scores less)

| Absent starter | Team-games with one out | EPA → pts | Shrunk | Direct points |
|---|---|---|---|---|
| **QB** | 204 | **−4.19 ± 0.74** | (not shrunk) | −3.80 ± 0.65 |
| RB | 175 | −2.02 ± 0.93 | −0.94 | −0.94 ± 0.76 |
| WR (each, of 3) | 565 | −0.35 ± 0.45 | −0.28 | −0.11 ± 0.37 |
| TE | 205 | −0.62 ± 0.77 | −0.34 | −1.11 ± 0.68 |
| OL (each, of 5) | 925 | −0.63 ± 0.36 | −0.54 | −0.29 ± 0.30 |
| **Opponent** EDGE (each, of 2) | 200 | +0.91 ± 0.76 | +0.51 | +1.35 ± 0.63 |
| **Opponent** IDL (each, of 2) | 156 | +1.73 ± 0.71 | +1.04 | +1.51 ± 0.68 |
| **Opponent** LB (each, of 2) | 326 | +1.07 ± 0.60 | +0.73 | +1.00 ± 0.54 |
| **Opponent** CB (each, of 3) | 601 | +0.92 ± 0.45 | +0.72 | +1.35 ± 0.39 |
| **Opponent** S (each, of 2) | 319 | +0.07 ± 0.67 | +0.04 | −0.02 ± 0.55 |

Defensive rows are the points the *opponent* gains when this team's defensive starter is out (for the spread, the
same size against the team). ± is one standard error.

**Reading:**
- QB is in a class of its own: about 4 points for losing the starter, on average, consistent with the QB values.
- Next tier, each about 0.5–1 point after shrinking: an interior defensive lineman, a cornerback, a linebacker, an
  edge rusher, an offensive lineman, a lead running back. None is clearly different from the others at these sample
  sizes; most are 1–2.5 SE from zero.
- WR, TE and safety absences are indistinguishable from zero here (WR agrees with T-skill and R2).
- These are averages over every starter at the position. A star at any non-QB position could be worth more; this data
  can't tell which.
- **Worth checking (not concluded):** the observed cost of losing a starting QB (−4.2) is much larger than the average
  QB-out suggestion that nfl-v3-auto-override applied in its backtest (−1.34 over 130 cases). Part of the gap is that
  the suggestion compares two shrunk values; part may be that the suggestion is too small. The auto-override closed
  only about 2/3 of the gap to knowing the starter (model-tests §12.5), which fits a suggestion that is too small.

### 3.4 Multiple absences

Each tested as an extra term beyond the sum of the single-position effects:

| Combination | Team-games | Extra beyond the sum (pts) |
|---|---|---|
| QB + RB1 out | 9 | +1.10 ± 4.10 |
| QB + WR1 out | 17 | −4.53 ± 2.79 |
| 2+ of RB/WR/TE starters out | 91 | +1.15 ± 1.39 |

**Too small to say.** The QB pairs have 9 and 17 cases; the ± covers anything from "much less than the sum" to "much
more". The two-skill-player case (n = 91) is consistent with the effects simply adding up. Nine seasons of data can't
answer the interaction question.

## 4. Lookahead rules (Step 2)

| Information | Known when | Reconstructable for 2017–25? |
|---|---|---|
| IR (`RES`) and players cut / off the roster | when announced; week-level in the roster file | yes, but only to the week, not the day |
| Players who left last week's game hurt | Sunday night / Monday | partly (from play-by-play and snaps of the *previous* game) |
| Wednesday–Thursday practice reports | Wed–Thu of game week | **no**: the file keeps only the final report |
| Final injury report (Out / Doubtful / Questionable) | Friday, ~47–55 h before kickoff (Saturday for Monday games) | yes (one row per player per week); 2025 has no timestamp |
| Game-day inactives (`INA`) | 90 minutes before kickoff | yes (2019+), but only for decisions in the last 90 minutes |
| Snaps in the game itself | after the game | never usable to decide availability |

**At the Monday 6 AM bet time:** only IR placed by then, roster moves, and last game's in-game injuries exist. The
week's injury report doesn't. **At a Friday–Saturday bet time:** the final report and IR. **At the close:** the report,
IR and, for the last 90 minutes, inactives. Any backtest must use only the rows for its decision time; the starter rule
of §3.2 (previous 3 games) and the flags (Friday report + IR) are valid from Friday on, not at Monday.

## 5. Where it could be used (Step 3), ranked

| Rank | Use | Expected accuracy gain | Could it beat the line we'd bet (Monday)? | Effort |
|---|---|---|---|---|
| 1 | **(a) Size overrides on the Overrides page**: extend the QB suggestion with the position table (e.g. "starting CB out ≈ +0.7 to the opponent") for listed starters Out/Doubtful | small, game by game where it matters (a team missing 3–4 starters) | no: the information arrives Thursday–Friday and the market prices it at once. It keeps our line honest for the Late picks and stops a stale number from looking like an edge | low: snap counts + rosters loaded daily, starter rule, a table of points, panel text |
| 2 | **(b) A shadow challenger** (like nfl-v3-auto-override) that adds the position effects for listed absences at a later bet time | likely ≤ 0.05 spread MAE overall (most team-games have 0–1 flagged starter; T-skill's version made things worse) | no at Monday (no data then); at the close the market already has it | medium: daily loads, the starter rule, paper wiring, a backtest at the close |
| 3 | **(c) Inside the model** | unclear to negative: T-skill failed; at Monday only IR is known; the features would need bet-time availability in training too | no | high, and the strictest lookahead risks |

The realistic value is (a), and it is about keeping our own number right when a team is depleted, not finding edge.

## 6. If we need more data (Step 4; nothing signed up for or pulled)

| Source | What it adds that nflverse can't | Coverage | Cost (not verified; quotes needed) |
|---|---|---|---|
| PFF (Pro Football Focus) grades | per-player grades for every position incl. OL and coverage; the only widely used individual measure for OL/DB | 2006– | consumer tiers about tens of dollars a year; full data licences by quote |
| Sports Info Solutions (SIS DataHub) | charting: pressures, coverage, blocking assignments, broken tackles | 2015– | subscription, by quote |
| FTN Data (beyond the free nflverse charting) | fuller charting and projections | 2022– free subset; more paid | subscription |
| Timestamped injury news (e.g. SportsDataIO, Sportradar, RotoWire feeds) | **when** each injury and status change became public, so a Monday or mid-week bet time could be backtested honestly | varies; history depth by vendor | paid APIs, by quote |
| The Odds API historical lines | timestamped lines to see how fast the market moved on each injury | 2020– | paid credits (already noted as T-LOOK's blocker) |

The only purchase that would change what we can *test* (not just describe) is timestamped injury news: without it,
nothing before Friday can be reconstructed for past seasons.

## 7. Verdict

- **QB is the only position that matters on its own** (≈ 4 points for losing the starter). We already model it, and the
  QB-out suggestion may be too small (worth a look before anything else).
- **Non-QB starters are worth roughly 0.5–1 point each** (interior DL, CB, LB, edge, OL, lead RB), with wide error bars;
  WR, TE and safety absences don't show up. Several starters out at once can add up to a QB-sized effect, but the data
  can't say whether combinations matter beyond their sum.
- **None of it is available at the Monday bet time**, and by Friday the market has it. So this is a tool for sizing
  overrides and keeping the Late line honest, not a source of edge.
- **Recommended next step, if any:** (a) only, plus a separate check of the QB-out suggestion's size. Both are small
  builds. No registration is needed for (a) since it changes no model; anything that touches a model or a shadow would
  be registered first.
