# Parking lot

Ideas we want to remember but aren't building yet. Each item says where it came from.
When we decide to build one, move it into the build order in `CLAUDE.md` and delete it here.

## Pages / UI

### Team ratings page
Adjusted offense and defense ratings for each team, with a chart of how they changed
week by week through the season.
*Source: design brief "First web pages" #2; CLAUDE.md Pages #3 ("Later").*

### Charts
Add a small JS chart library for rating trends and backtest results.
*Source: design brief, Architecture (app container).*

### Avatars (Norse gods, cartoon)
**Status (2026-12-03): BUILT and live** (see CLAUDE.md item 25). Kept here for the design notes; remove when no longer useful.
Each user picks an avatar from a fixed set (no uploads). Shown in the header, home greeting, My bets, Results
bettor tables; initials in a coloured circle until one is picked.
- **Final set (13):** `design/avatar-drafts/round-4/` = odin, thor, loki, loki-toboggan, freyja, heimdall, tyr, frigg,
  sif, baldr, valkyrie, fenrir, sleipnir (`.svg`, 128×128 in a circle, ~3 KB each, 39 KB total). Contact sheet
  `round-4/big.png` (128/64/40/28 px, light + green header). Rounds 1 and 3 kept for history.
- **Style (settled):** from the user's two stock references (not in the repo): chunky dark outline, flat muted fills,
  each god told apart by hat / helmet / beard / props, minimal faces. Mythological details, not Marvel's: Odin's
  wanderer hat + leather patch + raven, red-bearded Thor with an iron cap and a short-handled hammer, Loki hooded (no
  horns), Tyr's Tiwaz shield, Baldr's mistletoe, Fenrir's broken fetter. Weak spots: Sleipnir is just a horse at bust
  size (the name carries it), hooded Loki least clear at 28 px.
- **Next step, integration (user, 2026-12-02):** users pick one on /account, and **the avatar's name is shown when
  picking** (e.g. a labelled grid: picture + "Toboggan Loki" under it, and the current choice named). Display names:
  Odin, Thor, Loki, Toboggan Loki, Freyja, Heimdall, Tyr, Frigg, Sif, Baldr, Valkyrie, Fenrir, Sleipnir.
- **Build:** user types `050` (`users.avatar TEXT`; 049 is the NBA migration), `AVATARS` list (key → display name) +
  `AvatarIn` + `POST /api/account/avatar`, `session_user` returns avatar, `u.avatar` in the queries that list other
  users. Claude copies the SVGs to `cfb/web/static/img/avatars/` (with `?v=`), builds the picker on /account and the
  display (header, home greeting, My bets, Results bettor tables; name as tooltip / alt text).
- **Coordinate with the NBA session:** the build touches `_macros.html`, `style.css` (+ `?v=` in base.html),
  `main.py`, `CLAUDE.md`: one session edits those at a time; commit only your own files by name.
*Source: user, 2026-12-02.*

## Model / data

### Compare with outside ratings
Show our ratings next to SP+, FPI, Elo, SRS and CFBD's CORE as a sanity check, and
possibly use them as extra preseason priors. SP+ is already cached; the others cost
about 1 call per season each.
*Source: design brief (lists them "for comparison only"); `reference/cfbd-free-tier-metrics.md` §8.*

### Try the newer CFBD endpoints
`/passing/*` (CPOE, target depth), `/rushing/*` (run direction, offensive line splits) and
`/punting/*` may be useful model features. Test one call each to confirm they're on the free tier.
*Source: `reference/cfbd-free-tier-metrics.md`.*

### Moneyline / win probability
Turn the predicted margin into a win probability and compare it with the market
moneylines (`/lines` already includes `homeMoneyline`/`awayMoneyline`).
*Source: the moneyline data is already in the cached `/lines` responses.*

### NFL injury news and line moves
Show each NFL game's injury news next to how the line moved, including news that comes after we'd have bet
(Friday statuses, Sunday inactives): who is Out / Doubtful / Questionable or newly on IR, when it was posted,
and the line before and after. The point is to see how much the market moves on injuries, not to bet on it.
Sources: ESPN core API team injuries (live, timestamped, with a news note); nflverse injuries and weekly rosters
(IR = roster status `RES`) for history. Line before/after needs NFL odds snapshots (about 2 Odds API credits each).
*Source: user request, 2026-11-16.*

### NFL late-season stakes test
Once nfl-v1 exists: does a team with nothing to play for do worse than our line and the market expect? Build a
standings-based measure (games left vs. distance from a playoff spot, clinched/eliminated) instead of the rough
record proxy used in the exploration (≤ .350 vs .500+ in the final 4 weeks covered 47.6% ±4.6, n=445). Pre-register
it and judge it on seasons not used in the exploration (2026 on), since 1999–2025 produced the idea.
Division games and head-to-head records: parked (see CLAUDE.md, NFL situations).
*Source: user, 2026-11-16.*

## Bigger scope

### NBA and men's college basketball
Add both as new leagues, college first. Research done 2026-11-28 (nothing built):
`docs/basketball-research-2026-11-28.md`, with sources, scheduling and the suggested order.
- **Sources:** ESPN scoreboard for live scores and schedules (free, already polled for football);
  sportsdataverse play-by-play for the college backfill (0 calls); CollegeBasketballData (CBBD, free tier) for
  college lines; The Odds API for live lines (needs a credit budget decision first).
- **Scheduling:** games almost every day, so pages navigate by **slate day** (Mountain date of tip-off, ‹ Today ›
  picker); a Monday–Sunday **week** stored in `games.week` keeps the week machinery (`pick_results`, Results and
  My bets week pickers) working. `season` = ending year (2026-27 = 2027).
- **Model:** college fits the football design (ridge team ratings, home court, ≈ 5× the games of FBS). NBA lines
  move 3–8 points on player availability, so a team-only model will look flat (as nfl-v1 did): likely paper-only
  at first, with player values × the timed injury report, plus rest / back-to-backs.
- **Order:** live scores for both → start logging lines (free ESPN DraftKings line, first-seen time) → college
  backfill + backtest → NBA with injury work → Odds API plan.
- **Before starting:** split `main.py` (below). Every league adds pages, queries and league tabs.
- League-aware already: `league` column, our own ids, `pick_league()`, league tabs. New code should keep
  sport-specific logic in sport-specific modules, as football does (`nflverse.py`, `nfl_model.py`).
*Source: user, 2026-12-02 ("we're gonna build NBA in the near future, possibly NCAA Basketball as well").*

### Split `cfb/web/main.py` into routers
As of 2026-12-02 it is 3,196 lines: 40 routes, 70 functions, 17 input models, 58 SQL queries (~1,250 lines of SQL).
Same code, only moved, using FastAPI's `APIRouter`:
```
cfb/web/
  main.py            app, login middleware, include the routers (~150 lines)
  common.py          connect, viewer_tz, pick_league, add_my_bets, attach_parlay_legs, ...
  models.py          the input models (BetIn, ParlayIn, ...)
  routes/            predictions.py (+ /bowls), scores.py (+ /game, /team), results.py,
                     bets.py (+ parlays), admin.py, account.py (login, signup, favourites, time zone)
```
Each route file keeps its SQL next to the code that runs it.
- **When:** off-season, after the bowls; **before basketball** (each new league would otherwise add to the one file).
  Not mid-season: a pure move gains nothing on game days.
- **How:** one area at a time, starting with `bets.py` (newest, self-contained). Before each move, save every page's
  HTML (and the API answers); after it, compare: they must be identical.
- **Typing:** `.py` is the user's under the CLAUDE.md rule (mostly cut/paste + imports; Claude gives the plan per
  file and checks), unless the user makes an exception for the move.
*Source: user question, 2026-12-02 ("does it feel like main.py is getting really long?").*
