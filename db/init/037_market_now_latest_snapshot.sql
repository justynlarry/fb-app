-- market_now: only books present in the league's last snapshot before kickoff (2026-11-29, review finding 3).
-- Claude typed this at the user's request (CLAUDE.md typing rule unchanged).
--
-- Before (015): each book's most recent pre-kickoff line from ANY earlier snapshot.  The Odds API returns only the
-- books listing a game right now, so a book that pulled a game (QB news, say) kept its old number in the median, in
-- best_*, and in `books`, which feeds the 4+-book bet-time gate in pick_results.
-- Now: for each game, the last snapshot taken for its league before kickoff; only the books in that snapshot count.
-- A game missing from that snapshot (every book pulled it) gets no row, so no pick, instead of an old line.
-- After kickoff this is the close, as before.
--
-- This changes what pick_log records from the next snapshot on: a logged pick-rule change (the settings_log row
-- 'market_now_rule' at the end of this file, shown on the Results page with the pick rules).  Checked on 2026-11-29 before
-- applying: 4 of 253 games differ (3 lose their row, 1 drops one book); 22 ms (015's version: 30 ms).
-- Same columns as 015, so CREATE OR REPLACE keeps cfb/picks.py and cfb/web/main.py working.

CREATE OR REPLACE VIEW market_now AS
WITH league_snaps AS MATERIALIZED (  -- every snapshot time, per league
    SELECT DISTINCT g.league, s.fetched_at
    FROM odds_snapshots s
    JOIN games g ON g.id = s.game_id
),
game_snap AS MATERIALIZED (         -- each game's league snapshot: the last one before its kickoff
    SELECT g.id AS game_id, max(ls.fetched_at) AS snap
    FROM games g
    JOIN league_snaps ls ON ls.league = g.league AND ls.fetched_at < g.start_time
    WHERE g.id IN (SELECT DISTINCT game_id FROM odds_snapshots)
    GROUP BY g.id
),
latest AS (                         -- the books that listed the game in that snapshot
    SELECT s.game_id, s.book, s.spread, s.home_price, s.away_price, s.total, s.over_price, s.under_price
    FROM odds_snapshots s
    JOIN game_snap gs ON gs.game_id = s.game_id AND s.fetched_at = gs.snap
),
books_now AS (          -- the middle of all books
    SELECT game_id,
        percentile_cont(0.5) WITHIN GROUP (ORDER BY spread) AS spread,
        percentile_cont(0.5) WITHIN GROUP (ORDER BY total) AS total,
        count(*) AS books
    FROM latest
    GROUP BY game_id
),
best_home AS (          -- best for a home bettor: most points, then best price
    SELECT DISTINCT ON (game_id) game_id, book, spread, home_price AS price
    FROM latest WHERE spread IS NOT NULL
    ORDER BY game_id, spread DESC, home_price DESC
),
best_away AS (          -- best for an away bettor: lowest home number, then best price
    SELECT DISTINCT ON (game_id) game_id, book, spread, away_price AS price
    FROM latest WHERE spread IS NOT NULL
    ORDER BY game_id, spread ASC, away_price DESC
),
best_over AS (          -- best over: lowest total
    SELECT DISTINCT ON (game_id) game_id, book, total, over_price AS price
    FROM latest WHERE total IS NOT NULL
    ORDER BY game_id, total ASC, over_price DESC
),
best_under AS (     -- best under: highest total
    SELECT DISTINCT ON (game_id) game_id, book, total, under_price AS price
    FROM latest WHERE total IS NOT NULL
    ORDER BY game_id, total DESC, under_price DESC
)
SELECT bn.game_id,
       bn.books,
       bn.spread,
       bn.total,
       bh.book AS best_home_book,  bh.spread AS best_home_spread, bh.price AS best_home_price,
       ba.book AS best_away_book,  ba.spread AS best_away_spread, ba.price AS best_away_price,
       bo.book AS best_over_book,  bo.total AS best_over_total,   bo.price AS best_over_price,
       bu.book AS best_under_book, bu.total AS best_under_total,  bu.price AS best_under_price
FROM books_now bn
LEFT JOIN best_home bh ON bh.game_id = bn.game_id
LEFT JOIN best_away ba ON ba.game_id = bn.game_id
LEFT JOIN best_over bo ON bo.game_id = bn.game_id
LEFT JOIN best_under bu ON bu.game_id = bn.game_id;

-- The logged rule change (shown on the Results page change log with the pick rules)
INSERT INTO settings_log (key, old_value, new_value, reason, changed_by)
VALUES ('market_now_rule',
        '"each book''s latest pre-kickoff line from any snapshot"',
        '"only books in the league''s last snapshot before kickoff"',
        'Review 2026-11-29 finding 3: books that pulled a game kept stale lines in the median, best number and the 4+-book bet-time gate. Decided by the user 2026-11-29, before the Dec 7 runs (which grade at the Bovada open from lines, not pick_log).',
        (SELECT min(id) FROM users WHERE is_admin));   -- the admin who decided it
