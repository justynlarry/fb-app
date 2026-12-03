-- NBA moneyline history (2026-12-03): TeamRankings moneyline movement from the user's Kaggle zip (game_odds.csv,
-- personal use only), loaded by `python -m cfb.nba_history moneylines`. Regular season 2007-08 on. Evaluation only,
-- never a model input. kind 'open' / 'close' are the file's labelled rows (no time; 'open' normally equals the first
-- timed row); 'move' rows carry the time TeamRankings recorded. Season 2008 (2007-08) has a close only.
-- Use only rows with seen_at < games.start_time: ~400 rows sit about a year after tip (TeamRankings filed a later
-- year's matchup under the game) and 2022 has a row ~5 min after tip on 149 games.
-- Opens of seasons 2011, 2012 and 2014 (2010-11, 2011-12, 2013-14) are broken: mostly near-even placeholders
-- (2014 open vs close r 0.34, Brier 0.243 vs 0.201; other seasons r 0.92-0.99). Don't use them. Checked 2026-12-03.
CREATE TABLE nba_moneylines (
    game_id       INTEGER NOT NULL REFERENCES games (id),
    kind          TEXT    NOT NULL CHECK (kind IN ('open', 'close', 'move')),
    seen_at       TIMESTAMPTZ,                       -- NULL for 'open' / 'close'
    home_ml       INTEGER NOT NULL,                  -- American odds, our home team (= ESPN's)
    away_ml       INTEGER NOT NULL,
    home_decimal  NUMERIC(7,3),
    away_decimal  NUMERIC(7,3),
    CHECK ((kind = 'move') = (seen_at IS NOT NULL))
);

CREATE UNIQUE INDEX nba_moneylines_key ON nba_moneylines (game_id, kind, COALESCE(seen_at, '-infinity'));
