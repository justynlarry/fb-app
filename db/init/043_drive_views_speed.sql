-- Same output as 042's drive_times and team_game_drives, rewritten so a filter on game_id reaches the
-- drives index (042 read all ~310k drives for any query: 0.3-0.9 s).  Each step is now used once, the
-- game totals are window sums partitioned by game_id, and every drive is counted from both teams'
-- sides with a LATERAL VALUES instead of a second pass over drives.  Checked 2026-12-01: identical rows,
-- except that "the drive after a giveaway" now breaks ties in drive_number by id (1 junk 2016 game changed).

CREATE OR REPLACE VIEW drive_times AS
WITH clocks AS (
    SELECT d.*,
        CASE
            WHEN d.start_period >= 5 THEN NULL                -- overtime: no game clock
            WHEN d.end_period >= 5 THEN d.start_clock_s       -- ran out the 4th quarter
            ELSE d.start_clock_s + 900 * (d.end_period - d.start_period) - d.end_clock_s
        END AS clock_s
    FROM drives d
),
versions AS (
    SELECT c.*,
        -- clock version: the game clock, else CFBD's elapsed, else 0
        CASE
            WHEN c.clock_s IS NULL THEN 0
            WHEN c.clock_s BETWEEN 0 AND 900 THEN c.clock_s
            WHEN c.elapsed_s BETWEEN 0 AND 900 THEN c.elapsed_s
            ELSE 0
        END AS by_clock_s,
        -- elapsed version: CFBD's elapsed, else the game clock, else 0
        CASE
            WHEN c.clock_s IS NULL THEN 0
            WHEN c.elapsed_s BETWEEN 1 AND 900 THEN c.elapsed_s
            WHEN c.clock_s BETWEEN 1 AND 900 THEN c.clock_s
            ELSE 0
        END AS by_elapsed_s
    FROM clocks c
),
totals AS (
    SELECT v.*,
        sum(v.by_clock_s)   OVER (PARTITION BY v.game_id) AS clock_total,
        sum(v.by_elapsed_s) OVER (PARTITION BY v.game_id) AS elapsed_total
    FROM versions v
)
SELECT
    t.id,
    t.game_id,
    t.drive_number,
    t.offense_id,
    t.defense_id,
    t.start_period,
    t.plays,
    t.start_yards_to_goal,
    t.result,
    t.scoring,
    t.start_offense_score,
    t.start_defense_score,
    t.end_offense_score,
    t.end_defense_score,
    t.is_garbage,
    CASE WHEN abs(t.elapsed_total - 3600) <= abs(t.clock_total - 3600)
         THEN t.by_elapsed_s ELSE t.by_clock_s END AS drive_s,
    least(abs(t.elapsed_total - 3600), abs(t.clock_total - 3600)) <= 300 AS time_ok
FROM totals t;

CREATE OR REPLACE VIEW team_game_drives AS
WITH d AS (
    SELECT dt.*,
        dt.result IN ('INT', 'INT TD', 'INT RETURN TOUCH', 'FUMBLE', 'FUMBLE TD', 'FUMBLE RETURN TD') AS giveaway,
        dt.plays <= 3 AND dt.result LIKE '%PUNT%' AS three_and_out,
        dt.end_defense_score - dt.start_defense_score AS defense_pts,
        lead(dt.offense_id) OVER w AS next_offense_id,
        lead(dt.end_offense_score - dt.start_offense_score) OVER w AS next_offense_pts
    FROM drive_times dt
    WINDOW w AS (PARTITION BY dt.game_id ORDER BY dt.drive_number, dt.id)   -- id breaks CFBD's duplicate drive numbers
),
sides AS (      -- every drive twice: once for the team on offense, once for the team on defense
    SELECT d.*, s.team_id, s.opponent_id, s.on_offense
    FROM d
    CROSS JOIN LATERAL (VALUES (d.offense_id, d.defense_id, true),
                               (d.defense_id, d.offense_id, false)) AS s (team_id, opponent_id, on_offense)
)
SELECT
    game_id,
    team_id,
    opponent_id,
    bool_and(time_ok) AS time_ok,
    count(*) FILTER (WHERE on_offense) AS drives,
    sum(drive_s) FILTER (WHERE on_offense) AS possession_s,
    sum(drive_s) FILTER (WHERE NOT on_offense) AS defense_s,
    count(*) FILTER (WHERE on_offense AND three_and_out) AS three_and_outs,
    count(*) FILTER (WHERE NOT on_offense AND three_and_out) AS forced_three_and_outs,
    count(*) FILTER (WHERE on_offense AND giveaway) AS giveaways,
    count(*) FILTER (WHERE NOT on_offense AND giveaway) AS takeaways,
    round(avg(start_yards_to_goal)
        FILTER (WHERE on_offense AND start_period < 5), 1) AS avg_start_ytg,
    round(avg(start_yards_to_goal)
        FILTER (WHERE NOT on_offense AND start_period < 5), 1) AS opp_avg_start_ytg,
    count(*) FILTER (WHERE NOT on_offense AND start_period < 5
                     AND start_yards_to_goal <= 50) AS opp_short_fields,
    coalesce(sum(defense_pts
                 + CASE WHEN next_offense_id = opponent_id THEN coalesce(next_offense_pts, 0) ELSE 0 END)
        FILTER (WHERE on_offense AND giveaway), 0) AS points_off_giveaways
FROM sides
GROUP BY game_id, team_id, opponent_id
HAVING count(*) FILTER (WHERE on_offense) > 0;     -- as 042: only teams with a drive of their own
