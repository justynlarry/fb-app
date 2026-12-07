# Model tests and rules

Every model change we've tried, the rules each one was judged by, and the result. Most entries are summaries
of `CLAUDE.md` (Model and Backtest sections), which stays the working record. Updated 2026-11-13.

**Contents:** 1. Rules · 2. Current model · 3. Season to date · 4. Tests in order (with the slope metric) ·
5. Pre-registrations · 6. Combined-test candidates · 7. What's left

---

## 1. Rules

### How the model is judged
- **Walk-forward only.** A week-W prediction uses only games before week W plus preseason priors. Each season
  is predicted by a points model trained only on earlier seasons. Any lookahead makes a result worthless.
- **2020 (COVID) is left out** of every evaluation.
- **Opening lines exist only for 2021+**, so every "at open" figure covers 2021–25. Sources: DraftKings 2023+,
  ESPN Bet 2023–25, Bovada. 2018–20 have closing lines only. "Best open" means the best of at most 3 books
  (only 1 book in 2021–22), without prices.
- **What we report:**
  - average spread and total miss (MAE), ours vs the closing line
  - cover rate when we disagree by 3+ and by 5+, at the open and at the close
  - CLV (closing line value)
- **CLV shows direction only.** On 3+ picks the line moves about 0.6–0.8 pts toward us, against an average gap
  of about 6.3 pts. So a high CLV % can sit beside a 50% cover rate. Always quote CLV in points too.
- **Market lines are never model inputs.** They're used only to evaluate the model and to display beside it.
  The goal is our own line.

### Statistics quoted with every result
- **n**, the standard error **SE = √(p(1−p)/n)**, and the **95% interval = ±1.96 SE**.
- Break-even at −110 is **52.4%**.

| Sample | n (3+ picks) | 95% interval |
|---|---|---|
| One season | ≈ 400–450 | ± 4.7 |
| Pooled 2021–25 | ≈ 2,150 | ± 2.1 |

**How many picks it takes to tell 53.4% from 52.4%** (p ≈ 0.524, q = 1 − p; at our volume of ≈ 435 3+ picks per season at open):

| Question | Formula | n | Seasons |
|---|---|---|---|
| Measure a win rate to ±1 pt (95%) | n = 1.96² · p·q / 0.01² | ≈ 9,600 | ≈ 22 |
| 80% chance of detecting a true 53.4% vs 52.4% (two-sided 5%) | n = [(1.96·√(p₀q₀) + 0.84·√(p₁q₁)) / 0.01]² | ≈ 19,600 | ≈ 45 |

The earlier "≈ 8,000" can't be reproduced from either formula and is withdrawn. Win rate alone can't settle a 1-point question;
that's why the slope metric below exists.

### The acceptance rule, Rule A (Tests 4–5; current until Rule B is approved)
Baseline is the current model, 2021–25, 3+ gaps at the **opening** line. A change is accepted only if **all four** hold:
1. Pooled ATS 3+ at open is higher than the baseline.
2. It is at or above the baseline in **at least 4 of 5 seasons**.
3. CLV (3+) pooled, as a percentage (share of picks where the line moved toward us), is not down by more than
   1.0 **percentage point**. (This is how Tests 4–5 applied it, e.g. 61.1% → 61.8%.)
4. Spread MAE is not worse.

Write the rule before seeing any result, and never loosen it afterwards. If the main variant fails, don't try
other variants.

### Rule B: slope as the main test (approved 2026-11-13; applies from Test 6 on)
**Main test.** Use the paired slope difference at the open, Δslope = slope(variant) − slope(baseline). Compute it on
all games with an opening line, 2021–25. Its SE comes from a paired bootstrap: 2,000 resamples of games, with both
models scored on the same resampled games. **Pass if Δslope ≥ 1.645 × paired SE** (one-sided 95%).

**Amended 2026-11-16 (user decision), for every test registered from this date:**
- **Pass bar 2.24 × paired SE** (one-sided 1.25%). With four new models planned, the chance that at least one
  passes by luck is about 5%; at 1.645 it would be about 19%. The cost is that real but small effects fail more
  often.
- **"The open" is Bovada's `spread_open`**, with Bovada's own close for CLV (2021–25, n ≈ 4,170). The average of
  books mixes in DraftKings and ESPN Bet lookahead lines from 2023 on.
- A pass makes a candidate for a frozen holdout, never an adoption by itself.
- Tests 6–7 keep the bar they were registered with. Holdout 5A moves to 2.24 (see 5A).

**Supporting checks** (all must hold):
- ATS 3+ at open not down by more than 1.0 percentage point.
- CLV % not down by more than 1.0 percentage point.
- Mean CLV in points not down by more than 2 paired SEs. That's about 0.02 pts for a single added feature; the
  paired SE is 0.009 for v5 vs v4. A fixed 0.05 would be about 5 SEs and too loose to catch anything.
- Spread MAE (all games, 2021–25) not worse.

**Reporting.** Report the by-season Δslope; there's no count requirement. Flag the result if it's negative in 3 or
more of 5 seasons.

**Why one-sided 95%:** about 30 variants have been tried. Typical paired SEs are 0.008–0.009 for one added feature
and 0.02–0.03 for a ratings change, so effects of about 0.015 and 0.04 respectively are detectable.

### Rules added 2026-11-17 (new registrations only)
- Live grading, tiers, ROI and 5C use the **bettable open** and bettable-book prices (CLAUDE.md, Backtest).
  Historical tests stay at the Bovada "reference open" until timed bettable-book history exists.
- Bar = one-sided Bonferroni at 5% for the plan's number of judged tests (1: 1.645, 3: 2.13, 5: 2.33, 10: 2.58).
- Paid data purchases are pre-registered (what, rules, bars, pulls) before buying.

### Adoption policy (proposed): "for edge" vs "for accuracy"
One rulebook, two ways in. Both need the rule written down first.
- **Adopt for edge:** passes the acceptance rule in force (A now, B once approved).
- **Adopt for accuracy:** all of the following.
  - Spread MAE better pooled (2021–25, all games) and in at least 4 of 5 seasons.
  - No harm to betting: Δ result slope at the Bovada open ≥ −1 paired SE; Δ line-move slope (Bovada open → median
    close) ≥ −1 paired SE; CLV points not down by more than 2 paired SEs (season-week bootstrap, 2,000).
    ATS 3+ at the open and CLV % (both definitions, see "CLV % definitions") are reported, not judged.
  - (Changed 2026-11-18 for registrations from that date on. Earlier results keep the rule they were judged under:
    T5a, T-OCDC, T5b and T2(b) used the fixed ATS −1 pp and CLV % −1 pp bars.)
  - The change is labeled "accuracy" and never quoted as edge evidence.

What it would say (not re-deciding anything):

| Change | Rule A | Rule B | Accuracy |
|---|---|---|---|
| **v5 vs v4** | **Passes.** ATS 52.30 → 52.40; seasons +0.3/0/+0.1/−0.4/+0.5 = 4 of 5; CLV 61.21 → 61.13; MAE 12.839 → 12.826 | Fails main test (Δslope +0.009 ± 0.008 = 1.2 SE) | Passes (MAE better in 4 of 5) |
| **T4 coach career** | Fails (3 of 5 seasons) | Passes (Δslope +0.026 ± 0.009 = 2.9 SE) | Passes (MAE better in 5 of 5) |

So v5 wasn't only an accuracy adoption: it also passed today's Rule A. The two decisions look inconsistent because
the season-count condition is noisy, not because of a double standard.

### Holdouts and multiple testing
- About 37 variants have been tried: Rounds 1–5, v1–v5, Tests 1–5, plus Test 6 (6 runs: A, 4 leave-one-out, C)
  and Test 7 (1).
- Rule A lets a change with no real effect pass about 8–10% of the time (4 of 5 seasons by luck ≈ 19%). Rule B's
  main test lets one through about 5% of the time.
- **2026 is used up** for the tier rule, Rounds 2–4 and Tests 1–2, because those all looked at 2026 data.
  v4's own 2026 record is roughly clean.
- 2026 has **not** been looked at for Test 4's coach-career idea, so it could be a one-shot holdout if
  pre-registered.
- Clean evidence from here on: `pick_log` from 2026-11-12, and the 2027 season with the model frozen at kickoff.

### Pick rules (live)
The logic lives in `cfb/picks.py make_pick()`, which both the page and `record_picks` use. `PICK_RATES_SQL`
gives the backtest rates (since 2026-11-16: Play and Pass graded at the Bovada open, 52.4% n=2,094 and 51.0%
n=1,999; Caution at the close with the same moved-against test), so change both together. `pick_results`
"first" = the pick at bet time (first snapshot with 4+ books, 8+ hours after both teams' previous kickoff;
`019_pick_bet_time.sql`), not the first pick logged; lookahead picks stay in `pick_log` ungraded.

| Tier | Rule |
|---|---|
| **Play** | 3+ pts off the current line (median of The Odds API books), and the line hasn't moved 0.5+ against us since the open |
| **Caution** | 3+ off, but the line has moved 0.5+ the other way since it opened |
| **Pass** | under 3 pts off |
| **Check news** (flag) | 5+ off: look for injury or QB news before betting, and enter an override if needed |
| **Totals** | 3+ off is shown as Info only. Our totals have never beaten the market. |

**Betting practice (user's plan):** bet at the opening line (Sunday openers); treat a gap still 3+ at kickoff as
a warning, not an opportunity.

---

## 2. Current model: v5 (adopted 2026-11-12)
- **Ratings:**
  - Per-play efficiency: EPA/play split pass and rush, success rate, explosiveness; plus plays (pace) and
    points. Garbage time excluded. (Corrected 2026-11-13: points per opportunity is not a v5 metric.)
  - Opponent-adjusted with ridge regression (ALPHA = 1).
  - Recency half-life 4 weeks. Last season's games are treated as 8+ weeks old, at weight 0.25 × a fade
    over 6 weeks.
- **Points model:**
  - Linear model predicting each team's points, so line = home − away and total = home + away.
  - Preseason inputs: talent, returning PPA, new coach. These fade out over 16 weeks.
  - Home field is a single coefficient.
  - Mid-season coach change is a feature, regular season only.

| Version | Spread miss (2018–25) | ATS 3+ at open | CLV 3+ | Notes |
|---|---|---|---|---|
| v3 | 12.88 | | | |
| v4 | 12.87 | 52.3% | 61% | recency weighting; best open number 53.4% |
| **v5** | 12.86 | 52.4% | 61.1% | + coach-change feature; adopted for accuracy, not a proven edge |

### v5 backtest by season (3+ gaps; n excludes pushes)
| Season | ATS at close (n) | ATS at open (n) | Total bias (actual − ours) | Total miss, ours / close | O/U 3+ at close |
|---|---|---|---|---|---|
| 2018 | 50.2% (480) | – | +0.35 | 13.53 / 12.94 | 49.4% |
| 2019 | 53.9% (440) | – | −0.90 | 13.51 / 12.87 | 47.8% |
| 2021 | 49.2% (419) | 52.6% (403) | −0.18 | 13.15 / 12.50 | 48.8% |
| 2022 | 51.5% (487) | 52.2% (425) | +0.67 | 12.76 / 12.17 | 50.1% |
| 2023 | 48.9% (427) | 51.2% (447) | +2.04 | 13.10 / 12.62 | 49.3% |
| 2024 | 51.2% (447) | 54.3% (440) | +1.36 | 13.06 / 12.64 | 51.7% |
| 2025 | 50.4% (448) | 51.7% (449) | +0.74 | 12.80 / 12.42 | 50.1% |
| **All** | **50.8% (1,599–1,549, n=3,148)** | **52.4% (1,134–1,030, n=2,164)** | +0.61 | 13.12 / 12.59 | **49.6% (2,989)** |

**Count fix (2026-11-13).** The first version was off by one in the "All" row. The query's "2018+" filter also
picked up one live 2026 game (Memphis–USF, a loss), and the per-season open counts included pushes (26 in all)
while the close counts didn't. Pushes: 29 at close, 26 at open. The rates were unchanged.

**Which spread miss is which.**
- 12.86: all games, 2018–25.
- 12.83: all games, 2021–25.
- 12.77: only the games with an opening line, 2021–25. That's the set Test 4 reported.

Compare like with like.

**Market definition.** The backtest market is CFBD's average across books, while the live market is The Odds API's
median. "Best open 53.4%" is the best of at most 3 books, with no prices, so it's an upper bound and not a number
you could have bet.

---

## 3. 2026 season to date (v5 = v4, since no 2026 coach changes are entered; trained on 2017–25)
Through Nov 12, rebuilt week by week on 2026-11-13.

| | All FBS-involved (693 games) | FBS vs FBS only (570) |
|---|---|---|
| Spread miss, ours / close | 12.81 / 11.72 | 12.53 / 11.53 |
| Total miss, ours / close | 12.99 / 12.29 | 13.04 / 12.47 |
| Total bias (actual − ours) | +2.08 | +1.57 |
| ATS 3+ at open | 182–181, 50.1% (±5.1) | 145–137, 51.4% (±5.8) |
| ATS 3+ at close | 150–188, 44.4% (±5.3) | 119–145, 45.1% (±6.0) |
| ATS 5+ at open | 102–96, 51.5% (±7.0) | 75–77, 49.3% (±7.9) |
| ATS 5+ at close | 85–114, 42.7% (±6.9) | 61–88, 40.9% (±7.9) |
| O/U 3+ at open / close | 50.8% / 47.7% | 51.7% / 49.2% |
| CLV 3+ | 65.0%, +0.77 pts (n=326) | 66.1%, +0.78 pts (n=257) |

FBS vs FBS, ATS 3+ by month (at open / at close):

| Month | n (at open) | At open | At close |
|---|---|---|---|
| August (week 0–1) | 3 | 1–2 | 2–2 (n=4) |
| September | 116 | 52.6% | 46.0% |
| October | 137 | 52.6% | 45.8% |
| November | 26 | 42.3% | 37.0% |

**Reading it:** the market moves toward us, but only part of the way. A gap still there at kickoff loses, and
5+ gaps are worst, usually because of news the model doesn't have.

**Fading the model** (betting the other side) at close: 49.2% over 2018–25 (n=3,149), so it loses money. Only
2026 looks better (55.6%, ±5.2), and 2026 is used up. Not a strategy.

**Live record (`pick_log`, from 2026-11-12):** Plays 0–1 (USF +4 vs Memphis, Nov 12).

**Hypothesis (untested): more injury news at the close.** 3+ gaps at the close went 44.4% ± 5.3, so the upper
bound is below 50%.
- **Possible reason:** the Big Ten went to 4 availability reports a week this season, joining the SEC (since
  2024) and the ACC and Big 12 (since 2025). More official injury news reaches closing lines, and it's news we
  don't have.
- **Test (0 calls, all data cached):** split games into conference games where that conference publishes reports
  that season vs. all others (non-conference and G5).
- **What to compare:** (a) how much the close improves on the open, |result − open| − |result − close|;
  (b) slope at the close; (c) ATS 3+ at the close.
- **Cleanest version:** difference-in-differences. Compare the SEC from 2023 (before reports) to 2024 (after),
  against other conferences over the same years. Then repeat for the ACC and Big 12 from 2024 to 2025.
- **Expected n:** a few hundred conference games per conference per season, so ±5–7 pts per cell. Pool the
  conferences.

**Totals note.** The 2026 total bias is +2.08, about the same as 2023 (+2.04). The market was also low both years
(+1.07, +1.28), so scoring ran above everyone's expectations, with ours about 1 pt further off. Round 2 already
rejected a current-season bias correction, and nothing new has turned up. No new test.

---

## 4. Tests in order

| # | Date | Idea | Result | Key numbers |
|---|---|---|---|---|
| R1 | 11-11 | QB change from box scores, two variants | **Rejected** | Spread miss stayed 12.87, ~12.66–12.70 in 1,481 QB-change games (market 12.23). Useful only for suggested override sizes: about 1 pt plus ~3.7 pts per +1.0 team pass EPA lost. |
| R1 | 11-11 | Weather (Open-Meteo, 5,843 games) | **Not added**; forecast flag on page | Total miss 13.006 → 12.996. Extremes have small samples: gusts 30+ (n=205) under 57.8%; rain 0.1–0.3 in (n=183) under 55.5%. |
| v4 | 11-12 | Recency weighting, half-life 4 weeks | **Adopted** | Spread 12.88 → 12.87, ATS 3+ open 52.3%, CLV 61% (7 variants; gradient boosting worse in all). |
| R2 | 11-12 | Weight recent seasons in the points model | **Rejected** | Slightly more accurate, but ATS at open and CLV worse. |
| R2 | 11-12 | Current-season bias correction | **Rejected** | No ATS gain, CLV down, total miss worse. |
| R3 | 11-12 | Last season's SP+ as a faded prior | **Rejected** | Spread 12.860 → 12.841, total 13.111 → 13.044, but ATS open 51.9 → 50.0, CLV 61.3 → 60.0, worse in 4 of 6 seasons. |
| R3 | 11-12 | Transfer portal | **Rejected** | ~0.1 pt per SD, CLV flat or down: noise. |
| R3 | 11-12 | Schedule spots (bye, short week, travel) | **Rejected** | Short week ≈ −3.9 pts, but ATS and CLV worse (already priced in). |
| R4 | 11-12 | Drive metrics (finishing drives, field position) | **Rejected** | Spread 12.860 → 12.847, CLV 61.3 → 61.8, ATS open flat (51.9), down in 4 of 6 seasons. |
| R5/v5 | 11-12 | Mid-season head-coach change | **Adopted for accuracy** | Spread 12.870 → 12.859, ATS open 52.3 → 52.4%, CLV 61.2 → 61.1%. Affected 3+ picks 55.1 → 57.3% (n≈105). Learned effect ≈ −4 pts margin. Regular season only. |
| Rev | 11-12 | Outside review (0 calls) | Findings | Our miss SD 16.3 vs market 15.5. Gaps 3+ at close, 2021–25: 50.3% (n≈2,228), **−4.0% ROI at −110** (earlier "−2.9%" was the ROI of the 2018–25 rate, 50.8%). Bowls 53.6% (n=97); CFP 46% (n=13). Key numbers: 3 = 9.4%, 7 = 7.9% of margins (2021–25 FBS-involved games: 10.1% and 8.3%). |
| T1 | 11-12 | Weeknight MAC/SBC/C-USA, 3+ at open | **Kept as a hypothesis** (tag and track) | Discovery 2021–25: 74–44, 62.7% ± 8.7 (54.0–71.4). Holdout 2026: 11–9, 55.0% ± 21.8 (33–77). Too small to confirm or reject. The pooled 61.6% isn't evidence: discovery games can't confirm their own finding, and the discovery rate is inflated because it was the best of several cuts. |
| T1 | 11-12 | FCS opponents | **Rejected** | 2021–25 131–95, 2026 37–45 (45.1%). |
| T2 | 11-12 | Weight last season's games by returning production | **Rejected** | Weeks 0–5 miss moved ≤ 0.006; ATS 52.29–52.51%; not lower in only 2 of 5 seasons. Test 3 was skipped because its precondition failed. |
| T4 | 11-13 | Coach career record vs our line (K=100) | **Rejected** | ATS 52.40 → 52.86% (n=2,079), but at or above baseline in only 3 of 5 seasons (+0.7/−0.9/−0.4/+0.4/+2.3). CLV 61.1 → 61.8. Spread miss 12.77 → 12.70, better in all 5 seasons. |
| T4 | 11-13 | Team vs same opponent (K=5) | **Rejected** | 52.43%, 2 of 5 seasons, CLV −1.7, miss worse. |
| T4 | 11-13 | Coach vs same opposing coach (K=5) | **Rejected** | 51.93%. |
| T5 | 11-13 | Fumble-recovery luck (play-by-play) | **Rejected** | ATS 52.43 → 52.25%, 1 of 5 seasons, CLV 61.2 → 60.8, miss 12.83 unchanged. Coefficients tiny and wrong-signed. |
| T6-A | 11-13 | Combined: v5 + coach career + drive metrics (ppo, opp_rate, start_ytg); ridge α=1, Rule B | **Passed Rule B; adoption decision pending** | Δslope at open +0.044 ± 0.021 (2.12 SE); slope 0.104 → 0.148. ATS 3+ open 52.41 → 53.38% (n=2,132, ±2.1). CLV 61.14 → 61.55%, pts 0.615 → 0.610 (paired SE 0.028). Spread miss 12.826 → 12.737, total 12.971 → 12.936. Δslope negative only in 2023. |
| T6-B | 11-13 | Leave-one-out (diagnostic) | Info | Coach career carries it: +0.038 ± 0.019 (2.0 SE); without it ATS 3+ open 51.89%. Drive groups add nothing: ppo −0.002 ± 0.002, opp_rate −0.006 ± 0.004, start_ytg +0.001 ± 0.003. |
| T6-C | 11-13 | Selection on 2021–23 (drops all 3 drive groups) → v5 + coach career, confirmed once on 2024–25 at 1.96 SE | **Failed** | Δslope +0.059 ± 0.033 = 1.80 SE (bar 1.96); ATS 3+ open 53.11 vs 52.98% (n=883, ±3.3); spread miss 12.562 vs 12.620. |
| T7 | 11-13 | Weather for totals: forecasts in the test season, observed weather in training; judged at the close | **Rejected** | Total slope at close Δ +0.014 ± 0.015 (0.97 SE). O/U 3+ at close 49.98 vs 50.02% (n≈2,110). Total miss 12.965 vs 12.971. Spread no-harm check also failed, by a trivial amount (−0.0006 ± 0.0003). Learned effects: rain −2.5 pts per team per inch; wind −0.14 per mph. |
| C | 11-16 | Per-metric ridge shrinkage (alphas from 2017–19 next-game error: EPA 2, SR 2, explosiveness 8, pass/rush EPA 4, plays 4, points 2) | **Rejected** | Bovada open 2021–25 (n=4,169): Δslope −0.002 ± 0.007 (−0.36 SE; bar 2.24). ATS 3+ 52.41 → 52.42%. CLV pts 0.562 → 0.508 (−3.5 paired SE). Spread MAE 12.826 → 12.891, worse in all 5 seasons. Weeks-played 5+ Δslope −0.006. Ratings predict next-game metrics 1–9% better, but the points model gets worse. |
| F | 11-16 | DraftKings lookahead: v5 with ratings one week staler, at the DK open 2023–25 | **Supported** (tag and track in 2027; no betting on this alone) | n=2,150. Slope +0.175 ± 0.063 (2.77 SE; bar 2.24); by season +0.15/+0.28/+0.09. Bovada Sunday open moved toward us by +0.73 ± 0.09 pts on 3+ gaps (n=1,124). Info: ATS 3+ at the DK open 53.5% (604–525, ±2.9) vs 55.4% for normal v5, whose slope +0.225 is inflated by lookahead. Caveat: some DK opens are older than one week, which flatters this. |
| P1-T1 | 11-17 | Full matchup rows (college port of nfl-v3), Rule C at 1.96 | **Passed** → 2027 candidate | Δ line-move slope +0.0084 ± 0.0031 (2.72 SE), +all 5 seasons; result slope +0.009 ± 0.018; close slope +0.001; MAE 12.826 → 12.803; CLV 0.562 → 0.609; dogs 72 → 61% |
| P1-T4 | 11-17 | 8 cached advanced stats (line yards, stuff rate, power, 2nd-level, open-field, down splits), Rule C at 1.96 | **Rejected** (2027 hypothesis H-T4) | Δ line-move −0.0031 ± 0.0021; slope left at close +0.038 ± 0.010 (fails guard); result slope +0.034 ± 0.010; ATS 52.41 → 53.22% |
| T5a | 11-18 | Special-teams EPA (play-by-play) as a rated metric, accuracy rule | **Rejected** | MAE 12.826 → 12.812 (4 of 5); CLV points −0.029 ± 0.012 (−2.4 SE); line-move −3.2 SE |
| T-OCDC | 11-18 | New offensive / defensive coordinator (Wikipedia infobox), faded prior, accuracy rule | **Passed** (small) → frozen 2027 candidate | MAE 12.826 → 12.820 (4 of 5); weeks 0–4 12.900 → 12.883; totals better 5 of 5; betting flat |
| T5b | 11-18 | Six metrics from play-by-play with our market-free WP garbage-time cut, accuracy rule | **Rejected** | MAE 12.826 → 12.876 (0 of 5); CLV points −2.5 SE |
| T2(b) | 11-18 | State-space (Kalman) ratings for all 7 metrics, accuracy rule | **Rejected** (2027 hypothesis H-T2b) | MAE 12.826 → 12.732 (5 of 5); totals 12.969 → 12.895; ATS 3+ open 52.41 → 50.92% (−1.5 pp); CLV % −1.6 pp |
| B1-spreads | 11-18 | Our gap vs a closing-line benchmark (B1) in the line-move regression, bar 2.24 | **Supported** (weak benchmark) | a +0.107 ± 0.022 (+4.8 SE); B1 moves away from itself (−0.11); B1 MAE 13.8 |
| B1-totals | 11-18 | Same for totals, bar 2.24 | **Supported** → H-TOT registered | a +0.105 ± 0.012 (+8.7 SE); b +0.055 (4.0 SE); B1's gap predicts results +0.31 ± 0.07 (info) |
| EARLY-1 | 11-18 | Calibration multipliers (weeks 0–4 / 5–9 / 10+) on v5 + T1 + T-OCDC, bar 2.24 | **Rejected** (no-harm) | CE −0.0078 ± 0.0021 (+3.7 SE) but line-move −1.3 SE, CLV points −2.1 SE; MAE 12.800 → 12.786 |
| SEL-v0 | 11-18 | Bet-selection layer v0 vs gap-only, fit 2021–23, judged 2024–25, bar 2.24 | **Failed** | Δr +0.025 ± 0.037 (+0.7 SE); out-of-sample r 0.033 vs 0.007 |
| 5A | 12-07 | Coach career as a learned feature, one-shot 2026 holdout at the Bovada open, bar 2.24 | **Consistent** (track in 2027 frozen; not adopted; v6-cc registered 2026-12-07) | n 888; Δslope +0.0206 ± 0.0470 (+0.44 SE); MAE 12.605 → 12.507; ATS 3+ 48.32 → 50.90%; CLV pts Δ +0.000 (+0.01 SE) |
| C-CENS S1 | 12-07 | Arscott censoring rule (over when biasTotals > 1.00) at the CFBD mean close, 2018–25, bar 2.54 | **Supported** → Stage 2 in 2027 (paper, never bet) | 304–241 (55.8% ± 4.2, n 545), z +2.70; above 50% every season; without 2020 z +2.48 |
| H-G5 | 12-07 | v5 at the Bovada open: non-power vs non-power minus power vs power, M1 spreads / M2 totals, 1.96 each | **Not supported** (dropped) | M1 d −3.3 pts (−1.27 SE), M2 −2.5 (−0.98 SE): power games did better |
| H-OVER | 12-07 | Close crosses v5's number → our side at the Bovada close, 1.645 + 4 of 5 seasons | **Not supported** (dropped) | 229–221 (50.9%, n 450), −0.62 SE; 2 of 5 seasons |
| H-LATE-OVER | 12-07 | Over at the Bovada open when v5 total is 3+ above it, 1.645 + 4 of 5 | **Not supported** (dropped) | 347–343 (50.3%, n 690), −0.98 SE; 3 of 5 seasons |
| H-AVAIL | 12-07 | Availability reports (DiD): T1 bigger open → close moves, T2 weaker v5 slope at the close, t(76) 1.992 each | **Not supported** (dropped) | T1 +0.264 ± 0.137 (z 1.92); T2 −0.154 ± 0.331 (z −0.47) |
| T-TOP | 12-07 | Prior possession share (own + opponent) as v5 points-model features, accuracy rule | **Fail** (don't retry) | MAE 12.826 → 12.854 (2 of 5); Δ result slope −4.70 SE |
| T-SPOT | 12-07 | NFL short week / off bye / body clock in nfl-v3, NFL accuracy rule | **Fail** | MAE 10.083 → 10.096 (0 of 5); total 10.540 → 10.569 |
| T-CPOE | 12-07 | NFL QB CPOE adjustment beside qb_adj, NFL accuracy rule | **Fail** | MAE 10.083 → 10.100 (2 of 5); total 10.540 → 10.546; previous-game starter also fails |
| H-P4LEAN | 12-07 | v5 Pass leans (gap < 3), P4 vs P4 minus every other game, at the Bovada close, 1.96 + open sign | **Not supported** (dropped) | d −1.0 pts (−0.44 SE); open +1.4; flipped P4 leans 46.9% (n 192) |
| Pace Stage A | 12-07 | v6 + neutral_pace (drive seconds per play, one-score) rated, totals accuracy rule (plan-2027 §10.2) | **Fail** (don't retry) | total MAE 12.848 → 12.809 but 2 of 5 seasons; totals line-move +7.47 SE; O/U 3+ open +1.05 pp |
| N-TOP | 12-07 | NFL prior possession share (T-TOP's design) in nfl-v3, NFL accuracy rule | **Fail** | MAE 10.083 → 10.103 (1 of 5); slope −1.66 SE; total worse |
| N-LUCK | 12-07 | NFL Test L: Monday line move on last week's luck difference, t(116) 2.271 | **Not supported** (dropped) | move slope +0.0006 ± 0.0038 (+0.15 SE); result +1.06 SE |
| N-COACH | 12-07 | NFL mid-season coach change in nfl-v3 (file + 5 hand corrections), NFL accuracy rule | **Fail** | MAE 10.083 → 10.094 (2 of 5); total worse; nfl-v3 bias after changes −0.02 (none to fix) |

### H-T4: cached-stats batch as a 2027 hypothesis (pre-registered 2026-11-17, before any 2027 game)
- **Why:** P1-T4 failed Rule C because its gain appeared at the close as much as at the open (result slope +0.034 ± 0.010,
  slope left at the close +0.038 ± 0.010). Either the market never prices these stats, or it was a fit to 2021–25.
  Only new seasons can tell.
- **Models, frozen before 2027 week 0:** the frozen 2027 model (whatever is frozen: v5 + T1, plus coach career if 5A
  is confirmed) and the same model + the P1-T4 batch (8 metrics, off_ and oppdef_, exactly as run on 2026-11-17).
  Both trained on 2017–2026. Paper only; the T4 version never drives a pick.
- **Games:** 2027 FBS-involved games with a Bovada open and close.
- **Supported** if the paired Δ result slope at the **close** (median close of books) is ≥ 1.96 paired SE
  **Amended 2026-11-19 (user, before any 2027 game): bar 2.39 instead of 1.96.** See "2027 college family" below.
  **Amended 2026-11-27 (user, before any 2027 game): bar 2.54 (college family of 9).** See "2027 college family" below.
  (season-week bootstrap, 2,000). Reported beside it: Δ line-move slope, Δ result slope at the open, ATS 3+ at the open.
- **Then:** supported → a candidate for 2028 under the accuracy rule plus this result; not supported → dropped for good.
- One judged run, after the 2027 regular season.

### H-T2b: state-space ratings as a 2027 hypothesis (pre-registered 2026-11-18, before any 2027 game)
  **Amended 2026-11-19 (user, before any 2027 game): condition 1 becomes paired ΔMAE (frozen − H-T2b) ≥ 1 SE (season-week bootstrap), not just "better".** See "2027 college family" below.
- **Why:** T2(b) was the most accurate model tested (spread MAE −0.094, 5 of 5 seasons; totals −0.074; every metric
  predicted better one step ahead) but failed two fixed betting bars (ATS 3+ at the open −1.5 pp, CLV % −1.6 pp) while
  the continuous betting measures were inside noise (Δ result slope at the open −0.4 SE, CLV points −0.4 SE). Either
  the better ratings really give back edge, or the drop was noise. 2021–25 is used up for this question; only new
  seasons can tell.
- **Models, frozen before 2027 week 0:** the frozen 2027 model (v5 + T1 + T-OCDC, plus coach career if 5A is
  confirmed) and the same model with all 7 metrics' ratings from the state-space filter, with **exactly the T2(b)
  parameters chosen on 2026-11-18** (no re-tuning): epa/play, success, points q 0.005 p₀ 0.15 ρ 0.8; explosiveness
  q 0.001 p₀ 0.05 ρ 0.6; pass q 0.001 p₀ 0.15 ρ 0.6; rush q 0.005 p₀ 0.05 ρ 0.8; plays q 0.005 p₀ 0.05 ρ 0.6.
  Both trained on 2017–2026, points model refit as usual. Paper only: the H-T2b version never drives a pick.
- **Games:** 2027 FBS-involved games with a Bovada open and close (n ≈ 850; about 350 3+ picks, so ATS ±5 pp).
- **Supported** if all hold, against the frozen model on the same games:
  1. spread MAE better (all 2027 games with a closing line);
  2. paired Δ result slope at the Bovada open ≥ −1 paired SE (season-week bootstrap, 2,000);
  3. paired Δ line-move slope (Bovada open → median close) ≥ −1 paired SE.
  The continuous measures replace T2(b)'s fixed ATS / CLV % bars because one season can't resolve a 1 pp difference;
  ATS 3+ at the open, CLV % and CLV points are reported beside them, not judged.
- **Then:** supported → a candidate for the 2028 model under the accuracy rule plus this result (combined with
  2021–25 for the record, never instead of it); not supported → dropped for good.
- One judged run, after the 2027 regular season.

### H-AVG: average of v6 and v6-ht2b as a 2027 hypothesis (pre-registered 2026-11-18, before any 2027 game, approved by the user)
  **Amended 2026-11-19 (user, before any 2027 game): "spread MAE better" becomes paired ΔMAE ≥ 1 SE, as H-T2b.** See "2027 college family" below.
- **Why:** the frozen model and the state-space version make different errors (T2(b) is more accurate but agrees with
  the market more). A simple average may keep most of the accuracy and most of the disagreement. Registered before
  any average was computed on any season.
- **Line:** for every 2027 game, the plain average of `v6`'s and `v6-ht2b`'s spread (and total), both stored daily in
  2027 (plan-2027.md section 4). No weights tuned, nothing else built.
- **Games:** 2027 FBS-involved games with a Bovada open and close.
- **Supported** if all hold, against `v6` on the same games: spread MAE better; Δ result slope at the Bovada open
  ≥ −1 paired SE; Δ line-move slope (Bovada open → median close) ≥ −1 paired SE (season-week bootstrap, 2,000).
  Reported: Δ line-move slope, ATS 3+ at the open, CLV % (both definitions), CLV points.
- **Then:** supported → a candidate for 2028 beside H-T2b's result; not supported → dropped. Paper only.
- One judged run, after the 2027 regular season. The 2021–25 average of v5 and the saved T2(b) rows is reported
  in `docs/plan-2026-11-18.md` as information only, computed after this registration.

### v6-cc: coach career as a 2027 paper candidate (registered and approved by the user 2026-12-07, after 5A, before any 2027 game)
**Status: registered. Written and approved before any 2027 game; not to be loosened after seeing 2027 results.**
- **Why:** 5A (run once 2026-12-07) came back **Consistent**: on 888 games of 2026, coach career lowered spread MAE
  12.605 → 12.507 and passed every side check, but its Δ result slope at the Bovada open was only +0.44 SE (bar 2.24),
  because the holdout had about half the power assumed. The accuracy gain repeats what the 2021–25 backtest showed
  (better in all 5 seasons, Test 4 / Test 6); the betting signal is unresolved. One more season can test the accuracy
  claim; the betting claim needs several (review 2026-11-29, finding 10: result slope needs about 7 seasons).
- **What this rule decides:** whether coach career joins the 2028 champion (an adoption decision, judged on accuracy
  plus no-harm, 2027 alone), and separately whether it carries betting information (judged pooled 2027–29 under §11.4).
  The two parts are independent: adoption doesn't wait for the edge part, and the edge part doesn't need adoption.

**Model (frozen before 2027 week 0, git-tagged with the other paper models; §11.4)**
- `v6-cc` = the frozen `v6` (v5 + T1 + T-OCDC) plus two columns, `coach_career` and `opp_coach_career`, built exactly
  as `cfb/all_features.add_coach_columns` builds them today: the head coach's summed team residuals vs stored `v5` in
  seasons before the predicted one / (games + K), **K = 100**, 2020 left out, 0 with no history; the coach is found by
  `coach_of_games()` (CFBD `/coaches`, mid-season changes from confirmed `coach_changes` rows).
- **Same points model as v6** (LinearRegression on v6's columns + the two), trained on the same seasons as v6
  (2017–2026), refit like v6. 5A used Ridge α = 1 on standardized features (Test 6's setup); with ~15,000 training rows
  that is practically OLS (Test 6 reproduced stored v5 to 0.004 pts), so this keeps v6-cc a one-change comparison with v6.
- **Residual window:** for 2027 the values come from v5's 2018–2026 residuals (2026 = v5's live predictions), fixed for
  the whole season (only seasons *before* the predicted one count, so nothing updates mid-season).
- Paper only: daily `paper_predictions` row; v6-cc never drives a pick, a tier or a bet in 2027. Overrides apply to no
  model in the comparison.

**Games:** 2027 FBS-involved games with a Bovada open and a closing line, through the regular season (same set as
H-T2b / H-AVG). Expected n ≈ 850.

**Part 1, adoption (judged once, after the 2027 regular season; uses no family α).** Against `v6` on the same games,
season-week cluster bootstrap (2,000) for every SE:
1. **Accuracy:** paired ΔMAE (v6 − v6-cc) on the spread ≥ **1 paired SE** (v6-cc more accurate; same form as H-T2b /
   H-AVG).
2. **No harm, line move:** paired Δ line-move slope (Bovada open → median close) ≥ **−1 paired SE**.
3. **No harm, result at the open:** paired Δ result slope at the Bovada open ≥ **−1 paired SE**.
4. **No harm, totals:** paired ΔMAE on the total ≥ **−1 paired SE** (coach career moves totals only through the two
   teams' points; this guards against a side effect).
- **All four hold → supported:** coach career goes into the 2028 champion candidate (checked together with anything
  else adopted, under the August no-harm check, `freeze_check`). **Any fails → not adopted;** the columns stay a paper
  model only if Part 2 is still open, otherwise dropped.
- Reported beside it, not judged: ATS 3+ at the Bovada open and at the bettable open, CLV % (both definitions), CLV
  points, MAE in the 1,500-odd team-games with a coach who has 2+ seasons of history vs the rest, by month.
- **Power (rough):** the 2021–25 backtest gain was about −0.07 pts a season, and 5A's −0.10 on 2026. If the paired SE
  for one season is 0.03–0.05 (not yet measured; it can't be computed without running the comparison), a real −0.07
  clears 1 SE most of the time. A wrong estimate here changes nothing in the rule.

**Part 2, betting information (§11.4, the college family's reserved v6-cc slot, α = 0.00554).**
- **Measure:** paired Δ result slope at the Bovada open (v6-cc − v6), season-week cluster bootstrap (2,000), the slope
  being (result − Bovada open) on (our line − Bovada open) over all games.
- **Interim, after 2027:** supported if Δ ≥ the t(G − 1) quantile at α 0.0005 (§11.4 Haybittle–Peto; §11.5) times its SE.
  Otherwise "not yet supported; stays on paper".
- **Final, after 2029, on 2027–29 pooled:** supported if Δ ≥ the t(G − 1) quantile at α 0.00504 times its SE. Not
  supported → coach career carries no shown betting information (it may still be in the champion through Part 1).
- **Supported → it counts as edge evidence** (a bet-selection input may be registered for the following season); it
  never changes Part 1's decision.
- This fills the reserved slot: the college family stays at 9, bar 2.54 (§ "2027 college family"); nothing else moves.

**Known limits, accepted before approval**
- Interim coaches entered by hand carry names like "Jane Doe (interim)", which never match a CFBD name, so their games
  get coach_career 0. A handful of games a season.
- A coach who changes schools keeps his record (the career follows the person, as in Test 4); a first-year head coach
  has 0.
- 2026's residuals mix v5's backtest-era code with its live runs; v5 was frozen through 2026, so they are the same model.

**Decisions (user, 2026-12-07, at approval):** Part 1 accuracy bar 1 SE; totals no-harm check (4) kept; points model
LinearRegression like v6 (not Ridge). **To build before week 0:** `v6-cc` in `model.VERSION_FEATURES` + its row builder
(the coach columns from `all_features`), a daily paper run, and the two measures in `report_2027.py`.

### H-TOT: totals Play tier as a 2027 paper hypothesis (pre-registered 2026-11-18, before any 2027 game; registered because B1-totals was supported, plan-2026-11-18.md)
  **Amended 2026-11-19 (user, before any 2027 game): main test bar 2.39 instead of 1.645 (now one family with the other college items).** See "2027 college family" below.
  **Amended 2026-11-27 (user, before any 2027 game): bar 2.54 (college family of 9).** See "2027 college family" below.
- **Pick:** over or under when |our total − the bettable open total| ≥ `total_gap` (3.0 unless changed before the freeze
  with a logged reason), at the spreads' bet time (first snapshot with 4+ books, 8+ hours after both teams' previous
  kickoff; `pick_results` 'first').
- **Number and price: the bettable open** (best number, then best price, among the bettable books in the bet-time snapshot;
  the Nov 17 rule), from `odds_snapshots`. `pick_log`'s best-anywhere number and price are reported beside it, never judged.
- **Grading:** win / loss / push against the bettable number; units at the bettable price.
- **Judged once, after the 2027 regular season,** paper only, never bet in 2027. **Main test:** totals line-move slope
  (bet-time snapshot median → last pre-kickoff median of our books, regressed on our total − the bettable open total)
  ≥ 1.645 SE above zero (one 2027 test, its own family). **Sanity check, not the main test:** O/U win rate ≥ 50% at the
  bettable number. Reported: ROI at bettable and at best-anywhere prices, overs and unders separately, calibration.
- **Then:** supported → totals become a candidate for real bets in 2028 under rule 5C; not supported → totals stay info.

### H-TOT-B1: B1-total's gap predicts total results at the bettable open, as a 2027 paper hypothesis (pre-registered 2026-11-18, before any 2027 game)
  **Amended 2026-11-19 (user, before any 2027 game): bar 2.39 instead of 1.96.** See "2027 college family" below.
  **Amended 2026-11-27 (user, before any 2027 game): bar 2.54 (college family of 9).** See "2027 college family" below.
- **Why:** in the B1 run (plan-2026-11-18.md), B1-total's own gap predicted results: (result − open) on (B1 − open) =
  +0.312 ± 0.069 with our gap in the regression, positive in all 5 seasons (+0.55 / +0.24 / +0.11 / +0.51 / +0.23),
  while our total's gap did not (+0.050 ± 0.062). Found as a reported item, not tested: hindsight on 2021–25, so only
  2027 can judge it. A market-only signal: a candidate input for a future totals selection layer, never a rating-model
  input.
- **B1-total, frozen as run on 2026-11-18:** close_total = T_home + T_away + c, ridge α = 1, fit on earlier closing totals
  (median of the CFBD books, Bovada where the median is missing; FBS-involved games), weighted as v5's ratings
  (half-life 4 weeks of weeks played; last season at 0.5^(8/4) fading to 0 over 6 weeks), games before the week block's
  first kickoff only. Computed daily in 2027 with the other paper models (plan-2027.md section 4).
- **Games and line:** 2027 FBS-involved games with a bettable open total at bet time (first snapshot with 4+ books,
  8+ hours after both teams' previous kickoff).
- **Test (one judged run, after the 2027 regular season):** (actual total − bettable open total) = a·(B1-total −
  bettable open total) + c. **Supported if a ≥ 1.96 × its season-week bootstrap SE (2,000) above zero.** (1.96 rather
  than 1.645 because it is a second 2027 totals test beside H-TOT, which keeps its registered 1.645.)
- **Reported, not judged:** a with our total's gap also in the regression; O/U at the bettable open on B1's 3+ gaps, with
  ROI at bettable prices; by month; B1-total's line move (bet-time median → last pre-kickoff median).
- **Then:** supported → a candidate input for a totals selection layer, registered for 2028; not supported → dropped.
  Paper only: no 2027 bets or changes.

### 2027 college family (amended 2026-11-19 by the user, before any 2027 game; plan-2027.md section 8)
**Amended again 2026-11-29 (§11.4–11.6):** H-T4, H-TOT-B1, C-WX (and v6-cc's result-slope part) judged over 2027–29
with an interim look; t(G − 1) critical values for week-clustered tests; the 5.0% family error statement corrected to
about 15–27%.
- **Judged college items, one family:** H-T4, H-T2b, H-AVG, H-TOT, H-TOT-B1, v6-pts = 6 → one-sided Bonferroni 5%
  bar **2.39** for every "≥ k SE" test (7 → 2.45 if v6-cc is added after 5A). H-T2b and H-AVG are accuracy rules: their
  MAE condition is now paired ΔMAE ≥ 1 SE (their no-harm checks stay at ≥ −1 SE). Replaces the bars each registration
  carried (1.96 / 1.645); allowed because none has seen a 2027 game.
- **v6-pts, the floor (registered 2026-11-19):** v6's non-rating columns (home, FCS, coach change, preseason inputs,
  new coordinators) plus only the points ratings (`off_`, `oppdef_`, `def_`, `oppoff_` points), same points model,
  daily paper model. **Supported** (v6 beats the floor) if paired ΔMAE (v6-pts − v6) ≥ 2.39 SE (2.54 from 2026-11-27) on all 2027 games with a
  closing line, season-week bootstrap 2,000. Power: the two lines differ by ~1.9 pts on average (2026 dry run), so the
  one-season SE is ≈ 0.08; it detects a floor about 0.2 pts or more worse. Not supported → the per-play metrics aren't
  shown to earn their place live: review before 2028 (no automatic change).
- **Reported only, no decision:** v6-noT1 (v5 + T-OCDC: T1's live contribution), EARLY-1 (v6 × bucket multipliers fixed at
  the freeze from the v6 backtest 2018–25, 2020 out), v5. v6-hl3 dropped (undetectable even over two seasons).
- **Amended 2026-11-27 (user, before any 2027 game; literature shortlist, plan-2027.md section 9):** the family adds
  **C-WX** and **C-CENS Stage 1** (registered below) and keeps a slot for **v6-cc** (5A, Dec 7) = **9 → bar 2.54** for
  every "≥ k SE" test: H-T4, H-TOT, H-TOT-B1, v6-pts, C-WX, C-CENS Stage 1 and v6-cc Part 2 (registered 2026-12-07). The bar stays
  2.54 if v6-cc is not added (it is never lowered after this date). H-T2b and H-AVG keep their accuracy conditions
  (paired ΔMAE ≥ 1 SE, no-harm checks ≥ −1 SE). Family-wise error: 9 × Φ(−2.54) = 5.0%; keeping the six at 2.39 would
  have made it 6.3%. Allowed because no item has seen a 2027 game and C-CENS Stage 1 hasn't been run.

### Totals "agree" tag, reported only (registered 2026-11-18, before any 2027 game; not judged, not in any count)
- **Tag:** a 2027 totals pick (H-TOT's picks) is "agree" when our total and B1-total (frozen, as in H-TOT-B1) are on the
  same side of the bettable open total at bet time, "disagree" when on opposite sides; games where B1-total sits
  exactly on the number are left untagged.
- **Shown beside H-TOT and H-TOT-B1 after the 2027 season:** O/U record and ROI at the bettable number and price, for
  agree and disagree separately, with n and 95% intervals; line move (bet-time median → last pre-kickoff median) for
  each. Nothing is decided by it.

### H-LEAN: Pass-tier leans, reported only (registered 2026-11-25 by the user, before any 2027 game; not judged, not in any count)
- **Why it's written down:** in 2026 v5's Late Pass leans went 50–38 (56.8%, ±10.3 at 95%, +8.20 units, 3 weeks of
  games, Nov 12–24) while the same games' Early leans went 44–47 (48.4%, −6.44). Most of the Late gain came from 20 games
  whose lean flipped between Early and Late because the line moved past our number (Late 14–6, Early 6–14); same-side
  games went 32–27. The backtest Pass rate at the Bovada open is 51.0% (n = 1,999, 2021–25), and 2–3 point gaps went 49%.
  Found by looking at the Results page (hindsight, the best of ~10 cells), so 2026 can't confirm it and isn't used as a
  holdout.
- **Lean:** a game whose spread pick is tier Pass (gap under `play_gap`), graded on the side of the market our line is on
  (`pick_results.side`, as the Results page does). Games where our line equals the number have no lean and are left out.
- **Reported after the 2027 regular season, frozen v6 (bowls reported separately):**
  1. Early (bet time, `pick_results` 'first'): the one that counts if this ever becomes a bet. Record, units, n and 95%
     interval at the bettable number and price (`pick_results_bettable`), best-anywhere beside it.
  2. Late (last save before kickoff, 'last'), same measures.
  3. Late split by **flipped** (Early lean on the other side: the line moved past our number between bet time and the
     last save) vs **same side**, each with n and 95% interval.
  4. Compared with break-even at the median bettable price and with the backtest Pass rate at the open (51.0%).
- **Nothing is decided by it.** At most, an Early lean record clearly above break-even (95% interval above it) would be
  a reason to pre-register a judged 2028 test, with its own bar, before any 2028 game. Leans are never bet in 2027.
- **To build before week 0:** add the four measures to `cfb/report_2027.py` (read-only; user types it). The data is
  already logged: every Pass pick is saved in `pick_log`.

### H-P4LEAN: Pass leans in Power 4 vs Power 4 games (candidate 2026-11-29; rule written and approved by the user 2026-12-07; run 2026-12-07: NOT SUPPORTED)
**RESULT (run once 2026-12-07, `research/dec7/h_p4lean.py`, log `h_p4lean-2026-12-07.log`): NOT SUPPORTED → dropped, no variants.**
- 4,242 games (P4 1,639, rest 2,603). **At the Bovada close:** P4 454–453 (50.1% ± 3.3, n 907), rest 528–506 (51.1% ± 3.0,
  n 1,034); d = −1.0 pts, SE simple 2.27 / week-cluster 1.99 → simple used; d / SE = −0.44 vs 1.96 → FAIL.
- At the Bovada open: P4 455–431 (51.4%, n 886), rest 507–507 (50.0%, n 1,014); d +1.4 (> 0, the sign check alone passed).
- Reported: rest split P4 vs non-P4 close 51.5% (n 241) / open 54.7%; no P4 close 50.9% (n 793) / open 48.5%. Mean close d
  −0.3. d at the close by season: 2021 +5.7, 2022 −4.6, 2023 −6.0, 2024 +6.1, 2025 −5.0 (no steady sign). **Flipped leans
  (the 2026 story) went the other way:** P4 90–102 (46.9%, n 192), rest 113–100 (53.1%); same side P4 50.9%, rest 50.6%.
  All Pass leans 50.6% at the close and at the open (n 1,941 / 1,900), 1.8 pts below break-even.
- The 2026 split (Late P4 35–20 vs 33–33) is read as noise from the best of many cells. H-LEAN (reported only) is unchanged.

- **Where it came from (hindsight):** the user noticed week 13's Pass leans; split 7 ways, games with a Power 4 team
  went 11–3 and the rest 9–13. Then 2026 to date (weeks 11–13, v5), Power 4 = SEC / Big Ten / Big 12 / ACC / Notre Dame:

  | Pass leans | P4 vs P4 | No P4 team | All |
  |---|---|---|---|
  | Late (last save) | 35–20 (63.6%), +12.4 u | 33–33 (50.0%), −2.5 u | 70–53 (56.9%), +11.6 u |
  | Early (bet time) | 29–27 (51.8%), 0.0 u | 35–33 (51.5%), −1.2 u | 64–61 (51.2%), −2.2 u |

  (P4 vs G5/FCS Pass leans: 3 games.) The difference shows only in the Late leans, the side not bet. Late leans where
  the line moved toward us since the Bovada open went 44–28. A possible reading: in Power 4 markets the move after bet
  time is more informed, so a lean confirmed by it means more; or it is noise (best of many cells, 3 weeks).
- **2026 is used up for this question** (looked at, by week, split and tier). It can't be tested on 2026.
- **Next (only after 2026-12-07, when 2021–25 opens again):** write the rule before running it, then run once on the
  v5 backtest 2021–25: Pass leans (gap < 3) graded at the close (Late analogue) and at the Bovada open (Early analogue),
  P4 vs P4 against the rest, with n, SE and the difference's SE. Draft bar for a 2027 reported item: difference at the
  close ≥ 1.96 SE and same sign at the open. A pass makes it a reported 2027 measure in H-LEAN (Late and Early split by
  P4 vs P4), never a bet; Pass leans aren't bet in 2027 either way.
- **Rule (written 2026-12-07, before any 2021–25 Pass-lean number by group was seen; the user chose the comparison group,
  the Pac-12 treatment and the close).** Today's H-G5 run used the same Power groups but printed only 3+ picks, never
  gaps under 3.
  - **Games:** v5 walk-forward backtest rows (`predictions` v5, `is_backtest`), 2021–25 regular season (conference title
    games and Army–Navy count; bowls and the CFP out), completed, FBS-involved, with the Bovada line used for grading.
  - **Groups:** each season's own conferences from cached CFBD `/games` (as H-G5). Power = SEC, Big Ten, Big 12, ACC every
    season, Pac-12 in 2021–23, Notre Dame. **P4** = both teams Power; **rest** = every other game (one Power team, or
    none, or an FCS team).
  - **Lean:** our side of the line when 0 < |v5 spread − line| < 3 (the Pass tier at the default `play_gap` 3). Gap 0 =
    no lean (left out). Pushes left out. Graded with `spread_outcome` (result vs line, our side).
  - **Late analogue (judged):** line = **Bovada close** (Bovada's `spread` on rows with a Bovada open); the gap is measured
    against it, so the game set is the Pass games at the close. **Early analogue (sign check):** line = Bovada open, gap
    measured against the open (its own Pass set).
  - **Measure:** d = p(P4) − p(rest), win rates of the leans. SE = the larger of the simple two-sample SE
    √(p₁q₁/n₁ + p₂q₂/n₂) and a season-week cluster bootstrap SE (2,000 resamples, seed 2027).
  - **Supported** if d at the Bovada close ≥ 1.96 × SE **and** d at the Bovada open > 0. One test; the bar stays at the
    draft's 1.96 (stricter than the 1-test 1.645 of the per-plan rule).
  - **Reported, not judged:** both groups' records, win %, n, 95% intervals at the close and at the open; the rest split
    into P4 vs non-P4 and no-P4; the mean-of-providers close; by season (d at the close); **flipped** games (lean at the
    Bovada open on the other side from the lean at the Bovada close) vs same side, by group, at the close; Pass leans
    against break-even 52.4%.
  - **Power, stated now:** about 2,000 Pass leans in 2021–25 (backtest Pass at the open n = 1,999), roughly 40% P4 → SE of
    d ≈ 2.3 pts, so it needs d ≈ 4.5 pts. A real difference half the 2026 one (≈ 7 of 13.6 pts) passes about 85% of the
    time; one of 3 pts about 25%.
  - **What a result does (fixed now):** supported → a reported 2027 measure inside H-LEAN (Early and Late, split P4 vs
    rest, frozen v6, bettable number at bet time / last save). Never a bet in 2027; only a later, separately registered
    test could make it one. Not supported → dropped; no variants (other gap cut-offs, books, group definitions, seasons,
    totals).
  - **When:** once, after the user approves this text. Script `research/dec7/h_p4lean.py` (`--count` first: group and
    lean counts only).

### H-G5: does v5 beat the open more often outside the Power conferences? (pre-registered 2026-12-01, approved by the user as written; run 2026-12-07: NOT SUPPORTED)
**RESULT (run once 2026-12-07, `research/dec7/h_g5.py`, log `h_g5-2026-12-07.log`): NOT SUPPORTED (both) → dropped, no variants.**
- 4,242 regular-season games with v5 (0 without season conferences); groups A 1,639 / C 1,585 / B 742 / other 276.
- **M1 spreads:** A 378–331 (53.3% ± 3.7, n 709), C 411–410 (50.1% ± 3.4, n 821); d = C − A = −3.3 pts, SE 2.6,
  −1.27 vs 1.96 → NOT SUPPORTED (wrong direction).
- **M2 totals:** A 389–329 (54.2% ± 3.6, n 718), C 396–371 (51.6% ± 3.5, n 767); d = −2.5 pts, SE 2.6, −0.98 →
  NOT SUPPORTED.
- Reported: B M1 202–167 (54.7%), M2 174–157 (52.6%). At the mean close: A M1 51.9% / M2 52.8%; B 54.0 / 52.1; C 49.2 /
  47.4. CLV pts M1 / M2: A +0.79 / +0.66, B +0.41 / +0.60, C +0.43 / +0.72. Miss vs close (spread / total): A +0.40 /
  +0.39, B +0.99 / +0.60, C +0.77 / +0.58. C without Test 1's 180 weeknight games: M1 48.6%, M2 52.2%. M1 by season A | C:
  2021 52.8 | 49.4, 2022 48.3 | 53.8, 2023 58.6 | 48.9, 2024 56.4 | 53.8, 2025 49.1 | 44.4.

- **Where it came from (hindsight):** the Results page's Power 4 groups (added 2026-12-01). In 2026 weeks 11–13, non-P4 vs
  non-P4 games went Play 15–10 Early / 10–3 Late and totals 21–16 / 19–12, while P4 vs P4 Play went 14–20 / 7–12. These were
  picked as the best of 24 cells (3 groups × 4 categories × Early/Late), so 2026 can't test it and is not used.
  Those 2026 Late figures also include coach-change updates entered after bet time (Nov 18 hand entries, TCU confirmed
  Nov 23; 6 games moved ≈ 4 pts each), which the backtest replay doesn't have.
- **Why it might be real:** Power-conference lines take the most money and the sharpest bettors and get corrected fastest;
  smaller-conference lines take less money and lower limits, so an independent number has more room. The question is
  about the **market**, not about which games are easier to predict (M3 below reports that part).
- **Known bias, stated now:** Test 1's discovery set (weeknight MAC / Sun Belt / C-USA, 3+ at open, 74–44 in 2021–25) sits
  inside group C, so C starts with a subset already seen to do well. R4 reports C without those games.
- **Data (0 CFBD calls, nothing written to the DB):** stored v5 walk-forward backtest rows (`predictions`, `is_backtest`,
  model_version 'v5'), 2021–25, regular season only (conference championships and Army–Navy count as regular; bowls and
  the CFP are excluded, as in rule 5C). Lines: Bovada `spread_open` / `over_under_open` (view 018), the open used since the
  2026-11-16 audit. **Conferences as they were that season**, from the cached raw CFBD `/games` responses in
  `api_responses` (`homeConference` / `awayConference`), never today's `teams.conference`.
- **Groups (per game):**
  - **Power team** = SEC, Big Ten, Big 12, ACC in every season; **Pac-12 in 2021–2023** (a Power 5 conference then; in
    2024–25 its two remaining teams count as non-power); Notre Dame.
  - **A** = both teams power. **C** = neither team power and both teams FBS. **B** = one power team (reported only).
- **Judged measures (2 tests; one-sided Bonferroni at 5% for the family → bar 1.96 SE each):**
  - **M1, spreads:** v5 picks with |our line − Bovada open| ≥ 3, graded at the Bovada open (pushes left out), exactly as
    `OPEN_RESULTS_SQL` grades Play at the open. d = win rate C − win rate A,
    SE = sqrt(pA(1 − pA)/nA + pC(1 − pC)/nC). **Supported if d ≥ 1.96 SE.**
  - **M2, totals:** the same with |our total − Bovada open total| ≥ 3, graded at the Bovada open total. **Supported if
    d ≥ 1.96 SE.**
  - Quote n, win rate and the 95% interval for A and C, and d with its SE, for each.
- **Reported, not judged (nothing is decided by them):**
  - R1: group B on M1 and M2.
  - R2: the same picks graded at the close (mean of providers), the Late analogue; CLV in points (open → close move toward
    us) per group.
  - R3 (the predictability question): spread and total MAE vs the final score, ours and the close's, per group, and our
    MAE minus the close's. "More predictable" = lower MAE for both; "easier to beat" = our MAE closer to the close's.
  - R4: M1 and M2 for C without Test 1's weeknight MAC / Sun Belt / C-USA games.
  - R5: M1 per season, A and C, to see whether one season carries it.
- **What a result does (fixed now):**
  - M1 or M2 supported → it becomes a **reported 2027 measure** (same groups, at the bettable number at bet time, frozen
    v6), tracked in `report_2027.py`. It is not a bet and not in the 2027 judged family; adding it there would need its
    own registration and a re-computed family bar, before 2027 week 0.
  - Neither supported → dropped. No variants (other cut-offs, conference-by-conference splits, other group definitions).
- **When:** once, on or after 2026-12-07, after holdout 5A and C-CENS Stage 1. Script in scratch (`hg5/hg5.py`).
- **Bar (user, 2026-12-01):** two one-sided questions at 1.96 SE each, per the "Pass bar per plan" rule (one-sided
  Bonferroni, 5% family). The direction is fixed: C better than A; a difference the other way is a fail, not a finding.

### H-OVER: when the line moves past our number, take our side at the close (pre-registered 2026-12-01, approved by the user as written; run 2026-12-07: NOT SUPPORTED)
**RESULT (run once 2026-12-07, `research/dec7/h_over.py`, log `h_over-2026-12-07.log`): NOT SUPPORTED → dropped, no variants.**
- 3,955 games, 459 crossing (matches the registration exactly); 9 pushes → n 450.
- Pooled, our side at the Bovada close: 229–221 (50.9% ± 4.6). SE simple 0.0236, week-cluster 0.0243 (used);
  (p − 0.524) / SE = −0.62 vs 1.645 → FAIL.
- By season: 2021 41–27 (60.3%), 2022 40–43 (48.2%), 2023 53–53 (50.0%), 2024 42–39 (51.9%), 2025 53–59 (47.3%): above
  50% in 2 of 5 → FAIL.
- Reported: mean-of-providers close 219–238 (47.9%); open gap < 3 50.4% (n 401), 3+ 55.1% (n 49); close past our
  number < 1 pt 53.7% (n 246), 1+ 47.5% (n 204); mirror (moved toward us, stopped short) 717–695 (50.8%, n 1,412).

- **Where it came from (hindsight):** 2026 weeks 11–13. Of 27 games whose lean flipped between the Early and Late saves,
  21 flipped because the market crossed our (nearly unchanged) number, and the Late lean went 14–7 in those; 5 flipped
  because our number moved (2–2). H-LEAN's registration saw the same thing (flipped 14–6). 2026 is used up for it.
- **Idea:** the market moves toward v5's number (CLV), and sometimes overshoots it. Then the side our number is on at the
  close is the other side from the bet-time pick. If the overshoot is overreaction, that side should win.
- **Question:** when the close crosses v5's number, does taking our side at the close beat 52.4% (break-even at −110)?
  If yes over 2021–25, "bet at the last save before kickoff" (Saturday noon) becomes a strategy to paper-test in 2027.
- **Evidence already on file (stated so the bar isn't set with it unseen):** v5's slope at the close is +0.015 ± 0.037
  (2018–25): at the close our number carries almost no information on average, and 3+ gaps still open at the close won
  50.3% (2021–25). Crossing games are a selected subset (the line moved through us), which is why it is a separate
  question, but the prior expectation is close to 50%.
- **Data (0 CFBD calls, nothing written to the DB):** stored v5 walk-forward backtest (`predictions`, `is_backtest`,
  model_version 'v5'), 2021–25, regular season only (conference championships and Army–Navy count; bowls and the CFP
  out, as in rule 5C). Our number is fixed per game in the replay (no mid-week updates), so only the market moves.
  Lines from view 018: Bovada `spread_open` (open) and Bovada's own close (`open_book_close`), same book at both ends.
- **Crossing game:** our line strictly on one side of the Bovada open and strictly on the other side of the Bovada close,
  i.e. sign(our − open) = −sign(our − close), both non-zero. Any gap at the open counts (Play or Pass tier).
- **Bet:** the side our number is on against the close, graded at the Bovada close at an assumed −110. Pushes left out.
- **Judged (1 test; one-sided, bar 1.645 SE by the per-plan rule):**
  - Pooled win rate p over 2021–25 with p − 0.524 ≥ 1.645 × SE, where SE = the larger of sqrt(p(1 − p)/n) and the
    week-cluster bootstrap SE (games in the same week share news and market moves).
  - **And** "holds up over five seasons": p above 50% in at least 4 of the 5 seasons.
  - Both → **supported**. Quote n, p, the 95% interval and the per-season records either way.
  - Why 50% and not 52.4% per season (user, 2026-12-01): the per-season rule is a consistency check, so one hot season
    can't carry the pooled result; profitability is the pooled bar's job. At ~80 games a season and a true 55%,
    "above 52.4% in 4 of 5" passes ≈ 49% of the time, "above 50% in 4 of 5" ≈ 77%.
- **Pre-run count (2026-12-01; lines and our number only, no scores or results read):** crossing games per season
  2021 71, 2022 83, 2023 108, 2024 84, 2025 113; total 459 of 3,955 regular-season games with a Bovada open and close.
  Power at this n: the pooled bar needs p ≥ ≈ 56.2% (SE ≈ 2.3 pts). A true 55% edge passes the pooled bar only ≈ 30% of
  the time, a true 57% ≈ 64%; the per-season rule passes a true 55% ≈ 77% of the time (≈ 80 games a season). So a
  failure does not rule out a modest real edge; a pass needs a large one.
- **Reported, not judged:**
  - R1: the same games graded at the mean-of-providers close (CFBD), not only Bovada's.
  - R2: split by gap at the open (< 3 vs 3+) and by how far the close went past our number (< 1 pt vs 1+).
  - R3: how many games cross, per season, and the average move.
  - R4: the mirror case, for scale: games where the line moved toward us but stopped short, our side at the close.
- **Known gap between this test and the live strategy:** the close is at kickoff; the live Late save is a median 3 h
  before kickoff (0.5–14 h; 2026 college). News in the last hours (availability reports, weather) is in the close but
  not in a noon-Saturday bet, and books' closes are sharper than mid-day lines. The live version is also graded at the
  bettable books' number and price, not at Bovada −110.
- **What a result does (fixed now):**
  - Supported → a **2027 paper strategy**, not real bets: frozen v6, the last save before kickoff, our side where that
    save's bettable line has crossed our number since bet time, graded at the bettable number and price
    (`pick_results_bettable`). Its judging rule and bar get registered before 2027 week 0. Real money only after that.
  - Not supported → dropped, no variants (other books, gap cut-offs, conference splits, totals). H-LEAN still reports
    flipped vs same-side Late leans in 2027 as written.
- **When:** once, on or after 2026-12-07, after holdout 5A and C-CENS Stage 1. Separate plan from H-G5 (not in its
  family). Script in scratch (`hover/hover.py`).

### H-LATE-OVER: overs when v5's total is 3+ above the open (pre-registered 2026-12-01, approved by the user with scope (b); run 2026-12-07: NOT SUPPORTED)
**RESULT (run once 2026-12-07, `research/dec7/h_late_over.py`, log `h_late_over-2026-12-07.log`): NOT SUPPORTED → dropped, no variants.**
- 698 qualifying overs (matches the registration), 8 pushes → n 690.
- Pooled overs at the Bovada open total: 347–343 (50.3% ± 3.7). SE simple 0.0190, week-cluster 0.0216 (used);
  −0.98 vs 1.645 → FAIL. By season: 2021 44.9%, 2022 54.6%, 2023 53.4%, 2024 52.1%, 2025 47.4%: 3 of 5 → FAIL.
- Reported: weeks 10+ 109–109; weeks 1–9 50.4%; **unders when v5 is 3+ below the open 640–554 (53.6% ± 2.8, n 1,194)**
  (not a test: hindsight, any follow-up needs its own registration); same overs at the Bovada close 49.1%; by
  open → close total move: down 2+ 38.2% (n 102), flat 48.2% (n 442), up 2+ 65.1% (n 146) (outcome-side, hindsight).

- **Where it came from (hindsight):** the user's six total bets on Sat Nov 28, 2026, all overs where v5's total was above
  the market, went 5–1. That Saturday all 53 FBS games went over 31–22 (+2.2 vs the close), and four of the five wins
  came from blowouts. 2026 is used up for it.
- **Evidence already on file:** v5's totals gap at the open barely predicts results (result slope +0.050 ± 0.062, the
  2026-11-18 B1 work); backtest overs at 3+ went 49.0% (2026-11-12 note); totals lines move toward us (D-TOT) but nothing
  is left at the close (T7: O/U 3+ at the close 50.0%). Prior expectation: about 50%.
- **Scope (user, 2026-12-01): (b) all regular-season weeks.** The pattern was seen late in the season, but weeks 10+ alone
  give n = 220 (a true 55% would pass ≈ 19% of the time); late season is reported as R1.
- **Question:** when v5's total is 3+ points above Bovada's opening total, does the over at that opening total beat 52.4%?
- **Data (0 CFBD calls, nothing written to the DB):** stored v5 walk-forward backtest, 2021–25, regular season
  (conference championships and Army–Navy included; bowls and the CFP out); Bovada `over_under_open` from `lines`.
  Pushes left out; −110 assumed.
- **Judged (1 test; one-sided, bar 1.645 SE):** pooled win rate p with p − 0.524 ≥ 1.645 × SE (SE = the larger of the
  simple and the week-cluster bootstrap SE), **and** above 50% in at least 4 of 5 seasons (consistency check, as H-OVER).
  Both → supported.
- **Reported, not judged:** R1 weeks 10+ only (the pattern as seen) and weeks 1–9; R2 unders at 3+; R3 the same overs
  graded at the Bovada close; R4 split by the open → close total move (down 2+ = "market pulled down", the weather/news
  scenario; flat; up); R5 per-season records.
- **Pre-run count (2026-12-01; lines and our totals only, no results read):** qualifying overs per season 2021 137,
  2022 132, 2023 105, 2024 170, 2025 154; total 698 (weeks 10+: 220). Power: the pooled bar needs p ≥ ≈ 55.5% (SE ≈ 1.9
  pts); a true 55% passes ≈ 40% of the time, a true 57% ≈ 79%; the 4-of-5 rule passes a true 55% ≈ 89% of the time.
- **What a result does (fixed now):** supported → a reported 2027 measure (frozen v6, bettable number at bet time), not a
  bet; not supported → dropped, no variants (late-season-only, other cut-offs, books, splits).
- **When:** once, on or after 2026-12-07, after H-OVER. Separate plan.

### H-AVAIL: do conference availability reports move the close and weaken our number there? (pre-registered 2026-12-01, approved by the user as written; run 2026-12-07: NOT SUPPORTED)
**RESULT (run once 2026-12-07, `research/dec7/h_avail.py`, log `h_avail-2026-12-07.log`): NOT SUPPORTED (both) → dropped, no variants.**
- 3,718 FBS vs FBS games; treated 269 (2024 65, 2025 204), comparison 3,449 (match the registration). G = 77 week
  clusters, t(76) one-sided 0.025 = 1.992 (§11.5).
- **T1:** treated +0.264 pts, SE 0.137, z +1.92 → NOT SUPPORTED (short of 1.992, and of the text's 1.96).
- **T2** (3,715 games): treated slope term −0.154, SE 0.331, z −0.47 → NOT SUPPORTED.
- Reported: mean |move| with reports vs before: SEC 1.67 vs 1.49, ACC 1.31 vs 1.15, Big 12 1.23 vs 1.27. Slope at the
  close with / before: SEC +0.445 / +0.478, ACC −0.666 / +0.136, Big 12 −0.314 / +0.382. CLV pts treated +0.407 vs
  +0.331. ATS 3+ close: treated 55.3% (n 103) vs 50.4% (n 1,666); Bovada open 58.3% (n 96) vs 51.4% (n 1,713).
  2026 info: Big Ten n 27, |move| 1.63, slope −0.343; all report games n 93, 1.41, +0.103; rest n 113, 1.26, +0.347.

- **Where it came from (hindsight):** 2026's 3+ gaps went 44.4% ± 5.3 at the close (CLAUDE.md hypothesis 1, 2026-11-13),
  while Power 4 conferences began publishing player availability reports for conference games: SEC from 2024, ACC and
  Big 12 from 2025, Big Ten four times a week from 2026 (last report ~2 h before kickoff). If those reports put injury
  news into the closing line, the close moves more in those games, and a gap of ours still open at the close says less.
  2026 is the source of the idea, so it is not used for judging.
- **Design: difference-in-differences.** Treated = conference games of a conference in a season it published reports:
  SEC 2024–25, ACC 2025, Big 12 2025. Everything else is the comparison: the same conferences' non-conference games,
  their conference games before reports, Big Ten and Pac-12 conference games (no reports before 2026), and Group of 5
  games. The Big Ten can't be judged (reports start in 2026); it is reported only.
- **Data (0 CFBD calls, nothing written to the DB):** 2021–25 regular season (conference championships included; bowls
  and the CFP out), FBS vs FBS, games with a Bovada open and close (view 018); conferences and the conference-game flag
  as they were that season, from the cached raw CFBD `/games` responses. v5's stored walk-forward backtest for T2.
- **Pre-run count (2026-12-01; lines only, no results read):** treated 269 (2024: 65; 2025: 204), comparison 3,449.
- **Judged (2 tests; one-sided Bonferroni at 5% → 1.96 each, as t(G − 1) for week clusters per §11.5):**
  - **T1, market:** y = |Bovada close − Bovada open| (points), regressed on treated, a report-conference-game indicator
    (SEC / ACC / Big 12 conference game, any season) and season fixed effects. **Supported** if the treated coefficient
    is **positive** and ≥ 1.96 SE (week-cluster bootstrap, 2,000 resamples of season-weeks).
  - **T2, our number at the close:** (result − Bovada close) on (v5 − Bovada close), with the slope allowed to differ by
    season, by report-conference game, and for treated games. **Supported** if the treated slope term is **negative**
    and ≥ 1.96 SE (same bootstrap).
- **Reported, not judged:** T1 and T2 by conference; the open → close move toward our number (CLV in points) on treated vs
  comparison games; ATS 3+ at the close and at the Bovada open, treated vs comparison; Big Ten 2026 and all 2026 report
  games (information only, the source of the idea); counts of treated games with a 3+ gap.
- **Power, stated now:** T1 uses every game (move SD ≈ 1.5 pts), so with 269 treated games it can detect a change of
  roughly 0.2–0.3 pts. T2 has a slope SE around 0.2–0.3 on this few treated games, so only a large weakening can pass;
  a failure of T2 says little.
- **What a result does (fixed now):** T1 supported → the reports are confirmed as late information the market uses;
  reason to build a reader for the Power 4 report pages on the Overrides panel (display only), and to keep bet time
  early. T2 supported → a reported 2027 measure: our 3+ gaps in report-conference games graded separately at the
  close. Neither is a bet or a model change. Not supported → dropped; no variants (other books, other seasons, cuts).
- **When:** once, on or after 2026-12-07, after H-LATE-OVER. Separate plan.

### T-TOP: possession share as a points-model feature (pre-registered 2026-12-01, approved by the user with k = 3; run 2026-12-07: FAIL)
**RESULT (run once 2026-12-07, `research/dec7/t_top.py`, log `t_top-2026-12-07.log`): FAIL → don't-retry list, no variants.**
- 15,182 rows; top_share SD 0.0346; time_ok share of team-games 2021–25 0.92–0.96. Coefficients (2025 training, points
  per SD): top_share −0.39, opp_top_share −0.80. Baseline replay vs stored v5: mean |diff| 0.0025 (< 0.01, PASS).
- **Rule 1, spread MAE** (4,433 games with a close): 12.826 → 12.854; by season 2021 −0.011, 2022 +0.051, 2023 −0.001,
  2024 +0.031, 2025 +0.065: better in 2 of 5 → FAIL.
- **Rule 2, no harm at the Bovada open** (4,169 games): Δ result slope +0.1128 → +0.0870, −0.0258 ± 0.0055 = −4.70 SE
  (limit −1) → FAIL; Δ line-move slope −0.14 SE → pass; Δ CLV points +0.82 SE → pass.
- Reported: total MAE 12.969 → 12.953 (better in 3 of 5); weeks 0–4 spread MAE 13.033 → 13.099; ATS 3+ at the Bovada
  open 52.4% (n 2,093) → 51.7% (n 2,080); CLV % moved-only 61.3 → 61.5, all picks 52.7 → 52.9.
- The 2017–20 points effect (−0.96 pts per SD of the defending team's prior share) did not carry into a walk-forward
  feature on 2021–25. The NFL time-of-possession test is unaffected (user, 2026-12-06: tested on its own).

- **Where it came from:** the user's reading of Oklahoma 2026 (OC fired after week 9). The defense was the same per play
  before and after (−0.08 EPA/play allowed), but it was on the field 32–34 min in three of the first eight games and
  21–26 min after; points allowed off giveaways fell from 55 (8 games) to 10 (4 games). One team, hindsight: the idea
  only, never evidence.
- **Exploration (2026-12-01, 2017–20 only, scratch `top_look.py`, 0 calls, nothing written; no lines, no model
  predictions):** 4,120 offense-vs-defense rows (regular season, FBS vs FBS, defense's team with 3+ prior `time_ok`
  games). Regressed the offense's EPA/play and points on v5's inputs (home, `off_*`, `oppdef_*`) plus the defending
  team's prior possession share; season-week clustered SE. Per 1 SD of share (0.043 = 2.6 min):
  - EPA/play: +0.002 ± 0.005 with the defending team's offense ratings controlled (z 0.5): **no per-play fatigue**.
  - Points: **−0.96 ± 0.25 (z −3.8)** controlled; −0.72 (z −3.1) not controlled. Last-3-games version −0.96 (z −3.2).
    By season (controlled) 2017 −0.22, 2018 −1.47, 2019 −0.72, 2020 −2.46: all negative.
  - Three-and-out rate instead: +0.22 (z 0.8) once the offense ratings are controlled: offense quality only. Dropped.
  - Reading: the effect runs through the number and starting spot of the opponent's possessions (EPA already accounts for
    field position, points don't), not tiredness per snap. Twelve combinations were looked at (3 measures × 2 controls ×
    2 outcomes); this picked the form below and judges nothing.
- **Data:** view `team_game_drives` (042) over table `drives` (041, CFBD `/drives`, 2016–26 cached; 0 calls for the test).
  share = possession_s / (possession_s + defense_s), `time_ok` games only (others skipped, not imputed).
- **Feature (fixed now):** for each team-game row, `top_share` = the team's mean share over its earlier `time_ok` games
  this season (regular and postseason, kicked off before this game), shrunk toward last season's mean share with
  **k = 3 games of prior**: (n × this season's mean + 3 × last season's mean) / (n + 3). No last season (new to FBS, or
  no `time_ok` games) → 0.5. Columns: `top_share` (own) and `opp_top_share` (the opponent's, from its own row). Only the
  game's own kickoff decides "earlier", so no lookahead.
- **Candidate:** v5 + `top_share` + `opp_top_share` (2 columns). Everything else unchanged: LinearRegression points model,
  walk-forward training on earlier seasons (rows 2017–25, predictions 2018–25), baseline replay check (mean |diff| vs
  stored v5 < 0.01) before judging.
- **Rule (the accuracy adoption rule as it stands since 2026-11-18, section "Adoption policy"):**
  1. Spread MAE better pooled (2021–25, all games with a closing line) and in at least 4 of 5 seasons.
  2. No harm to betting, at the Bovada reference open, season-week paired bootstrap (2,000): Δ result slope ≥ −1 paired SE;
     Δ line-move slope (Bovada open → median close) ≥ −1 paired SE; CLV points not down by more than 2 paired SE.
  - Pass = 1 and 2. A pass is labelled "accuracy", never edge evidence. What it earns is decided by the user afterwards
    (candidate for the frozen 2027 model under the plan's no-harm check, as with T-OCDC, or nothing).
  - One test, own plan; not part of the 2027 college family (it is a backtest test, not a 2027 hypothesis).
- **Reported, not judged:** total MAE pooled and by season (fewer possessions should mostly move totals); the two
  coefficients (points per SD); weeks 0–4 MAE; ATS 3+ at the open and CLV % (both definitions); share of judged games with
  `time_ok` by season (2021–22 are the weakest, about 93–95%).
- **Expected size, stated now:** ~1 pt per SD on one team's score → an MAE change of a few hundredths at most. Round 4's
  field-position metrics gave a similar small accuracy gain and no betting gain; a fail here goes on the don't-retry list.
- **No variants after results** (other windows, k, three-and-out rate, rated-metric version).
- **Live use, if ever adopted:** data already arrives daily (worker job `drives`, 1 CFBD call).
- **When:** once, on or after 2026-12-07, after H-AVAIL. Separate plan.
- **Early-season rule decided by the user (2026-12-01, before any run):** k = 3 shrink toward last season's share (kept
  over a linear 4-week fade).

### C-CENS: Arscott's censoring rule for college totals (pre-registered 2026-11-27, approved by the user; Stage 1 run 2026-12-07)
**STAGE 1 RESULT (run once 2026-12-07, `research/dec7/c_cens.py`, log `c_cens-2026-12-07.log`): SUPPORTED.**
- 6,815 games with an FBS team 2018–25 with a non-zero mean close spread and a total; 546 qualifying (biasTotals > 1.00;
  the count was known from the Dec 5 `--count` run; the registration guessed ≈ 250), 1 push → n = 545.
- **Over at the close 304–241 = 55.8% ± 4.2 (n 545), z = +2.70 vs bar 2.54 → SUPPORTED.**
- Reported: +3.4 pts over 52.38%. By season: 2018 25–17 (59.5%), 2019 36–24 (60.0%), 2020 12–6 (66.7%, flagged),
  2021 46–36 (56.1%), 2022 41–35 (53.9%), 2023 46–42 (52.3%), 2024 48–40 (54.5%), 2025 50–41 (54.9%): above 50% every
  season, but 2022–25 sit at 52–55%, around break-even. Without 2020: 292–235 (55.4%), z +2.48. The 1.75 cut: 135–74
  (64.6% ± 6.5, n 209). Same rule at the CFBD mixed open, 2021–25: 170–141 (54.7% ± 5.5, n 311).
- v6 in these games: no v6 backtest rows exist, so nothing to report. The script crashed on that last line (an empty
  query result has no `game_id` column) after every judged and reported figure had printed; nothing was re-run.
- **Consequence (as written):** Stage 2 in 2027: the same rule at bet time (bettable median spread and total), the over
  at the bettable number and price, sign check (win rate > 50%). Never bet in 2027; if both stages hold, a 2028 betting
  candidate.
- **Stage 2 built 2026-12-07** (Claude keyed it at the user's request): `report_2027.censoring()` (written 2026-11-27)
  already measures it from stored `pick_results` + `odds_snapshots`, so nothing is recorded daily; it now prints the
  registered verdict ("Stage 2 sign check": PASSED when wins > losses, pushes out). Run once after the 2027 season with
  `python -m cfb.report_2027 2027`. Checked on synthetic outcomes and for structure only (no 2026 outcome printed).

- **Source:** Arscott (2023), *Journal of Sports Economics* 24(5), read in full as SSRN 4197428 (`docs/literature.md`
  C3).
  - Data: Goldsheet closing lines, totals 1996–2017, 13,276 games.
  - The over on biasTotals > 1.00 won 55.72% of 691 bets in-sample (p = 0.079 against 52.38%).
  - Random-fold cross-validation: 51.7–58.1%. Never tested on later seasons.
- **Rule (frozen, the paper's numbers):**
  - S = |spread|, T = total; d = (T − S)/2, f = d + S.
  - bias(μ, σ) = σ·φ(μ/σ) − μ·Φ(−μ/σ); biasTotals = bias(f, 11.941) + bias(d, 11.280).
  - **Bet the over when biasTotals > 1.00.**
  - Games with spread 0 are left out (no underdog); pushes are excluded.
  - It uses market lines only, so it is a rule (kind b), never a model feature.
- **Stage 1, run once after 2026-12-07 (bar 2.54, college family):**
  - Games: every game with an FBS team, 2018–2025, regular season and postseason (2020 included and flagged).
  - Close: the mean over CFBD `/lines` providers of spread and total (the backtest's close).
  - p = the over's win rate. **Supported** if (p − 0.5) / √(0.25/n) ≥ 2.54.
  - Reported:
    - p against 52.38%; n and p by season; the result with 2020 left out.
    - The 1.75 cut.
    - The same rule at the CFBD open (mean of `spreadOpen` / `overUnderOpen`, 2021–25).
    - v6's total and (result − v6 total) in these games, where v6 backtest rows exist.
- **Expectation, stated now:**
  - About 30–40 qualifying games a season (totals are higher than in the paper's years), so ≈ 250 bets and
    SE ≈ 3.2 pp.
  - A real effect the paper's size (+5.7 pp over 50%) would land near 1.8 SE, so it is likely "not supported" even if
    real.
- **Outcomes:**
  - **Supported:** Stage 2 in 2027.
    - The same rule at bet time (bettable median spread and total), the over at the bettable number and price.
    - A sign check (win rate > 50%). Never bet in 2027.
    - If both stages hold, it becomes a 2028 betting candidate.
  - **Not supported:** C-CENS is reported only in 2027 (same measures) and never bet. No variant is re-tested on
    2018–25.

### C-WX: forecast weather and the totals move (pre-registered 2026-11-27, approved by the user; the H-WX draft of plan-2027 §7.6)
- **Source:**
  - Salaga & Howley (2024, abstract only): weather predicts totals results but not the size of line moves.
  - Borghesi (2008), for the NFL.
  - Our own: Test 7 rejected weather in the model (2021–25). Unders won in extremes only (gusts 30+: 57.8%, n = 205,
    observed weather).
- **Tag (frozen):**
  - Games: 2027 FBS games with a stored forecast (open-air: `venues.dome` false).
  - Forecast used: the latest `weather_forecasts` row with `fetched_at` before the game's bet-time snapshot (the
    champion's bet time).
  - Tagged if that row has `gust_mph` ≥ 25 or `precip_in` ≥ 0.1 (the stored kickoff-hour + 3 h average gust and total
    rain).
  - Open-air games with a row and neither condition are untagged. Games with no row before bet time are left out
    (count reported).
- **Judged (bar 2.54, college family):**
  - Move = last pre-kickoff median total − bet-time median total (4+ books, our snapshots).
  - Δ = mean move (tagged) − mean move (untagged).
  - **Supported** if Δ < 0 and |Δ| ≥ 2.54 × SE (season-week bootstrap, 2,000).
  - Games: regular season with conference championships; bowls and CFP reported separately.
- **Reported:**
  - The under record at the bettable number and price at bet time (tagged).
  - Mean (result − v6 total) and (result − bettable total), tagged vs untagged.
  - The reversal check (below) on tagged games.
  - Counts by condition.
- **Power, stated now:**
  - About 60 tagged games a season; the count comes from the 2026 log before week 0.
  - The college total-move SD is to be measured from our snapshots before week 0 (SE only; no outcome looked at).
  - At an SD of 2 pts: SE ≈ 0.28, detectable |Δ| ≈ 0.7 pts.
- **Outcomes:**
  - **Supported:** the market prices weather late. That makes it a 2028 timing tag for totals (bet unders early), with
    its own registration.
  - **Not supported:** reported only; the ⚠ page flag stays display only.

### C-G5ATS: next-game reaction in non-Power 5 games, reported only (registered 2026-11-27; not judged, not in any count)
- **Source:** Bennett (2021, *Applied Economics Letters* 28(12), abstract only): 54.23% in games between two non-Power 5
  teams, 2006–18.
- **Tag:**
  - Games: 2027 regular-season games between two FBS teams, neither in the ACC, Big Ten, Big 12 or SEC, nor Notre Dame.
  - For each team, A = its last game's (result margin − closing spread), using the CFBD close for that game.
  - Back a team with A ≥ +14 and fade a team with A ≤ −14. When both teams' signals point to the same side, it is one
    bet; when they conflict, there is no bet.
- **Reported after 2027:**
  - ATS at the bettable number and price at bet time, with n and a 95% interval.
  - The slope of (result − bet-time line) on the difference in A.
  - Both shown beside Test L's X for the same games. Test L says the opener over-reacts to luck; Bennett says ATS form
    carries over, so the two may cancel.

### C-HOLD: last season's top 10 in their opener, reported only (registered 2026-11-27; not judged, not in any count)
- **Source:** Bennett (2019, *Atlantic Economic Journal* 47(1), abstract only).
- **Tag:**
  - A team ranked 1–10 in the previous season's final AP poll (CFBD `/rankings`, 1 call each January).
  - In its first game of the season.
  - Against an opponent not in that final top 25.
- **Reported:** v6's gap (does v6 lean against the top-10 team?) and ATS of fading the top-10 team at the bettable open.
  About 10 games a season; nothing is decided by it.

### X-PBP and neutral pace (written and approved by the user 2026-12-05; not in any count)
Full text in `docs/plan-2027.md` §10. **X-PBP** (§10.1): a play-level luck measure (fumbles, interceptable passes,
PPA on non-turnover plays) reported beside Test L's X in 2027, never selecting a bet. **Neutral pace** (§10.2): Stage A
accuracy test of `v6-pace` (seconds per play in one-score games) on the 2018–25 walk-forward after the Dec 7 queue;
a pass earns only a reported-only 2027 paper model. Neither takes a college-family slot (bar stays 2.54).
**Amendments 2026-12-05 (user, before any result):** X-PBP drops stat 5 (breakups coded differently each season);
neutral pace measured from drives (`drive_times`), not the play clock; v6-all / v6-ridge α grid extended to 100,000.
Texts and reasons in plan-2027 §10.1, §10.2, §11.2.
**Breach recorded 2026-12-05:** a code check printed X-PBP's six measures on 2026 games (numbers and the breakup data
gap of 2020–24 are in plan-2027 §10.1). The rule is unchanged; 2027 is untouched.

### v6-all, v6-ridge and H-STACK (drafted and approved by the user 2026-12-05; not in any count)
Full text in `docs/plan-2027.md` §11. `v6-all` = v6 + every group that showed a real accuracy gain (coach career,
T4 batch, SP+ prior, special teams from `plays`, Round 4 drive metrics, schedule spots, neutral pace if its Stage A
passes), Ridge with α chosen walk-forward; `v6-ridge` = v6's columns under the same fit; `H-STACK` = equal-weight mean of
v6, v6-ht2b, v6-ht4, v6-all. Reported only in 2027 on an accuracy and an independence scorecard; no backtest look at
results or lines (hindsight-picked list; T4's no-variants rule).

### Reversal check, both leagues, reported only (registered 2026-11-27; not judged, not in any count)
- **Why:** Moskowitz (2021) finds about half of an average NFL open → close move is reversed by the result (coefficient
  ≈ −0.50). A model that predicts moves can show CLV without any ATS edge. Line move, result at bet time and reversal
  are three separate scorecards. A pass on line move alone never promotes anything to betting.
- **Measures, each league, after 2027:**
  1. The result slope at the last pre-kickoff median line, over all games. ≈ 0 means our moves are information that got
     absorbed; < 0 means we predict moves that reverse.
  2. On college Plays and NFL 3+ gaps: OLS of the (last median → result) return on the (bet-time median → last median)
     return, in points, with n and SE.
  3. The same for totals picks (H-TOT and N-TOT-B1 games).

### CLV % definitions (note added 2026-11-18)
Two definitions have been used; each test applied one of them to both models, so no verdict depends on the choice.
- **B (moved only):** line moved toward us ÷ 3+ picks whose line moved. Used by the backtest view (`clv_win`, NULL when
  the line didn't move), Test 4, the backtest page and every "~61%" figure through Round 1. v5 2021–25 at the Bovada
  open: 61.22% (median close 60.89%).
- **A (all picks):** line moved toward us ÷ all 3+ picks (no move = not toward). Used by T5a, T-OCDC, T5b and T2(b)
  (2026-11-18). v5: 52.63% (median close 53.80%).
- The gap is the 14.0% of 3+ picks whose Bovada line didn't move. Reports from now on name the definition or give both.

### Slope metric (added 2026-11-13; information only for past decisions)
**What it measures.** The slope is a continuous measure of edge that uses every game, not just the 3+ ones.
- g = our line − the market line (how much we disagree)
- r = the result − the market line (where the game actually landed)
- Regress r on g. The slope says how far, on average, the game lands our way per point of disagreement.
  - 0 = we add nothing beyond the market line.
  - 0.10 = a 6-point disagreement is worth about 0.6 pts our way.
- SEs are a bootstrap over games (2,000 resamples). By-season SEs are OLS.

| Model | Slope at open, 2021–25 (n=4,256) | Slope at close, 2018–25 (n=6,153) | Paired Δ vs reference, at open |
|---|---|---|---|
| v1 | +0.049 ± 0.042 | −0.012 ± 0.032 | |
| v3 | +0.057 ± 0.050 | −0.001 ± 0.037 | |
| v4 | +0.095 ± 0.047 | +0.010 ± 0.035 | |
| **v5** | **+0.104 ± 0.048** | +0.015 ± 0.037 | vs v4: +0.009 ± 0.008 |
| T4 coach career (on v5) | +0.129 ± 0.048 | +0.028 ± 0.036 | vs v5: **+0.026 ± 0.009** |
| R4 drives +start_ytg (on v4) | +0.100 ± 0.047 | +0.012 ± 0.036 | vs its base: +0.010 ± 0.005 |
| R4 drives +all three | +0.099 ± 0.046 | +0.008 ± 0.037 | vs its base: +0.009 ± 0.009 |

v5 at the open, by season: 2021 +0.18, 2022 +0.06, 2023 +0.18, 2024 +0.11, 2025 −0.04 (each ± about 0.10).

**Reading it.**
- At the open, v5's slope is about 2 SEs above zero (95% interval about 0.01 to 0.20). That's the strongest
  evidence so far that we know something the opener doesn't.
- At the close it's about zero. By kickoff the market has priced in what we know, which matches CLV: the line
  moves 0.61 pts toward us on a 6.3-pt average gap, about 0.10 of the gap.
- T4's +0.026 is 2.9 paired SEs, but it was found in hindsight, so it's a hypothesis for the 2026 holdout (A
  below), not a reversal.
- The saved variant rows reproduce stored v3 and v4 exactly. Fumble-luck (T5) rows weren't saved and can be
  rebuilt (about 5 minutes) if wanted.

**Sanity check (open vs close on the same picks).** Take the 2,190 v5 3+-at-open picks from 2021–25:
- Graded at the open they went 52.40%; graded at the close, 50.74%. The gap is 1.67 pts.
- Mean CLV was 0.614 pts.
- A smooth normal (σ ≈ 15.3–16) predicts a gap of 0.614 × 2.5–2.6% per pt ≈ 1.6 pts.
- Using the real density near the close line, which includes key numbers (3.3% per pt within ±1.5), predicts
  2.0 pts.
- The measured 1.67 sits between the two, so the check holds.

The reviewer's version (50.8% + 0.77 × 2.5% ≈ 52.7%) mixes three samples: 50.8% is 3+-at-the-close picks over
2018–25, and 0.77 is 2026's CLV. It still lands near the right answer.

**Don't retry these without new information:** QB-change detection, recent-season weighting, bias
correction, SP+ priors, portal, schedule spots, the cached advanced-stats batch (P1-T4: no backtest variants; only H-T4 on 2027), drive metrics (tested alone in Round 4 and in combination in Test 6:
no contribution either time), returning-production weighting, head-to-head, fumble luck, weather for totals (with
forecasts, Test 7).
**Still open:** coach career as a learned points-model feature. It passed Rule B in combination (T6-A) and
narrowly missed confirmation (T6-C). Confirm it on the 2026 holdout (pre-registration A) before adopting.

### Lessons
- **Information the market already uses** (SP+, schedule, last week's starter) makes us more accurate and
  takes away edge: we agree with the market more.
- **Our edge, if any, comes from the recency-weighted EPA ratings,** and it shows up at the opening line, not
  the close. The slope agrees: about +0.10 at the open (≈2 SE), about 0 at the close. The recency change (v3 → v4)
  added the most (+0.04).
- **Win rate on 3+ gaps is a blunt tool.** It uses half the games and needs 20,000 picks to settle a 1-point
  question. The paired slope uses every game, and two similar models share most of their noise, so differences of
  about 0.015 are detectable.
- **The 1-point gap to the closing line (12.5 vs 11.5) is mostly news:** injuries, QB changes, motivation.
  Overrides and the Check news flag are aimed at that gap, not another model feature.
- **Data checks before multi-call pulls:**
  - CFBD `conference` must be the abbreviation; a full name returns an empty list and still costs a call.
  - Read parameter descriptions, not just the `required` flag.
  - Play-by-play fumble counts are about 25% low in 2021–23, so check each stat by season.

---

## 5. Pre-registrations (written 2026-11-13; NOT run; each needs approval)

### A. Coach career, one-shot 2026 holdout (AMENDED 2026-11-13, before any 2026 run)
**RESULT (run once 2026-12-07, `research/dec7/a5_coach_career.py`, log `a5_coach_career-2026-12-07.log`): CONSISTENT.**
- Bovada open (primary), n = 888 completed 2026 FBS-involved games (registration: about 750), 12 confirmed 2026
  `coach_changes` rows (§11.2: every confirmed row). Training rows 2017–25: 15,180; 2026 rows with a coach_career value
  1,538 of 1,884. Learned coefficients: coach_career +0.857, opp_coach_career −1.176 pts per point of shrunk residual.
- Δslope at the open +0.0206 ± 0.0470 = +0.44 paired SE (bar 2.24): > 0 but far from Confirmed. The paired SE came out
  0.047, more than twice the 0.02 assumed when writing the rule, so the holdout had less power than planned.
- Spread MAE 12.605 → 12.507 (better). ATS 3+ at the open 48.32% (418 picks) → 50.90% (447), +2.58 pp (limit −2).
  CLV points +0.374 → +0.375, Δ +0.000 ± 0.058 (+0.01 SE; limit −2). Every side check passed.
- Mixed open (reported only): Δslope +0.0150 ± 0.0457 (+0.33 SE); ATS 51.36 → 52.61%; CLV points Δ −0.086 (−1.44 SE).
- Baseline vs stored live v5: mean |diff| 0.232 pts (Ridge on 2017–25 vs the live LinearRegression; expected).
- **Consequence (as written):** track coach career in 2027 frozen, no adoption on this alone. Coach career is NOT in the
  frozen v6 (it needed Confirmed). The reserved college-family slot v6-cc needs its rule written before 2027 week 0
  (bar 2.54).

**Amendment.** After Test 6, the user switched the holdout from T4's fixed weight (line − (adj_home − adj_away))
to coach career as a **learned points-model feature**, the version that carried Test 6. The change was made before
any 2026 run of either version.

**Second amendment (2026-11-16, before any 2026 run of this idea; no 2026 coach-career result has been seen).**
The opening line for this holdout is **Bovada's `spread_open`**, not the average of books. Reason
(`docs/audit-2026-11-16.md` 1.1): DraftKings' `spread_open` is a lookahead line posted before the previous
week's games, so the average of books is half stale in 2026, where only Bovada and DraftKings have opens.
- **Primary:** every metric below that says "at the open" is graded at the Bovada open. CLV uses Bovada's own
  close. The games are every completed 2026 FBS-involved game with a Bovada open.
- **Reported beside it, not used for the outcome:** the same metrics at the mixed open (average of books), as
  first written.
- **Small sample.** One season at one book: about 750 games and about 370 3+ picks (±5.1 on a win rate). The
  one-season paired SE of Δslope is about 0.02, so power for an effect of +0.03 to +0.04 is still only 40–60%.
  "Consistent" is the most likely outcome even if the effect is real.
- **Bar raised to 2.24 × paired SE** (user decision 2026-11-16, before any 2026 result): "Confirmed" below now
  needs Δslope ≥ 2.24 × paired SE instead of 1.645. This only makes the holdout harder to pass; with a
  one-season paired SE of about 0.02 it needs Δslope of about +0.045, so "Confirmed" is unlikely and
  "Consistent" (track in 2027) is the expected outcome even for a real effect.

**Clean check.** 2026 hasn't been looked at for this idea.
- `coach_test.py`, `slope.py` and `t6.py` all stop at 2025.
- The 2026 analysis (`season2026.py`) scored plain v5 with no coach input.
- The v5 2026 baseline is known, but the coach-career *difference* on 2026 is not.

**Variant, nothing tuned:**
- **Models:** v5 features + `coach_career` + `opp_coach_career`, exactly as defined in Test 6. The shrunk coach
  residual vs v5 uses K = 100 and only seasons before the game's season (for 2026: the v5 walk-forward games
  2018–25, 2020 excluded).
- **Fit:** Ridge(alpha = 1) on standardized features, trained on every 2017–25 row with a final score.
- **Baseline:** the same fit with v5 features only. Both use v5 walk-forward rows for 2026 (`season2026.py`
  ratings).
- **Coach identity for 2026:** the cached 2026 `/coaches` (one coach per team) plus any `coach_changes` rows.
  None are entered for 2026; the user knows of no major mid-season changes. **Out of date (2026-11-29, §11.2): eight
  confirmed 2026 rows exist; both fits use every confirmed row.**

**Games:** every completed 2026 FBS-involved game with an opening line, with no other filter. Run **once**, on or
after 2026-12-07, after conference championship weekend. Expect about 750 games, with about 400 3+ picks at open.

**Main metric:** paired Δslope at the open (coach-career model − baseline). One-season paired SE is about 0.02,
so detecting an in-sample-sized effect (+0.03 to +0.04) has roughly 40–60% power.

**Outcomes, decided now:**
- **Confirmed:** Δslope ≥ 2.24 × paired SE (was 1.645; raised 2026-11-16), AND spread MAE better, AND ATS 3+ at open not down by more than
  2 pp, AND CLV points not down by more than 2 paired SEs.
- **Consistent:** Δslope > 0, and the other checks as above. In this case, track it in 2027 frozen; there's no
  adoption on this alone.
- **Rejected:** Δslope ≤ 0 or MAE worse. Drop the idea, with no variants afterward.

### B. Combined-feature model (waits for approval of the Part 4 candidate list)
**Setup:**
- Start from v5 and add every approved candidate at once.
- Same points model as v5: plain linear regression, which with 10,000+ rows per training set and few features
  barely needs regularization. If you'd rather use ridge, fix alpha now, on standardized features, and use it for
  the baseline too.
- Walk-forward, trained on seasons < S. No dropping features after seeing results, and no hand-set constants.

**Judged by:** Rule B (Δslope at open 2021–25 ≥ 1.645 paired SE, plus the supporting checks). If Rule B isn't
approved, use Rule A.

**Interactions:** none named, so none tested.

**Clean evidence:** only the 2027 season with the model frozen, and `pick_log`. 2026 isn't clean for this,
because Round 4 already looked at 2026 drive metrics.

### C. Live-betting stopping rule (written now, applied after the 2027 season)
**Amended 2026-11-29 (§11.3):** CLV = bet-time median → last median (never from the bet number); "continue" judged
on pooled seasons only; real ROI from bets linked to their picks. Thresholds unchanged.
**Amended 2026-11-29 (§11.9):** bowls are reported in their own row and count in no 5C clause; title games and the
CFP count.

**Inputs:**
- `pick_log` first pick before kickoff, so we're grading early bets.
- Slope at the open over **all** 2027 games with an opening snapshot. One season's SE is about ±0.10.
- ATS of recorded Plays at the price logged.
- Mean CLV points on Plays. With an SD of about 2.2 per pick, SE ≈ 0.11 at 400 Plays.
- **Real ROI from the bet log at the prices actually taken.** The bet log has to exist before 2027 week 0.

**Circuit breaker (mid-season):** after 200 Plays, if mean CLV points ≤ 0, stop. The backtest's 0.61 is about
4 SEs above 0 at that n, so CLV points is the fast signal.

**After 2027:**
- **Continue** (same stakes): slope ≥ +0.05, AND CLV points ≥ +0.30, AND ATS at open ≥ 50%, AND real ROI ≥ −5%.
- **Stop:** slope ≤ 0 AND CLV points ≤ +0.20; OR real ROI ≤ −8% with ATS at open < 50%; OR the slope's 95% upper
  bound < +0.05.
- **Scale back** (half stakes, one more season, then apply the same rule to the two seasons pooled): anything else.

## 6. Combined-test candidates (approved 2026-11-13; run as Test 6, plan in scratch `combined_test_plan.md`; results in section 4)
Only features that failed for **lack of power**, not for **direction**:

| Feature | Include? | Reason |
|---|---|---|
| T4 coach career residual (K=100) | **Yes** | MAE better in all 5 seasons, ATS +0.46, CLV up, Δslope +0.026 (2.9 SE). Failed only on season count. |
| R4 drive metrics: ppo, opp_rate, start_ytg (all three, as originally built) | **Yes** | CLV up in 5 of 6 seasons, MAE slightly better, Δslope +0.009 (1 SE). Use all three rather than start_ytg alone (+0.010, 2.0 SE), which was the best of 4 sub-variants; picking it would add more selection bias. |
| Weather (wind, rain) | **No** | Moves totals, not spreads, so Rule B can't judge it. The backtest used *observed* weather, but live would use *forecasts*. Keep it as a totals hypothesis using the forecast log. |
| QB change from box scores | No | No accuracy change at all; the market already knows last week's starter. |
| Recent-season weighting (R2) | No | ATS and CLV went the wrong way. |
| Current-season bias correction | No | Wrong direction (CLV down, totals worse). |
| SP+ priors, schedule spots | No | Make us agree with the market more. |
| Transfer portal, fumble luck | No | Noise-level or wrong-signed coefficients. |
| Returning-production weighting (T2) | No | Can't move early-season accuracy by design (weight 0.25, gone by week 6). |
| Head-to-head (team or coach) | No | Worse on every measure. |
| Mid-season coach change | Already in v5 | |

**Bias from choosing this list.** Both candidates were picked because they looked good on 2021–25, the same data
the test uses. Picking the best few of about 30 tries overstates their effect, typically by 1–2 SEs. A pass on
2021–25 would therefore be weak evidence. Only 2027 (frozen) and `pick_log` count as clean. The 2026 holdout
(A) is clean for T4 alone, not for the combination.

## 7. What's left
- **Open hypotheses (tracked, not in the model):**
  - weeknight G5 games (Test 1)
  - weather extremes, with a forecast log kept for a future honest test
  - the Test 4 coach-career idea as a one-shot 2026 holdout (only if pre-registered)
- **Next real evidence:**
  - v5's live record in `pick_log`
  - 2027 with the model frozen
- **Ideas not yet tested:**
  - a win-probability-based garbage-time filter (play-by-play)
  - CPOE / passing detail
  - moneyline / win probability
  - comparison with outside ratings

## 8. Tests approved 2026-11-16 (from `docs/audit-2026-11-16.md`; none run yet)
All at the Bovada open, 2021–25, bar 2.24 × paired SE, no variants after results. A pass makes a candidate for a
frozen 2027 holdout only. Three model runs (A, C, F): chance that at least one passes by luck is about 4%.
**Status 2026-11-16:** C rejected, F supported (results in section 4). A and B wait for Dec 6–7.

| # | Test | Models | Rule (written before any result) |
|---|---|---|---|
| A | Holdout 5A, as amended in section 5 | 1 | Section 5A outcomes, Confirmed at 2.24 SE |
| B | Season-phase rule: no bets until weeks-played ≥ 5 | 0 | On 2026 games through Dec 6 at the Bovada open: *supported* if slope(weeks-played ≥ 5) − slope(0–4) > 0 AND ATS 3+ is higher for ≥ 5 than for 0–4. Not supported → drop. Supported → ~~apply in 2027; pre-registration C judges it~~ **a reported 2027 tag only; bets from week 0 either way (amended 2026-11-29, §11.1)**. Discovery (2021–25, FBS vs FBS): 0–4 47.6% (n=693), 5+ 54.1% (n=1,226); hindsight cut. 2026 by month has been seen at the mixed open (Sept 52.6%, Oct 52.6%). |
| C | Per-metric shrinkage: each metric's ridge alpha set from 2017–19 data only, by how well the rating predicts the team's next game (no lines used) | 1 | Δslope ≥ 2.24 paired SE; ATS 3+ not down > 1.0 pp; CLV points not down > 2 paired SE; spread MAE not worse; **Δslope in weeks-played 5+ alone not negative** |
| F | DraftKings lookahead: v5 unchanged, ratings cut off one week earlier, graded at the DraftKings open 2023–25 | 1 | *Supported* if slope at the DraftKings open ≥ 2.24 bootstrap SE above zero AND the Bovada Sunday open moved toward us on 3+ picks (mean > 0). Supported → tag and track lookahead picks in 2027, no betting on this alone. Weakness: CFBD gives no posting time, so some opens are older than one week. |

**Dropped:** D (FCS-vs-FCS games change the scoring level by ≤ 0.05 pts/team; the totals bias comes from the model
double-counting the league-wide scoring decline, which cancels in the spread: a totals-only fix, parked) and
E (QB prior: its effect falls in weeks 0–4, which the free pass rule B would skip).

### Run details for C and F (written 2026-11-16, before either was run)
**C, per-metric shrinkage.**
- Alpha grid, fixed now: 0.25, 0.5, 1, 2, 4, 8, 16, 32. If the best is at an edge, the edge is used (the grid is not
  extended).
- Choosing alpha (2017–19 only, no lines): for every week group of those seasons, fit each metric's ratings exactly as
  `ratings_as_of` does (same recency and last-season weights, same columns), predict that metric for every team-game in
  the week, and score the squared error weighted by plays. Each metric gets the alpha with the lowest total error.
- Model: v5 with those alphas; nothing else changes (LinearRegression points model, walk-forward, trained on seasons < S).
- Baseline: v5 rebuilt the same way in the same run (checked against the stored v5 predictions).
- Judged on 2021–25 FBS-involved games: slope and ATS at the Bovada open, CLV = Bovada open → Bovada close, MAE on all
  games with a closing line. Paired bootstrap, 2,000 resamples of games. Rule as in the table above.

**F, DraftKings lookahead.**
- "Ratings cut off one week earlier": each week group uses ratings as of the previous week group's first kickoff (by
  time order), so last week's games are left out. The season's first group has nothing earlier and uses its own cutoff.
- The points model is v5 as trained on normal rows from seasons < S, applied to these lagged rows (what a live
  lookahead pick would have used).
- Games: 2023–25 FBS-involved with a DraftKings `spread_open`. Slope of (result − DK open) on (lagged line − DK open),
  bootstrap SE over games (2,000). "Moved toward us" = mean over 3+ gaps of sign(gap) × (Bovada open − DK open), on games
  with both opens.
- Reported as information only: ATS 3+ at the DK open, and normal (not lagged) v5's slope at the DK open.

## 9. NFL (pre-registered 2026-11-16, approved by the user before any NFL model result was seen)
No NFL opening lines exist in our data (nflverse gives closing lines only), so every NFL test is judged for
**accuracy at the close**, not edge. Research behind these choices: R1/R2 in `CLAUDE.md` (player data only).

### nfl-v1: team ratings only (the baseline for every NFL test)
- Same structure as college v5: opponent-adjusted ridge ratings (α = 1) on the seven metrics, then a linear points
  model per team (line = home − away, total = home + away). Features: offense and opposing-defense ratings, home
  (0 at neutral sites). No college-only inputs (FCS, recruiting, returning production, coach changes).
- **Settings grid (36 combinations):** recency half-life 4 / 6 / 8 / 12 weeks × last season's weight 0.25 / 0.5 /
  0.75 × fade over 4 / 8 / 12 weeks.
- **Chosen on 2017–19 only:** the combination with the lowest spread MAE over all 2017–19 games (walk-forward, points
  model trained on earlier seasons; no lines used). Ties go to the longer half-life. Then frozen.
- **2020:** its games feed the ratings, but its rows don't train the points model (no crowds, home field ≈ 0), and it
  is never evaluated.
- **Reported, not judged:** 2021–25 spread and total MAE vs the nflverse closing line, slope at the close, by season.
- **Result of the search (run 2026-11-16, 294 s): half-life 6, last-season weight 0.5, fade over 12 weeks**
  (2017–19 spread miss 10.460). Frozen. All 36 settings fell within 10.460–10.530, so the choice matters little; the
  longest fade (12) was best at every half-life and is the edge of the grid (not extended, as registered).
- **nfl-v1 backtest (2026-11-16), 2021–25, n=1,424, vs the nflverse close:** spread miss 10.220 vs 9.762; total miss
  10.644 vs 10.313; slope at the close −0.089 ± 0.092; ATS 3+ at close 51.3% ±4.2 (n=540, info). Behind the close in
  every season (0.09–0.65). Weeks 0–1 within 0.1–0.2 of the close. **Our line is too flat:** SD 4.0 vs 6.1 for the
  close, result-on-our-line slope 1.28 (close 1.05), correlation with the close 0.82.

### T-QB: starting-QB adjustment (vs nfl-v1)
- Starter = nflverse schedule `home_qb_id` / `away_qb_id` (the actual starter: a small, stated optimism, since late
  scratches are known only near kickoff).
- QB value = EPA per dropback above that season's replacement level (QBs outside the top 32 by dropbacks), shrunk
  with K = 410 dropbacks, from all his earlier games on any team (no games on or after the predicted game).
- Feature `qb_adj` = starter's value − the dropback-weighted value of the QBs in the team's games that feed its
  current ratings, using the same recency weights. `opp_qb_adj` likewise. The points model learns the weights.

### T-skill: skill-player absences (vs nfl-v1 + T-QB)
- Regular = mean share over his last 3 games for the team: RB ≥ 15% of carries + targets, WR/TE ≥ 12% of targets.
  Absent = flagged before game day: roster status `RES`, injury report Out/Doubtful, or off the team's roster.
  Game-day inactives (`INA`) are **not** used.
- Player value = shrunk EPA per game above replacement (RB per opportunity K = 640; WR K = 400; TE K = 205; replacement
  = outside the top 48 RB / 96 WR / 48 TE by volume), from earlier games only.
- Features: sum of absent regulars' values split by game of the absence (1st; 2nd–3rd; 4th+), and `returning` =
  value of regulars back after 3+ games out; each also for the opponent. The points model learns each weight.
- Diagnostic (not part of the rule): a 1st-game weight above 1.0 means an absence costs more than the player's own
  plays (the offense is built around him); weights falling toward 0 by the 4th+ game mean the ratings absorb it.

### Rule for T-QB and T-skill (accuracy adoption)
On 2021–25 (2020 excluded), against the nflverse closing line:
1. Spread MAE better pooled and in at least 4 of 5 seasons.
2. Slope at the close not down by more than 1 paired SE (paired bootstrap, 2,000 resamples of games).
3. Total MAE not worse pooled.
No variants after results. Two test models; adoption is "for accuracy" and never quoted as edge evidence.

### T-QB result (run 2026-11-16, scratch `t_qb.py`): **passed the accuracy rule**
2021–25, n=1,424, vs the nflverse close. Baseline reproduced stored nfl-v1 (mean |diff| 0.0025).
- Spread miss 10.220 → 10.141 (close 9.762); better in 4 of 5 seasons (2021 −0.21, 2022 +0.18, 2023 −0.03, 2024 −0.12,
  2025 −0.21). Total miss 10.644 → 10.568. Slope at the close −0.089 → −0.063 (Δ +0.026 ± 0.068).
- Games with a big QB difference (|qb_adj| > 0.1 either side, n=203): 10.77 → 10.35 (close 10.00).
- Line less flat: SD 4.03 → 4.79 (close 6.07); calibration slope 1.28 → 1.14.
- Learned weight (2025 training): 26.4 pts per 1.0 EPA/dropback of qb_adj (0.1 ≈ 2.6 pts); opponent's −5.8.
- Detail fixed before the run: replacement level for each season = the previous season's (no lookahead); a starter with
  no NFL dropbacks since 2016 = replacement level (0). Adopted for accuracy only; T-skill is judged against v1 + QB.

### T-skill result (run 2026-11-16, scratch `t_skill.py`): **rejected**
2021–25, n=1,424, baseline = nfl-v1 + T-QB (reproduced: 10.1405).
- Spread miss 10.141 → 10.249, better in 2 of 5 seasons (2021 +0.46, 2022 +0.08, 2023 −0.06, 2024 +0.09, 2025 −0.04).
  Total miss 10.568 → 10.598. Slope at the close −0.063 → −0.109 (Δ −0.046 ± 0.049). Fails 3 of 4 conditions.
- Data: 31,929 regular slots, 7,131 flagged absent, 1,000 returning; absent players' value mean 0.25, max 4.3 pts/game.
- Diagnostic weights (2025 training, points per 1 pt of the player's EPA/game): 1st game −0.63, 2nd–3rd −0.62,
  4th+ +0.03, returning −1.02 (wrong sign), opponent terms −0.4 to +0.3. **An absence costs about 0.6 of the player's
  own EPA, not more**, and nothing by the 4th game (the ratings have absorbed it). No support for "the offense is
  built around him" beyond his own plays. Detail fixed before the run: "returning" = his first 3 games back.
- Use: suggested override sizes only (≈ 0.6 × the player's EPA/game for the first 3 games out). No variants.

### T-CAL: stretch the NFL spread (pre-registered 2026-11-16, approved before running)
- Problem: nfl-v2's line is too flat (2021–25: SD 4.8 vs 6.1 for the close; result-on-ours slope 1.14).
- Model: spread × k, where k for season S = slope through the origin of the actual margin on nfl-v2's walk-forward
  spread over 2017 … S−1 (2020 excluded). Totals unchanged. One model, no hand-set constant, no by-week variant.
- Honesty note: the flatness was noticed on 2021–25, the judging seasons. Clean check: 2026 weeks 1–10 (≈149 games,
  never looked at for the NFL), replayed walk-forward with k from 2017–25, not saved.
- Rule (accuracy adoption), 2021–25 vs the nflverse close: (1) spread MAE better pooled and in ≥ 4 of 5 seasons;
  (2) slope at the close not down > 1 paired SE (2,000-game paired bootstrap); (3) 2026: paired change in spread MAE
  not worse than +1 paired SE. Info only: k by season, calibration slope and SD before/after, winner %, share of games
  under 3, Play-tier record at the close. Pass → nfl-v3 = nfl-v2 × k (accuracy only). Fail → no variants.
- Expected before the run: k ≈ 1.1–1.25, MAE gain of a few hundredths to ~0.1.
- **Result (run 2026-11-16, scratch `t_cal.py`): rejected.** k learned from earlier seasons came out **below 1**,
  not above: 0.92 (2021), 0.96, 0.94, 0.98, 1.02 (2025), 1.04 (2026). So the stretch mostly shrank the line further.
  2021–25 (n=1,424): spread miss 10.140 → 10.144, better in 2 of 5 seasons; slope at the close −0.063 → −0.058
  (Δ +0.005 ± 0.009); calibration slope 1.14 → 1.18, SD 4.79 → 4.61; winner % 62.3 = 62.3; Play tier 50.9% → 51.2%.
  2026 clean check (n=149): miss 9.683 → 9.688 (paired +0.005 ± 0.015; close 9.58); 2026 calibration slope 1.35.
  Fails (1); passes (2) and (3). No variants.
- What it shows (information, not a result to act on): the line wasn't too flat in the early backtest seasons
  (2017–20 predictions, made from 1–4 seasons of training data, were if anything too steep), and is too flat from
  2021 on (calibration 1.14; 2026 1.35). Flatness isn't stable over time, so a k learned from the past can't fix it.
  The cause is more likely in how the ratings or points model behave as training data grows (or the 17-game era).
  Next candidate if pursued: find that cause first (descriptive, no lines), then pre-register a fix.

### Why the NFL line is flat: descriptive look (2026-11-16, scratch `flat_cause.py`; our predictions vs results, no lines)
Calibration = slope of the actual margin on our spread (1.0 = right; above 1 = too flat).
- **Per season it's noisy:** walk-forward 0.79 (2017, trained on 1 season), 1.14, 1.18, 1.10, 1.14, 0.78 (2022), 1.21,
  1.44, 1.15, 1.35 (2026). One season's SE is about ±0.16, so most of the swing is noise around ≈ 1.15.
- **More training history → flatter:** the same 2021–25 games, predicted by points models trained on 2016–17 / –19 /
  –22 / –25: calibration 0.85 / 1.05 / 1.21 / 1.19, spread SD 5.6 / 5.1 / 4.7 / 4.8. The early backtest seasons looked
  steep because their points models were fitted on 1–3 seasons (overfit); with more data the real flatness shows.
- **Too flat even in-sample:** one model fitted on all of 2016–26 still has calibration 1.16–1.37 in 10 of 11 seasons
  (2022: 0.89). So it isn't the 17-game era or a change over time: the per-team points model under-states margins by
  design. Likely reason: each row uses only the team's offense and the opponent's defense, but good teams are good at
  everything; the team's own defense and the opponent's offense (field position, possessions) also drive its points
  (T-QB's learned opponent-QB weight, −5.8, is one sign of that). The margin is the difference of two rows that each
  miss half the matchup.
- **Too steep early, too flat late:** walk-forward by weeks of data, 2021–26: 0–2 weeks 0.89, 3–5 0.95, 6–9 1.17, 10+
  1.34 (2017–20: 0.64 / 0.80 / 1.27 / 1.20). One set of weights for the whole season averages a noisy early rating and
  a reliable late one.
- **The ratings themselves aren't the problem:** late-season SD of the points rating / SD of actual points per game is
  0.77–0.90 in every season, with no break at 2021.
- **Candidates to pre-register (not run):** (1) full matchup rows: add the team's own defense and the opponent's
  offense ratings to each row; (2) let the rating weights change with weeks played (an interaction with season
  progress). (1) addresses the in-sample flatness, (2) the early/late pattern.

### T-MATCH: full matchup rows (pre-registered 2026-11-16, approved before running)
- Baseline nfl-v2. Variant: + the team's own defense ratings (7 metrics) and the opponent's offense ratings (7), from
  the same weekly ratings; no new data, 0 calls. Same frozen settings, LinearRegression, walk-forward, 2020 out.
  All 14 inputs kept regardless of correlation (pairs |r| ≥ 0.95 reported, never dropped).
- Rule (accuracy), 2021–25 vs the nflverse close: (1) spread MAE better pooled and in ≥ 4 of 5 seasons; (2) slope at
  the close not down > 1 paired SE; (3) total MAE not worse pooled; (4) 2026 weeks 1–10 paired spread-MAE change not
  worse than +1 paired SE. Info: calibration and SD before/after, in-sample calibration (fit on 2016–25), calibration
  by weeks of data, winner %, under-3 share, Play-tier record at the close, learned weights.
- Expected before the run: in-sample calibration ≈ 1.2 → toward 1.0; spread SD 4.8 → toward 5.5; MAE −0.05 to −0.15;
  early-steep / late-flat not fixed. Pass → nfl-v3 (accuracy only); fail → no variants. 4th NFL model test.
- **Result (run 2026-11-16, scratch `t_match.py`): rejected on the season count (3 of 5).** No input pairs ≥ 0.95.
  2021–25 (n=1,424): spread miss 10.141 → 10.088 (2021 −0.16, 2022 +0.05, 2023 +0.02, 2024 −0.12, 2025 −0.06); total
  miss 10.568 → 10.549; slope at the close −0.063 → +0.003 (Δ +0.066 ± 0.060). 2026 check (n=149): 9.683 → 9.704
  (paired +0.02 ± 0.14), passes. Fails only (1b), 4 of 5 seasons.
- Info: **the diagnosis was right**: in-sample calibration 1.22 → 1.00; walk-forward 1.14 → 0.92 (now slightly steep);
  line SD 4.79 → 6.01 (close 6.07); winner % 62.4 → 64.2; games under 3 pts 42% → 35%; Play tier at the close
  51.0% → 50.7%; 2026 calibration 1.35 → 1.05. By weeks of data the new line is too steep early (0–2: 0.71, 3–5: 0.82,
  6–9: 0.84) and about right late (10+: 1.05), so the remaining problem is now the early-season one.
  Learned weights mix signs across related metrics (e.g. own defense EPA −15.8 and success rate +18.8), as expected
  with correlated inputs.
- **User decision (2026-11-16): keep the rule.** nfl-v2 stays; the weeks-played test is registered against nfl-v2.
  Any later combination of the two ideas is judged on the clean seasons (2026 on), not 2021–25.

### T-WEEK: rating weights that change through the season (pre-registered 2026-11-16, approved before running)
- Baseline nfl-v2. Variant: + p = min(weeks played, 17) / 17, and p × each of the 14 rating inputs (team offense 7,
  opponent defense 7); not for QB adjustments or home. Same frozen settings, LinearRegression, walk-forward, 2020 out.
  All 15 inputs kept (pairs |r| ≥ 0.95 reported only). 0 calls, nothing saved.
- Rule (accuracy), same as T-MATCH: (1) spread MAE better pooled and in ≥ 4 of 5 seasons; (2) slope at the close not
  down > 1 paired SE; (3) total MAE not worse pooled; (4) 2026 weeks 1–10 paired change not worse than +1 paired SE.
  Info: calibration by weeks of data before/after (the point of the test), overall and in-sample calibration, SD,
  winner %, under-3 share, Play tier at the close, learned early/late weights on the points ratings.
- Expected before the run: 10+ weeks calibration 1.34 → ≈ 1.1; early stays ≈ 0.9–1.0; SD 4.8 → ≈ 5.2; MAE −0.02 to
  −0.08; in-sample flatness mostly unfixed. Pass → nfl-v3 (accuracy only); fail → no variants. 5th NFL model test.
- **Result (run 2026-11-16, scratch `t_week.py`): rejected.** 2021–25 (n=1,424): spread miss 10.141 → 10.178, better in
  1 of 5 seasons (2021 only); total miss 10.568 → 10.618; slope at the close −0.063 → −0.082 (Δ −0.018 ± 0.028).
  2026 check: 9.683 → 9.813 (paired +0.13 ± 0.05, worse by 2.5 SE). Fails (1), (3) and (4).
- Info: late calibration did move (10+ weeks 1.34 → 1.21; early unchanged 0.87 / 0.96), but accuracy got worse.
  35 input pairs had |r| ≥ 0.95: p × rating is nearly p itself (r ≈ 0.99) because the ratings weren't centred before
  multiplying, so the learned early/late weights were unstable (e.g. opponent defense EPA −3.4 early, −28.3 late).
  That is an explanation, not a licence for a variant: a centred version would be a new idea, judged on 2026 on.

### T-HIST: nfl-v2 on 2006–2016 (run 2026-11-16, scratch `t_hist.py`; replication, not judged)
- Frozen nfl-v2 code and settings, data from 1999 (in memory, nothing loaded into the DB). Replay check on
  2016–25: mean |diff| vs stored nfl-v2 0.0025.
- 2006–2016, n=2,937, vs the nflverse close: spread miss 10.737 vs 10.557; slope +0.081 ± 0.089; calibration 1.23;
  line SD 4.76 vs 5.94; ATS 3+ 51.7% ± 3.5 (n=778), 88% on underdogs; total miss 10.723 vs 10.545.
- Expected beforehand: gap to the close 0.3–0.5 (was 0.18: missed), slope within 2 SE of 0 (held), calibration
  > 1.1 (held). The flat line is structural. 2006–2016 are now the clean judging seasons for NFL tests.
- Loader trap: 12 pre-2011 games have duplicate ESPN ids.

### T-MATCH on clean seasons (run 2026-11-16, scratch `t_match_clean.py`): **passed**
- Same inputs as T-MATCH, trained from 1999, judged once on 2006–2016 (n=2,937). Rule from
  `docs/nfl-audit-2026-11-16.md` section 6.
- Calibration 1.234 → 0.994 (gain 0.227 ± 0.063, 3.6 SE; bar 2.24). Spread miss 10.737 → 10.730 (−0.007 ± 0.030).
  Slope at the close +0.081 → +0.196 (Δ +0.115 ± 0.049). Total miss 10.723 → 10.707. All four conditions hold.
- Info: line SD 4.76 → 5.93 (close 5.94); 3+ picks on underdogs 88% → 67%; ATS 3+ 51.7% → 53.2% ± 3.4 (n=827);
  miss better in 6 of 11 seasons; calibration with 0–2 weeks of data 0.75 (too steep), 1.00–1.07 after.
- Candidate nfl-v3, for accuracy and calibration only. The slope is at the close and was not the test.

### T-QB2: QB value from full careers (run 2026-11-16, scratch `t_qb2.py`): **rejected**
- Careers from 1999, dropbacks faded by seasons old, draft-bucket prior under 300 dropbacks, starter from
  play-by-play. H = 2 seasons and K = 200 chosen on 2003–2010 by next-game error (K at the grid edge, not extended).
- 2011–2025 without 2020 (n=3,827), baseline nfl-v2 trained from 1999: spread miss 10.268 → 10.268 (+0.0005 ± 0.012);
  slope at the close +0.025 → +0.021; total miss 10.748 → 10.757; halves −0.002 (2011–19) and +0.005 (2021–25).
  Fails 3 of 4 conditions. Better in 7 of 14 seasons. No variants.
- Info: play-by-play and nflverse starters differ in 112 team-games since 1999. Rookie priors: round 1 about +0.08
  to +0.14 EPA/dropback above replacement, later picks about +0.03.

### T-OPEN (free data): nfl-v3 at the Monday line (DRAFT 2026-11-17, NOT approved, NOT run)
Replaces the paid version in `docs/nfl-audit-2026-11-16.md` section 6, test 1. Same question: does the NFL model know
anything the Monday market doesn't? No NFL model has been graded at any line other than roughly the close, so these
results are unseen. Seen so far: only how the Monday lines compare with the close (no model involved).

**Lines (fixed now).**
- *Bet time* = Monday 8:00 AM Eastern of game week (our 6:00 AM Mountain `odds_daily` snapshot, so live tracking can
  copy the rule exactly).
- *2018, 2019, 2021, 2022:* the last `line_history.csv` (TeamRankings consensus) spread quote at or before bet time. It must
  be timestamped after 7:00 PM Eastern on the previous Sunday (week 1: no such check). Otherwise it's a stale lookahead
  quote and the game is dropped.
- *2023–2025:* `nfl_line_moves` source `picksfootball`, snapshot `mon`. Its time of day is unknown. If the Monday cell
  is off the board or missing, the game is dropped (no Tuesday fallback; the fallback is reported as information).
- *Close (for line movement):* from the same source as the Monday line, to avoid mixing sources: the last
  `line_history` quote before kickoff, or picksfootball `gameday`. The nflverse close is reported beside it.
- Regular season only. 2020 out. Playoffs and 2026 weeks 1–10 are reported, not judged.
- Expected n: about 7 × 267, minus drops ≈ 1,800 games; about 450–550 3+ gaps.

**Model (fixed now).**
- nfl-v3 code and settings unchanged. Trained from 1999 in memory, as in T-HIST/T-MATCH clean; nothing is loaded into the DB.
- Ratings rebuilt for each game with only games that kicked off before bet time. That leaves out last week's Monday
  night game for the two teams that played in it.
- *Starter (no lookahead):* the team's starter in its previous game. Exception: if he is on IR (`RES`) in a roster week
  before this game, use the QB with the most dropbacks in that previous game other than him. Week 1 uses the previous
  season's last starter, under the same IR rule. The actual-starter version is reported as information only.

**Supported if both hold**, on 2018–25 without 2020. Paired bootstrap of games, 2,000 resamples.
1. The mean line move toward us from the Monday line to the same-source close, on gaps of 3+ at the Monday line, is at
   least 2.24 bootstrap SE above zero.
2. The slope at the Monday line, (result − Monday line) on (our line − Monday line) over all games, is above zero.

**Reported:**
- slope ± SE at the Monday line and at the close
- ATS 3+ and 5+ at the Monday line, at −110 since there are no prices; pushes excluded
- share of picks on underdogs, and results by line on/off 3 and 7
- everything split by era: line_history (2018–22) vs picksfootball (2023–25). If the two eras disagree in sign on
  measure 1, the result is flagged and does not pass.
- the actual-starter version, the nflverse close, playoffs, and 2026 weeks 1–10

**Then:**
- *Supported:* paper-track NFL picks at the live Monday 6:00 AM MT snapshot through 2027, under the college stopping rule
  (section 5C). No real bets on the NFL until that record exists.
- *Not supported:* the NFL tab drops tiers for good. The model stays a display and override tool.
- No variants after the result, including other bet times, other starter rules, other gap sizes or other seasons.

**Power (stated now).** About 1,800 games give a slope SE near 0.085, so the slope can't carry the test by itself.
Measure 1 has the power: in college it was about 0.56 pts at about 8 SE.

**Known weaknesses (accepted now):**
- The two eras use different sources: a consensus with a known time, then one site without a known time of day.
- The Monday line can't be bet at a known price.
- picksfootball's Monday value may sometimes come from later in the day than 8:00 AM.
- If supported, the 2027 paper record is the real test.

**Count.** One judged run. NFL models judged so far: the grid plus T-QB, T-skill, T-CAL, T-MATCH, T-WEEK, T-MATCH
clean, T-QB2. T-LOOK stays parked: its lookahead lines (sbro open 2016–21, picksfootball `open` 2023–26) have no
posting time.

### T-OPEN result (run 2026-11-17, scratch `topen/t_open.py`, 226 s, nothing written to the DB): **supported by the rule; no betting value shown**
Details fixed before the run:
- The points model is trained on the standard nfl-v3 rows (kickoff cutoff, actual starters) from 1999.
- Only the predicted games use bet-time ratings, bet-time QB values and the starter rule.
- IR check = status `RES` in the team's previous roster week.

Judged, 2018–25 regular season without 2020 (n = 1,750 games; 132 line_history games dropped: 84 stale quotes,
48 with no quote before bet time):

| Measure | Result | Bar | Pass |
|---|---|---|---|
| 1. Line move toward us, Monday → same-source close, 3+ gaps (n = 477) | **+0.388 ± 0.073 pts (5.3 SE)** | ≥ 2.24 SE | yes |
| 2. Slope at the Monday line | **+0.040 ± 0.101** | > 0 | yes (0.4 SE) |
| Eras agree in sign on measure 1 | line_history +0.466 ± 0.112, picksfootball +0.314 ± 0.098 | same sign | yes |

Reported (information only):
- **At the Monday line, the results don't follow the line move:**
  - ATS 3+ 50.0% ± 4.5 (n = 466); 5+ 47.2% ± 7.7 (n = 161); 66% of 3+ picks on underdogs.
  - The line moved toward us on 48% of 3+ gaps and away on 30%.
  - Slope by era: +0.086 ± 0.148 (line_history), −0.037 ± 0.142 (picksfootball).
- **By season**, measure 1 was positive in all 7 seasons (+0.25 to +0.55). The slope was negative in 5 of 7.
  ATS 3+ by season: 50.0 / 50.0 / 47.8 / 55.6 / 43.4 / 47.9 / 53.8%.
- **Accuracy 2018–25:** spread miss ours 10.216, Monday line 9.897, close 9.819. Our line SD is 5.78 against 5.83
  for the Monday line, so the line is no longer flat.
- **Starter rule:** it differs from the actual starter in 619 of 4,754 team-games (13%).
  - The actual-starter version (lookahead) gives move +0.673 (9.1 SE), slope +0.249 ± 0.113, ATS 3+ 53.0% ± 4.7.
  - The kickoff-time model gives +0.716, slope +0.275, 53.7%.
  - So most of the lookahead model's apparent value is QB news that becomes known during the week.
- **Other cuts:**
  - nflverse close instead of the same-source close: move +0.368 (4.6 SE).
  - Slope at the same-source close: −0.059.
  - Monday line on 3 or 7: move +0.256, ATS 42.3% (n = 78). Off 3 and 7: +0.416, 51.5% (n = 388).
  - With the Tuesday fallback: move +0.386, slope +0.006.
  - Playoffs 2018–25: n = 65, move +0.06.
  - 2026 weeks 1–10: n = 150, move +0.511 ± 0.215, slope +0.515 ± 0.339, ATS 3+ 56.8% (n = 44).

**Reading.**
- The rule is met, so by the registration nfl-v3 goes to a paper record at the live Monday snapshot through 2027,
  with no real NFL bets.
- The pass rests entirely on measure 1. Results at the Monday line show no edge: slope +0.04 ± 0.10, ATS 50.0%.
  That's the same pattern as college 2026 (CLV positive, ATS 50% at the open).
- **Caveat (after the fact, so it can't change the verdict):** measure 1 can be inflated by noise in the Monday line
  itself. A stale or one-off Monday number corrects toward the true line by the close, and any reasonable independent
  number sits nearer the true line than the noise does. It needs a benchmark before it's read as information the market
  lacked. Candidate follow-up, to be registered before running: the same measure for a no-skill benchmark (e.g. last
  week's close for the same matchup, adjusted for home field) on the same games.

### T-OPEN-B: is the line move more than Monday-line noise? (DRAFT 2026-11-17, NOT approved, NOT run)
**Question.** T-OPEN found the line moves +0.39 pts toward nfl-v3 between Monday and the close, but results at the
Monday line show nothing. If the Monday number is noisy (a stale consensus quote, or a single site's value at an
unknown hour), any sensible line built without that noise will appear to "see the line move toward it". This test
asks whether nfl-v3 knows anything about the move beyond what the market itself said before Monday.

**Benchmark (fixed now): B1, a market-implied line.** It has no football information beyond earlier closing lines.
- *Fit:* least squares of earlier nflverse closing spreads on team ratings plus a home-field term:
  close = R_away − R_home − H·(not neutral). Ridge α = 1, as in `cfb/ratings.py`.
- *Games used:* only games that kicked off before bet time.
- *Weights:* exactly as nfl-v3's ratings (`SETTINGS`: half-life 6 weeks, last season's games at weight 0.5^(age/6)
  with age from `rating_args`, fading to 0 over 12 weeks played). Week 1 uses last season only.
- *Prediction:* B1's spread for the game = R_away − R_home − H (H = 0 at neutral sites).
- B1 never sees our model, the Monday line, results or anything after bet time.

**Games and lines.** Exactly T-OPEN's judged set: the same 1,750 games, Monday lines and same-source closes, 2018–25
regular season without 2020. No new data.

**Main test.** One regression over all 1,750 games, with move = close − Monday line:

  move = a · (ours − Monday) + b · (B1 − Monday) + c

Supported if **a ≥ 2.24 bootstrap SE above zero**. Paired bootstrap of games, 2,000 resamples. That means nfl-v3's
disagreement with Monday predicts the move even after allowing for the market's own earlier view.

**Reported:**
- B1's own measure 1 (move toward B1 on its 3+ gaps), beside nfl-v3's +0.388.
- The same two-gap regression with result − Monday as the outcome (does our gap predict results once B1 is in?).
- Both eras separately; how often B1 and nfl-v3 are on the same side.
- B1's accuracy against the Monday line and the close.

**Expectation, written now.** If Monday-line noise drives T-OPEN, B1's measure 1 will be similar to ours (0.3–0.5)
and *a* will be small. If nfl-v3 adds information, *a* stays clearly positive with B1 in the regression.

**Then (proposed; needs your agreement because it changes what T-OPEN's pass leads to):**
- *Supported:* build NFL paper-tracking at the live Monday snapshot for 2027, as T-OPEN's rule says.
- *Not supported:* don't build it. The NFL tab drops tiers for good, and the model stays a display and override tool.
  T-OPEN's line-move result is recorded as explained by Monday-line noise.
- No variants afterwards: no other benchmarks, weights, seasons or gap sizes.

**Count.** One judged run. NFL judged tests after this: nine.

### T-OPEN-B result (run 2026-11-17, scratch `topen/t_open_b.py`, nothing written to the DB): **supported**
- *Replication first:* the rebuilt game set and lines reproduce T-OPEN exactly (n = 1,750, measure 1 +0.388).
- **Main test:** move = a·(ours − Monday) + b·(B1 − Monday) + c gives **a = +0.087 ± 0.014 (6.1 SE; bar 2.24)**,
  b = −0.020 ± 0.012. Both eras are positive: line_history +0.112 ± 0.021 (5.4 SE), picksfootball +0.061 ± 0.020 (3.1 SE).
- **B1's own measure 1:** +0.103 ± 0.061 (n = 588 3+ gaps), against nfl-v3's +0.388. By era: +0.055 and +0.160.
  The expectation written for the noise explanation (B1 about 0.3–0.5, *a* small) did not happen.
- **Results:** with result − Monday as the outcome, a = +0.032 ± 0.111 and b = +0.015 ± 0.104. Our gap still
  doesn't predict results at the Monday line, but that SE is too large to rule out a modest effect.
- **Other information:**
  - B1 and nfl-v3 pick the same side of the Monday line in 63% of games (72% on our 3+ gaps), with gap correlation 0.45.
  - Spread miss: ours 10.216, B1 10.224, Monday 9.897, close 9.819.

**Reading.** The Monday-to-kickoff move toward nfl-v3 is not Monday-line noise. The market's own earlier view
explains none of it (b ≈ 0), so nfl-v3 anticipates where the market goes during the week, at about 9% of its gap.
What isn't shown is that this turns into wins at the Monday price (slope +0.04 ± 0.10, ATS 50.0%). Per the agreed
consequence, NFL paper-tracking at the live Monday snapshot is built for 2027. The paper record, not these
backtests, decides whether NFL picks are ever bet.

### H-STAKES: late-season stakes mismatch (pre-registered 2026-11-23, approved by the user as written the same day; Stage 1 run the same day: failed)
From the exploratory look on 2026-11-16 (scratch `nfl_situations.py`, nflverse closes **1999–2025**): late in the
season, a team at ≤ .350 playing one at .500+ covered 47.6% ± 4.6 (n = 445, −1.5 pts vs the close). The user decided
the same day that this deserves a pre-registered test with a standings-based measure instead of the record proxy,
judged on seasons that exploration didn't touch. Nothing below has been computed against a line or a result. Seen so
far: only how many games each cut would give (counts from standings of earlier games, 2021–25, 2026-11-23).

**Question.** In the last six weeks of the regular season, does a team that is effectively out of the playoff race do
worse against the line than an opponent that is still in it? This is a question about the market, not about our model.

**Judging seasons (decided by the user, 2026-11-23): both, and they must agree.**
- *Stage 1:* 1978–1998, regular season, without 1982 and 1987 (strike seasons). These are the clean seasons: before
  the exploration's 1999 start, with complete closing lines in `reference/spreadspoke_scores.csv` (224–240 games a
  season). 19 seasons. Can be run this winter.
- *Stage 2:* the live seasons 2026 (weeks 13–18) and 2027–28, same rule with the 7th seed, graded at the Monday
  bet-time line (`pick_results` 'first' rule for NFL; the close reported beside it). Judged once, after the 2028
  regular season. About 100 games: SE ≈ 1.3 pts, so it can't confirm the size; it guards against a sign flip.
- Why both: the 1978–98 market may have been less efficient than today's, so a pass there alone doesn't show the
  effect still exists.

**Definitions (fixed now).**
- *Late season:* the last six week numbers of each regular season (last week − 5 to last week; byes make the week
  count differ from the game count: e.g. weeks 13–18 in 2026, weeks 11–16 in 1978–89).
- *Standings* before each week's first kickoff, from final scores of earlier games only. Win share = (wins + ½ ties) /
  games. GB(a, b) = ((W_b − W_a) + (L_a − L_b)) / 2, ties counted as half a win and half a loss.
- *Playoff line:* the last playoff seed in the team's conference by win share, ignoring tiebreakers:
  5th seed 1978–89, 6th 1990–98. Divisions and conferences per season from a hand-checked alignment table built before
  anything is graded, cross-checked by the schedule (division rivals meet twice).
- *Out:* GB to the last seed ≥ games left − 2, AND GB to the division leader ≥ games left − 2, AND GB to the last seed
  ≥ 2. (In words: even winning out, it needs the teams ahead of it to collapse.)
- *Alive:* GB to the last seed ≤ 1, AND it hasn't effectively clinched: its lead over the first team outside the
  playoff line is less than games left. (A clinched team may rest starters; that is a different question.)
- *Qualifying game:* one team Out, the other Alive. Neutral sites included; ties on the line (pushes) excluded.
- *Line:* the spreadspoke closing spread. *Outcome:* the Out team's margin against the line (positive = it covered).

**Stage 1 passes if both hold** (1978–98):
1. The mean margin against the line of the Out team is below zero by at least **2.13 SE** (one-sided; user's choice:
   the NFL judged family becomes 3 with N-TOT-B1 and nfl-v3-wk, which keep their registered 1.96). SE from the
   game-level SD.
2. Same sign in both halves of the window (1978–88 and 1989–98).

**Supported only if Stage 2 agrees:** the live mean margin of Out teams at the Monday line, 2026–28 pooled, is below
zero (sign only, no SE bar).

**Reported, not judged:**
- cover % with its ± (pushes out); the strict cut (GB > games left, division too) and the looser exploratory proxy
  (≤ .350 vs ≥ .500) on the same seasons; by season; home vs away Out teams; totals (O/U) in the same games
- *Live:* the same rule (7th seed since 2020) on 2026 weeks 13–18 and 2027–28 at the Monday bet-time line (`pick_results` 'first' rule) and
  at the close, every season
- expected n: about 25–30 games a season → about 500–550 (SE ≈ 0.55 pts, so −1.5 pts would be about 2.7 SE)

**Then:**
- *Stage 1 passes:* a "stakes" tag on the NFL predictions page for qualifying games, labelled provisional, tracked with
  the NFL paper record. Not used for bet selection until Stage 2 agrees.
- *Supported (both stages):* the tag becomes a bet-selection input for the NFL paper record (like Test L). It does not
  enter nfl-v3; a model feature would need its own accuracy test.
- *Stage 1 fails, or Stage 2 disagrees:* dropped. No variants after either result: no other cuts, weeks, eras or
  seasons.

**Count.** Two judged looks (Stage 1 once, Stage 2 once after 2028), 0 API calls, no paid data. Stage 1 writes nothing to
the DB; Stage 2 needs the live tag, built only if Stage 1 passes.

### H-STAKES Stage 1 result (run 2026-11-23, scratch `hstakes/stage1.py`, under 1 s, nothing written to the DB, 0 calls): **fails → dropped**
- *Alignment first (step A, before grading):* hand table of pre-2002 divisions by franchise (CAR, JAX from 1995; BAL
  replaces CLE in 1996), checked against every schedule: 0 problems (all teams 16 games; every pair of division rivals
  met exactly twice; every favourite id is one of the game's two teams). 30 non-division pairs also met twice (the old
  fifth-place schedule), which is why divisions can't be inferred from the schedule alone.
- **Judged:** n = 462 Out-vs-Alive games (10 pushes out). Out team's mean margin against the close **+0.41 ± 0.60
  (+0.68 SE; bar −2.13)**. Halves: 1978–88 +0.63, 1989–98 +0.18. Both conditions fail; the sign is the opposite of the
  hypothesis.
- **Reported:** Out teams covered 53.9% ± 4.5. Strict cut (n = 197) +0.47 ± 0.93; the exploratory proxy (≤ .350 vs
  ≥ .500, n = 391) −0.06 ± 0.68; Out at home +1.07 ± 0.85, away −0.30 ± 0.84. Totals in these games: actual − O/U
  +1.43 ± 0.69, over 53.4% (information only). By season the mean ranged from −5.4 to +7.8 (n = 16–31 a season).
- **Reading.** On 19 seasons nobody had looked at, teams out of the race did not do worse against the line than teams
  still in it. The −1.5 pts seen in the 1999–2025 exploration was most likely selection noise. Per the registration:
  dropped, no variants, no Stage 2, no stakes tag.

### nfl-v3-wk: centred weeks-played interactions (pre-registered 2026-11-25, approved by the user; before any nfl-v3-wk result)
- **Why:** nfl-v3 is too steep with 0–2 weeks of data (0.75 on 2006–16) and flatter late, because one set of rating
  weights serves the whole season. T-WEEK tried weights that change with weeks played and failed because the ratings
  include the regression intercept, so p × rating was nearly p (r ≈ 0.99). Centring both fixes that (built and checked
  2026-11-25: |r| of each new column with its own rating ≤ 0.12). New idea, so T-WEEK's rejection doesn't block it.
- **Model (fixed, as built in `cfb/nfl_model.py`):** nfl-v3 + `progress` = min(weeks played, 17)/17 − 0.5, + 28 columns
  = (rating − mean of that rating over every team rated at the same cutoff) × progress, for **all 28** of nfl-v3's
  ratings (offense, opponent defense, own defense, opponent offense; user's choice 2026-11-25). QB and home columns not
  interacted. Frozen SETTINGS, LinearRegression, walk-forward, 2020 out of training. All columns kept (pairs ≥ 0.95
  reported, never dropped).
- **Calibration error (CE):** weeks-played buckets b ∈ {0–2, 3–5, 6–9, 10+}; cal_b = OLS slope of the actual margin on
  our spread in bucket b; CE = Σ_b n_b (cal_b − 1)² / Σ_b n_b (as EARLY-1). Paired season-week bootstrap, 2,000.
- **Stage 1, a gate on the clean seasons (one run, not a judged pass):** pre-2016 nflverse data rebuilt in scratch only
  (never loaded into the DB: `nfl_qbs.py` reads every `nfl_qb_games` row), training from 1999, judged 2006–2016, both
  models on the same rows. Rebuild check before anything is graded: replay of 2016–25 vs stored nfl-v3 backtest, mean
  |diff| < 0.01; season stats checked as in T-HIST (a broken season is dropped before results). **Goes on to 2027 if
  both hold:** (a) CE lower by ≥ 1 paired SE; (b) spread MAE not worse by more than 1 paired SE. Reported: cal_b by
  bucket, MAE by bucket, total MAE, slope at the close, line SD, by season. **Fails → dropped before 2027**, removed
  from `paper.NFL_VERSIONS`, the NFL family drops to 1 (N-TOT-B1 keeps its registered 1.96). No variants.
- **Stage 2, judged over 2027–28 (registered family, bar 1.96; 2.24 from 2026-11-27, see "2027 NFL family"):** paper rows from `paper_predictions`, the last row
  saved before the NFL bet time (first Monday 6:00 AM MT of game week), every 2027–28 game with a final score.
  **Supported** if (1) CE lower than nfl-v3's by ≥ 1.96 paired SE, and (2) spread MAE not worse by more than 1 paired SE.
  Reported: Δ line-move slope (Monday → close), total MAE, cal_b. Supported → candidate to replace nfl-v3 for accuracy
  and calibration (NFL picks stay paper unless decided separately). Not supported → dropped for good.
- **Power, stated now:** T-MATCH's calibration gain on 2006–16 had SE 0.063; two live seasons (~570 games) give roughly
  2.3× that. Only a large calibration fix can pass Stage 2.

### nfl-v3-ss: state-space (Kalman) ratings for the NFL (pre-registered 2026-11-25, approved by the user as written; NOT run)
- **Amended 2026-12-01 (user, before any 2027 data exists; §12.7):** Stage 2 is judged over **2028–29**, not 2027–28,
  to respect the judged tier's cap of 2 challengers per judging season (2027 holds nfl-v3-wk and N-TOT-B1). If Stage 1
  passes and it is built in time, it runs in 2027 as a shadow (reported only). Everything else below is unchanged.
- **Why:** college's T2(b) was the most accurate model tested (spread MAE −0.094, 5 of 5 seasons; late calibration
  1.06 → 0.98) and failed only the fixed betting bars. NFL results are accuracy-only anyway (no bettable opener in the
  history), and nfl-v3's problems are calibration by weeks and a noisy early rating, which a filter addresses directly
  (it learns the weight on old games and on last season per metric instead of one half-life).
- **Model, per metric (all 7 of nfl-v3's, from the same play-by-play metrics), copied from T2(b) without FCS terms:**
  y = μ + o[team] + d[opponent] + h·home + e, noise variance r × (mean plays ÷ this game's plays); state o, d for all
  32 teams plus μ, h, updated jointly game by game in kickoff order (full covariance); weekly drift + q per team rating,
  globals q/100; between seasons o, d → ρ × end value, variance → ρ² × end variance + p₀. Ratings at each week's cutoff
  = filtered means from games before it, off = μ + o, def = μ + d, same column names, so nfl-v3's points model (28
  ratings + QB + home) is unchanged except for its inputs. 2020 rated but not used to train the points model.
- **Parameters:** y scaled by each metric's SD, r = 1; per metric q ∈ {0.001, 0.005, 0.02}, p₀ ∈ {0.05, 0.15, 0.4},
  ρ ∈ {0.4, 0.6, 0.8}, chosen by the smallest one-step-ahead squared error of the metric itself on **2001–2005**
  (1999–2000 burn-in). No score, spread or line of 2006 on is used to choose anything. Edge values reported, not re-run.
- **Stage 1, judged once on 2006–2016 (amended 2026-11-27: bar 2.24, see "2027 NFL family"; registered as 2.13: the NFL family becomes 3 with N-TOT-B1 and nfl-v3-wk, which keep
  1.96, as H-STAKES did):** same scratch rebuild and replay check as nfl-v3-wk, points model trained from 2000 on
  earlier seasons only, baseline nfl-v3 on the same rows. **Passes** if all hold: (a) spread MAE lower by ≥ 2.13 paired
  SE (season-week bootstrap, 2,000); (b) CE (as nfl-v3-wk) not worse by more than 1 paired SE; (c) slope at the close
  not down by more than 1 paired SE; (d) total MAE not worse by more than 1 paired SE. Reported: chosen parameters,
  one-step-ahead error vs nfl-v3's ridge ratings on 2001–05, MAE by weeks bucket and by season, line SD, 3+ gaps at the
  close. Fail → state-space ratings on the NFL don't-retry list.
- **Stage 2, 2027–28 (sign check):** pass → paper version `nfl-v3-ss` from 2027 week 1 with the Stage 1 parameters
  frozen; supported if spread MAE is lower than nfl-v3's over 2027–28 at the Monday bet-time rows, and Δ line-move slope
  (Monday → close) ≥ −1 paired SE. Supported → candidate to replace nfl-v3 for accuracy; otherwise dropped.
- **Expected before the run:** MAE −0.03 to −0.10 (college −0.094; NFL SE on 2006–16 ≈ 0.03, so a college-sized gain is
  ≈ 3 SE), late calibration closer to 1, early calibration unchanged.
- **Effort:** scratch research build (shares nfl-v3-wk's 1999–2015 rebuild; college's `paper_features.state_space_rows`
  as the template), nothing in the app until Stage 1 passes; then an NFL row builder in `paper.py`.

### N-WX: forecast weather and the NFL totals move (pre-registered 2026-11-27, approved by the user)
- **Source:** Borghesi (2008, *Applied Financial Economics* 18(12), abstract only).
  - Heat, wind and rain cut NFL scoring, and bettors under-estimate it.
  - An expected-weather under strategy beat 52.38% out of sample (1984–2004). No retest since.
  - It is the only NFL candidate that passed the one-season power check (plan-2027.md section 9.3).
- **Forecast at bet time (built 2026-11-27):**
  - The 5:30 AM MT NFL weather job links next week's games to stadiums from ESPN's week scoreboard and forecasts 9 days
    ahead. So Monday's run covers the whole game week before the 6:00 AM snapshot.
  - The forecast used is the game's `weather_forecasts` row with `fetched_at` before the NFL bet time (the first
    4+-book save from Monday 6:00 AM MT of game week).
  - A row fetched later (e.g. a manual re-run that overwrote it) is not used: that game is left out (count reported).
- **Tag (frozen):**
  - Games: 2027 NFL games (regular season and playoffs) at an open-air stadium (`venues.dome` false; ESPN marks
    retractable roofs indoor).
  - Tagged if that row shows `wind_mph` ≥ 15, `gust_mph` ≥ 25 or `precip_in` ≥ 0.1 (kickoff hour + 3 h averages,
    total rain).
  - Open-air games with a row and none of these are untagged.
- **Judged (bar 2.24, NFL family):**
  - Move = last pre-kickoff median total − bet-time median total (our snapshots).
  - Δ = mean move (tagged) − mean move (untagged).
  - **Supported** if Δ < 0 and |Δ| ≥ 2.24 × SE (week bootstrap, 2,000).
- **Reported:**
  - The under record at the bettable number and price at bet time (tagged).
  - Mean (result − nfl-v3 total), tagged vs untagged.
  - Whether the tag adds to N-TOT-B1's move regression (the tag's coefficient with nfl-v3's total gap and B1-total's
    gap in).
  - The reversal check on tagged games.
  - Counts by condition.
- **Power, stated now:**
  - Monday → game-day total move SD: 1.46 pts (picksfootball 2023–26, n = 955).
  - 25–35 tagged games a season → SE ≈ 0.25–0.29 on the tagged mean (the untagged side adds little) → detectable
    |Δ| ≈ 0.6 pts.
  - Plausible effect: 0.5–1.5 pts, so this is borderline.
- **Outcomes:**
  - **Supported:** an NFL totals timing tag for 2028 (NFL picks stay paper unless decided separately).
  - **Not supported:** dropped.
- **First check:** the 2026-11-30 5:30 AM run should save rows for all of week 13's open-air games. This is a
  shakedown; 2026 is not judged.

### 2027 NFL family (amended 2026-11-27 by the user, before any 2027 game and before either Stage 1 was run)
**Amended 2026-11-29 (§11.5):** week-clustered NFL tests use t(G − 1) at α = 0.0125 instead of z = 2.24.
- **Judged NFL items, one family of 4:**
  - N-TOT-B1 (2027, plan-2027.md section 8.3)
  - nfl-v3-wk Stage 2 (2027–28)
  - nfl-v3-ss Stage 1 (2006–16, not run)
  - N-WX (2027)
- **Bar:** one-sided Bonferroni at 5% → **2.24** for each, replacing their registered 1.96 / 2.13.
- **Unchanged:** nfl-v3-wk's Stage 1 gate (≥ 1 SE) and nfl-v3-ss's Stage 2 sign check.
- If an item is dropped (e.g. a Stage 1 fails), the bar stays 2.24.

### NFL plan of 2 (pre-registered 2026-12-01, approved by the user with body clock for Pacific and Mountain teams; NOT run): T-SPOT and T-CPOE
**RESULTS (each run once 2026-12-07, `research/dec7/t_spot.py` / `t_cpoe.py`, logs `*-2026-12-07.log`): both FAIL the NFL
accuracy rule → no variants.** Rebuilt nfl-v3 baseline 2021–25 (1,424 games with the nflverse close): spread MAE 10.083
(stored 10.088; the 2026-11-25 reload), total 10.540.
- **T-SPOT:** flags 2021–25 short_week 6.4%, off_bye 6.3%, body_clock 3.0% of rows. Spread MAE 10.083 → 10.096, better
  in 0 of 5 → FAIL; slope at the close Δ −0.74 SE (pass); total MAE 10.540 → 10.569 (worse) → FAIL. Reported:
  coefficients (2025 model) short_week +1.67, off_bye +0.18, body_clock −0.13, opp_short_week −1.49, opp_off_bye −0.37,
  opp_body_clock −0.15 (the short-week sign is the opposite of college's −3.9); Monday line 2023–25 slope +0.270 →
  +0.269; ATS 3+ at the close 51.0% → 51.0%.
- **T-CPOE (actual starter, judged):** split-half r 0.413 on 208 QB-seasons 2016–20 (median half 225 attempts) → K =
  319; cpoe_adj SD 1.336, corr with qb_adj 0.851. Spread MAE 10.083 → 10.100, better in 2 of 5 → FAIL; slope Δ +0.07 SE
  (pass); total 10.540 → 10.546 (worse) → FAIL. Reported: coefficients cpoe_adj −0.201, opp +0.128 (wrong-signed:
  largely collinear with qb_adj); ATS 3+ at the close 51.0% → 49.9%.
- **T-CPOE re-reported, previous-game starter (not judged):** 440 team-games differ from the actual starter (IR exception
  3). Baseline 10.268 → 10.292 (1 of 5), slope Δ −1.05 SE, total worse: FAIL on every part.

Ideas from the 2026-12-01 data inventory (CLAUDE.md, NFL drives): the two cheapest untested NFL inputs. Nothing has been
looked at for either question (no results, lines or model output by rest, travel or CPOE). Both are backtest tests of
the live model's inputs, so they are **not** in the 2027 NFL family; this plan has 2 judged items.
- **Shared setup:** baseline nfl-v3 exactly as live (`nfl_model.FEATURES`, 2016+ training, walk-forward by season),
  rebuilt on today's DB for baseline and candidate alike (stored nfl-v3 backtest rows predate the 2026-11-25 nflverse EPA
  reload). Judged 2021–25 (2020 excluded), against the nflverse closing line. Replay check before judging: the rebuilt
  baseline's 2021–25 MAE reported beside the stored nfl-v3 figure (10.088; differences expected from the reload).
- **Rule (the NFL accuracy rule, "Rule for T-QB and T-skill", unchanged):** 1. spread MAE better pooled and in at least
  4 of 5 seasons; 2. slope at the close not down by more than 1 paired SE (paired bootstrap, 2,000 resamples of games);
  3. total MAE not worse pooled. Pass = all three, labelled "accuracy", never edge evidence; what a pass earns (a
  candidate for the 2027 NFL model under the plan's no-harm check, or nothing) is the user's call after the result.
- **Reported, not judged:** both coefficients (points per unit); the Monday-line check where Monday lines exist (2023–25,
  picksfootball): slope at Monday and the line move toward us, as T-OPEN; ATS 3+ at the close.
- **No variants after results** (other cut-offs, other K, interactions, other seasons).
- **When:** once each, after T-TOP (end of the Dec 7 queue). Separate scripts, read-only.
- **Decided by the user before any run (2026-12-01):** short week ≤ 5 days and bye ≥ 12 days as drafted; body clock
  widened from Pacific-only to Pacific and Mountain teams.

#### T-SPOT: rest, byes and body clock
- **Question:** do NFL schedule spots move a team's points beyond what nfl-v3 knows? Expected: little (the college
  version, Round 3, was priced in and lowered ATS); the NFL market is sharper still.
- **Data (0 calls):** `nfl_schedule_info` (nflverse games.csv `home_rest` / `away_rest`, schedule facts known weeks
  ahead: no lookahead), `games.start_time`, `games.neutral_site`. Team time zones: a fixed table of each team's home
  stadium zone (Pacific: LAR, LAC, LV/OAK, SF, SEA; Mountain: DEN, ARI (Arizona counted as Mountain all year);
  Central: CHI, DAL, GB, HOU, KC, MIN, NO, TEN; the rest Eastern), written into the script before running.
- **Columns (fixed now), each for the team and its opponent (`opp_` prefix), 6 in all:**
  - `short_week` = rest ≤ 5 days; `off_bye` = rest ≥ 12 days;
  - `body_clock` = the team's home zone is Pacific or Mountain, the game's zone (the home team's, non-neutral games
    only) is Eastern, and kickoff is before 14:00 Eastern.
- **Candidate:** nfl-v3 + those 6 columns, same LinearRegression points model.

#### T-CPOE: QB accuracy in the starting-QB adjustment
- **Question:** does completion percentage over expected, steadier week to week than EPA, add to the starting-QB
  adjustment (T-QB)? Expected: a small accuracy gain at most; T-QB2 (careers) added nothing.
- **Data (0 calls):** nflverse play-by-play `cpoe` on pass attempts with `passer_player_id` (the same files the NFL load
  reads; computed in the script, nothing written).
- **Value (fixed now):** a QB's CPOE value = his attempt-weighted mean CPOE over earlier games (same ordering and season
  rules as `nfl_qbs.QBs.value`), shrunk toward the replacement level (mean CPOE of QBs outside the top 32 by dropbacks
  that season, as `replacement_levels`) with K attempts, where **K = the attempts at which split-half reliability is
  0.5, measured on 2016–20 QB seasons (odd vs even attempts) before the run** and reported.
- **Columns:** `cpoe_adj` = the starter's CPOE value minus his team's recent QBs' value (the same construction as
  `qb_adj`, same settings), and `opp_cpoe_adj`. **Candidate:** nfl-v3 + those 2 columns.
- **Starter rule:** graded with the actual starter like T-QB (accuracy at the close is fair: the market knows him by
  kickoff). Because T-QB's gain vanished with the previous-game starter (§12.6), the result is also **re-reported with
  the previous-game starter (IR exception, as T-OPEN)**, reported only.

### NFL carry-over plan of 3 (written 2026-12-07 before any NFL number for these questions; approved by the user 2026-12-07; all three run: N-TOP fail, N-COACH fail, N-LUCK not supported): N-TOP, N-COACH, N-LUCK
Three college ideas tried on the NFL, as the user asked on 2026-12-06 (time of possession tested on its own, whatever
T-TOP's college result: "the leagues are different enough").
- **Clean check.** No NFL result, line or model output has been looked at by possession share, coach change or luck.
  Seen: NFL possession on team pages and in the Overrides "Drive form" (display only, never against results or lines);
  the college results of T-TOP (fail today), v5's coach-change feature and Test L (supported); T-OPEN's Monday vs close
  comparison (no luck involved). nflverse's coach columns have never been read.
- **Shared setup (as the NFL plan of 2):** baseline nfl-v3 exactly as live (`nfl_model.FEATURES`, 2016+ training,
  walk-forward by season), rebuilt on today's DB for baseline and candidate (replay reported beside the stored 10.088;
  the plan of 2 rebuilt it at 10.083). Judged 2021–25 (2020 out), regular season and playoffs, vs the nflverse close.
- **Judged items: 3.** N-TOP and N-COACH are backtest tests of live-model inputs under the NFL accuracy rule (no SE bar
  beyond its no-harm check), like T-SPOT / T-CPOE, so they are not in the 2027 NFL family. N-LUCK is a market test with
  its own bar (below). None uses 2026.
- **No variants after results** (other windows, shrinkage, cut-offs, books, seasons, interactions).
- **When:** once each, after approval. Separate read-only scripts (`research/dec7/n_top.py`, `n_coach.py`, `n_luck.py`),
  `--count` first.
- **Decided by the user before any run (2026-12-07):** N-LUCK's bar = t(G − 1) at one-sided α = 0.0125 (≈ 2.24, the
  college Test L strength); N-COACH kept as a judged item despite its low power.

#### N-TOP: possession share as an nfl-v3 input
**RESULT (run once 2026-12-07, `research/dec7/n_top.py`, log `n_top-2026-12-07.log`): FAIL → no variants.**
- 5,490 rows, top_share SD 0.0234, time_ok 99.3–100% of team-games. Baseline replay 10.083 (stored 10.088).
- Spread MAE 10.083 → 10.103; by season +0.007 / +0.023 / +0.045 / +0.037 / −0.009: better in 1 of 5 → FAIL. Slope at
  the close +0.010 → −0.028, Δ −0.0384 ± 0.0231 = −1.66 SE (limit −1) → FAIL. Total MAE 10.540 → 10.585 (worse) → FAIL.
- Reported: coefficients per SD top_share +0.15, opp_top_share −0.04 (2025 model); Monday line 2023–25 slope +0.270 →
  +0.230, move toward us on 3+ gaps +0.545 → +0.586; ATS 3+ at the close 51.0% → 51.4%.
- Possession share fails in both leagues (college T-TOP the same day).
- **Feature (T-TOP's, unchanged):** `top_share` = the team's mean possession share (possession_s / (possession_s +
  defense_s), view `team_game_drives`, `time_ok` games; overtime drives count 0 there for both leagues) over its earlier
  games this season (regular and postseason, kicked off before this game), shrunk toward last season's mean share with
  k = 3 games of prior; no last season → 0.5. `opp_top_share` = the opponent's. **Candidate:** nfl-v3 + both.
- **Rule:** the NFL accuracy rule (spread MAE better pooled and in 4 of 5 seasons; slope at the close not down by more
  than 1 paired SE, 2,000 game resamples; total MAE not worse pooled). Pass = accuracy only; what it earns is the
  user's call.
- **Reported:** coefficients (points per SD); `time_ok` share by season; the Monday-line check (2023–25: slope at
  Monday, move toward us on 3+ gaps, as the plan of 2); ATS 3+ at the close.
- **Expected:** little. College failed today; NFL possession is driven by score state and play-calling the ratings
  already see.

#### N-COACH: mid-season head-coach change as an nfl-v3 input
**RESULT (run once 2026-12-07 after the amendment, `research/dec7/n_coach.py`, log `n_coach-2026-12-07.log`): FAIL → no variants.**
- 22 changes 2016–25 (17 from the file, 5 hand corrections), flagged team-games 3–28 per season. Baseline 10.083.
- Spread MAE 10.083 → 10.094; by season −0.019 / +0.056 / +0.019 / −0.001 / +0.002: better in 2 of 5 → FAIL. Slope at
  the close Δ −0.16 SE → pass. Total MAE 10.540 → 10.545 (worse) → FAIL.
- Reported: coefficients coach_change +0.05, opp_coach_change +0.65 (2025 model; no college-like penalty). Affected
  team-games 2021–25 (n 87): MAE 10.534 → 10.748; **nfl-v3's bias in affected games −0.02 pts** (the changed team's actual
  minus our margin; college v4 was −3.3), candidate +1.69. ATS 3+ at the close in affected games 17–11 / 20–14 (n 28 / 34).
- Use: nfl-v3 needs no override for an NFL in-season coach change (unlike college v5's feature).
**AMENDED 2026-12-07 by the user, before the run (only counts and the change list seen, no result):** nflverse
`games.csv` lists one coach per team for every 2024 and 2025 team-season and misses Carolina 2019, so 2 of the 5 judged
seasons would carry no flags. A fixed hand-correction list is applied to the file's coach names before counting (the
listed coach from that week on, regular season), as 2026 college coach changes were entered by hand:
- 2019 CAR: Ron Rivera → Perry Fewell from week 14.
- 2024 NO: Dennis Allen → Darren Rizzi from week 10.
- 2024 CHI: Matt Eberflus → Thomas Brown from week 14.
- 2025 TEN: Brian Callahan → Mike McCoy from week 7 (Callahan 6 games, McCoy 11).
- 2025 NYG: Brian Daboll → Mike Kafka from week 11 (Daboll 10 games, Kafka the last 7).
- 2025 changes after the regular season (the user's list: ATL, CLE, LV, ARI, BAL, MIA, PIT, BUF, all Jan 5–19, 2026)
  are offseason changes and get no flag. The 2025 in-season list was checked against news reports (SI coaching-cycle
  timeline, NBC); the first interim week = the team's game after the last one the fired coach coached.
The other 17 file changes (2016–23) are kept as listed. Nothing else changes.

- **Data (0 calls):** nflverse `games.csv` `home_coach` / `away_coach` (the file T-SPOT reads). A **change** = a regular-
  season game whose listed coach differs from the team's coach in its previous game that season; `coach_change` = 1 for
  this team in every later regular-season game of that season (playoffs 0, as v5: college bowls / CFP were left out),
  `opp_coach_change` the same for the opponent. Read from the game file, so walk-forward by construction (a game's
  coach is known by kickoff). Name-spelling variants of one coach in one team-season are merged before counting
  (listed in the output).
- **Candidate:** nfl-v3 + both columns; the size is learned walk-forward (no hand-set constant), as v5.
- **Rule:** the NFL accuracy rule, as N-TOP.
- **Power, stated now:** about 2–5 changes a season, so roughly 20–60 affected team-games of ~570 per season. Season MAE
  moves by hundredths at most, and "4 of 5 seasons" is close to a coin flip for a real effect of the college size
  (−4 pts margin). A fail says little; a pass needs luck as well as an effect.
- **Reported:** the changes found (team, season, game after which, outgoing / incoming); coefficients; MAE in affected
  games only (baseline vs candidate, n); the bias of nfl-v3 in affected games (mean of result − our line); ATS 3+ at the
  close in affected games.

#### N-LUCK: does the NFL Monday line overreact to last week's luck? (college Test L)
**RESULT (run once 2026-12-07, `research/dec7/n_luck.py`, log `n_luck-2026-12-07.log`): NOT SUPPORTED → dropped.**
- 1,460 judged games (2018 203, 2019 180, 2021 217, 2022 220, 2023 213, 2024 216, 2025 211); all 1,055 TeamRankings games
  matched. Dropped: 232 Monday-night previous game, 133 no previous game within 15 days (incl. week 1), 46 no Monday
  line or close. G = 117 week clusters, t(116) one-sided 0.0125 = 2.271.
- **Line move on X: +0.0006 ± 0.0038 = +0.15 SE** (need ≤ −2.271) → FAIL. Result on X: +0.0312 ± 0.0296 (+1.06 SE; need
  < 0) → FAIL.
- Reported: move slope by season −0.007 / −0.004 / +0.004 / −0.002 / +0.005 / +0.007 / +0.003 (no steady sign; college
  was negative in all 5); with nfl-v3's gap in the regression X −0.0015; nflverse close +0.0024; luck SD 6.79 pts per
  team-game; mean move by thirds of X +0.067 / −0.083 / +0.055.
- The NFL Monday line shows none of the college opener's overreaction to last week's luck. College Test L is unchanged.
- **Deserved margin (Test L's, unchanged):** for season S, a linear regression of final home margin on the game's own
  stat differences (home minus away: `epa_per_play`, `success_rate`, `explosiveness`, `plays` from NFL
  `team_game_stats`, garbage time out as loaded) fitted on NFL games of seasons 2016 … S − 1. Luck = actual margin −
  deserved margin, for the team (`report_2027.luck_x`'s method with the NFL frame).
- **Input:** X = home team's luck in its previous game − away team's, both previous games in the same season within 15
  days, **and both kicked off at least 4 hours before the Monday line's bet time** (a Monday-night team's previous game
  had not finished when the line was set: game dropped, count reported).
- **Lines (T-OPEN's rule, unchanged):** bet time Monday 8:00 AM Eastern of game week. 2018, 2019, 2021, 2022: the last
  `reference/line_history.csv` (TeamRankings consensus) quote at or before bet time, timestamped after 7:00 PM Eastern on
  the previous Sunday (else dropped); 2023–25: `nfl_line_moves` picksfootball `mon` (missing → dropped). Close from the
  same source (last `line_history` quote before kickoff / picksfootball `gameday`). Regular season only, 2020 out.
  Week 1 has no X. Expected n ≈ 1,400–1,600 games.
- **Outcomes (home-margin terms):** line move = same-source close home margin − Monday home margin; result = home
  margin − Monday home margin.
- **Supported** if the slope of line move on X ≤ −c × SE **and** the slope of result on X is negative. SE = season-week
  cluster bootstrap (2,000); c = the t(G − 1) quantile at one-sided α = 0.0125 (§11.5; the cluster version of 2.24, the
  college Test L bar).
- **Reported:** both slopes and their SEs; by season; with nfl-v3's gap at the Monday line in the same regression
  (rebuilt nfl-v3, actual starter: is it already inside our model?); with the nflverse close as the close; luck SD per
  team-game; line move by thirds of X; drops by reason.
- **What a result does:** supported → Test L's X becomes a reported tag on the NFL paper record (Monday picks, 2027),
  never a bet on its own and never a model input; not supported → dropped.
- **Expected:** the NFL market is sharper than college openers and the Monday line is a consensus quote, not a true
  opener, so smaller than college's −0.011 per point of X (−3.5 SE) if present at all.

## 10. Round 2, college (from `docs/model-plan-2026-11-17.md` §2.2)

### T5a: special-teams EPA as a rated metric (pre-registered 2026-11-18, approved by the user before running)
Written before any T5a number was computed. Only the play-type list and the EPA sign convention were looked at
(2024 file, play counts and mean EPA by type; no results, no lines, no model output).

- **Question:** does a team's special-teams play, which our ratings see only through points, make our line more
  accurate? Expected: accuracy, not edge (SP+ and FPI already include special teams).
- **Data:** sportsdataverse `play_by_play_2016–2025.parquet` (copy from 2026-11-13, scratch; free, no key). Matched by
  `game_id` = `games.espn_id` and `pos_team_id` / `def_pos_team_id` = `teams.espn_id` (league cfb). 0 CFBD calls.
- **Special-teams plays (fixed now):** `type.text` in Kickoff, Kickoff Return (Offense), Kickoff Return Touchdown,
  Kickoff Team Fumble Recovery, Punt, Punt Return Touchdown, Punt Team Fumble Recovery, Blocked Punt, Blocked Punt
  Touchdown, Punt (Safety), Field Goal Good, Field Goal Missed, Blocked Field Goal, Blocked Field Goal Touchdown,
  Missed Field Goal Return. Regulation only (period 1–4). No garbage-time filter (that is T5b's question).
- **Metric:** per team-game, `st_epa` = sum of `EPA` on those plays where the team is `pos_team`, minus the sum where
  the opponent is `pos_team` (EPA is from `pos_team`'s side: the kicking team on punts and field goals, the receiving
  team on kickoffs, so crediting `pos_team` and debiting the other side needs no kicker/receiver logic). One row per
  team-game, like the other metrics.
- **Ratings:** opponent-adjusted exactly like the current metrics: the same `ratings_as_of` weights (recency half-life,
  last season faded over PRIOR_WEEKS), the same `fit_ratings` ridge (α = 1, home field, FCS flags), via the copied
  weighting from round 1's `t1t4.py` (`fit_new`), checked again on an existing metric (max |diff| reported).
  Team-games without play-by-play are left out of this one metric's fit; a team with no rating gets the league mean.
- **Candidate:** v5 + `off_st_epa` + `oppdef_st_epa` (2 columns). Nothing else changes: LinearRegression points model,
  walk-forward training on earlier seasons (rows 2017–25, predictions 2018–25), same baseline replay check
  (mean |diff| vs stored v5 < 0.01).
- **Rule (the accuracy adoption rule, section "Adoption policy", unchanged):**
  1. Spread MAE better pooled (2021–25, all games with a closing line) and in at least 4 of 5 seasons.
  2. No harm to betting, at the Bovada reference open, season-week paired bootstrap (2,000):
     Δ result slope ≥ −1 paired SE; ATS 3+ at open not down more than 1.0 pp; CLV % not down more than 1.0 pp;
     CLV points not down more than 2 paired SE.
  - Pass = all of 1 and 2. A pass is labelled "accuracy" and never quoted as edge evidence. What it earns is decided
    by the user after the result (candidate for the frozen 2027 model under the plan's no-harm check, or nothing).
- **Reported, not judged:** total MAE pooled and by season; Rule C items (Δ line-move slope, slope left at the close);
  the two coefficients (points per SD); play-by-play coverage of judged games by season; split-half repeatability of
  `st_epa` within team-seasons (odd vs even games); calibration and line SD as in round 1.
- **No variants after results.** If it fails, special teams goes on the don't-retry list unless new information
  appears. T5b and T2(b) are separate tests with their own drafts.
- **Live use, if ever adopted:** needs the 2026 file refreshed weekly (free download, ~50 MB) and a loader; not built.

### T5a result (run 2026-11-18, scratch `t5a/t5a.py`, 131 s, nothing written to the DB, 0 calls): **rejected**
Checks before judging: baseline replay vs stored v5 n = 6,727, mean |diff| 0.0025 (max 0.005); copied ratings
weighting vs `ratings_as_of` max |diff| 0.0; 98% of judged games have play-by-play (team-game coverage is ~60% in
2022–25 only because `team_game_stats` also holds FCS-vs-FCS games, which the files don't cover).

| Rule item | Base (v5) | v5 + st_epa | Pass |
|---|---|---|---|
| 1a spread MAE pooled (n = 4,433) | 12.826 | 12.812 | yes |
| 1b MAE better by season | | 4 of 5 (2021 −0.008, 2022 tie, 2023 −0.001, 2024 −0.015, 2025 −0.045) | yes |
| 2a Δ result slope at the open | 0.113 | 0.117 (+0.004 ± 0.004, +1.2 SE) | yes |
| 2b ATS 3+ at the open | 52.41% (n = 2,093) | 52.18% (n = 2,091) | yes (−0.23 pp) |
| 2c CLV % (3+ picks, Bovada line moved toward us) | 52.65 | 52.02 | yes (−0.63 pp) |
| 2d CLV points (3+ picks) | 0.562 | 0.533 (−0.029 ± 0.012, **−2.4 SE**) | **no** |

Information only: total MAE 12.969 → 12.971 (worse); Rule C Δ line-move slope −0.0015 ± 0.0005 (−3.2 SE), slope left
at the close +1.7 SE; coefficients +0.20 / +0.17 pts per SD; split-half r of `st_epa` 0.20 (1,309 team-seasons: about
as noisy as explosiveness); calibration and line SD unchanged; lines moved 0.32 pts on average.

Reading: a small accuracy gain (0.014 pts) that makes our gaps line up *less* with where the market moves. Special
teams is something the market already prices (SP+/FPI include it), so adding it moves us toward information the
opener already has, the same pattern as Round 3's SP+ prior. **Special teams goes on the don't-retry list** (no
variants: not per-play, not split by unit, not with a garbage-time filter) unless new information appears.

### T-OCDC: new offensive / defensive coordinator as a preseason input (pre-registered 2026-11-18, approved by the user; amended before any model run, see below)
Written before any coordinator data was pulled beyond a 20-page coverage sample (2016–25 FBS team-seasons: 19 pages
found, the miss a title mismatch; 17 with both fields; the 3 blanks are real: head coach calls plays, or no page).

- **Question:** when a team starts a season with a new offensive (defensive) coordinator, does it score (allow)
  differently from what its ratings say, early in the season? The model already has `new_coach` (head coach) as a
  faded preseason input; coordinators are the next level down and no data source had them until now.
- **Data:** Wikipedia team-season pages (`{season} {school} {mascot} football team`, redirects followed), infobox
  fields `off_coach` and `def_coach`, 2015–2025 FBS team-seasons (2015 only to code 2016 changes). MediaWiki API,
  50 titles per request (~30 requests), no key, openly licensed. Saved raw in scratch before parsing. A small title
  map for known mismatches (e.g. Miami (OH) → Miami RedHawks), written before the change flags are computed.
- **Change flag (fixed now):** names cleaned (links, refs, notes in brackets removed, case and spacing normalised);
  `new_oc` = 1 if this season's `off_coach` differs from last season's for the same team, else 0; same for `new_dc`.
  Blank in one season and a name in the other counts as a change; blank in both = no change. A team-season whose page
  or previous page is missing gets 0 (treated as no change) and is counted in the coverage report.
  Co-coordinators: the set of names must differ (order ignored). Mid-season changes are not in this data and not tested.
- **Amendment (user, 2026-11-18, after the data pull and flag counts, before any model run):** the infobox often lists
  in-season replacements too ("Cam Cameron (first 4 games) / Steve Ensminger (interim)"); 20–22% of fields hold 2+ names.
  A change is now counted only if **none** of this season's coordinator names appears anywhere in last season's field
  (Colorado 2024: Pat Shurmur took over mid-2023, so no change; a co-coordinator partial swap is no change). Flags:
  OC 533 of 1,297 known team-seasons (41%), DC 482 (37%) vs 649 / 627 under the first wording, which is never run.
  Data facts found while parsing (no model output): two infobox template names (both parsed), co-coordinator fields
  `cooff_coach<n>` / `codef_coach<n>` (included), 8 team names mapped to Wikipedia titles; all 1,437 pages found,
  OC named on 1,368, DC on 1,427; 12 teams new to FBS have no previous season (flags 0).
- **Candidate:** v5 + `pr_new_oc` (the team's own new OC) + `oppr_new_dc` (the opponent's new DC), faded over
  PRIOR_INPUT_WEEKS = 16 exactly like `pr_new_coach` (each points row is one team's scoring: its offense vs the
  opponent's defense, so these are the two that belong in it). LinearRegression, walk-forward as v5; baseline replay
  check (mean |diff| < 0.01).
- **Rule:** the accuracy adoption rule, as T5a: spread MAE better pooled 2021–25 and in at least 4 of 5 seasons; no
  harm at the Bovada reference open (Δ result slope ≥ −1 paired SE; ATS 3+ not down > 1.0 pp; CLV % not down > 1.0 pp;
  CLV points not down > 2 paired SE; season-week bootstrap, 2,000).
- **Reported, not judged:** weeks 0–4 MAE and calibration (where a preseason input acts); share of team-seasons with
  a new OC / DC by season; overlap with `new_coach`; the two coefficients (points, full weight); total MAE; coverage.
- **No variants after results** (not offense-only, not interactions with the ratings, not a different fade). If it
  fails, coordinators go on the don't-retry list for the model; the data can still feed override suggestions.
- **Live use, if ever adopted:** each August, pull that season's pages once and check them by hand (the infobox is
  preseason staff; mid-season changes go in the coordinator table by hand, from the media trackers).

### T-OCDC result (run 2026-11-18, scratch `ocdc/ocdc_test.py`, 117 s, nothing written to the DB, 0 calls): **passed the accuracy rule (small)**
Checks: baseline replay vs stored v5 n = 6,727, mean |diff| 0.0025 (max 0.005); a coordinator flag on 93–98% of rows by
season (FCS teams have none).

| Rule item | Base (v5) | v5 + new OC / DC | Pass |
|---|---|---|---|
| 1a spread MAE pooled (n = 4,433) | 12.826 | 12.820 | yes |
| 1b MAE better by season | | 4 of 5 (2021 +0.001, 2022 −0.006, 2023 −0.011, 2024 −0.008, 2025 −0.006) | yes |
| 2a Δ result slope at the open | 0.1128 | 0.1130 (+0.0002 ± 0.0024, +0.06 SE) | yes |
| 2b ATS 3+ at the open | 52.41% (n = 2,093) | 52.39% (n = 2,088) | yes |
| 2c CLV % | 52.65 | 52.35 | yes (−0.3 pp) |
| 2d CLV points | 0.562 | 0.554 (−0.007 ± 0.011, −0.6 SE) | yes |

Information only: weeks 0–4 spread MAE 12.900 → 12.883; total MAE 12.969 → 12.965 (better in 5 of 5 seasons); Rule C
items flat (line-move +0.4 SE, slope left at close 0.0 SE); calibration and line SD unchanged; lines moved 0.17 pts on
average. Coefficients at full weight (2025 model): a new OC −0.36 pts scored, an opponent's new DC +0.56 pts allowed.
New OC in 31–53% of team-seasons a year (2022 highest); 209 of 490 week-0 new-OC rows also had a new head coach.

Reading: a small, consistent accuracy gain, largest early in the season and in totals, with no betting effect in
either direction. **Labelled "accuracy", never edge evidence.** What it earns (candidate for the frozen 2027 model under
the plan's no-harm check, or nothing) is the user's decision. Live use would need the August Wikipedia pull + hand
check each season.
**Decision (user, 2026-11-18): include in the frozen 2027 model candidate** (with T1, and coach career if Holdout 5A
confirms on Dec 7), under the plan's no-harm check of the combined stack; reads table `coordinators` (026).

### T5b: metrics rebuilt from play-by-play with a market-free win-probability garbage-time cut (pre-registered 2026-11-18, approved by the user before running)
Found before drafting (data only, no model output): the sportsdataverse `wp_before` **uses the betting spread**
(first-play WP ranges 0.008–0.976 before any score; the files carry `homeTeamSpread`, `pos_team_spread`,
`spread_time`). A cut on it would choose which plays count by the market line, against the first model rule. So
T5b uses **our own WP model with no line in it** (user's choice, 2026-11-18). Also found: with their WP, even a 1–99%
cut drops 19% of scrimmage plays vs ~9% for CFBD's rule; the files have no yardage-based success column.

- **Question:** does a smoother, situation-aware garbage-time rule (win probability from score, time, down, distance,
  field position) give better ratings than CFBD's score-margin-by-quarter rule? Expected: small; a market-free WP is
  close to a smoothed version of CFBD's rule.
- **WP model (fixed now):** logistic regression, outcome = `pos_team` won the game (final score from `games`, matched
  by ESPN id). Inputs: pos-team score margin before the play; margin ÷ (minutes left in regulation + 1); minutes left
  ÷ 60; down (1–4 as dummies); distance; yards to goal; home (+1 / 0 neutral / −1). **No spread, no team strength.**
  Regulation scrimmage plays only. For season S the model is fit on seasons 2016 … S−1 (2016's own plays are scored
  with a model fit on 2016, used only as faded prior games for 2017). Reported: log loss and calibration on each
  scored season.
- **Cut (fixed now as a rule, computed before any metric):** keep a play if our WP for the possessing team is within
  [c, 1 − c]. c is the value from {1, 2, 2.5, 3, 4, 5, 7.5, 10}% whose pooled share of dropped scrimmage plays in
  2016–2020 is closest to CFBD's (1 − CFBD `plays` ÷ play-by-play scrimmage plays, same team-games). Matching the share
  makes this a test of *which* plays count, not *how many*. OT plays are left out.
- **Metrics (replace six of v5's seven):** per team-game on kept scrimmage plays with the pass or rush flag (sacks
  count as pass, as in the files): `epa_per_play` = mean EPA; `success_rate` = CFBD's yardage rule (1st down 50%,
  2nd 70%, 3rd/4th 100% of the distance, on `statYardage`); `explosiveness` = mean EPA on successful plays;
  `pass_epa`, `rush_epa` = mean EPA by type; `plays` = kept plays. `points` stays the final score (unchanged).
  The two EPA models are never mixed: team-games without play-by-play are left out of these six metrics' fits
  (no CFBD fallback).
- **Candidate:** v5 with those six metrics' ratings replaced (same `fit_ratings`, same copied `ratings_as_of`
  weighting, checked again), same feature names, LinearRegression refit, walk-forward 2018–25; baseline replay check.
- **Rule:** the accuracy rule, as T5a / T-OCDC.
- **Reported, not judged:** c and the drop shares; WP log loss; correlation of each rebuilt metric with CFBD's; Rule C
  items; total MAE; weeks 0–4 MAE; coverage; by-season results.
- **No variants after results** (no other c, no other WP inputs, no mixing with CFBD metrics). A fail puts WP garbage
  time on the don't-retry list.
- **Live use, if ever adopted:** weekly play-by-play download + our WP model + a loader; not built.

### T5b result (run 2026-11-18, scratch `t5b/t5b.py`, 276 s, nothing written to the DB, 0 calls): **rejected**
First attempt stopped before judging (a script bug: `fit_ratings` weights team-games by `plays` and the column had been
renamed). Fixed by keeping CFBD's `plays` for the weighting check and using the rebuilt `plays` as the weight for the
six rebuilt metrics (plays is one of the six replaced); rerun from the start. Checks: baseline replay mean |diff|
0.0025; copied weighting max |diff| 0.0.

- Our WP model (no line): out-of-sample log loss 0.376–0.431 by season; first-play WP 0.08–0.94 (vs 0.008–0.976 with
  the spread). Cut rule chose **c = 1%** (closest in the list), but it still drops **15.0%** of plays vs CFBD's 8.6%
  (2016–20), so the "same amount, different plays" aim was only partly met; c stands (no variants).
- Rebuilt vs CFBD per team-game: r = 0.91 EPA/play, 0.97 success, 0.63 explosiveness, 0.88 pass, 0.84 rush, 0.94 plays.

| Rule item | Base (v5) | Rebuilt metrics | Pass |
|---|---|---|---|
| 1a spread MAE pooled (n = 4,433) | 12.826 | 12.876 | **no** |
| 1b MAE better by season | | **0 of 5** (+0.022 / +0.056 / +0.072 / +0.089 / +0.009) | **no** |
| 2a Δ result slope at the open | 0.113 | 0.110 (−0.3 SE) | yes |
| 2b ATS 3+ at the open | 52.41% (n = 2,093) | 51.54% (n = 2,117) | yes (−0.87 pp) |
| 2c CLV % | 52.65 | 51.67 | yes (−0.98 pp) |
| 2d CLV points | 0.562 | 0.517 (−0.045 ± 0.018, **−2.5 SE**) | **no** |

Information only: line-move slope −4.6 SE; weeks 0–4 MAE 12.900 → 12.919; total MAE 12.969 → 12.979 (worse in 3 of 5);
lines moved 0.87 pts on average; line SD 13.65 → 13.46.

Reading: CFBD's metrics (their EPA model + their score-based garbage rule) beat the play-by-play EPA model + our
market-free WP cut on every measure. The test can't separate the two parts (different EPA model and different cut at
once, and the cut drops more plays), but no part of the result suggests a gain to chase. **Win-probability garbage
time and the sportsdataverse EPA model go on the don't-retry list for the ratings.** Round 2's play-by-play line is
closed (T5a rejected, T5b rejected); T2(b) state-space is the last round-2 candidate.

### T2(b): state-space (Kalman-filter) ratings instead of recency-weighted ridge (pre-registered 2026-11-18, approved by the user before running)
From `docs/model-plan-2026-11-17.md` §2.2: round 2, accuracy rule, only if T1 passed (it did, 2026-11-17).

- **Question:** v5 rates each team by a ridge regression on games weighted by age (half-life 4 weeks, last season at
  0.25 × fade over 6 weeks). A state-space model instead treats each team's offense and defense, per metric, as a
  quantity that drifts week to week, and updates it after every game by how surprising the result was given the
  opponent. It sets the right weight on old games and on the preseason from the data, per metric (D2/D3 showed the
  metrics differ in noise: success repeats at r ≈ 0.57, explosiveness ≈ 0.2). Risk named in the plan: it replaces the
  recency weighting behind the one large edge gain (v3 → v4), so the betting checks matter as much as accuracy.
- **Model, per metric (all 7 of v5's, from the same `team_game_stats`), fixed now:**
  - Observation for each team-game: y = μ + o[team] + d[opponent] + h·home + f_o·fcs_offense + f_d·fcs_defense + e,
    with noise variance r × (mean plays ÷ this game's plays) (v5's ridge weights games by plays the same way).
  - State: o and d for every team (FBS and FCS) plus the globals μ, h, f_o, f_d. All updated jointly, game by game in
    kickoff order (full covariance, so opponent adjustment works as in the ridge).
  - Between weeks each team's o and d drift: variance + q per week. Globals drift at q/100.
  - Between seasons: o, d → ρ × (end-of-season value); variance → ρ² × (end variance) + p₀. A team with no earlier
    games starts at 0 with variance p₀.
  - Ratings handed to the points model at each week's cutoff (the first kickoff of the week, as v5): off = μ + o (+ f_o
    for FCS teams), def = μ + d (+ f_d for FCS teams), the filtered means from games before the cutoff only. Same
    feature names as v5, so the points model is unchanged except for its inputs.
- **Parameters (no peeking at judged seasons):** y is scaled by each metric's SD, r = 1. For each metric, q/r, p₀/r and ρ
  are chosen from a fixed grid by the smallest mean squared one-step-ahead error of the metric itself (FBS-vs-FBS
  team-games, seasons 2017–2020, 2016 as burn-in): q ∈ {0.001, 0.005, 0.02}, p₀ ∈ {0.05, 0.15, 0.4}, ρ ∈ {0.4, 0.6, 0.8}
  (27 per metric). The chosen values are fixed for every season. Games, scores and lines of 2021–25 are not used to
  choose anything. If a chosen value sits on the edge of the grid, that's reported, not re-run.
- **Candidate:** v5 with all 7 metrics' ratings replaced by the filtered ones; priors (talent, returning production,
  new coach), coach change, home/FCS columns unchanged; LinearRegression, walk-forward 2018–25; baseline replay check.
- **Rule:** the accuracy rule, as T5a / T-OCDC / T5b.
- **Reported, not judged:** the chosen q, p₀, ρ per metric and the one-step-ahead error vs v5's ridge ratings on the
  same 2017–20 team-games; Rule C items; total MAE; weeks 0–4 and 5+ MAE; calibration; by-season results.
- **No variants after results** (no other grid, no mixing ridge and filter, no per-season parameters). A fail puts
  state-space ratings on the don't-retry list.
- **Effort:** research build in scratch (a few hundred lines), nothing in the app; live use would need a rewrite of
  `cfb/ratings.py`.

### T2(b) result (run 2026-11-18, scratch `t2b/t2b.py`, 1,058 s, nothing written to the DB, 0 calls): **rejected (betting checks), largest accuracy gain of any test**
Checks: baseline replay mean |diff| 0.0025; 22,006 team-games, 167 weekly blocks, 266 teams in the state; every
predicted game mapped to a block, no missing ratings.

Chosen parameters (2017–20 one-step-ahead error, grid fixed in advance; edges reported, not re-run):
epa/play, success, points q 0.005 p₀ 0.15 ρ 0.8 (ρ on the edge); explosiveness q 0.001 p₀ 0.05 ρ 0.6 (q, p₀ on the edge);
pass q 0.001 p₀ 0.15 ρ 0.6 (q edge); rush q 0.005 p₀ 0.05 ρ 0.8 (p₀, ρ edges); plays q 0.005 p₀ 0.05 ρ 0.6 (p₀ edge).
One-step-ahead scaled MSE, filter vs v5's ridge, same 2017–20 FBS-v-FBS team-games: better for all 7 metrics
(epa 0.693 vs 0.721, success 0.647 vs 0.672, explosiveness 0.890 vs 0.981, pass 0.854 vs 0.903, rush 0.821 vs 0.864,
plays 0.866 vs 0.910, points 0.644 vs 0.669).

| Rule item | Base (v5) | State-space | Pass |
|---|---|---|---|
| 1a spread MAE pooled (n = 4,433) | 12.826 | **12.732** | yes |
| 1b MAE better by season | | **5 of 5** (−0.099 / −0.116 / −0.201 / −0.004 / −0.052) | yes |
| 2a Δ result slope at the open | 0.113 | 0.099 (−0.014 ± 0.034, −0.4 SE) | yes |
| 2b ATS 3+ at the open | 52.41% (n = 2,093) | 50.92% (n = 1,742) | **no** (−1.49 pp) |
| 2c CLV % | 52.65 | 51.04 | **no** (−1.61 pp) |
| 2d CLV points | 0.562 | 0.543 (−0.019 ± 0.043, −0.4 SE) | yes |

Information only: total MAE 12.969 → 12.895 (better in 4 of 5); weeks 0–4 spread MAE 12.900 → 12.757, weeks 5+
12.679 → 12.660; calibration weeks 5+ 1.064 → 0.982 (the line is no longer too flat late), weeks 0–4 0.943 → 0.930;
line SD 13.65 → 14.33 (close 14.57); line-move slope +0.5 SE, slope left at the close −0.6 SE; lines moved 2.5 pts on
average; 3+ gaps at the open fell from 2,093 to 1,742.

Reading: the most accurate model we have built (−0.094 pts spread, −0.074 totals, all 5 seasons, every metric
predicted better one step ahead), and it agrees with the market more: 17% fewer 3+ gaps, and the remaining ones
did a bit worse at the open and moved our way a bit less often. The two failed checks are fixed bars, not
significance tests (−1.5 pp on ~1,742 picks is inside one SE of the difference), but the rule was written that way
before the run and isn't loosened. **Rejected for adoption under the accuracy rule; no variants** (no wider grid, no
mixing with the ridge, despite the edge values). What it does show: v5's ratings are not the best predictor of
next week's stats, and the "edge" in v5 may partly live in its noise. A possible next step, if wanted, is a
pre-registered 2027 holdout hypothesis (like H-T4), judged on the frozen-season record, not a re-run here.

## 11. Amendments 2026-11-29 (user, from `docs/review-2026-11-29.md`; before the Dec 7 runs and before any 2027 game)

Each one was decided before the data it touches was seen: Test B, Holdout T and 5A are not run yet, C-CENS Stage 1
is not run, and no 2027 game exists. None loosens a bar. The registrations they change carry a pointer to this
section; where the two differ, this section wins.

### 11.1 Test B: a tag, not a betting rule
- **Rule unchanged** (§8 B: run once on 2026 through Dec 6 at the Bovada open, the same two conditions).
- **Consequence changed:** "supported" → weeks-played 0–4 vs 5+ becomes a **reported 2027 tag**. 2027 Plays are bet
  from week 0 either way. "Not supported" → dropped, as before.
- **Why:** a sign-only test on one season passes about 30% of the time with no effect (likelihood ratio about 1.6).
  The discovery was the best of about 15 hindsight cuts. A pass would remove about 38% of 2027 games and widen
  5C's SEs by ×1.27. The backtest found nothing in weeks 0–4 to avoid (result slope +0.003 ± 0.067, edge-plan:57).
- **Holdout T:** already a tag only (plan-2027 §3). Unchanged.
- **Follow-on edits:** plan-2027 §3 "Season phase" and §6 row "Test B / Holdout T".

### 11.2 Holdout 5A: the 2026 coach changes (clarification, not an amendment)
- §5A's rule says coach identity is the cached 2026 `/coaches` "plus any `coach_changes` rows". The next sentence,
  "None are entered for 2026", is out of date. As of 2026-11-29 there are eight confirmed 2026 rows:
  - seven manual rows entered 2026-11-18: Maryland, NC State, Baylor, Sam Houston, Florida State, UTEP, Arkansas
    State;
  - TCU, found by the ESPN detector (`coach_watch`) and confirmed on /admin.
- **Both fits** (coach-career model and v5 baseline) use every `coach_changes` row with status 'confirmed' for 2026
  at the time of the run, as the rule's own words say and as the live model reads them. Pending and rejected rows
  are not used.
- Nothing else changes.

### 11.3 Rule 5C: CLV definition and pooling (thresholds unchanged)
- **CLV points** = (last pre-kickoff median of our books − bet-time median), signed toward our side, on Plays. This
  is the measure `report_2027.line_moves` computes.
  - It is used by the circuit breaker (after 200 Plays, stop if mean CLV points ≤ 0) and by every season-end clause.
  - It is never measured from the bet number: the best bettable number alone sits about 0.2–0.26 pts better than the
    median (review finding 1), which would show CLV with no skill.
  - "Bet-time median" = the median in the snapshot the bet-time pick was made from (`pick_results` 'first').
  - "Last median" = the last snapshot before kickoff, under the `market_now` rule in force (037: only books in the
    league's last snapshot).
  - A game whose last snapshot has fewer than 4 books uses the last snapshot that had 4+.
- **Pooling:**
  - **Stop** may fire on 2027 alone (as written: slope ≤ 0 AND CLV ≤ +0.20; real ROI ≤ −8% with ATS at the open
    < 50%; or the slope's 95% upper bound < +0.05).
  - **Continue** at full stakes is judged on all seasons pooled (2027, then 2027–28, …), never 2027 alone, since one
    season's ROI SE is about 4.8%.
  - Anything else after 2027 = **scale back**, as written.
- **CLV → win rate conversion** for reading CLV beside ATS: 2.7 pp per point (model-tests "Slope metric": 1.67 pp
  for 0.614 pts). Information only, not a rule.
- **Real ROI** = the bets log, with bets linked to their pick (build before week 0). Plays not bet are counted as
  such, so Plays and bets share one denominator.
- Thresholds (slope +0.05, CLV +0.30 / +0.20, ATS 50%, ROI −5% / −8%) are unchanged.

### 11.4 Multi-season judging for low-power items (alpha spending)
- **Pooled over 2027–29:**
  - H-T4.
  - H-TOT-B1.
  - C-WX.
  - v6-cc's result-slope part, if v6-cc is added; its rule is still to be written before week 0, on MAE + line
    move (review finding 10).
- Each keeps its registered metric and its family share α = 1 − Φ(2.54) = 0.00554, split Haybittle–Peto style:
  - **Interim, after 2027:** α 0.0005 (z 3.29). Supported → it is supported. Otherwise "not yet supported; stays
    on paper", not "dropped".
  - **Final, after 2029, on 2027–29 pooled:** α 0.00504 (z 2.57). Not supported → dropped.
- **Judged on one season, unchanged:** H-TOT, H-AVG, v6-pts, H-T2b, C-CENS Stage 1 (a fixed 2018–25 sample),
  N-TOT-B1, N-WX.
- nfl-v3-wk already spans 2027–28.
- Paper models and their code stay frozen for the whole span (a git tag per freeze).

### 11.5 Critical values for week-clustered tests: t(G − 1)
- Every "≥ k SE" test whose SE comes from a season-week cluster bootstrap uses the t(G − 1) quantile at the same
  one-sided α as its normal bar, instead of z = k. G = the number of week clusters with at least one game in the test.
- Examples:
  - College, α 0.00554: G 15 → 2.92, G 30 → 2.71, G 45 → 2.65.
  - NFL, α 0.0125 (bar 2.24): G 15 → 2.51, G 30 → 2.36.
  - Pooled items: interim t(G−1) at α 0.0005 (G 15 → 4.14); final at α 0.00504 (G 45 → 2.69).
- With fewer than about 30 clusters a normal bar on a cluster-bootstrap SE overstates significance by about 2×.
  C-WX and N-WX may have 6–10 clusters.
- Applies to:
  - H-T4, H-TOT, H-TOT-B1, v6-pts, C-WX (college);
  - N-TOT-B1, N-WX, nfl-v3-wk Stage 2 (NFL).
- C-CENS Stage 1 (a game-level win-rate z on 2018–25) keeps its normal bar of 2.54.
- The accuracy conditions of H-T2b and H-AVG ("ΔMAE ≥ 1 SE", no-harm "≥ −1 SE") are not bars and are unchanged.

### 11.6 Corrected family error statement (college)
- The "9 × Φ(−2.54) = 5.0%" statement (2027 college family, 2026-11-27) counts H-T2b and H-AVG as 2.54 tests. They
  aren't: each passes at paired ΔMAE ≥ 1 SE plus two no-harm checks at ≥ −1 SE, about 0.16 × 0.84² ≈ 11% with no
  effect.
- Correct figure: 7 × 0.55% = 3.9% from the bar tests, plus 11–23% from the two accuracy items (correlated: between
  one and two of them). That is a family error of about **15–27%**.
- Read that way, an H-T2b or H-AVG pass is weak evidence: it makes a 2028 candidate, which still faces the no-harm
  check before any freeze.
- No rule changes (user's decision).

### 11.7 T-OCDC: a data-only check of the coordinator flags, with the action fixed now
- **Why:** the 2015–25 infoboxes were pulled in Nov 2026. A coordinator replaced mid-season whose name editors
  overwrote (rather than annotated: the parser keeps "X (interim)" / "X (fired)" names, `coordinators.py:139/142`)
  would read as "new" from week 0.
- **Count (before the freeze; Wikipedia only, 0 CFBD calls):**
  1. Draw 200 FBS team-seasons 2016–25 at random (seed 2027).
  2. For each, fetch the team-season page and the previous season's page as of August 20 of that season (MediaWiki
     revisions, `rvstart`).
  3. Recompute `is_new` with the same parser and rule.
  4. Count the flags (offense + defense) that differ from the stored rows.
- **Action, fixed now:**
  - **More than 3% of sampled flags differ** → the frozen model drops T-OCDC (v6 = v5 + T1, the approved fallback
    order's first step). No rebuilt flags, no re-run of T-OCDC on 2021–25.
  - **3% or fewer** → T-OCDC stays as is.
- The August no-harm check (plan-2027 §2.2) then runs once on whichever stack this leaves.
- The count is information about data quality, not a test of T-OCDC: no result of the model is looked at.

### 11.8 `market_now` pick rule (logged, 037)
- From 037 on, `market_now` counts only the books in the league's last odds snapshot before kickoff. A game missing
  from that snapshot gets no market line and no pick.
- It changes `pick_log` from the first snapshot after it is applied. It is logged in `settings_log`
  (`market_now_rule`) and listed on the Results page.
- 4 of 253 games differed on 2026-11-29. The Dec 7 tests grade at the Bovada open from `lines` and are unaffected.

### 11.9 Rule 5C: bowls reported, not judged (user, 2026-11-29)
- **Counted in 5C** (circuit breaker, season-end stop / continue / scale back, real ROI): regular-season Plays,
  conference title games and Army–Navy included (CFBD stores them as `regular`), and **CFP games**.
- **Bowls** (postseason games that are not CFP games) are graded, logged and shown in their own row, but count in no 5C
  clause. A real bet placed on a bowl is still in the bets log and reported beside 5C, not inside it.
- **Why (reasons stated before the numbers below were run):** opt-outs, portal moves and departing coaches change bowl
  rosters after the ratings were last fed, and the bet-time rule (8 h after both teams' previous kickoff) records bowl
  picks two to four weeks before most of that news. v5 already ignores coach changes in bowls for the same reason.
- **Background, v5 walk-forward 2018–25 excl. 2020, descriptive only (no rule was fit to it; 0 calls):**

  | Games | n | Our miss − close miss | 3+ at close | 3+ at Bovada open | Mean open → close move |
  |---|---|---|---|---|---|
  | Regular, weeks 0–5 | 2,822 | +0.93 | 51.1% (1,518) | 50.6% (984) | 1.41 |
  | Regular, week 6+ | 3,000 | +0.46 | 51.1% (1,465) | 54.6% (986) | 1.29 |
  | Conference title games | 38 | +0.45 | 31% (16) | 36% (14) | 1.08 |
  | Bowls | 256 | +0.90 | 47.3% (131) | 52.6% (95) | 2.87 |
  | CFP | 37 | +1.65 | 44% (18) | 40% (15) | 1.03 |

  Bowls: accuracy at the week 0–5 level and line moves more than twice the regular season's. Gaps left at the close
  went 47.3% (about 0.9 SE below the regular season: suggestive, not decisive). Title games and the CFP are too few to read;
  they stay in for the reasons above (full rosters, a week's gap), not because of these numbers. CFP and bowls told apart
  by CFBD's game `notes` (`games.is_cfp`, 039: "playoff" or the word "CFP"). Title games = notes containing
  "Championship" (only where CFBD filled the notes, hence 38).
- **Correction (same day, before anything was decided on it):** the first version of this table matched only
  "Playoff" / "National Championship" and counted the 2018–23 semifinals ("CFP Semifinal at the …") as bowls
  (bowls 266 / +0.94 / 46.3%, CFP 27). The rule above is unchanged by the correction.
- Thresholds unchanged. The timeline's "after the bowls (Jan 2028)" stays: 5C is decided once the CFP is over.

### 11.10 Placebo check of the week-cluster SE (2026-12-01; exploratory, NOT registered, nothing decided by it)
- **Why:** a known-null variable should not pass our tests. Run at the user's request before Dec 7 as a one-off
  look (it touches no queued hypothesis: over/under results by date only, no model numbers; only in-minus-out
  differences were printed, no over rates). Not a test on 2021–25 in the sense of the Dec 7 rule.
- **Data:** totals vs the close, pushes out. College 2021–25 regular season at the Bovada close (4,043 games, 76
  season-weeks); NFL 2018–25 regular season at the nflverse close (2,107 games, 141 season-weeks; no NFL Bovada close).
- **Named placebos (H-ASTRO idea, two-sided, 4 tests → α 0.0125 each, bar t(G − 1) ≈ 2.53–2.56):** Mercury retrograde
  at kickoff (geocentric longitude decreasing) and full moon (kickoff's Eastern date within ±1 day of the full moon's).
  Computed with Meeus (full moons, matched published times to the minute) and JPL approximate elements (Mercury, every
  2018–25 retrograde spell within a day of published dates); skyfield isn't installed. Results, z on the week-cluster
  bootstrap SE: college Mercury −2.8 pts (n in 769, z −1.41), full moon +2.8 (428, +0.92); NFL Mercury −3.5 (387,
  −1.30), full moon −4.8 (242, −1.43). None pass, as expected.
- **Random calendars (the real check):** 1,000 per setting, a random share of each season's weeks marked "treated",
  difference in over rate, 2,000-draw week-cluster bootstrap. False-pass rate per test (nominal 1.25%; ±0.7 is noise):

  | | treated weeks | simple SE | bootstrap, t(G − 1) | analytic CR1, t(G − 1) | bootstrap, t(treated − 1) |
  |---|---|---|---|---|---|
  | College, 15% | ~10 of 76 | **2.5%** | 1.5% | 1.6% | 0.2% |
  | College, 50% | ~39 of 76 | 1.7% | 1.3% | 1.1% | 1.0% |
  | NFL, 15% | ~24 of 141 | 0.8% | 0.8% | 0.8% | 0.5% |
  | NFL, 50% | ~69 of 141 | 1.5% | 1.3% | 1.5% | 1.3% |

- **Reading:** the queue's method (week-cluster bootstrap with t(G − 1), §11.5) is calibrated. The simple SE alone is
  about 2× too loose for college when few weeks are treated, which is why H-OVER / H-LATE-OVER use the larger of the
  two; keep that. df = treated weeks is too strict. A first pass at 400 draws showed ~2.2% for the bootstrap: that was
  Monte Carlo noise in the SE, so use 2,000 draws in judged tests.
- **Not covered:** regression-slope tests (H-AVAIL T2, C-CENS, slope rules), and the actual Dec 7 scripts (this used
  its own copy of the method). Scripts: `research/astro/astro.py`, `research/astro/placebo2.py` (copied in by Claude at the user's request, rule unchanged; run with `docker compose exec -T worker python - < research/astro/<file>`).
- **Open:** the user may revisit the astrology variables later (possible inputs from an astrology-minded advisor);
  any version that gets judged needs its own registration, written before it is run, and these 2021–25 / 2018–25
  results are now seen, so it would need other seasons.

## 12. NFL challenger tiers and shadow challengers (user, 2026-12-01; docs and paper only)

Nothing in this section touches nfl-v3's live line, `pick_log` or the overrides. Shadows write only to
`paper_predictions`. Claude typed the code (`cfb/nfl_shadows.py`, `cfb/paper.py`) at the user's request; rule unchanged.

### 12.1 Tiers
- **Shadow tier:** exploratory, paper only, **reported only**, any number of challengers. A shadow result never promotes
  a model directly; it can only nominate one for the judged tier.
- **Judged tier:** at most **2 challengers per judging season**. Each has a frozen registration (rule, bar, seasons)
  committed before week 0 of the season it is judged on. Bars follow CLAUDE.md "Pass bar per plan" (one-sided
  Bonferroni, 5% family; the 2027 NFL family's 2.24 / t(G − 1) stays as registered).
- **Nomination (shadow → judged):** needs (1) a backtest on 2016–25 (in practice from 2017: 2016 has no earlier season to
  train on) and (2) at least one full season of shadow paper results (2026's partial weeks don't count, so 2027 is the
  first). The nomination is written down here with its reason before the registration.
- **Who counts as a challenger:** a model version or derived line compared with nfl-v3. Tests of a market effect
  are not challengers and don't use a slot. N-WX (confirmed 2026-12-01, §12.8) is one.
- **A challenger that uses market lines** (nfl-v3-blend) can be a benchmark at most: CLAUDE.md's model goal keeps
  market lines out of our predictions, so it can't replace nfl-v3's line unless the user changes that rule.

### 12.2 Classification of the existing NFL challengers
| Challenger | Tier | Notes |
|---|---|---|
| nfl-v3 raw (no overrides) | baseline | the champion's own line, saved daily in `paper_predictions` |
| nfl-v2 | shadow | reported only |
| nfl-v3-wk | judged, 2027–28 | Stage 2 as registered (§9) |
| N-TOT-B1 | judged, 2027 | as registered (plan-2027 §8.3) |
| nfl-v3-ss | registered; judged 2028–29 once built (amended 2026-12-01, §12.7) | not built (Stage 1 waits for the 1999–2000 nflverse re-release) |
| nfl-v3-auto-override | shadow (new) | §12.3 |
| nfl-v3-blend | shadow (new) | §12.4 |

**Cap vs the existing registrations: resolved 2026-12-01 (§12.7):** nfl-v3-ss's judged stage moves to 2028–29.
Judged challengers by season: 2027 nfl-v3-wk, N-TOT-B1; 2028 nfl-v3-wk, nfl-v3-ss; 2029 nfl-v3-ss.

### 12.3 Shadow: nfl-v3-auto-override
- **Rule:** nfl-v3 plus the Overrides page's suggested QB override (26 × (backup value − starter value), half points;
  backup = the team's other QB with the most dropbacks this season still with it), applied automatically whenever the
  model's starting QB is listed Out or Doubtful in the injury report for that game's week, as loaded before that day's
  save. Live: the paper run (05:31) starts before that morning's `nfl_injuries` job, so it uses the previous morning's
  load. The week's first report comes out Wednesday (loaded Thursday), so **at the Monday 6 AM bet time the shadow
  equals nfl-v3**; it differs only in later saves. Grade it at the last save before kickoff.
- **Note (2026-12-01):** at the Monday 6 AM bet time nfl-v3-auto-override is **identical to nfl-v3**, because the week's
  injury report first loads Thursday. It is informative only for a later bet time (the last save before kickoff).
- **Question:** does the suggestion rule help, independent of the overrides entered by hand?
- **Backtest (2026-12-01, scratch `shadows/backtest.py`, read-only, 84 s, 0 calls):**
  - Injury data: nflverse `injuries_{season}.csv`, which holds **only each week's final (Friday) report**, ~2 days
    before kickoff. Coverage 2017–2025 complete (17/18 regular weeks every season; 2020 and 2025 downloaded on a retry
    after an expired-link error). A Monday-bet-time injury report does not exist historically, so the backtest is graded
    at the **close**; CLV and ATS at the Monday line use Friday information and are lookahead (flagged).
  - Starter: the stored backtest uses the QB who actually started (hindsight). Here the model's starter at bet time is
    **the QB who started the team's previous game** (differs from the actual starter in 660 team-games); the points
    model is still trained on actual-starter rows of earlier seasons.
  - Fired on 130 team-games 2017–25 (mean −1.34 pts); the actual starter differed in 96% of them.

### 12.4 Shadow: nfl-v3-blend
- **Rule:** blend = w × v3 + (1 − w) × open, for the spread and the total. Open = the Monday 6:00 AM MT save (books'
  median, first snapshot with 4+ books; the NFL Early pick's line). w = least squares of (result − open) on
  (v3 − open) through the origin, fitted on completed earlier seasons only (2020 left out), never the current one; no
  grid. Live w for 2026 (fitted on 2018–25): **spread −0.017, total 0.155** (`nfl_shadows.BLEND_W`; add each August).
  The paper run (05:31) comes before the Monday 6 AM save, so the week's blend rows appear from Tuesday; graded at bet
  time, the blend is the same formula applied to nfl-v3's bet-time row and the Monday open.
- **Backtest open:** the Monday line, TeamRankings `line_history` 2018–22 (last quote at/before Monday 6 AM MT of game
  week, at most 7 days old; 1,299 games) and picksfootball `mon` 2023–25. No NFL open exists before 2018, so the first
  blended season is 2019. v3 input = the bet-time starter rule (§12.3).
- **Fitted w by season:**

  | Season | w spread (n) | w total (n) |
  |---|---|---|
  | 2019 | −0.001 (239) | −0.259 (226) |
  | 2021 | −0.225 (485) | −0.106 (463) |
  | 2022 | −0.172 (751) | +0.096 (729) |
  | 2023 | −0.088 (1,017) | +0.093 (994) |
  | 2024 | −0.063 (1,276) | +0.128 (1,252) |
  | 2025 | −0.051 (1,519) | +0.078 (1,495) |
  | 2026 (live) | −0.017 (1,784) | +0.155 (1,760) |

  **Reading:** next to the Monday line, v3's spread has earned no weight (w ≤ 0 every season); its total a little
  (+0.08 to +0.16 since 2022). Matches T-OPEN's slope at the Monday line (+0.04 ± 0.10).

### 12.5 Backtest results (shadow, exploratory; nothing decided by them)
**A. Monday-line window** (2019, 2021–25 regular season with a Monday line, n = 1,545; CLV = Monday → nflverse close,
on 3+ gaps; slope at the nflverse close through the origin, simple SE):

| Version | ATS 3+ at Monday | CLV pts (3+) | moved our way | Slope at close |
|---|---|---|---|---|
| nfl-v3, actual starter (hindsight) | 249–236–12 (51.3% ± 4.4) | +0.667 ± 0.089 | 49.7% (n = 497) | +0.042 ± 0.098 |
| nfl-v3, bet-time starter rule | 249–257–12 (49.2% ± 4.4) | +0.289 ± 0.078 | 42.5% (n = 518) | −0.065 ± 0.086 |
| nfl-v3-auto-override (lookahead here) | 248–254–12 (49.4% ± 4.4) | +0.352 ± 0.081 | 43.8% (n = 514) | −0.072 ± 0.089 |
| nfl-v3-blend | 1–0 (one 3+ gap) | – | – | −0.035 ± 0.180 |

Accuracy in the same window (MAE vs the final score): Monday line spread 9.936 / total 10.540; nfl-v3 (bet-time rule)
10.348 / 10.722; blend 9.947 / 10.543. Totals O/U 3+ at Monday: nfl-v3 223–199–5 (52.8% ± 4.8); blend has no 3+ gaps.

**B. Close window** (2017–19, 2021–25 regular season, n = 2,127, graded at the nflverse close):

| Version | ATS 3+ at close | Slope at close | Spread MAE |
|---|---|---|---|
| nfl-v3, actual starter (hindsight) | 393–368–15 (51.6% ± 3.6) | +0.080 ± 0.078 | 10.218 |
| nfl-v3, bet-time starter rule | 410–404–16 (50.4% ± 3.4) | −0.064 ± 0.071 | 10.419 |
| nfl-v3-auto-override | 403–398–16 (50.3% ± 3.5) | −0.071 ± 0.072 | 10.403 |

On the 110 regular-season team-games where the auto-override fired (2020 out): spread MAE 12.052 (bet-time rule) →
11.742 (auto-override) vs 11.582 with the actual starter: the suggestion closes ~2/3 of the gap to knowing the starter.
ATS 3+ at the close on those games 34–28 / 27–22 / 29–24 (n too small to read).

Per-season ATS 3+ at Monday: v3 actual 39–38, 35–37, 53–47, 32–36, 32–35, 58–43; v3 bet-time 34–41, 34–45, 55–46, 30–44,
36–37, 60–44; auto-override 33–40, 34–44, 55–45, 29–44, 37–38, 60–43 (2019, 2021–25).

**Reading (exploratory):** the auto-override is an accuracy fix where it fires (−0.31 MAE on those games, −0.016
overall) with no betting signal; the blend shows v3's spread adds nothing to the Monday line and its total a little.
Neither is nominated; both keep running as shadows.

### 12.6 Audit: which starter each NFL test and adoption was graded with (2026-12-01)
Bet-time re-reports, where listed, are **reported only; original decisions unchanged**. None run yet: the user asked to see
this table first. Accuracy tests graded at the close with the actual starter are mostly fair (the market knows the
starter by kickoff; NFL audit 2026-11-16 §2.4); the re-report shows how much survives without knowing him in advance.

| Item (date) | Type / outcome | Starter in grading | Bet-time re-report |
|---|---|---|---|
| nfl-v1 settings (11-16) | settings adoption | none (no QB feature) | not needed |
| T-QB (11-16) | passed → nfl-v2 adopted | actual (nflverse schedule) | done, below: fails at bet time |
| T-skill (11-16) | rejected | actual | not re-run: its player-data pipeline (scratch) no longer exists; needs a rebuild |
| T-CAL (11-16) | rejected | actual | done, below: fails either way |
| T-MATCH 2021–25 (11-16) | rejected (season count) | actual | done, below: gain survives |
| T-WEEK (11-16) | rejected | actual | done, below: fails either way |
| T-HIST 2006–16 (11-16) | replication | actual | pending (1999+ rebuild) |
| T-MATCH clean 2006–16 (11-16) | passed → nfl-v3 adopted | actual | pending (1999+ rebuild) |
| nfl-v3 adoption (11-16) | adoption | actual | pending (with the two above) |
| T-QB2 (11-16) | rejected | actual | pending (1999+ rebuild: careers from 1999, judged 2011–25; listed as 2017–25 by mistake, corrected) |
| T-OPEN, T-OPEN-B (11-17) | supported | bet-time rule (previous starter, IR exception) | not needed |
| H-STAKES (11-23) | failed | none (no model line) | not needed |
| nfl-v3-wk, nfl-v3-ss Stage 1 | not run | rebuild rows = actual starter | flag before running |
| N-WX, N-TOT-B1 (2027) | registered | market test / live projected starter | not needed |

The 1999+ rebuild waits for nflverse to republish 1999–2000 on the new EPA model (as nfl-v3-wk / nfl-v3-ss Stage 1).

**Bet-time re-reports, run 2026-12-01 (scratch `shadows/rereport.py`, read-only, 117 s, 0 calls). Reported only;
original decisions unchanged.** Both starter versions are graded on today's data (after the 2026-11-25 nflverse EPA
reload), 2021–25 incl. playoffs, 2020 out, n = 1,424, vs the nflverse close; the original figures (old data) are in
each test's own section. Bet-time starter = the QB who started the team's previous game; the points model is trained
on actual-starter rows of earlier seasons and only the predicted games use the rule (as T-OPEN). Slope at the close =
OLS with intercept, paired bootstrap of games (2,000); calibration = margin on our spread through the origin.

| Test (decision) | Spread MAE, actual | Spread MAE, bet-time | Seasons better (actual / bet-time) | Δ slope at close (actual / bet-time) | Total MAE (actual / bet-time) | 2026 wk 1–10, paired (actual / bet-time) |
|---|---|---|---|---|---|---|
| T-QB (passed → nfl-v2) | 10.217 → 10.140 | 10.217 → 10.324 | 4 / 1 | +0.020 ± 0.064 / −0.030 ± 0.049 | 10.646 → 10.575 / 10.646 → 10.640 | – |
| T-MATCH 2021–25 (rejected, 3 of 5) | 10.140 → 10.083 | 10.324 → 10.269 | 4 / 4 | +0.075 ± 0.057 / +0.057 ± 0.042 | 10.575 → 10.540 / 10.640 → 10.608 | +0.028 ± 0.136 / +0.007 ± 0.136 |
| T-WEEK (rejected) | 10.140 → 10.183 | 10.324 → 10.357 | 1 / 1 | −0.023 ± 0.027 / −0.015 ± 0.020 | 10.575 → 10.627 / 10.640 → 10.673 | +0.119 ± 0.054 / +0.118 ± 0.053 |
| T-CAL (rejected) | 10.140 → 10.143 | 10.324 → 10.328 | 1 / 2 | +0.005 ± 0.009 / +0.009 ± 0.019 | unchanged | −0.005 ± 0.013 / +0.021 ± 0.032 |

- Per season, spread MAE change (2021–25): T-QB actual −0.21 +0.17 −0.03 −0.13 −0.19, bet-time +0.02 +0.24 +0.27 +0.06
  −0.06; T-MATCH actual −0.17 +0.08 −0.01 −0.14 −0.04, bet-time −0.16 +0.10 −0.04 −0.12 −0.05. T-CAL's k by season
  (2021–26): actual 0.90 0.95 0.93 0.97 1.02 1.03; bet-time 0.77 0.84 0.84 0.86 0.90 0.92. Calibration: T-QB 1.25 → 1.13
  (actual) / 1.25 → 1.03 (bet-time); T-MATCH 1.13 → 0.95 / 1.03 → 0.88. Line SD: v1 4.01, v2 4.74, v3 5.96–5.97.
- **Reading:** T-QB's gain is entirely knowing who actually started; with the previous-game starter the QB adjustment
  makes the spread worse (it would fail its own rule). T-MATCH's gain doesn't depend on the starter. T-WEEK and T-CAL
  fail either way.
- **Limits:** the bet-time rule is cruder than live (nflverse's projected starter, updated during the week), so live sits
  between the two columns; and a coefficient learned on actual starters (26 pts per EPA) applied to the rule's noisier
  input likely exaggerates the harm. A version trained on bet-time rows would be a new variant (not run).
- **Info:** on today's data with the actual starter, T-MATCH 2021–25 is better in 4 of 5 seasons (2023 −0.01; the
  original, on old data, found +0.02 and 3 of 5). Nothing changes: nfl-v3 was adopted on 2006–16.

### 12.7 nfl-v3-ss moved to 2028–29 (user, 2026-12-01, before any 2027 data exists)
- **Change:** nfl-v3-ss's judged stage (Stage 2) runs over 2028–29 instead of 2027–28. Its Stage 1 (2006–16, bar 2.24,
  2027 NFL family) and every rule and bar are unchanged.
- **Reason:** the judged tier allows at most 2 challengers per judging season (§12.1); 2027 already holds nfl-v3-wk
  (2027–28) and N-TOT-B1 (2027). A 2027 start would make three.
- **Meanwhile:** if Stage 1 passes and it is built before 2027, it runs as a shadow in 2027 (reported only).

### 12.8 N-WX classified as a market test (2026-12-01)
N-WX compares the bet-time → last pre-kickoff total move in weather-tagged vs untagged open-air games; no alternative
model line is judged against nfl-v3, so it is a market test and uses no challenger slot. Its registration and its place
in the 2027 NFL family (bar 2.24) are unchanged.

### 12.9 Shadow: nfl-v3-auto-avail (user, 2026-12-01; paper only, reported only)
- **Rule:** nfl-v3 plus the full availability rule applied automatically: the Overrides QB suggestion in full when the
  model's starting QB is listed Out or Doubtful, × the chance he sits when Questionable (by final practice status), plus
  every flagged non-QB starter's points from `nfl_availability` (snap-rule starters; Out/Doubtful/IR in full,
  Questionable × chance he sits; position costs; effects add up). Graded at the latest daily save before kickoff.
- **Why:** the logged picks reflect the overrides entered by hand; this shadow measures the rule itself (as
  nfl-v3-auto-override does for the QB part).
- **Timing:** the paper run (05:31) reads the availability rows the worker wrote the previous morning (the availability
  job runs after the injury job, after the paper run), and the week's report loads Thursday, so at the Monday bet time
  it equals nfl-v3 except for starters already on IR.
- **Backtest that cleared it:** docs/nfl-player-availability-2026-12-01.md A4 (spread MAE 10.2994 vs QB-only 10.3259,
  2018–25, walk-forward).

---

## 13. NBA: nba-v1 settings search and backtest (registered 2026-12-03 by the user, before any 2016+ run)

nba-v1 = `cfb/nba_ratings.py` + `cfb/nba_model.py` as of commit 483fc77 (team box scores only: no player
availability, by the user's choice "A" of 2026-12-03; availability is a later, separately registered nba-v2).
Data: `nba_team_games` (NBA.com box scores), Kaggle closing lines (`lines` provider 'kaggle', evaluation only),
TeamRankings moneylines (`nba_moneylines`, evaluation only). Market lines are never model inputs.
**Already seen before this registration:** 2010-2015 one-step rating checks and the step 3 walk-forward vs the Kaggle
close on 2010-2015 (provisional settings, slopes +0.07 to +0.38). Nothing from 2016 on has been run.

### 13.1 Part A: settings search (2010-2015 only)
- Grid, 72 settings: `half_life_days` 20 / 30 / 45 / 70 × `prior_days` 20 / 40 / 70 × `last_weight` 0.25 / 0.5 / 1.0 ×
  `alpha` 1 / 10. Points model unchanged (`FEATURES`).
- Each setting: walk-forward rows from 2008, each season 2010-2015 predicted by a model trained on earlier seasons.
- **Choice: lowest pooled spread MAE vs actual results, 2010-2015** (no market line used). Ties at 3 decimals → longer
  half-life, then smaller alpha, then larger last_weight, then longer prior_days. A winner on a grid edge is reported,
  the grid is not widened. The chosen settings are frozen in `nba_ratings.SETTINGS`.

### 13.2 Part B: one run on 2016-2026 with the frozen settings
- **Judged games:** regular season 2016-2026 (seasons by ending year) except no-crowd games (Orlando bubble from
  2020-07-30, all of 2020-21): 10 judged seasons (2016-2020 pre-bubble, 2022-2026). No-crowd games reported apart.
- **Reported, not judged:** per season and pooled spread and total MAE (ours vs Kaggle close), calibration (slope of the
  margin on our spread), miss by days into the season, back-to-back / rest coefficients, and **the injury gap
  (hindsight, labelled so):** spread MAE and slope at the close split by whether either team was missing a player who
  averaged 25+ minutes over his team's previous 10 games (from `player_boxscores.csv`: no row, or 0 minutes, in this
  game while on the team's previous game). This sizes the availability effect for nba-v2; it decides nothing.
- **Judged (3 tests, one-sided bar 2.13 SE; SE clustered by game day (US Eastern date), t(G − 1)):**

| # | Measure | Pass |
|---|---|---|
| S-CLOSE | slope of (actual margin − close spread) on (our spread − close spread), Kaggle close | ≥ 2.13 SE **and** slope > 0 in ≥ 7 of the 10 judged seasons |
| T-CLOSE | slope of (actual total − close total) on (our total − close total), Kaggle close | same |
| S-MOVE | slope of (close spread − open spread) on (our spread − open spread) | ≥ 2.13 SE **and** > 0 in ≥ 7 of the judged seasons with an open (all 10) |

- **S-MOVE's open:** the first `nba_moneylines` row with `kind = 'move'` and `seen_at < start_time` (TeamRankings, ~24-31 h
  before tip), converted spread = −0.03148 × T × logit(no-vig home probability), where **T = the mean Kaggle closing
  total of all games on the 30 days before the game's day** (never the game's own close). Games without an open or
  with a home or away moneyline under |100| are left out (count reported). The ~0.8-pt conversion noise sits in both
  the open and our gap; it biases the slope toward 0, never away from it.
- **Fixed:** no reruns, no other settings, cut-offs, books or season splits; results recorded here pass or fail.
- **After:** the replay is saved as `nba-v1` in `predictions` (`is_backtest = true`). **No real bets whatever the
  result**; step 5 (live predictions) is paper only for the rest of 2026-27. A pass on S-CLOSE or S-MOVE makes 2027-28 the
  pre-registered live test (rules written before October 2027); failing all three = nba-v1 is an accuracy model only and
  nba-v2 (availability from the timed injury reports, 2019+) is the next step.

### 13.3 Part A result (run 2026-12-03, `python -m cfb.nba_model choose`, log `research/nba/grid-2026-12-03.log`)
- **Chosen: half_life_days 45, prior_days 40, last_weight 0.25, alpha 10**, pooled spread MAE 2010-2015 **9.3328**.
  Next: 30 / 40 / 0.25 / 10 at 9.3334 (same at 3 decimals → longer half-life wins, as registered).
- On the grid edge for last_weight (lowest value) and alpha (highest): reported, grid not widened.
- The surface is flat: all 72 settings within 9.333-9.430; every top-ten setting has last_weight 0.25.
- Frozen in `nba_ratings.SETTINGS`. Part B not yet run.

### 13.4 Part B result (run once 2026-12-03, `python -m cfb.nba_model backtest -`, log `research/nba/backtest-2026-12-03.log`)
13,209 games saved as `nba-v1` backtest predictions (2016-2026). Judged games: 12,038 (no-crowd 1,168 apart).

| # | Pooled slope (day-clustered SE) | z vs bar t(G−1) 2.132 (G ≈ 1,600) | Seasons positive | Result |
|---|---|---|---|---|
| S-CLOSE | +0.039 ± 0.035 | +1.11 | 6 of 10 | **FAIL** |
| T-CLOSE | −0.043 ± 0.038 | −1.14 | 4 of 10 | **FAIL** |
| S-MOVE | +0.149 ± 0.011 (n 11,979, every judged game with a close had an open) | +13.17 | 10 of 10 | **PASS (rule), see caveat** |

- **Caveat on S-MOVE (found after the run; the registration was wrong here):** §13.2 said the open's conversion noise
  "biases the slope toward 0, never away from it". It doesn't: the same noisy open is in x (ours − open) and in y
  (close − open), so noise alone gives a positive slope of about var(noise) / var(x), with no information in our
  number. The same issue as NFL T-OPEN (Monday-line noise), settled there by T-OPEN-B with a market-implied
  benchmark. **The pass stands as recorded, but nothing is concluded from it until a follow-up, registered before it
  runs, separates the artifact** (e.g. a market-implied benchmark like B1 in the regression). The rule is not changed.
- Reported: spread miss behind the close in every season, 0.24-0.56 pts (2016 9.34 vs 9.07 … 2026 11.39 vs 10.83);
  totals 0.22-0.94 behind. Calibration 0.93-1.08 until 2023, then **1.12 / 1.13 / 1.14 (2024-26): our spreads too small
  lately**. Miss gap vs the close by days into the season: 0.29 (0-14), 0.37, 0.25, 0.33, **0.56 (day 120+)**: late
  season (rest, tanking, shutdowns) is where we lose most.
- Schedule coefficients (trained through 2025): home +0.48 per side on top of the ratings' edge, own back-to-back
  −0.99, opponent's +1.08, 3+ days rest +0.39 / +0.27.
- No-crowd games: 11.08 vs close 10.62.
- **Injury gap (hindsight, reported only):** games with a 25+ minute player missing on either side (n 3,721, 31%) miss
  10.66 vs close 10.22 (gap 0.44, slope at close +0.067 ± 0.056); full-strength games (n 8,317) 10.32 vs 9.96 (gap 0.36,
  +0.018 ± 0.043). Absences of this kind explain only a small part of our gap to the close.
- **Consequence (as registered):** no real bets; step 5 = paper only for the rest of 2026-27. S-CLOSE failed; S-MOVE's
  pass is held pending the follow-up, so the 2027-28 live test is not set up on it yet. nba-v1 = an accuracy model.

### 13.5 S-MOVE-B: is S-MOVE more than open-line noise? (registered 2026-12-03, approved by the user as written before any code was written or run)
**Question.** S-MOVE found the line moves toward nba-v1 between TeamRankings' day-before open and the close (+0.149,
13 SE). The open is a moneyline converted to a spread (~0.8 pts of conversion noise, plus the quote's own noise), and
that noise e sits in both x = ours − open and y = close − open, so any line built without e "sees the line move toward
it". This asks whether nba-v1 knows anything about the move beyond the market's own earlier view. Same design as NFL
T-OPEN-B (§ T-OPEN-B).

**Benchmark (fixed now): NBA B1, a market-implied line** built only from earlier Kaggle closing spreads, no basketball
data, no scores:
- *Fit:* close = R_away − R_home − H · home, home = 1 except neutral sites and the bubble (0), exactly
  `nba_ratings.load_team_games`' flag. Ridge on the standardised close, alpha 10, no other terms.
- *Games and weights:* exactly nba-v1's frozen ratings (`nba_ratings.SETTINGS`): games that tipped off before the game
  day's first tip, this season at 0.5^(age / 45 days), last season at 0.25 × fade (1 → 0 over 40 days), regular season.
- *Prediction:* B1 spread = R_away − R_home − H · home.
- B1 never sees nba-v1, the open, results or anything after the cutoff.

**Games and lines.** Exactly S-MOVE's set: the same 11,979 judged games, the same converted open, the same Kaggle close.
No new data. Replication first: S-MOVE's slope must reproduce (+0.1491) before the main test is read.

**Main test.** One regression over the 11,979 games, move = close − open:

  move = a · (ours − open) + b · (B1 − open) + c

(equivalently a · (ours − B1) + (a + b) · (B1 − open) + c: e enters only through B1 − open, so a is free of it).
**Supported if a ≥ 2.13 SE above zero** (S-MOVE's bar; SE clustered by game day, t(G − 1)) **and a > 0 in ≥ 7 of the 10
judged seasons** (same regression per season).

**Reported, deciding nothing:** b; B1's own S-MOVE slope (move on B1 − open) beside nba-v1's +0.149; the same two-gap
regression with result − open as the outcome (does our gap predict results at the open once B1 is in?); how often B1
and nba-v1 sit on the same side of the open and their gap correlation; spread MAE of nba-v1, B1, open and close.

**Expectation, written now.** If open noise drives S-MOVE, B1's own slope will be close to ours (≈ 0.1–0.2) and a small.
If nba-v1 adds information, a stays clearly positive with B1 in.

**Then:**
- *Supported:* S-MOVE stands as a real finding. NBA paper-tracking is built at a timed day-before line for the rest of
  2026-27 (live source: our ESPN line log, `espn_lines`, first-seen DraftKings line before a fixed bet time to be set in
  step 5), and the 2027-28 live test is registered before October 2027. Still no real bets.
- *Not supported:* S-MOVE is recorded as explained by open-line noise; nba-v1 stays an accuracy model; next is nba-v2
  (player availability).
- No variants afterwards: no other benchmarks, weights, opens, conversions, seasons or gap sizes.

**Count.** One judged run. NBA judged tests after this: four.

**Amendment to S-MOVE-B (approved by the user 2026-12-03 before the real run; found by a synthetic check, nothing had run on real data).**
A synthetic check of the code (truth T; ours = T + u, B1 = T + v, open = T + e, close = T, so nba-v1 knows nothing extra)
gave **a = +0.123 ± 0.003** from the registered regression: B1 is itself a noisy measure of the market's view, so
putting it in the regression removes only part of the shared open noise (errors in variables). The registration's line
"e enters only through B1 − open, so a is free of it" is wrong; the registered test would pass on noise alone.
- **Replacement estimator (proposed): instrumental variables.** move = k · (ours − open) + c, with (ours − open)
  instrumented by **z = ours − B1** (z contains no open noise: B1 and nba-v1 never see the open). k = cov(move, z) /
  cov(ours − open, z). Synthetic check: noise only → k −0.007 / −0.004 (open noise SD 1.2 / 2.5; the plain slope was
  +0.140 / +0.403); market moving 15% toward nba-v1's extra information → k +0.148 / +0.162.
- **Everything else as registered:** same games, open, close, B1 (and its code), replication first, bar k ≥ 2.13 SE
  (day-clustered: the IV SE from day-cluster sums of z · residual), k > 0 in ≥ 7 of 10 seasons, same reported items
  (the two-gap OLS a and b now reported only), same consequences, no variants.
- **What k measures:** how much the line moves toward the part of our gap that B1 (the market's earlier closes) doesn't
  share, which is the registered question.
- **Note for NFL T-OPEN-B (already run, 2026-11-17):** it used the same two-gap regression, so its a = +0.087 has the same
  weakness. There B1's own move slope (+0.103) was far below ours (+0.388) and b ≈ −0.02 (noise alone would make a ≈ b), so
  its reading is probably right, but it is not proven by that test. Recorded here; nothing changes for the NFL now.

### 13.6 S-MOVE-B result (run once 2026-12-03, `python -m cfb.nba_model s-move-b`, commit 5652a3c, log `research/nba/s-move-b-2026-12-03.log`): **SUPPORTED**
- Replication: S-MOVE +0.1491 ± 0.0113, n 11,979 (exact). B1 computed for all 11,979 games.
- **Judged (IV, instrument ours − B1): k = +0.288 ± 0.018 (16.2 SE; bar t(G−1) 2.132, G 1,596), positive in 10 of 10
  seasons → SUPPORTED.** By season: 2016 +0.10, 2017 +0.06, 2018 +0.04, 2019 +0.32, 2020 +0.30, 2022 +0.42, 2023 +0.31,
  2024 +0.41, 2025 +0.28, 2026 +0.44 (weak 2016-18, strong since). First stage corr 0.416.
- Reported: two-gap OLS a +0.201 ± 0.011, b −0.081 ± 0.010 (b < 0, not ≈ a as noise alone would give). **B1's own
  S-MOVE slope +0.045 ± 0.011**, about a third of nba-v1's +0.149: the open-noise artifact is small. B1 and nba-v1 on the
  same side of the open 67.7%, gap correlation 0.634. Spread MAE: nba-v1 10.417, B1 10.472, open 10.210, close 10.034.
- **Reported, not judged, and NOT a finding yet:** result − open on both gaps gives a **+0.244 ± 0.052** (4.7 SE),
  b −0.096 ± 0.052: our gap seems to predict results at the day-before open, not just the move. That OLS has the same
  errors-in-variables weakness found in 13.5 (result − open shares the open's noise), and the open is a converted
  moneyline, not a bettable spread. It would need its own registration (IV, at a real bettable line) before it means
  anything. At the close nothing is left (S-CLOSE failed).
- **Reading.** Between ~a day before tip and the close the NBA line moves toward nba-v1, by about 29% of the part of
  our gap the market's earlier closes don't share. Not open-line noise. The market gets there by the close.
- **Consequence (as registered):** S-MOVE stands. NBA paper-tracking at a timed day-before line for the rest of 2026-27
  (live source `espn_lines`, first-seen DraftKings line before a fixed bet time, set in step 5); the 2027-28 live test is
  registered before October 2027. No real bets.

### 13.7 NBA paper record: bet time and data (user, 2026-12-03, before the first live game)
- **Bet time: 06:00 MT on game day** (Mountain date of tip-off). Line = ESPN's (DraftKings) line showing then: the last
  `espn_lines` row at or before 06:00 (rows are logged on change), else the first row after 06:00 before tip
  (`line_posted_late`). Close = the last row before tip. Our number = the latest nba-v1 `paper_predictions` row created
  before the bet time (job `nba_daily`, 04:40 MT). View `nba_paper_bet_time` (055).
- Live box scores from ESPN (`nba_team_games.source = 'espn'`, 054): identical to NBA.com's on 80 team-games of 2025-26
  (TOV = ESPN totalTurnovers). Live predictions use the backtest's code paths (`ratings_at`, `expected_row`; the 2016
  replay reproduces the stored backtest exactly).
- Paper only for 2026-27; nothing judged on it. The 2027-28 live test (S-MOVE / bet-time results) is registered
  before October 2027, using this record's design.

---

## 14. NBA: nba-v2 player values (registered 2026-12-03 by the user, before any value was computed)

nba-v2 = nba-v1 + an availability adjustment. Step 2 chooses how a player's value is measured. Data: `nba_player_games`
(056), `nba_team_games`, nba-v1's frozen walk-forward predictions. **Settings seasons 2010-2015 only;** nba-v2's judged
window (2020-2026, timed injury reports) is not touched by anything here.

### 14.1 Definitions (fixed)
- Every quantity for a game uses only games on earlier days. Player history = all his regular-season games from 2007-08,
  exponentially weighted by age, **half-life 180 days** (fixed, not tuned).
- **Impact I** = how much the team's net rating (points per 100 possessions) changes while he is on court instead of a
  replacement / backup. **Absence cost (points) = I × expected minutes / 48 × expected pace / 100**, pace = nba-v1's
  `exp_pace` for the game. Several absent players: costs add up.
- **Expected minutes** = mean of his minutes in his last 10 games played (any team).
- **A, box value:** ridge (α 1) of team-game net rating on the team's per-100-possession box rates (PTS, FGA, FTA, 3PM,
  OREB, DREB, AST, TOV, STL, BLK, PF), fit on all team-games of seasons before the evaluated season (2008 on). Player
  value = β · his weighted per-100 on-court rates; replacement = β · the minutes-weighted mean rates of player-seasons
  under 15 minutes a game in the training seasons. I_A = (value − replacement) × m / (m + K_A), m = his weighted minutes.
- **B, on-off:** per game, on-court margin = his plus-minus, off-court margin = team margin − his plus-minus; on/off
  possessions = team possessions × his minutes share / the rest. I_B = 100 × (weighted on margin / on possessions −
  weighted off margin / off possessions) × m / (m + K_B).
- **C, blend:** I_C = w · I_B + (1 − w) · I_A, w = m / (m + K_C), with A and B at their own K.
- Grid (23 settings): A: K_A 250 / 1,000. B: K_B 1,000 / 3,000 / 8,000. C: every K_A × K_B × K_C 1,000 / 3,000 / 8,000.

### 14.2 The check (2010-2015)
- **Absence games:** team-games where a player with expected minutes ≥ 20 played for this team in its previous game and
  is not in this game's box (a fresh absence; actual absences are fine here: this calibrates values, it predicts nothing).
- Residual = actual home margin − nba-v1's predicted home margin (frozen walk-forward). X = cost(away) − cost(home).
- **Precondition, run first (placebo):** in team-games with no real absence, one eligible player who DID play is drawn at
  random (seed 2027, probability 0.15 per team-game) and costed as if absent. Slope of residual on placebo X must be
  within ±2.5 SE of 0 for every setting; otherwise stop and report before choosing.
- **Choice:** lowest MAE of (residual − X) over absence games, among settings whose slope of residual on X (day-clustered
  SE) is between 0.7 and 1.3. Ties at 3 decimals → C before A before B, then larger K's. Reported: nba-v1's MAE on the
  same games, slope ± SE per setting, the best A and best B, and the same figures on all absences (not only fresh).
- If no setting qualifies, nothing is chosen; report and stop.

### 14.3 Result (run once 2026-12-03, `python -m cfb.nba_players compare`, log `research/nba/player-values-2026-12-03.log`)
- Candidates 2010-2015: 3,979 fresh absences (2,861 games), 8,826 other recent absences, 13,186 placebo draws.
- **Placebo precondition: passed** (largest |z| 2.12 ≤ 2.5), but every B setting's placebo slope sits near −2 SE
  (−0.10 / −0.16 / −0.32): teams with a high on-off player do a little worse than nba-v1 even when he plays. Read the B
  slopes against that: the absence effect is roughly the real slope minus the placebo slope.
- **Chosen by the rule: B (on-off), K_B 8,000** — the only one of 23 settings with a slope in 0.7-1.3: slope +0.965 ±
  0.261, MAE on fresh-absence games 9.247 vs nba-v1 9.259 (−0.012). K_B 8,000 is the grid's largest value (edge,
  reported, grid not widened). All absences: 9.306 → 9.278, slope +1.14 ± 0.17.
- Best A: K_A 1,000, slope +0.25 ± 0.06, MAE 9.581 (worse than nba-v1): our box values overstate absence costs about 4×.
  Every C blend has slope 0.20-0.54 and is worse than nba-v1 or level (the A part carries the overstatement).
- **Reading:** even knowing exactly who sat (hindsight), the best calibrated measure cuts the spread miss on those games
  by only 0.012 points. Availability as measured here explains little of nba-v1's 0.3-0.5 pt gap to the close; with
  timed injury reports (uncertain, earlier) the gain can only be smaller. Large on-off shrinkage (K 8,000 minutes ≈ 3
  seasons of a starter) means most players' costs are small; stars' costs stay meaningful.

## 15. NCAAB: cbb-v1 settings search and backtest (registered 2026-12-04, approved by the user as written before any code was written or run)

cbb-v1 = `cfb/cbb_ratings.py` + `cfb/cbb_model.py` as of commit dbc1abc (team box scores only; points model
`FEATURES` unchanged: full matchup ratings, exp_pace / exp_points, home 1 / 0 neutral / −1, back-to-back, 5+ days rest).
Data: `cbb_team_games` (sportsdataverse / ESPN), lines (evaluation only, never model inputs): `sbro` 2008-2022,
`cbbd-*` 2021-2026.
**Already seen before this registration:** the step 2 one-step rating checks and the step 3 walk-forward on 2010-2015
(provisional settings, results only: spread miss 8.65, no lines). The market lines' own accuracy per season (SBRO and
CBBD vs results; no number of ours) while loading them. **No prediction of ours has been compared with a line, and nothing
of ours from 2016 on has been run.**

### 15.1 Part A: settings search (2010-2015 only)
- Grid, 72 settings: `half_life_days` 30 / 45 / 60 / 90 × `prior_days` 20 / 40 / 70 × `last_weight` 0.25 / 0.5 / 1.0 ×
  `alpha` 2 / 10. Points model unchanged.
- Each setting: walk-forward rows from 2008, each season 2010-2015 predicted by a model trained on earlier seasons.
- **Choice: lowest pooled spread MAE vs actual results, 2010-2015, Division I vs Division I games** (no market line used).
  Ties at 3 decimals → longer half-life, then larger alpha, then smaller last_weight, then longer prior_days. A winner on
  a grid edge is reported; the grid is not widened. Frozen in `cbb_ratings.SETTINGS`.

### 15.2 Part B: one run on 2016-2026 with the frozen settings
- **Judged games:** both teams Division I, regular season and postseason, seasons 2016-2020 and 2022-2026 (10 judged
  seasons; 2021 = few or no crowds, reported apart, as the model already doesn't train on it).
- **The close, one per game, fixed order:** `sbro` → `cbbd-draftkings` → `cbbd-espn-bet` → `cbbd-teamrankings` (first
  that has the number; spread and total chosen separately). **Never `cbbd-consensus`** (wrong sign on 1-2% of games).
  Games without a close are left out (count reported).
- **Judged (2 tests, one-sided Bonferroni 5% → bar 1.96 SE; SE clustered by game day (US Eastern date), t(G − 1)):**

| # | Measure | Pass |
|---|---|---|
| S-CLOSE | slope of (actual margin − close spread) on (our spread − close spread) | ≥ 1.96 SE **and** slope > 0 in ≥ 7 of the 10 judged seasons |
| T-CLOSE | slope of (actual total − close total) on (our total − close total) | same |

- **Noise check before running (CLAUDE.md lesson from S-MOVE):** both tests are run first on simulated numbers with no
  information beyond the close (ours = close + independent noise of our miss's size, real results), 200 draws; the
  rejection rate must be ≤ 5% at the bar, or the design is brought back before Part B runs. No open-line test is judged:
  a shared, untimed open in x and y passes on noise alone (NBA §13.4).
- **Reported, not judged:** per season and pooled spread / total MAE (ours vs the close), calibration (slope of the margin
  on our spread), miss by days into the season (0-20, 21-49, 50-89, 90+), conference play vs non-conference vs
  postseason / neutral, ATS and O/U records at 3+ / 5+ gaps vs the close (with n and SE), schedule coefficients, 2021
  apart, SBRO open → close move on our side (labelled: open untimed, noise biases it upward, decides nothing).
- **Fixed:** no reruns, no other settings, cut-offs, books or season splits; results recorded here pass or fail.
- **After:** the replay is saved as `cbb-v1` in `predictions` (`is_backtest = true`). **No real bets whatever the
  result.** Phase 3 (live predictions for 2026-27) is paper only. A pass on S-CLOSE or T-CLOSE → a 2027-28 live test
  registered before November 2027 at a timed line (ESPN line log); failing both = cbb-v1 is an accuracy model only.

### 15.3 Part A result (run 2026-12-04, `python -m cfb.cbb_model choose`, log `research/cbb/grid-2026-12-04.log`)
- **Chosen: half_life_days 90, prior_days 70, last_weight 0.25, alpha 2**, pooled spread MAE 2010-2015 (D-I vs D-I)
  **8.5484**. Next: 60 / 70 / 0.25 / 2 at 8.5490, 45 / 70 / 0.25 / 2 at 8.5538 (no tie at 3 decimals).
- **On the grid edge for all four settings** (longest half-life and prior, smallest last weight and alpha): reported, grid
  not widened, as registered. The best settings shrink less and remember longer than the grid allowed; a wider search
  could only be a new, separately registered setting (on 2010-2015) for a later version, never a change to cbb-v1.
- Surface: 8.548 (best) to 8.886 (30 / 20 / 1.0 / 10). Alpha matters most (every top-ten setting has alpha 2), then
  prior_days 70. The provisional step 3 settings (60 / 40 / 0.25 / 5) gave 8.652.
- First attempt the same day was stopped unfinished (no setting completed: 6 processes × 8 BLAS threads); rerun from
  scratch with one thread per process (commit 34aaf5e). Frozen in `cbb_ratings.SETTINGS`. Part B not yet run.


### 15.4 Part B result (run once 2026-12-04, `python -m cfb.cbb_model backtest`, commit bef0a08, log `research/cbb/backtest-2026-12-04.log`)
64,870 games saved as `cbb-v1` backtest predictions (2016-2026). Judged: 50,524 spreads / 50,507 totals with a close
(D-I vs D-I, 2021 apart). Close books: SBRO 32,261, ESPN Bet 17,668, DraftKings 4,495, TeamRankings 31.
**Noise check passed** (ours = close + noise, 200 draws): S-CLOSE 2.0%, T-CLOSE 1.5% (≤ 5% required).

| # | Pooled slope (day-clustered SE) | z vs bar t(G−1) 1.962 (G 1,427) | Seasons positive | Result |
|---|---|---|---|---|
| S-CLOSE | +0.189 ± 0.066 | +2.88 | 9 of 10 | **PASS (rule), see caveat: not evidence** |
| T-CLOSE | +0.168 ± 0.022 | +7.72 | 10 of 10 | **PASS** |

- Per season S-CLOSE: 2016 −0.02, 2017 +0.09, 2018 +0.06, 2019 +0.09, **2020 +0.56 ± 0.17**, 2022 +0.17, 2023 +0.08, 2024
  +0.10, 2025 +0.05, 2026 +0.15. T-CLOSE: 2016 +0.34, 2017 +0.43, 2018 +0.33, 2019 +0.23, 2020 +0.16, 2022 +0.28, 2023
  +0.19, 2024 +0.08, **2025 +0.02, 2026 +0.02** (fading toward 0 in the last two seasons).
- **Caveat on S-CLOSE (found after the run, diagnostics on the saved predictions):** the pooled slope was larger than
  8 of the 10 seasons', pointing at outliers. 136 games differ from the close by 15+ points (mean |result − close| 21.1
  vs |result − ours| 11.3): wrong-sign closes. (a) **A loader bug:** on 2020-02-22 and 2020-02-29 the SBRO 2019-20 file
  writes the favourite's spread with a minus sign; `cbb_lines.sbro_pair_lines` flipped those 268 games' favourites.
  Fixed the same day (size of the number only; no other file has minus-signed spreads) and 2019-20 reloaded: those
  days now miss 8.1-8.3 like any other. (b) Scattered CBBD errors (e.g. St. Francis (PA) a 21.5-pt favourite at Troy and
  at Belmont in 2025-26, both CBBD books). Diagnostics already seen (so any follow-up is not blind): S-CLOSE with |ours −
  close| < 15: +0.088 ± 0.021; < 10: +0.078 ± 0.019; gap clipped at ±8: +0.131 ± 0.040. T-CLOSE is not affected by (a)
  (a minus-signed number is never read as a total). **The pass stands as recorded, but nothing is concluded from
  S-CLOSE until a follow-up, registered before it runs, re-tests it on corrected lines.** The rule is not changed.
- Reported: spread miss behind the close every season, 0.0-0.38 pts (pooled 9.024 vs 8.777); totals 13.367 vs 13.132;
  calibration 1.009 (0.97-1.04 by season). Gap to the close by days into the season: +0.61 (0-20), +0.28, +0.23, **+0.05
  (day 90+)**. Records vs the close (our side, includes the bad lines above): ATS 3+ 7,140-6,472 (52.5% ± 0.8), 5+ 53.3%
  ± 1.4; O/U 3+ 9,930-9,170 (52.0% ± 0.7), 5+ 52.8% ± 1.1. Total bias 2016 +3.29 (shot clock 35 → 30 s in 2015-16).
- Schedule coefficients (trained through 2025): home +1.01 per side on top of the ratings' edge, own back-to-back
  −1.32, opponent's +0.35, rested 0.00 / +0.19. 2021 (no crowds, apart): 9.42 vs close 9.04.
- SBRO open → close toward us on 3+ open gaps: +0.377 pts (untimed open; the fake-number smoke test gave +0.74 from
  noise alone: decides nothing).
- **Consequence (as registered):** no real bets; phase 3 = paper only for 2026-27. T-CLOSE passed → a 2027-28 live
  totals test at a timed line, registered before November 2027. S-CLOSE: held pending the follow-up.

### 15.5 S-CLOSE-B: spreads vs the close on corrected lines (registered 2026-12-04, approved by the user before it ran)
- **Not blind:** the §15.4 outlier diagnostics (+0.078 to +0.131 depending on the cut) were seen before this was written;
  hence the stricter bar.
- Predictions: the saved `cbb-v1` backtest rows (unchanged; no model rerun). Judged games: as §15.2 (both D-I, 10 seasons,
  2021 apart). Close: §15.2's order, on lines as of commit 7b7657f (SBRO minus-signed spreads fixed).
- **Line-quality rule (fixed before running):** leave out a game when any other provider in `lines` for that game (except
  `cbbd-consensus`) has a spread more than 6 points from the close. Games with no second book are kept. Count reported.
- **Pass:** slope of (actual margin − close) on (our spread − close) ≥ **2.24** day-clustered SE (t(G − 1)) **and** > 0 in
  ≥ 7 of the 10 judged seasons. Same noise check as §15.2 first (≤ 5% of 200 draws).
- One run; result recorded pass or fail. A pass → spreads join the 2027-28 live test with totals; a fail → cbb-v1 spreads
  are an accuracy number only.

### 15.6 S-CLOSE-B result (run once 2026-12-04, `python -m cfb.cbb_model s-close-b`, commit bd6e78d, log `research/cbb/s-close-b-2026-12-04.log`): **PASS**
- 88 games left out by the line-quality rule (of 50,524). Noise check 0.5% of draws.
- **Slope +0.088 ± 0.020 (n 50,436, 1,427 game days), z +4.29 vs bar 2.244; positive in 9 of 10 seasons** (2016 −0.02;
  2017-2026 +0.01 to +0.17; 2020 +0.56 → +0.01 with the corrected lines).
- **Size:** our spread carries a little information the close lacks: about 9% of our disagreement with the close shows
  up in results. Too small to bet at the close: ATS 3+ 6,943-6,445 (51.9% ± 0.8) vs break-even ~52.4%. Spread miss 9.024
  vs close 8.744.
- **Consequence:** spreads join totals in the 2027-28 live test, at a timed earlier line (where the gap to the market is
  larger), registered before November 2027. No real bets; 2026-27 = paper only.

## 16. Basketball paper test, rest of 2026-27 (registered 2026-12-04, approved by the user as written before any lean was graded)

**Why now:** the NBA and NCAAB paper records are clean (0 graded leans when this was written: NBA 4 leans, first tip-off
2026-12-04 17:00 MT; NCAAB 5, first 2026-12-05 10:00 MT). About 4,000 NCAAB and 900 NBA games remain this season,
enough to answer the question in April 2027 instead of waiting for 2027-28.

### 16.1 What is tested, frozen
- **Models:** nba-v1 and cbb-v1 exactly as live now (code as of this section's commit; frozen SETTINGS; no changes,
  retraining rules or features until the judging run). No overrides apply. Market lines are never inputs.
- **Our number:** the latest `paper_predictions` row made before the bet time (views 055 / 061).
- **The line (bet time):** ESPN's line showing at 06:00 MT on game day, else the first line after it and before tip-off
  (`line_posted_late`), as views `nba_pick_results` / `cbb_pick_results` row `taken = 'first'`; graded with
  `grade_bet()`, units at ESPN's price (−110 if none).
- **Games:** tip-off after the commit time of this section through the end of each league's 2026-27 season (NBA regular
  season; NCAAB through the national final, postseason included), with both a paper number and a bet-time line.
  NCAAB: both teams Division I. NBA: regular season only (as view 055).
- **One look:** judged once, after both seasons end (about 2027-04-20). The Results pages keep showing the records along
  the way (they always do), but nothing is stopped, changed or concluded from them before the judging run.

### 16.2 Judged (5 tests, one plan: one-sided Bonferroni 5% → bar **2.33** SE; SE clustered by game day (US Eastern date), t(G − 1))

| # | League | Measure | Pass |
|---|---|---|---|
| C-S6 | NCAAB | slope of (actual margin − bet line) on (our spread − bet line) | ≥ 2.33 SE |
| C-T6 | NCAAB | slope of (actual total − bet total) on (our total − bet total) | ≥ 2.33 SE |
| C-ATS3 | NCAAB | spread leans with a 3+ gap at the bet line: win rate vs 52.4% (pushes out), SE = sqrt(p(1−p)/n) with p = 0.524, day-clustered | ≥ 2.33 SE above 52.4% |
| N-S6 | NBA | as C-S6 | ≥ 2.33 SE |
| N-T6 | NBA | as C-T6 | ≥ 2.33 SE |

- **Noise check first** (as §15.2): each slope test on simulated numbers (bet line + independent noise of our miss's
  size, real results, 200 draws) must pass ≤ 5%; C-ATS3 the same with a coin-flip side. A failing design goes back to the
  user before any judged number is read.
- **Minimum size:** NCAAB fewer than 1,500 graded spread leans, or NBA fewer than 400 (e.g. the ESPN line log broke), =
  that league's tests are reported as **inconclusive**, not failed.

### 16.3 Reported only
Records Early (bet line) and Late (last line before tip-off) by gap (all / 3+ / under 3) and totals, units and ROI;
share of lines posted after 06:00 and median delay; line move bet → close toward our side (labelled: decides nothing,
the shared bet line is in both terms); NCAAB by month and Top 25 / not; NBA back-to-back games.

### 16.4 Consequences, fixed now
- **No real bets this season, whatever happens.**
- **C-S6 and C-ATS3 both pass** → NCAAB becomes eligible for small real stakes in 2027-28 under a separate betting plan
  (stake size, books, stop rule) registered before November 2027. Likewise **N-S6** with a 3+-gap record above 52.4%
  (reported) for the NBA. Totals passes alone → totals-only eligibility, same conditions.
- **Slope passes but ATS3 does not** → information but no bettable edge at this line: paper again in 2027-28, with any
  change (earlier bet time, gap rule) registered before the season.
- **Fails** → that league's model is an accuracy model only; no betting plan.
