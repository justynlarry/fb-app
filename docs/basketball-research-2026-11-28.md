# Basketball (NBA + men's college) — data sources and scheduling, research 2026-11-28

Research only: nothing built, 0 CFBD / CBBD calls and 0 Odds API credits used. "Checked" = fetched live today from
devGray; "reported" = from docs or search results, not verified.

## 1. What we'd need (mirroring football)

| Football piece | Basketball equivalent |
|---|---|
| Schedule + final scores | ESPN scoreboard (both leagues), CBBD `/games` (college) |
| Per-play efficiency (EPA, success) | Per-possession efficiency + four factors (eFG%, TO%, ORB%, FT rate), pace |
| Ridge opponent adjustment, home field | Same idea (KenPom-style): `pts/100 ~ offense + opp defense + home`; neutral sites matter |
| Market lines (evaluation only) | ESPN DraftKings open/close (free, going forward), Odds API snapshots, CBBD `/lines` (college history) |
| Injuries / QB value | NBA: official injury reports (timestamped history) + ESPN injuries. College: none (same as CFB) |
| Live scores page | ESPN scoreboard (score, period, clock; timeouts/possession probably not, see 2.1) |

## 2. Sources

### 2.1 ESPN site API (free, no key; already used by the poller) — checked
- `site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=YYYYMMDD`: 11 NBA games on Nov 27.
- `.../mens-college-basketball/scoreboard?dates=YYYYMMDD&groups=50&limit=400`: all Division I (55 games Nov 27;
  Saturdays reach ~150). `groups=50` is college-only (it empties the NBA response).
- Scoreboard `odds[0]` for upcoming games: DraftKings spread/total with **open and close** (`pointSpread.home.open/close`).
  Game summaries (`/summary?event=`) carry the same in `pickcenter`, plus team box scores and full play-by-play.
- **History is unusable for lines:** past summaries hold one mixed-provider line (consensus / numberFire / TeamRankings) in
  2016–22 and none in 2024–25. So ESPN lines are a forward-only collection, like the NFL Monday saves.
- **DraftKings "open" may be a lookahead line**, as with CFBD's DK open (audit 2026-11-16): MIA @ NYK Nov 27 showed open
  NYK +5.5 → close −2.5. Time it ourselves (save the first sighting) before trusting it.
- Live fields: final games have no `situation`. Community docs say ESPN gives no basketball timeouts; possession is
  doubtful. **Check on a live game tonight** before designing the scores row.
- `.../nba/injuries`: works (27 teams, 100 players, with comment and date). `.../mens-college-basketball/injuries`: empty.

**Update 2026-12-02 (NBA line history, sampled 3 games each in Dec 2017, 2019, 2021–25):** past summaries
`pickcenter` has `consensus` + `teamrankings` (+ `numberfire` to ~2020) spread and total in 2017–18 to 2022–23
(one untimed number each, close-ish; providers differ by up to 2 pts on a game), **nothing in 2023–24 and 2024–25**,
and DraftKings in 2025–26. So ESPN alone gives a free close-ish line for ~6 of the last 9 seasons, enough for an
accuracy-at-the-close check like the NFL's nflverse line, never an edge test. Kaggle "NBA Betting Data | October 2007 to
June 2026" (`cviaxmiwnptr/nba-betting-data-october-2007-to-june-2024`): licence CC0 per the page, sources Sportsbook Reviews Online / ESPN /
Sportsbook Review (user read the page); in `reference/nba_2008-2026.csv`, loaded as `lines` provider `kaggle` (personal
use only: SBRO's terms forbid reuse whatever the uploader's licence says). Live timed lines: `espn_lines` (from 2026-12-02). Live ESPN NBA possession: never set
(checked on 9 games); timeouts + bonus come from the summary (CLAUDE.md item 23).

### 2.2 sportsdataverse-data (GitHub releases, free, ESPN-derived, updated daily) — checked
Release tags in `sportsdataverse/sportsdataverse-data` (parquet + csv, files named by season = ending year, 2027 = 2026-27):
- NBA: `espn_nba_schedules`, `espn_nba_team_boxscores` (1994–2027), `espn_nba_player_boxscores`, `espn_nba_pbp`
  (2002–2027), `espn_nba_game_rosters`, `espn_nba_injuries` / `espn_nba_depthcharts` (current season only).
- **`nba_stats_injury_report` (2019–2027): every official NBA injury report with `report_datetime`**, game, team,
  player, status, reason, previous status, ids. That's what lets a backtest use only what was known at bet time
  (the NFL file has only the Friday report, untimed).
- College: `espn_mens_college_basketball_{schedules, team_boxscores, player_boxscores, pbp}` (2003–2027), plus
  `ncaa_mbb_*` (pbp, possessions, lineups, matchup stints, RAPM, 2010–2027), `mbb_ratings` / `mbb_player_value` (2006–).
- No basketball betting release (only `espn_cfb_betting`).
- Sizes are small (NBA team box 2026 = 140 KB parquet). pyarrow is already in requirements.txt. Same lesson as Test 5:
  read only the needed columns from pbp files.

### 2.3 CollegeBasketballData (CBBD) — spec checked (free, no quota), no calls made
- Same company and **same monthly limit as CFBD** (football and basketball calls share one quota; we have 571 left this
  month). Free key; tier limits not shown on the site. Spec: `https://api.collegebasketballdata.com/api-docs.json`.
- Every list endpoint returns **up to 3,000 rows**, so a full D-I season (~5,800–6,300 games) needs 2–3 calls split
  by `startDateRange` / `endDateRange`. Test 1 call first and stop on 0 rows (CLAUDE.md conference lesson).
- Useful endpoints: `/games` (incl. neutral site, tournament, Elo start/end), `/games/teams` (team box with possessions,
  pace, four factors, ratings), `/lines` (per provider: spread, overUnder, moneylines, **spreadOpen, overUnderOpen**),
  `/lineups`, `/substitutions`, `/plays/date`, `/ratings/adjusted` (their own adjusted efficiency, a benchmark only), `/rankings`.
- Unknown until 1 call: which `/lines` providers and seasons exist (`/lines/providers`, 1 call). If it matches CFBD
  (Bovada/DraftKings/ESPN Bet from ~2021), it's the college line history, with the same Bovada-vs-DK open caveat.

### 2.4 Market lines
- **The Odds API** (our key): `basketball_nba`, `basketball_ncaab`. Our measured cost: 1 credit per market per region per
  call, so spreads+totals+h2h = 3 per league per snapshot. Free plan 500/month (football uses ≈ 283 in season).
  Paid: $30/month for 20,000 credits, history from mid-2020 (featured markets) on paid plans only.
  Budget examples (Nov–Feb overlaps football): 2 leagues × 2 snapshots/day × 3 markets ≈ 360/month → over 500 with
  football. 1 snapshot/day, spreads+totals ≈ 120/month → fits (~400 total) but gives no Early/Late pair.
- **NBA history, free:** none clean. Candidates: Kaggle "NBA Betting Data, Oct 2007 – Jun 2024" (scores, spreads,
  totals; check license and which line), Princeton DSS "Historical Sports Odds" (NBA 2006–23 open/close; access unclear),
  sportsbookreviewsonline NBA/NCAAB archives (same no-reuse terms as the NFL copy; personal use, user's own download).
  TeamRankings has per-game open/close pages: **don't scrape** (same as picksfootball: hand copies only).
- Paid history: Odds API (mid-2020+), a $189 "NBA open/close 9 books 2018–2026" pack (unverified). Pre-register before buying.

### 2.5 Not usable / not needed
- `stats.nba.com` (nba_api) and `cdn.nba.com` live JSON: timed out / 403 from devGray (Akamai bot rules). ESPN covers it.
- Basketball-Reference / Sports-Reference: data-use terms forbid scraping.
- KenPom: paid subscription, no API, terms forbid scraping. Bart Torvik: free CSVs reported, terms not found. Neither is
  needed (we build our own ratings; CBBD `/ratings/adjusted` and sportsdataverse `mbb_ratings` are free benchmarks).
- SportsDataIO / Sportradar: paid. Sportradar's feed has timeouts and bonus if the live page ever needs them.

## 3. Scheduling: replacing the football "week"

Basketball has games almost every day: NBA ~1,230 regular-season games, 0–15 a night; college ~5,800 D-I games,
up to ~150 on a Saturday.

**Recommendation: two units.**
1. **Slate day** = what pages navigate by. A game belongs to the Mountain-time date of its tip-off (late West Coast tips
   are still that evening; Hawaii/overseas games are rare edge cases). Scores/Predictions get a date picker
   (‹ Today ›, calendar dropdown). "Today" switches to tomorrow once every game is final + a few hours (like the
   12/24-hour rule now).
2. **Week** = Monday–Sunday in Mountain time, numbered from the season's first Monday, stored in `games.week` like
   football. The NBA's own awards weeks and the college AP poll (released Mondays) both use Mon–Sun weeks. This keeps the
   existing week machinery working (`pick_results`, the Results week picker built today, `make_week_nav`), and Results can
   offer All / by week / by month. `season` = the ending year (2026-27 = 2027), as CBBD and sportsdataverse do.
   `season_type` regular / postseason (NBA play-in + playoffs; college conference tournaments count as regular, as football
   counts conference title games; NCAA/NIT = postseason).

**Model timing:** ratings update daily, not weekly: replace "weeks played" with games played (or days since season start)
for the fade and the uncertainty band. Predict each morning for that day's slate plus the next 2 days.

**Bet-time rule (to decide):** basketball lines usually post the evening before or the morning of. NBA news lands on game
day: initial report by 5 PM local the day before; game-day report 11 AM–1 PM local (8–10 AM for early tips), updated every
15 minutes since Dec 2025. Candidate: Early = first snapshot ≥ 9 AM MT on game day with 4+ books; Late = last snapshot before
tip. Needs 2 snapshots a day per league (about 4 + 2–3 for the evening), so it's the paid Odds API plan, or ESPN DraftKings
only for one of them.

## 4. Model notes (for later)

- College fits our football design closely: team efficiency ratings, ridge, home court, lots of games (≈ 5× FBS football:
  much better statistical power), no injury feed. Preseason priors (returning minutes, recruiting, transfers: CBBD has
  `/recruiting/*` and `/recruiting/portal`) faded over the first ~10 games. Neutral-site tournaments in Nov and March.
- NBA: the market is very efficient, and player availability (stars, rest, load management) moves lines 3–8 points.
  A team-only model will look flat, as nfl-v1 did. Needs player values (on/off or RAPM from pbp; sportsdataverse has some)
  × the timed injury report, plus rest days / back-to-backs / travel. Possibly paper-only, like the NFL.
- Garbage time: basketball versions exist (score margin × time left); market-free, so no leak (unlike sdv's football WP).

## 5. Suggested order

1. Live scores for both leagues (ESPN, free): tables already league-aware; check timeouts/possession on a live game first.
2. Start collecting lines now (ESPN DraftKings line on every poll, first-seen time stored; it's free) so 2027-28 has a timed
   record whatever we buy.
3. College backfill from sportsdataverse (0 calls), CBBD `/lines` once checked (≈ 2–3 calls/season), ratings + backtest.
4. NBA after college, with the injury-report work.
5. Decide the Odds API plan before adding basketball snapshots (credit budget above).

## Sources
- CBBD API spec: https://api.collegebasketballdata.com/api-docs.json · site: https://collegebasketballdata.com/
- sportsdataverse-data releases: https://github.com/sportsdataverse/sportsdataverse-data/releases · hoopR: https://github.com/sportsdataverse/hoopR
- NBA injury report: https://official.nba.com/nba-injury-report-2025-26/ · Dec 2025 rule change: https://www.nbcsports.com/nba/news/nba-lays-out-injury-reporting-policies-reviewing-other-sports-betting-policies-tanking-rules
- The Odds API: https://the-odds-api.com/ · NBA: https://the-odds-api.com/sports-odds-data/nba-odds.html · NCAAB: https://the-odds-api.com/sports-odds-data/ncaa-basketball-odds.html
- nba_api cloud-IP note: https://pypi.org/project/nba_api/
- ESPN basketball timeouts (community): https://github.com/vasqued2/ha-teamtracker/wiki/Known-Defects-in-the-ESPN-API
- Historical odds: https://dss.princeton.edu/catalog/resource6741 · https://www.teamrankings.com/nba/odds-movement/over-under/results/
- Data-use terms: https://www.sports-reference.com/data_use.html

**History loaded (2026-12-02, `cfb/nba_history.py`, details in CLAUDE.md item 24):** 22,808 regular-season games
2007-08 to 2025-26; Kaggle closing lines on all of them; ESPN pickcenter lines on every game 2016-17 to 2022-23 and on
2025-26 games from Nov 24, 2025 (DraftKings with openers). Kaggle matches closing numbers, not openers: the only openers
are 2025-26 DraftKings, so history supports accuracy-at-the-close checks, not edge tests.

**Second Kaggle download (2026-12-02, `reference/nba_kaggle_csv.zip`, CC0 per the page, sources SBRO / ESPN / Sportsbook
Review; personal use only; read straight from the zip, never extracted).** Six NBA.com-based files, game ids like
`0022401230` (002 regular, 004 playoffs, 005 play-in):
- `game_odds.csv` (96 MB): TeamRankings **moneyline** movement only (no spreads or totals), 1996-2026 ids but odds from
  2008-09: rows `open`, `close` and timestamped moves (median 11 per game). `open` = the first timestamped row.
  Checked against our tip-off times: every row is before tip; the open is **24-31 h before tip from 2015-16 on** (11-15 h in
  2007-09, 2011-12, 2013-14); last pre-tip row ~1-1.5 h before. Close agrees with Kaggle's on the favourite 98.5%.
  **Opens for 2009-10, 2010-11 and 2012-13 are broken** (favourite flips open → close 22%, 36%, 56% vs 6-10% elsewhere;
  open Brier far worse): don't use them. So: a timed day-before moneyline open for ~13 seasons, convertible to an
  approximate spread (fit ML ↔ spread on the Kaggle closes).
- `team_boxscores.csv` (61 MB): official NBA.com team box + advanced (`poss`, `pace`, off/def rating, four factors, quarter
  splits), 1996-97 to 2025-26, regular + playoffs. Better than sportsdataverse's (official possessions).
- `player_boxscores.csv` (767 MB): per player per game, minutes, box, plus-minus, NBA.com ids: player values / availability.
- `play_by_play.csv` (3.2 GB): NBA.com actions with clock, score, shot location: on/off or RAPM later; read in chunks.
- `games_index.csv` (all games 1996-2026, scores), `games_schedule.csv` (2025-26 only, incl. Cup, play-in, playoffs).
- No spreads/totals history, no injury reports (those stay: Kaggle closes, sportsdataverse `nba_stats_injury_report`).

**Step 1 of nba-v1 done (2026-12-03).**
- `052_nba_team_games.sql` + `nba_history boxscores`: NBA.com team box scores for **all 22,808** regular-season games
  2008-2026 (matched by NBA.com team id, stable through SEA→OKC, NJN→BKN, NOH→NOP; then home, away, Eastern date ±1).
  Neutral-site games where NBA.com names no home team (2024-25 Cup semis, Mexico City / Berlin / London 2025-26) are
  matched both ways round. Scores agree with `games` on every game but one: **0021400328 (2014-12-12, POR at CHI)**, NBA.com
  115-106 (quarters add up), ESPN/sportsdataverse 115-96 in `games`.
  **2025-26 regular season has no advanced stats in the file** (poss, pace, ratings 0 → stored NULL); counts are complete.
  Box-score possessions FGA − OREB + TOV + 0.44·FTA run 1.5-1.9 above NBA.com's (r ≈ 0.93 every season): **the model uses
  the box-score estimate in every season** (live 2026-27 box scores from ESPN have counts only, so history and live match).
- `053_nba_moneylines.sql` + `nba_history moneylines`: 467,127 rows, 22,761 games (5 neutral games skipped). Close's
  favourite = Kaggle spread's favourite 98-99.8%. **Correction to the note above:** the broken opens are seasons **2011,
  2012, 2014** (2010-11, 2011-12, 2013-14; mostly near-even placeholders, 2014 open vs close r 0.34, Brier 0.243 vs 0.201);
  2010 and 2013 are fine (r 0.99, 0.96). ~400 timed rows sit ~1 year after tip (a later matchup filed under the game) and
  2022 has a row ~5 min after tip on 149 games: use only `seen_at < start_time`. 2008 has a close only.
- **Moneyline → spread:** spread = c × total × logit(no-vig home p), c = −0.03148 (fit on Kaggle closes, its own MLs).
  Spread per logit drifts −6.2 (2008) → −7.6 (2023) but is 3.0-3.4% of the total every season. TeamRankings closes
  converted this way sit 0.65-1.0 pts from Kaggle's close (bias ≤ 0.16, same side 98%) = the conversion error. Opens
  converted sit 1.1-2.3 pts from the close. In the backtest the total must be known at open time (not the game's close):
  use a leak-free stand-in, e.g. the league's mean closing total over the previous weeks.
- Same day: `games` 2014-12-12 POR at CHI corrected to 115-106 (`nba_history.SCORE_FIXES` keeps a reload from undoing
  it); **2026-27 loaded** with `nba_history games 2027` (311 finished games Oct 20 - Dec 1, + the live poller's; 322 by
  Dec 2). The Kaggle file has no 2026-27 box scores: live box scores will come from ESPN (step 5).

**Step 2 of nba-v1 (2026-12-03): ratings built, `cfb/nba_ratings.py`.** One-step-ahead check on 2010-2015 only (provisional
settings: half-life 45 days, last season 0.5 fading over 40 days, alpha 1): ratings beat season-to-date averages on all
7 metrics in all 6 seasons (ORtg MAE 7.9-8.6 vs 8.1-8.7 per 100, pace 3.05-3.14 vs 3.11-3.22). Home ORtg edge per side
+1.53 / 1.63 / 1.56 / 1.74 / 1.26 / 1.15 (2010-15), falling as league-wide. 2016+ not looked at (judging seasons).

**Step 3 of nba-v1 (2026-12-03): points model built, `cfb/nba_model.py`.** Walk-forward on the settings seasons 2010-2015
only (provisional rating settings), vs the Kaggle close:

| season | n | spread miss ours / close | slope at close | total miss ours / close | calibration |
|---|---|---|---|---|---|
| 2010 | 1,230 | 9.44 / 9.33 | +0.38 ± 0.12 | 13.70 / 13.26 | 1.01 |
| 2011 | 1,230 | 8.87 / 8.74 | +0.27 ± 0.12 | 14.13 / 13.88 | 1.03 |
| 2012 | 990 | 9.57 / 9.27 | +0.07 ± 0.13 | 14.22 / 13.18 | 1.03 |
| 2013 | 1,229 | 9.34 / 9.12 | +0.32 ± 0.13 | 13.74 / 13.53 | 0.97 |
| 2014 | 1,230 | 9.37 / 9.19 | +0.23 ± 0.11 | 13.95 / 13.60 | 0.99 |
| 2015 | 1,230 | 9.52 / 9.14 | +0.08 ± 0.10 | 13.95 / 13.41 | 1.04 |

Schedule coefficients (trained through 2014, points for this team): home +1.11 (on top of the ratings' home edge),
own back-to-back −0.78, opponent's +1.15, 3+ days rest +0.29 / +0.35. The positive slopes are on the seasons used to
set things up, so they are not evidence; the judging seasons 2016-2026 come in step 4 with frozen settings.

**nba-v2 step 1 (2026-12-03): players loaded.** `056_nba_players.sql`: `nba_players` (NBA.com id, ESPN id, name) +
`nba_player_games` (players who played only; the NBA.com file has no DNP rows). History: `nba_history players`
(player_boxscores.csv): 2,100 players, 478,726 player-games 2008-2026; every team-game has players; minutes add up to
240 (+25 per OT) in all 45,616 team-games; player points add up to the team's in all but 3 (1-2 pt slips in NBA.com's
file: 2013 LAL, 2016 CLE, 2017 IND). Live: `espn.nba_box` returns team + player boxes from one summary;
`nba_live.save_players` links ESPN athletes to NBA.com players by name key (accents, punctuation, Jr./III removed; same
name → last played for this team). 2026-27 backfill (`nba_live players`): 429 linked, 0 same-name choices, 59 new (all
2026 rookies / new signings, list in `research/nba/player-links-2026-12-03.log`); points add up in all 644 team-games,
minutes within ±3 (ESPN whole minutes). The daily `nba_daily` job now saves players with each new box.
Next (step 2): player values from games before each date only.
