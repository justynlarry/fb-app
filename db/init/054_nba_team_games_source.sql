-- nba_team_games gets live rows from ESPN (2026-12-03, nba-v1 step 5): the Kaggle/NBA.com file stops at 2025-26.
-- ESPN's team box matches NBA.com's on every count the model uses (80 team-games of 2025-26 checked: FG, 3PT, FT,
-- OREB, DREB, AST, STL, BLK, PF, PTS identical; NBA.com TOV = ESPN totalTurnovers). ESPN rows have no NBA.com id and
-- no NBA.com advanced stats (poss, pace, ratings NULL; the model uses box-score possessions everywhere).
ALTER TABLE nba_team_games ALTER COLUMN nba_game_id DROP NOT NULL;
ALTER TABLE nba_team_games ADD COLUMN source TEXT NOT NULL DEFAULT 'nba.com' CHECK (source IN ('nba.com', 'espn'));
