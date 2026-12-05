-- 062_plays.sql: college football play-by-play from sportsdataverse's cfbfastR files
-- (free, GitHub releases, updated each morning). One row per play in games we already have.
-- Display and research only: never a model input.
-- Not stored on purpose: wp_before / wp_after and spread (their win probability uses the betting line).
CREATE TABLE plays (
    game_id         integer  NOT NULL REFERENCES games(id),
    source_id       text,                       -- the file's id_play (ids over 16 digits lose their last digits: reference only)
    play_number     integer  NOT NULL,          -- the file's game_row_number: row order within the game, unique per game
    drive_source_id text,                       -- the file's drive_id
    period          smallint NOT NULL,
    clock_s         smallint,                   -- seconds left in the quarter
    offense_id      integer  REFERENCES teams(id),
    defense_id      integer  REFERENCES teams(id),
    offense_score   smallint,                   -- score before the play
    defense_score   smallint,
    down            smallint,
    distance        smallint,
    yards_to_goal   smallint,
    play_type       text,
    yards_gained    smallint,
    is_pass         boolean  NOT NULL DEFAULT false,
    is_rush         boolean  NOT NULL DEFAULT false,
    is_sack         boolean  NOT NULL DEFAULT false,
    is_turnover     boolean  NOT NULL DEFAULT false,
    is_scoring      boolean  NOT NULL DEFAULT false,
    is_penalty      boolean  NOT NULL DEFAULT false,
    success         boolean,
    epa             real,                       -- sportsdataverse's EPA, not CFBD's: never mix them in one metric
    ppa             real,                       -- CFBD's PPA, as copied into the file
    passer          text,
    rusher          text,
    receiver        text,
    play_text       text,
    PRIMARY KEY (game_id, play_number)
);

CREATE INDEX plays_offense_idx ON plays (offense_id, game_id);
CREATE INDEX plays_defense_idx ON plays (defense_id, game_id);
