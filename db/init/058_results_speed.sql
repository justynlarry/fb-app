-- Results page speed (058, 2026-12-03): college Results took 8 s.
-- (1) pick_results' bet time looks up each team's previous kickoff this season; these indexes let it read one
--     row per team instead of scanning games (view 0.35 s -> 0.025 s, same rows).
-- (2) pick_results_bettable: best_spread / best_total read the pick's side from `lines` instead of joining the
--     picks again (the planner guessed 1 row and compared every pick with every line). Same grades; ties between
--     books with the same number and price now go to the first book alphabetically (it was arbitrary).
CREATE INDEX games_home_season_start_idx ON games (home_id, season, start_time);
CREATE INDEX games_away_season_start_idx ON games (away_id, season, start_time);

CREATE OR REPLACE VIEW pick_results_bettable AS
WITH bettable (book) AS (
    VALUES ('mybookieag'), ('draftkings'), ('fanduel'), ('betmgm'), ('williamhill_us'), ('fanatics')
),
pick_snapshot AS (      -- the snapshot each pick was made from
    SELECT r.*,
           (SELECT max(s.fetched_at)
            FROM odds_snapshots s
            WHERE s.game_id = r.game_id
              AND s.fetched_at <= r.recorded_at
           ) AS snapshot_at
    FROM pick_results r
),
lines AS (              -- the bettable books' lines in that snapshot
    SELECT ps.game_id, ps.model_version, ps.taken, s.book, s.spread, s.home_price, s.away_price,
           s.total, s.over_price, s.under_price, ps.side, ps.total_side
    FROM pick_snapshot ps
    JOIN odds_snapshots s ON s.game_id = ps.game_id AND s.fetched_at = ps.snapshot_at
    JOIN bettable b ON b.book = s.book
),
best_spread AS (        -- best for our side: most points for a home bettor, fewest for an away bettor, then best price
    SELECT DISTINCT ON (l.game_id, l.model_version, l.taken)
           l.game_id, l.model_version, l.taken,
           l.book AS b_book, l.spread AS b_spread,
           CASE WHEN l.side = 'home' THEN l.home_price ELSE l.away_price END AS b_price
    FROM lines l
    WHERE l.side IS NOT NULL AND l.spread IS NOT NULL
    ORDER BY l.game_id, l.model_version, l.taken,
             CASE WHEN l.side = 'home' THEN l.spread ELSE -l.spread END DESC,
             CASE WHEN l.side = 'home' THEN l.home_price ELSE l.away_price END DESC, l.book
),
best_total AS (         -- best for an over: lowest total; for an under: highest total; then best price
    SELECT DISTINCT ON (l.game_id, l.model_version, l.taken)
           l.game_id, l.model_version, l.taken,
           l.book AS b_total_book, l.total AS b_total,
           CASE WHEN l.total_side = 'over' THEN l.over_price ELSE l.under_price END AS b_total_price
    FROM lines l
    WHERE l.total_side IS NOT NULL AND l.total IS NOT NULL
    ORDER BY l.game_id, l.model_version, l.taken,
             CASE WHEN l.total_side = 'over' THEN -l.total ELSE l.total END DESC,
             CASE WHEN l.total_side = 'over' THEN l.over_price ELSE l.under_price END DESC, l.book
),
graded AS (
    SELECT ps.game_id, ps.model_version, ps.taken, ps.recorded_at, ps.snapshot_at, ps.season, ps.week, ps.start_time,
           ps.tier, ps.side, ps.total_side, ps.result, ps.actual_total,
           -- best anywhere, as recorded (for comparison)
           ps.bet_spread, ps.bet_price, ps.bet_book, ps.spread_outcome, ps.spread_units,
           ps.bet_total, ps.total_price, ps.total_book, ps.total_outcome, ps.total_units,
           -- bettable
           bs.b_book, bs.b_spread, bs.b_price,
           CASE
               WHEN ps.result IS NULL OR bs.b_spread IS NULL THEN NULL
               WHEN ps.result = bs.b_spread THEN 'push'
               WHEN ps.side = 'home' AND ps.result < bs.b_spread THEN 'win'
               WHEN ps.side = 'away' AND ps.result > bs.b_spread THEN 'win'
               ELSE 'loss'
           END AS b_spread_outcome,
           bt.b_total_book, bt.b_total, bt.b_total_price,
           CASE
               WHEN ps.actual_total IS NULL OR bt.b_total IS NULL THEN NULL
               WHEN ps.actual_total = bt.b_total THEN 'push'
               WHEN ps.total_side = 'over' AND ps.actual_total > bt.b_total THEN 'win'
               WHEN ps.total_side = 'under' AND ps.actual_total < bt.b_total THEN 'win'
               ELSE 'loss'
           END AS b_total_outcome
    FROM pick_snapshot ps
    LEFT JOIN best_spread bs USING (game_id, model_version, taken)
    LEFT JOIN best_total bt USING (game_id, model_version, taken)
)
SELECT graded.*,
       -- Profit risking 1 unit at the bettable price
       CASE b_spread_outcome
           WHEN 'win' THEN CASE WHEN b_price > 0 THEN b_price / 100.0 ELSE 100.0 / -b_price END
           WHEN 'loss' THEN -1
           WHEN 'push' THEN 0
       END AS b_spread_units,
       CASE b_total_outcome
           WHEN 'win' THEN CASE WHEN b_total_price > 0 THEN b_total_price / 100.0 ELSE 100.0 / -b_total_price END
           WHEN 'loss' THEN -1
           WHEN 'push' THEN 0
       END AS b_total_units
FROM graded;
