-- Drive times repaired.  CFBD's elapsed is wrong in some seasons (0 in 2019-20, whole-minute
-- nonsense in parts of 2021-22) and its clocks are wrong in others (0:00 placeholders in 2025).
-- Each drive gets two versions; each game keeps the one whose drives add up closer to 60 minutes.
-- time_ok = that total is 55-65 minutes (97.6% of FBS games 2016-26, measured 2026-12-01).

CREATE VIEW drive_times AS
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
games_pick AS (
    SELECT game_id,
        sum(by_clock_s)   AS clock_total,
        sum(by_elapsed_s) AS elapsed_total
    FROM versions
    GROUP BY game_id
)
SELECT
    v.id,
    v.game_id,
    v.drive_number,
    v.offense_id,
    v.defense_id,
    v.start_period,
    v.plays,
    v.start_yards_to_goal,
    v.result,
    v.scoring,
    v.start_offense_score,
    v.start_defense_score,
    v.end_offense_score,
    v.end_defense_score,
    v.is_garbage,
    CASE WHEN abs(p.elapsed_total - 3600) <= abs(p.clock_total - 3600)
         THEN v.by_elapsed_s ELSE v.by_clock_s END AS drive_s,
    least(abs(p.elapsed_total - 3600), abs(p.clock_total - 3600)) <= 300 AS time_ok
FROM versions v
JOIN games_pick p ON p.game_id = v.game_id;

-- One row per team per game, from drive_times.  Whole game (garbage time included);
-- possession_s / defense_s are trustworthy only where time_ok.

CREATE VIEW team_game_drives AS
WITH d AS (
    SELECT dt.*,
        dt.result IN ('INT', 'INT TD', 'INT RETURN TOUCH', 'FUMBLE', 'FUMBLE TD', 'FUMBLE RETURN TD') AS giveaway,
        dt.plays <= 3 AND dt.result LIKE '%PUNT%' AS three_and_out,
        dt.end_defense_score - dt.start_defense_score AS defense_pts,
        lead(dt.offense_id) OVER w AS next_offense_id,
        lead(dt.end_offense_score - dt.start_offense_score) OVER w AS next_offense_pts
    FROM drive_times dt
    WINDOW w AS (PARTITION BY dt.game_id ORDER BY dt.drive_number)
),
sides AS (
    SELECT DISTINCT game_id, offense_id AS team_id, defense_id AS opponent_id FROM drives
)
SELECT
    s.game_id,
    s.team_id,
    s.opponent_id,
    bool_and(d.time_ok) AS time_ok,
    count(*) FILTER (WHERE d.offense_id = s.team_id) AS drives,
    sum(d.drive_s) FILTER (WHERE d.offense_id = s.team_id) AS possession_s,
    sum(d.drive_s) FILTER (WHERE d.offense_id = s.opponent_id) AS defense_s,
    count(*) FILTER (WHERE d.offense_id = s.team_id AND d.three_and_out) AS three_and_outs,
    count(*) FILTER (WHERE d.offense_id = s.opponent_id AND d.three_and_out) AS forced_three_and_outs,
    count(*) FILTER (WHERE d.offense_id = s.team_id AND d.giveaway) AS giveaways,
    count(*) FILTER (WHERE d.offense_id = s.opponent_id AND d.giveaway) AS takeaways,
    round(avg(d.start_yards_to_goal)
        FILTER (WHERE d.offense_id = s.team_id AND d.start_period < 5), 1) AS avg_start_ytg,
    round(avg(d.start_yards_to_goal)
        FILTER (WHERE d.offense_id = s.opponent_id AND d.start_period < 5), 1) AS opp_avg_start_ytg,
    count(*) FILTER (WHERE d.offense_id = s.opponent_id AND d.start_period < 5
                     AND d.start_yards_to_goal <= 50) AS opp_short_fields,
    coalesce(sum(d.defense_pts
                 + CASE WHEN d.next_offense_id = s.opponent_id THEN coalesce(d.next_offense_pts, 0) ELSE 0 END)
        FILTER (WHERE d.offense_id = s.team_id AND d.giveaway), 0) AS points_off_giveaways
FROM sides s
JOIN d ON d.game_id = s.game_id
GROUP BY s.game_id, s.team_id, s.opponent_id;
