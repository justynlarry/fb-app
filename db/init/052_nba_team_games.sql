-- NBA team box scores, one row per team per game (2026-12-03): the inputs for the NBA ratings (nba-v1).
-- Source: NBA.com team box + advanced stats from the user's Kaggle zip (reference/nba_kaggle_csv.zip, team_boxscores.csv,
-- personal use only), loaded by `python -m cfb.nba_history boxscores`. Regular season only (our games table has no
-- NBA playoffs). Basketball metrics never share a column with football's team_game_stats.
CREATE TABLE nba_team_games (
    game_id      INTEGER  NOT NULL REFERENCES games (id),
    team_id      INTEGER  NOT NULL REFERENCES teams (id),   -- this team's offense
    opponent_id  INTEGER  NOT NULL REFERENCES teams (id),
    nba_game_id  TEXT     NOT NULL,                         -- NBA.com id, e.g. 0022401230
    is_home      BOOLEAN  NOT NULL,
    minutes      NUMERIC(5,2),                              -- 48 = regulation, 53 = one overtime, ...
    pts          SMALLINT NOT NULL,
    fgm          SMALLINT,
    fga          SMALLINT,
    fg3m         SMALLINT,
    fg3a         SMALLINT,
    ftm          SMALLINT,
    fta          SMALLINT,
    oreb         SMALLINT,
    dreb         SMALLINT,
    ast          SMALLINT,
    tov          SMALLINT,
    stl          SMALLINT,
    blk          SMALLINT,
    pf           SMALLINT,
    poss         SMALLINT,                                  -- NBA.com's possession count for this team
    pace         DOUBLE PRECISION,                          -- possessions per 48 minutes (NBA.com)
    off_rating   DOUBLE PRECISION,                          -- points per 100 possessions (NBA.com)
    def_rating   DOUBLE PRECISION,
    PRIMARY KEY (game_id, team_id),
    UNIQUE (nba_game_id, team_id)
);

CREATE INDEX nba_team_games_team ON nba_team_games (team_id);
