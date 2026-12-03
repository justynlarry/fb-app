-- nba-v1 paper leans graded at the 6 AM bet time ('first') and at the last line before tip-off ('last')
-- (2026-12-03). Built on view 055. Our number is the same in both rows (the paper number made before 6 AM).
-- Spreads are HOME numbers (-7 = home favored): we lean home when our number is below the line.
-- Units risk 1 at ESPN's price for our side (-110 when ESPN shows none). Paper only, no real bets.
CREATE VIEW nba_pick_results AS
WITH b AS (            -- only games with a paper number: the ANY(ARRAY(...)) filter lets view 055 skip
    SELECT p.*, g.week     -- the other ~23,000 NBA games (400 ms -> 1 ms)
    FROM nba_paper_bet_time p
    JOIN games g ON g.id = p.game_id
    WHERE p.game_id = ANY(ARRAY(SELECT DISTINCT game_id FROM paper_predictions WHERE model_version = 'nba-v1'))
),
lines AS (
    SELECT b.game_id, b.season, b.week, b.start_time, 'first' AS taken,
           b.our_spread, b.our_total,
           b.bet_spread AS line, b.home_spread_price AS home_price, b.away_spread_price AS away_price,
           b.bet_total AS total_line, b.over_price, b.under_price,
           b.home_points, b.away_points, b.completed
    FROM b
    UNION ALL
    SELECT b.game_id, b.season, b.week, b.start_time, 'last',
           b.our_spread, b.our_total,
           cl.home_spread, cl.home_spread_price, cl.away_spread_price,
           cl.total, cl.over_price, cl.under_price,
           b.home_points, b.away_points, b.completed
    FROM b
    LEFT JOIN LATERAL (     -- the last line before tip-off
        SELECT e.* FROM espn_lines e
        WHERE e.game_id = b.game_id AND e.seen_at < b.start_time AND e.home_spread IS NOT NULL
        ORDER BY e.seen_at DESC LIMIT 1
    ) cl ON true
),
sides AS (
    SELECT l.*,
           CASE WHEN l.our_spread < l.line THEN 'home'
                WHEN l.our_spread > l.line THEN 'away' END AS side,
           abs(l.line - l.our_spread) AS gap,
           CASE WHEN l.our_total > l.total_line THEN 'over'
                WHEN l.our_total < l.total_line THEN 'under' END AS total_side,
           abs(l.our_total - l.total_line) AS total_gap
    FROM lines l
),
graded AS (
    SELECT s.*,
           CASE WHEN s.side = 'home' THEN s.home_price ELSE s.away_price END AS price,
           CASE WHEN s.total_side = 'over' THEN s.over_price ELSE s.under_price END AS total_price,
           CASE WHEN s.completed AND s.side IS NOT NULL
                THEN grade_bet('spread', s.side, s.line, s.home_points, s.away_points) END AS spread_outcome,
           CASE WHEN s.completed AND s.total_side IS NOT NULL
                THEN grade_bet('total', s.total_side, s.total_line, s.home_points, s.away_points) END AS total_outcome
    FROM sides s
)
SELECT g.*,
       CASE g.spread_outcome WHEN 'win' THEN decimal_odds(COALESCE(g.price, -110)) - 1
                             WHEN 'loss' THEN -1 WHEN 'push' THEN 0 END AS spread_units,
       CASE g.total_outcome WHEN 'win' THEN decimal_odds(COALESCE(g.total_price, -110)) - 1
                            WHEN 'loss' THEN -1 WHEN 'push' THEN 0 END AS total_units
FROM graded g;
