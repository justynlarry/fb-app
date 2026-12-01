-- One row per drive, from CFBD /drives (cached raw in api_responses).
-- Used for time of possession, defense time on field, three-and-outs,
-- field position and turnovers.  Per-team-game totals come later as a view.

CREATE TABLE drives (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    game_id             integer  NOT NULL REFERENCES games(id),
    source_id           text     NOT NULL,          -- CFBD drive id (unique; driveNumber is not)
    drive_number        smallint NOT NULL,
    offense_id          integer  NOT NULL REFERENCES teams(id),
    defense_id          integer  NOT NULL REFERENCES teams(id),
    is_home_offense     boolean  NOT NULL,
    start_period        smallint NOT NULL,
    start_clock_s       smallint,                   -- seconds left in the period at the start
    end_period          smallint,
    end_clock_s         smallint,
    elapsed_s           smallint,                   -- drive length in seconds; NULL if CFBD's is negative
    plays               smallint,
    yards               smallint,
    start_yards_to_goal smallint,                   -- 75 = own 25
    end_yards_to_goal   smallint,
    result              text     NOT NULL,          -- CFBD driveResult as given: PUNT, TD, INT, FUMBLE, ...
    scoring             boolean  NOT NULL,          -- someone scored on this drive (either side; use the score columns)
    start_offense_score smallint,
    start_defense_score smallint,
    end_offense_score   smallint,
    end_defense_score   smallint,
    is_garbage          boolean  NOT NULL DEFAULT false,  -- set by the loader (CFBD's garbage-time rule)
    UNIQUE (game_id, source_id)
);

CREATE INDEX drives_offense_idx ON drives (offense_id, game_id);
CREATE INDEX drives_defense_idx ON drives (defense_id, game_id);
