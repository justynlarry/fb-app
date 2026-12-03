-- nba-v1 paper record at the NBA bet time (2026-12-03; model-tests.md 13.6-13.7). Paper only, no real bets.
-- Bet time = 06:00 MT on game day (the Mountain date of tip-off; user's choice 2026-12-03).
-- The line at bet time: espn_lines logs a row only when ESPN's line changes, so the line showing at 06:00 is the last
-- row seen at or before 06:00; if ESPN posted no line until later, the first row after 06:00 (before tip) is used
-- (line_posted_late = true). The close = the last row before tip. Our number = the latest nba-v1 paper_predictions row
-- created before the bet time (made by the 04:40 nba_daily job). One provider (ESPN shows DraftKings).
CREATE VIEW nba_paper_bet_time AS
WITH g AS (
    SELECT g.id AS game_id, g.season, g.start_time, g.home_id, g.away_id, g.home_points, g.away_points, g.completed,
           ((g.start_time AT TIME ZONE 'America/Denver')::date + time '06:00') AT TIME ZONE 'America/Denver' AS bet_time
    FROM games g
    WHERE g.league = 'nba' AND g.season_type = 'regular'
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
    WHERE p.game_id = g.game_id AND p.model_version = 'nba-v1' AND p.created_at < g.bet_time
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
