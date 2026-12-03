-- ESPN's betting line (one book, shown on ESPN's scoreboard: DraftKings) logged every time it changes, with the
-- time we first saw it. ESPN only ever shows the current line (and the book's opener, without a time), so this
-- log is how we build a free, timed line history: for the NBA (no other line source yet), and as a check on the
-- Odds API snapshots for college and the NFL. Evaluation and display only, never a model input.
-- 050 is kept for the avatars work.
CREATE TABLE espn_lines (
    id                bigserial PRIMARY KEY,
    game_id           integer NOT NULL REFERENCES games (id),
    seen_at           timestamptz NOT NULL DEFAULT now(),   -- first poll that showed these numbers
    provider          text NOT NULL,                        -- ESPN's name for the book ('DraftKings')
    home_spread       numeric,          -- the HOME team's number, like lines / bets (-10.5 = home favored by 10.5)
    home_spread_price integer,          -- American odds, e.g. -110
    away_spread_price integer,
    total             numeric,
    over_price        integer,
    under_price       integer,
    home_ml           integer,
    away_ml           integer,
    -- the book's opener as ESPN shows it (no time attached); repeated on every row
    open_home_spread  numeric,
    open_total        numeric,
    open_home_ml      integer,
    open_away_ml      integer
);

CREATE INDEX espn_lines_game_seen ON espn_lines (game_id, seen_at);
