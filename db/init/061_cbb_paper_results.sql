-- Men's college basketball paper record (2026-12-04; model-tests.md section 15, phase 3). Paper only, no real bets.
-- Copies of 055 (nba_paper_bet_time) and 057 (nba_pick_results) for cbb-v1, all season types (conference
-- tournaments and the NCAA tournament included). Bet time = 06:00 MT on game day, the NBA rule (user, 2026-12-04):
-- ESPN's line showing at 06:00, else the first line after it (line_posted_late; most college lines are posted later).
-- Our number = the latest cbb-v1 paper_predictions row made before 06:00 (the 04:50 cbb_daily job).
-- Spreads are HOME numbers (-7 = home favored). Units risk 1 at ESPN's price (-110 when ESPN shows none).

CREATE VIEW cbb_paper_bet_time AS
WITH g AS (
    SELECT g.id AS game_id, g.season, g.start_time, g.home_id, g.away_id, g.home_points, g.away_points, g.completed,
           ((g.start_time AT TIME ZONE 'America/Denver')::date + time '06:00') AT TIME ZONE 'America/Denver' AS bet_time
    FROM games g
    WHERE g.league = 'cbb'
)
SELECT g.game_id, g.season, g.start_time, g.bet_time, g.home_id, g.away_id,
       ours.spread AS our_spread, ours.total AS our_total, ours.created_at AS predicted_at,
       bet.provider, bet.seen_at AS line_seen_at, (bet.seen_at > g.bet_time) AS line_posted_late,
       bet.home_spread AS bet_spread, bet.home_spread_price, bet.away_spread_price,
       bet.total AS bet_total, bet.over_price, bet.under_price,
       cl.home_spread AS close_spread, cl.total AS close_total,
       g.home_points, g.away_points, g.completed
FROM g
JOIN LATERAL (
    SELECT p.spread, p.total, p.created_at
    FROM paper_predictions p
    WHERE p.game_id = g.game_id AND p.model_version = 'cbb-v1' AND p.created_at < g.bet_time
    ORDER BY p.created_at DESC LIMIT 1
) ours ON true
LEFT JOIN LATERAL (
    SELECT e.* FROM (
        (SELECT e1.* FROM espn_lines e1
         WHERE e1.game_id = g.game_id AND e1.seen_at <= g.bet_time AND e1.home_spread IS NOT NULL
         ORDER BY e1.seen_at DESC LIMIT 1)
        UNION ALL
        (SELECT e2.* FROM espn_lines e2
         WHERE e2.game_id = g.game_id AND e2.seen_at > g.bet_time AND e2.seen_at < g.start_time
           AND e2.home_spread IS NOT NULL
         ORDER BY e2.seen_at LIMIT 1)
    ) e
    ORDER BY (e.seen_at > g.bet_time), e.seen_at DESC LIMIT 1
) bet ON true
LEFT JOIN LATERAL (
    SELECT e3.home_spread, e3.total FROM espn_lines e3
    WHERE e3.game_id = g.game_id AND e3.seen_at < g.start_time AND e3.home_spread IS NOT NULL
    ORDER BY e3.seen_at DESC LIMIT 1
) cl ON true;

CREATE VIEW cbb_pick_results AS
WITH b AS (            -- only games with a paper number: the ANY(ARRAY(...)) filter lets view 055 skip
    SELECT p.*, g.week     -- the other ~110,000 college games
    FROM cbb_paper_bet_time p
    JOIN games g ON g.id = p.game_id
    WHERE p.game_id = ANY(ARRAY(SELECT DISTINCT game_id FROM paper_predictions WHERE model_version = 'cbb-v1'))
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
