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

---

## Addendum 2026-12-01 (later the same day): QB suggestion calibration, Questionable, non-QB design

Diagnostics and design only. The suggestion formula and the Overrides page are unchanged until the user approves.
Scratch `shadows/calib.py` / `calib1.py` (read-only, 159 s + 109 s, 0 calls, nothing written to the database).
Everything below uses 2017–25, already used for NFL work, and the corrected rules were designed after looking at the
same data, so any gain would be optimistic. None was found anyway.

### A1. The QB-out suggestion, measured on one set of games

**The set:** 188 team-games 2017–25 where the QB who started the team's previous game was listed Out or Doubtful on
the Friday report (130) or on IR that week (58). This is what nfl-v3-auto-override sees (plus IR). The flagged QB led
his team in dropbacks in **0** of them (the flags are reliable).

| Quantity (team's own points; same 188 games) | Baseline | Mean ± SE |
|---|---|---|
| Measured cost of the missing starter | raw team ratings (points ~ team points rating + opponent defense rating + home; no QB information) | **−2.99 ± 0.66** |
| What nfl-v3 at bet time already adds over raw ratings | raw ratings; v3's QB term computed with the absent starter (it assumes he plays) | −0.43 ± 0.18 |
| **Override needed** (actual − v3 at bet time) | nfl-v3 with the bet-time starter | **−2.56 ± 0.69** |
| nfl-v3's built-in QB adjustment when told who actually started | nfl-v3 with the bet-time starter → with the actual starter | −2.16 ± 0.27 |
| Current suggestion (26 × next-up backup − starter, half points) | nfl-v3 with the bet-time starter | **−1.35 ± 0.20** |
| Suggestion if it had picked the QB who actually played | same | −1.49 ± 0.18 |

**Why the earlier −4.2 is larger:** it was a regression coefficient on a different set (snap-defined starters from each
team's 4th game, any of the top slot), against raw ratings, with every other position's absences in the model. On this
set and baseline the cost is −3.0, and the part nfl-v3 still needs at bet time is −2.6.

**Where the gap between −2.56 (needed) and −1.35 (suggestion) comes from:**
- **Choice of backup: −0.14.** The next-up rule (most dropbacks this season, still with the team) picked the QB who
  actually played in 51% of cases; picking him every time moves the mean only from −1.35 to −1.49.
- **The 26 coefficient: about −0.67.** With the same backup, nfl-v3's own adjustment is −2.16 against the suggestion's
  −1.49. The qb_adj weight nfl-v3 learned walk-forward is larger than 26: 52.5 (trained to 2017), 44.1, 39.5, 39.5,
  40.2, 33.0, 30.6, 30.2 (trained to 2024). 26 was nfl-v2's 2025 fit.
- **What the QB values miss: −0.40 ± 0.7** (needed − v3 built-in): not distinguishable from zero.
- **Shrinkage of backup values:** fine except for backups with **no** NFL dropbacks. Value vs what they then did
  (EPA/dropback above replacement, dropback-weighted): 0 prior dropbacks value 0.000 vs realized −0.131 (n = 18);
  1–100: −0.011 vs −0.029 (n = 57); 100–500: +0.004 vs −0.001 (n = 45); 500+: +0.065 vs +0.043 (n = 68).
- **Baselines:** the suggestion and v3's QB term both measure against the starter's value (v3 via the team's recent
  QBs, ≈ the starter); no mismatch beyond v3 already adding −0.43.
- Coefficient check: needed = −0.85 (± 0.78) + 29.9 (± 7.2) × (value gap of the QB who played vs the starter). The
  slope agrees with 26–30; the intercept hints at a fixed cost of any QB change (≈ −0.9, 1.1 SE; not established).

**Market (diagnostic only, never an input):** on 160 of these games with a Monday line, the line moved **+1.32 ± 0.19**
pts against the QB-out team from Monday to the close (Friday-report cases +1.32, IR +1.31). The suggestion on the same
games averaged −1.35, the needed override −1.92. The Monday line had already priced news known by then (an injury in
the previous game, IR placements), so the market's full adjustment is larger than this move.

**Corrected rules, walk-forward (parameters from earlier seasons only), judged on 2018–25 QB-out games (n = 172).**
Spread MAE, and the share of the gap from "no override" (11.177) to "nfl-v3 told the actual starter" (10.738) closed:

| Rule | Spread MAE | Gap closed | Team-points MAE |
|---|---|---|---|
| none | 11.177 | 0% | 7.824 |
| **current** (26 × next-up − starter) | **10.876** | **68.5%** | 7.459 |
| C1: next-up backup shrunk toward a learned backup level instead of replacement | 10.885 | 66.4% | 7.459 |
| C2: current × scale learned from earlier seasons (1.04–1.70) | 10.896 | 63.9% | 7.462 |
| C3: fixed cost = mean needed override in earlier seasons | 10.987 | 43.2% | 7.717 |
| C4: nfl-v3's own learned qb_adj weight instead of 26 | 11.034 | 32.6% | **7.412** |
| C5: C4 + backups with 0 dropbacks valued at the learned zero-dropback level | 11.243 | −14.9% | 7.663 |
| nfl-v3 told the actual starter | 10.738 | 100% | 7.125 |

By season, every rule swings by up to ±2 pts (2024 −1.8 for current, 2025 +0.4): n ≈ 20 a season.

**Reading and proposal:**
- **The current suggestion is biased small (≈ −1.2 pts on average) but not mis-ranked:** none of the corrections improves
  spread accuracy on these games; scaling it up helps team points slightly and hurts the spread. The "two thirds"
  stands (68.5% here).
- **Proposal: keep the formula.** Two display changes, no new numbers: (1) next to the suggestion, say that on average
  the needed override has been about 1 pt larger than suggested (−2.6 vs −1.35), so round toward the larger value when
  the backup is unproven; (2) flag a backup with **no NFL dropbacks** ("untested backup: past cases did worse than
  replacement level, n = 18") instead of silently valuing him at replacement. Neither changes the suggested points.
- **Not proposed:** C4/C5 (worse spread accuracy) or a fixed cost (C3). A larger, cleaner sample would come from 2026–27
  live cases with the auto-override shadow.

### A2. Questionable: how often do starters sit?

Starters (the snap rule of §3.2) listed **Questionable** on the final report, 2017–25: **4,314**, of whom **27.4% ±
1.3** played 0 snaps. (Reference: Doubtful 97.7% ± 1.4, n = 437; Out 100%, n = 2,238.) "Sat" uses the game's snaps, as an
outcome to measure the rate; it is never used to decide availability.

| Position | Sat (all) | Final practice DNP | Limited | Full |
|---|---|---|---|---|
| QB | 42.1% ± 7.7 (159) | 73% (15) | 46% (111) | 12% (32) |
| RB | 25.4% ± 5.8 (213) | 60% (42) | 19% (145) | 4% (23) |
| WR | 22.2% ± 3.1 (706) | 45% (157) | 18% (455) | 5% (85) |
| TE | 22.4% ± 5.9 (192) | 54% (26) | 20% (129) | 6% (33) |
| OL | 30.6% ± 2.8 (1,051) | 55% (231) | 26% (650) | 12% (153) |
| EDGE | 18.9% ± 4.5 (286) | 31% (75) | 16% (162) | 10% (48) |
| IDL | 17.3% ± 4.1 (329) | 30% (86) | 12% (206) | 12% (32) |
| LB | 23.9% ± 4.3 (380) | 44% (64) | 21% (258) | 13% (53) |
| CB | 34.9% ± 3.6 (691) | 60% (141) | 32% (421) | 16% (119) |
| S | 30.6% ± 5.2 (307) | 57% (63) | 28% (180) | 7% (58) |
| **All** | 27.4% | **49.4% ± 3.3** (900) | **23.7% ± 1.6** (2,717) | **10.8% ± 2.4** (636) |

Final practice status matters more than position: DNP ≈ half sit, Limited ≈ a quarter, Full ≈ a tenth.

**Proposed expected-value override:** P(sits | position, final practice status) × position cost. Use the
position × practice cell when it has 50+ cases, otherwise the all-position practice rate (49% / 24% / 11%). Examples: a
Questionable CB who was Limited: 32% × +0.72 ≈ +0.23 to the opponent; a Questionable QB who was Limited: 46% × the QB
suggestion (e.g. 46% × −4.5 ≈ −2.1).

### A3. Non-QB override suggestions (design only)

**Costs per absent starter** (the shrunk column of §3.3, points; − = the team scores less, + = the opponent scores
more): RB −0.9, OL −0.5 each, TE −0.3, WR −0.3 each; opposing IDL +1.0, LB +0.7, CB +0.7, EDGE +0.5, S 0.0 each.

**Rules for the panel:**
1. **Who counts:** this week's starters by the snap rule (50%+ of snaps in 2 of the team's last 3 games; top slots per
   position). The QB comes from the model's starter (nflverse), not the snap rule: this week the snap rule already
   treats Tommy DeVito (NE) and Josh Johnson (ARI) as starters, while nflverse still projects Maye and Beck.
2. **Status → weight:** Out, Doubtful or IR = 1; Questionable = P(sits) from A2; nothing listed = 0.
3. **Add them up** (the multiple-absence check found nothing beyond the sum, though it can't rule much out): team's
   points change = Σ (own offensive absences) ; opponent's points change = Σ (team's defensive absences).
4. **Show** each player with his contribution to 0.1 and the team total rounded to a half point. Suggest an override
   only when a team total reaches ±0.5; below that, say "too small to enter". The QB line keeps its own suggestion.
5. **Label it as a floor-free estimate:** these are position averages; a star at any position can be worth more, and
   the errors are ±0.4–0.9 per player.

**Mock: this week's games, using LAST week's (week 12) report** (the week-13 report loads Thursday; this is a layout
test, not advice):

```
San Francisco 49ers at New York Giants · Sun 11:00
  49ers offense   QB Brock Purdy        Out      → QB suggestion −4.5 (to Mac Jones)
                  WR Jordan Watkins     Out      −0.3
  49ers defense   LB Dre Greenlaw       Q / Ltd  21% × +0.7 = +0.2 to NYG
                  CB Upton Stout        Q / Ltd  32% × +0.7 = +0.2 to NYG
  Giants defense  CB Andru Phillips     Q / Ltd  32% × +0.7 = +0.2 to SF
  Suggested: 49ers −4.5 (QB) −0.1 (rest) ≈ −4.5 · Giants +0.5          [Use these]

Cincinnati Bengals at Cleveland Browns
  Bengals offense WR Tee Higgins        Q / DNP  45% × −0.3 = −0.1
  Browns offense  WR Denzel Boston      Q / DNP  45% × −0.3 = −0.1
                  OL Austin Barber      Q / Ltd  26% × −0.5 = −0.1
  Totals −0.1 / −0.3: too small to enter

Los Angeles Chargers vs Tampa Bay Buccaneers
  Chargers QB     Justin Herbert        Out      already in the line (model starts DJ Uiagalelei)
  Chargers defense LB Tuli Tuipulotu    Q / DNP  44% × +0.7 = +0.3 to TB
  Total +0.3: too small to enter

Tennessee Titans vs Washington Commanders
  Titans offense  OL Dan Moore          Q / Ltd  26% × −0.5 = −0.1
  Titans defense  CB Cordale Flott      Out      +0.7 to WSH
  Suggested: Commanders +0.5

Miami Dolphins vs Denver Broncos          Dolphins CB Julius Brents Out → Broncos +0.7 ≈ +0.5
Minnesota Vikings vs Carolina Panthers    Vikings OL Christian Darrisaw Out → Vikings −0.5
Atlanta Falcons at Detroit Lions          Falcons WR Jahan Dotson Out −0.3; Lions EDGE D.J. Wonnum Q/Ltd +0.1 to ATL: too small
Buffalo Bills at New England Patriots     Bills OL O'Cyrus Torrence Q/Ltd −0.1: too small (Patriots QB: Maye Out → −5, QB panel)
Jacksonville, Houston, New Orleans, Kansas City: one WR/TE each, under 0.5: too small
Arizona Cardinals vs Philadelphia Eagles   Beck Out → QB panel (snap rule already has Josh Johnson as the starter)
```

**Verdict of the addendum:** keep the QB formula (biased small, but no correction improves accuracy); add the two
display notes; Questionable handling by final practice status is the most useful new number; non-QB suggestions are
mostly under half a point, so the panel would mainly say "too small to enter" except for a missing CB, OL or several
starters at once.

### A4. Decisions and the walk-forward backtest (user, 2026-12-01)

- **QB panel:** the untested-backup flag is added as written; the shortfall note reads "Historically the needed override
  ran ~1 pt larger than suggested; correcting for this did not improve accuracy in walk-forward testing. Do not add it
  manually." The suggestion formula is unchanged.
- **Questionable weighting and the non-QB panel:** approved on condition of a walk-forward accuracy backtest (sit rates
  and position costs fitted only on earlier seasons, availability as known at the Friday report), built only if the
  full rule is no worse than QB-only on spread accuracy.

**Backtest (scratch `shadows/avail_bt.py`, read-only, 152 s, 0 calls).** nfl-v3 with the bet-time starter rule; each
season 2018–25 uses sit rates (by position × final practice status, 50+ cases, else by practice status) and shrunk
position costs refitted on 2017 … S−1 (2018's costs come out 0: one season of data shrinks everything to zero). QB:
the current suggestion in full for Out/Doubtful/IR, × the chance he sits for Questionable. Non-QB: snap-rule starters,
Out/Doubtful/IR = 1, Questionable = chance he sits, effects added.

| Rule (all 2,227 games 2018–25) | Spread MAE | Team-points MAE | Spread vs QB-only |
|---|---|---|---|
| nfl-v3, bet-time starter, nothing | 10.3492 | 7.5656 | – |
| QB-only (current suggestion) | 10.3259 | 7.5515 | (vs nothing −0.0232 ± 0.0166) |
| QB + Questionable | 10.3187 | 7.5454 | −0.0073 ± 0.0055 |
| **QB + Questionable + non-QB** | **10.2994** | **7.5406** | **−0.0265 ± 0.0222** |

On the 1,625 games where the full rule changes something: full − QB-only −0.036 ± 0.030 (spread), −0.015 ± 0.015 (team
points). By season (full − QB-only, spread): 2018 +0.002, 2019 −0.010, 2020 −0.062, 2021 −0.121, 2022 +0.071, 2023
−0.062, 2024 −0.103, 2025 +0.074 (5 of 8 better). **The condition (no worse than QB-only on spread) is met**; the gain
is small and not statistically clear (1.2 SE). Live constants (fitted on 2017–25) are in `cfb/nfl_availability.py`.

**Built (2026-12-01; Claude keyed it at the user's request):** `040_nfl_availability.sql`; `cfb/nfl_availability.py`
(snap-rule starters, flags, weights, costs; job `nfl_availability` after the injury job in the NFL daily update);
Overrides → NFL → each game card: "Other starters (not QBs): suggested adjustment" (each player, team totals, "too
small to enter" under ±0.5, Use this); the QB suggestion shows the expected value when the model's QB is Questionable;
shadow `nfl-v3-auto-avail` (model-tests §12.9).
