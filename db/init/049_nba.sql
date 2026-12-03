-- NBA joins as a third league (live scores first). Widen the league checks on games and teams.
ALTER TABLE games DROP CONSTRAINT games_league_check;
ALTER TABLE games ADD CONSTRAINT games_league_check CHECK (league IN ('cfb', 'nfl', 'nba'));

ALTER TABLE teams DROP CONSTRAINT teams_league_check;
ALTER TABLE teams ADD CONSTRAINT teams_league_check CHECK (league IN ('cfb', 'nfl', 'nba'));
