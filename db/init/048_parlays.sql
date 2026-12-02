-- Parlays (048): one ticket (price, book, stake) with 2+ legs; each leg is graded like a straight bet.

-- American odds -> decimal odds (what you get back per $1, stake included): -110 -> 1.909, +150 -> 2.5
CREATE FUNCTION decimal_odds(price INTEGER) RETURNS NUMERIC
LANGUAGE SQL IMMUTABLE
RETURN CASE WHEN price > 0 THEN 1 + price / 100.0 ELSE 1 + 100.0 / -price END;

-- 'win' / 'loss' / 'push' for one spread, total or moneyline bet (same rules as the bet_results view).
-- line: spread = the HOME team's number (-7 = home favored); total = the total; moneyline = NULL
CREATE FUNCTION grade_bet(bet_type TEXT, side TEXT, line NUMERIC, home_points INTEGER, away_points INTEGER)
RETURNS TEXT
LANGUAGE SQL IMMUTABLE
RETURN CASE
    WHEN bet_type = 'spread' THEN
        CASE
            WHEN away_points - home_points = line THEN 'push'
            WHEN side = 'home' AND away_points - home_points < line THEN 'win'
            WHEN side = 'away' AND away_points - home_points > line THEN 'win'
            ELSE 'loss'
        END
    WHEN bet_type = 'total' THEN
        CASE
            WHEN away_points + home_points = line THEN 'push'
            WHEN side = 'over'  AND away_points + home_points > line THEN 'win'
            WHEN side = 'under' AND away_points + home_points < line THEN 'win'
            ELSE 'loss'
        END
    ELSE   -- moneyline
        CASE
            WHEN home_points = away_points THEN 'push'
            WHEN side = 'home' AND home_points > away_points THEN 'win'
            WHEN side = 'away' AND away_points > home_points THEN 'win'
            ELSE 'loss'
        END
END;


CREATE TABLE parlays (
    id          INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    price       INTEGER NOT NULL CHECK (price <= -100 OR price >= 100),   -- the parlay's price as placed
    book        TEXT NOT NULL,
    stake       NUMERIC(10,2) NOT NULL CHECK (stake > 0),                 -- dollars risked
    note        TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    removed_at  TIMESTAMPTZ             -- set when the user removes it; the row is kept for history
);

CREATE INDEX parlays_user ON parlays (user_id);


CREATE TABLE parlay_legs (
    id          INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    parlay_id   INTEGER NOT NULL REFERENCES parlays (id) ON DELETE CASCADE,
    game_id     INTEGER NOT NULL REFERENCES games (id),
    bet_type    TEXT NOT NULL CHECK (bet_type IN ('spread', 'total', 'moneyline')),
    side        TEXT NOT NULL,
    line        NUMERIC(5,1),           -- same convention as bets.line
    price       INTEGER NOT NULL CHECK (price <= -100 OR price >= 100),   -- this leg's own price
    UNIQUE (parlay_id, game_id, bet_type),
    CHECK (
        (bet_type = 'spread'    AND side IN ('home', 'away') AND line IS NOT NULL) OR
        (bet_type = 'total'     AND side IN ('over', 'under') AND line IS NOT NULL) OR
        (bet_type = 'moneyline' AND side IN ('home', 'away') AND line IS NULL)
    )
);

CREATE INDEX parlay_legs_game ON parlay_legs (game_id);


-- Each leg graded (outcome NULL until its game is final)
CREATE VIEW parlay_leg_results AS
SELECT l.*,
    g.league,
    g.start_time,
    g.home_points,
    g.away_points,
    CASE WHEN g.completed THEN grade_bet(l.bet_type, l.side, l.line, g.home_points, g.away_points) END AS outcome
FROM parlay_legs l
JOIN games g ON g.id = l.game_id;


-- Each parlay graded, with profit in dollars.  Removed parlays are left out.
--   any leg lost             -> loss (even with games still to play)
--   legs still to play       -> NULL (pending)
--   every leg pushed         -> push
--   otherwise                -> win: at the price entered, or, if a leg pushed, at the winning legs' odds multiplied
CREATE VIEW parlay_results AS
WITH leg_counts AS (
    SELECT parlay_id,
        count(*)                                  AS leg_count,
        count(*) FILTER (WHERE outcome = 'win')   AS legs_won,
        count(*) FILTER (WHERE outcome = 'loss')  AS legs_lost,
        count(*) FILTER (WHERE outcome = 'push')  AS legs_pushed,
        count(*) FILTER (WHERE outcome IS NULL)   AS legs_pending,
        count(DISTINCT game_id) < count(*)        AS same_game,
        array_agg(DISTINCT league)                AS leagues,
        min(start_time)                           AS first_kickoff,
        max(start_time)                           AS last_kickoff,
        -- product of the winning legs' decimal odds (sum of logs, then exp)
        exp(sum(ln(decimal_odds(price))) FILTER (WHERE outcome = 'win')) AS won_odds
    FROM parlay_leg_results
    GROUP BY parlay_id
),
graded AS (
    SELECT p.*, c.*,
        p.created_at > c.first_kickoff AS logged_after_kickoff,
        CASE
            WHEN c.legs_lost > 0 THEN 'loss'
            WHEN c.legs_pending > 0 THEN NULL
            WHEN c.legs_pushed = c.leg_count THEN 'push'
            ELSE 'win'
        END AS outcome
    FROM parlays p
    JOIN leg_counts c ON c.parlay_id = p.id
    WHERE p.removed_at IS NULL
)
SELECT graded.*,
    CASE outcome
        WHEN 'loss' THEN -stake
        WHEN 'push' THEN 0
        WHEN 'win'  THEN round(stake * (CASE WHEN legs_pushed = 0 THEN decimal_odds(price) ELSE won_odds END - 1), 2)
    END AS profit,
    -- a same-game parlay with a pushed leg: books reprice those their own way, so our profit is an estimate
    (outcome = 'win' AND legs_pushed > 0 AND same_game) AS profit_estimated
FROM graded;
