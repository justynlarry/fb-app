-- Men's college basketball team box scores, one row per team per game (2026-12-04): the inputs for the college
-- basketball ratings (phase 2).  Source: sportsdataverse's ESPN-derived team box files (free, one per season), loaded by
-- `python -m cfb.cbb_history load 2008-2026`.  Basketball metrics never share a column with football's team_game_stats.
-- Possessions are not stored: the model computes FGA - OREB + TOV + 0.475 * FTA from these columns.
CREATE TABLE cbb_team_games (
    game_id      INTEGER  NOT NULL REFERENCES games (id),
    team_id      INTEGER  NOT NULL REFERENCES teams (id),   -- this team's offense
    opponent_id  INTEGER  NOT NULL REFERENCES teams (id),
    is_home      BOOLEAN  NOT NULL,                         -- ESPN's home team (also on neutral courts: see games.neutral_site)
    minutes      SMALLINT NOT NULL,                         -- 40 = regulation, 45 = one overtime, ...
    pts          SMALLINT NOT NULL,
    fgm          SMALLINT NOT NULL,
    fga          SMALLINT NOT NULL,
    fg3m         SMALLINT NOT NULL,
    fg3a         SMALLINT NOT NULL,
    ftm          SMALLINT NOT NULL,
    fta          SMALLINT NOT NULL,
    oreb         SMALLINT NOT NULL,
    dreb         SMALLINT NOT NULL,
    ast          SMALLINT,
    tov          SMALLINT NOT NULL,                         -- ESPN total_turnovers (includes team turnovers)
    stl          SMALLINT,
    blk          SMALLINT,
    pf           SMALLINT,
    source       TEXT     NOT NULL DEFAULT 'sportsdataverse' CHECK (source IN ('sportsdataverse', 'espn')),
    PRIMARY KEY (game_id, team_id)
);

CREATE INDEX cbb_team_games_team ON cbb_team_games (team_id);
