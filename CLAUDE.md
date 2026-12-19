# Loki's Toboggan (college football + NFL) — Claude instructions

Self-hosted app that predicts college football spreads and totals, compares them with
market lines, and shows live Division I scores. Personal use only; reached over the
home LAN or Tailscale. The original design brief is `cfb-model-prompt.md`. This file
overrides it where they differ.

## Who types what (most important rule)

- **The user keys all Python (`.py`) and SQL (`.sql`, and SQL inside Python strings).**
  Claude must not create or edit those files. Instead, Claude:
  - explains what the next file/function needs to do and why,
  - gives the code in chat in small, typeable chunks (one function or one table at a time),
  - reviews what the user typed (read the file, point out bugs),
  - **when the user asks Claude to check, review or look at something they typed (any wording,
    e.g. "it's in", "check it", "check and correct"), Claude also fixes the errors in place**
    (bugs, typos, indentation, style), without adding new features or changing the design, and
    explains each fix so the user learns from it (user, 2026-11-23),
  - runs it/tests it when asked and explains errors.
  The goal is that the user writes and understands the backend. Prefer clear, plain code
  over clever code in anything Claude suggests for the user to type.
- **Claude keys all HTML, JS and CSS**, including Jinja templates (`app/templates/*.html`)
  and static assets (`app/static/`).
- **The user runs all Linux commands that install software or change the system**
  (`apt`, `sudo`, Docker installs, `docker compose up/build`, git setup, service
  changes). Claude gives the commands in chat with a one-line explanation of each, and
  the user runs them. Claude may run read-only checks itself (`cat`, `ls`, `docker ps`,
  `--version`, viewing logs) to diagnose problems.
- Other files (`docker-compose.yml`, `Dockerfile`, `.env.example`, shell/cron scripts,
  `requirements.txt`, docs): Claude writes these unless the user says otherwise.

## Secrets

- `.env` holds `CFBD_API=...`. Never print, log, echo, commit or bake it into an image.
  Read it only via Compose `env_file`. Keep `.env` in `.gitignore`; commit `.env.example`.

## Stack

```
docker-compose.yml
├── db      postgres:17, named volume, NO published port
├── app     FastAPI + Jinja2 + HTMX (web UI, reads only from Postgres)
└── worker  Python ingestion, live-score poller, model, predictions (APScheduler)
```
- The web app never calls external APIs directly. The worker fetches and writes to
  Postgres; pages read from Postgres. One poller serves every browser.
- Networking: Docker bypasses ufw for published ports. Publish the web port only on a
  specific LAN IP (decided below), never 0.0.0.0. Never publish Postgres.
  Tailscale runs on the host, not in a container.
- Nightly `pg_dump` to a mounted `backups/` directory (overrides and bet logs can't be
  re-fetched).
- PHP isn't needed. Page speed here depends on querying cached data in Postgres and
  sending small HTML fragments, not on the backend language.

## Data sources

### CollegeFootballData (CFBD), free tier: 1,000 calls/month
- Base `https://api.collegefootballdata.com`, header `Authorization: Bearer $CFBD_API`.
- Check `/info` for remaining calls before any bulk job. Report how many calls each step used.
- Pull whole seasons per call (omit `team`). Cache everything; never re-fetch stored data.
  After the backfill, refresh only the current week (~5–10 calls/week).
- Always pass `excludeGarbageTime=true` where supported.
- OpenAPI spec (free, no quota): `https://api.collegefootballdata.com/api-docs.json`.
- Not on the free tier, don't use: `/scoreboard`, `/live/plays`, adjusted metrics/WEPA,
  weather, GraphQL.

### Live scores
CFBD can't drive the live page: `/scoreboard` and `/live/plays` are paid, `/scoreboard`
has no timeout counts, and polling every minute on a Saturday would use the monthly
quota in a day. The live poller uses a separate source (ESPN, see Decisions).
It polls only while games are in progress (from the schedule already in
Postgres), about every 30–60 s, and idles otherwise.

## Pages

Sort order on both game pages: kickoff time, then visiting team alphabetically.
Store times in UTC; display in the user's local time zone (`TZ` in `.env`).

1. **Scores (live, auto-updating).** One row per game, left to right:
   visiting team | home team | (not started: day, date, kickoff time) |
   score (visitor – home) | quarter + clock | possession | timeouts (visitor / home).
   Auto-refresh with HTMX polling (`hx-trigger="every 30s"`) of a fragment endpoint.
   Final games show "Final"; mark the team with the ball.
   This week = 24 h after the last game, 12 h for the NFL (2026-11-17). Week picker (2026-11-17): `/scores?league=&season=&week=[&season_type=postseason]`, every week since 2016; past
   weeks don't poll and fall back to `games` final scores (live_scores only since 2026-11-15). Claude typed the
   `main.py` part at the user's request (rule unchanged).
2. **Predictions.** visiting team | home team | day, date, kickoff |
   predicted line | predicted over/under, each with an uncertainty band from the backtest
   (e.g. "−6.5 ±11"; wider early season / vs FCS). Market spread/total and the difference
   were hidden by default to avoid anchoring; **since 2026-11-12 the user wants them shown by default**
   ("Hide market & picks" button, remembered per browser). Pick column: Play / Caution / Pass with backtest
   win rate and game count. The live tier rule lives in `cfb/picks.py make_pick()` (used by the page AND the
   worker's `record_picks`, so the pick shown is the pick recorded); `PICK_RATES_SQL` repeats it for the
   backtest rates: change both together. Market "now" = median of The Odds API books (`market_now` view).
   Week picker (2026-11-16): `/predictions?season=&week=[&season_type=postseason]`, lists weeks with live
   (non-backtest) predictions, i.e. from 2026 week 11. "This week" on predictions/overrides = week of the next game not
   over for 12+ h (scores page keeps 24 h). Past weeks show the last pre-game line and recorded pick, graded.
3. Later: team ratings page, backtest report, overrides entry.
4. **League toggles (2026-11-17):** Results, Backtest and Overrides take `?league=nfl` (shared `league_tabs` macro).
   NFL Results/Backtest hide the opener-based columns (no NFL opener) and the Caution tier; NFL Overrides hides the
   college-only "Starting QB out" helper. `NFL_PREDICTIONS_SQL` now applies overrides like the college page, so the
   NFL page and the NFL pick logger (`picks.UPCOMING_SQL`) show the same line. Phones/tablets (≤1024 px) show NFL
   nicknames only (`team_name` macro, `.team-city`). Claude typed the `main.py` part at the user's request (rule
   unchanged).
5. **Live score + Pass leans (2026-11-25):** predictions pages show the live score and ESPN clock (`status_detail`) in
   the kickoff cell (as of page load; no auto-refresh). Results: "Pass (lean side, not bets)" card, and Pass games in
   "Picks, last 3 weeks" graded on our lean (`RECENT_PICKS_SQL` now takes every row with a `side`). Claude typed the
   three `main.py` SQL lines at the user's request (rule unchanged).
   **H-LEAN registered 2026-11-25 (reported only, 2027; model-tests.md):** 2026 Late Pass leans 50–38 but Early 44–47 on
   the same games, backtest Pass at open 51.0% (n = 1,999): noise so far, not bet. Measures go in `report_2027.py`.
   **H-P4LEAN (registered and run 2026-12-07): NOT SUPPORTED** (Pass leans P4 vs P4 minus rest at the Bovada close
   −1.0 pts, −0.44 SE, 2021–25; flipped P4 leans 46.9%): the 2026 35–20 was noise. Dropped.
6. **Shared game cells + NFL open → now (2026-11-26):** both predictions pages use `_macros.html`
   `market_line_cell` / `market_total_cell` / `weather_cell` and one phone-card layout (`.predictions tr.game`, ≤760 px);
   the scores page's card rules are `.scores:not(.predictions)` (both predictions tables carry `.scores` for the desktop
   look, and those rules had stacked NFL Line + O/U into one grid cell). `NFL_PREDICTIONS_SQL`: now = `market_now` book
   median (nflverse before Nov 17), open = first 4+-book save from Monday 6 AM MT of game week (CTE `week_open`, user typed).
   NFL saved picks show the O/U lean under 3 off, like college. Bump `style.css?v=` in base.html on every CSS change.
   **Same day (Claude typed it at the user's request, rule unchanged):** `kickoff_cell` and `pick_cell` are shared too (with
   `result_badge`, `provisional_outcome`, `rate_text` in `_macros.html`); the NFL page's pick now comes from `make_pick()`
   (main.py, `open_spread` = None like `record_picks`, so no NFL Caution) using `market_now` best_* columns in
   `NFL_PREDICTIONS_SQL`: all 15 unstarted NFL picks matched `pick_log`. College rows render identically (139 rows checked).
   Desktop (≥1025 px; was ≥761 until 2026-12-02): headers, our line, weather, teams and kickoff may wrap, so both tables fit
   a 1440 px window. **Tablets (761–1024 px) use the game cards too, two per row** (the table hid market + pick off-screen).
9. **Name + logo (2026-11-30):** site is "Loki's Toboggan" (`base.html` title and header, `alerts.py` push titles: Claude
   typed the Python at the user's request, rule unchanged). Images live in `cfb/web/static/img/` (served at `/static/img/`,
   no rebuild). Header/tab icon `lokis-toboggan-icon.webp` = 128×128 crop of `lokis_toboggan_play_card.webp` (`cwebp -q 85
   -crop 470 700 520 520 -resize 128 128`). **Every static URL carries `?v=`; bump it when the file changes:** Cloudflare
   caches `/static/` for 4 h, including a 404 (the logo showed as a broken image until `?v=` was added).
   **Scores card background (2026-11-30):** `lokis-pitch-landscape.webp` (pitch only, rotated; `scripts/make-pitch-bg.sh`,
   ImageMagick) as `.scores-wrap::before`, darkened/blurred, rows rgba; tune the custom properties at the top of that CSS
   block. Inside the card light-mode `--muted` is `#454b59` (contrast 4.5:1+ over the see-through rows). **More prominent (2026-12-01, user):** filter brightness 0.8 / saturate 0.85 / blur 1.5px, rows 0.80
   (dark 0.86), hover 0.72 (dark 0.84); worst-case muted text over the picture's lightest and darkest pixels ≥ 4.7:1
   (checked with ImageMagick samples); `--pitch-under` #2f693a.
   **Login poster (2026-12-01, user's layout):** the full poster on /login, left of the form (761 px+), below it on
   phones; poster and form one size (`--auth-col`, up to 25rem; the form card stretches to the poster height). `lokis-poster-640/1080.webp` = the play card with its white margin flood-filled to transparent and trimmed
   (drop shadow follows the torn edge; 29 / 67 KB vs 208 KB), `srcset`, `?v=2026-12-01a`; loads without login (`/static/`).
10. **Cosmetics + Power 4 (2026-12-01; user typed the Python/SQL, Claude fixed it when checking and typed the
   `tier_table` removal and bets `TemplateResponse` keys at the user's request, rule unchanged):** day bars green on
   predictions (`.predictions` vars), navy on scores (`.scores-wrap --day-rgb/--day-text`). Phone cards (≤900 px):
   `table.cardify` + `data-label` (td.full / td.label span the card) on Admin jobs / latest data / accounts, every
   Results table, My bets. **Power 4 = `main.py` `P4_CONFERENCES` + `P4_INDEPENDENTS` (Notre Dame), `is_p4()`**, using
   `teams.conference` as it is now. Results (college): `MATCHUP_GAME_IDS_SQL` → boxes + By tier for P4 vs P4 / P4 vs
   non-P4 / non-P4 vs non-P4 (display only, not a test; macros `summary_cards`, `tier_table`). Predictions: P4 chip
   (`team_cell(p4=)`) and filter bar (`static/predictions-filter.js`, rows `data-p4` = 0/1/2). My bets week picker
   (`BET_WEEKS_SQL`, `?league=&season=&week=`, college and NFL weeks listed apart; cards follow the week). Scores: the
   viewer's own bets under each game (`SCORE_BETS_SQL`, `add_my_bets` in both `scores_page` and `scores_rows`).
11. **Drive stats on pages (2026-12-01; Claude keyed all of it, Python/SQL included, at the user's request, rule
   unchanged):** team page (college): "Drives" cards (possession, defense time, last-3 possession, turnover margin with
   points off them, three-and-outs, opponents' start) via `drive_summary()` + a Drives column (CTE `drv` in `TEAM_GAMES_SQL`,
   filtered by `game_id = ANY(ARRAY(...))`: a plain or LATERAL join to the view read every drive, +1.8 s). Overrides (college): collapsible "Drive form" panel, one card per game this
   week, each team season vs last 3 (`DRIVE_FORM_SQL`, own connection/try), "Possession swing" when last-3 possession
   differs from the season by 3+ min. Macros `clock_text`, `yard_text` in `_macros.html`. `043_drive_views_speed.sql`
   (applied live): same views rewritten so a `game_id` filter reaches the drives index (1–3 ms per game instead of
   0.3–0.9 s); identical rows except one junk 2016 game (tie in `drive_number`, now broken by `id`). Display only.
   **Card charts (same day, user's design):** faint SVG charts behind team-page cards (`team_charts()` /
   `chart_points()` in main.py, macros `chart_line` / `chart_bars` / `chart_record` in team.html, CSS "Team page card
   charts"): possession per game (centred on 30:00), running turnover margin (centred on 0), three-and-outs bars, and a
   W/L strip on Record (both leagues). 3+ games only; every point has a hover tooltip. Green / red (user's request)
   = chart-only `--chart-good` / `--chart-bad` (light #11683f / #ef6a3a, dark #5ee09a / #ff6b5b; colour-blind ΔE ≥ 11),
   not the site's `--toward` / `--against` (ΔE 0.9 for deuteranopes in light mode); W/L also by shape (filled / ring).
   Dots: possession 30+ min, turnover margin ahead/behind, bars: forced more three-and-outs than we had.
   The three drive cards draw their chart under the text (`.chart-below`, taller card, full strength); only the
   Record strip sits behind its card's text.
   **NFL drives (same day, Claude keyed it at the user's request, rule unchanged):** `nflverse.save_drives` writes NFL
   drives into the same `drives` table from the play-by-play the NFL update already downloads (`season_pbp`,
   `DRIVE_COLUMNS`; source_id = nflverse game id + `fixed_drive`). drive_* fields are read from the drive's first play
   that has them (blank on some kickoffs: 5% of drives lost their time before that fix); offense = the team on its
   scrimmage/punt/FG plays; 'Turnover' / 'Opp touchdown' split into INT / FUMBLE (+ TD) by the play flags, so
   `team_game_drives` needs no league branch; garbage time = win probability outside 5–95% at the drive's start. Overtime
   drives count 0 in `drive_times` for both leagues (regulation possession). 2016–26 loaded 2026-12-01 with
   `python -m cfb.nflverse --drives-only 2016-2026` (writes only drives; a full reload would also rewrite the model's
   stats from today's files): every completed NFL game has drives, time_ok 99.3–100% per season, two 2025 games equal
   ESPN's box score to the second. Daily refresh: inside `load_seasons` (NFL update). Team page and Overrides "Drive
   form" show both leagues. Possession card:
   offense and defense side by side, same size, each with last 3. Average miss card explains itself, "too few games
   to judge" under 10.
7. **Team history page (2026-11-26, Claude typed the Python/SQL at the user's request, rule unchanged):** `/team?league=&name=
   [&season=]` (`TEAM_GAMES_SQL`, `TEAM_SEASONS_SQL`, `add_team_side`, `team_summary`, `team.html`); every `team_cell`
   name links there (`team_href`). Our line = live prediction if any, else the current version's backtest replay (tagged
   "backtest"); raw model, no overrides. Close = market_now else average of `lines`; open = Bovada (college) / Monday save
   (NFL). Alabama 2021 grades match `backtest_games` (5–10, O/U 6–9).
8. **Results week picker (2026-11-28, Claude typed the Python/SQL at the user's request, rule unchanged):**
   `/results?[league=nfl&]season=&week=[&season_type=postseason]`, default All weeks. `RESULTS_WEEKS_SQL` (weeks in
   `pick_log`), `WEEK_GAME_IDS_SQL`; every Results query takes `%(game_ids)s` (NULL = all weeks; the recent-picks and
   bets lists use the 21-day window only then). Pick rules stay all-time. Weeks sum exactly to All weeks (checked). Login redirect now keeps the query string
   (`require_login` → `next_url`; `safe_next` unchanged).
12. **Team search (2026-12-02; user typed `TEAM_SEARCH_SQL` + `GET /api/teams?q=`, Claude fixed the `%(patters)s` typo):**
   header box (`base.html` `.team-search`, `static/team-search.js`): FBS + NFL names containing q (2+ chars, prefix
   matches first, 10 max); arrows / Enter / click open `/team`. Without JS the form GETs `/team` (exact name only).
   **Hamburger menu (2026-12-02, user):** ≤1024 px (phones + tablets) the header is brand | search | ☰; links + user drop
   down as a full-width list (`.site-menu`, `static/nav-menu.js`; Escape / outside tap closes). ≤560 px the search gets its
   own row. Desktop unchanged (`.site-menu` is `display: contents`, `order` restores the row). Without JS the links show.
13. **Cosmetics round 2 (2026-12-02, user approved all):** loading bar + theme switch (`static/site.js`; `<html data-theme>`,
   every dark block written twice: `@media … :root:not([data-theme="light"])` and `:root[data-theme="dark"]`; inline head
   script applies the stored choice before paint). Web manifest (`static/manifest.webmanifest`, start `/scores`) + PNG icons
   (`scripts/make-app-icons.sh`). Sticky column names: Results picks, team games, My bets (`sticky-wrap`). Trial look: page
   titles in Barlow Condensed (`static/fonts`, OFL, self-hosted) on a pitch band (`.page-head(-row)::before`, brightness 0.4 =
   white 7:1 over the pitch lines). Live dot on "Scores" reads `request.state.live` ({league: games in progress}).
   **A top-level `{% set %}` in base.html leaks into every page's blocks** (it broke Scores' own `live` flag): prefix
   base.html variables (`nav_live`).
14. **Favourite teams (2026-12-02; user typed 044, `FAVORITES_SQL`, `FavoriteIn`, `POST /api/favorites/{team_id}`):** table
   `favorite_teams` (user_id, team_id); `require_login` puts the viewer's set of (league, school) in
   `request.state.favorites`. Team page ☆ button; ★ via `team_cell(fav=)` on Scores, both Predictions pages, Results picks;
   gold left edge on Scores rows only (elsewhere that edge is the pick tier); "★ My teams" filter (`static/my-teams.js`,
   class `fav-off`, stacks with the P4 filter / sort / HTMX). 
15. **Time zone per account (2026-12-02; Claude typed the Python/SQL at the user's request, rule unchanged):** `users.time_zone`
   (045, default America/Denver); `main.py TIME_ZONES` (7 US zones, also a Jinja global) ; `session_user` returns it;
   `require_login` sets `request.state.tz_name`; `viewer_tz(request)` replaces `LOCAL_TZ` in all 9 kickoff conversions
   (`score_games(tz=)`, `add_team_side(g, tz)`); `POST /api/account/time-zone`; header picker (`base.html`, `site.js`); "times in
   …" labels via `tz_label(request)`. Admin, pick-rule text and week-picker dates stay Mountain (rules, not kickoffs; Postgres
   session TZ is America/Denver).
16. **Game page (2026-12-02; user typed `GAME_SQL`, `GAME_LINE_HISTORY_SQL`, `GAME_PICKS_SQL`, `GAME_BOOKS_SQL`, `game_page`):**
   `/game/{id}` (`game.html`, `static/game-chart.js`): scoreboard (live / final, venue, TV), "Our numbers" = last `pick_log` row
   of the live version (v5 / nfl-v3), line history chart (market median per save before kickoff = step line, our number per
   save = dots; t = epoch ms and `::float8` so rows go to `tojson`), every book in the last save before kickoff, the
   viewer's bets. Linked from Scores (time / score), Predictions ("Details"), Results picks and team pages (date).
   **Game-page additions built 2026-12-07** (user typed `GAME_WEATHER_SQL`, `GAME_NFL_QBS_SQL`, `g.away_id/home_id` in
   `GAME_SQL` and the `game_page` part; Claude fixed it when checking and keyed the template): "Before the game" cards
   (football: newest forecast + earlier ones folded, ⚠ at the predictions-page cut, outdoor only; NFL: model's starting
   QB with his injury status + each team's injury report via `NFL_INJURIES_SQL`) and "Drive form" (`DRIVE_FORM_SQL` for
   one game = form before kickoff; `form_table` / `trend_text` moved to `_macros.html`, shared with Overrides).
17. **Home dashboard (2026-12-02; user typed the five `DASH_*_SQL` queries and `home()`):** `/` (was a redirect to /scores;
   the manifest's start_url too) = `home.html`: live games (both leagues), each starred team's next game or last 24 h, Play +
   Caution picks for the next 8 days (latest `pick_log` row per game, tier filter outside the DISTINCT ON), last 7 days'
   Play + Caution spread record per league Early / Late with units (best price anywhere), the viewer's ungraded bets.
   ~80 ms warm.
18. **Names and email (2026-12-02; user typed 046, auth.py, `ProfileIn`, `clean_email`, `POST /api/account/profile`; Claude
   fixed a stray colon, dict lines pasted into the SQL, and applied 046):** `users.first_name`, `last_name`, `email`
   (NULL = not given; unique index on `lower(email)`; email stored lower-case, rough format check, no library). Header and
   home hero show `first_name or username`; account page "Your details" form (hidden while a temporary password is forced).
   Email is private (own account page; admins via SQL); nothing sends email. Another user's details: one-off SQL `UPDATE`.
19. **Signup by invite (2026-12-02; user typed 047, `cfb/signups.py` and the main.py part; Claude fixed typos when checking and
   `must_change_password = false` on approval):** /admin "Invite links" makes a single-use link (`/signup?invite=…`, 7 days,
   only the sha256 stored); `/signup` (no login, Origin check still applies; failures rate-limited as username "(signup)"
   in `login_attempts`) asks first / last name, email, username, password (all required) → `signup_requests` (password
   hashed at once) + ntfy push; "Signups to approve" on /admin: approve creates the `users` row, reject keeps the request.
   The app container needs NTFY_URL (in `.env`; `docker compose up -d app` after it changes). Login page: poster + form
   centred top to bottom (`body.login-page`).
20. **Admin badge (2026-12-02; Claude keyed it, Python included, at the user's request, rule unchanged):** red count on the
   Admin link + "Needs a look" panel at the top of /admin. `main.py admin_todo(conn)` (`ADMIN_TODO_SQL`, admins only, in
   `require_login` → `request.state.admin_todo`): pending signups, coach changes, coordinator changes, jobs whose latest
   finished run in 24 h failed or hung `alerts.HUNG_HOURS`+ (recovered failures don't count, like the digest), and
   `backup_problem()` (alerts' newest-dump age/size rules; ./backups mounted read-only into the app too). ~1 ms.

21. **Bowls & Playoff page + green header (2026-12-02; Claude keyed the Python/SQL at the user's request, rule unchanged):**
   `/bowls[?season=]` (`bowls.html`): CFP bracket (rounds from `cfp_round(notes)`, `CFP_ROUNDS`; dashed TBD slots, 4/4/2/1
   from 2024, 2/1 before) + bowl card grid. Rows = `PREDICTIONS_SQL` (now also `game_notes`, `is_cfp`) for week 1
   postseason (CFBD files every postseason game as week 1), live predictions only, so past seasons are empty.
   `add_college_picks()` is shared with `predictions_page` (one place for "the pick shown is the pick recorded").
   Linked from Our Lines (college). **Header (kept, user 2026-12-02):** `#1d3a27` (dark `#132a1b`); dark mode tinted green, taken darker
   toward black-green the same day (block near the end of style.css). **Scores card:** the pitch picture behind the rows is gone (user); it stays on the page-title band.
   **Line-move watch (same day, Claude keyed it at the user's request):** `LINE_MOVES_SQL` / `line_moves(conn)`: unstarted
   games first flagged Play/Caution in `pick_log` (live versions) whose `market_now` median moved 1+ pt since that first
   flag; `toward` > 0 = toward our side then. `move_chip` macro: home "Plays" column "Line since flagged", and in
   `pick_cell(move=)` on both Our Lines pages (unstarted only). Display only. Home and Bowls use `body.wide`.
   **CFP marker + bye seeds (2026-12-07; user typed the main.py part, Claude fixed it when checking):** `cfp_chip`
   macro ("CFP", header green) in the kickoff cell on Our Lines (college) and Scores (`SCORES_SQL` has `g.is_cfp`);
   /bowls quarterfinal slots show the bye seed + "Winner of A / B" from `CFP_BYES` / `cfp_bye_slots()` until the real
   game loads. Bowl cards: only the team name shortens in Our line / Market, never the number (full name on hover).
   Same day: the chip names the round (CFP R1 / QF / SF / Final, from `game_notes`), and college Scores rows show the
   bowl / title-game name + venue under the kickoff (`game_place` macro; `SCORES_SQL` has `game_notes` and `venues`
   via LEFT JOIN, user typed). `bowl_name` moved to `_macros.html`. Phones: that cell gets its own card row.
   **Layout check 2026-12-02:** Playwright image (`mcr.microsoft.com/playwright/python:v1.49.0-noble`, user pulled it)
   screenshots 16 pages at 390 (light + dark) / 820 / 1440 px with a temporary admin session (ended afterwards): no
   sideways overflow anywhere.
   **`scripts/check-layout.sh [phone|tablet|desktop]`** (+ `scripts/check_layout.py`, Claude typed it at the user's
   request) reruns that check after any CSS/template change: temporary session for the first active admin (token in a
   700 temp dir, session ended by a trap), screenshots in git-ignored `layout-shots/`, exit 1 on any overflow or redirect.
   **Results fold-up sections:** `<details class="fold" open data-phone=…>`; at ≤900 px only the summary boxes and
   "By tier" start open (Picks too when one week is chosen). Phone page 54,800 → 2,500 px. Desktop unchanged.
   **Playoff placeholders (2026-12-19; Claude typed the main.py part at the user's request, rule unchanged):** `CFP_SLOTS` /
   `cfp_slots()` replaced `CFP_BYES` / `cfp_bye_slots()`: quarterfinals, semifinals and final with dates, each side a team
   or "Iowa / Tennessee winner", winners filled in from `games` once final. /bowls draws them in bracket order; Scores and
   Our Lines (college bowls) list the ones not loaded yet in a last `<tbody class="cfp-open">` (`cfp_open()`, macro
   `cfp_open_rows`; the sort, filters and HTMX use only the first tbody).

22. **Parlays + predictions readability (2026-12-02; user typed 048 and the main.py parts, Claude fixed them when
   checking):** `048_parlays.sql`: `parlays` (ticket: price as placed, book, stake, note, `removed_at`) + `parlay_legs` (game,
   bet_type, side, line = home number like `bets`, own price; UNIQUE (parlay, game, bet_type)); functions `decimal_odds`,
   `grade_bet` (bet_results' rules); views `parlay_leg_results`, `parlay_results` (any lost leg = loss at once; pushed legs
   drop out and pay at the winning legs' prices multiplied; all pushed = push; `same_game` = SGP, `profit_estimated` when
   an SGP has a push; `leagues` array). Straight bets and every pick record are untouched; parlays have their own record.
   `POST /api/parlays` (2–12 legs, `check_bet()` shared), `POST /api/parlays/{id}/remove` (before the first leg kicks
   off). UI: bet form "Add to parlay" → `static/parlay-slip.js` (slip in localStorage, spans college + NFL pages; price
   computed from the legs unless typed; SGP must type the book's price). Shown on My bets (`PARLAYS_SQL`,
   `PARLAY_LEGS_SQL`, `attach_parlay_legs()`; week picker includes parlay weeks), Scores + game page
   (`SCORE_PARLAY_LEGS_SQL` in `add_my_bets`, "Parlay leg 2 of 3"), Results "Bets placed" (`RESULTS_PARLAY_BETTORS_SQL`,
   `RESULTS_PARLAYS_SQL`; a parlay shows on every league tab with a leg, tagged "mixed").
   **My bets → parlay (2026-12-16; user typed `r.game_id` in `BETS_SQL`, Claude keyed the rest):** "+ Parlay" on each
   pending, unstarted straight bet copies it onto the slip as a leg (the straight bet stays: copy, not convert, user's
   choice). `parlay_slip()` is its own macro (`bet_dialog` still includes it); /bets gives the slip a `bet-books` datalist of
   the user's own books and reloads on the slip's `parlay:saved` event. Results bets and parlays sit
   under Pending (amber) / Final (green) bars. Predictions Pick column trimmed to 3 lines (explanations in tooltips, the
   legend folded under "How to read this page"); dark mode darker black-green (header unchanged).

23. **NBA live scores (2026-12-02; Claude typed 049, the espn.py / worker / schedule / main.py parts at the user's request,
   rule unchanged):** third league `'nba'` (049 widens `games_league_check` / `teams_league_check`). ESPN is the schedule
   source (`SCHEDULE_FROM_ESPN`); its NBA scoreboard has no week number and one day per request (date ranges → 400), so
   `espn.schedule_week` counts **Mon–Sun weeks in Mountain time from `NBA_WEEK1_MONDAY[season]`** (2027: Oct 19, 2026;
   season = ending year, shown "2026–27"); preseason / play-in / playoffs return None = not stored yet. Job
   `nba_schedule` (daily 04:15) = `espn.sync_upcoming("nba")`, the next 7 days. `sync_schedule` skips placeholder teams
   (ESPN ids −1/−2, e.g. NBA Cup knockout "TBD at TBD"; they hit `teams (league, school)` unique). Web: `SCORE_LEAGUES` /
   `pick_score_league` (NBA on Scores only; `LEAGUES` stays cfb/nfl for every other page), "this week" = 24 h for college,
   12 h for NFL and NBA; `league_tabs(nba=true)` on Scores; `team_name` nicknames for NBA ("Trail Blazers" kept whole);
   NBA team page since 2026-12-03 (item 24); game page / home live cards league-aware.
   **Step 2 (same day): timeouts + bonus.** `espn.add_live_details` (leagues in `SUMMARIES`) fetches ESPN's per-game
   `summary` for each live game (1 request per live game per poll, own try): `timeoutsRemaining` → timeouts (shown as
   numbers, up to 7); `fouls.bonusState` ≠ NONE marks the team IN the bonus → its `shortDisplayName` stored in
   `live_scores.down_distance` (the football down-and-distance slot; no migration), shown under a "Bonus" column.
   **ESPN never sets `possession` for the NBA** (false for both teams in every live game checked), so NBA rows show no ball.
   **Step 3 (same day, Claude keyed it at the user's request, rule unchanged): ESPN line log + records ahead.**
   `051_espn_lines.sql` (applied; 050 left for avatars): one row per change of ESPN's line (book = `provider`,
   DraftKings) with `seen_at` = first poll that showed it: home spread + both prices, total + over/under prices, both
   moneylines, and the book's opener as ESPN shows it (no time). `espn.line_fields` (from `parse_event`'s odds block;
   `spread` is already the home number), `save_espn_lines` (pre-game only; compares the 8 current columns with the last
   row per game + book) runs in every poll for **all three leagues** (own try) and in `sync_upcoming`, which now also
   saves the days-ahead games' `live_scores` (records, ESPN line on Scores). Purpose: a free timed NBA line history
   (research §5 step 2) and a check on the Odds API snapshots; evaluation / display only, never a model input.
   **NBA game page (same day):** `GAME_ESPN_LINES_SQL` (NBA only, in `game_page`) → "The line" cards (spread / total /
   moneyline now with prices and the book's opener, changes seen) + the shared line chart (`data-start-label`,
   `data-market-label` in game-chart.js). **Two chart bugs found doing it (all leagues):** `data-home` held
   `team_name()` HTML (NFL/NBA city span) and broke the tag → now the plain `g.home`; the page-wide
   `.market { display: none }` (predictions "Hide market") also hid the chart's `path.market` → `display: inline`.
   **Don't put macro output (HTML) in attributes; don't reuse `.market` as a class.**
   **Not yet:** playoffs, the NBA Cup final. Next steps:
   `docs/basketball-research-2026-11-28.md` §5 (log ESPN lines with first-seen time, then models).
24. **NBA history (2026-12-02; Claude keyed `cfb/nba_history.py` at the user's request, rule unchanged):**
   - `games 2008-2026`: sportsdataverse `espn_nba_schedules` parquet (1 download per season; ESPN ids). Only finished
     regular-season (`season_type` 2, type `STD`) games between the 30 teams already in `teams` (history never adds
     teams or renames them: today's names throughout). Skipped: All-Star / Rising Stars / World vs USA (filed as STD),
     postponed games' old ids (unfinished; 58 removed, 32 of them 2020-21). Weeks from each season's own opening
     Monday (same rule as `espn.schedule_week`). Loaded: **22,808 games, 19 seasons**, final counts match the real
     totals (1,230; 990 in 2011-12; 1,229 in 2012-13; 1,059 in 2019-20; 1,080 in 2020-21). Playoffs / play-in not loaded.
   - `kaggle < reference/nba_2008-2026.csv` (user's download of Kaggle "NBA Betting Data | October 2007 to June 2026";
     page licence CC0, sources listed: Sportsbook Reviews Online, ESPN, Sportsbook Review (user, 2026-12-02); the
     uploader's CC0 can't clear SBRO's own no-reuse terms, so personal use only, don't republish the lines; git-ignored): `lines` provider `kaggle`, home-signed from
     `whos_favored`; matched 22,808 / 22,808 (home, away, Eastern date ±1). Sanity: mean result vs line within ±0.5
     every season, spread MAE 8.7-10.8, total MAE 13.2-14.9. **Kaggle = closing lines:** vs DraftKings 2025-26 (n 978)
     it is 0.46 pts from DK's close but 1.68 from DK's open (totals 0.67 vs 2.84); 2018-23 it sits 0.11-0.24 from
     ESPN consensus (same number 62-79%). No openers anywhere before 2025-26 → accuracy-at-the-close only.
   - `lines 2017-2023 2026`: ESPN summary `pickcenter` per game (0.4 s pause; resumable: skips games with an espn-*
     line) → `espn-consensus`, `espn-teamrankings`, `espn-numberfire` (lines + moneylines only; its "spread odds"
     are probabilities), `espn-draftkings` (2025-26, with open). 2023-24 / 2024-25 have none (`NO_ESPN_LINES`).
     **Loaded 2026-12-02:** every game 2016-17 to 2022-23 (8,289; consensus 2019 only 835, no consensus totals 2017,
     numberfire to 2021); 2025-26: 979 of 1,230, **nothing before 2025-11-24** (ESPN keeps no pickcenter earlier).
     **2017 `espn-consensus` is bad:** 7.5% of spreads have the wrong sign vs TeamRankings (2018: 0.7%): don't use it.
     Run as a one-off container: `docker compose run --rm -T --no-deps worker python -u -m cfb.nba_history lines …`.
   - All lines are evaluation only (never model inputs), untimed: accuracy-at-the-close checks, not edge tests.
   - **nba-v1 step 1 (2026-12-03, Claude keyed it at the user's request, rule unchanged):** `052_nba_team_games.sql`
     (NBA.com team box + poss / pace / ratings, all 22,808 games; 2025-26 regular season has no advanced stats → NULL;
     the model uses box-score possessions FGA − OREB + TOV + 0.44·FTA everywhere) and `053_nba_moneylines.sql`
     (TeamRankings moneyline open / close / timed moves, 467k rows; use `seen_at < start_time`; opens of 2011, 2012, 2014
     broken). Load: `python3 scripts/zip-member.py reference/nba_kaggle_csv.zip team_boxscores.csv | docker compose run
     --rm -T --no-deps worker python -u -m cfb.nba_history boxscores` (then `game_odds.csv` → `moneylines`). ML → spread =
     −0.03148 × total × logit(no-vig p); needs a leak-free total at open time. Details: basketball research note.
   - **nba-v1 step 2 (2026-12-03, Claude keyed it at the user's request):** `cfb/nba_ratings.py`: ridge off/def ratings
     before each game day (US Eastern), recency in days, last season faded over the first `prior_days`; metrics ortg,
     pace (per 48, OT scaled), eFG, TOV%, ORB%, FT rate, 3PA rate; bubble games (2020-07-30+) home = 0. `SETTINGS` are
     provisional: chosen in step 4 on 2010-15 only. `python -m cfb.nba_ratings check 2010-2015` (one step ahead vs
     season-to-date averages; ratings better on every metric, every season; ~6 s/season). 2016+ not looked at.
   - **nba-v1 step 3 (2026-12-03, Claude keyed it at the user's request):** `cfb/nba_model.py`: two rows per game, full
     matchup ratings + `exp_points` (expected pace × ortg) + home / back-to-back / 3+ rest days for both teams;
     LinearRegression trained on earlier seasons, no-crowd games (bubble, 2020-21) predicted but not trained on.
     `python -m cfb.nba_model check 2010-2015` (~30 s): spread miss 0.1-0.4 behind the Kaggle close, totals 0.2-1.0
     behind, calibration 0.97-1.04. Provisional settings; nothing saved to `predictions` yet (step 4).
   - **nba-v1 step 4 (registered model-tests.md §13, run 2026-12-03):** settings frozen from a 72-setting grid on 2010-15
     (half-life 45 d, prior 40 d, last weight 0.25, alpha 10; two on grid edges). 2016-26 run once, saved as `nba-v1`
     backtest rows: spread 0.24-0.56 behind the Kaggle close every season, calibration 1.12-1.14 in 2024-26 (too flat).
     **S-CLOSE FAIL, T-CLOSE FAIL, S-MOVE PASS by the rule (+0.149, 13 SE, 10 of 10) but the registration wrongly said open
     noise biases it toward 0: the shared noisy open inflates it, so nothing is concluded until a registered follow-up
     (market-implied benchmark, like NFL T-OPEN-B).** Injury gap (hindsight): only slightly larger with a 25+ min player
     out. No real bets; live NBA = paper only.
   - **S-MOVE-B (§13.5-13.6, 2026-12-03): SUPPORTED.** NBA B1 (`cfb/nba_benchmark.py`, ridge on earlier Kaggle closes).
     The registered two-gap regression was found (synthetic check, before the real run) to pass on noise alone; the user
     approved an IV amendment (instrument ours − B1). k = +0.288 ± 0.018 (16 SE), 10 of 10 seasons (weak 2016-18). B1's own
     move slope +0.045. Reported only: our gap vs result at the open +0.244 ± 0.052 (same OLS weakness, converted ML open:
     needs its own registration). Next: step 5 paper tracking at a timed day-before line (`espn_lines`); 2027-28 live
     test registered before Oct 2027. **Lesson: check every new test design on simulated noise-only data before
     registering it** (T-OPEN-B used the same flawed regression; its reading probably holds, not proven).
   - **nba-v1 step 5, live paper (2026-12-03, Claude keyed it at the user's request):** `espn.nba_team_box` + `cfb/nba_live.py`
     (`boxscores`: ESPN team box for finished games, checked = NBA.com; `predict`: next 3 days, `predictions` nba-v1
     is_backtest false + `paper_predictions` per run_date). 054 (`nba_team_games.source`, NBA.com id optional), 055 view
     `nba_paper_bet_time` (bet time 06:00 MT game day, user's choice). Job `nba_daily` 04:40 MT (`worker.nba_daily_job`).
     2026-27 loaded: 322 games (Oct 20 - Dec 2). Watch: first live totals ran ~3 pts above ESPN's (7 games).
   - **nba-v2 step 1, players (2026-12-03, Claude keyed it at the user's request):** 056 `nba_players` / `nba_player_games`
     (played only). `nba_history players` (NBA.com 2008-26, 478,726 rows) and ESPN live via `espn.nba_box` +
     `nba_live.save_players` (name-key link to NBA.com ids; new players listed by `report_links`). Who sat is never taken
     from box scores for a prediction (hindsight): nba-v2 uses timed injury reports.
   - **nba-v2 PARKED (user, 2026-12-03)** after step 2 (model-tests §14.3): only shrunk on-off (K 8,000) is calibrated, and
     even with hindsight absences it cuts the miss on fresh-absence games 9.259 → 9.247; box values overstate ~4×. Steps 3-4
     (timed injury reports, judged backtest) not built. If revisited: RAPM from play-by-play lineups (option D).
   - **NBA predictions page (2026-12-03, Claude keyed it at the user's request, rule unchanged):** `/predictions?league=nba
     [&day=YYYY-MM-DD]` (`nba_predictions.html`, `NBA_PREDICTIONS_SQL`, `NBA_PREDICTION_DAYS_SQL`, `NBA_CURRENT_DAY_SQL`,
     `nba_predictions_page`, `nba_lean`): one Mountain game day (default = first game tipping off in the last 12 h or
     later); our line / total ± backtest miss, rest (B2B), ESPN line at the 06:00 MT bet time → now (same rule as view
     055), lean vs the 6 AM line graded only when the paper number predates the bet time ("recorded"). Paper only: no
     tiers, no bet button. NBA tab on all three predictions pages; `check_layout.py` has `pred-nba`.
   - **NBA Results tab (2026-12-03; user typed 057, `NBA_RESULTS_SUMMARY_SQL`, `NBA_RESULTS_WEEKS_SQL`,
     `NBA_RECENT_PICKS_SQL`, `nba_results_page`; Claude fixed typos when checking and keyed `nba_results.html`):**
     `/results?league=nba[&season=&week=]`. View `nba_pick_results` (057, on 055; only games with a paper number via
     `ANY(ARRAY(...))`, ~5 ms): two rows per game, 'first' = 6 AM line, 'last' = close, same 6 AM number of ours; lean
     side / gap, graded with `grade_bet()`, units at ESPN's price (−110 if none). Rows all / gap3 / under3 / total
     (display, not tiers). Football's Results tabs show the NBA tab (`league_tabs(nba=true)`).
   - **NBA team page (2026-12-03; Claude typed the main.py part at the user's request, rule unchanged):** `/team?league=nba
     &name=…[&season=]` reuses `TEAM_GAMES_SQL` (NBA close = Kaggle only, not the ESPN mirrors in `lines`; open =
     `espn-draftkings`; 2026-27 = `espn_lines` last line before tip + opener via lateral `el`; college / NFL rows identical,
     4 team-seasons checked); `team_page` league from `SCORE_LEAGUES`, version per league; NBA in `TEAM_SEARCH_SQL`. NBA
     names link everywhere (`team_cell`, game page); seasons shown "2025–26" (`season_text` in team.html). Nuggets 2015-16
     33–49 = real record. `check_layout.py` has `team-nba`.
   - **NBA game page "Our numbers" (2026-12-03; Claude typed the main.py part at the user's request, rule unchanged):**
     `GAME_NBA_OURS_SQL` (same columns as `GAME_PICKS_SQL`): one row per nba-v1 `paper_predictions` run vs ESPN's line at
     that time; games before paper tracking get the backtest replay vs the Kaggle close (`recorded_at` NULL,
     `is_backtest`). Cards show a "Paper" / "Backtest" chip, our numbers are dots on the ESPN line chart; `game_page`
     version per league. **Fixed same day:** ESPN names the book "DraftKings" or "Draft Kings" (26 games had both), so
     `save_espn_lines`' per-book comparison logged a repeat row when the spelling flipped: `espn.PROVIDER_NAMES` maps
     spellings to one name; the 39 old-spelling rows were renamed and the 34 repeat rows deleted (user, 2026-12-03).
   - **NBA Backtest tab (2026-12-03; user typed `NBA_BACKTEST_SQL`, `nba_backtest_summary` and the `backtest_page` branch,
     Claude fixed typos when checking and keyed backtest.html):** `/backtest?league=nba`. Own query (not `backtest_games`,
     which averages every line incl. the bad 2017 ESPN consensus): Kaggle close only, same columns as `BACKTEST_SQL`;
     no-crowd games out of the summary / week bands, in the season table (marked); week bands 0, 1–2, 3–5, 6–11, 12–19, 20+.
     12,038 judged games = the registered backtest. Open / line-moved columns college only (`has_open` in backtest.html).

25. **Avatars (2026-12-03; user typed 050, `session_user`, `AVATARS` / `AvatarIn` / `POST /api/account/avatar`; Claude
   fixed two keys that didn't match the file names and a `$(user_id)s` placeholder, and typed the step-4 `u.avatar`
   additions at the user's request, rule unchanged):** `users.avatar` = a key of `main.py AVATARS` (13 Norse gods,
   `static/img/avatars/<key>.svg`, drawn in `design/avatar-drafts/round-4/`; NULL = initials in one of six coloured
   circles). Picker on /account (labelled grid, current one named; "Use my initials instead"); macro `avatar(key, label,
   size)` in `_macros.html`; shown in the header, home greeting, My bets (title + sharing links) and Results "Bets
   placed". Only the 13 keys are accepted (the key becomes an image path). Bump the SVGs' `?v=` when they change.
   **Found the same day:** college Results took 8.2 s (3.0 s after 034): `pick_results` cost growing again, not avatars.
   **Fixed by `058_results_speed.sql` (user typed the header + indexes, Claude added the view edits and applied it at the
   user's request, rule unchanged):** indexes `games (home_id|away_id, season, start_time)` for the previous-kickoff
   lookup (pick_results 0.35 → 0.025 s, rows identical); `pick_results_bettable` best_spread / best_total read the side
   from `lines` instead of re-joining the picks (planner guessed 1 row → every pick × every line), tie between books
   with equal number and price → first book alphabetically (`l.book`; was arbitrary: 117 + 43 book labels changed, no
   number / grade / unit). College Results 8.2 → 0.7 s, NFL 2.8 → 0.23 s.

26. **NCAAB live scores, phase 1 (2026-12-04; Claude keyed the Python/SQL at the user's request, rule unchanged):** fourth
   league `'cbb'` (men's Division I; `059_cbb_league.sql` widens the league checks). ESPN is the schedule source
   (`SCHEDULE_FROM_ESPN`, scoreboard `groups=50`, ~120 games on a Saturday, 1.5 MB per poll); `teams.school` = ESPN
   `location` ("St. John's"; 365 D-I names unique), `conference` from `espn.CBB_CONFERENCES` (ESPN conferenceId → short
   name, 32 conferences), `classification` 'd1' (lower-division opponents NULL); `espn.save_team` falls back to ESPN's
   full name if a school name is taken (own savepoint). Weeks Mon–Sun from `espn.CBB_WEEK1_MONDAY[season]` (2027: Nov 2,
   2026; Sun Nov 1 openers = week 0); season = ending year ("2026–27"); exhibitions not stored, NCAA / NIT = postseason.
   `espn.sync_days(league, first, last)` loads any day range (2026-11-01 → 12-11 loaded: 2,164 games, 23 s); job
   `cbb_schedule` 04:20 = next 7 days. No per-game summaries (too many live games). Web: `/scores?league=cbb[&day=]`
   (`cbb_scores_page`, `CBB_SCORES_SQL`, `CBB_TODAY_SQL` = first game day from 6 h ago, `CBB_DAY_NAV_SQL`,
   `cbb_scores.html`, `static/cbb-filter.js` Top 25 / conference, stacks with My teams), NCAAB tab on Scores
   (`league_tabs(cbb=true)`), rows without Ball / Timeouts; home "Live now" shows cbb only for ranked or starred teams;
   `MODEL_VERSIONS.get()` on game / team pages (cbb-v1 added 2026-12-04, item 27); header Scores link opens the first league with a live game.
   Conference id 13 = MAAC (ESPN calls it "Metro"; fixed same day). Live games carry `home_/away_classification` 'd1'.
   **Phase 2 step 1, history (same day, Claude keyed it at the user's request, rule unchanged):** `060_cbb_team_games.sql`
   (team box per team-game: shooting, rebounds, turnovers, fouls, minutes = 40 + 5 per OT; source sportsdataverse / espn)
   and `cfb/cbb_history.py load 2008-2026` (sportsdataverse schedule + team box files, 0 CFBD calls; ~13 s/season):
   **111,175 games, 221,712 box rows** (99%+ of games), regular season incl. conference tournaments + postseason,
   `games.notes` = ESPN event name, per-game 'd1' classification from that season's conference (lower-division
   opponents 5–9% of games), new teams added under ESPN location, never renamed (1,371 cbb teams). Skipped: 2 empty boxes.
   ~0.06% of rows have points ≠ 2·FGM + 3PM + FTM (kept: points match the final). Checks: ~67 poss/40 min (69.5 from
   2015-16, 30-second shot clock), 101 → 108 pts/100 poss by 2026, OT 5–6%. **2020 has no postseason; 2021 (Nov 25 start,
   ~4,300 games, few crowds, smaller home edge) = flag it in the backtest like football's 2020.**
   **Step 2, ratings (same day, Claude keyed it at the user's request):** `cfb/cbb_ratings.py` = nba_ratings' method
   (ridge off/def per metric before each Eastern game day, recency in days, last season faded) with a sparse design
   matrix (~360 teams), lower-division sides pooled into one pseudo-team `NON_D1` (-1) per fit, possessions with 0.475·FTA,
   pace per 40 min, neutral sites home = 0. `SETTINGS` PROVISIONAL (half-life 60 d, prior 40 d, last weight 0.25,
   alpha 5): chosen in step 4 on early seasons only. `python -m cfb.cbb_ratings check 2010-2015` (~20 s/season): ratings
   beat season-to-date averages on all 7 metrics, every season; home ortg edge +3.3 to +3.5. **2016+ not looked at.**
   **Step 3, points model (same day, Claude keyed it at the user's request):** `cfb/cbb_model.py` (version name
   `cbb-v1`, nothing saved yet) = nba_model's shape: two rows per game, full matchup ratings + `exp_pace` / `exp_points`
   + home / b2b / rested (5+ days, `REST_CAP`) for both teams; rows built a whole game day at a time (`day_rows`, shared
   with live later); LinearRegression trained on earlier seasons, D-I vs D-I with crowds only (NON_D1 games and 2021
   predicted, not trained on). `python -m cfb.cbb_model check 2010-2015` (~95 s, no lines): spread miss 8.61–8.76 per
   season (8.652 pooled, n 32,609), raw ratings-only 8.66–8.79; calibration 0.96–1.01; total miss 13.2–13.8 with a
   season bias of −1.2 to +1.8 (scoring trend); first 3 weeks 9.0–9.7 vs later 8.4–8.6. Provisional settings.
   **Phase 4 lines, CBBD part (same day, Claude keyed it at the user's request; user approved the calls):** `cfbd.get(...,
   source='cbbd')` = CollegeBasketballData (same key, **same monthly quota**, raw stored as source 'cbbd'). **18 calls**
   (12 approved, then 6 more: every Jan–Apr call hit CBBD's 3,000-game cap at late Feb / early Mar; lesson: test the
   biggest range first) = 2020-21 to 2025-26, three date ranges per season. `cfb/cbb_lines.py cbbd` (0 calls, ~40 s)
   → `lines` provider `cbbd-<book>`: matched by start time ±30 h + final score, names break ties, 5 home/away flips;
   31,737 of 32,760 games; skipped 1,007 cancelled 0–0 (COVID), 16 other. Books: consensus / teamrankings (2021–23),
   numberfire (2021), espn-bet (2023–26), bovada / draftkings (2026, with openers; espn-bet 2025 has a third). Market
   spread MAE 8.7–9.2, total 12.7–13.6, result − line within ±0.5. **`cbbd-consensus` has the wrong sign on
   1.3–2.3% of games** (2021–22; SBRO and TeamRankings agree with each other, misses 8.7 vs 16.5): don't use it.
   **SBRO (same day):** user's CSVs 2007-08 to 2021-22 in `reference/ncaam/` (git-ignored; SBRO terms: personal use,
   never republish). `for f in reference/ncaam/*.csv; do docker compose exec -T worker python -m cfb.cbb_lines sbro <
   "$f"; done` → provider `sbro` (close in spread / over_under, untimed open in *_open, moneylines): date ±1 + score, and
   both SBRO names must agree with the team each maps to (`sbro_team_map`, learned from the file's unambiguous games;
   date + score alone matched wrong games). **62,202 games** (3,391–5,585 / season, 99%+ of pairs); totals missing for
   25–29% of 2013 / 2015 games (file NL). Close: result − line within ±0.5, spread MAE 8.2–9.1 (open 0.05–0.14 worse),
   total 13.0–13.7; vs CBBD TeamRankings 0.28–0.32 apart. File flaws handled: title line (2021-22), date typos, blank V/H,
   nbsp, total '1414'. **Step 4 (registered model-tests §15, run 2026-12-04):** settings frozen
   from a 72-setting grid on 2010-15 (`cbb_model choose`, 6 processes with **one BLAS thread each**: 6 × 8 threads stalled
   the machine): half-life 90 d, prior 70 d, last weight 0.25, alpha 2 (spread miss 8.548; **grid edge on all four**,
   not widened). Part B (`cbb_model backtest`, saved as `cbb-v1` backtest rows, 64,870 games): **T-CLOSE PASS** (+0.168 ±
   0.022, 10 of 10 seasons, but +0.02 in 2025 and 2026); **S-CLOSE PASS by rule but held**: 268 games on 2020-02-22 / -29
   had flipped SBRO favourites (the file writes those days' spreads with a minus sign; loader fixed, 2019-20 reloaded)
   plus scattered CBBD errors. **S-CLOSE-B (§15.5-15.6, corrected lines, 88 games out by a 6-pt book-disagreement rule,
   bar 2.24): PASS +0.088 ± 0.020, 9 of 10**, but ATS 3+ at the close 51.9% (below break-even): small information, not bettable at the close. Spread miss 9.02 vs close 8.78; behind
   the close early (+0.61 first 20 days), level from day 90. No real bets; phase 3 (live pages) = paper only.
   **Phase 3, live paper (same day, Claude keyed it at the user's request, rule unchanged):** `cfb/cbb_live.py`
   (`boxscores` = `cbb_history.load_season(current)` from sportsdataverse, refreshed ~04:30 MT; `predict` = next 3 days,
   points model trained on seasons before the current one, cached per worker process (~5 min on the first run), then
   `predictions` cbb-v1 is_backtest false + `paper_predictions` per run_date). Job `cbb_daily` 04:50 MT
   (`worker.cbb_daily_job`). 2026-27 re-synced from ESPN the same day (`sync_days` Nov 1–Dec 11): the games loaded
   before classification existed had none (now 1,736 of 2,164 D-I vs D-I). Page `/predictions?league=cbb[&day=]`
   (`cbb_predictions.html`; `NBA_PREDICTIONS_SQL` / `_DAYS_` / `_CURRENT_DAY_SQL` now take `%(league)s`, NBA unchanged),
   Top 25 / conference / My teams filters, NCAAB tab on all four predictions pages, `check_layout.py` `pred-cbb`. Lean
   graded at the NBA's rule (ESPN line at 06:00 MT game day, else the first after it): **kept by the user 2026-12-04,
   watch how often the line is posted late**. **Checked 2026-12-12:** 265 of 270 lined games "late", first seen
   09:04–09:17 MT: ESPN's default (undated) basketball scoreboard shows yesterday until ~09:12 MT, so we never looked
   between the 04:20 schedule job and then. Fixed the same day (Claude typed it at the user's request, rule unchanged):
   `espn.save_todays_lines` (in `poll`, NBA + cbb) reads `day=today` while the default scoreboard has no game today.
   Dec 4–12 NCAAB games (and NBA Dec 12) stay graded at ~09:15 lines (say so in the §16 write-up); views / models
   untouched. **Rechecked 2026-12-17:** 0 late lines since Dec 13 (NCAAB 132 lined games, NBA 35). NBA grading
   re-derived by hand the same day: all 71 graded games correct.
   `coach_watch.run` now retries failed teams once after `RETRY_WAIT` 90 s (28 teams lost to ESPN 503s on Dec 12). **Results tab (same day):** `061_cbb_paper_results.sql` (views
   `cbb_paper_bet_time`, `cbb_pick_results` = 055 / 057 for cbb-v1, all season types; applied), `/results?league=cbb`
   reuses `nba_results.html` and the NBA Results queries (`basketball_sql()` swaps the view name); NCAAB tab on Results;
   `check_layout.py` `results-cbb`. Postseason weeks not in the week picker yet (March).
   **§16 registered 2026-12-04 (approved before any lean was graded): rest-of-2026-27 basketball paper test.** nba-v1 and
   cbb-v1 FROZEN until the judging run (~2027-04-20, one look): every game after the commit, graded at the 6 AM line
   (`taken = 'first'`). 5 tests at 2.33 SE: C-S6 / C-T6 (NCAAB slopes vs the bet line), C-ATS3 (NCAAB 3+ gaps > 52.4%),
   N-S6 / N-T6 (NBA). No real bets this season; a pass = eligible for small 2027-28 stakes under a separate plan.
   **Don't change either model, its settings or the views 055 / 057 / 061 before then.**

27. **College polish + basketball schedules (2026-12-04; user typed the search / sibling / conference SQL and Python, Claude
   fixed them when checking; Claude keyed the rest at the user's request, rule unchanged):**
   - **Labels:** the college football tab is "CFB" everywhere (league tabs, game page, search tag, Admin versions card).
   - **Team search:** `TEAM_SEARCH_SQL` adds Division I basketball (`league = 'cbb' AND classification = 'd1'`; the
     ~1,000 lower-division opponents are left out), sorted name then league so a school's CFB and NCAAB rows sit together.
   - **College team pages:** `SIBLING_TEAM_SQL` finds the same school in the other college league **by ESPN id** (ESPN uses
     one id per school in every sport; all 138 FBS schools have a D-I basketball team, same name) → CFB | NCAAB switch;
     Football / Basketball chip (`.sport-chip`), "College football" / "Men's college basketball" subtitle, sport in the tab title.
   - **NCAAB numbers on team + game pages:** `MODEL_VERSIONS` has cbb-v1. Team page close for cbb = the first book in
     `cbb_model.CLOSE_ORDER` (SBRO, cbbd-draftkings, cbbd-espn-bet, cbbd-teamrankings; **never the average of every book**:
     cbbd-consensus has wrong signs), then ESPN's last line (2026-27, lateral `el`, now NBA + cbb). Game page:
     `GAME_NBA_OURS_SQL` serves both basketball leagues (paper runs vs ESPN's line; backtest replay vs Kaggle / CLOSE_ORDER).
     Football and NBA output checked identical before / after (5 team-seasons, 40 NBA game pages). Display only (§16 untouched).
   - **NCAAB conference filter** (Scores + Predictions) lists all 32 `espn.CBB_CONFERENCES` names (case-insensitive sort) with
     each one's games that day; conferences with none are greyed out (disabled); a saved choice with no games shows all.
   - **Whole-season basketball schedules:** `espn.sync_season_ahead(league)` (8 days ahead → Apr 15 of the ending year;
     None if the season's week-1 Monday isn't set) and weekly job `season_schedule` (Mon 03:45, NBA + cbb, own try each,
     ~2.5 min). Before it, team pages showed only the next 7 days (`*_schedule` daily jobs). First run 2026-12-04: NBA
     through Apr 11, NCAAB through Mar 7 (tournaments appear once ESPN names the teams).
   - **Psycopg reads every `%` in an SQL string as a placeholder, comments included:** write "percent" or `%%`.

28. **College play-by-play (2026-12-05; user typed 062, `cfb/plays.py`, the worker job and schedule lines; Claude fixed
   them when checking):** table `plays` (062, one row per play, key `(game_id, play_number)` = the file's
   `game_row_number`) from sportsdataverse release `cfbfastR_cfb_pbp` (free, 0 CFBD calls; file updated ~07:00 MT).
   `python -m cfb.plays 2016-2026`; job `plays` daily 08:00 (current season, skipped off-season); each game's plays
   replaced in one transaction. All college games in `games` incl. FCS vs FCS (user's choice); 2016–26 loaded: 9,481 of
   9,531 FBS games (2016 and 2020 miss 16 / 20), 585 MB. Per team-game vs `team_game_stats`: CFBD `ppa` r 0.90–0.94,
   success r 0.95–0.97 (we keep garbage time: ~6 more plays). **File traps:** `id_play` is a double (18-digit ids lose
   digits: `source_id` reference only), exact repeated rows (dropped), negative scores (stored NULL),
   `passer_player_name` empty (passer from completion / incompletion / interception_thrown / sack_taken player; 4–13%
   of passes unnamed, worst 2021–22). Not stored: `wp_before` / `spread` (market-based). `epa` = sportsdataverse's
   model (r 0.82 with CFBD's): never mix with CFBD metrics. Display / research only, never a model input; not used in
   the Dec 7 tests. First use: NDSU's defense by half (NIU 2nd half 93% pass success; SJSU backup QB 11% 2nd half).
   **Pages (same day):** game page "By half" panel (`GAME_HALVES_SQL`, user typed; Claude fixed `game_page` and keyed the
   panel): each offense per half / OT, pass + rush plays, CFBD `ppa`, success, passers. College team page QB line in the
   Result cell (`TEAM_QBS_SQL`, `add_team_qbs`, Claude keyed it at the user's request, rule unchanged): most passes,
   others with 5+, "not <usual QB>" badge when someone other than the season's most frequent leader led. No QB line
   where the file names no passer: ~40 FBS games a season 2016–20, 56–65 in 2021–22 (e.g. all 2021 bowls / CFP), 0–6 since.
   **Model / challenger uses: `docs/plan-2027.md` §10** (written and approved 2026-12-05; no slot, bar stays 2.54):
   X-PBP (play-level luck beside Test L's X, reported only, needs 063 `is_fumble` / `is_breakup` + reload), neutral-pace
   Stage A (`v6-pace`, totals accuracy rule, after the Dec 7 queue), and notes (defensive points look, QB data off CFBD).
   **§11 (approved 2026-12-05, user's idea "small items together may move the needle"):** `v6-all` (v6 + every
   accuracy-positive group, Ridge, walk-forward α), `v6-ridge` reference, `H-STACK` (equal-weight mean of v6 / v6-ht2b /
   v6-ht4 / v6-all); reported only in 2027 (accuracy vs independence scorecards), no backtest look; 1 CFBD call (2026
   final SP+, January).

29. **plan-2027 §10–11 built (2026-12-05; Claude keyed all of it, Python/SQL included, at the user's request, rule
   unchanged):**
   - **063** (`plays.is_fumble`, `is_breakup`; applied, 2016–26 reloaded). The file names breakups on only 279–511
     plays a season in 2020–24 (3,100–3,500 before, 9,898 in 2026).
   - **`cfb/all_features.py`:** v6-all's groups (coach career from stored v5 residuals, K 100, 2020 out; SP+ prior from
     cached `/ratings/sp`; `st_epa` from `plays`; Round 4 drive metrics from `drives`; schedule spots) and `neutral_pace`
     (`add_pace_columns`, `PACE_IN_V6_ALL = False` until Stage A). `python -m cfb.all_features 2026` = the §11.2 build check.
   - **`paper_features.rated_columns` / `stat_ratings`:** the T4 rating loop generalized. v6-ht4 is unchanged (6 upcoming
     games vs this morning's rows, max diff 0.005).
   - **`model.py`:** `v6-all`, `v6-ridge`, `v6-pace` in `VERSION_FEATURES`; `RIDGE_VERSIONS` fit Ridge on standardized
     columns with α from `RIDGE_ALPHAS` chosen on season S − 1 (`choose_alpha`, ties → larger). `train(rows, version,
     season)`: Ridge versions need the predicted season.
   - **`paper.py`:** `v6-ridge` runs at 05:00; `LATE_VERSIONS = ["v6-all"]` in job `paper_models_late` (08:30, after
     plays; ~10 min) with its own `paper_check_late`; `python -m cfb.paper 2026 --late`. Admin lists `plays` and both.
   - **`report_2027.py`:** `luck_pbp` (X-PBP, §10.1; `luck_x(..., strict=True)`; Test L's X identical) and
     `section11` (§11.4 scorecards, season-week bootstrap; checked on synthetic data only).
   - **Build check (2026, judges nothing):** α = 1000 for both Ridge versions (top of the old grid; still 1000 with the grid extended to 100,000, so interior); 2026 line SD v6 16.56,
     v6-ridge 16.29, v6-all 16.54; correlation with v6 0.998 / 0.989; mean |diff| 0.80 / 1.93; no missing values;
     coach career 0 in 2017–18 (v5 residuals start 2018).
   - **The play-by-play clock often doesn't move between plays before 2024** (2018: 62% zero gaps vs 38% in 2025), so a
     play-level pace covered only 467–711 team-games a season in 2016–23: replaced by the drive version (below).
   - **Amendments (user, same day, before any result):** X-PBP uses 4 stats (stat 5 dropped: breakups 5–6% of passes
     2016–19, 0.4–0.75% 2020–24, 2.6% 2025, 9.6% 2026); `neutral_pace` from drives (`drive_times`, 4+ neutral drives and
     20+ plays; coverage 65–69% every season); `RIDGE_ALPHAS` up to 100,000.
   - **X-PBP breach:** a code check printed its 2026 measures (recorded in plan-2027 §10.1). Never print X-PBP or §11.4
     measures on 2016–26 real data.

30. **Models page (2026-12-05; Claude keyed all of it, Python included, at the user's request, rule unchanged):** `/models
   [?league=]` (`models.html`, `models_page`, "Models" nav link after Backtest): one plain-words card per model and
   challenger in all four leagues (status Live / Paper · judged / Paper · reported / Reference / Planned / Parked). The text
   is the `MODELS` dict in the template. **Text only, no records** (no daily look at pre-registered challengers). `running`
   (from `paper.all_versions()` + `LATE_VERSIONS`, `paper.versions_for("nfl")`, the basketball versions) puts a "Running but
   not described" note on the page for any version without a card: **update the card when a model is added, frozen or dropped.**

31. **CFBD home / away swaps (2026-12-05; Claude keyed it at the user's request, rule unchanged):** `load_games` never
   changes home / away on a stored game (pick_log "home" / "away" refer to it). CFBD swapped the neutral-site Big Ten title
   game (UCLA @ Indiana) after it was stored the other way, so the CFBD lines (signed for CFBD's home team) showed
   "UCLA −14" as the Bovada open. Now `load_games` lists such games in its output and `load_lines` flips their spread,
   open and moneylines onto our home team. Fixed: Indiana–UCLA and Illinois State–Austin Peay lines; 4 `pick_log` rows'
   `open_spread` −14 → +14 (tier / side unchanged).
   **Scores too (2026-12-06, Claude keyed it at the user's request, rule unchanged):** both games' finals were stored
   backwards (UCLA "31–21", Illinois State "37–30"), so every page and the Results grading had them wrong (UCLA +13.5
   Play showed as a loss). `load_games` now turns points + classifications around for swapped games;
   `espn.match_stored_sides(league, games)` (called right after `parse_scoreboard` in `poll` and `sync_days`) turns
   ESPN's game around (scores, timeouts, ranks, records, `spread`, `line`) when ESPN's away team is our stored home team;
   `add_live_details` matches sides by team id. Data fixed in `games`, `live_scores`, `espn_lines`, `lines` (the running
   worker predated the Dec 5 code, so the 5 AM load had flipped the lines back: **restart the worker after changing
   `cfb/` code**). Checked against every stored CFBD `/games` response: no other swapped games.

## Model

- **Goal: our own independent line, not a copy of the market.** Market lines (CFBD `lines`,
  ESPN odds) are NEVER model inputs or features, and never blended into predictions. They are
  used only to evaluate the model (backtest, CLV) and to display side by side. Confidence comes
  from backtest evidence, especially ATS record when we disagree by 3+/5+ and closing line value.
  Treat large disagreements as "investigate" flags (injuries, QB changes) handled via overrides.
- Per-play efficiency only (EPA/play split pass/rush, success rate, explosiveness), plus plays (pace) and
  points, garbage time excluded (`cfb/ratings.py` METRICS). Points per opportunity is NOT a v5 metric
  (corrected 2026-11-13; drive-based ppo was tested in Round 4).
- Opponent adjustment by ridge regression on game-level data:
  `metric ~ team_offense + opponent_defense + home_field`. Group or down-weight FCS opponents.
- Predict **each team's points** (adjusted offense vs. opponent adjusted defense, plus pace),
  so one model gives both outputs: line = home − away, total = home + away.
- Preseason information enters two ways: last season's games stay in the ratings regression at weight
  0.25 × fade (fade 1 → 0 over PRIOR_WEEKS = 6), and talent / returning production / new coach are
  points-model features faded linearly over PRIOR_INPUT_WEEKS = 16. Ridge (ALPHA=1) shrinks teams toward
  league average. Home field = one points-model coefficient, refit each season on all earlier seasons.
  No explicit special teams (only through the opponent-adjusted points rating).
- Manual overrides table (e.g. "QB out, −N points, team X, game Y") applied before predictions.
- **Coaching & injuries (planned, 2026-11-11):**
  - Head coaches: automatic. `/coaches` (already cached) for season-to-season changes;
    `/coaches/tenures` for interim/mid-season changes. Use as a model-v2 input.
  - Coordinators: no source in CFBD or ESPN (CFBD is head coaches only, checked 2026-11-18). **Table `coordinators`
    (026, Claude typed it at the user's request, rule unchanged; applied and loaded 2026-11-18):** one row per team,
    season, unit (`offense`/`defense`): `names` (everyone listed, incl. in-season replacements; empty = head coach calls
    it), `is_new` (no name in common with last season; NULL = no previous season), `raw_field`, `source`
    ('wikipedia' | 'manual'), `source_title`. History 2015–2025 from Wikipedia infoboxes: 2,874 rows, new OC 533 / DC 482
    (= the T-OCDC flags). Each August add the new season (Wikipedia pull + hand check); mid-season changes by hand
    ('manual', from FootballScoop / On3 / 247 / CBS trackers; Claude doesn't scrape those).
  - **Head-coach detector (built 2026-11-18; user typed 027, the model line and coach_watch.py part C1; Claude typed C2 and
    part D at the user's request, rule unchanged):** `027_coach_watch.sql` (`coach_changes.status` pending/confirmed/
    rejected, default confirmed; `detected_at`; table `head_coach_watch`). The model reads `status = 'confirmed'` only.
    `cfb/coach_watch.py`: ESPN core API `seasons/{s}/teams/{espn_id}/coaches` (2 free requests per FBS team); first
    sighting = baseline; a new coach id → pending row (`source 'espn'`, changed_at = last game before seen + 1 day),
    skipped if the team already has a change that season. Worker job `coach_watch` daily 04:30 (schedule setting;
    `schedule.check` fills jobs missing from a saved schedule with their defaults). Dry run 2026-11-18: 138 teams; ESPN
    showed interims for the 5 firings a week+ old, but still Butch Jones (Arkansas State) and no coach (UTEP) 2 days
    after those firings: ESPN lags a few days. **Part E done (user-typed; Claude fixed a `::text` cast it had given
    wrong and the f-string that would have written the whole user dict into the note):** `PENDING_COACH_SQL`,
    `CoachChangeIn`, `POST /api/admin/coach-changes/{id}` (confirm with optional corrected `changed_at`, or reject;
    pending only, 404 otherwise; note gets "confirmed/rejected by <user>"); "Coach changes to confirm" panel on /admin.
    Rejected rows stay, so the same team-season is never flagged twice.
  - **Coordinator detector (built 2026-11-18, Claude typed all of it at the user's request, rule unchanged):** no
    better source than Wikipedia (ESPN core API and roster list head coaches only; CFBD none; school staff pages are
    138 different sites; Sports-Reference and media trackers forbid scraping). `028_coordinator_changes.sql` (team,
    season, unit, old_names, new_names, source_title, status pending/confirmed/rejected, note). `cfb/coordinators.py`
    (the T-OCDC parser moved into the app: reads all 2,874 stored rows identically; title map; 50 pages per request):
    no row for the season → **adds it with `is_new`** (this is the automatic August load); a name not in the stored
    row → pending change (a dropped name is not a change; an identical pending change isn't repeated). Worker job
    `coordinator_watch` Mondays 04:45. Confirm on /admin adds the new names to the season row (is_new unchanged).
  - Injuries: no API (CFBD has none; ESPN college game summaries have none, checked). ESPN team endpoints
    also checked 2026-11-14, all 138 FBS teams: `site/.../teams/{id}` has no injury field (also with
    `?enable=injuries`), `.../teams/{id}/injuries` returns `{}`, roster `injuries` lists are all empty, and core
    `sports.core.api.espn.com/.../teams/{id}/injuries` holds only 5 stale 2020–22 notes. ESPN keeps no college data.
    Paid APIs (docs only, 2026-11-14): SportsDataIO CFB has `/v3/cfb/scores/json/InjuredPlayers` (tracked since
    2024), but its free trial covers only UEFA Champions League, so CFB needs a paid plan. API-Sports American
    Football (`APISPORTS_KEY` in `.env`, free 100 req/day, seasons 2022–24 only) tested 2026-11-14: `/injuries?team=`
    returned 0 for Alabama, Ohio State and Toledo in-season but 10 for an NFL team. Its `/leagues` table lists
    NCAA injuries only for 2026, and returns nothing. No CFB injury feed; possibly useful if NFL is added. **Correction
    (2026-11-12):** all Power 4 conferences publish availability reports for conference games (SEC since
    2024, ACC and Big 12 since 2025, Big Ten 4/week since 2026, last one 2 h before kickoff), as web pages in
    four formats, name + status only. Not covered: non-conference and G5 games. Use: flag key absences on the
    overrides page, not a model feature (the market reacts at once).
    Instead: detect QB changes automatically from who actually threw passes each game — usable in
    the backtest to measure what a backup QB costs. **Correction (2026-11-11):** `/passing/players/games`
    is NOT one call per season; it requires `team`, `week` or `passerId` besides `year` (400 otherwise).
    `/games/players` needs `week`, `team` or `conference`. Cheapest full-season pull is
    `/games/players?year=&conference=&category=passing` (~11-12 calls/season). Always read the
    parameter *descriptions* in the spec, not just the `required` flag.
  - **`conference` must be the ABBREVIATION** (`B1G`, `B12`, `AAC`, `CUSA`, `MAC`, `MWC`, `PAC`,
    `SBC`, `Ind`, `ACC`, `SEC`) from `/conferences` (cached). A full name like "Big Ten" returns an
    empty list, not an error, and the empty result still costs a call and gets cached. Lesson
    (2026-11-11, ~90 calls wasted): before any multi-call pull, test 1 call for a case that differs
    from the one that worked (e.g. a conference whose name ≠ abbreviation), and stop on 0-row results.
  - **Result (2026-11-11): QB-change detection from past box scores does NOT improve the model.**
    Tested two variants on v2 walk-forward rows 2018–2025 (excl. 2020): (a) "last starter ≠ season
    QB1" + shrunk YPA gap; (b) "fresh change" (first start) × team pass EPA. Both left spread miss
    at 12.87 overall and ~12.66–12.70 in the 1,481 QB-change games (market 12.23). Reasons: market
    already knows last week's starter; ratings absorb a backup within one game; the flag is noisy
    (13% of team-games, incl. permanent benchings). Don't retry without new information.
    What it IS good for: **suggested override values** — a switch to a non-QB1 costs ~1 pt on
    average, plus ~3.7 pts per +1.0 team pass EPA lost (elite passer ≈ 2–4 pts total). QB news
    (starter out *this* week) belongs in the overrides page, not the model.
- **Rate limit:** every CFBD response carries `x-calllimit-remaining`; `cfbd.get` prints it. Value players
    with `/ppa/players/season` and `/player/usage` to *suggest* override points when the user
    marks a player out; the user accepts or edits.

- **Weather (to investigate, user request 2026-11-11):** weather affects games, especially
  totals (wind, rain/snow, cold). CFBD's weather is paid, so instead:
  - Forecast: ESPN scoreboard events include `weather` (temperature, conditionId) and
    `venue.indoor` for every game, free, already fetched by the poller. No wind speed, though.
  - History + wind: we already have every stadium's lat/long and `dome` flag in cached `/teams`
    (`location`). A free service such as Open-Meteo (no key, not CFBD) can give hourly wind, precip
    and temperature at kickoff for past games, so weather can be **backtested**. Neutral-site games
    need venue locations (CFBD `/venues`, 1 call).
  - Measure first whether weather beyond what the market prices in helps (mostly totals) before
    adding it to the model.
  - **Result (2026-11-11, research in scratch, not in the app):** Open-Meteo hourly archive per
    open-air venue-season (1,295 requests, CFBD `/venues` for coordinates/dome), kickoff hour +3h,
    5,843 games 2017–2025 excl. 2020. Market prices normal weather well (avg vs close ≈ +0.4, under
    ≈50% for wind <10 mph). Possible edges only in extremes, small samples: gusts 30+ mph n=205,
    −1.7 vs close, under 57.8%; rain 0.1–0.3 in n=183, under 55.5%; wind 20+ n=18. Our model
    ignores weather and over-predicts totals in bad weather (−2.3 at 15–20 mph, −4.5 at 30+ gusts,
    −3 in heavy rain) but walk-forward weather terms only moved model total miss 13.006 → 12.996.
    Under-bets when weather said close was 1+ too high: 56.8% (n=155) — uses OBSERVED weather
    (hindsight) and best of several cuts, so optimistic. Decision: don't add to the model; show a
    forecast weather flag (gusts 25+ / rain) on the predictions page and log daily forecasts for a
    future honest out-of-sample test.

- **Model v4 (2026-11-12):** ratings weight this season's games by recency (half-life 4 weeks; last
  season's games treated as 8+ weeks old) and ridge ALPHA=1. Backtest 2018–25: spread miss 12.87 (v3 12.88),
  ATS 3+ at open 52.3%, best open number 53.4%, CLV(3+) 61%. Chosen over half-life 3 (slightly better ATS,
  worse accuracy, edge of the tested range) after 7 variants; expect real results a bit lower.
  Rejected: gradient boosting (worse in every variant).
- **2026 season to date (v4 trained on ≤2025, 685 games to Nov 9):** ATS 3+ at open 50.0%, at close 44.4%,
  CLV 64.8%. The market moves toward us; a gap still there at kickoff loses. Hence the opening line +
  movement on the predictions page. Gaps of 2–3 pts went 49.0% (backtest), overs at 3+ 49.0%.
- **Drift seen 2024–26:** home teams beat our spread by ~1 pt/season; we under-predict totals ~2 pts
  (2023, 2026). Tested and rejected (2026-11-12): (a) weighting recent seasons in the points model
  (half-life 1/2/4 seasons): accuracy slightly better, ATS at open and CLV worse; (b) current-season bias
  correction of spread/total (residual mean so far, shrunk K=100/300, ± half of last season's): no ATS
  gain, CLV down, total miss worse (the in-season bias is too noisy). Don't retry without new information.
- **Round 3 (2026-11-12, scratch, 0 calls), all rejected:** on v4 rows, walk-forward 2018–2026:
  (a) last season's final SP+ off/def as faded priors: spread 12.860→12.841, total 13.111→13.044 (best total
  gain yet) but ATS 3+ at open 51.9→50.0, CLV 61.3→60.0, worse in 4 of 6 seasons; O/U at open unchanged
  (51.8%). It makes us agree with the market more (fewer 3+ gaps), not beat it. (b) Transfer portal
  (stars in − out before Aug 20, incoming 3★+ QB; data 2021+ only): coefficients ~0.1 pt/SD, open3 +0.5,
  CLV flat/down in 3 of 5 seasons = noise. (c) Schedule spots (bye, short week ≤5 days, travel km, time
  zones, 2nd straight road game): short week ≈ −3.9 pts for that team, but ATS/CLV worse (priced in).
  None helped weeks 0–3. Lesson: information the market already uses (SP+, schedule) raises accuracy and
  lowers edge; our edge comes from the recency-weighted EPA ratings.
- **Round 4 (2026-11-12), rejected: drive metrics.** `/drives?year=` is 1 call/season (all games, regular
  season only by default; FBS-involved games only before 2022); cached for 2016–2026 (11 calls). Per team-game,
  garbage time removed: points per scoring opportunity (drive ending at/inside the 40, TD=7 FG=3), opportunity
  rate, average starting yards-to-goal; each opponent-adjusted like the other ratings. Best variant (+field
  position): spread 12.860→12.847, weeks 0–3 13.12→13.10, CLV 61.3→61.8 (up in 5 of 6 seasons) but ATS 3+ at
  open flat (51.9) and down in 4 of 6 seasons; finishing drives alone: open3 +0.3, total miss worse. All within
  noise. EPA per play already contains field position and red-zone results. After 4 rounds, v4 is near what
  this data can do; the next evidence is v4's real pre-game record.
- **Round 5 (2026-11-12), promising: mid-season head-coach changes.** From cached `/coaches` (0 calls): a team
  with 2 coaches in a season = mid-season change; the outgoing coach is the one who also coached the year before,
  and his game count says after which game it happened (110 usable changes 2016–25, 14 skipped). After a change,
  teams did worse than v4's line by 3.6 pts/game (310 games; regular season −3.1, bowls −6.4, n=46) and worse
  than the open by 1.7 (cover the open 44.3%); our ratings keep the old coach's form. Walk-forward correction
  (x = mean miss in earlier seasons, shrunk with 100 games of prior, ≈ −2.4 to −2.6 pts, applied to the changed
  team in games after the change), 2021–25: ATS 3+ at open 52.29 → 52.91%, spread miss 12.782 → 12.766, CLV
  flat; **ATS up in all 5 seasons** (+0.2 to +0.9), miss better in 4 of 5. Affected games only: 3+ picks at open
  51.5% → 60.6% (n=143). Regular season only: 52.61%; "3rd+ game after" only: 52.42% (weaker).
  Live data problem: CFBD's 2026 `/coaches` (cached Nov 10) lists one coach per team with 0 games; it is filled in
  after the season, so live changes must be entered by hand (team, date). `/coaches/tenures` needs `team` or
  `coachId` (one call per team), so it isn't a cheap feed either. Research script: scratch `coach_change.py`.
  **Decision (user, 2026-11-12): regular season only** (conference title games count as regular). Bowls are
  excluded (opt-outs, coaches leaving for other jobs); playoffs too: a playoff team that loses its coach was
  poached, not fired, and the only case (2025, 3 CFP games) beat our line by +26/+10/+1. Regular-only walk-forward:
  52.29 → 52.61%, ATS up or flat in every season 2022–25 (+0.2, 0, +0.9, +0.5), miss better in 3 of 4.
  **Correction (2026-11-12):** the research counted coaches listed with 0 games (left before the season) as
  mid-season changes, flagging whole seasons (58 of 292 regular rows). Without them (as the loader does): regular
  season −3.2 vs our line (n=207; 1st–2nd game after −1.2 and they cover the open 55%; 3rd+ game −4.6, cover 41%),
  walk-forward 52.29 → 52.56%, by season +0.1/0/+0.6/+0.6, never worse. `/coaches` 2015 fetched (1 call) so
  2016 changes can be found; the loader saves 69 changes 2016–25.
- **Model v5 (adopted 2026-11-12 by the user, as an accuracy fix, not a proven betting edge):
  mid-season coach change as a points-model feature.**
  - `coach_changes` table (016): team, season, `changed_at` (games kicking off after it have the new coach),
    outgoing/incoming, `source` ('cfbd' derived from cached `/coaches`, or 'manual' for the live season).
  - Loader fills 2016–25 from cached `/coaches` (0 calls); 2026 firings are entered by hand.
  - Feature in `side_row`: `coach_change` (this team) and `opp_coach_change`, 1 only in regular-season games after
    the change. The regression learns the size walk-forward (no hand-picked constant, no lookahead) and moves
    both spread and total. Judge it with the usual backtest; accept only if ATS at open/CLV hold up by season.
  - **Backtest:** spread 12.870 → 12.859, ATS 3+ open 52.3 → 52.4%, CLV 61.2 → 61.1%; affected games miss
    12.43 → 12.14, 3+ picks 55.1 → 57.3% (n≈105). ATS by season 2021–25 +0.4/0/+0.1/−0.4/+0.5, CLV
    −0.2/+0.7/−0.6/+0.5/−0.6: CLV did not clearly hold up under the stated rule; the user adopted it for accuracy.
  - **Learned coefficients:** changed team scores ≈ −1.9 and allows ≈ +2.2 pts (margin ≈ −4, total ≈ 0;
    2021–25 trainings −3.8 to −4.7 margin). Bias on affected teams: −3.3 under v4 → +0.4 under v5. The market
    already prices most of it (teams only −1.2 vs the open), so corrections mostly remove bad picks or land
    under the 3-pt threshold. **2026 changes must be entered by hand** in `coach_changes`, or v5 = v4 for 2026.
  - **2026 entered 2026-11-18** (source 'manual', list from the user, dates checked against news reports and our game
    logs; changed_at = last old-coach kickoff + 1 day, like the loader): Maryland (Oct 17), NC State (Oct 23), Baylor
    (Oct 24), Sam Houston (Oct 27), Florida State (Oct 31), UTEP and Arkansas State (Nov 14). Live predictions pick it
    up from the next `predict_upcoming` (5 AM); games already played since the changes keep their recorded predictions.

## Parking lot (not started; pick up when the user asks)

- **NFL live scores (built 2026-11-15; Claude typed the Python that day at the user's request, rule unchanged).**
  `cfb/espn.py` polls `LEAGUES = ("cfb", "nfl")`, each in its own try. For leagues in `SCHEDULE_FROM_ESPN` (NFL),
  `sync_schedule` upserts that week's teams (`school` = ESPN displayName, e.g. "Detroit Lions") and games by
  (league, espn_id); final scores go into `games` only when ESPN's `status.type.completed` is true (postponed games
  are also state "post"). Scores page: `/scores?league=nfl` (tabs), `SCORES_SQL` takes `%(league)s`, FBS filter
  only for cfb. NFL logos: `teamlogos/nfl/500/{espn_id}.png`. Next NFL steps: backtest (Dec–Jan), live
  predictions for 2027. NFL odds snapshots since 2026-11-16: `odds.save_snapshot(league)`, 2 credits per league in
  season (~190 of 500 a month with both); picks stay college-only.
  **Playoff weeks:** ESPN numbers them 1–5, nflverse 19–22. `espn.schedule_week()` converts before saving (the Pro
  Bowl, ESPN week 4, is skipped). `nfl_qbs.py` orders games by season × 100 + week, so a wrong week breaks the QB
  adjustment.
- **NFL backfill (`cfb/nflverse.py`, Claude-typed 2026-11-15):** `python -m cfb.nflverse 2016-2025` (any years;
  re-running upserts, which is also how to refresh 2026). Teams from ESPN's team list (32); games from nflverse
  `nfldata/games.csv`, matched by its `espn` column = ESPN event id; closing spread/total → `lines` provider
  'nflverse' (sign flipped: nflverse `spread_line` +3 = home favored); play-by-play parquet → `team_game_stats`
  (pass/rush plays with EPA, no 2-pt tries, garbage time = win prob outside 5–95%; explosiveness = mean EPA on
  successful plays; success = nflverse's EPA>0, not CFBD's yardage rule, so never mix leagues in one metric).
  Abbreviation fixes LA→LAR, OAK→LV, SD→LAC, WAS→WSH. No raw files kept (free to re-download). ~4 s per season.
  NFL 2020 had no crowds (home field ≈ 0): flag it in the backtest.
- **NFL player research R1/R2 (2026-11-16, scratch `nfl_r1_r2.py`, nflverse files only, no results vs lines):**
  free data: starting QB per game (schedule file), injury reports 2009+, weekly rosters (IR = status `RES`, game-day
  inactive = `INA`, 2019+ only), snap counts, play-by-play player ids; all link by gsis id (OAK→LV, SD→LAC, STL→LA).
  R1: of skill regulars who missed a game, 80–84% were flagged before game day (IR, Out/Doubtful, off the roster),
  +8–9% only by game-day inactives; a flag means he really sat (≈100%). QB "misses" include benchings (60% flagged).
  8,898 absent team-games 2016–25, 4,308 of them the 4th+ game of a spell (ratings already absorbing it).
  R2: per-play efficiency barely repeats for RB/WR/TE (split-half r 0.10–0.16; ~400–650 opportunities for half
  reliability), QB EPA/dropback r 0.36 (~410 dropbacks); usage shares repeat (r 0.81–0.93). Shrunk EPA/game above
  replacement: QB median +2.4, top ~+7; RB/WR/TE median ~0, 90th pct +0.3–0.4, top ~+0.7–1.7 (Bijan +0.77 in 2025).
  nfl-v1 settings chosen 2026-11-16 on 2017–19 (model-tests.md §9): half-life 6, last-season weight 0.5, fade 12 weeks.
  nfl-v1 backtest 2021–25: spread miss 10.22 vs close 9.76, slope at close −0.09 ± 0.09; line too flat (SD 4.0 vs 6.1).
  T-QB passed (accuracy): spread miss 10.22 → 10.14 (4 of 5 seasons), total 10.64 → 10.57, line SD 4.0 → 4.8; 26 pts per EPA/dropback.
  T-skill rejected: 10.14 → 10.25 (2 of 5 seasons); an absence costs ≈ 0.6 × the player's own EPA/game for 3 games,
  then 0. Use only for override suggestions.
  **nfl-v2 built 2026-11-16:** tables `nfl_qb_games`, `nfl_starters` (020); `cfb/nflverse.py` loads starters + QB
  dropbacks with the season; `cfb/nfl_qbs.py` (QB value, team-recent value, `add_qb_features`); `cfb/nfl_model.py`
  FEATURES = V1_FEATURES + QB_FEATURES (`choose_settings` keeps v1 inputs). Reproduces T-QB exactly (10.1405); backtest
  saved as `nfl-v2` (2,494 games; `nfl-v1` rows kept). nflverse lists projected starters for upcoming games.
  **Live NFL predictions (2026-11-16):** `nfl_model.predict_upcoming(season)` (first run: 123 games); worker job
  `nfl_daily_update` at 5:30 AM MT (moved from 6:30 on 2026-11-17 so the 6 AM snapshot's picks include Sunday's games) = `nflverse.load_seasons([season])` + predict (skips when no NFL games within 3 days
  back / 10 ahead; `games_near(season, league)`). Watch-list item 3 done once the worker is restarted.
  **NFL tab on the predictions page (2026-11-16):** `/predictions?league=nfl` (`nfl_predictions.html`,
  `NFL_PREDICTIONS_SQL`, `make_week_nav` shared with college; `PREDICTION_WEEKS_SQL` takes `%(league)s`). Our line/total
  with ±, starting QBs, nflverse line, no picks. Claude typed the main.py part at the user's request (rule unchanged).
  T-CAL rejected (2026-11-16): spread × k learned from earlier seasons; k came out 0.92–1.04 (< 1), MAE 10.140 → 10.144.
  Cause look (2026-11-16, model-tests.md §9): flat even in-sample (1.16–1.37 in 10 of 11 seasons); early backtest
  seasons looked steep only because their models had 1–3 seasons of training. Too steep early (0–2 weeks 0.89), too
  flat late (10+ weeks 1.34). Candidates: full matchup rows (own defense + opponent offense), weights by weeks played.
  T-MATCH rejected on season count (3 of 5) though pooled 10.141 → 10.088, calibration 1.14 → 0.92, SD 4.8 → 6.0,
  in-sample 1.22 → 1.00 (diagnosis confirmed); now too steep early (0–2 weeks 0.71). User kept the rule: nfl-v2 stayed until nfl-v3 (below);
  T-WEEK rejected (2026-11-16): 10.141 → 10.178 (1 of 5 seasons), 2026 worse by 2.5 SE; interactions with uncentred
  ratings were nearly collinear with progress (r ≈ 0.99). nfl-v2 stayed until nfl-v3 (below). Any centred/combined retry: judged on 2026+ only.
  **NFL audit 2026-11-16 (`docs/nfl-audit-2026-11-16.md`).** No lookahead found. Main points:
  - No bettable NFL line: nflverse gives one number per game, no opener, time or book; its source changes in 2023 and
    2025 (2026 matches ESPN's scoreboard line). Every NFL result is accuracy at roughly the close, never edge.
  - nfl-v2's 3+ gaps were 87% underdogs (50.9% vs 51.0% for every underdog blind): a product of the flat line.
  - T-QB's gain is 93% in games where a starter changed since the previous game (kickoff knowledge). Any "at open"
    grading needs a starter rule that uses only what was known then. nflverse lists the wrong starter in 54 team-games.
  - Injury files hold only the final (Friday) report, ~47–55 h before kickoff; the 2025 file has no timestamp.
  - Key numbers: 3 = 14.7% of margins, 7 = 8.5%. +3.5 instead of +3 is worth about 5 points of win rate.
  **T-HIST (2026-11-16, scratch, not judged):** nfl-v2 trained from 1999 on 2006–2016 (n=2,937): miss 10.737 vs close
  10.557, slope +0.081 ± 0.089, calibration 1.23, 88% underdogs. 2006–2016 are the clean NFL judging seasons.
  Pre-2016 data is NOT in the DB: loading it would change live QB values (`nfl_qbs.py` reads every `nfl_qb_games`
  row), and 12 pre-2011 games share an ESPN id.
  **nfl-v3 (adopted 2026-11-16, accuracy and calibration only, not edge):** nfl-v2 + full matchup rows
  (`MATCH_FEATURES`: own defense and opponent offense ratings). T-MATCH re-run unchanged on 2006–2016 passed:
  calibration 1.234 → 0.994 (3.6 SE), miss 10.737 → 10.730, slope at close +0.081 → +0.196 (info only; +0.003 on
  2021–25). App backtest 2021–25: miss 10.088, calibration 0.92, SD 6.01 (close 6.07), 3+ gaps 50.6% at the close.
  Too steep with 0–2 weeks of data (0.75). nfl-v1/v2 backtest rows kept.
  **T-OPEN (free data, Monday 8 AM ET line, run 2026-11-17): supported by the rule, no betting value shown.** Line moved
  toward us +0.388 ± 0.073 pts on 3+ gaps (5.3 SE, all 7 seasons positive), but slope at Monday +0.04 ± 0.10 and ATS 3+
  50.0% ± 4.5 (n=466). Per the rule: paper-track NFL Monday picks through 2027, no real bets. Measure 1 may be inflated by
  Monday-line noise; **T-OPEN-B (same day) ruled that out**: with a market-implied benchmark (B1, ridge on earlier closes) in the regression, our gap still predicts the move (a = +0.087 ± 0.014, 6.1 SE; B1's own move +0.10) but not results (+0.03 ± 0.11). Agreed consequence: build NFL paper-tracking at the Monday 6 AM MT snapshot for 2027.
  **NFL paper-tracking, step 1 done 2026-11-17:** `record_picks(league)` (`picks.VERSIONS`) logs NFL picks to `pick_log`
  (model_version 'nfl-v3') after every NFL snapshot; tiers are play/pass only (no NFL opener in `lines`). Decisions (user,
  2026-11-17): live picks use nflverse's projected starter and the live 2016+ training (T-OPEN used the previous-starter/IR
  rule and 1999+); step 2 grades as "the" NFL bet the first snapshot at/after Monday 6:00 AM MT of game week with 4+ books
  (not college's 8-hours-after-previous-kickoff rule).
  **Step 2 done 2026-11-17 (`022_nfl_bet_time.sql`, applied live; Claude typed it and the `main.py` part at the user's
  request, rule unchanged):** `pick_results` 'first' for NFL = first 4+-book save from Monday 6:00 AM MT of game week
  (Monday on/before the week's first kickoff) to Tuesday 6:00 AM, **Monday only** (user): no Monday save = no Early
  pick, no later stand-in. 2026 week 11 has none (NFL logging began with the Nov 18 6 AM snapshot: the worker was
  restarted after that morning's run). College unchanged (verified 0 rows differ). NFL predictions page: started games
  show the 'last' saved pick with official W/L + units, like college; older games keep the nflverse-line check.
  Wild Card Monday-night winners' divisional games may have no Early pick (matchup not set by Monday 6 AM).
  T-LOOK still needs timed lookahead lines (The Odds API history, paid, ask first).
  T-QB2 rejected 2026-11-16 (QB value from full careers, faded, draft-slot prior): miss 10.268 → 10.268 on
  2011–25, n=3,827. The simple QB adjustment already captures it; don't retry without new information.
- **NFL availability beyond QB (2026-12-01; docs/nfl-player-availability-2026-12-01.md; Claude keyed it at the user's
  request, rule unchanged):** table `nfl_availability` (040) written by job `nfl_availability` (after `nfl_injuries` in the
  NFL update; nflverse snap counts + weekly rosters + nfl_injuries): flagged non-QB starters (50%+ snaps in 2 of the last
  3 games), Out/Doubtful/IR weight 1, Questionable = chance he sits (position × final practice status), × shrunk
  position cost, effects add up. Overrides game cards show it ("too small to enter" under ±0.5); the QB suggestion shows
  the Questionable expected value, an untested-backup flag and the "~1 pt larger, don't add it" note. Shadow
  `nfl-v3-auto-avail` (§12.9). Walk-forward 2018–25: full rule spread MAE 10.2994 vs QB-only 10.3259. Constants refit
  each August.
- **NFL QBs tab on Overrides (2026-12-01; Claude keyed all of it, Python included, at the user's request, rule
  unchanged):** `/overrides?league=nfl&view=qbs`. `nfl_qbs.depth_chart(season, week)`: each team's model starter (week's
  `nfl_starters`) and other QBs who threw for it this season and are still with it (5+ dropbacks this season or 20+ in
  all, or listed as QB on a report), model QB value × 26 = points vs replacement, injury status (this or last week),
  "if the starter sits" = the injury panel's suggestion rule; flags starter out / backup rated higher / no known backup.
  Names = each source's most common spelling (nflverse has typo rows). Only QBs with NFL dropbacks since 2016 are known;
  IR players aren't on the weekly report.
- **NFL challenger tiers + two shadows (2026-12-01; model-tests.md §12; Claude typed the code at the user's request,
  rule unchanged):** shadow tier (paper, reported only, unlimited; can only nominate) and judged tier (≤ 2 per judging
  season, frozen registration before week 0; nomination needs a 2016–25 backtest + one full shadow season). Shadows
  `nfl-v3-auto-override` (suggested QB override when the model's starter is listed Out/Doubtful) and `nfl-v3-blend`
  (w × v3 + (1 − w) × Monday open, w walk-forward; 2026 spread −0.017, total 0.155) in `cfb/nfl_shadows.py`, saved by
  `paper.run_nfl`, checked by the 05:31 paper check (blend: only games with a Monday open). Live line, pick_log and
  overrides untouched. nfl-v3-ss's judged stage moved to 2028–29 (cap; §12.7); N-WX = market test, no slot
  (§12.8); auto-override = nfl-v3 at the Monday bet time. Starter audit (§12.6), re-reported at bet time (reported only): T-QB's gain vanishes with the previous-game
  starter (spread worse, 1 of 5 seasons); T-MATCH's survives; T-WEEK / T-CAL fail either way; 1999+ items pending.
- **NFL injury panel (built 2026-11-23; user typed 032, `cfb/nfl_injuries.py`, the worker job and the main.py part):**
  `032_nfl_injuries.sql` (one row per season, week, team, gsis_id; upserted, history kept); nflverse
  `injuries_{season}.csv` (free, nflverse refreshes it ~00:00 MT; no timestamps in the file). Worker job
  `nfl_injuries` runs first in `nfl_daily_update`, in its own try. `NFL_INJURIES_SQL` → panel on
  `/overrides?league=nfl`: this week's unstarted games, 5+ gaps (same line/gap as the NFL predictions page) open at
  the top; QBs show season dropbacks (100+ highlighted as the starter). "Check news" on the NFL predictions page
  links to it. Display only, never a model input (T-skill). Playoff weeks 19–22 match `games.week`.
  **Starting-QB check (same day, user typed the SQL):** `NFL_INJURIES_SQL.is_model_starter` and
  `NFL_PREDICTIONS_SQL.away_qb_status/home_qb_status` (nfl_starters × nfl_injuries by gsis_id): the model's QB listed
  Out/Doubtful = red badge (predictions page, unstarted games) and that game first and open on the panel;
  Questionable = amber "Q". Macro `qb_status_badge`.
  **QB-out suggestion (same day):** `nfl_qbs.qb_out_suggestion(game, team, season, week)` (user-typed; Claude added
  `last_team` when checking it: a QB counts as the backup only if his last game was for this team, else traded QBs were
  picked) = 26 × (backup value − starter value), half points, own score only; backup = most dropbacks this season still
  on the team, else replacement (0). main.py imports it as `nfl_qb_out_suggestion` (`cfb.qbs.qb_out_suggestion` is the
  college one). Computed in `overrides_page` only for model starters listed Out/Doubtful; "Use this" fills the form.
  WR/TE/RB suggestions not built: T-skill values are ~0 (top +0.7–1.7) and need per-player EPA tables.
- **NFL weather logging (built 2026-11-23; user typed 033, `cfb/nfl_venues.py`, the weather.py league switch and the
  worker job; Claude typed the `NFL_PREDICTIONS_SQL` weather part at the user's request, rule unchanged):**
  `venues.espn_id` (033). Job `nfl_weather` (start of `nfl_daily_update`, own try): `nfl_venues.sync_venues()` reads
  ESPN's current-week NFL scoreboard (stadium, city, `indoor`), locates new stadiums once (ESPN core venue ZIP →
  Open-Meteo geocoder with countryCode=US; city name abroad), links `games.venue_id`; then
  `weather.update_forecasts("nfl")` into `weather_forecasts`. ESPN shows one week at a time, so games collect forecasts
  from ~Tuesday of game week. ESPN marks retractable roofs indoor (skipped). Weather column on the NFL predictions
  page, same ⚠ cut as college but labelled untested for the NFL. Purpose: an honest out-of-sample NFL weather/totals
  test in 2027 (not registered yet). nflverse games.csv also has observed `temp`/`wind`/`roof` for past games.
- **NFL line movement (loaded 2026-11-17; Claude typed `021_nfl_line_moves.sql` and `cfb/line_moves.py` at the user's
  request, rule unchanged).** Table `nfl_line_moves` (game_id, source, snapshot, home_spread, total, moneylines, flags),
  evaluation only. Load: `docker compose exec -T worker python -m cfb.line_moves picksfootball|sbro < reference/<file>.csv`
  (files on stdin: containers mount only `cfb/`; re-runs upsert).
  - `picksfootball`: picksfootball.com "point spread moves" tables the user copied by hand (site terms: personal use only, no
    reuse without written permission; Claude does not scrape it). 2023–2026 incl. playoffs, 1,005 games; snapshots open, mon–sat,
    gameday. **Monday = the usable opener** (0.91 from nflverse close; 'open' is a lookahead line, 2.64). Daily lines are flipped
    back only when 7+ pts from the current line with the opposite sign (2 games); real flips are kept, flagged `favourite_flipped`.
  - `sbro`: sportsbookreviewsonline archive 2007–2021 (same no-reuse terms; user's copy), open/close; only 2016–21 load (1,622
    games, 2,403 earlier games skipped). Its open is mostly a lookahead line (best match ~7 days before kickoff); 2021 closes suspect.
  - Other NFL line files in `reference/` (not loaded): `line_history.csv` (TeamRankings consensus, timestamped, 2018–22),
    `sc_lines.csv` (SuperContest, fixed Wed/Thu, 2013–20), `bookmaker_odds.csv` + `games-selected-columns.csv` (per book, opens
    2023–26 untimed), `nfl.csv` (aussportsbetting: Pinnacle 2014–Feb 2018, bet365 2018–Feb 2025, betr from Sep 2025 = unreliable),
    `spreadspoke_scores.csv` (closes 1966–2025). Clean Monday-line window: 2018–22 (line_history) + 2023– (picksfootball).
- **NFL situations, exploratory only (2026-11-16, scratch `nfl_situations.py`, nflverse closing lines 1999–2025):**
  division underdogs 52.0% ±1.9 (n=2,611) vs 50.5% non-division, not steady by era (50.1% in 2010–19); division unders
  51.7%. Late season, a team at ≤ .350 vs one at .500+ covers 47.6% ±4.6 (n=445, −1.5 pts); final week, a team not
  starting its usual QB 43.4% ±7.5 (n=166). Head-to-head barely carries forward (r +0.03 ± 0.014; pairs 5+ pts one way
  repeat 50.3%). Bills vs Patriots 1999–2019 −4.8 vs the line, but the Patriots were +3.3 vs everyone else in
  2001–19, so it was the Patriots, not the matchup; Bills 2020–25 +1.3. Hypotheses only; none tested.
  **Decisions (user, 2026-11-16):** late-season stakes = worth a pre-registered test once nfl-v1 exists, with a
  standings-based "games left vs playoff position" measure instead of the record proxy, judged on later seasons, not
  these. **Registered 2026-11-23 as H-STAKES** (model-tests.md §9): Out (GB ≥ games left − 2 to the last seed and division
  leader) vs Alive, last 6 weeks; Stage 1 on 1978–98 spreadspoke closes at 2.13 SE (user's choice: clean earlier seasons,
  ~550 games), Stage 2 = same sign on 2026–28 at the Monday line. Approved as written 2026-11-23. **Stage 1 FAILED the
  same day:** Out teams +0.41 ± 0.60 vs the close (n = 462, opposite sign; covered 53.9%) → dropped, no variants. Division games and head-to-head: parked (not steady by era; head-to-head repeats college Test 4). Resting
  starters: covered by T-QB.
- **Year-rollover watch list (noted 2026-11-16):**
  1. `cfb/model.py backtest()` defaults to `last_season=2025`. **Never backtest a season that has live predictions
     under the same model version** (2026 for v5): `save_predictions` upserts on (game_id, model_version) and would
     overwrite the real pre-game record with replays. Planned guard: don't overwrite rows where `is_backtest` is false.
     **Guard built 2026-11-18** (Claude-typed at the user's request): `model.save_predictions` upsert has
     `WHERE predictions.is_backtest OR NOT EXCLUDED.is_backtest`, like `nfl_model` already did; tested (backtest save on a
     live row: 0 rows changed). Still don't do it on purpose: the replay simply isn't saved for those games.
     **Weather fetch (same day):** `weather.fetch_hourly` retries connection errors / 429 / 5xx after 3, 10, 30 s and
     pauses 0.5 s between stadiums (Nov 17–18 lost 4 and 9 of ~68 stadiums to connection resets).
  2. `cfb/coaches.py load_coach_changes(last_season=2025)`: each August, once CFBD fills last season's `/coaches`,
     run it with the new `last_season` (replaces hand-entered 'manual' rows only where source is 'cfbd').
  4. **NBA, each October:** add the new season's opening Monday to `espn.NBA_WEEK1_MONDAY` (else no NBA games are
     stored: `schedule_week` returns None).
  5. **College basketball, each early November:** add the season's first Monday to `espn.CBB_WEEK1_MONDAY` and recheck
     `espn.CBB_CONFERENCES` against ESPN's core API (else no cbb games are stored / conferences are wrong). Then run the
     `season_schedule` job once (or wait for Monday) so the whole season is listed; its message says when a week-1
     Monday is missing (NBA too).
  6. **College Football Playoff, each December after selection Sunday:** fill `main.py CFP_SLOTS[season]` (the seven
     games after the first round, in bracket order: ESPN id, round, bowl, kickoff UTC, and each side = a bye seed's name or
     the ESPN id of the game whose winner plays there). ESPN's scoreboard lists them all with "TBD" teams; check which
     quarterfinals feed which semifinal. Real games replace the placeholders on their own.
  3. NFL daily refresh is done (`nfl_daily_update`, 5:30 AM MT). Still to do each August: check the first NFL
     snapshot and nflverse load for the new season.

- **Remote access: LIVE since 2026-11-14** at `https://www.lokistoboggan.com` (moved from `cfb.` on 2026-11-17; site renamed "Sports Predictor", then "Loki's Toboggan" on 2026-11-30) (Cloudflare Tunnel, `cloudflared` service
  in compose, pinned 2026.10.7, token `CLOUDFLARE_TUNNEL_TOKEN` in `.env`; Access app "CFB", team `sr-one`, email
  allow-list, one-time PIN). Lesson: the tunnel first went live with NO Access policy attached (pages and
  `POST /api/overrides` open for a few minutes; no writes happened). After any Cloudflare change, check unauthenticated
  `curl` on `/`, `/docs` and a POST: expect a redirect to a login (Access's or ours), never a 200.
- **App login: LIVE since 2026-11-14** (user's choice over Access-only: friends get accounts in the app).
  - Tables `users`, `sessions`, `login_attempts` (017). `cfb/auth.py`: argon2id password hashes, session token =
    `secrets.token_urlsafe(32)` in an HttpOnly SameSite=Lax cookie `session` (Secure when `X-Forwarded-Proto: https`),
    only its sha256 stored, 30 days; rate limit 5 fails/username and 20/IP per 15 min; same message + dummy hash for
    unknown users; `change_password` logs out other devices.
  - `cfb/web/main.py`: `require_login` middleware (fails closed: every path except `/login` and `/static/` needs a
    session; HTMX gets 401 + `HX-Redirect`; temporary passwords forced to `/account/password`); every POST must have a
    matching `Origin` (CSRF); `safe_next` blocks open redirects; `client_ip` trusts `CF-Connecting-IP` only from the
    Docker network (172.16/12); `/docs`/`/openapi.json` disabled; overrides POSTs admin-only (`require_admin`).
    Never add `--forwarded-allow-ips='*'` to uvicorn.
  - Accounts: `docker compose exec app python -m cfb.users add|reset|list|disable|enable <name> [--admin]`; the user runs
    `add`/`reset` themselves so temporary passwords never appear in chat. LAN logins required too (no IP exceptions).
  - Tested 2026-11-14 (18 LAN checks + real login through the tunnel, real public IP logged).
  - **Cloudflare Access app "CFB" deleted 2026-11-14**; the app login is the only gate. Verified over the internet:
    every page 303 → `/login` (incl. `/docs`), HTMX 401 + `HX-Redirect`, POST without Origin 403 / without session 401,
    forged cookie rejected, `next_url=https://…` → `/`, cookie `Secure` over HTTPS, real visitor IP logged (Cloudflare
    itself 403s a client-sent `CF-Connecting-IP`).
  - **HTTP → HTTPS is done in the app** (first lines of `require_login`: `X-Forwarded-Proto: http` + `CF-Connecting-IP`
    → 301 to the same URL on https). Cloudflare's "Always Use HTTPS" was switched on twice on 2026-11-14 but never took
    effect (cause unknown); the app redirect works regardless. LAN `http://192.168.0.223:8000` (devGray; was .81 on the VM) is unaffected.
    HSTS not enabled yet (hard to undo; consider after a few weeks on HTTPS).
  - Typing rule exceptions (one-off, user's request 2026-11-14): Claude typed step 4f and the rest of step 4 in
    `main.py`. The rule itself is unchanged.
- **Remote access (user request 2026-11-11):** reach the app from anywhere, not just LAN/Tailscale.
  - Domain on Cloudflare + **Cloudflare Tunnel**: a `cloudflared` container in compose connects
    *outbound* to Cloudflare and forwards to `http://app:8000` on the Docker network. No inbound
    ports opened on the router, the LAN-IP port binding can stay, Postgres stays unpublished.
  - **Login / users:** recommended first layer is **Cloudflare Access** (Zero Trust, free tier,
    email one-time code or Google login, allow-list of emails) in front of the whole site, so no
    request reaches the app unauthenticated. Add app-level accounts only if per-user features are
    wanted (e.g. personal bet log, per-user overrides): `users` table, argon2/bcrypt password
    hashes, secure session cookies, login page; never roll our own crypto.
  - Tunnel token goes in `.env` (never committed). Ask the user before creating anything on Cloudflare.
- **Coach-change adjustment:** adopted as v5, see the Model section. The live season needs hand entries in
  `coach_changes`. **Entry form built 2026-12-07** (user typed `COACH_CHANGES_SQL`, `COACH_GAMES_SQL`, `CoachChangeAdd`,
  `POST /api/admin/coach-changes` and `/{id}/remove`; Claude fixed them when checking and keyed the panel): Overrides
  (college) "Head-coach changes" panel lists the season's rows; admins pick team + last game under the old coach
  (changed_at = that kickoff + 1 day), names, note; one per team-season (409 otherwise, a removed row can be re-entered);
  Remove = status 'rejected' (kept, so the detector won't re-flag). (`weeks_played` was fixed in v3, commit
  70f6be1: a week counts once its last game kicks off.)
- **Bet log / "Bets taken" (user idea 5, 2026-11-18):** each logged-in user records bets they actually placed
  (game, spread/total/moneyline, side, line, price, book, stake), graded from `games`, with a "My bets" page (record,
  units, ROI) vs pick_log's hypothetical best price. Largest of the 2026-11-18 ideas: new table (user_id, game_id, ...),
  POST endpoint (login + Origin check, a user edits only their own rows), grading view, page. Button on the predictions
  page (it already has the line, price and book to prefill). **Decisions (user, 2026-11-18):** built before the admin
  page; private by default with a per-user opt-in to share the record; stakes in dollars plus a per-user unit size
  (shows $ and units); spread, total and moneyline (no parlays/props). Bets can be logged after kickoff (flagged as
  such on the page); removing a bet is soft (`removed_at`) and only before kickoff. Migration `023_bets.sql`.
  **Built 2026-11-18:** `023_bets.sql` (applied live; `bets`, `users.unit_size/share_bets`, view `bet_results`),
  `main.py` `BetIn`/`add_bet`/`remove_bet`/`bets_page` (`/bets?user=`)/`save_bet_settings` (user-typed), `bets.html`,
  `bet_button`/`bet_dialog` macros + `static/bet-form.js` on both predictions pages (no button on final games; book
  prefilled only if bettable). Not yet tested in a real browser at the time of writing.
  **Results page "Bets placed" (2026-11-18; Claude typed the Python at the user's request, rule unchanged):**
  `RESULTS_BETTORS_SQL` (record per user) + `RESULTS_BETS_SQL` (last 21 days), per league tab; shows the viewer's own
  bets and those of users with `share_bets` (user's choice: opt-in kept); notes never shown. `money`/`bet_text` macros
  moved to `_macros.html`.
- **Admin settings page (user idea, 2026-11-18):** admin-only page (`require_admin` + Origin check) to change
  settings without editing code. Likely a `settings` table (key, value, updated_by, updated_at) read by the app and
  the worker at each run, plus a change log. Candidates: odds snapshot times, poll interval, leagues on/off, the
  bettable-book list, reminder dates, and user management (add / reset / disable, now the `cfb.users` CLI; a
  temporary password shown once to the admin on screen is fine). Keep pre-registered rules (tier thresholds,
  bet-time rule, model version) read-only or logged loudly: changing them mid-season changes what `pick_log`
  records, and the 2027 record must be frozen.
  **Decisions (user, 2026-11-18):** first version has all four parts: user management, a read-only status panel,
  editable schedules (worker re-reads settings and reschedules), the bettable-books list. Pick rules (PLAY_GAP,
  TOTAL_GAP, MOVE_MIN) are **editable with a change log** (user's choice over read-only); every change is logged
  (who, when, old → new, reason) and shown on the Results page. Model version stays code (it names the code that
  made a prediction, not a setting). Build order: 1 `024_settings.sql` (`settings`, `settings_log`) + `cfb/settings.py`
  (defaults, get, set with log) → 2 users → 3 status → 4 books → 5 pick rules → 6 schedules.
  Done 2026-11-18: step 1 (024 applied live; `cfb/settings.py`), step 2a–c (`cfb/users.py` returns/raises `UserError`,
  last-active-admin rule, `make-admin`/`remove-admin` commands; Claude typed 2c at the user's request, rule unchanged).
  Step 2d (`/admin`, `/api/admin/users`, `/api/admin/users/change`; not on your own account) and step 3 (025 applied:
  `job_runs`, `api_quota`; `cfb/status.py` `job_run()` / `record_quota()`; worker jobs and cfbd/odds record into them;
  `admin_status()` + status panel) done 2026-11-18, worker restarted 11:58 AM.
  **Found 2026-11-18:** `last_daily_ok` lives in memory, so a worker restart before 7:30 AM makes `daily_retry` re-run
  the whole update (4 CFBD calls wasted that morning, 626 → 622). **Fixed the same day** (Claude typed it at the
  user's request, rule unchanged): `status.ran_ok_today(job)` reads `job_runs` (today in `TZ`), `daily_retry` uses it,
  `last_daily_ok` removed. A skipped (off-season) run counts as OK, so it isn't retried.
  Step 4 done 2026-11-18: `/api/admin/settings/books` (user-typed), editor on `/admin`, bet form reads the setting
  (`bet_dialog(bettable_books)`). **Open for step 5:** picks' "best number/price" (`market_now` best_*, `pick_log`)
  comes from EVERY book in the feed (Bovada included), not only the bettable ones, contrary to the "Bettable open"
  rule above. Restricting it changes what `pick_log` records: decide as a logged pick-rule change.
  **Decided (user, 2026-11-18): keep all books.** Picks stay priced at the best number/price anywhere in the feed
  (on 805 picks to Nov 18, 56% came from non-bettable books: LowVig 237, BetRivers 122, Bovada 58, BetUS 30, BetOnline 5),
  so Results units/ROI are the best-anywhere record, optimistic for real betting. The Nov 17 "bettable books only"
  rule does NOT apply to pick prices; the bettable list drives the bet form only. Real ROI = the bets log.
  Step 5 decisions: thresholds editable with a reason; backtest rates (`PICK_RATES_SQL`, `NFL_PICK_RATES_SQL`) are
  recomputed with the current thresholds. Step 5a done 2026-11-18 (user typed the start; Claude finished it at the
  user's request, rule unchanged): `make_pick(g, rules)`, constants removed, callers read `app_settings.get_all()`
  once; old vs new make_pick identical on all 95 upcoming picks at the defaults.
  Step 5b done 2026-11-18 (Claude typed it at the user's request, rule unchanged): `PICK_RATES_SQL` /
  `NFL_PICK_RATES_SQL` take `%(play_gap)s` `%(move_min)s` `%(total_gap)s` (identical rates at the defaults);
  `POST /api/admin/settings/rules` (`RulesIn`, reason ≥ 5 chars, logs only changed keys, rounds to 0.1); editor on
  `/admin`; predictions legends and the NFL page's own tier check follow `rules`. The 5+ "Check news"/dark-row cut
  is display only, not a setting. Step 5c done the same day (Claude-typed at the user's request): `RULE_CHANGES_SQL`
  (settings_log for `RULE_KEYS`, newest first) → "Pick rules" section on Results (rules now + every change: when,
  from → to, reason, by). Step 5 complete.
  **Step 6 done 2026-11-18 (Claude typed it at the user's request, rule unchanged):** `cfb/schedule.py` (format
  `{"days": "daily"|"mon".."sun", "time": "HH:MM"}` per job, defaults = the old six schedules in check() order,
  `check`, `trigger`, `describe`, `warnings` (no Mon 6:00–Tue 6:00 snapshot = no NFL Early pick; no Sunday-afternoon
  snapshot; a snapshot within 3 h before / 30 min after a morning update), `monthly_credits` (defaults ≈ 189/500).
  Settings `odds_schedule` (in `RULE_KEYS`: reason, Results log), `job_schedule`, `poll_fast_seconds`,
  `poll_slow_seconds`; `get`/`get_all` return deep copies; `set_value` asks for a reason only on a real change.
  Worker builds jobs `<name>_<i>` from the settings and re-reads them every 5 min (`reload_schedule`); a bad setting
  keeps the running jobs. Old vs new triggers: identical run times over 4 weeks (156). League on/off: not now (user).
- **UI ideas (user, 2026-11-18; 2–4 done the same day on both predictions pages: sort in
  `static/predictions-sort.js`, `lean_badge` macro, rate label "52% in backtest (W–L)"):**
  1. *Results page updates more often.* `pick_results` is a plain view, but college final scores reach `games` only
     at the 5 AM CFBD refresh. Fix at 0 CFBD calls: the ESPN poller writes college finals into `games` when
     `status.type.completed` is true (as it already does for NFL); CFBD's 5 AM load still overwrites them.
     **Built 2026-11-18** (`espn.save_final_scores`, worker restarted ~8:30 AM); first live check = that night's games.
  2. *Sort options on predictions:* kickoff (default), spread pick, O/U pick, by team. Client-side JS on the
     table, no backend. "Confidence" = tier (Play > Caution > Pass), then gap; label it honestly: bigger gaps are not
     more reliable (5+ gaps went 41% at the close in 2026).
  3. *Clearer rate label* than "50% · 1,032 games", e.g. "Backtest 516–516 (50%)". Template only.
  4. *W/L on every finished game,* incl. Pass games and games before pick tracking: grade our lean (side of the
     market we were on) and show it apart from real picks (e.g. "lean ✓"), so it isn't read as the bet record.
     Template only (`provisional_outcome` macro exists).
- **sportsdataverse play-by-play (verified 2026-11-12):** free ESPN-derived parquet files per season
  (2016–26, ~50 MB each; `EPA`, `wp_before`, `fumble_lost`; `game_id` = ESPN id = games.espn_id). Needs
  `pyarrow`. Would allow fumble-luck and win-probability garbage-time adjustments, or replacing
  /stats/game/advanced. A different EPA model from CFBD's: don't mix them in one metric.
- **The Odds API team totals:** `team_totals` only via /events/{id}/odds, 1 credit per game per market
  (~60 per snapshot); no history to backtest. Skipped for now.
- **Weather** (see Model section) and **overrides page** (step 6), coordinator table.
- **Backtest page version picker: built 2026-12-07** (user typed `BACKTEST_VERSIONS_SQL` + the `backtest_page` part,
  Claude keyed the template): `/backtest?league=&version=` (default / unknown = live model; college v1–v5, NFL nfl-v1–v3)
  and an "All versions side by side" table (one `backtest_summary('all')` row per version, 2020 out). NBA unchanged.

## Backtest (how the model is judged)

- Walk-forward only: a week-W prediction uses data from before week W plus priors. No lookahead.
- Store model spread/total, opening and closing lines, final score per game.
- Report: model MAE vs. closing-line MAE (spread and total); cover rate at 3+ and 5+ point
  disagreements; closing line value (did the line move toward the model between open and close).
- Report results honestly; matching the market is the realistic first goal.
- **Statistics to quote with every result:** n, SE = sqrt(p(1-p)/n), 95% interval ±1.96 SE. Per season
  n≈400–450 3+ picks (±4.7); pooled 2021–25 n≈2,150 (±2.1). Telling 53.4% from 52.4%: ±1 pt at 95% needs
  ≈9,600 picks (≈22 seasons); 80% power to detect it needs ≈19,600 (≈45 seasons). Opening lines exist only
  2021+ (DraftKings 2023+, ESPN Bet 2023–25, Bovada); 2018–20 have close only, so every "at open" figure is
  2021–25. "Best open" = at most 3 books (1 in 2021–22), no prices.
- **Bettable books (user, 2026-11-17):** MyBookie (main), DraftKings, FanDuel, BetMGM, Caesars, Fanatics (ex-PointsBet).
  In our feed: mybookieag, draftkings, fanduel, betmgm. Caesars/Fanatics are in the Odds API us region but not returned.
  Every other book (Bovada, LowVig, BetOnline, BetUS, BetRivers) is a reference line only.
- **Bettable open** = best number among the bettable books in the first snapshot at bet time (019 rule: 8+ h after both
  teams' previous kickoff, 4+ books). Live decisions, tiers, ROI and stopping rule 5C use it. History has no bettable
  open (CFBD's DraftKings open is a lookahead), so 2021–25 research keeps the Bovada open, labelled "reference open".
- **Prices, vig, ROI:** bettable books only (vig 4.3–4.8%; break-even at the median bettable price 52.4–52.6%).
- **Pass bar per plan:** one-sided Bonferroni, 5% family: 1 test 1.645 SE, 3: 2.13, 5: 2.33, 10: 2.58; each plan states
  its count and bar before running. Already-registered tests keep their bars.
- **Paid data:** pre-registered before buying (tests, rules, bars, exact pulls and credits); nothing else run on it first.
  These rules apply to tests registered after 2026-11-17; Holdout 5A, Test B, Holdout T, Test L are unchanged.
  Odds API purchase decision (2026-11-17): not now; keep collecting free snapshots.
- **CLV is direction only.** On 3+ picks the line moves +0.6 pts toward us vs a 6.3-pt average gap
  (~10% of the gap); that's how 2026 shows 64.8% CLV with 50% ATS at open. Report CLV in points too.
  Rule A's "CLV not down >1.0" means 1.0 percentage point of CLV %.
- **Slope metric (2026-11-13):** regress (result − line) on (our line − line) over all games. v5: +0.104 ± 0.048
  at open (2021–25, n=4,256), +0.015 ± 0.037 at close (2018–25). Paired Δslope (same games, 2,000-game bootstrap)
  has SE ≈ 0.008–0.009 for one feature. Open/close sanity check holds: on v5's 3+-at-open picks, 52.40% at
  open vs 50.74% at close (gap 1.67) ≈ CLV 0.614 pts × 2.5–3.3% per pt. **Rule B (slope main test) approved
  2026-11-13 for all tests from Test 6 on**; adoption policy (edge vs accuracy), pre-registrations A–C and
  combined-test candidates: all in `docs/model-tests.md`. Under Rule A, v5 vs v4 passes (4 of 5 seasons); T4 coach career fails Rule A but has
  Δslope +0.026 ± 0.009 (hypothesis for the 2026 holdout, not a reversal).
- **Holdouts and multiple testing (2026-11-12):** ~25 variants tried. The tier rule and Rounds 2–4 looked
  at 2026, so 2026 is used up for those; v4's own 2026 record is roughly clean. Clean from here: pick_log
  since 2026-11-12 and the 2027 season with the model frozen at kickoff. **Write the acceptance rule before
  every test** and don't loosen it after seeing results.
- **Outside review (2026-11-12), 0-call findings:** P(cover) from N(gap, σ) is wrong for us (σ of our miss
  16.3 vs market 15.5; actual cover 48–55% at every gap size, a naive σ=15 model says 59–77%). Key numbers:
  3 = 9.4%, 7 = 7.9% of margins (value half-points there when line shopping). Gaps still 3+ at close won
  50.3% in 2021–25 (−4.0% ROI at −110; the earlier −2.9% was the 2018–25 rate, 50.8%): bet early. Bowls
  53.6% (n=97), not worse; CFP 46% (n=13). Home-field drift real (2024–26 ≈ −1.1/season) but already tested
  3 ways, rejected. Fumble luck impossible from CFBD advanced stats.
- **Test 1 (pre-registered, 2026-11-12), one-shot holdout on 2026 games through Nov 9:** weeknight (Mon–Thu ET)
  games with MAC/Sun Belt/C-USA, 3+ at open: discovery 2021–25 74-44 (62.7% ± 8.7), holdout 2026 11-9
  (55.0% ± 21.8, n=20) → **kept as a hypothesis**: tag and track, no model change. Don't quote the pooled
  61.6%: discovery games can't confirm their own finding. FCS opponent: 2021–25 131-95, 2026 37-45
  (45.1%) → **rejected**. 2026 is now used up for both questions.
- **Test 2 (pre-registered, 2026-11-12), rejected:** weight last season's games per team by returning
  production (× max(0.1, 1 + k·z), z = mean of both teams' standardized returning PPA; k=0.25, 0.5, 0.5 + QB
  passing-PPA term), baseline v5, 2021–25. Weeks 0–5 miss moved ≤0.006 (12.995 → 12.994–13.001), ATS 3+ open
  52.43 → 52.29/52.51/52.40%, not lower in only 2 of 5 seasons each, CLV +0.2–0.3. Last season's games carry too
  little weight (0.25, gone by week 6) and returning production is already a feature, so this path can't move
  early-season accuracy. **Test 3 (shrink toward each team's prior) was not run**: its precondition (a weeks
  0–5 gain in Test 2) failed. Don't retry either without new information. Script: scratch `test2_returning.py`.
- **Test 4 (pre-registered, 2026-11-13), rejected: coach / matchup history.** Residual = team's actual margin −
  v5's predicted margin (v5 walk-forward 2018–25, 2020 excluded); correction = shrunk mean of prior-season residuals.
  Rule: pooled ATS 3+ at open 2021–25 up, ≥ baseline in 4 of 5 seasons, CLV not down >1, MAE not worse.
  (C) coach career, K=100: ATS 52.40 → 52.86% (n=2,079, ±2.1) but by season +0.7/−0.9/−0.4/+0.4/+2.3 (3 of 5) → fails;
  CLV 61.1 → 61.8, spread miss 12.77 → 12.70, better in all 5 seasons (K=50/200 similar). Accuracy gain is consistent,
  betting gain isn't. (H) team vs same opponent, K=5: 52.43%, 2 of 5 seasons, CLV −1.7, miss worse. (CC) coach vs
  coach, K=5: 51.93%. 2026 not looked at for this question (possible one-shot holdout for C if pre-registered).
  Script: scratch `coach_test.py` (session 2026-11-13).
- **Test 5 (pre-registered, 2026-11-13), rejected: fumble-recovery luck** from sportsdataverse play-by-play
  (scrimmage fumbles; off_luck = 0.5·fumbles − lost, def_luck = opp lost − 0.5·opp fumbles, season-to-date means as
  points-model features `off_fumluck`/`oppdef_fumluck`). Same rule as Test 4. ATS 3+ open 52.43 → 52.25% (n≈2,170),
  ≥ baseline in 1 of 5 seasons, CLV 61.2 → 60.8, spread miss 12.83 = 12.83. Coefficients tiny and wrong-signed
  (+0.9 / −0.2 pts per fumble/game; feature SD 0.24). PBP covers 96–100% of our FBS games, but fumble counts in
  2021–23 are ~25% lower than other seasons (ESPN text parsing), so 2021 is noisy. pyarrow is in requirements.txt;
  read only the needed columns (files have 506 columns; 4 GB VM). Script: scratch `fumble_test.py`.
- **Test 6 (pre-registered, Rule B, 2026-11-13): combined weak features.** v5 + coach career (T4 residual, K=100,
  now a learned feature) + Round 4 drive metrics; points model Ridge(α=1) on standardized features; this
  reproduces stored v5 (mean |diff| 0.004 pts).
  - (A) **Passed:** Δslope at open +0.044 ± 0.021 (2.1 SE), ATS 3+ open 52.41 → 53.38% (n=2,132), CLV pts
    0.615 → 0.610, spread miss 12.826 → 12.737.
  - (B) Leave-one-out: coach career carries it (+0.038 ± 0.019); the drive metrics add nothing.
  - (C) Selection on 2021–23 → v5 + coach career, confirmed once on 2024–25: 1.80 SE vs a 1.96 bar → **failed**.
  - **User decision (2026-11-13): not adopted; wait for the 2026 holdout**, amended to v5 + coach career as a learned
    feature (model-tests.md section 5A). Rule B was approved after T4's slope was known, and the candidates were
    picked from the same data, so A is biased upward.
  - **Dec 7 queue RUN 2026-12-07** (each once, `research/dec7/*-2026-12-07.log`, all recorded in model-tests.md):
    **5A CONSISTENT** (Δslope +0.44 SE; coach career NOT in v6, tracked in 2027; v6-cc rule registered 2026-12-07, bar 2.54);
    **C-CENS Stage 1 SUPPORTED** (overs 304–241, 55.8%, z +2.70 vs 2.54 → Stage 2 paper at bet time in 2027, never bet);
    H-G5, H-OVER, H-LATE-OVER, H-AVAIL not supported (dropped, no variants); T-TOP fail (don't retry); NFL T-SPOT and
    T-CPOE fail. H-P4LEAN not supported, neutral-pace Stage A FAIL (total MAE better pooled, 2 of 5 seasons; plan-2027 §10.2;
    `PACE_IN_V6_ALL` stays False). NFL carry-over plan of 3 (registered and run the same day): N-TOP fail, N-COACH fail (nflverse coach columns are
    stale in 2024–25 and miss CAR 2019: hand-corrected in the script; nfl-v3 shows no bias after NFL firings), N-LUCK not
    supported. **v6-cc registered and approved 2026-12-07** (model-tests "v6-cc": Part 1 = adoption, ΔMAE ≥ 1 SE + three no-harm
    checks at −1 SE in 2027; Part 2 = the family slot, result slope at the Bovada open pooled 2027–29 per §11.4; LinearRegression
    like v6). **v6-cc built 2026-12-07** (user typed it, Claude fixed it when checking): `model.VERSION_FEATURES["v6-cc"]`
    (v6 + `COACH_FEATURES`, LinearRegression), `paper.POINTS_VERSIONS` + `ROW_BUILDERS` (`all_features.add_coach_columns`,
    0.6 s) = daily 05:00 paper row; `report_2027.cc_report` (`python -m cfb.report_2027 cc 2027 interim` / `cc 2027-2029
    final`; refuses seasons before 2027). Dry run on 41 upcoming games (no results): mean |spread diff| vs v6 1.38, corr
    0.95. **C-CENS Stage 2 built 2026-12-07** (Claude keyed it at the user's request): `report_2027.censoring()` prints the
    sign-check verdict; inputs are stored data, nothing to record daily. Nothing from the Dec 7 list is open.
    **2027 season plan: `docs/plan-2027.md`** (DRAFT 2026-11-18): frozen `v6` = v5 + T1 + T-OCDC (+ coach career if 5A
    Confirmed), one no-harm check in August, paper models v6-ht4 / v6-ht2b / v5, betting rules, judged items, open decisions.
    Amended 2026-11-16, before any 2026 result: graded at the **Bovada open**, mixed open reported beside it.
  - **Audit 2026-11-16 (`docs/audit-2026-11-16.md`):** CFBD `spreadOpen` differs by book. Bovada = true Sunday-evening
    opener; DraftKings (and partly ESPN Bet) = lookahead line from before the previous week's games (v5 "wins" 55.4%
    against it: an artifact). From now on "the open" = Bovada `spread_open` with Bovada's close for CLV: v5 2021–25
    1,097–997 (52.39%), slope +0.113 ± 0.048, CLV 0.56 pts. Drop "best open". New tests need 2.24 paired SE.
    Done 2026-11-16: view `018_bovada_open.sql` (adds `open_book_close`), Bovada filter in `UPCOMING_SQL`,
    `PREDICTIONS_SQL`, `OPEN_RESULTS_SQL` (Claude typed these three at the user's request, rule unchanged), "Best #" removed.
    5A bar raised to 2.24. Approved tests A, B, C, F: model-tests.md section 8. Also done (Claude-typed, same exception): `PICK_RATES_SQL`
    grades Play/Pass at the Bovada open (Caution and totals at the close; `graded_at` column), and `019_pick_bet_time.sql`
    makes `pick_results` "first" the pick at bet time (4+ books, 8+ h after both teams' previous kickoff).
    Tests run 2026-11-16 (scratch `test_cf.py`): **C per-metric shrinkage rejected** (Δslope −0.36 SE, MAE worse all 5
    seasons, CLV −3.5 SE); **F DraftKings lookahead supported** (slope +0.175 ± 0.063 at the DK open 2023–25, Bovada open
    moved +0.73 pts toward us): track lookahead picks in 2027, don't bet on it alone. A and B wait for Dec 6–7.
    Reminders: this line, a project memory, and a notice on the predictions page from Dec 7.
    **Test L run 2026-11-18 (edge plan Step 2): supported.** The open overreacts to last week's luck (actual − deserved
    margin): line-move slope −0.0112 ± 0.0032 (−3.5 SE), all 5 seasons; result slope −0.020 ± 0.026; not inside v5.
    Small (~0.4 pts top vs bottom third). Tracked in 2027 as a bet-selection input, no betting on it alone.
  - Live use of the drive metrics would also cost 1 CFBD call/day (`/drives`); coach career needs none.
  - Script: scratch `t6.py`, plan `combined_test_plan.md`.
- **Test 7 (pre-registered, 2026-11-13), rejected: weather for totals.** Open-Meteo historical-forecast archive
  2021–25 (947 requests incl. a gap refetch; 98% coverage), observed ERA5 for training, judged at the close.
  Total slope Δ +0.014 ± 0.015 (0.97 SE), O/U 3+ close 50.0%, total miss 12.965 vs 12.971. Weather stays a
  page flag only.
- **Round 1 plan (docs/model-plan-2026-11-17.md), run 2026-11-17, Rule C at 1.96:** Step 1 sanity passed (v1→v5 slopes
  rise together, rho +1.00) → Rule C is the main test. **T1 full matchup rows PASSED** (Δ line-move +0.0084 ± 0.0031,
  2.7 SE, all 5 seasons; MAE 12.826 → 12.803; SD 13.65 → 14.52; weeks 0–4 calibration 0.943 → 0.912): candidate for
  the frozen 2027 record (not live). **T4 cached-stats batch FAILED** (line-move −1.5 SE; slope left at the close
  +4.0 SE); no more backtest variants, kept only as a pre-registered 2027 hypothesis (model-tests.md §4, H-T4).
  Dropped: T2(a), T3 (= Test 3), T6 (= Test D). Round 2 candidates: T2(b) state-space, T5 (special teams;
  WP garbage time), each under the accuracy rule.
  **T5a special teams REJECTED (2026-11-18, model-tests.md §10):** spread MAE 12.826 → 12.812 (4 of 5 seasons) but
  CLV points −0.029 ± 0.012 (−2.4 SE, bar −2) and line-move slope −3.2 SE: priced-in information. Don't retry.
  **T-OCDC PASSED the accuracy rule (2026-11-18, model-tests.md §10), small:** offseason new OC / DC from Wikipedia
  infoboxes (`off_coach`, `def_coach`, co-coordinator fields; all 1,437 FBS team-seasons 2015–25; change = no name in
  common with last season's field, amended by the user before running), as `pr_new_oc` + `oppr_new_dc` faded like
  `new_coach`. Spread MAE 12.826 → 12.820 (4 of 5), weeks 0–4 12.900 → 12.883, totals better 5 of 5, betting checks flat.
  Accuracy only. **CFBD has no coordinator data** (head coaches only, checked against the spec 2026-11-18).
  **User decision (2026-11-18): T-OCDC goes into the frozen 2027 model candidate** (v5 + T1 + T-OCDC, + coach career if
  5A confirms), checked together for no harm before the freeze; data from table `coordinators`.
  **T5b REJECTED (2026-11-18):** six metrics rebuilt from sportsdataverse play-by-play with OUR market-free WP cut
  (their `wp_before` uses the betting spread, so it can't be used: market leak). Spread MAE 12.826 → 12.876, worse in
  all 5 seasons; CLV points −2.5 SE. CFBD's metrics are better; don't retry WP garbage time or the sdv EPA model.
  **T2(b) state-space (Kalman) ratings REJECTED on betting checks (2026-11-18), but the biggest accuracy gain yet:**
  spread MAE 12.826 → 12.732 (5 of 5 seasons), totals 12.969 → 12.895, weeks 0–4 12.900 → 12.757, late-season
  calibration 1.064 → 0.982, all 7 metrics predicted better one step ahead; but ATS 3+ at open 52.41 → 50.92% (−1.5 pp,
  bar −1.0) and CLV % −1.6 pp, with 17% fewer 3+ gaps (agrees with the market more). No variants. Round 2 complete.
  **Pre-registered as 2027 hypothesis H-T2b (user, 2026-11-18; model-tests.md after H-T4):** frozen params, paper only,
  judged once after the 2027 regular season on MAE + Δ result slope at open + Δ line-move slope (≥ −1 SE each).
  **Outside review 2026-11-18 (`docs/plan-2026-11-18.md`):** diagnostics D-CLV (CLV % 61.2 = moved-only vs 52.6 = all
  picks; 14% of 3+ picks don't move), D-TOT (**totals line-move slope at the open +0.111, +9 SE**, every season; nothing
  left at the close), D-EARLY (v5 + T1 0.85–0.87 in weeks 3–9), D-SEL, D-ML (no opening moneylines; nothing at the close).
  Accuracy rule now uses continuous no-harm checks (new registrations). H-AVG and H-TOT registered for 2027. Bar 2.24 for
  4 tests: **B1-spreads supported** (+4.8 SE; college B1 is a weak benchmark), **B1-totals supported** (+8.7 SE); TOT-1
  dropped. **B1-spreads supports the spread signal but is a weak benchmark** (college B1 is less accurate than the
  opener, 13.8 vs 12.3 MAE, and the line moves away from it): **the bet-time-median → last-median line move in 2027 is the
  real opener-noise check** (plan-2027.md). Result version: spreads a +0.115 ± 0.050 (2.3 SE) with B1 in; **totals a
  +0.050 ± 0.062 (consistent with 0 and with the ~0.105 the line move implies: can't tell them apart), while B1-total's own gap predicts total results +0.31 ± 0.07 (4.5 SE, all 5
  seasons)** → registered H-TOT-B1 (2027, paper, bar 1.96). Moneylines (`h2h`) added to the odds snapshots 2026-11-18
  (Claude typed it at the user's request): 3 credits per league per snapshot, ≈ 283 a month in season (of 500).
  **EARLY-1 rejected** (calibration error +3.7 SE better, but line-move −1.3 SE and CLV points −2.1 SE: shrinking lines
  shrinks the disagreements the market follows). **SEL-v0 failed** (Δr +0.025 ± 0.037; nothing ranks line moves within 3+
  gaps out of sample). All 4 judged tests of the plan are done; calibration stays a reported item for the August check.
  **B1-total beats the close (information, leak-free):** (result − close) on (B1-total − close) +0.198 ± 0.062 (3.2 SE),
  with season-week fixed effects +0.173 ± 0.065 (2.7 SE); 2021 and 2024 carry it, 2022 = 0. B1-total is fit on earlier
  closing totals only (no scores); leakage audit on all 4,160 games clean. Small at the close (implied 51.3% on 3+ gaps,
  below break-even). H-TOT-B1 unchanged. **No new tests on 2021–25 until Dec 7** (user).
  **2027 build #1 (2026-11-18, Claude typed `029_bettable_grading.sql` at the user's request, rule unchanged):** view
  `pick_results_bettable` grades pick_results' first/last picks at the best bettable number then price in the snapshot
  each pick was made from (books fixed in the view). Dry run: so far 8–9 graded Plays, units nearly equal; one example
  +9 anywhere vs +7.5 bettable. Totals "agree" tag (our total and B1-total same side) registered, reported only.
  Results page: "At the books you can bet" section (`BETTABLE_SUMMARY_SQL`, Early/Late by tier, best-anywhere units
  beside). **Build #2 (2026-11-18, Claude typed it at the user's request, rule unchanged):** `cfb/model.py` has v6 =
  v5 + `MATCH_FEATURES` (T1) + `COORDINATOR_FEATURES` (T-OCDC, from table `coordinators`), chosen per version through
  `VERSION_FEATURES`; `train`, `backtest`, `predict_upcoming` take `version`; `MODEL_VERSION` stays "v5" until the freeze.
  Equivalence (read-only): all 15,182 rows match the research stack (max diff 7e-14), v5 via the app code vs stored v5
  0.0025, v6 app vs research stack 0.0000 on 6,727 games. `cfb/freeze_check.py`: the August no-harm check (plan-2027
  2.2) with the fixed fallback order; **not run** (it is the August gate; no tests on 2021–25 before Dec 7). Coach career
  is a stub (`COACH_CAREER = False`) until 5A is decided and built.
  **Build #3 (2026-11-18, Claude typed it at the user's request, rule unchanged):** paper models in their own table
  `paper_predictions` (030), NOT `predictions` (the pages fall back to any version's prediction, and the 2027 tests
  grade paper models at bet time, so every morning's row is kept). `cfb/paper.py` (versions, save, `health`, `check`,
  `metrics_text`), `cfb/benchmark.py` (B1, matches research exactly). `model.build_rows` is built once in
  `daily_update` and shared; paper models run after the live prediction (jobs `paper_models`, `paper_check`, shown on
  /admin), so a paper failure can't touch v5. `/metrics` (Prometheus): only with `METRICS_TOKEN` in `.env`, bearer
  token, refused through Cloudflare. First run 2026-11-19 05:05: v6 131, b1-total 129, check OK; h2h confirmed (3
  credits per league call). **v6-ht4 / v6-ht2b built 2026-11-19 (Claude typed them at the user's request, rule
  unchanged):** `cfb/paper_features.py` (`add_t4_columns`: 8 cached advanced stats rated like v5; `state_space_rows`:
  Kalman ratings at the frozen `STATE_PARAMS`, filter from 2016, T1 columns rebuilt), `paper.ROW_BUILDERS`,
  `model.VERSION_FEATURES` entries; checked against the research scripts column for column.
  **Builds #5 / #6 (2026-11-19, Claude typed them at the user's request, rule unchanged):** `cfb/report_2027.py`
  (read-only report: median line moves, totals agree tag, Test 1 weeknight, Test L's X, DK lookahead; dry run on 2026 OK,
  B1 at bet time empty until B1's first full week); weeks 3–9 "≈ effective" gap note on the predictions page, keyed to v6.
  **Challengers registered 2026-11-19 (user; plan-2027 §8, model-tests "2027 college family"):** college family of 6
  judged items at **2.39** (H-T4, H-TOT, H-TOT-B1, v6-pts; H-T2b / H-AVG need ΔMAE ≥ 1 SE); v6-noT1, EARLY-1, v5
  reported; v6-hl3 dropped. NFL: N-TOT-B1 (2027) and nfl-v3-wk (2027–28) at 1.96, nfl-v2 reported. Overrides apply to no
  model in comparisons; the champion's raw line is saved daily in `paper_predictions` (college built; NFL runner in the
  spring). Built the same day (Claude-typed at the user's request): `v6-noT1`, `v6-pts` version switches. NFL D-TOT (info):
  +0.124 ± 0.020 (6.3 SE, 2023–25). C-HIST not pursued (only 2014–15 usable, ~19 CFBD calls, can't resolve v6 vs v5).
  **NFL paper runner + N-TOT-B1 code built 2026-11-19 (Claude-typed at the user's request):** `nfl_model.VERSION_FEATURES`
  (nfl-v3, nfl-v2), `season_rows_through`, `upcoming_predictions`; `paper.run_nfl` after `nfl_daily_update` (jobs
  `paper_models_nfl`, `paper_check_nfl`); `benchmark.nfl_predictions`; `report_2027.nfl_tot_b1`. `/metrics` gauges now
  carry a `league` label (`sports_in_season{league=…}`). **nfl-v3-wk built 2026-11-25** (Claude-typed at the user's
  request, rule unchanged): centred ratings × centred progress (`nfl_model.WEEK_FEATURES`), paper version; plan-2027 §8.5.
  **nflverse EPA re-release (found 2026-11-25):** nflverse republished play-by-play 2001–2026 on 2026-11-25 with a changed
  EPA model (vs the DB's 2016–25: EPA r 0.995, +0.01; explosiveness −0.2, r ≈ 0.94; play counts identical). The 2026
  file was already on the new model, so live nfl-v3 has been trained on old-model 2016–25 stats and fed new-model 2026
  stats (≈ −0.7 pts per team, ≈ −1.4 on NFL totals; spreads mostly cancel). **Reloaded 2016–2025 the same evening**
  (user ran `python -m cfb.nflverse 2016-2025`): on the 108 upcoming games nfl-v3's total +1.15 (+0.49 to +1.61), spread
  mean |change| 0.38 (max 1.23), spread SD 5.92 → 5.70. Stored nfl-v3/v2/v1 backtest rows stay as the old-data record. 1999–2000 files were NOT yet
  republished (still 2025 files, old scale): **Stage 1 of nfl-v3-wk / nfl-v3-ss waits until they are**, so all
  1999–2025 seasons share one EPA model. Rebuild: `research/nflhist/hist.py` (in-memory, patches the five DB readers; run
  in the worker: `cat hist.py <script>.py | docker compose exec -T worker python -`). Replay vs a fresh run on the reloaded
  DB, 2017–25: mean |diff| 0.0072 (bar 0.01), max 0.11: passed.
- **Literature review + challengers (2026-11-26/27, `docs/literature.md`, plan-2027 §9; user approved and registered
  2026-11-27, model-tests.md):** 16 college / 23 NFL / 6 method entries (most abstract-only; the NFL literature since 2015
  is thin, mostly theses). Judged: **C-CENS** (Arscott 2023, read in full: over when censoring biasTotals > 1.00; Stage 1
  once on 2018–25 CFBD closes after Dec 7), **C-WX** (forecast gusts ≥ 25 / rain ≥ 0.1 → total move after bet time),
  **N-WX** (NFL wind ≥ 15 / gusts ≥ 25 / rain → Monday → close total move). Reported: C-G5ATS, C-HOLD, reversal check
  (Moskowitz: ~half of an NFL open → close move reverses; line move, bet-time result and reversal stay separate
  scorecards). **Bars: college family 2.54 (9 slots incl. v6-cc), NFL family 2.24 (4), every judged item re-registered.**
  NFL forecasts before the Monday 6 AM bet time built the same day (user typed it): `espn.fetch_scoreboard(week,
  season_type)`, `nfl_venues.sync_venues(days)` links next week's games, `weather.NFL_DAYS_AHEAD = 9`. First check:
  Nov 30 5:30 AM run. Collect next: the final AP poll in January (1 CFBD call).
  **TV networks: collecting since 2026-11-27** (user typed it): `035_game_broadcasts.sql` (game, market, network,
  first_seen, last_seen; `first_seen` = known since), `espn.broadcast_list` / `save_broadcasts`, called last in `poll()` in
  its own try (a broadcast error never costs the scores). Current week only, both leagues.
  **nflverse schedule columns (2026-11-27, user typed it):** `036_nfl_schedule_info.sql` (game, as_of = Mountain load day,
  div_game, rest days, roof (NULL = retractable, not decided), surface, observed temp/wind (hindsight), stadium_id);
  `nflverse.save_schedule_info` runs inside `load_seasons` right after `load_games`. Backfills are stamped with the load day.
  **`report_2027.py` measures for the 2026-11-27 registrations (user typed 1–3; Claude typed the C-CENS block at the user's
  request, rule unchanged):** `bet_time_lines` / `best_bet` / `grade` (any side at the bettable number and price; match
  `pick_results_bettable` on all 2026 picks), `weather_totals` (C-WX / N-WX, week-cluster bootstrap `cluster_diff`),
  `reversal` (both leagues), `censoring` (C-CENS at bet time; `bias_totals` matches the paper). `scipy` added to
  requirements.txt (was only a scikit-learn dependency).
  `g5ats` (C-G5ATS: user typed `last_game_ats`, Claude typed the rest at the user's request; Notre Dame and ACC / Big Ten /
  Big 12 / SEC out, CFBD close = mean of providers) and the `nfl_tot_b1` bar label 1.96 → 2.24. **`leans` (H-LEAN, Claude typed it
  at the user's request):** Early / Late at the bettable number with best-anywhere beside, Late split into flipped / same side
  (Early also Pass) / same side (Early Play or Caution) / no Early lean; reproduces the registration's 2026 figures exactly
  (Nov 12–24: Early 44–47 −6.44, Late 50–38 +8.20, flipped 14–6, same side with Early Pass 32–27). Left: C-HOLD (January).
- **Hypotheses noted 2026-11-13 (untested):** (1) 2026 3+ at close 44.4% ± 5.3 may reflect more injury news at the
  close (Big Ten availability reports 4/week from 2026; SEC 2024+, ACC/B12 2025+); test 0-call by conference games
  with reports vs without, difference-in-differences across each conference's first report season.
  (2) Totals bias +2.08 (2026) ≈ +2.04 (2023); the market was also low (+1.07, +1.28). No new test.

## Build order

1. Docker (official apt repo, user in `docker` group), confirm Tailscale, git init,
   scaffold compose / `.env.example` / schema. **Check in with the user.**
2. Ingestion worker + backfill (ask how many seasons; check `/info` first). **Check in.**
3. Live-score poller + scores page (useful right away, independent of the model).
4. Ratings + points model → predictions page.
5. Walk-forward backtest + report.
6. Priors, overrides, scheduling polish.

## Decisions (2026-11-10)

- Live-score source: ESPN's public, undocumented scoreboard JSON (free, has possession
  and timeouts). It can change without notice, so parse it defensively and keep the
  parsing in one module. Map ESPN team IDs to CFBD team IDs in a lookup table.
- Scope: FBS games only (including FBS vs. FCS matchups).
- Web port: bind to the server's LAN IP (`WEB_BIND` in `.env`), never `0.0.0.0`. The IP should be reserved in the
  router's DHCP or set as a static address.
- **Server (moved 2026-11-28):** the stack runs on **devGray** (bare-metal Toshiba laptop, Debian 13, `dev-user`,
  static LAN `192.168.0.223` in `/etc/network/interfaces`, Tailscale `devgray`; lid switch ignored, sleep targets
  masked; Docker DNS 1.1.1.1/8.8.8.8, logs 10m × 3). Until then it ran on the VM **fb-line** (`fb-user`, 192.168.0.81).
  fb-line stays up as the backup host: cron 03:30 `scripts/pull-backups.sh` pulls devGray's nightly dumps to
  `~/devgray-backups` (Proxmox-backed). The VM's stack is stopped (not removed); its `cfb_pgdata` holds the data as of
  2026-11-28 07:52 MT, a fallback only. Move: `pg_dump -Fc` → fresh devGray db → DROP/CREATE `football` →
  `pg_restore --no-owner`; all 31 tables' row counts matched. Claude Code runs on devGray from 2026-11-28 (memory
  copied from fb-line). The nightly pull needs fb-line running: while it's off, devGray's dumps exist only on devGray.
- Display time zone: Mountain (`TZ=America/Denver`) by default; each user can pick a US zone since 2026-12-02 (`users.time_zone`).

- NFL may be added later. Design every table, query and page to be league-aware:
  `league` column (`'cfb'`/`'nfl'`) on teams and games; our own identity `id` primary keys,
  with source ids (`cfbd_id`, `espn_id`) as columns unique per league (ESPN reuses ids
  across leagues). Likely NFL sources: ESPN (live), nflverse (stats/EPA). Don't hard-code
  cfb-only assumptions (e.g. FBS/FCS logic) outside cfb-specific modules.

- Backfill: seasons 2016–2025 plus current 2026 (~14 calls/season, ~155 total). Flag 2020
  (COVID) so the backtest can exclude it. Test each endpoint on one season first.
- Scheduling (times editable on /admin since 2026-11-18; these are the defaults): the worker runs `daily_update()` at 5 AM Mountain (refresh current season's
  `/games`, `/stats/game/advanced`, `/lines` = 3 calls, then the latest week's passing box scores
  via `refresh_recent_qbs` = 1 call, then `predict_upcoming`, then `/drives` = 1 call since 2026-12-01; ~5 calls/day), skipped when no
  games are within 3 days back / 10 days ahead. **Each August, backfill the new season once by
  hand** (`python -m cfb.backfill <year>` then `python -m cfb.load <year>`, ~11 calls).
- Every CFBD response is stored raw in `api_responses` before parsing; check it before any
  call. `/info` itself costs a call.
- **Results page speed (2026-11-22):** `031_games_week_index.sql` (Claude typed and applied it at the user's request,
  rule unchanged): index `games (league, season, week, season_type, start_time)` for the "week's first kickoff" lookup
  in `pick_results`; Results queries 9.1 s → 1.9 s. Indexes on (home_id/away_id, start_time) were tried and were slower (with `season` and after 034 they help: 058).
  Remaining cost if needed: `pick_results_bettable` computes every model version before filtering (~0.8 s), and the
  page reads `pick_results` 6 times.
  **2026-11-23: back to 22 s** (CPU-bound; RAM fine, DB 107 MB): Postgres folded `bet_time` into the join, running the
  college previous-kickoff lookup twice per `pick_log` row instead of once per game, growing daily.
  `034_pick_results_speed.sql` (Claude typed and applied it at the user's request, rule unchanged) = 022 with
  `bet_time AS MATERIALIZED`; same rows (0 differ), view 2.8 s → 0.3 s, college Results queries 22 s → 3.0 s, NFL 5.8 → 2.4 s.
- **Drives / time of possession (2026-12-01; user typed 041, 042 and `cfb/drives.py`, Claude fixed them when checking):**
  table `drives` (041, one row per CFBD drive, raw values, key `(game_id, source_id)`: `driveNumber` repeats in 2025);
  `cfb/drives.py load_drives(year, refresh=False)` from cached `/drives?year=` (whole season incl. postseason; 2016–25
  loaded at 0 calls, 2026 refreshed 2026-12-01 = 1 call). Worker job `drives` (`worker.drives_job`, user-typed) runs
  after a successful `daily_update`, before the paper models, own try / job_runs row; already OK today = reload the
  stored copy (0 calls); shown on /admin. CFBD's `scoring` = ANYONE scored
  (pick-sixes too): use the score columns. CFBD drive times are wrong in places (`elapsed` 0 in 2019–20, whole-minute
  junk in parts of 2021–22, 0:00 placeholder clocks in 2025): view `drive_times` (042) builds a clock and an elapsed
  version per drive and keeps, per game, the one adding up closer to 60 min; `time_ok` = 55–65 min (97.6% of FBS games;
  spot checks vs ESPN within 0–2 min per team, slightly low). View `team_game_drives`: per team-game possession /
  defense time, three-and-outs (punt after ≤ 3 plays), giveaways / takeaways, start field position (no OT), opponent
  short fields (start at/inside our 50), points off giveaways (defensive return + opponent's next drive); whole game,
  ~0.5–0.9 s. Not a model input. 2017–20 look (2026-12-01): no per-play fatigue (EPA allowed z 0.5), but the defending
  team's prior possession share predicts points allowed (−0.96 pts per SD, z −3.8, all 4 seasons) → **T-TOP pre-registered**
  (model-tests.md; approved 2026-12-01 with k = 3 shrink; NOT run; Dec 7 queue after H-AVAIL).
- Schema changes: new numbered files in `db/init/` (runs only on a fresh volume), applied by
  hand to the live DB with `docker compose exec -T db psql -U fb-user -d football < file`.
  Never suggest `down -v` once real data is loaded. DB user is `fb-user`, DB is `football`.
- **Review 2026-11-29 (`docs/review-2026-11-29.md`; agent team stats / leakage / market / pipeline) and the user's
  decisions the same day (model-tests §11). Claude typed all of it at the user's request (rule unchanged):**
  - Test B → tag only.
  - 5A uses every confirmed 2026 `coach_changes` row (8).
  - 5C: CLV = bet-time median → last median; "continue" judged on pooled seasons.
  - H-T4 / H-TOT-B1 / C-WX judged over 2027–29 with an interim look.
  - t(G−1) critical values for week-clustered tests.
  - The family error statement is corrected to ~15–27%.
  - T-OCDC: coordinator-flag count with the action fixed in advance (more than 3% differ → drop T-OCDC).
  - Code:
    - `037_market_now_latest_snapshot.sql` (only books in the league's last snapshot before kickoff; logged as
      `market_now_rule`, `settings.LOGGED_RULES`).
    - `038_pick_log_predicted_at.sql` (`record_picks` returns (saved, stale), `STALE_HOURS` 20).
    - `cfb/alerts.py` (ntfy: `NTFY_URL` in `.env`; a push on every failed job_run, plus job `alert_digest` 07:45).
      **Phone setup: `docs/phone-alerts.md`** (user's phone subscribed 2026-12-02). Gotcha: the app's Default server is
      `https://ntfy.sh` only, NOT the `.env` URL (that gives a 404); topic = the part after `ntfy.sh/`; a mistyped topic
      subscribes silently to an empty channel. Never print the topic in chat (it is the only access control).
    - Worker:
      - `cfbd_fetch` is its own job; a retry reloads stored responses and won't fetch under 40 calls left.
      - NFL predicts before injuries and weather, with job `nfl_retry` at 05:45.
      - `snapshot_catch_up` makes up a missed odds snapshot within 6 h (2 attempts, 30-credit floor).
      - Unmatched Odds API events go in the run message.
    - `./backups` is mounted read-only into the worker.
  - Results "At the books you can bet" divider fixed (`.five-col`).
  - Same day, at the user's request:
    - **Results, college "All weeks":** the record tables count the regular season (conference title games
      and Army–Navy are `regular`) plus the CFP. Bowls get their own "Bowls · Play" row in By tier and in "At
      the books you can bet" (`BOWL_GAME_IDS_SQL`). `039_games_notes.sql`: `games.notes` (CFBD notes, stored by
      `load_games`) and generated `games.is_cfp` (postseason + notes ~* playoff / CFP; all 44 CFP games 2016–25,
      only the two 2016 semis have blank notes). A single week, the recent-picks list, bets and the NFL
      are unchanged. **5C amended (model-tests §11.9, same day): bowls count in no 5C clause; title games and
      the CFP do.** Backtest 2018–25: bowls' miss vs close +0.90 (regular week 6+ +0.46), open → close move 2.87 vs 1.29,
      3+ at close 47.3% (n = 131).
    - **`cfbd.get`** retries 502/503/504 and timeouts after 30 s and 2 min (CFBD 5xx at 5 AM on Nov 28 and 29).
    - **Alerts:** first failures of jobs with a retry (`alerts.RETRIED_JOBS`) push at normal priority. The digest
      lists a failure the retry fixed as "recovered", not a problem.
