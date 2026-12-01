-- NFL starters' availability for upcoming games (docs/nfl-player-availability-2026-12-01.md, addendum).
-- Written each morning by the worker (cfb/nfl_availability.py) from nflverse snap counts, weekly rosters and the
-- injury report; read by the Overrides page (suggested non-QB adjustments) and the nfl-v3-auto-avail shadow.
-- Display and paper only: never a model input.  QBs are not here (the QB suggestion handles them).
-- Apply by hand:  docker compose exec -T db psql -U fb-user -d football < db/init/040_nfl_availability.sql

CREATE TABLE IF NOT EXISTS nfl_availability (
    game_id        integer      NOT NULL REFERENCES games(id),
    team_id        integer      NOT NULL REFERENCES teams(id),
    player_key     text         NOT NULL,            -- normalized name (the files are matched by team, week and name)
    player         text         NOT NULL,
    position_group text         NOT NULL,            -- RB, WR, TE, OL, EDGE, IDL, LB, CB, S
    slot           smallint     NOT NULL,            -- 1 = the position's top starter by snap share
    status         text         NOT NULL,            -- Out, Doubtful, Questionable, IR
    practice       text,                             -- final practice status: DNP, Limited, Full (NULL = none listed)
    weight         numeric(4,3) NOT NULL,            -- 1 for Out / Doubtful / IR; the chance he sits for Questionable
    cost           numeric(5,2) NOT NULL,            -- points per absent starter at this position
    points         numeric(5,2) NOT NULL,            -- weight x cost
    applies_to     text         NOT NULL CHECK (applies_to IN ('own', 'opponent')),   -- whose score it changes
    report_week    smallint,                         -- injury-report week used (NULL = IR only)
    loaded_at      timestamptz  NOT NULL DEFAULT now(),
    PRIMARY KEY (game_id, team_id, player_key, position_group)
);
