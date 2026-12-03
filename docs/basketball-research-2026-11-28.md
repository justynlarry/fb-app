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
