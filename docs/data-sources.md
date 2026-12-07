# Data sources and what their terms allow

Written 2026-12-07 for one question: **could this app ever be sold or made public, and which data would block it?**
It is not legal advice. Terms change: the "checked" column says what was looked at and how. "Terms page" means a
search summary of the provider's own terms on 2026-12-07, **not** a full read. Re-read every term in full (and ask
a lawyer) before any commercial or public use.

Today the app is private (invite-only accounts), and every source below is used within its terms for that.

## Summary

| Verdict | Sources |
|---|---|
| **OK for a commercial product (with conditions)** | CFBD / CBBD, The Odds API, Open-Meteo *paid plan*, nflverse (CC BY attribution; underlying NFL data is the NFL's), Wikipedia facts, our own derived data |
| **Needs a paid plan or a change first** | Open-Meteo (free tier is non-commercial only) |
| **No commercial rights / unclear** | ESPN (scoreboard, summaries, core API, logos), sportsdataverse files (ESPN-derived), NBA.com box scores |
| **Personal use only, never republish** | SBRO (football + NCAAB files), Kaggle NBA betting file (SBRO-based), picksfootball.com tables, other `reference/` line files |

## Source by source

| Source | What we use it for | Where in the app | What the terms appear to allow | Checked |
|---|---|---|---|---|
| **CollegeFootballData (CFBD)** + **CollegeBasketballData (CBBD)**, same key | College football games, advanced stats, lines (incl. Bovada open), drives, coaches, SP+, talent; NCAAB lines 2021–26 | `cfb/cfbd.py`, `load.py`, `drives.py`, `cbb_lines.py` | Commercial use allowed on every tier (tier = quota only). Reported limits: no reselling the raw data as a bulk download or substitute API; keep the key server-side; derived work may be published. Restrictions are in sections 3–6 of the terms. | Terms page (search summary) + a third-party summary |
| **The Odds API** | Live odds snapshots, both football leagues (spreads, totals, moneylines): the market "now", pick prices | `cfb/odds.py` | Display in a website or app is allowed, **including commercially**, as long as the data isn't the main product being resold. Reselling or redistributing it as a data service gets the key revoked. | Terms page (search summary) |
| **ESPN public JSON** (site scoreboard, game summaries, core API) | Live scores for all four leagues; NFL / NBA / NCAAB schedules; ESPN line log (`espn_lines`); NBA / NCAAB box scores; TV networks; NFL venues; head-coach watch | `cfb/espn.py`, `coach_watch.py`, `nfl_venues.py`, `nba_live.py` | **Undocumented API, no published terms for third parties.** ESPN's site terms are general; nothing grants rights to build a product on these endpoints, and they can change or vanish. Fine for private use; a commercial product would need a licensed feed (e.g. SportsDataIO, Sportradar). | Not checked (no API terms exist) |
| **ESPN logo CDN** | Team logos on every page | templates (`a.espncdn.com`) | Logos are the schools' / leagues' **trademarks**; hot-linking ESPN's copies adds ESPN's terms on top. Drop them (or license them) for any public product. | General knowledge |
| **nflverse** (games.csv, play-by-play, starters, injuries, rosters, snap counts) | NFL schedule, closing lines 2016–25, team stats, QBs, injuries, availability, drives | `cfb/nflverse.py`, `nfl_*.py` | Package code MIT. Data releases listed as **CC BY 4.0** (attribution); FTN charting data is CC BY-SA 4.0 (we don't use it). nflverse itself says NFL data belongs to its owners and is governed by their terms, which is the open question for commercial use. | Search of nflreadr docs |
| **sportsdataverse** (cfbfastR play-by-play, NBA / NCAAB schedules and team box files) | College play-by-play (`plays`), NBA history schedule, NCAAB history | `cfb/plays.py`, `nba_history.py`, `cbb_history.py`, `cbb_live.py` | Code MIT; **the data is scraped from ESPN**, so it carries ESPN's (unclear) rights. Private / research use only. | General knowledge |
| **NBA.com stats** (via the Kaggle zip: team box scores, players) | NBA team box + advanced stats 2008–26, player games | `nba_history.py` (`boxscores`, `players`) | NBA.com's terms restrict commercial use of its stats. Private only. | General knowledge |
| **Open-Meteo** | Weather forecasts (college + NFL) and historical weather research | `cfb/weather.py` | Data CC BY 4.0, but the **free API is non-commercial only** (10k calls/day). Commercial use needs a paid plan (Standard / Professional / Enterprise; historical data reportedly Professional+). | Terms page (search summary) |
| **Wikipedia** | Offensive / defensive coordinators 2015–26 | `cfb/coordinators.py`, table `coordinators` | Facts (who coordinated where) aren't copyrightable; article text is CC BY-SA. We store names only. OK. | General knowledge |
| **SBRO** (sportsbookreviewsonline) archives | NFL lines 2016–21 (`nfl_line_moves`), NCAAB lines 2008–22 (`lines` provider `sbro`) | `line_moves.py`, `cbb_lines.py`; files in `reference/` | **Personal use only, no reuse.** Research and backtests only; never shown publicly. | Site terms (noted when loaded) |
| **Kaggle "NBA Betting Data 2007–2026"** | NBA closing lines (`lines` provider `kaggle`), TeamRankings moneylines | `nba_history.py` | Page says CC0, but it is built on SBRO / Sportsbook Review data, and the uploader can't clear those terms. **Personal use only.** | Kaggle page (2026-12-02) |
| **picksfootball.com** tables (copied by hand) | NFL Monday-line history 2023–26 | `line_moves.py` | **Personal use only, no reuse without written permission.** | Site terms (noted when loaded) |
| **Other `reference/` files** (TeamRankings `line_history.csv`, SuperContest, aussportsbetting, spreadspoke, bookmaker odds) | NFL research (N-LUCK, situations, H-STAKES) | `research/` only | Mixed / unknown; treat all as personal research only. | Not checked |
| **API-Sports** (`APISPORTS_KEY`) | Nothing live (tested once for injuries, 2026-11-14) | none | n/a | n/a |

## Our own material

| Item | Status |
|---|---|
| Model outputs, picks, `pick_log`, backtests, ratings | Ours. But backtest *claims* graded against SBRO / Kaggle lines would need re-grading on licensed lines before being published. |
| Avatars (`static/img/avatars/`, drawn in `design/avatar-drafts/`) | Ours. |
| Barlow Condensed font | SIL Open Font License: fine commercially. |
| Loki's Toboggan poster / icon / pitch images | **Confirm their origin** (who made them, under what licence) before any public use. |
| `design/reference-images/` (stock, one iStock) | Not ours; reference only, never served, git-ignored. |

## If this ever goes public: the work list

1. **Live scores and schedules:** replace ESPN with a licensed feed. This is the largest cost.
2. **Logos:** remove them or license them; team names alone are fine.
3. **Weather:** Open-Meteo paid plan (or drop the weather flag).
4. **Lines:** The Odds API is fine for display. Re-grade any published track record only on lines we're allowed
   to show (Odds API snapshots, CFBD), not SBRO / Kaggle / picksfootball.
5. **NFL:** keep nflverse attribution; get a view on the NFL-data question.
6. **NBA / NCAAB history:** NBA.com and sportsdataverse data stay research-only; a public basketball product
   would need licensed stats.
7. Re-read every term above in full, and have a lawyer look at the plan (betting advice and affiliate rules vary by
   state).

## Sources checked 2026-12-07

- CFBD terms: https://collegefootballdata.com/terms (and https://sportsapis.dev/apis/collegefootballdata, third-party)
- The Odds API terms: https://the-odds-api.com/terms-and-conditions.html
- nflreadr reference manual: https://cran.rstudio.com/web/packages/nflreadr/refman/nflreadr.html
- Open-Meteo terms and pricing: https://open-meteo.com/en/terms, https://open-meteo.com/en/pricing
