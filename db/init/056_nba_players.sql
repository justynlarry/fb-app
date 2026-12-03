-- NBA players and their games (2026-12-03, nba-v2 step 1: player availability). Evaluation and model inputs from box
-- scores only; who is OUT comes later from timed injury reports (never from who actually played, which is hindsight).
-- History: NBA.com player box scores (Kaggle zip, player_boxscores.csv, personal use only), regular season 2007-08 on.
-- Live (2026-27 on): ESPN's per-game summary. Only players who played are stored (the NBA.com file has no DNP rows).
CREATE TABLE nba_players (
    id       SERIAL PRIMARY KEY,
    nba_id   INTEGER UNIQUE,                 -- NBA.com person id
    espn_id  INTEGER UNIQUE,                 -- ESPN athlete id (linked by name when first seen in an ESPN box)
    name     TEXT NOT NULL
);

CREATE TABLE nba_player_games (
    game_id     INTEGER  NOT NULL REFERENCES games (id),
    player_id   INTEGER  NOT NULL REFERENCES nba_players (id),
    team_id     INTEGER  NOT NULL REFERENCES teams (id),
    minutes     NUMERIC(5,2) NOT NULL,       -- NBA.com: fractional; ESPN: whole minutes
    pts         SMALLINT,
    fgm         SMALLINT,
    fga         SMALLINT,
    fg3m        SMALLINT,
    fg3a        SMALLINT,
    ftm         SMALLINT,
    fta         SMALLINT,
    oreb        SMALLINT,
    dreb        SMALLINT,
    ast         SMALLINT,
    tov         SMALLINT,
    stl         SMALLINT,
    blk         SMALLINT,
    pf          SMALLINT,
    plus_minus  SMALLINT,
    starter     BOOLEAN,                     -- ESPN only (NULL in the NBA.com history)
    source      TEXT NOT NULL CHECK (source IN ('nba.com', 'espn')),
    PRIMARY KEY (game_id, player_id)
);

CREATE INDEX nba_player_games_player ON nba_player_games (player_id);
CREATE INDEX nba_player_games_team ON nba_player_games (team_id, game_id);
